package dev.muse.plus;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.function.Predicate;
import java.util.function.Supplier;
import org.json.JSONArray;
import org.json.JSONObject;

/**
 * Unified long-term memory ledger (Phase 2 of the unified integration, opt-in via
 * {@link UnifiedFeatureFlags#MEMORY} for new behaviour). It stores only metadata, tombstones and derived
 * records in the existing {@code narrative} key/value table (no new database/schema): raw memory text stays in
 * the existing Store / episodic memory.
 *
 * <p>Safety contract (aligned with PHASE15_MEMORY_DELETION_CONTRACT.md):</p>
 * <ul>
 *   <li>Every derived record carries {@code source_ids}, {@code work_key} and {@code generation}; a derived
 *       record without live sources is never created or shown.</li>
 *   <li>Deleting an entry/work removes every derived record that references it and leaves ID / 16-hex text
 *       hash tombstones only (never raw deleted text).</li>
 *   <li>The durable text hash blocks re-importing deleted memories from backups.</li>
 *   <li>Consent withdrawal and full wipe clear the ledger; stale writers fail closed through generation checks.</li>
 *   <li>Pinned (L6) records are never auto-archived, but explicit deletion/work deletion/full wipe always wins.</li>
 * </ul>
 */
final class MemoryLedger {
    static final String KEY_LEDGER = "unified:memory:ledger";
    static final String KEY_TOMBSTONES = "unified:memory:tombstones";
    static final int TOMBSTONE_LIMIT = 4096;
    static final int DERIVED_LIMIT = 512;

    static final int L0_OBSERVATION = 0, L1_WORKING = 1, L2_SESSION = 2, L3_EPISODIC = 3,
            L4_LONG_EPISODIC = 4, L5_SEMANTIC = 5, L6_PINNED = 6;

    static final class Derived {
        final String id, kind, text, workKey, layer;
        final List<String> sourceIds, citations;
        final long createdAt, generation;
        final int importance;
        final boolean pinned;
        long lastUsedAt;
        int useCount;

        Derived(String id, String kind, String text, String workKey, String layer, List<String> sourceIds,
                List<String> citations, long createdAt, long generation, int importance, boolean pinned,
                long lastUsedAt, int useCount) {
            this.id = id; this.kind = kind == null ? "" : kind; this.text = text == null ? "" : text;
            this.workKey = workKey == null ? "" : workKey; this.layer = layer == null ? "L5" : layer;
            this.sourceIds = List.copyOf(new LinkedHashSet<>(sourceIds == null ? List.of() : sourceIds));
            this.citations = List.copyOf(citations == null ? List.of() : citations);
            this.createdAt = createdAt; this.generation = generation;
            this.importance = Math.max(0, Math.min(100, importance)); this.pinned = pinned;
            this.lastUsedAt = lastUsedAt; this.useCount = Math.max(0, useCount);
        }

        JSONObject toJson() {
            try {
                JSONObject o = new JSONObject().put("id", id).put("kind", kind).put("text", text)
                        .put("work_key", workKey).put("layer", layer).put("source_ids", new JSONArray(sourceIds))
                        .put("citations", new JSONArray(citations)).put("created_at", createdAt)
                        .put("generation", generation).put("importance", importance).put("pinned", pinned)
                        .put("last_used_at", lastUsedAt).put("use_count", useCount);
                return o;
            } catch (org.json.JSONException impossible) { throw new IllegalStateException(impossible); }
        }

        static Derived fromJson(JSONObject o) {
            return new Derived(o.optString("id"), o.optString("kind"), o.optString("text"),
                    o.optString("work_key"), o.optString("layer", "L5"), strings(o.optJSONArray("source_ids")),
                    strings(o.optJSONArray("citations")), o.optLong("created_at"), o.optLong("generation"),
                    o.optInt("importance", 60), o.optBoolean("pinned", false),
                    o.optLong("last_used_at"), o.optInt("use_count"));
        }

        String citationLabel() {
            if (citations.isEmpty() && sourceIds.isEmpty()) return "";
            List<String> parts = citations.isEmpty() ? sourceIds : citations;
            return String.join(", ", parts);
        }
    }

    record DerivedHit(Derived derived, double score) {}

    static final class Meta {
        final long entryId;
        String workKey = "";
        boolean pinned, archived;
        int layer = L4_LONG_EPISODIC;
        int importance = 60, emotionalSalience = 40, retrievalCount;
        long lastRetrievedAt, generation;

        Meta(long entryId) { this.entryId = entryId; }

        JSONObject toJson() {
            try {
                return new JSONObject().put("entry_id", entryId).put("work_key", workKey).put("pinned", pinned)
                        .put("archived", archived).put("layer", layer).put("importance", importance)
                        .put("emotional_salience", emotionalSalience).put("retrieval_count", retrievalCount)
                        .put("last_retrieved_at", lastRetrievedAt).put("generation", generation);
            } catch (org.json.JSONException impossible) { throw new IllegalStateException(impossible); }
        }

        static Meta fromJson(JSONObject o) {
            Meta m = new Meta(o.optLong("entry_id"));
            m.workKey = o.optString("work_key", ""); m.pinned = o.optBoolean("pinned", false);
            m.archived = o.optBoolean("archived", false); m.layer = o.optInt("layer", L4_LONG_EPISODIC);
            m.importance = o.optInt("importance", 60); m.emotionalSalience = o.optInt("emotional_salience", 40);
            m.retrievalCount = o.optInt("retrieval_count", 0); m.lastRetrievedAt = o.optLong("last_retrieved_at", 0);
            m.generation = o.optLong("generation", 0);
            return m;
        }
    }

    record SourceSnippet(long entryId, String text, int importance, int emotionalSalience, long updated) {}

    record ForgettingReport(int archived, int retained, int pinnedProtected, int derivedKept) {}

    private final Supplier<NarrativeMemory.Persistence> persistence;
    private final java.util.function.LongSupplier generation;
    private final Map<String, Derived> derived = new LinkedHashMap<>();
    private final Map<Long, Meta> meta = new LinkedHashMap<>();
    private final List<Tombstone> tombstones = new ArrayList<>();
    private final Set<String> tombstoneKeys = new LinkedHashSet<>();
    private final Set<String> tombstoneHashes = new LinkedHashSet<>();
    private Predicate<String> sourceChecker = id -> true;
    private boolean loaded, dirty, tombDirty;

    record Tombstone(String scope, String targetId, String textHash16, long generation, long deletedAt,
                     String reason, String workKey) {
        JSONObject toJson() {
            try {
                return new JSONObject().put("scope", scope).put("target_id", targetId).put("text_hash", textHash16)
                        .put("generation", generation).put("deleted_at", deletedAt).put("reason", reason)
                        .put("work_key", workKey == null ? "" : workKey);
            } catch (org.json.JSONException impossible) { throw new IllegalStateException(impossible); }
        }
        static Tombstone fromJson(JSONObject o) {
            return new Tombstone(o.optString("scope"), o.optString("target_id"), o.optString("text_hash"),
                    o.optLong("generation"), o.optLong("deleted_at"), o.optString("reason"), o.optString("work_key", ""));
        }
    }

    MemoryLedger(Supplier<NarrativeMemory.Persistence> persistence, java.util.function.LongSupplier generation) {
        this.persistence = persistence;
        this.generation = generation == null ? () -> 0L : generation;
    }

    /** Store supplies a live-row check so derived summaries cannot cite a vanished entry. */
    void sourceChecker(Predicate<String> checker) { this.sourceChecker = checker == null ? id -> true : checker; }

    static String normalizeWorkKey(String title) {
        return title == null ? "" : title.strip().replaceAll("\\s+", " ").toLowerCase(Locale.ROOT);
    }

    static String textHash16(String text) {
        try {
            MessageDigest md = MessageDigest.getInstance("SHA-256");
            byte[] d = md.digest((text == null ? "" : text.strip().replaceAll("\\s+", " "))
                    .getBytes(StandardCharsets.UTF_8));
            StringBuilder b = new StringBuilder();
            for (int i = 0; i < 8; i++) b.append(String.format(Locale.ROOT, "%02x", d[i] & 0xff));
            return b.toString();
        } catch (Exception impossible) { throw new IllegalStateException(impossible); }
    }

    private static List<String> strings(JSONArray a) {
        List<String> out = new ArrayList<>();
        if (a == null) return out;
        for (int i = 0; i < a.length(); i++) {
            String s = a.optString(i, "");
            if (!s.isBlank()) out.add(s);
        }
        return out;
    }

    private NarrativeMemory.Persistence p() { return persistence.get(); }
    long currentGeneration() { return generation.getAsLong(); }

    synchronized void load() {
        if (loaded) return;
        loaded = true;
        derived.clear(); meta.clear(); tombstones.clear(); tombstoneKeys.clear(); tombstoneHashes.clear();
        try {
            NarrativeMemory.Persistence ps = p();
            String rawT = ps == null ? null : ps.read(KEY_TOMBSTONES);
            if (rawT != null && !rawT.isBlank()) {
                JSONArray arr = new JSONArray(rawT);
                for (int i = 0; i < arr.length(); i++) {
                    JSONObject o = arr.optJSONObject(i);
                    if (o == null) continue;
                    Tombstone t = Tombstone.fromJson(o);
                    if (t.targetId == null || t.targetId.isBlank()) continue;
                    tombstones.add(t);
                    tombstoneKeys.add(t.scope + "|" + t.targetId);
                    if (t.textHash16 != null && !t.textHash16.isBlank()) tombstoneHashes.add(t.textHash16);
                }
            }
            String rawL = ps == null ? null : ps.read(KEY_LEDGER);
            if (rawL != null && !rawL.isBlank()) {
                JSONObject root = new JSONObject(rawL);
                JSONArray d = root.optJSONArray("derived");
                if (d != null) for (int i = 0; i < d.length(); i++) {
                    JSONObject o = d.optJSONObject(i); if (o == null) continue;
                    Derived r = Derived.fromJson(o);
                    if (!r.id.isBlank() && !r.sourceIds.isEmpty()) derived.put(r.id, r);
                }
                JSONObject m = root.optJSONObject("meta");
                if (m != null) {
                    var it = m.keys();
                    while (it.hasNext()) {
                        String k = it.next(); JSONObject o = m.optJSONObject(k);
                        if (o != null) { Meta x = Meta.fromJson(o); meta.put(x.entryId, x); }
                    }
                }
            }
        } catch (Exception corrupt) {
            // Fail closed: corrupt control JSON must not expose stale/deleted derived data.
            derived.clear(); meta.clear();
        }
    }

    synchronized void save() {
        if (!loaded) load();
        try {
            NarrativeMemory.Persistence ps = p();
            if (ps == null) return;
            if (dirty) {
                JSONObject root = new JSONObject();
                JSONArray d = new JSONArray();
                int skip = Math.max(0, derived.size() - DERIVED_LIMIT);
                int i = 0;
                for (Derived r : derived.values()) if (i++ >= skip) d.put(r.toJson());
                JSONObject m = new JSONObject();
                for (Meta x : meta.values()) m.put(Long.toString(x.entryId), x.toJson());
                root.put("version", 1).put("derived", d).put("meta", m);
                ps.write(KEY_LEDGER, root.toString());
                dirty = false;
            }
            if (tombDirty) {
                JSONArray arr = new JSONArray();
                for (Tombstone t : tombstones) arr.put(t.toJson());
                ps.write(KEY_TOMBSTONES, arr.toString());
                tombDirty = false;
            }
        } catch (Exception ignored) { /* a failed control write must not break recall */ }
    }

    /** Full wipe / narrative consent withdrawal: drop in-memory and persisted derived metadata. */
    synchronized void reset(boolean deletePersisted) {
        if (!loaded) load();
        derived.clear(); meta.clear(); tombstones.clear(); tombstoneKeys.clear(); tombstoneHashes.clear();
        dirty = false; tombDirty = false;
        if (deletePersisted) {
            try {
                NarrativeMemory.Persistence ps = p();
                if (ps != null) { ps.delete(KEY_LEDGER); ps.delete(KEY_TOMBSTONES); }
            } catch (RuntimeException ignored) {}
        }
        loaded = true;
    }

    // ------------------------------------------------------------------ tombstones

    synchronized boolean isTombstoned(String targetId) {
        if (!loaded) load();
        return targetId != null && (tombstoneKeys.contains("any|" + targetId) || tombstoneKeys.contains("entry|" + targetId)
                || tombstoneKeys.contains("event|" + targetId) || tombstoneKeys.contains("work|" + targetId)
                || tombstoneKeys.contains("derived|" + targetId) || tombstoneKeys.contains("consent|" + targetId));
    }

    synchronized boolean isHashTombstoned(String hash16) {
        if (!loaded) load();
        return hash16 != null && !hash16.isBlank() && tombstoneHashes.contains(hash16);
    }

    private void addTombstone(String scope, String targetId, String hash16, long gen, long now, String reason,
                              String workKey) {
        if (targetId == null || targetId.isBlank()) return;
        String key = scope + "|" + targetId;
        if (!tombstoneKeys.add(key)) return;
        tombstones.add(new Tombstone(scope, targetId, hash16 == null ? "" : hash16, gen, now, reason == null ? "" : reason,
                workKey == null ? "" : workKey));
        if (hash16 != null && !hash16.isBlank()) tombstoneHashes.add(hash16);
        while (tombstones.size() > TOMBSTONE_LIMIT) {
            Tombstone old = tombstones.remove(0);
            tombstoneKeys.remove(old.scope + "|" + old.targetId);
        }
        tombDirty = true;
    }

    /** Adopts Phase 15 durable pending markers before CompanionMemory completes/removes them. */
    synchronized void reconcileFrom(Store store) {
        if (store == null) return;
        if (!loaded) load();
        long gen = store.deletionGeneration();
        long now = System.currentTimeMillis();
        for (Store.EntryDelete m : store.pendingEntryDeletes()) {
            String id = "entry:" + m.entryId();
            addTombstone("entry", id, m.textHash(), gen, now, "pending_entry_delete", "");
            purgeDerivedContaining(id, gen, now, "pending_entry_delete");
        }
        for (Store.WorkDelete m : store.pendingWorkDeletes()) {
            String titleKey = normalizeWorkKey(m.title());
            String wk = m.workKey() == null || m.workKey().isBlank() ? titleKey : m.workKey();
            addTombstone("work", "work:" + wk, "", gen, now, "pending_work_delete", wk);
            if (!titleKey.isBlank()) addTombstone("work", "work:" + titleKey, "", gen, now, "pending_work_delete", titleKey);
            purgeDerivedWork(m.title(), wk, gen, now, "pending_work_delete");
            for (long id : m.entryIds()) {
                addTombstone("entry", "entry:" + id, "", gen, now, "pending_work_delete", wk);
                purgeDerivedContaining("entry:" + id, gen, now, "pending_work_delete");
            }
        }
        if (dirty || tombDirty) save();
    }

    private int purgeDerivedContaining(String sourceId, long gen, long now, String reason) {
        int removed = 0;
        for (Derived r : new ArrayList<>(derived.values())) {
            if (r.sourceIds.contains(sourceId)) {
                derived.remove(r.id);
                addTombstone("derived", "derived:" + r.id, textHash16(r.text), gen, now, reason, r.workKey);
                removed++;
            }
        }
        if (removed > 0) dirty = true;
        return removed;
    }

    private int purgeDerivedWork(String title, String workKey, long gen, long now, String reason) {
        String nk = normalizeWorkKey(workKey);
        String nt = normalizeWorkKey(title);
        int removed = 0;
        for (Derived r : new ArrayList<>(derived.values())) {
            boolean match = (!nk.isBlank() && (r.workKey.equals(nk) || r.workKey.equalsIgnoreCase(workKey == null ? "" : workKey)))
                    || (!nt.isBlank() && r.workKey.equals(nt))
                    || (!nt.isBlank() && r.text.contains(title))
                    || r.sourceIds.stream().anyMatch(s -> s.equals("work:" + nk) || s.equals("work:" + nt));
            if (match) {
                derived.remove(r.id);
                addTombstone("derived", "derived:" + r.id, textHash16(r.text), gen, now, reason, r.workKey);
                removed++;
            }
        }
        for (Meta m : new ArrayList<>(meta.values())) {
            if ((!nk.isBlank() && m.workKey.equals(nk)) || (!nt.isBlank() && m.workKey.equals(nt))) meta.remove(m.entryId);
        }
        if (removed > 0) dirty = true;
        return removed;
    }

    /** Entry deletion: durable ID + hash tombstones, meta removal and derived cascade. */
    synchronized int deleteEntry(long entryId, String textHash16, long gen, long now, String reason) {
        if (!loaded) load();
        String target = "entry:" + entryId;
        String hash = textHash16 == null || textHash16.isBlank() ? "" : textHash16;
        addTombstone("entry", target, hash, gen, now, reason, "");
        meta.remove(entryId);
        int removed = purgeDerivedContaining(target, gen, now, reason);
        dirty = true; tombDirty = true;
        save();
        return removed;
    }

    synchronized int deleteSource(String sourceId, String textHash16, long gen, long now, String reason) {
        if (!loaded) load();
        if (sourceId == null || sourceId.isBlank()) return 0;
        String scope = sourceId.contains(":") ? sourceId.substring(0, sourceId.indexOf(':')) : "any";
        addTombstone(scope, sourceId, textHash16 == null ? "" : textHash16, gen, now, reason, "");
        int removed = purgeDerivedContaining(sourceId, gen, now, reason);
        dirty = true;
        save();
        return removed;
    }

    synchronized int deleteWork(String title, String workKey, long gen, long now) {
        if (!loaded) load();
        String nk = normalizeWorkKey(workKey);
        String nt = normalizeWorkKey(title);
        String key = !nk.isBlank() ? nk : nt;
        if (!key.isBlank()) addTombstone("work", "work:" + key, "", gen, now, "work_delete", key);
        if (!nt.isBlank()) addTombstone("work", "work:" + nt, "", gen, now, "work_delete", nt);
        int removed = purgeDerivedWork(title, key, gen, now, "work_delete");
        dirty = true; tombDirty = true;
        save();
        return removed;
    }

    synchronized void consentWithdrawn(String scope, long gen, long now) {
        if (!loaded) load();
        addTombstone("consent", "consent:" + (scope == null ? "narrativeMemory" : scope), "", gen, now, "consent_withdraw", "");
        derived.clear(); meta.clear();
        dirty = true; tombDirty = true;
        save();
    }

    // ------------------------------------------------------------------ derived records

    boolean sourceAlive(String sourceId, long gen) {
        if (sourceId == null || sourceId.isBlank()) return false;
        if (isTombstoned(sourceId)) return false;
        // Derived memories whose own ID is gone are dead.
        if (sourceId.startsWith("derived:") && !derived.containsKey(sourceId.substring("derived:".length()))) return false;
        try { return sourceChecker.test(sourceId); } catch (RuntimeException failed) { return false; }
    }

    synchronized List<String> deadSources(Derived r, long now) {
        List<String> dead = new ArrayList<>();
        for (String s : r.sourceIds) if (!sourceAlive(s, r.generation)) dead.add(s);
        if (!r.workKey.isBlank() && isTombstoned("work:" + r.workKey)) dead.add("work:" + r.workKey);
        // A source that was deleted after the record was created invalidates it even if its tombstone was pruned.
        if (!dead.isEmpty() && now > 0) {
            for (String s : dead) addTombstone("any", s, "", r.generation, now, "derived_source_dead", r.workKey);
        }
        return dead;
    }

    /** Removes and tombstones every derived record that lost a source. Returns number removed. */
    synchronized int purgeDead(long now) {
        if (!loaded) load();
        int removed = 0;
        for (Derived r : new ArrayList<>(derived.values())) {
            if (!deadSources(r, now).isEmpty()) {
                derived.remove(r.id);
                addTombstone("derived", "derived:" + r.id, textHash16(r.text), generation.getAsLong(), now,
                        "source_deleted", r.workKey);
                removed++;
            }
        }
        if (removed > 0) { dirty = true; save(); }
        return removed;
    }

    /**
     * Creates a derived record. Requires at least one live source: a summary/callback without provenance is
     * rejected (fail-closed). Returns null when any source is missing, disabled or tombstoned.
     */
    synchronized Derived derive(String kind, String text, String workKey, List<String> sourceIds,
                                List<String> citations, long now, int importance, boolean pinned, String layer) {
        if (!loaded) load();
        if (text == null || text.isBlank() || sourceIds == null || sourceIds.isEmpty()) return null;
        long gen = generation.getAsLong();
        List<String> unique = new ArrayList<>(new LinkedHashSet<>(sourceIds));
        for (String s : unique) if (!sourceAlive(s, gen)) return null;
        String wk = normalizeWorkKey(workKey);
        if (!wk.isBlank() && isTombstoned("work:" + wk)) return null;
        String idBase = kind + "|" + wk + "|" + text;
        String id = textHash16(idBase) + Integer.toHexString(text.hashCode());
        String key = id;
        if (derived.containsKey(key)) return derived.get(key);
        Derived rec = new Derived(key, kind, Rules.redact(text.strip()), wk, layer == null ? "L5" : layer, unique,
                citations == null || citations.isEmpty() ? unique : citations, now, gen, importance, pinned, 0, 0);
        derived.put(rec.id, rec);
        dirty = true;
        save();
        return rec;
    }

    /** Removes derived records that cite a source whose content was edited (the source itself stays live). */
    synchronized int invalidateDerivedFor(String sourceId, long gen, long now, String reason) {
        if (!loaded) load();
        int removed = 0;
        for (Derived r : new ArrayList<>(derived.values())) {
            if (r.sourceIds.contains(sourceId)) {
                derived.remove(r.id);
                addTombstone("derived", "derived:" + r.id, textHash16(r.text), gen, now, reason, r.workKey);
                removed++;
            }
        }
        if (removed > 0) { dirty = true; save(); }
        return removed;
    }

    /** Removes a superseded derived record without poisoning its live sources. */
    synchronized boolean retireDerived(String id, long gen, long now, String reason) {
        if (!loaded) load();
        Derived old = derived.remove(id);
        if (old == null) return false;
        addTombstone("derived", "derived:" + old.id, textHash16(old.text), gen, now, reason, old.workKey);
        dirty = true; save();
        return true;
    }

    synchronized Derived replaceDerivedKind(String kind, String workKey, String text, List<String> sourceIds,
                                            List<String> citations, long now, int importance, String layer) {
        if (!loaded) load();
        String wk = normalizeWorkKey(workKey);
        for (Derived old : new ArrayList<>(derived.values())) {
            if (old.kind.equals(kind) && old.workKey.equals(wk)) {
                derived.remove(old.id);
                addTombstone("derived", "derived:" + old.id, textHash16(old.text), generation.getAsLong(), now,
                        "derived_replaced", wk);
            }
        }
        return derive(kind, text, wk, sourceIds, citations, now, importance, false, layer);
    }

    /** Builds a cited shared-experience summary from live source snippets (at least 2). */
    synchronized Derived consolidate(String workKey, String title, List<SourceSnippet> snippets, long now) {
        if (!loaded) load();
        if (snippets == null || snippets.size() < 2) return null;
        String wk = normalizeWorkKey(workKey == null || workKey.isBlank() ? title : workKey);
        if (wk.isBlank()) return null;
        List<SourceSnippet> top = new ArrayList<>(snippets);
        top.sort((a, b) -> {
            int c = Integer.compare(b.importance(), a.importance());
            return c != 0 ? c : Long.compare(b.updated(), a.updated());
        });
        List<String> sourceIds = new ArrayList<>(), citations = new ArrayList<>();
        List<Long> chosenIds = new ArrayList<>();
        StringBuilder body = new StringBuilder("「").append(title == null || title.isBlank() ? workKey : title).append("」の共有体験の要約: ");
        int added = 0;
        for (SourceSnippet s : top) {
            if (added >= 4) break;
            String id = "entry:" + s.entryId();
            if (!sourceAlive(id, generation.getAsLong())) continue;
            String clean = Rules.redact(s.text() == null ? "" : s.text().strip().replaceAll("\\s+", " "));
            if (clean.isBlank()) continue;
            if (added > 0) body.append(" / ");
            body.append(clean, 0, Math.min(clean.length(), 110));
            chosenIds.add(s.entryId());
            added++;
        }
        if (added < 2) return null;
        // Deterministic source/citation order (by entry id) independent of importance tie-breaking.
        chosenIds.sort(Long::compareTo);
        for (long id : chosenIds) { sourceIds.add("entry:" + id); citations.add("#" + id); }
        return replaceDerivedKind("shared_digest", wk, body.toString(), sourceIds, citations, now, 78, "L5");
    }

    synchronized boolean touchDerived(String id, long now) {
        if (!loaded) load();
        Derived d = derived.get(id);
        if (d == null) return false;
        d.useCount++; d.lastUsedAt = now; dirty = true;
        return true;
    }

    synchronized Derived findDerived(String id) { if (!loaded) load(); return derived.get(id); }

    synchronized List<Derived> derivedAll() {
        if (!loaded) load();
        purgeDead(System.currentTimeMillis());
        return new ArrayList<>(derived.values());
    }

    // ------------------------------------------------------------------ entry metadata / adaptive forgetting

    synchronized Meta observeEntry(long entryId, String kind, String body, String source, int weight, int confidence,
                                   String explicitWork, long now) {
        if (!loaded) load();
        Meta m = meta.get(entryId);
        if (m == null) { m = new Meta(entryId); meta.put(entryId, m); }
        String work = explicitWork == null ? "" : explicitWork;
        if (work.isBlank()) work = extractWorkTag(body);
        if (!work.isBlank()) m.workKey = normalizeWorkKey(work);
        m.layer = m.pinned ? L6_PINNED : ("summary".equals(kind) || "project".equals(kind) || "open".equals(kind)
                ? L5_SEMANTIC : L4_LONG_EPISODIC);
        int imp = Math.max(weight * 20, "summary".equals(kind) || "project".equals(kind) ? 65 : 40);
        if ("user".equals(source)) imp = Math.min(100, imp + 10);
        m.importance = Math.max(m.importance, Math.min(100, imp));
        m.emotionalSalience = Math.max(m.emotionalSalience, Math.min(100, 30 + weight * 8 + (confidence - 100) / 5));
        m.generation = generation.getAsLong();
        dirty = true;
        return m;
    }

    static String extractWorkTag(String body) {
        if (body == null) return "";
        String marker = "作品指定「";
        int at = body.indexOf(marker);
        if (at < 0) return "";
        int from = at + marker.length();
        int end = body.indexOf('」', from);
        if (end <= from) end = Math.min(body.length(), from + 80);
        String title = body.substring(from, end).strip();
        // strip episode suffix like " 第3話"
        title = title.replaceFirst("\\s*第\\s*[0-9０-９]+\\s*[話回章]$", "").strip();
        return title;
    }

    synchronized Meta metaFor(long entryId) { if (!loaded) load(); return meta.get(entryId); }

    synchronized boolean setPinned(long entryId, boolean pinned) {
        if (!loaded) load();
        Meta m = meta.get(entryId);
        if (m == null) { m = new Meta(entryId); meta.put(entryId, m); }
        m.pinned = pinned;
        if (pinned) { m.layer = L6_PINNED; m.importance = 100; m.archived = false; }
        else if (m.layer == L6_PINNED) m.layer = L4_LONG_EPISODIC;
        dirty = true; save();
        return true;
    }

    synchronized void touchRetrieval(long entryId, long now) {
        if (!loaded) load();
        Meta m = meta.get(entryId);
        if (m == null) return;
        m.retrievalCount++; m.lastRetrievedAt = now; dirty = true;
    }

    /**
     * Hybrid adaptive retention (power-law decay + importance/emotion + bounded rehearsal + pin protection).
     * Only metadata is archived; source memories and explicit user data are never deleted by this policy.
     */
    synchronized ForgettingReport applyForgetting(long now) {
        if (!loaded) load();
        int archived = 0, retained = 0, pinned = 0;
        for (Meta m : meta.values()) {
            if (m.pinned) { m.archived = false; pinned++; retained++; continue; }
            long ageMs = m.lastRetrievedAt > 0 ? Math.max(0, now - m.lastRetrievedAt) : 30L * 86400000L;
            double ageDays = ageMs / 86400000.0;
            double retention = 0.42 * (m.importance / 100.0) + 0.22 * (m.emotionalSalience / 100.0)
                    + 0.20 * Math.pow(0.5, ageDays / 90.0) + 0.12 * Math.min(1.0, Math.log1p(m.retrievalCount) / 3.0)
                    + (m.importance >= 80 ? 0.20 : 0.0);
            if (m.importance >= 80 || ageDays < 7.0 || retention >= 0.42) { m.archived = false; retained++; }
            else { m.archived = true; archived++; }
        }
        dirty = true; save();
        return new ForgettingReport(archived, retained, pinned, derived.size());
    }

    // ------------------------------------------------------------------ search / prompt

    synchronized List<DerivedHit> search(String query, String workKey, long now, int limit) {
        if (!loaded) load();
        purgeDead(now);
        String nk = normalizeWorkKey(workKey);
        String q = query == null ? "" : query.strip();
        List<DerivedHit> hits = new ArrayList<>();
        for (Derived d : derived.values()) {
            double rel = q.isEmpty() ? 1.0 : Rules.relevance(q, d.text + " " + d.kind) / 4.0;
            if (!q.isEmpty() && rel <= 0) continue;
            double score = Math.min(1.2, rel) + 0.15 * d.importance / 100.0 + (d.pinned ? 0.15 : 0)
                    + (!nk.isBlank() && nk.equals(d.workKey) ? 0.2 : 0);
            if (d.lastUsedAt > 0 && now > d.lastUsedAt) score -= 0.1 * Math.min(1.0, (now - d.lastUsedAt) / (14.0 * 86400000L));
            if (score > 0) hits.add(new DerivedHit(d, score));
        }
        hits.sort((a, b) -> {
            int c = Double.compare(b.score, a.score);
            return c != 0 ? c : b.derived.createdAt == a.derived.createdAt ? 0 : Long.compare(b.derived.createdAt, a.derived.createdAt);
        });
        return hits.subList(0, Math.min(Math.max(1, limit), hits.size()));
    }

    /** Cited prompt block: derived records always show their source IDs; the model must not invent citations. */
    synchronized String promptContext(String query, String workKey, long now, int limit) {
        List<DerivedHit> hits = search(query, workKey, now, limit);
        if (hits.isEmpty()) return "";
        StringBuilder b = new StringBuilder("【統合記憶（出典付きの要約・内輪ネタ。出典外の記憶を捏造しない）】\n");
        for (DerivedHit h : hits) {
            Derived d = h.derived;
            b.append("#D").append(d.id).append(' ').append(kindLabel(d.kind))
                    .append(" / [出典: ").append(d.citationLabel()).append("] ")
                    .append(d.text, 0, Math.min(300, d.text.length())).append('\n');
            touchDerived(d.id, now);
        }
        return Rules.redact(b.toString().strip());
    }

    static String kindLabel(String kind) {
        return switch (kind == null ? "" : kind) {
            case "shared_digest" -> "共有体験の要約";
            case "inside_joke" -> "内輪ネタ（共有記憶の関連）";
            case "preference" -> "経験から形成した嗜好";
            case "reflection" -> "自発考察";
            case "hypothesis" -> "仮説（未確認）";
            default -> "派生記憶";
        };
    }

    synchronized String statsJson() {
        if (!loaded) load();
        int withSources = 0;
        for (Derived d : derived.values()) if (!d.sourceIds.isEmpty()) withSources++;
        return "{\"derived\":" + derived.size() + ",\"withSources\":" + withSources
                + ",\"meta\":" + meta.size() + ",\"tombstones\":" + tombstones.size()
                + ",\"pinned\":" + meta.values().stream().filter(m -> m.pinned).count() + "}";
    }

    synchronized int derivedCount() { if (!loaded) load(); return derived.size(); }
    synchronized int metaCount() { if (!loaded) load(); return meta.size(); }
    synchronized int tombstoneCount() { if (!loaded) load(); return tombstones.size(); }
    synchronized List<Tombstone> tombstones() { if (!loaded) load(); return List.copyOf(tombstones); }
}

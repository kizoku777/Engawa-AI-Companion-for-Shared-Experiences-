package dev.muse.plus;

import dev.engawa.policy.PrivacySanitizer;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import org.json.JSONArray;
import org.json.JSONObject;

/**
 * Phase 16 long-term memory ledger (no new database, no embedding model).
 *
 * <p>It stores metadata, provenance links ({@code source_ids}), derived records and deletion
 * tombstones in the existing {@code narrative} key/value table. Every derived record (summary,
 * reflection, joke, inside joke, opinion, preference, relationship, prediction, hypothesis) must
 * cite at least one live source id; deleting an entry or work transitively removes every derived
 * record that depends on it and leaves only ids / 16-hex text hashes as tombstones. Deleted text
 * hashes also block re-import of the same memory from a backup.</p>
 */
final class UnifiedMemoryLedger {
    static final String KEY = "phase16:memory:ledger";
    static final String DERIVED_PREFIX = "derived:";
    static final String ENTRY_PREFIX = "entry:";
    static final int MAX_DERIVED = 512;
    static final int MAX_TOMBSTONES = 4096;
    static final int MAX_HASHES = 4096;

    private UnifiedMemoryLedger() {}

    record Derived(String id, String kind, String text, List<String> sourceIds, String workKey,
                   long createdAt, long generation, int importance, boolean pinned,
                   long lastUsedAt, int useCount) {
        JSONObject toJson() {
            try {
                JSONArray src = new JSONArray();
                for (String s : sourceIds) src.put(s);
                return new JSONObject().put("id", id).put("kind", kind).put("text", text)
                        .put("source_ids", src).put("work_key", workKey == null ? "" : workKey)
                        .put("created_at", createdAt).put("generation", generation)
                        .put("importance", importance).put("pinned", pinned)
                        .put("last_used_at", lastUsedAt).put("use_count", useCount);
            } catch (org.json.JSONException impossible) {
                throw new IllegalStateException(impossible);
            }
        }

        static Derived fromJson(JSONObject o) {
            if (o == null) return null;
            List<String> src = new ArrayList<>();
            JSONArray arr = o.optJSONArray("source_ids");
            if (arr != null) for (int i = 0; i < arr.length(); i++) {
                String s = arr.optString(i, "").strip();
                if (!s.isEmpty()) src.add(s);
            }
            String id = o.optString("id", "");
            String text = o.optString("text", "");
            if (id.isEmpty() || text.isEmpty() || src.isEmpty()) return null;
            return new Derived(id, o.optString("kind", "summary"), text, List.copyOf(src),
                    o.optString("work_key", ""), o.optLong("created_at", 0L),
                    o.optLong("generation", 0L), Math.max(0, Math.min(100, o.optInt("importance", 50))),
                    o.optBoolean("pinned", false), o.optLong("last_used_at", 0L),
                    Math.max(0, o.optInt("use_count", 0)));
        }
    }

    static final class Data {
        long generation;
        boolean corrupt;
        final LinkedHashMap<String, Derived> derived = new LinkedHashMap<>();
        final LinkedHashSet<String> deletedSources = new LinkedHashSet<>();
        final LinkedHashSet<String> deletedHashes = new LinkedHashSet<>();
        final LinkedHashSet<String> deletedWorks = new LinkedHashSet<>();
    }

    static String canonicalSource(String raw) {
        String s = raw == null ? "" : raw.strip();
        if (s.isEmpty()) return "";
        if (s.matches("[0-9]+")) return ENTRY_PREFIX + s;
        return s;
    }

    static String hash16(String text) {
        String normalized = text == null ? "" : text.strip();
        if (normalized.isEmpty()) return "";
        return PrivacySanitizer.textHash16(normalized);
    }

    // ------------------------------------------------------------------ schema v6 SQLite backend (Store-backed)

    private static Store storeOf(NarrativeMemory.Persistence p) {
        try { return p == null ? null : p.store(); } catch (RuntimeException ignored) { return null; }
    }

    private static String storeSource(String raw) {
        String s = canonicalSource(raw);
        if (s.isEmpty()) return "";
        if (s.startsWith("entry:") || s.startsWith("derived:") || s.startsWith("event:")) return s;
        if (s.startsWith("work:")) return "work:" + MemoryKeys.workKey(s.substring(5));
        if (s.startsWith("title:")) return "work:" + MemoryKeys.workKey(s.substring(6));
        return "";
    }

    private static String dataJson(int importance, boolean pinned, long lastUsedAt, int useCount) {
        try {
            return new JSONObject().put("importance", Math.max(0, Math.min(100, importance)))
                    .put("pinned", pinned).put("last_used_at", lastUsedAt).put("use_count", Math.max(0, useCount)).toString();
        } catch (org.json.JSONException impossible) { throw new IllegalStateException(impossible); }
    }

    private static Derived fromStoreRow(JSONObject row) {
        List<String> src = new ArrayList<>();
        JSONArray arr = row.optJSONArray("source_ids");
        if (arr != null) for (int i = 0; i < arr.length(); i++) {
            String s = arr.optString(i, "").strip();
            if (!s.isEmpty()) src.add(s);
        }
        if (src.isEmpty()) return null;
        int importance = 50; boolean pinned = false; long lastUsed = 0; int useCount = 0;
        try {
            JSONObject data = new JSONObject(row.optString("data", "{}"));
            importance = Math.max(0, Math.min(100, data.optInt("importance", 50)));
            pinned = data.optBoolean("pinned", false);
            lastUsed = data.optLong("last_used_at", 0L);
            useCount = Math.max(0, data.optInt("use_count", 0));
        } catch (org.json.JSONException | RuntimeException ignored) {}
        return new Derived(Long.toString(row.optLong("id")), row.optString("kind", "summary"),
                row.optString("text", ""), List.copyOf(src), row.optString("work_key", ""),
                row.optLong("created_at", 0L), row.optLong("generation", 0L), importance, pinned, lastUsed, useCount);
    }

    private static Derived putDerivedStore(Store store, String kind, String text, List<String> sourceIds,
                                           String workKey, long now, int importance, boolean pinned) {
        if (store == null || text == null || text.isBlank() || sourceIds == null || sourceIds.isEmpty()) return null;
        String cleanText = text.strip();
        String textHash = hash16(cleanText);
        if (!textHash.isEmpty() && store.ledgerTextTombstoned(textHash)) return null;
        String work = workKey == null ? "" : workKey.strip();
        String wk = MemoryKeys.normalizeKey(work);
        if (!wk.isEmpty() && store.ledgerSourceTombstoned("work:" + wk)) return null;
        LinkedHashSet<String> sources = new LinkedHashSet<>();
        for (String raw : sourceIds) {
            String s = storeSource(raw);
            if (!s.isEmpty()) sources.add(s);
        }
        if (sources.isEmpty()) return null;
        String k = kind == null || kind.isBlank() ? "summary" : kind.strip();
        List<String> srcList = new ArrayList<>(sources);
        // Dedupe identical kind/text/source-set rows and update importance/pin metadata in place.
        for (JSONObject row : store.derivedMemories(k, wk.isEmpty() ? null : wk, "memory")) {
            if (!cleanText.equals(row.optString("text", ""))) continue;
            JSONArray arr = row.optJSONArray("source_ids");
            LinkedHashSet<String> existing = new LinkedHashSet<>();
            if (arr != null) for (int i = 0; i < arr.length(); i++) existing.add(arr.optString(i, ""));
            if (!existing.equals(sources)) continue;
            Derived prev = fromStoreRow(row);
            if (prev == null) continue;
            int imp = Math.max(0, Math.min(100, importance));
            boolean pin = prev.pinned() || pinned;
            long lastUsed = prev.lastUsedAt();
            int useCount = prev.useCount();
            store.updateDerivedData(row.optLong("id"), cleanText, dataJson(imp, pin, lastUsed, useCount));
            return new Derived(prev.id(), prev.kind(), cleanText, prev.sourceIds(), prev.workKey(), prev.createdAt(),
                    prev.generation(), imp, pin, lastUsed, useCount);
        }
        long id = store.addDerivedWithData(store.deletionGeneration(), k, "memory", wk, cleanText, srcList,
                dataJson(importance, pinned, 0L, 0));
        if (id <= 0) return null;
        return new Derived(Long.toString(id), k, cleanText, List.copyOf(srcList), wk, now,
                store.deletionGeneration(), Math.max(0, Math.min(100, importance)), pinned, 0L, 0);
    }

    static Data load(NarrativeMemory.Persistence p) {
        Data d = new Data();
        if (p == null) return d;
        String raw = null;
        try { raw = p.read(KEY); } catch (RuntimeException ignored) {}
        if (raw == null || raw.isBlank()) return d;
        try {
            JSONObject o = new JSONObject(raw);
            d.generation = Math.max(0L, o.optLong("generation", 0L));
            JSONArray arr = o.optJSONArray("derived");
            if (arr != null) for (int i = 0; i < arr.length(); i++) {
                Derived item = Derived.fromJson(arr.optJSONObject(i));
                if (item != null) d.derived.put(item.id(), item);
            }
            readSet(o.optJSONArray("deleted_sources"), d.deletedSources);
            readSet(o.optJSONArray("deleted_hashes"), d.deletedHashes);
            readSet(o.optJSONArray("deleted_works"), d.deletedWorks);
        } catch (Exception corrupt) {
            // Fail closed for creation; tombstones that cannot be read are treated as absent rather than
            // crashing the caller. Store-level deletion markers remain the durable privacy boundary.
            Data bad = new Data();
            bad.corrupt = true;
            return bad;
        }
        return d;
    }

    private static void readSet(JSONArray arr, LinkedHashSet<String> out) {
        if (arr == null) return;
        for (int i = 0; i < arr.length(); i++) {
            String s = arr.optString(i, "").strip();
            if (!s.isEmpty()) out.add(s);
        }
    }

    static void save(NarrativeMemory.Persistence p, Data d) {
        if (p == null || d == null) return;
        try {
            JSONObject o = new JSONObject();
            o.put("v", 1);
            o.put("generation", d.generation);
            JSONArray arr = new JSONArray();
            for (Derived item : d.derived.values()) arr.put(item.toJson());
            o.put("derived", arr);
            o.put("deleted_sources", new JSONArray(d.deletedSources));
            o.put("deleted_hashes", new JSONArray(d.deletedHashes));
            o.put("deleted_works", new JSONArray(d.deletedWorks));
            p.write(KEY, o.toString());
        } catch (Exception ignored) {
            // Storage failures must not crash observation; ledger stays safe (missing records fail closed).
        }
    }

    static void clear(NarrativeMemory.Persistence p) {
        if (storeOf(p) != null) return; // Store.clearAll / wipe clears the schema v6 derived tables itself
        if (p == null) return;
        try { p.delete(KEY); } catch (RuntimeException ignored) {}
    }

    private static void trim(LinkedHashSet<String> set, int max) {
        while (set.size() > max) set.remove(set.iterator().next());
    }

    private static void trimDerived(Data d) {
        while (d.derived.size() > MAX_DERIVED) {
            String drop = null;
            for (Derived item : d.derived.values()) {
                if (!item.pinned()) { drop = item.id(); break; }
            }
            if (drop == null) drop = d.derived.keySet().iterator().next();
            d.derived.remove(drop);
        }
    }

    /**
     * Adds a derived record only when it has at least one canonical live source. Returns null for
     * missing sources, tombstoned sources/text or blank text. Identical records are de-duplicated.
     */
    static Derived putDerived(NarrativeMemory.Persistence p, String kind, String text, List<String> sourceIds,
                              String workKey, long now, int importance, boolean pinned) {
        Store store = storeOf(p);
        if (store != null) return putDerivedStore(store, kind, text, sourceIds, workKey, now, importance, pinned);
        if (p == null || text == null || text.isBlank() || sourceIds == null || sourceIds.isEmpty()) return null;
        LinkedHashSet<String> sources = new LinkedHashSet<>();
        for (String raw : sourceIds) {
            String s = canonicalSource(raw);
            if (!s.isEmpty()) sources.add(s);
        }
        if (sources.isEmpty()) return null;
        Data d = load(p);
        if (d.corrupt) return null;
        String cleanText = text.strip();
        String textHash = hash16(cleanText);
        for (String s : sources) if (d.deletedSources.contains(s)) return null;
        if (!textHash.isEmpty() && d.deletedHashes.contains(textHash)) return null;
        String work = workKey == null ? "" : workKey.strip();
        if (!work.isEmpty() && (d.deletedWorks.contains(work) || d.deletedSources.contains("work:" + work))) return null;
        String id = "d_" + sha256(kind + "|" + cleanText + "|" + String.join(",", sources)).substring(0, 16);
        Derived existing = d.derived.get(id);
        if (existing != null) {
            Derived updated = new Derived(id, existing.kind(), existing.text(), existing.sourceIds(), work,
                    existing.createdAt(), d.generation, Math.max(0, Math.min(100, importance)),
                    existing.pinned() || pinned, existing.lastUsedAt(), existing.useCount());
            d.derived.put(id, updated);
            save(p, d);
            return updated;
        }
        Derived record = new Derived(id, kind == null || kind.isBlank() ? "summary" : kind.strip(), cleanText,
                List.copyOf(sources), work, now, d.generation, Math.max(0, Math.min(100, importance)), pinned,
                0L, 0);
        d.derived.put(id, record);
        trimDerived(d);
        save(p, d);
        return record;
    }

    /** Returns derived records whose sources and text are still alive; dangling records are purged. */
    static List<Derived> liveDerived(NarrativeMemory.Persistence p, long now) {
        Store store = storeOf(p);
        if (store != null) {
            List<Derived> out = new ArrayList<>();
            for (JSONObject row : store.derivedMemories(null, null, "memory")) {
                Derived d = fromStoreRow(row);
                if (d != null) out.add(d);
            }
            out.sort(Comparator.comparing((Derived x) -> !x.pinned())
                    .thenComparing(Comparator.comparingInt(Derived::importance).reversed())
                    .thenComparing(Comparator.comparingLong(Derived::createdAt).reversed()));
            return out;
        }
        Data d = load(p);
        if (d.corrupt) return List.of();
        if (sanitize(d)) save(p, d);
        List<Derived> out = new ArrayList<>(d.derived.values());
        out.sort(Comparator.comparing((Derived x) -> !x.pinned())
                .thenComparing(Comparator.comparingInt(Derived::importance).reversed())
                .thenComparing(Comparator.comparingLong(Derived::createdAt).reversed()));
        return out;
    }

    /** Removes records with tombstoned sources/hash/work or a dangling derived source. */
    private static boolean sanitize(Data d) {
        boolean changed = false;
        boolean again = true;
        while (again) {
            again = false;
            List<String> drop = new ArrayList<>();
            for (Derived r : d.derived.values()) {
                boolean dead = d.deletedWorks.contains(r.workKey());
                if (!dead) for (String s : r.sourceIds()) {
                    if (d.deletedSources.contains(s)) { dead = true; break; }
                    if (s.startsWith(DERIVED_PREFIX) && !d.derived.containsKey(s.substring(DERIVED_PREFIX.length()))) {
                        dead = true; break;
                    }
                }
                if (!dead && d.deletedHashes.contains(hash16(r.text()))) dead = true;
                if (dead) drop.add(r.id());
            }
            for (String id : drop) { d.derived.remove(id); changed = true; again = true; }
        }
        return changed;
    }

    /** Propagates a set of newly deleted sources/hashes transitively through derived records. */
    private static int propagate(Data d, Set<String> newSources, Set<String> newHashes) {
        for (String s : newSources) if (s != null && !s.isBlank()) d.deletedSources.add(s.strip());
        for (String h : newHashes) if (h != null && !h.isBlank()) d.deletedHashes.add(h);
        trim(d.deletedSources, MAX_TOMBSTONES);
        trim(d.deletedHashes, MAX_HASHES);
        int removed = 0;
        boolean changed = true;
        while (changed) {
            changed = false;
            List<Derived> drop = new ArrayList<>();
            for (Derived r : d.derived.values()) {
                boolean dead = d.deletedWorks.contains(r.workKey());
                if (!dead) for (String s : r.sourceIds()) if (d.deletedSources.contains(s)) { dead = true; break; }
                if (!dead && d.deletedHashes.contains(hash16(r.text()))) dead = true;
                if (dead) drop.add(r);
            }
            for (Derived r : drop) {
                d.derived.remove(r.id());
                d.deletedSources.add(DERIVED_PREFIX + r.id());
                String h = hash16(r.text());
                if (!h.isEmpty()) d.deletedHashes.add(h);
                removed++;
                changed = true;
            }
            trim(d.deletedSources, MAX_TOMBSTONES);
            trim(d.deletedHashes, MAX_HASHES);
        }
        return removed;
    }

    /** Deletes one Store entry: tombstone its id + text hash and remove every dependent derived record. */
    static int onEntryDeleted(NarrativeMemory.Persistence p, long entryId, String text, long now) {
        Store store = storeOf(p);
        if (store != null) {
            if (entryId > 0 && store.memoryRow(entryId) != null) {
                try { store.delete(entryId); } catch (RuntimeException ignored) {}
            }
            return 0; // Store.delete already records the entry tombstone and erases the derived closure
        }
        if (p == null || entryId <= 0) return 0;
        Data d = load(p);
        d.generation = Math.max(d.generation + 1, 1);
        LinkedHashSet<String> src = new LinkedHashSet<>();
        src.add(ENTRY_PREFIX + entryId);
        LinkedHashSet<String> hashes = new LinkedHashSet<>();
        String h = hash16(text);
        if (!h.isEmpty()) hashes.add(h);
        int removed = propagate(d, src, hashes);
        save(p, d);
        return removed;
    }

    /** Deletes a work (title/key): removes derived records bound to it and tombstones both identifiers. */
    static int onWorkDeleted(NarrativeMemory.Persistence p, String workKey, String title, long now) {
        if (storeOf(p) != null) return 0; // Store.deleteWorkEntries already tombstones work/entries and cascades
        if (p == null) return 0;
        Data d = load(p);
        d.generation = Math.max(d.generation + 1, 1);
        LinkedHashSet<String> src = new LinkedHashSet<>();
        for (String v : new String[]{workKey, title}) {
            String s = v == null ? "" : v.strip();
            if (s.isEmpty()) continue;
            d.deletedWorks.add(s);
            src.add("work:" + s);
            src.add("title:" + s);
        }
        List<Derived> drop = new ArrayList<>();
        for (Derived r : d.derived.values()) {
            if (!r.workKey().isEmpty() && (r.workKey().equals(safe(workKey)) || r.workKey().equals(safe(title)))) {
                drop.add(r);
            }
        }
        int removed = 0;
        for (Derived r : drop) {
            if (d.derived.remove(r.id()) != null) {
                removed++;
                d.deletedSources.add(DERIVED_PREFIX + r.id());
                String h = hash16(r.text());
                if (!h.isEmpty()) d.deletedHashes.add(h);
            }
        }
        removed += propagate(d, src, Set.of());
        while (d.deletedWorks.size() > MAX_TOMBSTONES) d.deletedWorks.remove(d.deletedWorks.iterator().next());
        save(p, d);
        return removed;
    }

    /** Deletes an arbitrary source id (e.g. episodic id) and removes its derived closure. */
    static int onSourceDeleted(NarrativeMemory.Persistence p, String sourceId, String text, long now) {
        Store store = storeOf(p);
        if (store != null) return store.ledgerDeleteSource(canonicalSource(sourceId), hash16(text), "source_delete");
        if (p == null || sourceId == null || sourceId.isBlank()) return 0;
        Data d = load(p);
        d.generation = Math.max(d.generation + 1, 1);
        LinkedHashSet<String> src = new LinkedHashSet<>();
        src.add(canonicalSource(sourceId));
        LinkedHashSet<String> hashes = new LinkedHashSet<>();
        String h = hash16(text);
        if (!h.isEmpty()) hashes.add(h);
        int removed = propagate(d, src, hashes);
        save(p, d);
        return removed;
    }

    /** Full wipe: removes ledger data entirely (SQLite wipe already deletes narrative rows). */
    static void onStoreCleared(NarrativeMemory.Persistence p) {
        if (storeOf(p) != null) return;
        clear(p);
    }

    static boolean isTextDeleted(NarrativeMemory.Persistence p, String text) {
        String h = hash16(text);
        if (h.isEmpty()) return false;
        Store store = storeOf(p);
        if (store != null) return store.ledgerTextTombstoned(h);
        return load(p).deletedHashes.contains(h);
    }

    static boolean isSourceDeleted(NarrativeMemory.Persistence p, String sourceId) {
        String s = canonicalSource(sourceId);
        if (s.isEmpty()) return false;
        Store store = storeOf(p);
        if (store != null) return store.ledgerSourceTombstoned(s);
        return load(p).deletedSources.contains(s);
    }

    static Set<String> deletedSources(NarrativeMemory.Persistence p) {
        Store store = storeOf(p);
        if (store != null) {
            LinkedHashSet<String> out = new LinkedHashSet<>();
            for (JSONObject t : store.deletionTombstones()) {
                String target = t.optString("target_id", "");
                if (!target.isEmpty() && !"all".equals(target)) out.add(target);
            }
            return out;
        }
        return new LinkedHashSet<>(load(p).deletedSources);
    }

    /** Replacement used by Store/CompanionMemory tests to prove derived data cannot bypass deletion. */
    static int derivedCount(NarrativeMemory.Persistence p) {
        Store store = storeOf(p);
        if (store != null) return store.derivedMemories(null, null, "memory").size();
        return load(p).derived.size();
    }

    static String summaryJson(NarrativeMemory.Persistence p) {
        Store store = storeOf(p);
        if (store != null) {
            int tombstones = store.deletionTombstones().size();
            return "{\"generation\":" + store.deletionGeneration() + ",\"derived\":"
                    + store.derivedMemories(null, null, "memory").size() + ",\"deletedSources\":" + tombstones
                    + ",\"deletedHashes\":" + tombstones + ",\"backend\":\"schema_v6\"}";
        }
        Data d = load(p);
        return "{\"generation\":" + d.generation + ",\"derived\":" + d.derived.size()
                + ",\"deletedSources\":" + d.deletedSources.size() + ",\"deletedHashes\":" + d.deletedHashes.size() + "}";
    }

    private static String safe(String s) { return s == null ? "" : s.strip(); }

    private static String sha256(String s) {
        try {
            MessageDigest md = MessageDigest.getInstance("SHA-256");
            byte[] out = md.digest((s == null ? "" : s).getBytes(StandardCharsets.UTF_8));
            StringBuilder b = new StringBuilder(out.length * 2);
            for (byte v : out) b.append(String.format(Locale.ROOT, "%02x", v & 0xff));
            return b.toString();
        } catch (Exception impossible) {
            throw new IllegalStateException(impossible);
        }
    }
}

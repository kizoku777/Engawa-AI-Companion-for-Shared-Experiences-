package dev.muse.plus;

import android.content.Context;
import dev.engawa.episodic.AndroidSqliteStore;
import dev.engawa.episodic.ContextSignal;
import dev.engawa.episodic.EngineConfig;
import dev.engawa.episodic.EngineStats;
import dev.engawa.episodic.EpisodicMemoryEngine;
import dev.engawa.episodic.MemoryRecord;
import dev.engawa.episodic.MemoryStore;
import dev.engawa.episodic.RecallHit;
import dev.engawa.episodic.RecallQuery;
import dev.engawa.episodic.RecallResult;
import dev.engawa.episodic.RelationshipProfile;
import dev.engawa.episodic.RememberRequest;
import dev.engawa.episodic.RememberResult;
import dev.engawa.episodic.TopicSuggestion;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.Callable;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import org.json.JSONArray;
import org.json.JSONObject;

/**
 * Phase 10 unified memory facade. Owns one single-writer worker for the episodic memory engine over
 * {@link AndroidSqliteStore}, mirrors existing Store memory rows into it (transactional, resumable migration and
 * incremental changes), keeps the legacy {@link Store#memoryArchive()} path connected, and lets every surface
 * (person tab, memories tab, chat, co-viewing) use the same store.
 *
 * Search backend is selectable: "legacy" (Phase 9 MemoryArchive + Store.related, default until independent
 * evaluation passes), "episodic" (new engine), or "shadow" (returns legacy while recording comparison metrics).
 */
final class CompanionMemory {
    static final String PREF_MODE = "memorySearchMode";
    static final String MODE_LEGACY = "legacy", MODE_EPISODIC = "episodic", MODE_SHADOW = "shadow";
    // Keep user-facing Japanese messages as single UTF-8 constants so encoding regressions are caught by JVM tests.
    static final String ABSTAIN_MESSAGE = "関連する記憶は見つからなかった（推測で補わない）";
    static final String LEGACY_USER_LABEL = "利用者の記憶";
    static final String LEGACY_AI_LABEL = "Engawaの推測（未確認）";

    private static CompanionMemory instance;

    static synchronized CompanionMemory get(Context context) {
        if (instance == null) instance = new CompanionMemory(Store.get(context), AndroidSqliteStore.DEFAULT_DB);
        return instance;
    }

    /** Test/recovery constructor; normal runtime uses {@link #get(Context)}. */
    CompanionMemory(Store store, String dbName) {
        this.store = store;
        this.dbName = dbName;
        this.worker = Executors.newSingleThreadExecutor(r -> {
            Thread t = new Thread(r, "companion-memory");
            t.setDaemon(true);
            return t;
        });
        store.memorySink(new Store.MemorySink() {
            @Override public void onEntryChanged(long id) {
                long epoch = store.clearEpoch();
                worker.execute(() -> { if (store.clearEpoch() == epoch) mirrorEntry(id); });
            }
            @Override public void onEntryDeleted(long id) {
                long epoch = store.clearEpoch();
                worker.execute(() -> {
                    if (store.clearEpoch() != epoch) return;
                    removeEntry(id);
                    processPendingDeletions();
                });
            }
            @Override public void onCleared() {
                long epoch = store.clearEpoch();
                long generation = safeEpisodeWipeGeneration();
                wipePending = true;
                worker.execute(() -> { if (store.clearEpoch() == epoch) eraseAllInternal(generation); });
            }
            @Override public void onClearedSynchronously(long generation) {
                wipePending = true;
                eraseAllDirect(generation);
            }
            @Override public void onDeletionPending(long generation, String title, String workKey, long[] entryIds) {
                long epoch = store.clearEpoch();
                worker.execute(() -> { if (store.clearEpoch() == epoch) processPendingDeletions(); });
            }
        });
        worker.execute(this::initIfNeeded);
    }

    private final Store store;
    private final String dbName;
    private final ExecutorService worker;
    private final Object initLock = new Object();
    private volatile AndroidSqliteStore episodicStore;
    private volatile EpisodicMemoryEngine engine;
    private volatile boolean ready;
    private volatile boolean wipePending;
    private volatile String lastError = "";
    private Map<Long, Long> entryMap = new LinkedHashMap<>();
    private volatile String relationshipCache = "";
    private volatile String engineCache = "";

    // shadow comparison metrics (numbers only; no memory text)
    private long shadowQueries, shadowEpisodicHits, shadowLegacyHits, shadowTopAgree, shadowEpisodicOnly;
    private long shadowAbstentions, shadowGroundingAbstentions;
    private long shadowLastEpisodicNanos, shadowLastLegacyNanos;
    private volatile String lastAbstainReason = "";

    // ------------------------------------------------------------------ backend selection

    String searchMode() {
        String raw = store.text(PREF_MODE, MODE_LEGACY);
        return MODE_EPISODIC.equals(raw) || MODE_SHADOW.equals(raw) ? raw : MODE_LEGACY;
    }

    void setSearchMode(String mode) {
        String value = MODE_EPISODIC.equals(mode) || MODE_SHADOW.equals(mode) ? mode : MODE_LEGACY;
        store.prefs.edit().putString(PREF_MODE, value).apply();
    }

    // ------------------------------------------------------------------ engine lifecycle / migration

    private void initIfNeeded() {
        try { ensureEngine(); } catch (RuntimeException failed) { lastError = "init: " + failed.getMessage(); }
    }

    private EpisodicMemoryEngine ensureEngine() {
        EpisodicMemoryEngine current = engine;
        if (current != null && ready) return current;
        synchronized (initLock) {
            if (engine != null && ready) return engine;
            AndroidSqliteStore st = episodicStore;
            if (st == null) {
                st = new AndroidSqliteStore(store.context(), dbName);
                episodicStore = st;
            }
            // PS-02/PS-15 startup recovery: a durable full-wipe marker wins over rows already on disk. Erase the
            // episodic DB BEFORE constructing the engine, so no constructor warm-load can make deleted memories
            // recallable. Store-side state/prefs were already recovered by Store on open.
            long wipeGen = store.episodeWipeGeneration();
            if (wipeGen > 0) {
                wipePending = true;
                st.eraseAll();
                entryMap = new LinkedHashMap<>();
            }
            // Connect the Phase 9 legacy archive to the live runtime at the same time (previously tests-only).
            try { store.memoryArchive(); } catch (RuntimeException ignored) {}
            EngineConfig cfg = new EngineConfig();
            // Phase 11 Stage 2: frozen reranker weights ship as a tiny asset (~1.4 KB), copied once to filesDir.
            try {
                java.io.File dst = new java.io.File(store.context().getFilesDir(), "stage2_reranker_weights.json");
                if (!dst.isFile() || dst.length() == 0) {
                    try (java.io.InputStream in = store.context().getAssets().open("stage2_reranker_weights.json");
                         java.io.FileOutputStream out = new java.io.FileOutputStream(dst)) {
                        byte[] buf = new byte[4096];
                        int n;
                        while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
                    }
                }
                if (dst.isFile() && dst.length() > 0) cfg.rerankerWeightsFile = dst.getAbsolutePath();
            } catch (Exception ignored) { /* fall back to LightweightReranker defaults */ }
            EpisodicMemoryEngine eng = new EpisodicMemoryEngine(st, cfg);
            boolean migrationOk = true;
            try {
                LegacyMemoryMigrator.Result res = LegacyMemoryMigrator.migrate(st, eng,
                        store.rows("memory", 10000), System.currentTimeMillis(), null);
                entryMap = new LinkedHashMap<>(res.mapping());
            } catch (Exception migrationFailed) {
                migrationOk = false;
                // The transaction was rolled back. Discard the in-memory engine state created inside it and reload
                // only committed rows so the next retry (restart or explicit retry) starts clean.
                try { eng.close(); } catch (Exception ignored) {}
                eng = new EpisodicMemoryEngine(st, cfg);
                lastError = "migration: " + migrationFailed.getMessage();
            }
            // Pending work/entry tombstones and any mapping entry whose Store row is gone are applied before the
            // engine is exposed as ready. If this fails, ready stays false and callers fail closed.
            applyPendingDeletions(eng, true);
            // A clearAll may have committed its durable marker while this engine was being built/migrated. The
            // Store rows are already gone, so wipe anything that migration copied from an earlier snapshot.
            long lateWipe = store.episodeWipeGeneration();
            if (lateWipe > 0) {
                eng.eraseAll();
                entryMap = new LinkedHashMap<>();
                if (migrationOk) store.completeEpisodeWipe(lateWipe);
            }
            engine = eng;
            wipePending = store.episodeWipeGeneration() > 0;
            ready = true;
            refreshCaches(eng, System.currentTimeMillis());
            return eng;
        }
    }

    /**
     * Fail-closed gate used by recall/prompt/write paths: settles durable wipe/work/entry tombstones before any
     * read or write, and never returns a usable engine while a wipe is still pending.
     */
    private EpisodicMemoryEngine engineForUse() {
        EpisodicMemoryEngine eng = ensureEngine();
        long wipeGen = store.episodeWipeGeneration();
        if (wipeGen > 0) {
            wipePending = true;
            store.recoverPendingFullWipe(wipeGen);
            synchronized (eng) { eng.eraseAll(); }
            entryMap = new LinkedHashMap<>();
            relationshipCache = "";
            engineCache = "";
            store.completeEpisodeWipe(wipeGen);
            refreshCaches(eng, System.currentTimeMillis());
        }
        if (!store.pendingWorkDeletes().isEmpty() || !store.pendingEntryDeletes().isEmpty()) {
            applyPendingDeletions(eng, false);
            refreshCaches(eng, System.currentTimeMillis());
        }
        wipePending = store.episodeWipeGeneration() > 0;
        return eng;
    }

    private long safeEpisodeWipeGeneration() {
        try { return store.episodeWipeGeneration(); } catch (RuntimeException unreadable) { return 0L; }
    }

    /**
     * Applies durable work/entry tombstones to the episodic engine and clears each marker only after successful
     * physical deletion. Also reconciles legacy mapping rows whose Store row disappeared (PS-02/PS-08).
     */
    private void applyPendingDeletions(EpisodicMemoryEngine eng, boolean reconcile) {
        if (eng == null) throw new IllegalStateException("episodic engine unavailable during deletion recovery");
        Map<Long, Long> map = LegacyMemoryMigrator.loadMapping(eng.store());
        boolean mapChanged = false;
        long now = System.currentTimeMillis();
        for (Store.EntryDelete marker : store.pendingEntryDeletes()) {
            Long episodicId = map.remove(marker.entryId());
            if (episodicId != null) {
                deleteMapped(eng, episodicId);
                mapChanged = true;
            }
            store.completeEntryDelete(marker.generation());
        }
        for (Store.WorkDelete marker : store.pendingWorkDeletes()) {
            for (long entryId : marker.entryIds()) {
                Long episodicId = map.remove(entryId);
                if (episodicId != null) {
                    deleteMapped(eng, episodicId);
                    mapChanged = true;
                }
            }
            if (marker.title() != null && !marker.title().isBlank()) eng.deleteWork(marker.title(), now);
            if (marker.workKey() != null && !marker.workKey().isBlank()) eng.deleteWork(marker.workKey(), now);
            store.completeWorkDelete(marker.generation());
        }
        if (reconcile) {
            for (Long entryId : new ArrayList<>(map.keySet())) {
                JSONObject row = store.memoryRow(entryId);
                if (row == null || row.optLong("disabled", 0) != 0 || row.optString("body", "").isBlank()) {
                    Long episodicId = map.remove(entryId);
                    if (episodicId != null) deleteMapped(eng, episodicId);
                    mapChanged = true;
                }
            }
        }
        if (mapChanged) {
            MemoryStore ms = eng.store();
            ms.putMeta(LegacyMemoryMigrator.META_MAP, LegacyMemoryMigrator.mappingJson(map));
        }
        entryMap = map;
    }

    /** Synchronous physical episodic erase for Store.clearAll, even when the worker is blocked. */
    private void eraseAllDirect(long generation) {
        EpisodicMemoryEngine eng = engine;
        if (eng != null) {
            synchronized (eng) { eng.eraseAll(); }
        } else {
            AndroidSqliteStore st = episodicStore;
            boolean temporary = st == null;
            if (temporary) st = new AndroidSqliteStore(store.context(), dbName);
            try { st.eraseAll(); } finally { if (temporary) { try { st.close(); } catch (RuntimeException ignored) {} } }
        }
        entryMap = new LinkedHashMap<>();
        relationshipCache = "";
        engineCache = "";
        wipePending = true;
    }

    /** Explicit retry after an interrupted migration, without restarting the process. */
    void retryMigration() {
        long epoch = store.clearEpoch();
        worker.execute(() -> {
            if (store.clearEpoch() != epoch) return;
            try {
                EpisodicMemoryEngine eng = engineForUse();
                MemoryStore ms = eng.store();
                LegacyMemoryMigrator.Result res = LegacyMemoryMigrator.migrate(ms, eng,
                        store.rows("memory", 10000), System.currentTimeMillis(), null);
                entryMap = new LinkedHashMap<>(res.mapping());
                applyPendingDeletions(eng, true);
                lastError = "";
                refreshCaches(eng, System.currentTimeMillis());
            } catch (Exception failed) {
                lastError = "migration: " + failed.getMessage();
                try {
                    EpisodicMemoryEngine old = engine;
                    if (old != null) old.close();
                    engine = new EpisodicMemoryEngine(episodicStore, new EngineConfig());
                } catch (Exception ignored) {}
            }
        });
    }

    private void refreshCaches(EpisodicMemoryEngine eng, long now) {
        try {
            RelationshipProfile p = eng.relationship(now);
            StringBuilder b = new StringBuilder();
            int shown = 0;
            for (var pref : p.preferences) {
                if (shown++ >= 4) break;
                if (pref.current != null) b.append("好み: ").append(pref.topic).append(" = ")
                        .append(pref.liked ? "好き" : "苦手").append(pref.confirmed ? "（本人）" : "（推測）").append('\n');
            }
            for (var promise : p.openPromises) { if (shown++ >= 7) break; b.append("約束: ").append(clip(promise.text, 80)).append('\n'); }
            for (var work : p.works.values()) {
                if (shown++ >= 10) break;
                b.append("作品: ").append(work.work).append("（記憶 ").append(work.memoryCount).append("）\n");
            }
            relationshipCache = b.toString().strip();
            EngineStats st = eng.stats();
            engineCache = st.toJson().toString();
        } catch (RuntimeException ignored) {}
    }

    private static String clip(String text, int max) {
        if (text == null) return "";
        return text.length() <= max ? text : text.substring(0, max) + "…";
    }

    void awaitReady(long timeoutMs) throws InterruptedException {
        long deadline = System.currentTimeMillis() + Math.max(0, timeoutMs);
        while (!ready && System.currentTimeMillis() < deadline) Thread.sleep(10);
        // Drain any queued mirror work so callers observe a consistent state.
        try { worker.submit(() -> { }).get(Math.max(1, deadline - System.currentTimeMillis()), TimeUnit.MILLISECONDS); }
        catch (Exception ignored) {}
    }

    private <T> T sync(Callable<T> task, T fallback, long timeoutMs) {
        try {
            Future<T> f = worker.submit(task);
            return f.get(Math.max(1, timeoutMs), TimeUnit.MILLISECONDS);
        } catch (Exception busyOrFailed) {
            return fallback;
        }
    }

    // ------------------------------------------------------------------ Store mirror (incremental)

    private void mirrorEntry(long entryId) {
        try {
            EpisodicMemoryEngine eng = ensureEngine();
            JSONObject row = store.memoryRow(entryId);
            if (row == null) { removeEntry(entryId); return; }
            Map<Long, Long> map = LegacyMemoryMigrator.loadMapping(eng.store());
            entryMap = map;
            Long existing = map.get(entryId);
            boolean disabled = row.optLong("disabled", 0) != 0 || row.optString("body", "").isBlank();
            if (disabled) {
                if (existing != null) deleteMapped(eng, existing);
                map.remove(entryId);
                saveLedgers(eng, map, entryId);
                return;
            }
            long now = System.currentTimeMillis();
            RememberRequest req = LegacyMemoryMigrator.toRequest(row, now);
            MemoryStore ms = eng.store();
            ms.begin();
            boolean ok = false;
            try {
                RememberResult res;
                if (existing != null) {
                    res = eng.correct(existing, req, now);
                } else {
                    res = eng.remember(req, now);
                }
                if (res != null && res.id > 0) map.put(entryId, res.id);
                else if (res != null && res.merged && res.mergedFromId > 0) map.put(entryId, res.mergedFromId);
                else map.remove(entryId);
                ms.putMeta(LegacyMemoryMigrator.META_MAP, LegacyMemoryMigrator.mappingJson(map));
                long upto = Math.max(LegacyMemoryMigrator.parseLong(ms.getMeta(LegacyMemoryMigrator.META_UPTOD), 0), entryId);
                ms.putMeta(LegacyMemoryMigrator.META_UPTOD, Long.toString(upto));
                ms.commit();
                ok = true;
                entryMap = map;
            } finally {
                if (!ok) {
                    ms.rollback();
                    // Recreate engine so hot in-memory state matches the rolled-back store.
                    reloadEngine();
                }
            }
            refreshCaches(engine, now);
        } catch (RuntimeException failed) {
            lastError = "mirror: " + failed.getMessage();
        }
    }

    private void removeEntry(long entryId) {
        try {
            EpisodicMemoryEngine eng = ensureEngine();
            Map<Long, Long> map = LegacyMemoryMigrator.loadMapping(eng.store());
            Long existing = map.remove(entryId);
            entryMap = map;
            if (existing == null) return;
            deleteMapped(eng, existing);
            eng.store().putMeta(LegacyMemoryMigrator.META_MAP, LegacyMemoryMigrator.mappingJson(map));
            refreshCaches(eng, System.currentTimeMillis());
        } catch (RuntimeException failed) {
            lastError = "delete: " + failed.getMessage();
        }
    }

    private void deleteMapped(EpisodicMemoryEngine eng, long episodicId) {
        MemoryStore ms = eng.store();
        ms.begin();
        boolean ok = false;
        try {
            eng.delete(episodicId, System.currentTimeMillis());
            ms.commit();
            ok = true;
        } finally {
            if (!ok) { ms.rollback(); reloadEngine(); }
        }
    }

    private void saveLedgers(EpisodicMemoryEngine eng, Map<Long, Long> map, long entryId) {
        MemoryStore ms = eng.store();
        ms.begin();
        try {
            ms.putMeta(LegacyMemoryMigrator.META_MAP, LegacyMemoryMigrator.mappingJson(map));
            long upto = Math.max(LegacyMemoryMigrator.parseLong(ms.getMeta(LegacyMemoryMigrator.META_UPTOD), 0), entryId);
            ms.putMeta(LegacyMemoryMigrator.META_UPTOD, Long.toString(upto));
            ms.commit();
        } catch (RuntimeException failed) {
            ms.rollback();
            reloadEngine();
            throw failed;
        }
    }

    private void reloadEngine() {
        try {
            EpisodicMemoryEngine old = engine;
            if (old != null) old.close();
            if (episodicStore != null) engine = new EpisodicMemoryEngine(episodicStore, new EngineConfig());
        } catch (RuntimeException failed) {
            lastError = "reload: " + failed.getMessage();
        }
    }

    private void eraseAllInternal(long generation) {
        try {
            EpisodicMemoryEngine eng = ensureEngine();
            long pending = store.episodeWipeGeneration();
            if (pending > 0) {
                synchronized (eng) { eng.eraseAll(); }
                entryMap = new LinkedHashMap<>();
                store.completeEpisodeWipe(pending);
            }
            wipePending = store.episodeWipeGeneration() > 0;
            relationshipCache = "";
            engineCache = "";
            refreshCaches(engine, System.currentTimeMillis());
        } catch (RuntimeException failed) {
            lastError = "erase: " + failed.getMessage();
            // Keep fail-closed: the durable marker (if any) stays until a later attempt succeeds.
            wipePending = true;
        }
    }

    private void processPendingDeletions() {
        try {
            EpisodicMemoryEngine eng = engineForUse();
            refreshCaches(eng, System.currentTimeMillis());
        } catch (RuntimeException failed) {
            lastError = "delete: " + failed.getMessage();
        }
    }

    private boolean wipeBlocked() {
        if (wipePending) return true;
        try { return store.episodeWipeGeneration() > 0; } catch (RuntimeException unreadable) { return true; }
    }

    // ------------------------------------------------------------------ writes from runtime paths

    /**
     * Pure consent gate for runtime episodic writes (Android-free and JVM-testable). Automatic screen-derived
     * memories require the narrativeMemory consent; automatic turns require the history consent. Explicit saves
     * from the chat panel's local switch are already consented, but blank or confidential text is never retained.
     */
    static boolean retainWrite(boolean explicit, boolean narrativeMemory, boolean history,
                               boolean screenDerived, String text) {
        if (text == null || text.isBlank()) return false;
        if (Rules.confidential(text)) return false;
        if (explicit) return true;
        return screenDerived ? narrativeMemory : history;
    }

    /** Screen-derived categories per the retention contract: scene turns, OBSERVED provenance, SHARED_EXPERIENCE. */
    static boolean screenDerived(String layer, MemoryRecord.Provenance provenance, String speaker) {
        if ("scene".equalsIgnoreCase(speaker)) return true;
        if (provenance == MemoryRecord.Provenance.OBSERVED) return true;
        return layer != null && "SHARED_EXPERIENCE".equalsIgnoreCase(layer);
    }

    void observeTurn(String speaker, String text, long at, String work, String personId) {
        observeTurn(speaker, text, at, work, personId, false);
    }

    /** Explicit chat-panel save (its local "会話を残す" switch is ON); does not consult/change global history. */
    void observeTurnExplicit(String speaker, String text, long at, String work, String personId) {
        observeTurn(speaker, text, at, work, personId, true);
    }

    private void observeTurn(String speaker, String text, long at, String work, String personId, boolean explicit) {
        final boolean screenText = screenDerived(null, null, speaker);
        if (!retainWrite(explicit, store.flag("narrativeMemory"), store.flag("history"), screenText, text)) return;
        final long epoch = store.clearEpoch();
        final String safeText = Rules.redact(text);
        if (safeText.isBlank()) return;
        worker.execute(() -> {
            if (store.clearEpoch() != epoch) return;
            if (!retainWrite(explicit, store.flag("narrativeMemory"), store.flag("history"), screenText, text)) return;
            try {
                EpisodicMemoryEngine eng = engineForUse();
                eng.observeTurn(speaker, safeText, at, work, personId);
                eng.noteWorking("turn", safeText, at);
            } catch (RuntimeException failed) { lastError = "turn: " + failed.getMessage(); }
        });
    }

    /** Durable memory recorded directly by a runtime path (co-viewing, chat, user feedback). */
    long remember(String layer, String text, MemoryRecord.Provenance provenance, String work, String person, String personId,
                  int importance, int confidence, String slotKey, String slotValue, long mediaMs, long now,
                  String sourceRef) {
        return remember(layer, text, provenance, work, person, personId, importance, confidence, slotKey, slotValue,
                mediaMs, now, sourceRef, false);
    }

    /** Explicit chat-panel save (its local "会話を残す" switch is ON); does not consult/change global history. */
    long rememberExplicit(String layer, String text, MemoryRecord.Provenance provenance, String work, String person,
                          String personId, int importance, int confidence, String slotKey, String slotValue,
                          long mediaMs, long now, String sourceRef) {
        return remember(layer, text, provenance, work, person, personId, importance, confidence, slotKey, slotValue,
                mediaMs, now, sourceRef, true);
    }

    private long remember(String layer, String text, MemoryRecord.Provenance provenance, String work, String person,
                          String personId, int importance, int confidence, String slotKey, String slotValue,
                          long mediaMs, long now, String sourceRef, boolean explicit) {
        final boolean screenText = screenDerived(layer, provenance, null);
        if (!retainWrite(explicit, store.flag("narrativeMemory"), store.flag("history"), screenText, text)) return -1;
        final long epoch = store.clearEpoch();
        final String safeText = Rules.redact(text);
        final String safeSlot = slotValue == null ? null : Rules.redact(slotValue);
        if (safeText.isBlank()) return -1;
        try {
            return worker.submit(() -> {
                if (store.clearEpoch() != epoch) return -1L;
                if (!retainWrite(explicit, store.flag("narrativeMemory"), store.flag("history"), screenText, text))
                    return -1L;
                EpisodicMemoryEngine eng = engineForUse();
                RememberRequest req = RememberRequest.of(toLayer(layer), safeText, provenance)
                        .importance(importance).confidence(confidence).work(work).person(person, personId)
                        .slot(slotKey, safeSlot).mediaMs(mediaMs).sourceRef(sourceRef).allowMerge(true);
                RememberResult res = eng.remember(req, now);
                refreshCaches(eng, now);
                return res == null ? -1L : res.id;
            }).get(250, TimeUnit.MILLISECONDS);
        } catch (Exception failed) {
            lastError = "remember: " + failed.getMessage();
            return -1;
        }
    }

    private static MemoryRecord.Layer toLayer(String layer) {
        if (layer == null) return MemoryRecord.Layer.EPISODIC;
        try { return MemoryRecord.Layer.valueOf(layer.toUpperCase(java.util.Locale.ROOT)); }
        catch (RuntimeException unknown) { return MemoryRecord.Layer.EPISODIC; }
    }

    void focusWorking(long memoryId, long at) {
        final long epoch = store.clearEpoch();
        worker.execute(() -> {
            if (store.clearEpoch() != epoch) return;
            try { engineForUse().focusWorking(memoryId, at); } catch (RuntimeException ignored) {}
        });
    }

    void flush() {
        final long epoch = store.clearEpoch();
        worker.execute(() -> {
            if (store.clearEpoch() != epoch) return;
            try { engineForUse().flush(); } catch (RuntimeException ignored) {}
        });
    }

    void maintain(long now) {
        final long epoch = store.clearEpoch();
        worker.execute(() -> {
            if (store.clearEpoch() != epoch) return;
            try { EpisodicMemoryEngine eng = engineForUse(); eng.maintain(now); eng.flush(); refreshCaches(eng, now); }
            catch (RuntimeException ignored) {}
        });
    }

    void forgetWork(String work, long now) {
        if (work == null || work.isBlank()) return;
        final long epoch = store.clearEpoch();
        worker.execute(() -> {
            if (store.clearEpoch() != epoch) return;
            try {
                EpisodicMemoryEngine eng = engineForUse();
                eng.deleteWork(work, now);
                refreshCaches(eng, now);
            } catch (RuntimeException failed) { lastError = "forgetWork: " + failed.getMessage(); }
        });
    }

    void deleteMemory(long episodicId, long now) {
        final long epoch = store.clearEpoch();
        worker.execute(() -> {
            if (store.clearEpoch() != epoch) return;
            try {
                EpisodicMemoryEngine eng = engineForUse();
                eng.delete(episodicId, now);
                refreshCaches(eng, now);
            } catch (RuntimeException failed) { lastError = "deleteMemory: " + failed.getMessage(); }
        });
    }

    // ------------------------------------------------------------------ recall / prompt / spontaneous

    RecallResult search(String query, String work, String personId, long now, int limit) {
        final long epoch = store.clearEpoch();
        if (wipeBlocked()) return null;
        return sync(() -> {
            if (store.clearEpoch() != epoch) return null;
            EpisodicMemoryEngine eng = engineForUse();
            RecallQuery q = RecallQuery.of(query == null ? "" : query, now).scope(work == null ? "" : work, "", personId == null ? "" : personId)
                    .limit(limit > 0 ? limit : 6).allowBrowse(query == null || query.isBlank());
            RecallResult res = eng.recall(q);
            if (res != null && res.abstained) lastAbstainReason = res.abstainReason == null ? "" : res.abstainReason;
            return res;
        }, null, 250);
    }

    /** Context string for prompts. Backend selectable (legacy default, episodic, shadow) with legacy fallback. */
    String promptContext(String query, String work, String personId, long now, int limit, String legacyFallback) {
        String base = promptContextBase(query, work, personId, now, limit, legacyFallback);
        String result = base == null ? "" : base;
        // Phase 18 schema v6 canonical context (debug opt-in) takes precedence over the retired Phase 16
        // JSON-ledger context so the two derived-memory sources are never concatenated into one prompt.
        boolean phase18Context = Phase18Flags.enabled(store, Phase18Flags.MEMORY_CONTEXT) && !wipeBlocked();
        if (phase18Context) {
            try {
                SharedExperienceMemory.PromptContext ctx = SharedExperienceMemory.context(store, query, work, now, 3, 240);
                if (!ctx.text().isBlank()) {
                    result = result.isBlank() ? ctx.text() : result.stripTrailing() + "\n" + ctx.text();
                }
            } catch (RuntimeException ignored) {}
        } else if (Phase16Flags.enabled(store, Phase16Flags.MEMORY)) {
            String derived = UnifiedMemoryIntegration.derivedContext(store, query, work, now);
            if (derived != null && !derived.isBlank()) {
                result = result.isBlank() ? derived : result.stripTrailing() + "\n" + derived;
            }
        }
        return result;
    }

    private String promptContextBase(String query, String work, String personId, long now, int limit, String legacyFallback) {
        // Fail closed while a durable full wipe is pending: never hand recalled text to a prompt.
        if (wipeBlocked()) return "";
        String mode = searchMode();
        String legacy = legacyFallback != null ? legacyFallback : legacyPrompt(query, work, now, limit);
        if (MODE_LEGACY.equals(mode)) return legacy;
        long t0 = System.nanoTime();
        RecallResult res = search(query, work, personId, now, limit);
        long episodicNanos = System.nanoTime() - t0;
        if (res == null) return legacy;
        if (MODE_SHADOW.equals(mode)) {
            recordShadow(res, legacy, episodicNanos);
            return legacy;
        }
        EpisodicMemoryEngine eng = engine;
        if (eng == null) return legacy;
        if (res.abstained) {
            lastAbstainReason = res.abstainReason == null ? "" : res.abstainReason;
            return ABSTAIN_MESSAGE;
        }
        return Rules.redact(eng.renderForPrompt(res));
    }

    private String legacyPrompt(String query, String work, long now, int limit) {
        try {
            List<SqliteMemorySearch.Hit> hits = store.searchMemories(query == null ? "" : query,
                    new SqliteMemorySearch.Filter(work == null ? "" : work, "", 0L, Long.MAX_VALUE, 0, ""),
                    Math.max(1, limit), true);
            StringBuilder b = new StringBuilder();
            for (var h : hits) {
                var item = h.doc();
                b.append('#').append("mem").append(item.id).append(' ').append(item.kind).append(" / ")
                        .append("user".equals(item.source) ? LEGACY_USER_LABEL : LEGACY_AI_LABEL).append(" / ")
                        .append(item.source).append(": ").append(clip(Rules.redact(item.body), 450)).append('\n');
            }
            return b.toString();
        } catch (RuntimeException failed) {
            return "";
        }
    }

    private void recordShadow(RecallResult res, String legacy, long episodicNanos) {
        shadowQueries++;
        shadowLastEpisodicNanos = episodicNanos;
        if (!res.hits.isEmpty()) shadowEpisodicHits++;
        if (legacy != null && !legacy.isBlank()) shadowLegacyHits++;
        if (res.abstained) {
            shadowAbstentions++;
            lastAbstainReason = res.abstainReason == null ? "" : res.abstainReason;
            if (res.abstainReason != null && res.abstainReason.startsWith("grounding:")) shadowGroundingAbstentions++;
        }
        String topEpisodic = res.hits.isEmpty() ? "" : clip(res.hits.get(0).record.text, 40);
        boolean agree = topEpisodic.isEmpty() ? legacy == null || legacy.isBlank() : legacy != null && legacy.contains(topEpisodic);
        if (agree) shadowTopAgree++;
        if (!res.hits.isEmpty() && (legacy == null || legacy.isBlank())) shadowEpisodicOnly++;
    }

    String shadowSummary() {
        return "shadow queries=" + shadowQueries + " episodicHits=" + shadowEpisodicHits + " legacyHits=" + shadowLegacyHits
                + " topAgree=" + shadowTopAgree + " episodicOnly=" + shadowEpisodicOnly
                + " abstained=" + shadowAbstentions + " groundingAbstained=" + shadowGroundingAbstentions
                + " lastEpisodicMs=" + String.format(java.util.Locale.ROOT, "%.2f", shadowLastEpisodicNanos / 1_000_000.0);
    }

    /** Numeric shadow counters for tests/diagnostics (no memory text). */
    String shadowMetricsJson() {
        return "{\"queries\":" + shadowQueries + ",\"abstained\":" + shadowAbstentions
                + ",\"groundingAbstained\":" + shadowGroundingAbstentions + "}";
    }

    /** Last grounding/abstention reason from an episodic recall (reason code only, never memory text). */
    String lastAbstainReason() { return lastAbstainReason; }

    RecallResult spontaneous(ContextSignal ctx, int limit, long now) {
        final ContextSignal signal = ctx == null ? ContextSignal.at(now) : ctx;
        if (signal.now == 0) signal.now = now;
        final long epoch = store.clearEpoch();
        if (wipeBlocked()) return null;
        return sync(() -> {
            if (store.clearEpoch() != epoch) return null;
            return engineForUse().spontaneous(signal, limit > 0 ? limit : 2);
        }, null, 250);
    }

    List<TopicSuggestion> topicCandidates(ContextSignal ctx, int limit, long now) {
        final ContextSignal signal = ctx == null ? ContextSignal.at(now) : ctx;
        if (signal.now == 0) signal.now = now;
        final long epoch = store.clearEpoch();
        if (wipeBlocked()) return List.of();
        return sync(() -> {
            if (store.clearEpoch() != epoch) return List.of();
            return engineForUse().topicCandidates(signal, limit > 0 ? limit : 3, now);
        }, List.of(), 250);
    }

    // ------------------------------------------------------------------ relationship / UI

    RelationshipProfile relationship(long now) {
        final long epoch = store.clearEpoch();
        if (wipeBlocked()) return null;
        return sync(() -> {
            if (store.clearEpoch() != epoch) return null;
            EpisodicMemoryEngine eng = engineForUse();
            RelationshipProfile p = eng.relationship(now);
            refreshCaches(eng, now);
            return p;
        }, null, 250);
    }

    String relationshipSummary() { return relationshipCache; }

    String engineStatsJson() { return engineCache; }

    String lastError() { return lastError; }

    boolean isReady() { return ready; }

    String shadowModeLabel() { return searchMode(); }

    /** Legacy archive hits for UI surfaces that still use the Phase 9 search path. */
    List<MemoryArchive.Hit> legacySearch(String query, String work, String person, long now, int limit) {
        try {
            List<SqliteMemorySearch.Hit> hits = store.searchMemories(query == null ? "" : query,
                    new SqliteMemorySearch.Filter(work == null ? "" : work, "", 0L, Long.MAX_VALUE, 0, ""),
                    Math.max(1, limit), true);
            List<MemoryArchive.Hit> out = new ArrayList<>();
            for (var h : hits) {
                var d = h.doc();
                out.add(new MemoryArchive.Hit(new MemoryArchive.Item(d.id, d.kind, d.body, d.source, d.workKey, "",
                        d.updated, d.weight, d.confidence, d.updated, d.weight * 20, false, 0), h.score(), false));
            }
            return out;
        } catch (RuntimeException failed) {
            return List.of();
        }
    }

    void close() {
        final long epoch = store.clearEpoch();
        worker.execute(() -> {
            boolean current = store.clearEpoch() == epoch;
            try {
                if (engine != null) {
                    if (current && !wipeBlocked()) engine.flush();
                    engine.close();
                }
            } catch (Exception ignored) {}
            try { if (episodicStore != null) episodicStore.close(); } catch (Exception ignored) {}
        });
        worker.shutdown();
    }
}

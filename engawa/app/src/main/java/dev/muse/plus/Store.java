package dev.muse.plus;

import android.content.ContentValues;
import android.content.Context;
import android.content.SharedPreferences;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import android.database.sqlite.SQLiteOpenHelper;
import org.json.JSONArray;
import org.json.JSONObject;
import java.util.ArrayList;
import java.util.Collection;
import java.util.Comparator;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;

final class Store extends SQLiteOpenHelper {
    private static Store instance;
    final SharedPreferences prefs;
    private final Context appContext;
    /** Phase 9: lazily created Stage 4/5 memory archive over the existing narrative table (no new DB schema). */
    private MemoryArchive archive;
    /** Phase 16 schema v6: durable SQLite term index over approved memory rows, using the same muse.db. */
    private final MemorySearchIndex searchIndex = new MemorySearchIndex();

    /** Phase 15: optional listener mirroring entry changes into the episodic memory DB. */
    interface MemorySink {
        void onEntryChanged(long id);
        void onEntryDeleted(long id);
        void onCleared();
        /** Durable full-wipe request: must erase the episodic DB synchronously (or throw). */
        default void onClearedSynchronously(long generation) {}
        /** Durable work/entry deletion marker was committed; may be applied asynchronously. */
        default void onDeletionPending(long generation, String title, String workKey, long[] entryIds) {}
    }
    private volatile MemorySink memorySink;
    void memorySink(MemorySink sink) { memorySink = sink; }

    /** Test-only failpoint: called before a deletion marker transaction commits. */
    interface DeletionFault { void beforePersist(String operation) throws Exception; }
    private volatile DeletionFault deletionFault;
    void deletionFaultHook(DeletionFault fault) { deletionFault = fault; }

    record WorkDelete(long generation, String title, String workKey, long[] entryIds) {}
    record EntryDelete(long generation, long entryId, String textHash) {}

    private static final String DELETION_TABLE = "deletion_state";
    private static final String DEL_GENERATION = "generation";
    private static final String DEL_EPISODE_WIPE = "episode_wipe_pending";
    private static final String DEL_WORK_PREFIX = "work_delete:";
    private static final String DEL_ENTRY_PREFIX = "entry_delete:";
    private static final String DEL_CONSENT_PREFIX = "consent_withdraw:";
    private static final String DEL_DERIVED_PREFIX = "derived_delete:";
    private static final String DEL_SOURCE_PREFIX = "source_delete:";
    private static final String DELETION = "CREATE TABLE IF NOT EXISTS deletion_state (key TEXT PRIMARY KEY, value TEXT NOT NULL)";
    /** Phase 16 schema v6: stable provenance, derived-memory closure and deletion tombstones. */
    private static final String DERIVED_TABLE =
            "CREATE TABLE IF NOT EXISTS derived_memories (id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, "
                    + "scope TEXT NOT NULL DEFAULT 'memory', work_key TEXT NOT NULL DEFAULT '', source_ids TEXT NOT NULL, "
                    + "generation INTEGER NOT NULL, text TEXT NOT NULL DEFAULT '', data TEXT NOT NULL DEFAULT '{}', "
                    + "created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'active')";
    private static final String DERIVED_SOURCES_TABLE =
            "CREATE TABLE IF NOT EXISTS derived_sources (source_id TEXT NOT NULL, derived_id INTEGER NOT NULL, "
                    + "PRIMARY KEY(source_id, derived_id)) WITHOUT ROWID";
    private static final String DERIVED_SOURCES_REVERSE = "CREATE INDEX IF NOT EXISTS idx_derived_sources_derived ON derived_sources(derived_id)";
    /** Real table name for SQL queries; {@link #TOMBSTONE_TABLE} is the DDL script for execSQL only. */
    private static final String TOMBSTONE_TABLE_NAME = "deletion_tombstones";
    private static final String TOMBSTONE_TABLE =
            "CREATE TABLE IF NOT EXISTS " + TOMBSTONE_TABLE_NAME + " (generation INTEGER NOT NULL, scope TEXT NOT NULL, "
                    + "target_id TEXT NOT NULL, text_hash16 TEXT NOT NULL DEFAULT '', deleted_at INTEGER NOT NULL, "
                    + "reason TEXT NOT NULL, PRIMARY KEY(generation, scope, target_id)) WITHOUT ROWID";
    private static final String TOMBSTONE_TARGET = "CREATE INDEX IF NOT EXISTS idx_deletion_tombstones_target ON " + TOMBSTONE_TABLE_NAME + "(scope, target_id)";
    private static final String TOMBSTONE_HASH = "CREATE INDEX IF NOT EXISTS idx_deletion_tombstones_hash ON " + TOMBSTONE_TABLE_NAME + "(text_hash16)";
    private static final String V6_ENTRIES_COLUMNS =
            "work_key TEXT NOT NULL DEFAULT '', event_key TEXT NOT NULL DEFAULT '', source_ids TEXT NOT NULL DEFAULT '[]', "
                    + "pinned INTEGER NOT NULL DEFAULT 0, archived INTEGER NOT NULL DEFAULT 0, "
                    + "retrieval_count INTEGER NOT NULL DEFAULT 0, last_retrieved_at INTEGER NOT NULL DEFAULT 0, "
                    + "deletion_generation INTEGER NOT NULL DEFAULT 0";
    private static boolean memoryKind(String kind) {
        return !"chat".equals(kind) && !"log".equals(kind) && !"feedback".equals(kind);
    }
    /** Phase 10 privacy audit: bumped whenever a permission/consent preference changes so caches fail closed. */
    private final java.util.concurrent.atomic.AtomicLong privacyGeneration = new java.util.concurrent.atomic.AtomicLong();
    /** E2E-003: bumped by clearAll so queued/delayed writers from the previous generation fail closed. */
    private final java.util.concurrent.atomic.AtomicLong clearEpoch = new java.util.concurrent.atomic.AtomicLong();
    /** PS-02: bumped when narrative-memory consent is withdrawn; old narrative handles fail closed. */
    private final java.util.concurrent.atomic.AtomicLong narrativeConsentEpoch = new java.util.concurrent.atomic.AtomicLong();
    long clearEpoch() { return clearEpoch.get(); }
    long narrativeConsentEpoch() { return narrativeConsentEpoch.get(); }
    static final java.util.Set<String> PRIVACY_KEYS = java.util.Set.of("allow", "deny", "ordinaryApps", "observe",
            "audioContext", "playbackWords", "yamnet", "shareContext", "observeVision", "cloudVision", "localVision",
            "ocrStaticReuse", "ocrChinese");
    long privacyGeneration() { return privacyGeneration.get(); }
    Context context() { return appContext; }

    /** Migrates existing memory rows once, flushes the gzip archive and returns the shared archive. */
    synchronized MemoryArchive memoryArchive() {
        if (archive == null) {
            List<JSONObject> rows = rows("memory", 10000);
            MemoryArchive loaded = new MemoryArchive(narrative());
            archive = loaded;
            // PS-03: an empty/wiped store must not materialize empty archive rows. A stale startup worker that
            // reaches this after delete-all used to recreate archive:meta/archive:blob keys in the cleared table.
            boolean emptyFresh = rows.isEmpty()
                    && narrative().read(MemoryArchive.BLOB) == null
                    && narrative().read(MemoryArchive.META) == null
                    && narrative().read(MemoryArchive.TOMBS) == null;
            if (!emptyFresh) {
                loaded.migrate(rows, System.currentTimeMillis());
                loaded.flush();
            }
        }
        return archive;
    }

    boolean localAudioOnly() {
        return flag("offline") || text("mode", Ai.DEFAULT_MODE).equals(Ai.DEVICE);
    }
    private static final String[] COLUMNS = {"id","kind","body","source","weight","updated","confidence","disabled",
            "work_key","event_key","source_ids","pinned","archived","retrieval_count","last_retrieved_at"};
    /** v6: schema version 6 adds stable provenance columns/tables and durable deletion tombstones. */
    static final int VERSION = 6;
    private static final String NARRATIVE = "CREATE TABLE IF NOT EXISTS narrative (key TEXT PRIMARY KEY, body TEXT NOT NULL, updated INTEGER NOT NULL)";
    // v4: one row per DeepSeek attempt (numbers only). NULL token/cost columns mean "not reported", never zero.
    private static final String USAGE = "CREATE TABLE IF NOT EXISTS api_usage (id TEXT PRIMARY KEY, at INTEGER NOT NULL, day TEXT NOT NULL, "
            + "month TEXT NOT NULL, purpose TEXT NOT NULL, model TEXT NOT NULL, outcome TEXT NOT NULL, input INTEGER, output INTEGER, "
            + "hit INTEGER, cost_micros REAL, reserved_micros INTEGER NOT NULL, price_id TEXT NOT NULL, jpy_per_usd REAL NOT NULL)";
    private static final String USAGE_INDEX = "CREATE INDEX IF NOT EXISTS api_usage_month ON api_usage(month, day)";
    static synchronized Store get(Context context) {
        if (instance == null) instance = new Store(context.getApplicationContext());
        return instance;
    }
    private Store(Context context) { this(context, "muse.db"); }
    /** Separate database names are only used by migration tests. */
    Store(Context context, String name) {
        super(context, name, null, VERSION);
        appContext = context;
        prefs = context.getSharedPreferences("muse", Context.MODE_PRIVATE);
        prefs.registerOnSharedPreferenceChangeListener((p, key) -> {
            if (key == null || PRIVACY_KEYS.contains(key)) privacyGeneration.incrementAndGet();
        });
        // PS-02/PS-15 startup recovery: if the previous process committed a full-wipe marker and died before the
        // async erase completed, finish the Store-side wipe/prefs reset and bump the generation before any UI can
        // read or write. Episodic DB recovery follows in CompanionMemory before its engine becomes ready.
        try {
            long pendingWipe = episodeWipeGeneration();
            if (pendingWipe > 0) recoverPendingFullWipe(pendingWipe);
            recoverPendingStoreMutations();
            recoverPendingConsentWithdrawals();
        } catch (RuntimeException ignored) { /* surface on first explicit read/write instead of crashing process start */ }
    }
    @Override public void onCreate(SQLiteDatabase db) {
        db.execSQL("CREATE TABLE entries (id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, body TEXT NOT NULL, "
                + "source TEXT NOT NULL, weight INTEGER NOT NULL, updated INTEGER NOT NULL, "
                + "confidence INTEGER NOT NULL DEFAULT 100, disabled INTEGER NOT NULL DEFAULT 0, "
                + V6_ENTRIES_COLUMNS + ", UNIQUE(kind,body,source))");
        db.execSQL(NARRATIVE);
        db.execSQL(USAGE);
        db.execSQL(USAGE_INDEX);
        db.execSQL(DELETION);
        ensureV6Tables(db);
    }
    @Override public void onUpgrade(SQLiteDatabase db, int oldVersion, int newVersion) {
        // v2: confidence of AI-inferred memories and a reversible "do not use" switch. Existing rows keep their data.
        // v3: one JSON row per work graph plus the relationship row "bond" (NarrativeMemory).
        // v4: per-call API usage. Earlier months stay as the totals kept in preferences (see usageBaseline).
        // v5: durable deletion generation + pending episodic/work/entry erase markers (Phase 15 PS-02/PS-03).
        // v6: stable work_key/event_key/source_ids, derived-memory source closure and durable tombstones.
        if (oldVersion < 3) db.execSQL(NARRATIVE);
        if (oldVersion < 4) { db.execSQL(USAGE); db.execSQL(USAGE_INDEX); }
        if (oldVersion < 5) db.execSQL(DELETION);
        if (oldVersion < 2) {
            db.execSQL("ALTER TABLE entries ADD COLUMN confidence INTEGER NOT NULL DEFAULT 100");
            db.execSQL("ALTER TABLE entries ADD COLUMN disabled INTEGER NOT NULL DEFAULT 0");
        }
        if (oldVersion < 6) upgradeToSix(db);
    }
    private void ensureV6Tables(SQLiteDatabase db) {
        db.execSQL(DERIVED_TABLE);
        db.execSQL(DERIVED_SOURCES_TABLE);
        db.execSQL(DERIVED_SOURCES_REVERSE);
        db.execSQL(TOMBSTONE_TABLE);
        db.execSQL(TOMBSTONE_TARGET);
        db.execSQL(TOMBSTONE_HASH);
        db.execSQL("CREATE INDEX IF NOT EXISTS idx_entries_work_key ON entries(work_key)");
        db.execSQL("CREATE INDEX IF NOT EXISTS idx_entries_event_key ON entries(event_key)");
        db.execSQL("CREATE INDEX IF NOT EXISTS idx_entries_updated ON entries(updated)");
        db.execSQL("CREATE INDEX IF NOT EXISTS idx_entries_kind_updated ON entries(kind, updated)");
        MemorySearchIndex.ensureSchema(db);
        migrateLegacyPhase16Ledger(db);
    }
    /**
     * One-time migration of the pre-v6 Phase 16 narrative ledger key (phase16:memory:ledger) into the
     * canonical schema v6 derived_memories / deletion_tombstones tables, then removes the legacy key so
     * there is no second memory ledger. Best effort: malformed entries are ignored; raw text is never
     * copied into tombstones.
     */
    private void migrateLegacyPhase16Ledger(SQLiteDatabase db) {
        try (Cursor exists = db.rawQuery("SELECT 1 FROM sqlite_master WHERE type='table' AND name='narrative'", null)) {
            if (!exists.moveToFirst()) return;
        } catch (RuntimeException ignored) { return; }
        String raw = null;
        try (Cursor c = db.query("narrative", new String[]{"body"}, "key=?", new String[]{"phase16:memory:ledger"}, null, null, null)) {
            if (c.moveToFirst()) raw = c.getString(0);
        } catch (RuntimeException ignored) { return; }
        if (raw == null) return;
        long now = System.currentTimeMillis();
        long generation = parseDeletionLong(delRead(db, DEL_GENERATION), 0L);
        try {
            JSONObject o = new JSONObject(raw);
            JSONArray hashes = o.optJSONArray("deleted_hashes");
            if (hashes != null) for (int i = 0; i < hashes.length(); i++) {
                String h = hashes.optString(i, "").trim();
                if (h.isEmpty() || h.length() > 32) continue;
                recordTombstone(db, generation, "legacy_hash", "legacy_hash:" + h, h, now, "legacy_ledger_migration");
            }
            JSONArray sources = o.optJSONArray("deleted_sources");
            if (sources != null) for (int i = 0; i < sources.length(); i++) {
                String s = sources.optString(i, "").trim();
                if (s.isEmpty()) continue;
                if (!MemoryKeys.validSourceId(s) && s.startsWith("derived:d_")) continue; // opaque legacy derived ids are not valid v6 source ids
                String prefix = s.contains(":") ? s.substring(0, s.indexOf(':')) : "source";
                if (s.contains(":")) recordTombstone(db, generation, prefix, s, "", now, "legacy_ledger_migration");
            }
            JSONArray derived = o.optJSONArray("derived");
            if (derived != null) for (int i = 0; i < derived.length(); i++) {
                JSONObject d = derived.optJSONObject(i);
                if (d == null) continue;
                String kind = d.optString("kind", "summary").strip();
                String text = Rules.redact(d.optString("text", "")).strip();
                if (kind.isEmpty() || kind.length() > 64 || text.isEmpty()) continue;
                JSONArray srcArr = d.optJSONArray("source_ids");
                List<String> srcs = new ArrayList<>();
                if (srcArr != null) for (int k = 0; k < srcArr.length(); k++) srcs.add(srcArr.optString(k, ""));
                List<String> normalized;
                try { normalized = MemoryKeys.normalizeSourceIds(srcs); } catch (IllegalArgumentException bad) { continue; }
                if (normalized.isEmpty()) continue;
                List<String> live = new ArrayList<>();
                for (String sid : normalized) {
                    if (sid.startsWith("derived:d_")) continue;
                    if (sourceLive(db, sid)) live.add(sid);
                }
                if (live.isEmpty()) continue;
                ContentValues v = new ContentValues();
                v.put("kind", kind);
                v.put("scope", "memory");
                v.put("work_key", MemoryKeys.normalizeKey(d.optString("work_key", "")));
                v.put("source_ids", MemoryKeys.jsonSourceIds(live));
                v.put("generation", generation);
                v.put("text", text.length() > 2000 ? text.substring(0, 2000) : text);
                v.put("data", new JSONObject().put("importance", Math.max(0, Math.min(100, d.optInt("importance", 60))))
                        .put("pinned", d.optBoolean("pinned", false)).toString());
                v.put("created_at", d.optLong("created_at", now));
                v.put("updated_at", now);
                v.put("status", "active");
                long id = db.insertWithOnConflict("derived_memories", null, v, SQLiteDatabase.CONFLICT_IGNORE);
                if (id <= 0) continue;
                for (String sid : live) {
                    ContentValues edge = new ContentValues();
                    edge.put("source_id", sid);
                    edge.put("derived_id", id);
                    db.insertWithOnConflict("derived_sources", null, edge, SQLiteDatabase.CONFLICT_IGNORE);
                }
            }
        } catch (Exception ignored) { /* corrupt legacy ledger: remove key below, fail closed */ }
        finally {
            try { db.delete("narrative", "key=?", new String[]{"phase16:memory:ledger"}); } catch (RuntimeException ignored) {}
        }
    }
    private static boolean hasColumn(SQLiteDatabase db, String table, String column) {
        try (Cursor c = db.rawQuery("PRAGMA table_info(" + table + ")", null)) {
            int name = c.getColumnIndex("name");
            while (c.moveToNext()) if (name >= 0 && column.equals(c.getString(name))) return true;
        }
        return false;
    }
    private static void addColumnIfMissing(SQLiteDatabase db, String table, String column, String ddl) {
        if (!hasColumn(db, table, column)) db.execSQL("ALTER TABLE " + table + " ADD COLUMN " + column + " " + ddl);
    }
    /** True when the normalized text hash was tombstoned by an explicit deletion (blocks import resurrection). */
    private static boolean isTextTombstoned(SQLiteDatabase db, String text) {
        if (text == null || text.isBlank()) return false;
        try {
            String hash = dev.engawa.policy.PrivacySanitizer.textHash16(text);
            if (hash.isEmpty()) return false;
            try (Cursor c = db.rawQuery("SELECT 1 FROM " + TOMBSTONE_TABLE_NAME + " WHERE text_hash16=? LIMIT 1", new String[]{hash})) {
                return c.moveToFirst();
            }
        } catch (RuntimeException ignored) { return false; }
    }
    /**
     * v5 -> v6 migration. All DDL and backfill run inside SQLiteOpenHelper's upgrade transaction; any
     * failure throws and rolls back, so an existing database is never dropped or partially rewritten.
     */
    private void upgradeToSix(SQLiteDatabase db) {
        addColumnIfMissing(db, "entries", "work_key", "TEXT NOT NULL DEFAULT ''");
        addColumnIfMissing(db, "entries", "event_key", "TEXT NOT NULL DEFAULT ''");
        addColumnIfMissing(db, "entries", "source_ids", "TEXT NOT NULL DEFAULT '[]'");
        addColumnIfMissing(db, "entries", "pinned", "INTEGER NOT NULL DEFAULT 0");
        addColumnIfMissing(db, "entries", "archived", "INTEGER NOT NULL DEFAULT 0");
        addColumnIfMissing(db, "entries", "retrieval_count", "INTEGER NOT NULL DEFAULT 0");
        addColumnIfMissing(db, "entries", "last_retrieved_at", "INTEGER NOT NULL DEFAULT 0");
        addColumnIfMissing(db, "entries", "deletion_generation", "INTEGER NOT NULL DEFAULT 0");
        ensureV6Tables(db);
        long generation = parseDeletionLong(delRead(db, DEL_GENERATION), 0L);
        try (Cursor c = db.rawQuery("SELECT id, body FROM entries WHERE work_key='' AND body LIKE '%作品指定「%'", null)) {
            List<long[]> ids = new ArrayList<>();
            List<String> keys = new ArrayList<>();
            while (c.moveToNext()) {
                String key = MemoryKeys.workKeyFromTaggedBody(c.getString(1));
                if (!key.isEmpty()) { ids.add(new long[]{c.getLong(0)}); keys.add(key); }
            }
            for (int i = 0; i < ids.size(); i++) {
                db.execSQL("UPDATE entries SET work_key=? WHERE id=?", new Object[]{keys.get(i), ids.get(i)[0]});
            }
        }
        db.execSQL("UPDATE entries SET deletion_generation=? WHERE deletion_generation=0 OR deletion_generation IS NULL", new Object[]{generation});
        // Backfill the durable postings index from live legacy rows inside the same migration transaction.
        MemorySearchIndex index = new MemorySearchIndex();
        try { index.rebuild(db); } finally { index.close(); }
    }
    @Override public synchronized void close() {
        searchIndex.close();
        super.close();
    }
    @Override public void onOpen(SQLiteDatabase db) {
        super.onOpen(db);
        // Idempotent schema repair for databases created/opened by an earlier build of this version
        // (e.g. missing auxiliary index tables) without touching existing rows.
        if (!db.isReadOnly()) ensureV6Tables(db);
    }
    String text(String key, String fallback) { return prefs.getString(key, fallback); }
    boolean permitted(String app) {
        return Rules.permittedPackage(app,flag("ordinaryApps")?"*":text("allow",""),text("deny",""));
    }
    boolean flag(String key) { return prefs.getBoolean(key, false); }
    int number(String key, int fallback) { return prefs.getInt(key, fallback); }

    synchronized long add(String kind, String body, String source, int weight) {
        return add(kind, body, source, weight, 100);
    }
    /** confidence is the model's own score for AI-inferred entries; user-entered rows use 100. */
    synchronized long add(String kind, String body, String source, int weight, int confidence) {
        return addDetailed(kind, body, source, weight, confidence, "", "", List.of(), false);
    }
    /**
     * Phase 16 schema v6 write path: optional stable work/event keys, stable source ids and user pin.
     * Existing callers keep the legacy signature; when workKey is omitted it is inferred only from an
     * explicit ViewingSession tag in the body. Source ids are normalized/validated and never contain raw text.
     */
    synchronized long addDetailed(String kind, String body, String source, int weight, int confidence,
                                  String workKey, String eventKey, Collection<String> sourceIds, boolean pinned) {
        return addDetailedAt(System.currentTimeMillis(), kind, body, source, weight, confidence, workKey, eventKey, sourceIds, pinned);
    }
    /** Phase 18: same as addDetailed with explicit event time (virtual long-term evaluation / imported shared experiences). */
    synchronized long addDetailedAt(long occurredAt, String kind, String body, String source, int weight, int confidence,
                                    String workKey, String eventKey, Collection<String> sourceIds, boolean pinned) {
        List<String> normalizedSources = MemoryKeys.normalizeSourceIds(sourceIds);
        String explicitWork = MemoryKeys.workKey(workKey == null ? "" : workKey);
        long at = occurredAt > 0 ? occurredAt : System.currentTimeMillis();
        long id = write(getWritableDatabase(), kind, body, source, weight, at, confidence,
                explicitWork, MemoryKeys.eventKey(eventKey), normalizedSources, pinned, 0);
        recordEntryWrite(id, kind, source, weight, confidence);
        return id;
    }
    private void recordEntryWrite(long id, String kind, String source, int weight, int confidence) {
        if (id <= 0 || !memoryKind(kind)) return;
        MemorySink sink = memorySink;
        if (sink != null) sink.onEntryChanged(id);
        if (archive != null) {
            try {
                // Use the normalized/stored body (imports are redacted) so the archive never keeps raw PII.
                JSONObject savedRow = memoryRow(id);
                String archivedBody = savedRow != null ? savedRow.optString("body", "") : "";
                archive.add(new MemoryArchive.Item(id, kind, archivedBody, source, "", "", System.currentTimeMillis(),
                        weight, confidence, System.currentTimeMillis(), weight * 20, false, 0));
                archive.flush();
            } catch (RuntimeException ignored) {}
        }
    }
    private long write(SQLiteDatabase db, String kind, String body, String source, int weight, long updated, int confidence) {
        String inferredWork = MemoryKeys.workKeyFromTaggedBody(body == null ? "" : body);
        return write(db, kind, body, source, weight, updated, confidence, inferredWork, "", List.of(), false, 0);
    }
    private long write(SQLiteDatabase db, String kind, String body, String source, int weight, long updated, int confidence,
                       String workKey, String eventKey, Collection<String> sourceIds, boolean pinned, int archived) {
        String normalized = body == null ? "" : body.strip().replaceAll("\\s+", " ");
        if (normalized.isEmpty()) return -1;
        // PS-01/PS-06: automatic logs/feedback/AI/observation rows and proactive chat must never persist
        // PII/secret text. Explicit user-authored chat/notes stay editable as typed (prompt/API boundaries redact
        // them), while imported backups are sanitized before storage. Sanitize/check before the 4000-char cap so a
        // secret cut at the boundary cannot slip through as a partial token.
        if ("import".equals(source)) {
            normalized = Rules.redact(normalized);
            if (normalized.isBlank()) return -1;
        } else if (!"user".equals(source) && Rules.confidential(normalized)) {
            return -1;
        }
        normalized = normalized.substring(0, Math.min(normalized.length(), 4000));
        if (isTextTombstoned(db, normalized)) return -1;
        String stableWork = workKey == null ? "" : MemoryKeys.workKey(workKey);
        if (stableWork.isBlank()) stableWork = MemoryKeys.workKeyFromTaggedBody(normalized);
        String stableEvent = MemoryKeys.eventKey(eventKey);
        List<String> sources = MemoryKeys.normalizeSourceIds(sourceIds);
        long generation = deletionGeneration();
        ContentValues values = new ContentValues();
        values.put("kind", kind);
        values.put("body", normalized);
        values.put("source", source);
        values.put("weight", Math.max(1, Math.min(5, weight)));
        values.put("updated", updated);
        values.put("confidence", Math.max(0, Math.min(100, confidence)));
        values.put("work_key", stableWork);
        values.put("event_key", stableEvent);
        values.put("source_ids", MemoryKeys.jsonSourceIds(sources));
        values.put("pinned", pinned ? 1 : 0);
        values.put("archived", Math.max(0, archived));
        values.put("deletion_generation", generation);
        if (!kind.equals("chat")) {
            String[] args = {kind, normalized, source};
            try (Cursor cursor = db.query("entries",
                    new String[]{"id", "work_key", "event_key", "source_ids", "pinned", "archived", "retrieval_count", "last_retrieved_at"},
                    "kind=? AND body=? AND source=?", args, null, null, null)) {
                if (cursor.moveToFirst()) {
                    long id = cursor.getLong(0);
                    ContentValues update = new ContentValues(values);
                    if (stableWork.isBlank()) update.remove("work_key");
                    if (stableEvent.isBlank()) update.remove("event_key");
                    if (sources.isEmpty()) update.remove("source_ids");
                    if (!pinned) update.remove("pinned");
                    if (archived == 0) update.remove("archived");
                    db.update("entries", update, "id=?", new String[]{Long.toString(id)});
                    if (memoryKind(kind)) searchIndex.index(db, id, normalized);
                    return id;
                }
            }
        } else {
            // Preserve repeated chat turns while keeping the uniqueness constraint for memories.
            values.put("source", source + ":" + java.util.UUID.randomUUID());
        }
        long id = db.insertOrThrow("entries", null, values);
        if (kind.equals("chat") || kind.equals("log") || kind.equals("feedback")) {
            db.execSQL("DELETE FROM entries WHERE kind=? AND id NOT IN (SELECT id FROM entries WHERE kind=? ORDER BY id DESC LIMIT 300)",
                    new Object[]{kind, kind});
        } else if (memoryKind(kind)) {
            searchIndex.index(db, id, normalized);
        }
        return id;
    }
    private static void putRow(JSONObject row, Cursor cursor) throws org.json.JSONException {
        for (int i = 0; i < COLUMNS.length; i++) {
            boolean number = i == 0 || i == 4 || i == 5 || i == 6 || i == 7 || i >= 11;
            row.put(COLUMNS[i], number ? cursor.getLong(i) : cursor.getString(i));
        }
    }
    synchronized List<JSONObject> rows(String filter, int limit) {
        ArrayList<JSONObject> result = new ArrayList<>();
        try (Cursor cursor = getReadableDatabase().query("entries", COLUMNS,
                filter == null ? null : filter.equals("memory")
                        ? "kind NOT IN ('chat','log','feedback')" : "kind=?",
                filter == null || filter.equals("memory") ? null : new String[]{filter},
                null, null, "id DESC", Integer.toString(limit))) {
            while (cursor.moveToNext()) {
                JSONObject row = new JSONObject();
                try { putRow(row, cursor); result.add(row); }
                catch (org.json.JSONException impossible) { throw new IllegalStateException(impossible); }
            }
        }
        return result;
    }
    /** Phase 16 compatibility counter (Phase 18 uses the durable index; candidate pool stays bounded). */
    static final int RELATED_CANDIDATE_CAP = SqliteMemorySearch.CANDIDATE_LIMIT;

    /**
     * Compatibility candidate listing for Phase 16 device tests / diagnostics: bounded postings candidates
     * (matching memory rows only, live and not archived), including rows beyond the old 500-row window.
     */
    synchronized List<JSONObject> relatedCandidates(String query) {
        String q = query == null ? "" : query.strip();
        SQLiteDatabase db = getReadableDatabase();
        if (q.isEmpty()) return List.of();
        List<Long> ids = new ArrayList<>(searchIndex.candidateIds(db, q, "", "", 0, Long.MAX_VALUE, 0, RELATED_CANDIDATE_CAP));
        List<JSONObject> out = new ArrayList<>();
        for (SqliteMemorySearch.Doc d : SqliteMemorySearch.fetchDocs(db, ids)) {
            if (d.disabled != 0 || d.archived != 0) continue;
            JSONObject row = d.toJson();
            row.remove("archived");
            out.add(row);
            if (out.size() >= RELATED_CANDIDATE_CAP) break;
        }
        return out;
    }

    /**
     * Phase 16 search-backed related rows. The old implementation read only the newest 500 rows, so a
     * memory at position 501 could never be a candidate regardless of weight/pin. Candidates now come
     * from the durable SQLite postings index (bounded), then keep the existing MemoryRank scoring.
     */
    List<JSONObject> related(String query) {
        String q = query == null ? "" : query.strip();
        long now = System.currentTimeMillis();
        SQLiteDatabase db = getReadableDatabase();
        List<Long> candidateIds = new ArrayList<>();
        if (!q.isEmpty()) candidateIds.addAll(searchIndex.candidateIds(db, q, "", "", 0, Long.MAX_VALUE, 0, 3000));
        // Keep open items (existing MemoryRank contract) and a bounded fallback for legacy/blank queries.
        if (q.isEmpty()) return relatedLegacy(query, now);
        if (candidateIds.isEmpty() || candidateIds.size() < 3000) {
            try (Cursor c = db.query("entries", new String[]{"id"}, "kind='open' AND disabled=0 AND archived=0",
                    null, null, null, "id DESC", "200")) {
                while (c.moveToNext()) candidateIds.add(c.getLong(0));
            }
        }
        List<SqliteMemorySearch.Doc> docs = SqliteMemorySearch.fetchDocs(db, candidateIds);
        ArrayList<JSONObject> matches = new ArrayList<>();
        java.util.Map<Long, Integer> scores = new java.util.HashMap<>();
        for (SqliteMemorySearch.Doc doc : docs) {
            if (doc.disabled != 0 || doc.archived != 0) continue;
            JSONObject row = doc.toJson();
            row.remove("archived");
            String body = doc.body;
            boolean shared = body.startsWith("共同体験（AI の推測）");
            if (shared && !ViewingSession.matches(text("workTitle", ""), body)) continue;
            if (shared) {
                String detail = q.replaceFirst("^[a-zA-Z0-9_.]+\\s*", "");
                if (Rules.relevance(detail, body.substring(body.indexOf('\n') + 1)) == 0) continue;
            }
            int score = MemoryRank.score(row.optString("kind"), body, row.optString("source"), row.optInt("weight"),
                    row.optLong("updated"), row.optInt("confidence", 100), false, q, now);
            if (score < 0) continue;
            scores.put(row.optLong("id"), score);
            matches.add(row);
        }
        matches.sort((a, b) -> {
            int c = Integer.compare(scores.get(b.optLong("id")), scores.get(a.optLong("id")));
            return c != 0 ? c : Long.compare(b.optLong("id"), a.optLong("id"));
        });
        return new ArrayList<>(matches.subList(0, Math.min(matches.size(), MemoryRank.RECALL_LIMIT)));
    }
    private List<JSONObject> relatedLegacy(String query, long now) {
        ArrayList<JSONObject> matches = new ArrayList<>(rows("memory", 500));
        java.util.Map<Long, Integer> scores = new java.util.HashMap<>();
        long qnow = now;
        matches.removeIf(row -> {
            if (row.optLong("disabled") != 0 || row.optLong("archived") != 0) return true;
            String body = row.optString("body");
            boolean shared = body.startsWith("共同体験（AI の推測）");
            if (shared && !ViewingSession.matches(text("workTitle", ""), body)) return true;
            int score = MemoryRank.score(row.optString("kind"), body, row.optString("source"), row.optInt("weight"),
                    row.optLong("updated"), row.optInt("confidence", 100), false, query, qnow);
            scores.put(row.optLong("id"), score);
            return score < 0;
        });
        matches.sort(Comparator.comparingInt((JSONObject row) -> scores.get(row.optLong("id"))).reversed());
        return matches.subList(0, Math.min(matches.size(), MemoryRank.RECALL_LIMIT));
    }
    /**
     * Phase 16 retrieval entry point over the SQLite index. Returns bounded hits with optional lightweight
     * rescoring; deleted/disabled/archived rows never enter candidates. A blank query browses live rows.
     */
    synchronized List<SqliteMemorySearch.Hit> searchMemories(String query, SqliteMemorySearch.Filter filter,
                                                              int limit, boolean rerank) {
        SQLiteDatabase db = getReadableDatabase();
        return SqliteMemorySearch.search(db, searchIndex, query, filter, limit, rerank, System.currentTimeMillis());
    }
    /** One memory row by id (null for missing/non-memory rows), used by the episodic mirror. */
    synchronized JSONObject memoryRow(long id) {
        try (Cursor c = getReadableDatabase().query("entries", COLUMNS, "id=? AND kind NOT IN ('chat','log','feedback')",
                new String[]{Long.toString(id)}, null, null, null)) {
            if (!c.moveToFirst()) return null;
            JSONObject row = new JSONObject();
            try { putRow(row, c); }
            catch (org.json.JSONException impossible) { throw new IllegalStateException(impossible); }
            return row;
        }
    }
    /** Phase 12: opt-in personal adaptation profile (single instance per Store; epoch-guarded on clearAll). */
    private AdaptiveProfile adaptation;

    /** Phase 13: on-device SQLite knowledge index (lazy table, no schema version bump; opt-in via flag). */
    private KnowledgeGateway knowledge;
    synchronized KnowledgeGateway knowledge() {
        if (knowledge == null) knowledge = new KnowledgeGateway(this);
        return knowledge;
    }

    synchronized AdaptiveProfile adaptation() {
        if (adaptation == null) {
            adaptation = new AdaptiveProfile(new AdaptiveProfile.Env() {
                @Override public boolean enabled() { return prefs.getBoolean(AdaptiveProfile.PREF_ENABLED, false); }
                @Override public void setEnabled(boolean on) { prefs.edit().putBoolean(AdaptiveProfile.PREF_ENABLED, on).apply(); }
                @Override public String read() { return narrative().read(AdaptiveProfile.KEY); }
                @Override public void write(String json) { narrative().write(AdaptiveProfile.KEY, json); }
                @Override public void delete() { narrative().delete(AdaptiveProfile.KEY); }
                @Override public long epoch() { return clearEpoch(); }
                @Override public String work() { return ViewingSession.clean(text("workTitle", "")); }
                @Override public String readExtra(String key) { return narrative().read(key); }
                @Override public void writeExtra(String key, String json) { narrative().write(key, json); }
                @Override public void deleteExtra(String key) { narrative().delete(key); }
            });
        }
        return adaptation;
    }

    /** Disabled memories stay visible and exportable but are never retrieved for the model. */
    /**
     * Durable rows of NarrativeMemory. Raw screen text, images and audio are never written here.
     *
     * <p>Phase 15 PS-03/RR-02: every persistence handle captures the deletion generation at creation. The
     * epoch check and SQLite write/delete are executed under the same Store monitor as {@link #clearAll()},
     * so a delayed writer (debounced narrative save, diary, timeline, world model, autonomy, prediction or
     * bond) from the cleared generation fails closed and cannot write between check and commit.</p>
     */
    NarrativeMemory.Persistence narrative() {
        final long openedEpoch = clearEpoch();
        final long openedConsentEpoch = narrativeConsentEpoch();
        return new NarrativeMemory.Persistence() {
            @Override public String read(String key) {
                synchronized (Store.this) {
                    try (Cursor c = getReadableDatabase().query("narrative", new String[]{"body"}, "key=?", new String[]{key}, null, null, null)) {
                        return c.moveToFirst() ? c.getString(0) : null;
                    }
                }
            }
            @Override public void write(String key, String value) {
                synchronized (Store.this) {
                    // stale full-wipe or withdrawn narrative-memory consent: fail closed at the commit boundary
                    if (clearEpoch() != openedEpoch || narrativeConsentEpoch() != openedConsentEpoch) return;
                    ContentValues v = new ContentValues();
                    v.put("key", key); v.put("body", value); v.put("updated", System.currentTimeMillis());
                    getWritableDatabase().insertWithOnConflict("narrative", null, v, SQLiteDatabase.CONFLICT_REPLACE);
                }
            }
            @Override public void delete(String key) {
                synchronized (Store.this) {
                    if (clearEpoch() != openedEpoch || narrativeConsentEpoch() != openedConsentEpoch) return;
                    getWritableDatabase().delete("narrative", "key=?", new String[]{key});
                }
            }
            @Override public List<String> keys(String prefix) {
                synchronized (Store.this) {
                    List<String> out = new ArrayList<>();
                    try (Cursor c = getReadableDatabase().query("narrative", new String[]{"key"}, "key LIKE ? ESCAPE '\\'",
                            new String[]{prefix.replace("%", "\\%").replace("_", "\\_") + "%"}, null, null, "key")) {
                        while (c.moveToNext()) out.add(c.getString(0));
                    }
                    return out;
                }
            }
            @Override public Store storeBacking() { return Store.this; }
        };
    }

    /** Long-tail candidates for NarrativeMemory: rows containing the longest query words (AND, then OR). */
    synchronized List<JSONObject> like(String query, int limit) {
        List<String> words = NarrativeMemory.prefilterWords(query);
        if (words.isEmpty()) return List.of();
        SQLiteDatabase db = getReadableDatabase();
        // Choose the rarest word (by rarest term df) to seed the candidate set; never cap a common
        // word to its newest N rows before intersecting a selective word (that dropped older hits).
        String seed = words.get(0);
        long bestDf = Long.MAX_VALUE;
        for (String word : words) {
            long d = searchIndex.wordDf(db, word);
            if (d < bestDf) { bestDf = d; seed = word; }
        }
        int cap = Math.max(32, Math.min(4000, limit * 8));
        List<Long> seedIds = searchIndex.wordCandidateIds(db, seed, cap);
        // AND pass: candidate must contain the rarest word; verify all words as exact substrings.
        if (!seedIds.isEmpty()) {
            ArrayList<JSONObject> andOut = new ArrayList<>();
            for (SqliteMemorySearch.Doc doc : SqliteMemorySearch.fetchDocs(db, seedIds)) {
                if (doc.disabled != 0 || doc.archived != 0) continue;
                boolean all = true;
                for (String word : words) if (!doc.body.contains(word)) { all = false; break; }
                if (all) andOut.add(doc.toJson());
            }
            sortLikeRows(andOut, limit);
            if (!andOut.isEmpty() || words.size() == 1) return andOut;
        }
        // OR pass: union bounded candidates from each word, verify any word.
        LinkedHashSet<Long> union = new LinkedHashSet<>();
        for (String word : words) union.addAll(searchIndex.wordCandidateIds(db, word, Math.max(16, Math.min(2000, limit * 4))));
        ArrayList<JSONObject> orOut = new ArrayList<>();
        for (SqliteMemorySearch.Doc doc : SqliteMemorySearch.fetchDocs(db, new ArrayList<>(union))) {
            if (doc.disabled != 0 || doc.archived != 0) continue;
            for (String word : words) if (doc.body.contains(word)) { orOut.add(doc.toJson()); break; }
        }
        sortLikeRows(orOut, limit);
        return orOut;
    }

    private static void sortLikeRows(List<JSONObject> rows, int limit) {
        rows.sort((a, b) -> {
            int c = Integer.compare(b.optInt("weight"), a.optInt("weight"));
            return c != 0 ? c : Long.compare(b.optLong("id"), a.optLong("id"));
        });
        if (rows.size() > limit) rows.subList(limit, rows.size()).clear();
    }

    // ------------------------------------------------------------------ Phase 15 durable deletion state

    private interface Marker { String[] kv(long generation); }
    private interface TxExtra { void apply(SQLiteDatabase db, long generation) throws Exception; }

    private static String delRead(SQLiteDatabase db, String key) {
        try (Cursor c = db.query(DELETION_TABLE, new String[]{"value"}, "key=?", new String[]{key}, null, null, null)) {
            return c.moveToFirst() ? c.getString(0) : null;
        }
    }
    private static void delWrite(SQLiteDatabase db, String key, String value) {
        ContentValues v = new ContentValues();
        v.put("key", key); v.put("value", value == null ? "" : value);
        db.insertWithOnConflict(DELETION_TABLE, null, v, SQLiteDatabase.CONFLICT_REPLACE);
    }
    private static long parseDeletionLong(String raw, long fallback) {
        if (raw == null || raw.isBlank()) return fallback;
        try { return Long.parseLong(raw.strip()); } catch (NumberFormatException bad) { return fallback; }
    }
    private void deletionFault(String operation) {
        DeletionFault hook = deletionFault;
        if (hook == null) return;
        try { hook.beforePersist(operation); }
        catch (Exception failure) {
            throw new IllegalStateException("削除状態を保存できませんでした (" + operation + ")", failure);
        }
    }
    /**
     * Commits a monotonically increasing deletion generation and an optional durable marker in one SQLite
     * transaction BEFORE any user data is removed. Any failure rolls back and throws, so callers cannot report
     * deletion success when persistence failed.
     */
    private long beginDeletion(SQLiteDatabase db, String operation, boolean clearPendingMarkers, Marker marker) {
        return beginDeletion(db, operation, clearPendingMarkers, marker, null);
    }
    private long beginDeletion(SQLiteDatabase db, String operation, boolean clearPendingMarkers, Marker marker, TxExtra extra) {
        deletionFault(operation);
        db.beginTransaction();
        try {
            long generation = parseDeletionLong(delRead(db, DEL_GENERATION), 0L) + 1L;
            delWrite(db, DEL_GENERATION, Long.toString(generation));
            if (clearPendingMarkers) {
                db.delete(DELETION_TABLE, "key LIKE ? OR key LIKE ? OR key LIKE ? OR key LIKE ? OR key LIKE ?",
                        new String[]{DEL_WORK_PREFIX + "%", DEL_ENTRY_PREFIX + "%", DEL_CONSENT_PREFIX + "%",
                                DEL_DERIVED_PREFIX + "%", DEL_SOURCE_PREFIX + "%"});
            }
            if (marker != null) {
                String[] kv = marker.kv(generation);
                if (kv != null && kv.length == 2) delWrite(db, kv[0], kv[1]);
            }
            if (extra != null) {
                try { extra.apply(db, generation); }
                catch (RuntimeException failed) { throw failed; }
                catch (Exception failed) { throw new IllegalStateException("削除墓標を保存できませんでした", failed); }
            }
            db.setTransactionSuccessful();
            return generation;
        } finally {
            db.endTransaction();
        }
    }
    /** Stores only ids + 16-hex normalized-text hash prefixes; raw deleted bodies never enter tombstones. */
    private static void recordTombstone(SQLiteDatabase db, long generation, String scope, String targetId,
                                        String textHash16, long deletedAt, String reason) {
        ContentValues v = new ContentValues();
        v.put("generation", generation);
        v.put("scope", scope);
        v.put("target_id", targetId);
        v.put("text_hash16", textHash16 == null ? "" : textHash16);
        v.put("deleted_at", deletedAt);
        v.put("reason", reason == null ? "" : reason);
        db.insertWithOnConflict(TOMBSTONE_TABLE_NAME, null, v, SQLiteDatabase.CONFLICT_REPLACE);
    }
    synchronized List<JSONObject> deletionTombstones() {
        List<JSONObject> out = new ArrayList<>();
        try (Cursor c = getReadableDatabase().query(TOMBSTONE_TABLE_NAME,
                new String[]{"generation", "scope", "target_id", "text_hash16", "deleted_at", "reason"},
                null, null, null, null, "generation, scope, target_id")) {
            while (c.moveToNext()) {
                try {
                    out.add(new JSONObject().put("generation", c.getLong(0)).put("scope", c.getString(1))
                            .put("target_id", c.getString(2)).put("text_hash16", c.getString(3))
                            .put("deleted_at", c.getLong(4)).put("reason", c.getString(5)));
                } catch (org.json.JSONException impossible) { throw new IllegalStateException(impossible); }
            }
        }
        return out;
    }

    // ------------------------------------------------------------------ Phase 16 derived-memory provenance

    private static boolean sourceLive(SQLiteDatabase db, String sourceId) {
        String[] parts = sourceId.split(":", 2);
        if (parts.length != 2) return false;
        String prefix = parts[0], rest = parts[1];
        try {
            switch (prefix) {
                case "entry": {
                    long id = Long.parseLong(rest);
                    try (Cursor c = db.rawQuery("SELECT 1 FROM entries WHERE id=? AND kind NOT IN ('chat','log','feedback') LIMIT 1",
                            new String[]{Long.toString(id)})) { return c.moveToFirst(); }
                }
                case "derived": {
                    long id = Long.parseLong(rest);
                    try (Cursor c = db.rawQuery("SELECT 1 FROM derived_memories WHERE id=? AND status='active' LIMIT 1",
                            new String[]{Long.toString(id)})) { return c.moveToFirst(); }
                }
                case "work": {
                    String key = MemoryKeys.workKey(rest);
                    if (key.isEmpty()) return false;
                    try (Cursor c = db.rawQuery("SELECT 1 FROM entries WHERE work_key=? AND disabled=0 LIMIT 1", new String[]{key})) {
                        if (c.moveToFirst()) return true;
                    }
                    try (Cursor c = db.rawQuery("SELECT 1 FROM derived_memories WHERE work_key=? AND status='active' LIMIT 1", new String[]{key})) {
                        return c.moveToFirst();
                    }
                }
                case "event": {
                    // EventTimeline lives in the shared narrative/event store; reject only when the event id is tombstoned.
                    try (Cursor c = db.rawQuery("SELECT 1 FROM " + TOMBSTONE_TABLE_NAME + " WHERE target_id=? LIMIT 1", new String[]{sourceId})) {
                        return !c.moveToFirst();
                    }
                }
                default: return false;
            }
        } catch (RuntimeException bad) { return false; }
    }

    /**
     * Deletes derived records directly seeded, reachable through reverse source edges, or matching a
     * work key, including transitive dependents. Records only ids + text hashes in tombstones.
     */
    private static int eraseDerivedRows(SQLiteDatabase db, Collection<Long> seedIds, Collection<String> roots,
                                        String workKey, long generation, String reason) {
        Set<Long> found = new LinkedHashSet<>(seedIds == null ? List.of() : seedIds);
        java.util.ArrayDeque<String> queue = new java.util.ArrayDeque<>();
        Set<String> seen = new LinkedHashSet<>();
        Set<Long> queuedDerived = new LinkedHashSet<>();
        if (roots != null) for (String r : roots) if (r != null && !r.isBlank()) queue.add(r);
        for (Long id : found) if (queuedDerived.add(id)) queue.add("derived:" + id);
        String key = MemoryKeys.normalizeKey(workKey == null ? "" : workKey);
        if (!key.isEmpty()) {
            try (Cursor c = db.rawQuery("SELECT id FROM derived_memories WHERE work_key=?", new String[]{key})) {
                while (c.moveToNext()) {
                    long id = c.getLong(0);
                    found.add(id);
                    if (queuedDerived.add(id)) queue.add("derived:" + id);
                }
            }
        }
        while (!queue.isEmpty()) {
            String src = queue.poll();
            if (src == null || !seen.add(src)) continue;
            try (Cursor c = db.rawQuery("SELECT derived_id FROM derived_sources WHERE source_id=?", new String[]{src})) {
                while (c.moveToNext()) {
                    long id = c.getLong(0);
                    found.add(id);
                    if (queuedDerived.add(id)) queue.add("derived:" + id);
                }
            } catch (RuntimeException broken) { /* fail closed below: marker stays for recovery */ }
        }
        long now = System.currentTimeMillis();
        int deleted = 0;
        for (Long id : found) {
            String text = null;
            try (Cursor c = db.rawQuery("SELECT text FROM derived_memories WHERE id=?", new String[]{Long.toString(id)})) {
                if (c.moveToFirst()) text = c.getString(0);
            }
            if (text == null) {
                db.delete("derived_sources", "derived_id=?", new String[]{Long.toString(id)});
                continue;
            }
            recordTombstone(db, generation, "derived", "derived:" + id,
                    dev.engawa.policy.PrivacySanitizer.textHash16(text), now, reason == null ? "derived_delete" : reason);
            db.delete("derived_sources", "derived_id=?", new String[]{Long.toString(id)});
            deleted += db.delete("derived_memories", "id=?", new String[]{Long.toString(id)});
        }
        return deleted;
    }

    /**
     * Writes a derived record (summary, inside joke, reflection, preference, relationship evidence, ...)
     * for a future feature. Requires non-empty valid source ids whose originals are live now, and the
     * caller's captured generation must equal the current deletion generation, so a delayed writer from
     * before an entry/work/consent/full deletion fails closed and returns -1.
     */
    synchronized long addDerived(long expectedGeneration, String kind, String scope, String workKey,
                                 String text, Collection<String> sourceIds) {
        return addDerivedWithData(expectedGeneration, kind, scope, workKey, text, sourceIds, null);
    }
    synchronized long addDerivedWithData(long expectedGeneration, String kind, String scope, String workKey,
                                         String text, Collection<String> sourceIds, JSONObject data) {
        String k = kind == null ? "" : kind.strip();
        if (k.isEmpty() || k.length() > 64 || k.chars().anyMatch(Character::isISOControl)) return -1;
        SQLiteDatabase db = getWritableDatabase();
        long current = parseDeletionLong(delRead(db, DEL_GENERATION), 0L);
        if (expectedGeneration != current) return -1;
        List<String> sources;
        try { sources = MemoryKeys.normalizeSourceIds(sourceIds); } catch (IllegalArgumentException bad) { return -1; }
        if (sources.isEmpty()) return -1;
        for (String id : sources) if (!sourceLive(db, id)) return -1;
        String body = Rules.redact(text == null ? "" : text).strip().replaceAll("\\s+", " ");
        if (body.isEmpty()) return -1;
        if (body.length() > 2000) body = body.substring(0, 2000);
        if (isTextTombstoned(db, body)) return -1;
        String scopeValue = scope == null || scope.isBlank() ? "memory" : scope.strip();
        if (scopeValue.length() > 64 || scopeValue.chars().anyMatch(Character::isISOControl)) return -1;
        String stableWork = MemoryKeys.normalizeKey(workKey == null ? "" : workKey);
        long now = System.currentTimeMillis();
        db.beginTransaction();
        try {
            ContentValues v = new ContentValues();
            v.put("kind", k);
            v.put("scope", scopeValue);
            v.put("work_key", stableWork);
            v.put("source_ids", MemoryKeys.jsonSourceIds(sources));
            v.put("generation", current);
            v.put("text", body);
            v.put("data", data == null ? "{}" : data.toString());
            v.put("created_at", now);
            v.put("updated_at", now);
            v.put("status", "active");
            long id = db.insertOrThrow("derived_memories", null, v);
            for (String sourceId : sources) {
                ContentValues edge = new ContentValues();
                edge.put("source_id", sourceId);
                edge.put("derived_id", id);
                db.insertWithOnConflict("derived_sources", null, edge, SQLiteDatabase.CONFLICT_IGNORE);
            }
            db.setTransactionSuccessful();
            return id;
        } catch (RuntimeException failed) {
            return -1;
        } finally {
            db.endTransaction();
        }
    }
    synchronized long addDerived(String kind, String scope, String workKey, String text, Collection<String> sourceIds) {
        return addDerived(deletionGeneration(), kind, scope, workKey, text, sourceIds);
    }
    synchronized List<JSONObject> derivedMemories(String kind, String workKey, String scope) {
        StringBuilder sql = new StringBuilder("SELECT id,kind,scope,work_key,source_ids,generation,text,created_at,updated_at,status ")
                .append("FROM derived_memories WHERE status='active'");
        List<String> args = new ArrayList<>();
        if (kind != null && !kind.isBlank()) { sql.append(" AND kind=?"); args.add(kind.strip()); }
        if (workKey != null && !workKey.isBlank()) { sql.append(" AND work_key=?"); args.add(MemoryKeys.normalizeKey(workKey)); }
        if (scope != null && !scope.isBlank()) { sql.append(" AND scope=?"); args.add(scope.strip()); }
        sql.append(" ORDER BY id");
        List<JSONObject> out = new ArrayList<>();
        try (Cursor c = getReadableDatabase().rawQuery(sql.toString(), args.toArray(new String[0]))) {
            while (c.moveToNext()) {
                try {
                    JSONObject o = new JSONObject();
                    o.put("id", c.getLong(0)).put("kind", c.getString(1)).put("scope", c.getString(2))
                            .put("work_key", c.getString(3)).put("source_ids", new JSONArray(c.getString(4)))
                            .put("generation", c.getLong(5)).put("text", c.getString(6))
                            .put("created_at", c.getLong(7)).put("updated_at", c.getLong(8)).put("status", c.getString(9));
                    out.add(o);
                } catch (org.json.JSONException impossible) { throw new IllegalStateException(impossible); }
            }
        }
        return out;
    }
    synchronized int deleteDerived(long id, String reason) {
        SQLiteDatabase db = getWritableDatabase();
        long generation = beginDeletion(db, "deleteDerived", false,
                gen -> new String[]{DEL_DERIVED_PREFIX + gen, "{\"derivedId\":" + id + "}"},
                (d, gen) -> {
                    try (Cursor c = d.rawQuery("SELECT text FROM derived_memories WHERE id=?", new String[]{Long.toString(id)})) {
                        if (c.moveToFirst()) recordTombstone(d, gen, "derived", "derived:" + id,
                                dev.engawa.policy.PrivacySanitizer.textHash16(c.getString(0)), System.currentTimeMillis(), reason);
                    }
                });
        int deleted = eraseDerivedRows(db, List.of(id), List.of(), "", generation, reason);
        db.delete(DELETION_TABLE, "key=?", new String[]{DEL_DERIVED_PREFIX + generation});
        return deleted;
    }
    /**
     * Hook for EventTimeline/relationship/profile stores: removes every derived record sourced from
     * any of the supplied stable ids and their transitive dependents, in one durable generation.
     */
    synchronized int deleteDerivedBySources(Collection<String> sourceIds, String reason) {
        List<String> sources;
        try { sources = MemoryKeys.normalizeSourceIds(sourceIds); } catch (IllegalArgumentException bad) { return 0; }
        if (sources.isEmpty()) return 0;
        SQLiteDatabase db = getWritableDatabase();
        List<String> markerSources = sources;
        long generation = beginDeletion(db, "sourceDelete", false,
                gen -> new String[]{DEL_SOURCE_PREFIX + gen, MemoryKeys.jsonSourceIds(markerSources)},
                (d, gen) -> {
                    for (String id : markerSources) {
                        String prefix = id.substring(0, id.indexOf(':'));
                        recordTombstone(d, gen, prefix, id, "", System.currentTimeMillis(), reason == null ? "source_delete" : reason);
                    }
                });
        int deleted = eraseDerivedRows(db, List.of(), sources, "", generation, reason);
        db.delete(DELETION_TABLE, "key=?", new String[]{DEL_SOURCE_PREFIX + generation});
        return deleted;
    }
    synchronized long deletionGeneration() {
        return parseDeletionLong(delRead(getReadableDatabase(), DEL_GENERATION), 0L);
    }
    /** 0 when no full-wipe erase is pending; otherwise the generation that must be completed. */
    synchronized long episodeWipeGeneration() {
        return parseDeletionLong(delRead(getReadableDatabase(), DEL_EPISODE_WIPE), 0L);
    }
    synchronized long episodeWipePending() { return episodeWipeGeneration(); }
    synchronized void completeEpisodeWipe(long generation) {
        if (generation <= 0) return;
        SQLiteDatabase db = getWritableDatabase();
        db.delete(DELETION_TABLE, "key=? AND value=?", new String[]{DEL_EPISODE_WIPE, Long.toString(generation)});
    }

    /**
     * Startup recovery for a full wipe whose durable marker was committed before a process death or partial
     * failure. Completes the Store-side erase/prefs reset idempotently; the episodic DB is erased by
     * CompanionMemory before any recall. Throws when persistence itself cannot be completed.
     */
    @android.annotation.SuppressLint("ApplySharedPref")
    synchronized void recoverPendingFullWipe(long generation) {
        long pending = episodeWipeGeneration();
        if (pending <= 0 || (generation > 0 && pending != generation)) return;
        clearEpoch.incrementAndGet();
        if (adaptation != null) { try { adaptation.onStoreCleared(); } catch (RuntimeException ignored) {} }
        SQLiteDatabase db = getWritableDatabase();
        try { db.execSQL("DROP TABLE IF EXISTS knowledge_index"); } catch (RuntimeException ignored) {}
        knowledge = null;
        try (Cursor pragma = db.rawQuery("PRAGMA secure_delete=ON", null)) { pragma.moveToFirst(); }
        db.delete("entries", null, null);
        db.delete("narrative", null, null);
        db.delete("api_usage", null, null);
        db.delete("derived_sources", null, null);
        db.delete("derived_memories", null, null);
        db.delete(TOMBSTONE_TABLE_NAME, null, null);
        try { searchIndex.clear(db); } catch (RuntimeException ignored) {}
        searchIndex.close();
        db.execSQL("VACUUM");
        try { MemorySearchIndex.ensureSchema(db); } catch (RuntimeException ignored) {}
        recordTombstone(db, generation, "full_wipe", "all", "", System.currentTimeMillis(), "clearAll_recovery");
        archive = null;
        try { EventTimeline.onStoreCleared(); } catch (RuntimeException ignored) {}
        ShadowEvaluationLog.bumpEpoch();
        SpontaneousSpeechIntegration.resetSession();
        try { ShadowEvaluationLog.clearAll(ShadowEvaluationLog.dirFor(appContext)); } catch (RuntimeException ignored) {}
        if (!prefs.edit().clear().commit()) throw new IllegalStateException("Settings could not be erased");
    }
    /**
     * PS-02 consent withdrawal: commits a durable generation/marker first, invalidates in-flight narrative
     * handles, and synchronously deletes story/relationship/prediction/world rows plus Phase 18/19 screen
     * observation entries, their derived closure, search-index rows and ID/hash-only tombstones. Idempotent;
     * a crash between marker commit and row deletion is reconciled by
     * {@link #recoverPendingConsentWithdrawals()} on next open.
     */
    synchronized long withdrawNarrativeConsent() {
        SQLiteDatabase db = getWritableDatabase();
        long now = System.currentTimeMillis();
        long generation = beginDeletion(db, "withdrawNarrativeConsent", false,
                gen -> new String[]{DEL_CONSENT_PREFIX + gen, "{\"scope\":\"narrativeMemory\"}"},
                (d, gen) -> recordTombstone(d, gen, "consent", "narrativeMemory", "", now, "consent_withdraw"));
        narrativeConsentEpoch.incrementAndGet();
        applyConsentScope(db, "narrativeMemory", generation);
        completeConsentWithdrawal(generation);
        return generation;
    }

    private void applyConsentScope(SQLiteDatabase db, String scope, long generation) {
        boolean narrative = "narrativeMemory".equals(scope);
        List<Long> removedObservationIds = new ArrayList<>();
        List<String> removedObservationBodies = new ArrayList<>();
        if (narrative) {
            // Phase 18 runtime screen observations use the stable event-key form shared:<kind>:obs_* for
            // non-conversation kinds; Phase 19 screen-understanding memories use source='screen19'. History
            // conversations use shared:conversation:* (both conv_* runtime turns and obs_* userTurn drafts from
            // Phase17Coordinator.draftObservation), so they are explicitly excluded from this consent scope.
            try (Cursor c = db.query("entries", new String[]{"id", "body"},
                    "(source=? OR event_key LIKE ? ESCAPE '\\') AND event_key NOT LIKE ? ESCAPE '\\'",
                    new String[]{"screen19", "shared:%:obs\\_%", "shared:conversation:%"}, null, null, "id")) {
                while (c.moveToNext()) {
                    removedObservationIds.add(c.getLong(0));
                    removedObservationBodies.add(c.getString(1));
                }
            } catch (RuntimeException ignored) {}
        }
        long now = System.currentTimeMillis();
        List<String> adaptationBodies = new ArrayList<>();
        if (narrative) for (String body : removedObservationBodies) if (body != null && !body.isBlank()) adaptationBodies.add(body);
        db.beginTransaction();
        try {
            Set<Long> derivedIds = new LinkedHashSet<>();
            try (Cursor c = db.rawQuery("SELECT id FROM derived_memories WHERE scope=?", new String[]{scope})) {
                while (c.moveToNext()) derivedIds.add(c.getLong(0));
            }
            if (narrative) {
                // Scrub persisted adaptation root/journal in the SAME transaction that deletes the screen
                // observations. A crash after this commit cannot leave deleted observation text in the
                // persisted profile/journal, and no raw body is written to tombstones (id/hash only).
                try { purgePersistedAdaptation(db, adaptationBodies, ""); } catch (RuntimeException ignored) {}
                db.delete("narrative", "key LIKE ? ESCAPE '\\' OR key IN ('bond','predictions','world:v1')",
                        new String[]{"work:%"});
                List<String> roots = new ArrayList<>();
                for (int i = 0; i < removedObservationIds.size(); i++) {
                    long id = removedObservationIds.get(i);
                    String body = removedObservationBodies.get(i);
                    String hash = dev.engawa.policy.PrivacySanitizer.textHash16(body == null ? "" : body);
                    roots.add("entry:" + id);
                    recordTombstone(db, generation, "entry", "entry:" + id, hash, now, "consent_withdraw");
                    // Durable per-entry marker so CompanionMemory's existing entry-delete recovery removes the
                    // episodic mirror even if the process dies before the async sink callback runs. The marker
                    // key uses a collision-free internal token; logical tombstones keep the withdrawal generation.
                    JSONObject marker = new JSONObject();
                    try { marker.put("entryId", id).put("textHash", hash).put("generation", generation); }
                    catch (org.json.JSONException impossible) { throw new IllegalStateException(impossible); }
                    delWrite(db, DEL_ENTRY_PREFIX + entryMarkerToken(id), marker.toString());
                }
                // Removes both narrativeMemory-scoped derived rows and every derived row sourced from the
                // deleted screen-observation entries (including Phase 18/19 summaries/reflections), in the
                // same durable transaction as the primary entry/index deletion.
                eraseDerivedRows(db, derivedIds, roots, "", generation, "consent_" + scope);
                for (long id : removedObservationIds) {
                    db.delete("entries", "id=?", new String[]{Long.toString(id)});
                    removeSearchEntry(db, id);
                }
            } else {
                eraseDerivedRows(db, derivedIds, List.of(), "", generation, "consent_" + scope);
            }
            db.setTransactionSuccessful();
        } finally { db.endTransaction(); }
        if (narrative) {
            // Any archive loaded before withdrawal holds a handle from the previous consent epoch (its
            // writes fail closed now), so drop it; observation cleanup reloads through a fresh handle.
            archive = null;
            // The persisted profile was scrubbed atomically above; drop any in-memory instance so the next
            // access reloads the scrubbed state (and cannot write stale deleted text back).
            adaptation = null;
            NarrativeMemory.Persistence fresh = narrative();
            Set<Long> diaryDeletedIds = new LinkedHashSet<>(removedObservationIds);
            // TOMBSTONE_TABLE is the CREATE TABLE DDL string (execSQL only); query the real table name here.
            // This also resolves the tombstone-only recovery path where entry rows were already deleted before
            // the crash and removedObservationIds is empty.
            try (Cursor c = db.query(TOMBSTONE_TABLE_NAME, new String[]{"target_id"},
                    "generation=? AND scope='entry' AND reason='consent_withdraw' AND target_id LIKE 'entry:%'",
                    new String[]{Long.toString(generation)}, null, null, null)) {
                while (c.moveToNext()) {
                    String target = c.getString(0);
                    if (target == null || !target.startsWith("entry:")) continue;
                    try { diaryDeletedIds.add(Long.parseLong(target.substring(6))); } catch (RuntimeException ignored) {}
                }
            } catch (RuntimeException ignored) {}
            // Parity with Store.delete(id): remove diary items/lines sourced from each deleted entry by ref only,
            // preserving manual diary entries and other entries' memories. Entry tombstones also close a crash
            // window where the durable transaction committed but this cleanup did not run before recovery.
            for (long id : diaryDeletedIds) {
                try { new Diary.Book(fresh).forgetSource("entry:" + id, null); } catch (RuntimeException ignored) {}
            }
            if (!removedObservationIds.isEmpty()) {
                // Same-process mirror propagation (CompanionMemory.onEntryDeleted). Durable entry markers above
                // cover a process kill between the Store commit and the async worker handling this callback.
                MemorySink sink = memorySink;
                if (sink != null) {
                    for (long id : removedObservationIds) {
                        try { sink.onEntryDeleted(id); } catch (RuntimeException ignored) {}
                    }
                }
            }
            // Archive cleanup also replays from generation tombstones, so a crash after the durable deletion
            // transaction still removes observation bodies from the persisted archive on recovery.
            MemoryArchive cleanup = null;
            try {
                if (fresh.read(MemoryArchive.BLOB) != null || fresh.read(MemoryArchive.TOMBS) != null
                        || fresh.read(MemoryArchive.META) != null) {
                    cleanup = new MemoryArchive(fresh);
                }
            } catch (RuntimeException ignored) { cleanup = null; }
            if (cleanup != null) {
                for (long id : diaryDeletedIds) {
                    try { cleanup.delete(id); } catch (RuntimeException ignored) {}
                }
                if (cleanup.isDirty()) {
                    try { cleanup.flush(); } catch (RuntimeException ignored) {}
                }
            }
            if (!removedObservationIds.isEmpty()) {
                for (int i = 0; i < removedObservationIds.size(); i++) {
                    long id = removedObservationIds.get(i);
                    String body = removedObservationBodies.get(i);
                    try { Phase16DeletionHooks.onEntryDeleted(narrative(), id, body, now); } catch (RuntimeException ignored) {}
                    if (body != null && !body.isBlank()) {
                        // Same per-entry adaptation purge as Store.delete(id), including state not yet loaded here.
                        try { adaptation().forgetText(body, System.currentTimeMillis()); } catch (RuntimeException ignored) {}
                        try { NarrativeMemory.forgetStoredText(narrative(), body); } catch (RuntimeException ignored) {}
                        try { WorldModelSession.forgetStoredText(Store.this, body); } catch (RuntimeException ignored) {}
                        try { AutonomyHost.forgetStoredText(Store.this, body); } catch (RuntimeException ignored) {}
                        if (knowledge != null) {
                            try { knowledge.forgetText(body); } catch (RuntimeException ignored) {}
                        }
                    }
                }
            }
        }
    }

    /** Scrubs persisted AdaptiveProfile root/journal rows directly in SQLite (no raw body enters tombstones). */
    private static int purgePersistedAdaptation(SQLiteDatabase db, Collection<String> texts, String work) {
        List<String> needles = new ArrayList<>();
        if (texts != null) for (String t : texts) if (t != null && !t.isBlank()) needles.add(t);
        boolean workPresent = work != null && !work.isBlank();
        if (needles.isEmpty() && !workPresent) return 0;
        int changed = 0;
        long now = System.currentTimeMillis();
        for (String key : new String[]{AdaptiveProfile.KEY, AdaptiveProfile.KEY_JOURNAL}) {
            String raw = null;
            try (Cursor c = db.query("narrative", new String[]{"body"}, "key=?", new String[]{key}, null, null, null)) {
                if (c.moveToFirst()) raw = c.getString(0);
            } catch (RuntimeException ignored) { continue; }
            if (raw == null || raw.isBlank()) continue;
            String cleaned = AdaptiveProfile.KEY_JOURNAL.equals(key)
                    ? AdaptiveProfile.purgePersistedJournal(raw, needles, work)
                    : AdaptiveProfile.purgePersistedRoot(raw, needles, work);
            if (cleaned == null || cleaned.equals(raw)) continue;
            ContentValues values = new ContentValues();
            values.put("body", cleaned);
            values.put("updated", now);
            try { changed += db.update("narrative", values, "key=?", new String[]{key}); }
            catch (RuntimeException ignored) {}
        }
        return changed;
    }

    /** Collision-free positive marker token for multi-entry consent deletion (never near the generation counter). */
    private static long entryMarkerToken(long entryId) {
        return Long.MAX_VALUE - entryId;
    }

    /** Logical deletion generation stored in the marker value (falls back to key generation for legacy markers). */
    private static long entryDeleteLogicalGeneration(SQLiteDatabase db, EntryDelete marker) {
        try (Cursor c = db.query(DELETION_TABLE, new String[]{"value"}, "key=?",
                new String[]{DEL_ENTRY_PREFIX + marker.generation()}, null, null, null)) {
            if (c.moveToFirst()) {
                long logical = new JSONObject(c.getString(0)).optLong("generation", marker.generation());
                if (logical > 0) return logical;
            }
        } catch (Exception ignored) {}
        return marker.generation();
    }

    private void removeSearchEntry(SQLiteDatabase db, long entryId) {
        try {
            searchIndex.remove(db, entryId);
        } catch (RuntimeException ignored) {
            // Fail-closed fallback: even if index caches/stats are damaged, deleted text must not stay indexed.
            try { db.delete("memory_search_postings", "entry_id=?", new String[]{Long.toString(entryId)}); } catch (RuntimeException ignoredToo) {}
            try { db.delete("memory_search_docs", "entry_id=?", new String[]{Long.toString(entryId)}); } catch (RuntimeException ignoredToo) {}
        }
    }

    private synchronized void completeConsentWithdrawal(long generation) {
        if (generation <= 0) return;
        getWritableDatabase().delete(DELETION_TABLE, "key=?", new String[]{DEL_CONSENT_PREFIX + generation});
    }

    /** Startup/constructor recovery for a consent-withdrawal marker left by a kill/partial failure. */
    synchronized void recoverPendingConsentWithdrawals() {
        SQLiteDatabase db = getWritableDatabase();
        List<Object[]> scopes = new ArrayList<>();
        try (Cursor c = db.query(DELETION_TABLE, new String[]{"key", "value"}, "key LIKE ?",
                new String[]{DEL_CONSENT_PREFIX + "%"}, null, null, "key")) {
            while (c.moveToNext()) {
                long generation = parseDeletionLong(c.getString(0).substring(DEL_CONSENT_PREFIX.length()), 0L);
                try {
                    String scope = new JSONObject(c.getString(1)).optString("scope", "narrativeMemory");
                    scopes.add(new Object[]{scope, generation});
                } catch (Exception corrupt) { /* keep fail-closed marker for next attempt */ }
            }
        }
        if (scopes.isEmpty()) return;
        narrativeConsentEpoch.incrementAndGet();
        for (Object[] item : scopes) {
            applyConsentScope(db, (String) item[0], (Long) item[1]);
            completeConsentWithdrawal((Long) item[1]);
        }
    }

    /**
     * Startup recovery for Store-side entry/work/derived/source deletions interrupted after their durable
     * marker was committed. Entry/work markers are intentionally left for CompanionMemory to complete
     * after the episodic DB erase; this method only makes the Store side and derived cascade idempotent.
     */
    private synchronized void recoverPendingStoreMutations() {
        SQLiteDatabase db = getWritableDatabase();
        for (EntryDelete marker : pendingEntryDeletes()) {
            long id = marker.entryId();
            String body = null;
            try (Cursor c = db.query("entries", new String[]{"body"}, "id=?", new String[]{Long.toString(id)}, null, null, null)) {
                if (c.moveToFirst()) body = c.getString(0);
            } catch (RuntimeException ignored) {}
            if (body != null && !body.isBlank()) {
                try { purgePersistedAdaptation(db, List.of(body), ""); } catch (RuntimeException ignored) {}
            }
            db.delete("entries", "id=?", new String[]{Long.toString(id)});
            try { searchIndex.remove(db, id); } catch (RuntimeException ignored) {}
            eraseDerivedRows(db, List.of(), List.of("entry:" + id), "",
                    entryDeleteLogicalGeneration(db, marker), "delete_recovery");
        }
        for (WorkDelete marker : pendingWorkDeletes()) {
            String safeTitle = marker.title() == null ? "" : marker.title().strip();
            String safeWork = marker.workKey() == null || marker.workKey().isBlank()
                    ? MemoryKeys.workKey(safeTitle) : MemoryKeys.normalizeKey(marker.workKey());
            List<String> roots = new ArrayList<>();
            Set<Long> ids = new LinkedHashSet<>();
            for (long id : marker.entryIds()) ids.add(id);
            List<JSONObject> recoveredRows = workEntryRows(db, safeTitle, safeWork);
            for (JSONObject row : recoveredRows) ids.add(row.optLong("id"));
            List<String> recoveredBodies = new ArrayList<>();
            if (!safeTitle.isBlank() || !recoveredRows.isEmpty()) {
                for (JSONObject row : recoveredRows) {
                    String b = row.optString("body", "");
                    if (!b.isBlank()) recoveredBodies.add(b);
                }
                try { purgePersistedAdaptation(db, recoveredBodies, safeTitle); } catch (RuntimeException ignored) {}
            }
            for (long id : ids) {
                db.delete("entries", "id=?", new String[]{Long.toString(id)});
                try { searchIndex.remove(db, id); } catch (RuntimeException ignored) {}
                roots.add("entry:" + id);
            }
            if (!safeWork.isBlank()) roots.add("work:" + safeWork);
            eraseDerivedRows(db, List.of(), roots, safeWork, marker.generation(), "work_delete_recovery");
        }
        try (Cursor c = db.query(DELETION_TABLE, new String[]{"key", "value"}, "key LIKE ?",
                new String[]{DEL_DERIVED_PREFIX + "%"}, null, null, "key")) {
            List<Object[]> pending = new ArrayList<>();
            while (c.moveToNext()) {
                long gen = parseDeletionLong(c.getString(0).substring(DEL_DERIVED_PREFIX.length()), 0L);
                try { pending.add(new Object[]{new JSONObject(c.getString(1)).optLong("derivedId", 0), gen, c.getString(0)}); }
                catch (Exception ignored) {}
            }
            for (Object[] item : pending) {
                long id = (Long) item[0];
                if (id > 0) eraseDerivedRows(db, List.of(id), List.of(), "", (Long) item[1], "derived_delete_recovery");
                db.delete(DELETION_TABLE, "key=?", new String[]{(String) item[2]});
            }
        }
        try (Cursor c = db.query(DELETION_TABLE, new String[]{"key", "value"}, "key LIKE ?",
                new String[]{DEL_SOURCE_PREFIX + "%"}, null, null, "key")) {
            List<Object[]> pending = new ArrayList<>();
            while (c.moveToNext()) {
                long gen = parseDeletionLong(c.getString(0).substring(DEL_SOURCE_PREFIX.length()), 0L);
                pending.add(new Object[]{c.getString(1), gen, c.getString(0)});
            }
            for (Object[] item : pending) {
                List<String> sources = MemoryKeys.parseSourceIds((String) item[0]);
                if (!sources.isEmpty()) eraseDerivedRows(db, List.of(), sources, "", (Long) item[1], "source_delete_recovery");
                db.delete(DELETION_TABLE, "key=?", new String[]{(String) item[2]});
            }
        }
    }

    synchronized List<WorkDelete> pendingWorkDeletes() {
        List<WorkDelete> out = new ArrayList<>();
        SQLiteDatabase db = getReadableDatabase();
        try (Cursor c = db.query(DELETION_TABLE, new String[]{"key", "value"}, "key LIKE ?", new String[]{DEL_WORK_PREFIX + "%"}, null, null, "key")) {
            while (c.moveToNext()) {
                long generation = parseDeletionLong(c.getString(0).substring(DEL_WORK_PREFIX.length()), 0L);
                try {
                    JSONObject o = new JSONObject(c.getString(1));
                    JSONArray ids = o.optJSONArray("entryIds");
                    long[] entryIds = new long[ids == null ? 0 : ids.length()];
                    for (int i = 0; i < entryIds.length; i++) entryIds[i] = ids.optLong(i);
                    out.add(new WorkDelete(generation, o.optString("title", ""), o.optString("workKey", ""), entryIds));
                } catch (Exception ignored) { /* corrupt marker: keep fail-closed marker for retry */ }
            }
        }
        return out;
    }
    synchronized void completeWorkDelete(long generation) {
        if (generation <= 0) return;
        getWritableDatabase().delete(DELETION_TABLE, "key=?", new String[]{DEL_WORK_PREFIX + generation});
    }
    synchronized List<EntryDelete> pendingEntryDeletes() {
        List<EntryDelete> out = new ArrayList<>();
        SQLiteDatabase db = getReadableDatabase();
        try (Cursor c = db.query(DELETION_TABLE, new String[]{"key", "value"}, "key LIKE ?", new String[]{DEL_ENTRY_PREFIX + "%"}, null, null, "key")) {
            while (c.moveToNext()) {
                long generation = parseDeletionLong(c.getString(0).substring(DEL_ENTRY_PREFIX.length()), 0L);
                try {
                    JSONObject o = new JSONObject(c.getString(1));
                    out.add(new EntryDelete(generation, o.optLong("entryId", 0), o.optString("textHash", "")));
                } catch (Exception ignored) { /* keep marker */ }
            }
        }
        return out;
    }
    synchronized void completeEntryDelete(long generation) {
        if (generation <= 0) return;
        getWritableDatabase().delete(DELETION_TABLE, "key=?", new String[]{DEL_ENTRY_PREFIX + generation});
    }
    /** Fail-closed check used by CompanionMemory before recall/remember. */
    synchronized boolean hasPendingDeletions() {
        try (Cursor c = getRawQuery("SELECT 1 FROM " + DELETION_TABLE + " WHERE key=? OR key LIKE ? OR key LIKE ? LIMIT 1",
                new String[]{DEL_EPISODE_WIPE, DEL_WORK_PREFIX + "%", DEL_ENTRY_PREFIX + "%"})) {
            return c.moveToFirst();
        } catch (RuntimeException unreadable) {
            return true; // cannot prove clean -> fail closed
        }
    }
    private Cursor getRawQuery(String sql, String[] args) { return getReadableDatabase().rawQuery(sql, args); }

    /** Deleting a work also deletes the approved shared-experience memories tagged with its title. */
    synchronized int deleteWorkEntries(String title) { return deleteWorkEntries(title, "").size(); }

    private static String escapeLike(String value) {
        return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_");
    }

    /** Rows with the stable work key or a complete ViewingSession tag for the title (prefix titles stay distinct). */
    private static List<JSONObject> workEntryRows(SQLiteDatabase db, String title, String safeWork) {
        java.util.LinkedHashMap<Long, JSONObject> out = new java.util.LinkedHashMap<>();
        if (safeWork != null && !safeWork.isBlank()) {
            try (Cursor c = db.query("entries", COLUMNS, "kind NOT IN ('chat','log','feedback') AND work_key=?",
                    new String[]{safeWork}, null, null, "id DESC")) {
                while (c.moveToNext()) {
                    JSONObject row = new JSONObject();
                    try { putRow(row, c); out.put(row.optLong("id"), row); }
                    catch (org.json.JSONException impossible) { throw new IllegalStateException(impossible); }
                }
            }
        }
        if (title != null && !title.isBlank()) {
            String pattern = "%作品指定「" + escapeLike(title.strip()) + "%";
            try (Cursor c = db.query("entries", COLUMNS,
                    "kind NOT IN ('chat','log','feedback') AND body LIKE ? ESCAPE '\\'", new String[]{pattern},
                    null, null, "id DESC")) {
                while (c.moveToNext()) {
                    JSONObject row = new JSONObject();
                    try { putRow(row, c); } catch (org.json.JSONException impossible) { throw new IllegalStateException(impossible); }
                    String rowWork = row.optString("work_key", "");
                    // An explicit stable key distinguishes works; a row whose stored key matches the
                    // title's normalized key is tag-derived and still deletable when the caller uses a
                    // separate custom work key (Phase 15 audit probe contract).
                    String titleKey = MemoryKeys.workKey(title);
                    if (!rowWork.isBlank() && (safeWork == null || (!safeWork.equals(rowWork) && !rowWork.equals(titleKey)))) continue;
                    String body = row.optString("body");
                    if (NarrativeMemory.tagged(title, body)) out.put(row.optLong("id"), row);
                }
            }
        }
        return new ArrayList<>(out.values());
    }

    /** Also removes the diary sentences made from the work and from the deleted memories. */
    synchronized java.util.Set<String> deleteWorkEntries(String title, String workKey) {
        SQLiteDatabase db = getWritableDatabase();
        final String safeTitle = title == null ? "" : title.strip();
        String safeWork = workKey == null || workKey.isBlank() ? MemoryKeys.workKey(safeTitle) : MemoryKeys.normalizeKey(workKey);
        List<JSONObject> tagged = workEntryRows(db, safeTitle, safeWork);
        long[] entryIds = new long[tagged.size()];
        final List<String[]> entryHashes = new ArrayList<>();
        long now = System.currentTimeMillis();
        for (int i = 0; i < tagged.size(); i++) {
            JSONObject row = tagged.get(i);
            long rowId = row.optLong("id");
            entryIds[i] = rowId;
            entryHashes.add(new String[]{Long.toString(rowId),
                    dev.engawa.policy.PrivacySanitizer.textHash16(row.optString("body", ""))});
        }
        // PS-02/PS-08: persist the deletion generation + work/entry tombstones BEFORE touching any row.
        long workGeneration = 0L;
        final String finalWork = safeWork;
        if (!safeTitle.isBlank() || !safeWork.isBlank()) {
            workGeneration = beginDeletion(db, "deleteWork", false, generation -> {
                JSONObject rec = new JSONObject();
                try {
                    rec.put("title", safeTitle).put("workKey", finalWork);
                    JSONArray ids = new JSONArray();
                    for (long id : entryIds) ids.put(id);
                    rec.put("entryIds", ids);
                } catch (org.json.JSONException impossible) { throw new IllegalStateException(impossible); }
                return new String[]{DEL_WORK_PREFIX + generation, rec.toString()};
            }, (d, generation) -> {
                if (!finalWork.isBlank()) recordTombstone(d, generation, "work", "work:" + finalWork, "", now, "work_delete");
                for (String[] eh : entryHashes) {
                    recordTombstone(d, generation, "entry", "entry:" + eh[0], eh[1], now, "work_delete");
                }
            });
        }
        java.util.Set<String> refs = new java.util.HashSet<>();
        List<String> cascadeRoots = new ArrayList<>();
        List<String> deletedBodies = new ArrayList<>();
        for (JSONObject row : tagged) {
            String body = row.optString("body", "");
            if (!body.isBlank()) deletedBodies.add(body);
        }
        if (!deletedBodies.isEmpty() || !safeTitle.isBlank()) {
            try { purgePersistedAdaptation(db, deletedBodies, safeTitle); } catch (RuntimeException ignored) {}
        }
        for (JSONObject row : tagged) {
            long rowId = row.optLong("id");
            db.delete("entries", "id=?", new String[]{Long.toString(rowId)});
            try { searchIndex.remove(db, rowId); } catch (RuntimeException ignored) {}
            if (archive != null) archive.delete(rowId); else MemoryArchive.markDeleted(narrative(), rowId);
            MemorySink sink = memorySink;
            if (sink != null) sink.onEntryDeleted(rowId);
            refs.add("entry:" + rowId);
            cascadeRoots.add("entry:" + rowId);
        }
        if (!safeWork.isBlank()) cascadeRoots.add("work:" + safeWork);
        long cascadeGeneration = workGeneration > 0 ? workGeneration : deletionGeneration();
        eraseDerivedRows(db, List.of(), cascadeRoots, safeWork, cascadeGeneration, "work_delete");
        // Phase 16 feature-state cache sync (humor/reflection JSON state); schema v6 tables/tombstones already erased above.
        for (JSONObject row : tagged) {
            long rowId = row.optLong("id");
            try { Phase16DeletionHooks.onEntryDeleted(narrative(), rowId, row.optString("body"), now); } catch (RuntimeException ignored) {}
        }
        try { Phase16DeletionHooks.onWorkDeleted(narrative(), safeTitle, safeWork, now); } catch (RuntimeException ignored) {}
        java.util.Set<String> diaryRefs = new java.util.HashSet<>(refs);
        if (!safeWork.isEmpty()) diaryRefs.add("work:" + safeWork);
        if (!safeWork.isEmpty() || !refs.isEmpty()) new Diary.Book(narrative()).forgetSources(diaryRefs, safeWork.isEmpty() ? null : safeTitle);
        if (!safeTitle.isBlank() || !deletedBodies.isEmpty()) {
            try {
                AdaptiveProfile profile = adaptation();
                if (!safeTitle.isBlank()) profile.forgetWork(safeTitle, System.currentTimeMillis());
                for (String body : deletedBodies) profile.forgetText(body, System.currentTimeMillis());
            } catch (RuntimeException ignored) {}
        }
        try { knowledge().forgetWork(safeWork, safeTitle); } catch (RuntimeException ignored) {}
        try { WorldModelSession.forgetStored(this, safeTitle); } catch (RuntimeException ignored) {}
        if (!safeWork.isEmpty()) { try { WorldModelSession.forgetStored(this, safeWork); } catch (RuntimeException ignored) {} }
        try { AutonomyHost.forgetStoredWork(this, safeTitle); } catch (RuntimeException ignored) {}
        if (!safeWork.isEmpty()) { try { AutonomyHost.forgetStoredWork(this, safeWork); } catch (RuntimeException ignored) {} }
        // PS-08: forget shared events by both stable work key and title (exact workId match previously missed one).
        try {
            EventTimeline timeline = EventTimeline.get(appContext);
            boolean changed = timeline.forgetWork(safeTitle);
            if (!safeWork.isEmpty() && !safeWork.equals(safeTitle)) changed |= timeline.forgetWork(safeWork);
            if (changed) timeline.flush();
        } catch (RuntimeException ignored) {}
        MemorySink sink = memorySink;
        if (sink != null) {
            try { sink.onDeletionPending(workGeneration, safeTitle, safeWork, entryIds); } catch (RuntimeException ignored) {}
        }
        return refs;
    }

    synchronized void setDisabled(long id, boolean disabled) {
        ContentValues values = new ContentValues();
        values.put("disabled", disabled ? 1 : 0);
        getWritableDatabase().update("entries", values, "id=?", new String[]{Long.toString(id)});
    }
    /** User explicit pin: protected from automatic retention/archiving, never from explicit delete/wipe. */
    synchronized void setPinned(long id, boolean pinned) {
        ContentValues values = new ContentValues();
        values.put("pinned", pinned ? 1 : 0);
        getWritableDatabase().update("entries", values, "id=?", new String[]{Long.toString(id)});
    }
    /** Rehearsal signal for retention; only accessibility counters change, confidence never inflates. */
    synchronized void noteRetrievals(Collection<Long> ids, long now) {
        if (ids == null || ids.isEmpty()) return;
        for (Long id : new LinkedHashSet<>(ids)) {
            if (id == null || id <= 0) continue;
            getWritableDatabase().execSQL("UPDATE entries SET retrieval_count=retrieval_count+1,last_retrieved_at=? WHERE id=?",
                    new Object[]{now, id});
        }
    }
    // ------------------------------------------------------------------ Phase 18 v6 ledger adapter helpers

    synchronized List<JSONObject> derivedLedgerRows() {
        List<JSONObject> out = new ArrayList<>();
        try (Cursor c = getReadableDatabase().rawQuery(
                "SELECT id,kind,scope,work_key,source_ids,generation,text,data,created_at,updated_at FROM derived_memories WHERE status='active' ORDER BY id", null)) {
            while (c.moveToNext()) {
                try {
                    JSONObject o = new JSONObject();
                    o.put("id", c.getLong(0)).put("kind", c.getString(1)).put("scope", c.getString(2))
                            .put("work_key", c.getString(3)).put("source_ids", new JSONArray(c.getString(4)))
                            .put("generation", c.getLong(5)).put("text", c.getString(6));
                    JSONObject data = null;
                    try { data = new JSONObject(c.getString(7) == null ? "{}" : c.getString(7)); } catch (Exception ignored) {}
                    o.put("importance", data == null ? 50 : data.optInt("importance", 50))
                            .put("pinned", data != null && data.optBoolean("pinned", false))
                            .put("created_at", c.getLong(8)).put("updated_at", c.getLong(9));
                    out.add(o);
                } catch (org.json.JSONException impossible) { throw new IllegalStateException(impossible); }
            }
        }
        return out;
    }

    synchronized Set<String> tombstonedSources() {
        LinkedHashSet<String> out = new LinkedHashSet<>();
        try (Cursor c = getReadableDatabase().rawQuery("SELECT DISTINCT target_id FROM " + TOMBSTONE_TABLE_NAME + " WHERE target_id LIKE '%:%'", null)) {
            while (c.moveToNext()) { String s = c.getString(0); if (s != null && !s.isBlank()) out.add(s); }
        } catch (RuntimeException ignored) {}
        return out;
    }

    synchronized boolean isTextTombstoned(String text) {
        return isTextTombstoned(getReadableDatabase(), text);
    }

    synchronized int derivedCount() {
        try (Cursor c = getReadableDatabase().rawQuery("SELECT COUNT(*) FROM derived_memories WHERE status='active'", null)) {
            return c.moveToFirst() ? c.getInt(0) : 0;
        } catch (RuntimeException ignored) { return 0; }
    }

    synchronized void delete(long id) {
        String deletedBody = "";
        String deletedWork = "";
        boolean exists = false;
        try (Cursor c = getReadableDatabase().query("entries", new String[]{"body", "work_key"}, "id=?",
                new String[]{Long.toString(id)}, null, null, null)) {
            if (c.moveToFirst()) { deletedBody = c.getString(0); deletedWork = c.getString(1); exists = true; }
        } catch (RuntimeException ignored) {}
        SQLiteDatabase db = getWritableDatabase();
        long now = System.currentTimeMillis();
        long generation;
        if (exists) {
            // PS-02/PS-15: durable tombstone (entry id + 16-hex text hash only, never raw text) is committed
            // before the row is removed, so a process kill cannot lose the deletion request.
            final String hash = dev.engawa.policy.PrivacySanitizer.textHash16(deletedBody);
            final String entryWork = deletedWork == null ? "" : deletedWork;
            generation = beginDeletion(db, "delete", false, gen -> {
                JSONObject rec = new JSONObject();
                try { rec.put("entryId", id).put("textHash", hash); }
                catch (org.json.JSONException impossible) { throw new IllegalStateException(impossible); }
                return new String[]{DEL_ENTRY_PREFIX + gen, rec.toString()};
            }, (d, gen) -> recordTombstone(d, gen, "entry", "entry:" + id, hash, now, "delete"));
        } else {
            generation = deletionGeneration();
        }
        List<String> roots = new ArrayList<>();
        roots.add("entry:" + id);
        if (!deletedWork.isBlank()) roots.add("work:" + deletedWork);
        // Derived summaries/jokes/reflections/preferences/relationships sourced from this entry (or same
        // work) are physically removed with transitive reverse-edge closure; pinned rows are user-deletable.
        eraseDerivedRows(db, List.of(), roots, deletedWork, generation, "delete");
        if (deletedBody != null && !deletedBody.isBlank()) {
            try { purgePersistedAdaptation(db, List.of(deletedBody), ""); } catch (RuntimeException ignored) {}
        }
        db.delete("entries", "id=?", new String[]{Long.toString(id)});
        try { searchIndex.remove(db, id); } catch (RuntimeException ignored) {}
        if (archive != null) archive.delete(id); else MemoryArchive.markDeleted(narrative(), id);
        MemorySink sink = memorySink;
        if (sink != null) sink.onEntryDeleted(id);
        // Phase 16 feature-state cache sync (humor/reflection JSON state); schema v6 tables/tombstones already erased above.
        try { Phase16DeletionHooks.onEntryDeleted(narrative(), id, deletedBody, now); } catch (RuntimeException ignored) {}
        // Deleting a memory removes the diary sentence written from it.
        new Diary.Book(narrative()).forgetSource("entry:" + id, null);
        if (deletedBody != null && !deletedBody.isBlank()) {
            // Cold-start purge: instantiate/load the persisted profile even when it was never created here.
            try { adaptation().forgetText(deletedBody, System.currentTimeMillis()); } catch (RuntimeException ignored) {}
            try { NarrativeMemory.forgetStoredText(narrative(), deletedBody); } catch (RuntimeException ignored) {}
            try { WorldModelSession.forgetStoredText(this, deletedBody); } catch (RuntimeException ignored) {}
            try { AutonomyHost.forgetStoredText(this, deletedBody); } catch (RuntimeException ignored) {}
            if (knowledge != null) { try { knowledge.forgetText(deletedBody); } catch (RuntimeException ignored) {} }
        }
    }
    synchronized void edit(long id, String body, int weight) {
        if (body.isBlank()) return;
        String clean = body.strip();
        String inferredWork = MemoryKeys.workKeyFromTaggedBody(clean);
        SQLiteDatabase db = getWritableDatabase();
        ContentValues values = new ContentValues();
        values.put("body", clean);
        values.put("weight", Math.max(1, Math.min(5, weight)));
        values.put("updated", System.currentTimeMillis());
        values.put("deletion_generation", deletionGeneration());
        if (!inferredWork.isBlank()) values.put("work_key", inferredWork);
        // Any edit changes indexed text; re-index which also refreshes the lexical cache. Never resurrects a tombstoned row.
        int updated = db.update("entries", values, "id=?", new String[]{Long.toString(id)});
        if (updated > 0) {
            try { searchIndex.index(db, id, clean); } catch (RuntimeException ignored) {}
        }
        if (archive != null) {
            MemoryArchive.Item old = archive.get(id);
            if (old != null) {
                archive.add(new MemoryArchive.Item(id, old.kind(), clean, old.source(), old.work(), old.person(),
                        System.currentTimeMillis(), Math.max(1, Math.min(5, weight)), old.confidence(), old.mediaMs(),
                        old.importance(), false, old.validTo()));
                archive.flush();
            }
        }
        MemorySink sink = memorySink;
        if (sink != null) sink.onEntryChanged(id);
    }
    /**
     * Explicit retention maintenance (not scheduled automatically; no new user setting). Automatic
     * forgetting only sets {@code archived=1} (soft, reversible by edit/add, still visible/exportable)
     * and never touches pinned rows. Explicit deletion remains {@link #delete(long)}/{@link #clearAll()}.
     */
    synchronized int applyRetention(MemoryRetention.Policy policy, long now, int capacity, int ttlDays) {
        if (policy == null || policy == MemoryRetention.Policy.CURRENT) return 0;
        SQLiteDatabase db = getWritableDatabase();
        record Row(long id, String kind, String source, int weight, int confidence, long updated,
                   String workKey, int retrievalCount, long lastRetrievedAt) {}
        List<Row> rows = new ArrayList<>();
        try (Cursor c = db.rawQuery("SELECT id,kind,source,weight,confidence,updated,work_key,retrieval_count,last_retrieved_at "
                + "FROM entries WHERE kind NOT IN ('chat','log','feedback') AND disabled=0 AND archived=0 AND pinned=0", null)) {
            while (c.moveToNext()) {
                rows.add(new Row(c.getLong(0), c.getString(1), c.getString(2), c.getInt(3), c.getInt(4), c.getLong(5),
                        c.getString(6), c.getInt(7), c.getLong(8)));
            }
        }
        List<Row> archive = new ArrayList<>();
        if (policy == MemoryRetention.Policy.LRU) {
            if (capacity > 0 && rows.size() > capacity) {
                rows.sort((a, b) -> {
                    int c = Long.compare(Math.max(b.lastRetrievedAt, b.updated), Math.max(a.lastRetrievedAt, a.updated));
                    if (c != 0) return c;
                    c = Long.compare(b.updated, a.updated);
                    return c != 0 ? c : Long.compare(b.id, a.id);
                });
                archive.addAll(rows.subList(capacity, rows.size()));
            }
        } else if (policy == MemoryRetention.Policy.FIXED_TTL) {
            int days = ttlDays > 0 ? ttlDays : MemoryRetention.DEFAULT_TTL_DAYS;
            long cutoff = now - days * MemoryRetention.DAY_MS;
            for (Row r : rows) if (r.updated > 0 && r.updated <= cutoff) archive.add(r);
        } else {
            List<Row> kept = new ArrayList<>();
            for (Row r : rows) {
                double score = MemoryRetention.score(r.weight, r.confidence, "user".equals(r.source), r.retrievalCount, r.updated, now);
                if (score < MemoryRetention.ADAPTIVE_THRESHOLD) archive.add(r); else kept.add(r);
            }
            if (policy == MemoryRetention.Policy.HIERARCHICAL && capacity > 0 && kept.size() > capacity) {
                kept.sort((a, b) -> Double.compare(
                        MemoryRetention.score(b.weight, b.confidence, "user".equals(b.source), b.retrievalCount, b.updated, now),
                        MemoryRetention.score(a.weight, a.confidence, "user".equals(a.source), a.retrievalCount, a.updated, now)));
                archive.addAll(kept.subList(capacity, kept.size()));
            }
        }
        if (archive.isEmpty()) return 0;
        db.beginTransaction();
        try {
            for (Row r : archive) {
                ContentValues v = new ContentValues();
                v.put("archived", 1);
                db.update("entries", v, "id=? AND pinned=0", new String[]{Long.toString(r.id)});
            }
            db.setTransactionSuccessful();
        } finally { db.endTransaction(); }
        if (policy == MemoryRetention.Policy.HIERARCHICAL) {
            // Digest summaries are derived records: each carries entry source ids, so deleting any
            // archived original cascades to (and removes) the summary. One digest per work/kind group
            // replaces the previous digest for that group, keeping derived state bounded over time.
            java.util.LinkedHashMap<String, List<Row>> groups = new java.util.LinkedHashMap<>();
            for (Row r : archive) {
                String group = r.workKey == null || r.workKey.isBlank() ? r.kind : r.workKey;
                groups.computeIfAbsent(group, k -> new ArrayList<>()).add(r);
            }
            long generation = deletionGeneration();
            for (var e : groups.entrySet()) {
                List<Row> groupRows = e.getValue();
                groupRows.sort((a, b) -> {
                    int c = Integer.compare(b.weight, a.weight);
                    return c != 0 ? c : Long.compare(b.updated, a.updated);
                });
                List<String> sources = new ArrayList<>();
                for (int i = 0; i < Math.min(32, groupRows.size()); i++) sources.add("entry:" + groupRows.get(i).id);
                if (sources.isEmpty()) continue;
                String group = e.getKey();
                boolean isWork = groupRows.stream().anyMatch(r -> r.workKey != null && !r.workKey.isBlank());
                String work = isWork ? group : "";
                String scope = "digest:" + Integer.toHexString(group.hashCode());
                List<Long> oldIds = new ArrayList<>();
                try (Cursor c = db.rawQuery("SELECT id FROM derived_memories WHERE kind='digest' AND scope=? AND status='active'",
                        new String[]{scope})) {
                    while (c.moveToNext()) oldIds.add(c.getLong(0));
                }
                if (!oldIds.isEmpty()) eraseDerivedRows(db, oldIds, List.of(), "", generation, "digest_replace");
                addDerived(generation, "digest", scope, work,
                        "記憶要約: " + group + " / " + groupRows.size() + "件のアーカイブ記憶（元記憶の削除に連動）", sources);
            }
        }
        return archive.size();
    }

    String exportMemories() { return new JSONArray(rows("memory", 10000)).toString(); }
    synchronized void importMemories(String raw) throws Exception {
        JSONArray entries = new JSONArray(raw);
        if (entries.length() > 10000) throw new IllegalArgumentException("記憶の件数が上限を超えています");
        SQLiteDatabase db = getWritableDatabase();
        db.beginTransaction();
        try {
            for (int i = 0; i < entries.length(); i++) {
                JSONObject row = entries.getJSONObject(i);
                String kind = row.getString("kind");
                if (!Rules.MEMORY_KINDS.contains(kind)) throw new IllegalArgumentException("記憶の分類が不正です");
                String source = row.optString("source");
                if (!source.equals("user") && !source.equals("ai")) source = "import";
                // PS-01: every imported row is sanitized regardless of its source label (a backup can claim "user").
                String importedBody = Rules.redact(row.getString("body"));
                if (importedBody.isBlank()) continue;
                long id = write(db, kind, importedBody, source, row.optInt("weight", 3),
                        row.optLong("updated", System.currentTimeMillis()), row.optInt("confidence", 100),
                        row.optString("work_key", ""), row.optString("event_key", ""),
                        MemoryKeys.parseSourceIds(row.optString("source_ids", "[]")),
                        row.optLong("pinned", 0) != 0, row.optInt("archived", 0));
                if (row.optLong("disabled") != 0 && id >= 0) {
                    ContentValues off = new ContentValues();
                    off.put("disabled", 1);
                    db.update("entries", off, "id=?", new String[]{Long.toString(id)});
                }
                if (id > 0) {
                    MemorySink sink = memorySink;
                    if (sink != null) sink.onEntryChanged(id);
                }
            }
            db.setTransactionSuccessful();
        } finally { db.endTransaction(); }
        if (archive != null) {
            try {
                archive.migrate(rows("memory", 10000), System.currentTimeMillis());
                archive.flush();
            } catch (RuntimeException ignored) {}
        }
    }
    @android.annotation.SuppressLint("ApplySharedPref") // Erasure must persist before reporting completion.
    synchronized void clearAll() {
        SQLiteDatabase db = getWritableDatabase();
        long now = System.currentTimeMillis();
        // PS-02/PS-15: durable full-wipe generation + pending episodic-erase marker is committed FIRST.
        // If this transaction fails, clearAll throws before deleting anything; callers must not report success.
        long generation = beginDeletion(db, "clearAll", true,
                gen -> new String[]{DEL_EPISODE_WIPE, Long.toString(gen)},
                (d, gen) -> recordTombstone(d, gen, "full_wipe", "all", "", now, "clearAll"));
        // Invalidate every queued/delayed writer (AutonomyHost/narrative/diary/timeline/world model/Shadow).
        clearEpoch.incrementAndGet();
        if (adaptation != null) { try { adaptation.onStoreCleared(); } catch (RuntimeException ignored) {} }
        // `knowledge` is lazy: drop the table even when this Store instance never created KnowledgeGateway.
        try { db.execSQL("DROP TABLE IF EXISTS knowledge_index"); } catch (RuntimeException ignored) {}
        knowledge = null;
        // This PRAGMA returns a row, which execSQL rejects on Android ("Queries can be performed using ... rawQuery").
        try (Cursor pragma = db.rawQuery("PRAGMA secure_delete=ON", null)) { pragma.moveToFirst(); }
        db.delete("entries", null, null);
        db.delete("narrative", null, null);
        db.delete("api_usage", null, null);
        db.delete("derived_sources", null, null);
        db.delete("derived_memories", null, null);
        db.delete(TOMBSTONE_TABLE_NAME, null, null);
        db.delete("memory_search_postings", null, null);
        db.delete("memory_search_docs", null, null);
        db.delete("memory_search_stats", null, null);
        db.delete("memory_search_meta", null, null);
        searchIndex.close();
        db.execSQL("VACUUM");
        try { MemorySearchIndex.ensureSchema(db); } catch (RuntimeException ignored) {}
        recordTombstone(db, generation, "full_wipe", "all", "", now, "clearAll");
        archive = null;
        RuntimeException episodicFailure = null;
        MemorySink sink = memorySink;
        if (sink != null) {
            // Synchronous physical erase of the episodic DB (even if its worker is blocked) so an immediate
            // process death/manual restart cannot recall deleted rows. The durable marker stays until the
            // worker/startup recovery also clears the in-memory engine and completes the marker.
            try { sink.onClearedSynchronously(generation); }
            catch (RuntimeException failed) { episodicFailure = failed; }
            try { sink.onCleared(); } catch (RuntimeException failed) { if (episodicFailure == null) episodicFailure = failed; }
        }
        try { EventTimeline.onStoreCleared(); } catch (RuntimeException ignored) {}
        // Phase 14: stop/wipe clears SHADOW counters and privacy-minimized numeric log.
        ShadowEvaluationLog.bumpEpoch();
        SpontaneousSpeechIntegration.resetSession();
        try { ShadowEvaluationLog.clearAll(ShadowEvaluationLog.dirFor(appContext)); } catch (RuntimeException ignored) {}
        boolean prefsCleared = prefs.edit().clear().commit();
        if (!prefsCleared) throw new IllegalStateException("Settings could not be erased");
        if (episodicFailure != null) {
            throw new IllegalStateException("Episodic memory erase did not complete; pending recovery is recorded", episodicFailure);
        }
    }

    // ==================== API usage (read-only tab) ====================

    /** Idempotent: INSERT OR IGNORE on the attempt id, so a repeated settle cannot add a second row. */
    ApiUsage.Log usageLog() {
        return call -> {
            synchronized (Store.this) {
                ContentValues v = new ContentValues();
                v.put("id", call.id()); v.put("at", call.at()); v.put("day", call.day()); v.put("month", call.month());
                v.put("purpose", call.purpose()); v.put("model", call.model()); v.put("outcome", call.outcome().name());
                if (call.input() != null) v.put("input", call.input());
                if (call.output() != null) v.put("output", call.output());
                if (call.hit() != null) v.put("hit", call.hit());
                if (call.costMicros() != null) v.put("cost_micros", call.costMicros());
                v.put("reserved_micros", call.reservedMicros()); v.put("price_id", call.priceId());
                v.put("jpy_per_usd", call.jpyPerUsd());
                SQLiteDatabase db = getWritableDatabase();
                db.insertWithOnConflict("api_usage", null, v, SQLiteDatabase.CONFLICT_IGNORE);
                // Thirteen months are enough for the month switcher.
                db.delete("api_usage", "month < ?", new String[]{java.time.YearMonth.parse(call.month()).minusMonths(12).toString()});
            }
        };
    }

    /**
     * Freezes the provider-reported totals of the current month that were counted before per-call logging began
     * (pre-0.6 builds kept only monthly totals). Runs once; earlier days and purposes stay unknown, never invented.
     */
    synchronized void usageBaseline() {
        if (prefs.contains("usageLogSince")) return;
        String month = java.time.YearMonth.now().toString();
        var edit = prefs.edit().putString("usageLogSince", java.time.LocalDate.now().toString());
        if (month.equals(prefs.getString("reportedMonth", "")) && prefs.getLong("reportedInput", 0) + prefs.getLong("reportedOutput", 0) > 0) {
            edit.putString("usageLegacyMonth", month)
                    .putLong("usageLegacyInput", prefs.getLong("reportedInput", 0))
                    .putLong("usageLegacyOutput", prefs.getLong("reportedOutput", 0))
                    .putLong("usageLegacyHits", Math.min(prefs.getLong("reportedInput", 0), prefs.getLong("cacheHits", 0)));
        }
        edit.apply();
    }

    synchronized ApiUsage.Legacy usageLegacy() {
        String month = prefs.getString("usageLegacyMonth", "");
        if (month.isEmpty()) return null;
        return new ApiUsage.Legacy(month, prefs.getLong("usageLegacyInput", 0), prefs.getLong("usageLegacyOutput", 0),
                prefs.getLong("usageLegacyHits", 0), ApiUsage.JPY_PER_USD);
    }

    synchronized java.time.LocalDate usageLogSince() {
        String since = prefs.getString("usageLogSince", "");
        try { return since.isEmpty() ? null : java.time.LocalDate.parse(since); } catch (RuntimeException bad) { return null; }
    }

    synchronized List<ApiUsage.Call> usageRows(String month) {
        List<ApiUsage.Call> out = new ArrayList<>();
        try (Cursor c = getReadableDatabase().query("api_usage", new String[]{"id","at","day","month","purpose","model","outcome",
                "input","output","hit","cost_micros","reserved_micros","price_id","jpy_per_usd"}, "month=?", new String[]{month},
                null, null, "at, rowid")) {
            while (c.moveToNext()) {
                ApiUsage.Outcome outcome;
                try { outcome = ApiUsage.Outcome.valueOf(c.getString(6)); } catch (RuntimeException unknown) { outcome = ApiUsage.Outcome.UNREPORTED; }
                out.add(new ApiUsage.Call(c.getString(0), c.getLong(1), c.getString(2), c.getString(3), c.getString(4), c.getString(5),
                        outcome, c.isNull(7) ? null : c.getLong(7), c.isNull(8) ? null : c.getLong(8), c.isNull(9) ? null : c.getLong(9),
                        c.isNull(10) ? null : c.getDouble(10), c.getLong(11), c.getString(12), c.getDouble(13)));
            }
        }
        return out;
    }

    /** Months with a record, newest first; always includes the current month. */
    synchronized List<java.time.YearMonth> usageMonths() {
        java.util.TreeSet<java.time.YearMonth> months = new java.util.TreeSet<>(java.util.Comparator.reverseOrder());
        months.add(java.time.YearMonth.now());
        try (Cursor c = getReadableDatabase().rawQuery("SELECT DISTINCT month FROM api_usage", null)) {
            while (c.moveToNext()) try { months.add(java.time.YearMonth.parse(c.getString(0))); } catch (RuntimeException ignored) {}
        }
        var legacy = usageLegacy();
        if (legacy != null) try { months.add(java.time.YearMonth.parse(legacy.month())); } catch (RuntimeException ignored) {}
        return new ArrayList<>(months);
    }
}

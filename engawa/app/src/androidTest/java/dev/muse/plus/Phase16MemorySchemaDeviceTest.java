package dev.muse.plus;

import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;
import java.util.ArrayList;
import java.util.List;
import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.After;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import static org.junit.Assert.*;

/**
 * Phase 16 Android-framework tests for schema v6 migration, stable provenance, deletion propagation,
 * crash-safe recovery and SQLite-index search at the framework boundary (synthetic data only).
 */
@RunWith(AndroidJUnit4.class)
public class Phase16MemorySchemaDeviceTest {
    private Context context;
    private final List<String> dbs = new ArrayList<>();

    @Before public void setUp() { context = InstrumentationRegistry.getInstrumentation().getTargetContext(); }
    @After public void tearDown() {
        for (String name : dbs) try { context.deleteDatabase(name); } catch (RuntimeException ignored) {}
    }
    private String db(String tag) {
        String name = "phase16-" + tag + "-" + System.nanoTime() + ".db";
        dbs.add(name);
        return name;
    }

    /** Builds a Phase 15 (version 5) muse.db by hand before opening through Store. */
    private void createV5File(String name) {
        java.io.File file = context.getDatabasePath(name);
        file.getParentFile().mkdirs();
        SQLiteDatabase old = SQLiteDatabase.openOrCreateDatabase(file, null);
        try {
            old.execSQL("CREATE TABLE entries (id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, body TEXT NOT NULL, "
                    + "source TEXT NOT NULL, weight INTEGER NOT NULL, updated INTEGER NOT NULL, "
                    + "confidence INTEGER NOT NULL DEFAULT 100, disabled INTEGER NOT NULL DEFAULT 0, UNIQUE(kind,body,source))");
            old.execSQL("CREATE TABLE narrative (key TEXT PRIMARY KEY, body TEXT NOT NULL, updated INTEGER NOT NULL)");
            old.execSQL("CREATE TABLE api_usage (id TEXT PRIMARY KEY, at INTEGER NOT NULL, day TEXT NOT NULL, month TEXT NOT NULL, "
                    + "purpose TEXT NOT NULL, model TEXT NOT NULL, outcome TEXT NOT NULL, input INTEGER, output INTEGER, hit INTEGER, "
                    + "cost_micros REAL, reserved_micros INTEGER NOT NULL, price_id TEXT NOT NULL, jpy_per_usd REAL NOT NULL)");
            old.execSQL("CREATE INDEX api_usage_month ON api_usage(month, day)");
            old.execSQL("CREATE TABLE deletion_state (key TEXT PRIMARY KEY, value TEXT NOT NULL)");
            ContentValues row = new ContentValues();
            row.put("kind", "episode");
            row.put("body", "星降るアニメ 第3話 灯台の鍵 作品指定「星降るアニメ 第3話」 秘密の合図");
            row.put("source", "user"); row.put("weight", 4); row.put("updated", 1_700_000_000_000L);
            row.put("confidence", 90); row.put("disabled", 0);
            old.insertOrThrow("entries", null, row);
            ContentValues legacy = new ContentValues();
            legacy.put("kind", "long"); legacy.put("body", "旧版の記憶 緑茶"); legacy.put("source", "user");
            legacy.put("weight", 3); legacy.put("updated", 1_700_000_100_000L);
            old.insertOrThrow("entries", null, legacy);
            old.execSQL("INSERT INTO deletion_state(key,value) VALUES('generation','7')");
            old.execSQL("INSERT INTO narrative(key,body,updated) VALUES('work:test','{\"title\":\"星降るアニメ\"}',1)");
            old.setVersion(5);
        } finally { old.close(); }
    }

    @Test public void migratesV5DatabasePreservingRowsAndBuildsV6Structures() throws Exception {
        String name = db("migrate");
        createV5File(name);
        Store store = new Store(context, name);
        try {
            assertEquals(6, store.getReadableDatabase().getVersion());
            List<JSONObject> rows = store.rows("memory", 50);
            assertEquals("both legacy rows kept", 2, rows.size());
            JSONObject tagged = rows.stream().filter(r -> r.optString("body").contains("星降るアニメ")).findFirst().orElseThrow();
            assertEquals("work_key backfilled from explicit tag", "星降るアニメ", tagged.optString("work_key"));
            assertEquals(0, tagged.optLong("pinned"));
            assertEquals(0, tagged.optLong("archived"));
            assertEquals("[]", tagged.optString("source_ids"));
            try (Cursor c = store.getReadableDatabase().rawQuery("SELECT deletion_generation FROM entries WHERE id=?",
                    new String[]{Long.toString(tagged.optLong("id"))})) {
                assertTrue(c.moveToFirst());
                assertEquals(7L, c.getLong(0));
            }
            assertFalse("search index backfilled during migration",
                    store.searchMemories("灯台の鍵", SqliteMemorySearch.Filter.all(), 5, true).isEmpty());
            assertFalse("related query beyond legacy structure finds migrated row",
                    store.related("灯台の鍵").isEmpty());
            for (String table : new String[]{"derived_memories", "derived_sources", "deletion_tombstones",
                    "memory_search_docs", "memory_search_postings", "memory_search_meta"}) {
                try (Cursor c = store.getReadableDatabase().rawQuery(
                        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", new String[]{table})) {
                    assertTrue("missing table " + table, c.moveToFirst());
                }
            }
            try (Cursor c = store.getReadableDatabase().rawQuery("PRAGMA table_info(entries)", null)) {
                List<String> cols = new ArrayList<>();
                while (c.moveToNext()) cols.add(c.getString(c.getColumnIndexOrThrow("name")));
                for (String col : new String[]{"work_key", "event_key", "source_ids", "pinned", "archived",
                        "retrieval_count", "last_retrieved_at", "deletion_generation"}) {
                    assertTrue("entries missing " + col, cols.contains(col));
                }
            }
            assertEquals("7", store.getReadableDatabase().compileStatement("SELECT value FROM deletion_state WHERE key='generation'").simpleQueryForString());
        } finally { store.close(); }
    }

    /** Published 0.5.1-preview used Store schema v3 (entries + narrative, no api_usage/deletion_state). */
    @Test public void migratesVersion3DatabaseLikePublished051WithoutLosingData() throws Exception {
        String name = db("migrate051");
        java.io.File file = context.getDatabasePath(name);
        file.getParentFile().mkdirs();
        SQLiteDatabase old = SQLiteDatabase.openOrCreateDatabase(file, null);
        try {
            old.execSQL("CREATE TABLE entries (id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, body TEXT NOT NULL, "
                    + "source TEXT NOT NULL, weight INTEGER NOT NULL, updated INTEGER NOT NULL, confidence INTEGER NOT NULL DEFAULT 100, "
                    + "disabled INTEGER NOT NULL DEFAULT 0, UNIQUE(kind,body,source))");
            old.execSQL("CREATE TABLE narrative (key TEXT PRIMARY KEY, body TEXT NOT NULL, updated INTEGER NOT NULL)");
            ContentValues row = new ContentValues();
            row.put("kind", "episode"); row.put("body", "0.5.1の記憶 星降りの灯台 作品指定「星降るアニメ 第1話」 大切な約束");
            row.put("source", "user"); row.put("weight", 4); row.put("updated", 1_700_000_000_000L);
            row.put("confidence", 100); row.put("disabled", 0);
            old.insertOrThrow("entries", null, row);
            old.execSQL("INSERT INTO narrative(key,body,updated) VALUES('bond','{\"works\":{}}',1700000000000)");
            old.execSQL("INSERT INTO narrative(key,body,updated) VALUES('diary:2026-01-01','{\"body\":\"日記\"}',1700000000000)");
            old.setVersion(3);
        } finally { old.close(); }
        Store store = new Store(context, name);
        try {
            assertEquals(6, store.getReadableDatabase().getVersion());
            JSONObject saved = store.rows("memory", 10).stream().findFirst().orElseThrow();
            assertEquals("0.5.1 memory body preserved", "0.5.1の記憶 星降りの灯台 作品指定「星降るアニメ 第1話」 大切な約束", saved.optString("body"));
            assertEquals("4", Integer.toString(saved.optInt("weight")));
            assertEquals("星降るアニメ", saved.optString("work_key"));
            assertEquals("v3 narrative rows preserved", "{\"works\":{}}", store.narrative().read("bond"));
            assertNotNull(store.narrative().read("diary:2026-01-01"));
            assertFalse("new SQLite index finds migrated 0.5.1 memory", store.searchMemories("星降りの灯台", SqliteMemorySearch.Filter.all(), 5, true).isEmpty());
            for (String table : new String[]{"api_usage", "deletion_state", "derived_memories", "memory_search_postings"}) {
                try (Cursor c = store.getReadableDatabase().rawQuery("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", new String[]{table})) {
                    assertTrue("missing " + table, c.moveToFirst());
                }
            }
            // 0.5.1 export-style JSON import remains idempotent and redacted at boundary.
            String export = new JSONArray().put(new JSONObject().put("kind", "study").put("body", "0.5.1から復元した勉強メモ")
                    .put("source", "user").put("weight", 3).put("updated", 1_700_000_000_000L)).toString();
            store.importMemories(export);
            store.importMemories(export);
            assertTrue(store.searchMemories("勉強メモ", SqliteMemorySearch.Filter.all(), 5, true).stream().anyMatch(h -> h.doc().body.contains("復元した勉強メモ")));
        } finally { store.close(); }
    }

    @Test public void failedMigrationRollsBackAndLeavesLegacyDatabaseReadable() {
        String name = db("failmig");
        java.io.File file = context.getDatabasePath(name);
        file.getParentFile().mkdirs();
        SQLiteDatabase old = SQLiteDatabase.openOrCreateDatabase(file, null);
        try {
            old.execSQL("CREATE TABLE entries (id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, body TEXT NOT NULL, "
                    + "source TEXT NOT NULL, weight INTEGER NOT NULL, updated INTEGER NOT NULL, "
                    + "confidence INTEGER NOT NULL DEFAULT 100, disabled INTEGER NOT NULL DEFAULT 0, UNIQUE(kind,body,source))");
            old.execSQL("CREATE TABLE narrative (key TEXT PRIMARY KEY, body TEXT NOT NULL, updated INTEGER NOT NULL)");
            old.execSQL("CREATE TABLE api_usage (id TEXT PRIMARY KEY, at INTEGER NOT NULL, day TEXT NOT NULL, month TEXT NOT NULL, "
                    + "purpose TEXT NOT NULL, model TEXT NOT NULL, outcome TEXT NOT NULL, input INTEGER, output INTEGER, hit INTEGER, "
                    + "cost_micros REAL, reserved_micros INTEGER NOT NULL, price_id TEXT NOT NULL, jpy_per_usd REAL NOT NULL)");
            old.execSQL("CREATE TABLE deletion_state (key TEXT PRIMARY KEY, value TEXT NOT NULL)");
            old.execSQL("INSERT INTO entries(kind,body,source,weight,updated,confidence,disabled) VALUES('episode','移行失敗テスト 作品指定「灯台」 記憶','user',3,1000,100,0)");
            old.execSQL("CREATE TRIGGER block_v6 BEFORE UPDATE ON entries BEGIN SELECT RAISE(ABORT,'v6 blocked'); END");
            old.setVersion(5);
        } finally { old.close(); }
        Store store = new Store(context, name);
        try {
            assertThrows("opening/using must surface failed migration", RuntimeException.class, () -> store.rows("memory", 10));
        } finally {
            try { store.close(); } catch (RuntimeException ignored) {}
        }
        SQLiteDatabase raw = SQLiteDatabase.openDatabase(file.getPath(), null, SQLiteDatabase.OPEN_READONLY);
        try {
            assertEquals("schema version remains 5 after rollback", 5, raw.getVersion());
            try (Cursor c = raw.rawQuery("SELECT COUNT(*), MIN(body) FROM entries", null)) {
                assertTrue(c.moveToFirst());
                assertEquals(1, c.getInt(0));
                assertEquals("移行失敗テスト 作品指定「灯台」 記憶", c.getString(1));
            }
            try (Cursor c = raw.rawQuery("PRAGMA table_info(entries)", null)) {
                while (c.moveToNext()) assertNotEquals("work_key", c.getString(c.getColumnIndexOrThrow("name")));
            }
        } finally { raw.close(); }
    }

    @Test public void entryDeleteCascadesDerivedClosureAndBlocksStaleWritersAfterRestart() throws Exception {
        String name = db("cascade");
        Store store = new Store(context, name);
        long a = store.addDetailed("episode", "削除対象の原記憶 星灯り", "user", 4, 90,
                "星降るアニメ", "evt-1", List.of(), true);
        long b = store.addDetailed("episode", "別作品の記憶 月明かり", "user", 3, 80,
                "別作品", "", List.of(), false);
        assertTrue(a > 0 && b > 0);
        long gen = store.deletionGeneration();
        long summary = store.addDerived(gen, "summary", "memory", "星降るアニメ", "要約: 星灯り", List.of("entry:" + a, "event:evt-1"));
        long joke = store.addDerived(gen, "inside_joke", "memory", "星降るアニメ", "内輪ネタ", List.of("derived:" + summary));
        long reflection = store.addDerived(gen, "reflection", "memory", "星降るアニメ", "考察", List.of("work:星降るアニメ"));
        long otherJoke = store.addDerived(gen, "inside_joke", "memory", "別作品", "別イベント", List.of("event:evt-2"));
        assertTrue(summary > 0 && joke > 0 && reflection > 0 && otherJoke > 0);
        assertEquals("unknown source fails closed", -1L,
                store.addDerived(gen, "summary", "memory", "", "unknown", List.of("entry:999999")));
        assertEquals("empty source fails closed", -1L,
                store.addDerived(gen, "summary", "memory", "", "empty", List.of()));
        assertEquals("malformed source fails closed", -1L,
                store.addDerived(gen, "summary", "memory", "", "bad", List.of("raw text")));
        assertEquals("stale generation fails closed", -1L,
                store.addDerived(gen - 1, "summary", "memory", "", "stale", List.of("entry:" + a)));

        store.delete(a);
        assertEquals("row deleted", 1, store.rows("memory", 50).size());
        assertFalse(store.searchMemories("星灯り", SqliteMemorySearch.Filter.all(), 5, true).stream().anyMatch(h -> h.doc().id == a));
        assertTrue("direct + transitive derived records removed",
                store.derivedMemories("summary", null, null).isEmpty()
                        && store.derivedMemories("inside_joke", null, null).stream().noneMatch(o -> o.optLong("id") == joke));
        assertTrue(store.derivedMemories("reflection", null, null).isEmpty());
        assertFalse("other work/event derived remains", store.derivedMemories("inside_joke", null, null).isEmpty());
        assertTrue("generation advanced", store.deletionGeneration() > gen);
        String tomb = store.deletionTombstones().toString();
        assertTrue("entry tombstone id recorded", tomb.contains("entry:" + a));
        assertFalse("tombstone never stores raw body", tomb.contains("星灯り") || tomb.contains("削除対象"));
        assertEquals("stale writer from old generation rejected", -1L,
                store.addDerived(gen, "inside_joke", "memory", "", "復活", List.of("entry:" + a)));
        assertEquals("new-generation writer with dead source rejected", -1L,
                store.addDerived(store.deletionGeneration(), "inside_joke", "memory", "", "復活", List.of("entry:" + a)));

        assertTrue("deleteDerivedBySources removes derived and tombstones event",
                store.deleteDerivedBySources(List.of("event:evt-2"), "event_delete") >= 1);
        assertTrue(store.derivedMemories("inside_joke", null, null).isEmpty());
        assertEquals("tombstoned event source cannot be reused", -1L,
                store.addDerived(store.deletionGeneration(), "inside_joke", "memory", "", "reuse", List.of("event:evt-2")));

        // Pinned row: protected from automatic archiving, still explicitly deletable, and derived closes with it.
        store.setPinned(b, true);
        long pinSummary = store.addDerived(store.deletionGeneration(), "summary", "memory", "別作品", "ピン要約", List.of("entry:" + b));
        assertTrue(pinSummary > 0);
        store.delete(b);
        assertTrue(store.derivedMemories("summary", null, null).isEmpty());
        assertTrue(store.rows("memory", 50).isEmpty());
        store.close();

        Store reopened = new Store(context, name);
        try {
            assertTrue("deleted rows stay gone after restart", reopened.rows("memory", 50).isEmpty());
            assertTrue(reopened.derivedMemories(null, null, null).isEmpty());
            assertTrue(reopened.searchMemories("月明かり", SqliteMemorySearch.Filter.all(), 5, true).isEmpty());
            assertTrue(reopened.deletionTombstones().toString().contains("entry:" + b));
        } finally { reopened.close(); }
    }

    @Test public void workDeleteUsesStableKeyAndCascadesWithoutPrefixCollision() throws Exception {
        String name = db("workdel");
        Store store = new Store(context, name);
        long w1 = store.addDetailed("episode", "作品指定「星降るアニメ 第1話」 鍵を見つけた", "user", 4, 90,
                "星降るアニメ", "", List.of(), false);
        long w2 = store.addDetailed("episode", "作品指定「星降るアニメ 続編 第1話」 別の鍵", "user", 4, 90,
                "星降るアニメ 続編", "", List.of(), false);
        long w3 = store.addDetailed("episode", "明示work_keyのみの記憶", "user", 3, 80,
                "星降るアニメ", "", List.of(), false);
        assertTrue(w1 > 0 && w2 > 0 && w3 > 0);
        long gen = store.deletionGeneration();
        long d1 = store.addDerived(gen, "summary", "memory", "星降るアニメ", "要約", List.of("work:星降るアニメ"));
        long d2 = store.addDerived(gen, "inside_joke", "memory", "星降るアニメ 続編", "続編ネタ", List.of("entry:" + w2));
        java.util.Set<String> removed = store.deleteWorkEntries("星降るアニメ", "星降るアニメ");
        assertEquals("exact stable work key/tag rows removed", 2, removed.size());
        assertTrue(removed.contains("entry:" + w1) && removed.contains("entry:" + w3));
        List<JSONObject> rows = store.rows("memory", 50);
        assertEquals(1, rows.size());
        assertEquals(w2, rows.get(0).optLong("id"));
        assertTrue("work-sourced derived removed", store.derivedMemories("summary", null, null).isEmpty());
        assertTrue("other work derived retained", store.derivedMemories("inside_joke", null, null).stream().anyMatch(o -> o.optLong("id") == d2));
        assertTrue(store.deletionTombstones().toString().contains("work:星降るアニメ"));
        store.close();
        Store reopened = new Store(context, name);
        try {
            assertEquals("survivor survives restart", 1, reopened.rows("memory", 50).size());
            assertTrue(reopened.derivedMemories("summary", null, null).isEmpty());
        } finally { reopened.close(); }
    }

    @Test public void consentWithdrawalAndFullWipeClearDerivedStateAndTombstonesOnlyKeepIds() throws Exception {
        String name = db("wipe");
        Store store = new Store(context, name);
        long e = store.addDetailed("episode", "物語の原記憶 灯台", "user", 4, 90, "灯台", "", List.of(), true);
        assertTrue(e > 0);
        store.narrative().write("work:灯台", "{\"title\":\"灯台\"}");
        store.narrative().write("bond", "{\"work\":\"灯台\"}");
        store.narrative().write("diary:2026-12-20", "{\"body\":\"日記は別スコープ\"}");
        long gen = store.deletionGeneration();
        long story = store.addDerived(gen, "summary", "narrativeMemory", "灯台", "物語要約", List.of("entry:" + e));
        long lens = store.addDerived(gen, "inside_joke", "memory", "灯台", "内輪ネタ", List.of("entry:" + e));
        assertTrue(story > 0 && lens > 0);
        store.withdrawNarrativeConsent();
        assertTrue("work/bond/predictions/world narrative rows erased", store.narrative().read("work:灯台") == null
                && store.narrative().read("bond") == null);
        assertNotNull("unrelated diary scope retained", store.narrative().read("diary:2026-12-20"));
        assertTrue("narrativeMemory derived erased", store.derivedMemories("summary", null, null).isEmpty());
        assertTrue("unrelated memory-scope derived retained", store.derivedMemories("inside_joke", null, null).stream().anyMatch(o -> o.optLong("id") == lens));
        long beforeWipe = store.deletionGeneration();
        store.clearAll();
        assertTrue(store.rows("memory", 50).isEmpty());
        assertTrue(store.derivedMemories(null, null, null).isEmpty());
        assertTrue(store.searchMemories("灯台", SqliteMemorySearch.Filter.all(), 5, true).isEmpty());
        assertTrue("full wipe leaves no raw narrative/diary data", store.narrative().keys("").isEmpty());
        List<JSONObject> tombs = store.deletionTombstones();
        assertEquals("only full-wipe tombstone survives", 1, tombs.size());
        assertEquals("full_wipe", tombs.get(0).optString("scope"));
        assertFalse("no raw text in tombstones", tombs.toString().contains("灯台") || tombs.toString().contains("物語"));
        assertEquals("new generation after wipe", beforeWipe + 1, store.deletionGeneration());
        assertEquals("stale generation write fails closed", -1L,
                store.addDerived(gen, "inside_joke", "memory", "灯台", "復活", List.of("entry:" + e)));
        long fresh = store.addDetailed("episode", "全削除後の新しい記憶 朝日", "user", 3, 90, "新作品", "", List.of(), false);
        assertTrue(fresh > 0);
        long freshDerived = store.addDerived(store.deletionGeneration(), "summary", "memory", "新作品", "新しい要約", List.of("entry:" + fresh));
        assertTrue(freshDerived > 0);
        // In the running app CompanionMemory completes the episode wipe marker; simulate that worker
        // acknowledgement so reopen recovery does not (correctly) re-apply the still-pending full wipe.
        store.completeEpisodeWipe(store.episodeWipeGeneration());
        store.close();
        Store reopened = new Store(context, name);
        try {
            assertEquals(1, reopened.rows("memory", 50).size());
            assertEquals(1, reopened.derivedMemories(null, null, null).size());
            assertTrue(reopened.searchMemories("朝日", SqliteMemorySearch.Filter.all(), 5, true).stream().anyMatch(h -> h.doc().id == fresh));
        } finally { reopened.close(); }
    }

    @Test public void searchIndexFindsOldestRowBeyondFiveHundredAndRespectsFiltersAndDeletion() throws Exception {
        String name = db("search");
        Store store = new Store(context, name);
        long oldest = store.addDetailed("episode", "最古の記憶 星灯りの鍵 特別な合図", "user", 5, 100,
                "作品Z", "evt-old", List.of(), true);
        for (int i = 1; i <= 600; i++) {
            long id = store.addDetailed("episode", "最近の通常記憶 " + i + " 木漏れ日", "user", 2, 80,
                    i % 2 == 0 ? "作品Y" : "作品X", "", List.of(), false);
            assertTrue(id > 0);
        }
        assertTrue("legacy rows() cap hides the oldest row", store.rows("memory", 500).stream().noneMatch(r -> r.optLong("id") == oldest));
        assertTrue("related finds the 601st oldest candidate", store.related("星灯り 鍵 合図").stream().anyMatch(r -> r.optLong("id") == oldest));
        assertTrue("long-tail prefilter finds oldest row beyond 500", store.like("星灯り 鍵 合図", 10).stream().anyMatch(r -> r.optLong("id") == oldest));
        List<SqliteMemorySearch.Hit> hits = store.searchMemories("最古 星灯り 鍵", SqliteMemorySearch.Filter.all(), 10, true);
        assertFalse(hits.isEmpty());
        assertEquals("oldest important memory ranks at top", oldest, hits.get(0).doc().id);
        assertTrue("work filter excludes rows of other works", store.searchMemories("木漏れ日",
                new SqliteMemorySearch.Filter("作品Z", "", 0, Long.MAX_VALUE, 0, ""), 10, true).isEmpty());
        assertFalse("work filter returns its own row", store.searchMemories("星灯り",
                new SqliteMemorySearch.Filter("作品Z", "", 0, Long.MAX_VALUE, 0, ""), 10, true).isEmpty());
        assertTrue("a different work filter does not match", store.searchMemories("星灯り",
                new SqliteMemorySearch.Filter("作品Y", "", 0, Long.MAX_VALUE, 0, ""), 10, true).isEmpty());
        assertTrue(store.searchMemories("最古 星灯り", new SqliteMemorySearch.Filter("作品Z", "evt-old", 0, Long.MAX_VALUE, 5, "episode"), 10, true)
                .stream().anyMatch(h -> h.doc().id == oldest));
        store.getWritableDatabase().execSQL("UPDATE entries SET updated=? WHERE id=?", new Object[]{1000L, oldest});
        assertTrue("time filter excludes much older row", store.searchMemories("最古 星灯り",
                new SqliteMemorySearch.Filter("", "", 5000, Long.MAX_VALUE, 0, ""), 10, true).stream()
                .noneMatch(h -> h.doc().id == oldest));
        assertTrue("to-time filter includes old row", store.searchMemories("最古 星灯り",
                new SqliteMemorySearch.Filter("", "", 0, 2000, 0, ""), 10, true).stream()
                .anyMatch(h -> h.doc().id == oldest));
        store.delete(oldest);
        store.close();
        Store reopened = new Store(context, name);
        try {
            assertTrue("deleted row not resurrected in search after reopen",
                    reopened.searchMemories("星灯り", SqliteMemorySearch.Filter.all(), 10, true).isEmpty());
            assertFalse("deleted row not in related after reopen",
                    reopened.related("星灯り").stream().anyMatch(r -> r.optLong("id") == oldest));
        } finally { reopened.close(); }
    }

    @Test public void retentionArchivesSoftlyProtectsPinsAndExplicitDeleteStillWins() throws Exception {
        String name = db("retention");
        Store store = new Store(context, name);
        long now = 1_800_000_000_000L;
        long old = now - 400L * MemoryRetention.DAY_MS;
        long noise = store.addDetailed("episode", "低重要ノイズ 記録", "ai", 1, 40, "作品N", "", List.of(), false);
        long important = store.addDetailed("episode", "重要な共同体験 星降り", "user", 5, 100, "作品I", "", List.of(), false);
        long pinned = store.addDetailed("episode", "ピン留め 星の記録", "ai", 1, 40, "作品P", "", List.of(), false);
        long recent = store.addDetailed("episode", "最近のノイズ 記録", "ai", 1, 40, "作品R", "", List.of(), false);
        store.setPinned(pinned, true);
        SQLiteDatabase db = store.getWritableDatabase();
        db.execSQL("UPDATE entries SET updated=?, archived=0 WHERE id IN (?,?,?)", new Object[]{old, noise, important, pinned});
        db.execSQL("UPDATE entries SET updated=?, archived=0 WHERE id=?", new Object[]{now, recent});
        int archived = store.applyRetention(MemoryRetention.Policy.ADAPTIVE, now, 0, 30);
        assertEquals(1, archived);
        JSONObject noiseRow = store.memoryRow(noise);
        JSONObject importantRow = store.memoryRow(important);
        JSONObject pinnedRow = store.memoryRow(pinned);
        assertNotNull(noiseRow); assertEquals(1, noiseRow.optLong("archived"));
        assertEquals("important old memory kept", 0, importantRow.optLong("archived"));
        assertEquals("pinned row never auto-archived", 0, pinnedRow.optLong("archived"));
        assertTrue("archived row hidden from search", store.searchMemories("低重要ノイズ", SqliteMemorySearch.Filter.all(), 5, true)
                .stream().noneMatch(h -> h.doc().id == noise));
        assertTrue("archived row hidden from related", store.related("低重要ノイズ").stream().noneMatch(r -> r.optLong("id") == noise));
        assertTrue("archived row remains visible/exportable", store.rows("memory", 50).stream().anyMatch(r -> r.optLong("id") == noise));
        // Explicit user deletion is stronger than auto-archive and pin.
        store.delete(noise);
        assertNull(store.memoryRow(noise));
        store.delete(pinned);
        assertNull("pinned rows are explicitly deletable", store.memoryRow(pinned));
        // TTL/LRU behavior on a fresh DB.
        store.close();
        String name2 = db("retention2");
        Store s2 = new Store(context, name2);
        try {
            long ttlOld = s2.addDetailed("episode", "TTL対象 古い記憶", "user", 3, 80, "", "", List.of(), false);
            long ttlRecent = s2.addDetailed("episode", "TTL対象 新しい記憶", "user", 3, 80, "", "", List.of(), false);
            s2.getWritableDatabase().execSQL("UPDATE entries SET updated=? WHERE id=?", new Object[]{now - 40L * MemoryRetention.DAY_MS, ttlOld});
            assertEquals(1, s2.applyRetention(MemoryRetention.Policy.FIXED_TTL, now, 0, 30));
            assertEquals(1, s2.memoryRow(ttlOld).optLong("archived"));
            assertEquals(0, s2.memoryRow(ttlRecent).optLong("archived"));
            s2.getWritableDatabase().execSQL("UPDATE entries SET updated=?, archived=0 WHERE id=?", new Object[]{now - 1000L, ttlOld});
            s2.getWritableDatabase().execSQL("UPDATE entries SET updated=?, archived=0 WHERE id=?", new Object[]{now, ttlRecent});
            assertEquals(1, s2.applyRetention(MemoryRetention.Policy.LRU, now, 1, 30));
            assertEquals("LRU archives oldest beyond capacity", 1, s2.memoryRow(ttlOld).optLong("archived"));
            s2.getWritableDatabase().execSQL("UPDATE entries SET archived=0 WHERE id IN (?,?)", new Object[]{ttlOld, ttlRecent});
            assertEquals(1, s2.applyRetention(MemoryRetention.Policy.HIERARCHICAL, now, 1, 30));
            assertFalse("hierarchical creates digest source-linked to archived entries", s2.derivedMemories("digest", null, null).isEmpty());
            long archivedId = s2.memoryRow(ttlOld).optLong("archived") == 1 ? ttlOld : ttlRecent;
            s2.delete(archivedId);
            assertTrue("deleting an archived original cascades to its digest", s2.derivedMemories("digest", null, null).isEmpty());
            s2.noteRetrievals(List.of(ttlRecent), now + 1000);
            assertTrue(s2.memoryRow(ttlRecent).optLong("retrieval_count") >= 1);
        } finally { s2.close(); }
    }
}

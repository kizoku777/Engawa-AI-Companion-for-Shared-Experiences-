package dev.muse.plus;

import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;
import dev.engawa.policy.PrivacySanitizer;
import java.util.List;
import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;
import org.junit.runner.RunWith;
import static org.junit.Assert.*;

@RunWith(AndroidJUnit4.class)
public final class StoreTest {
    @Test public void sharedExperienceFromSameAppRanksFirst() {
        Store store = Store.get(InstrumentationRegistry.getInstrumentation().getTargetContext());
        String marker = "思い出" + System.nanoTime();
        long related = store.add("episode", marker + " / com.fixture.game / 一緒に挑戦", "ai", 2);
        long other = store.add("episode", marker + " / com.fixture.other / 一緒に挑戦", "ai", 5);
        try {
            var matches = store.related("com.fixture.game " + marker + " 一緒に挑戦");
            assertFalse(matches.isEmpty());
            assertEquals(related, matches.get(0).optLong("id"));
        } finally { store.delete(related); store.delete(other); }
    }
    @Test public void savesMergesSearchesEditsExportsImportsAndDeletes() throws Exception {
        Store store = Store.get(InstrumentationRegistry.getInstrumentation().getTargetContext());
        String marker = "検証ガウス" + System.nanoTime();
        long id = store.add("study", marker + " の法則", "user", 3);
        long imported = -1;
        try {
            assertEquals(id, store.add("study", marker + " の法則", "user", 5));
            assertTrue(hasId(store, marker, id));
            store.edit(id, marker + " ベクトル", 4);
            var exported = new JSONArray(store.exportMemories());
            var selected = new JSONArray();
            for (int i = 0; i < exported.length(); i++) {
                var entry = exported.getJSONObject(i);
                if (entry.optLong("id") == id) selected.put(entry);
            }
            assertEquals(1, selected.length());
            assertEquals(4, selected.getJSONObject(0).getInt("weight"));
            store.delete(id);
            assertFalse(hasId(store, marker, id));
            // Phase 16 deletion contract: a deleted memory's text hash is tombstoned, so re-importing the
            // deleted backup row must not resurrect it.
            store.importMemories(selected.toString());
            assertFalse("deleted backup row must not be resurrected", hasId(store, marker, id));
            assertFalse(store.related(marker).stream().anyMatch(row -> row.optString("body").equals(marker + " ベクトル")));
            // Importing a different, non-deleted memory still works and is searchable.
            String fresh = marker + " 新規";
            selected.put(new org.json.JSONObject().put("kind", "study").put("body", fresh + " ベクトル")
                    .put("source", "user").put("weight", 4));
            store.importMemories(selected.toString());
            imported = store.related(fresh).stream().filter(row -> row.optString("body").equals(fresh + " ベクトル"))
                    .findFirst().orElseThrow().optLong("id");
            assertTrue(hasId(store, fresh, imported));
            assertThrows(Exception.class, () -> store.importMemories(
                    "[{\"kind\":\"study\",\"body\":\"" + marker + " transaction\"},{\"kind\":\"log\",\"body\":\"bad\"}]"));
            assertFalse(store.rows("memory", 500).stream().anyMatch(row -> row.optString("body").equals(marker + " transaction")));
        } finally {
            store.delete(id);
            if (imported >= 0) store.delete(imported);
        }
        assertFalse(hasId(store, marker, imported));
    }

    @Test public void disabledAndInferredMemoriesSurviveReopeningTheDatabase() {
        Store store = Store.get(InstrumentationRegistry.getInstrumentation().getTargetContext());
        String marker = "再起動確認" + System.nanoTime();
        long guess = store.add("episode", marker + " 勝利画面が出た", "ai", 2, 80);
        long hidden = store.add("long", marker + " 辛い物が好き", "user", 4);
        try {
            store.setDisabled(hidden, true);
            // Closing forces the next query to reopen muse.db from disk, as after an app restart.
            store.close();
            var rows = store.rows("memory", 500);
            var saved = rows.stream().filter(row -> row.optLong("id") == guess).findFirst().orElseThrow();
            assertEquals(80, saved.optInt("confidence"));
            assertTrue(rows.stream().anyMatch(row -> row.optLong("id") == hidden && row.optLong("disabled") == 1));
            assertTrue(hasId(store, marker + " 勝利画面", guess));
            assertFalse("disabled memories are not retrieved", hasId(store, marker + " 辛い物", hidden));
            store.setDisabled(hidden, false);
            assertTrue(hasId(store, marker + " 辛い物", hidden));
            assertTrue(ContextData.memories(store, marker + " 勝利画面").contains("AI の推測 確信度80"));
        } finally { store.delete(guess); store.delete(hidden); }
    }

    @Test public void versionOneDatabaseUpgradesWithoutLosingMemories() {
        var context = InstrumentationRegistry.getInstrumentation().getTargetContext().getApplicationContext();
        String name = "migration-" + System.nanoTime() + ".db";
        var file = context.getDatabasePath(name);
        file.getParentFile().mkdirs();
        try (var old = android.database.sqlite.SQLiteDatabase.openOrCreateDatabase(file, null)) {
            old.execSQL("CREATE TABLE entries (id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, body TEXT NOT NULL, source TEXT NOT NULL, weight INTEGER NOT NULL, updated INTEGER NOT NULL, UNIQUE(kind,body,source))");
            old.execSQL("INSERT INTO entries (kind, body, source, weight, updated) VALUES ('long', '旧版の記憶 緑茶', 'user', 3, 1)");
            old.setVersion(1);
        }
        Store upgraded = new Store(context, name);
        try {
            var rows = upgraded.rows("memory", 10);
            assertEquals(1, rows.size());
            assertEquals("旧版の記憶 緑茶", rows.get(0).optString("body"));
            assertEquals(100, rows.get(0).optInt("confidence"));
            assertEquals(0, rows.get(0).optLong("disabled"));
            assertEquals(1, upgraded.related("緑茶").size());
        } finally {
            upgraded.close();
            context.deleteDatabase(name);
        }
    }

    /**
     * P19-F03/P19-F05 tombstone-only consent recovery: the consent transaction already deleted the
     * observation entry rows (and committed the marker/generation + entry tombstones) before the process died,
     * so recovery sees no live observation entries. Diary/archive cleanup must still resolve the deleted entry
     * ids from deletion_tombstones (never from the CREATE TABLE DDL constant) and remove only those sources.
     */
    @Test public void tombstoneOnlyConsentRecoveryCleansDiaryAndArchive() throws Exception {
        var context = InstrumentationRegistry.getInstrumentation().getTargetContext().getApplicationContext();
        String name = "tombstone-only-" + System.nanoTime() + ".db";
        long now = 1_800_000_000_000L;
        String deletedLine18 = "tombstone-only deleted diary alpha";
        String deletedLine19 = "tombstone-only deleted diary beta";
        String manualLine = "tombstone-only manual diary line kept";
        String keptLine = "tombstone-only unrelated diary item kept";
        String historyDiaryLine = "tombstone-only history conversation diary kept";
        long obs18, obs19, normal, historyObs, markerGeneration;
        String storedBody18, storedBody19;
        Store seeded = new Store(context, name);
        try {
            // Initialize the archive before writing rows so every row is captured into archive:blob.
            seeded.memoryArchive();
            obs18 = seeded.addDetailed("memory", "tombstone-only observation secret lighthouse alpha", "ai", 3, 80,
                    "tombstone-only work", "shared:web:obs_tombstone_only_18", List.of(), false);
            obs19 = seeded.add("memory", "tombstone-only screen19 secret map beta", "screen19", 3);
            normal = seeded.add("episode", "tombstone-only unrelated memory kept delta", "user", 4);
            historyObs = seeded.addDetailed("episode", "tombstone-only history conversation kept gamma", "ai", 3, 85,
                    "tombstone-only work", "shared:conversation:obs_tombstone_only_history", List.of(), false);
            assertTrue(obs18 > 0 && obs19 > 0 && normal > 0 && historyObs > 0);
            storedBody18 = seeded.memoryRow(obs18).optString("body");
            storedBody19 = seeded.memoryRow(obs19).optString("body");
            assertEquals("shared:web:obs_tombstone_only_18", seeded.memoryRow(obs18).optString("event_key"));
            assertEquals("shared:conversation:obs_tombstone_only_history",
                    seeded.memoryRow(historyObs).optString("event_key"));

            Diary.Book book = new Diary.Book(seeded.narrative());
            book.save(new Diary.Entry("2026-12-19",
                    manualLine + "\n" + deletedLine18 + "\n" + deletedLine19 + "\n" + keptLine + "\n" + historyDiaryLine,
                    List.of(new Diary.Item("memory", deletedLine18, "entry:" + obs18, 1L, deletedLine18),
                            new Diary.Item("memory", deletedLine19, "entry:" + obs19, 1L, deletedLine19),
                            new Diary.Item("memory", keptLine, "entry:" + normal, 1L, keptLine),
                            new Diary.Item("memory", historyDiaryLine, "entry:" + historyObs, 1L, historyDiaryLine)),
                    false, 1L, "device"));
            book.save(new Diary.Entry("2026-12-18", deletedLine18 + "\n" + deletedLine19,
                    List.of(new Diary.Item("memory", deletedLine18, "entry:" + obs18, 1L, deletedLine18),
                            new Diary.Item("memory", deletedLine19, "entry:" + obs19, 1L, deletedLine19)),
                    false, 1L, "device"));
            book.save(new Diary.Entry("2026-12-20", keptLine,
                    List.of(new Diary.Item("memory", keptLine, "entry:" + normal, 1L, keptLine)),
                    false, 1L, "device"));
            book.save(new Diary.Entry("2026-12-21", manualLine, List.of(), true, 1L, "user"));

            MemoryArchive beforeCrash = new MemoryArchive(seeded.narrative());
            assertNotNull("archive fixture contains obs18 before recovery", beforeCrash.get(obs18));
            assertNotNull("archive fixture contains obs19 before recovery", beforeCrash.get(obs19));
            assertNotNull("archive fixture contains unrelated entry before recovery", beforeCrash.get(normal));

            // Emulate a crash after the durable consent transaction (generation + marker + entry tombstones +
            // physical entry/index deletion) committed but before Diary/archive cleanup ran. The observation
            // entry rows are already gone, so removedObservationIds is empty on recovery.
            markerGeneration = seeded.deletionGeneration() + 1L;
            SQLiteDatabase db = seeded.getWritableDatabase();
            db.beginTransaction();
            try {
                db.execSQL("INSERT OR REPLACE INTO deletion_state(key,value) VALUES('generation',?)",
                        new Object[]{Long.toString(markerGeneration)});
                db.execSQL("INSERT OR REPLACE INTO deletion_state(key,value) VALUES(?,?)",
                        new Object[]{"consent_withdraw:" + markerGeneration, "{\"scope\":\"narrativeMemory\"}"});
                db.execSQL("INSERT INTO deletion_tombstones(generation,scope,target_id,text_hash16,deleted_at,reason) "
                                + "VALUES(?,?,?,?,?,?)",
                        new Object[]{markerGeneration, "entry", "entry:" + obs18,
                                PrivacySanitizer.textHash16(storedBody18), now, "consent_withdraw"});
                db.execSQL("INSERT INTO deletion_tombstones(generation,scope,target_id,text_hash16,deleted_at,reason) "
                                + "VALUES(?,?,?,?,?,?)",
                        new Object[]{markerGeneration, "entry", "entry:" + obs19,
                                PrivacySanitizer.textHash16(storedBody19), now, "consent_withdraw"});
                String[] gone = {Long.toString(obs18), Long.toString(obs19)};
                db.delete("entries", "id IN (?,?)", gone);
                db.delete(MemorySearchIndex.POSTINGS_TABLE, "entry_id IN (?,?)", gone);
                db.delete(MemorySearchIndex.DOCS_TABLE, "entry_id IN (?,?)", gone);
                db.setTransactionSuccessful();
            } finally { db.endTransaction(); }

            assertNull("obs18 entry already deleted in crash window", seeded.memoryRow(obs18));
            assertNull("obs19 entry already deleted in crash window", seeded.memoryRow(obs19));
            assertNotNull("unrelated entry remains in crash window", seeded.memoryRow(normal));
            assertNotNull("history conversation remains in crash window", seeded.memoryRow(historyObs));
            String mixedBefore = seeded.narrative().read("diary:2026-12-19");
            assertNotNull(mixedBefore);
            assertTrue(mixedBefore.contains("entry:" + obs18) && mixedBefore.contains("entry:" + obs19));
            assertTrue(mixedBefore.contains(deletedLine18) && mixedBefore.contains(deletedLine19));
            assertTrue(mixedBefore.contains(manualLine) && mixedBefore.contains(keptLine));
            assertNotNull("persisted archive still holds obs18 in crash window",
                    new MemoryArchive(seeded.narrative()).get(obs18));
            assertNotNull("persisted archive still holds obs19 in crash window",
                    new MemoryArchive(seeded.narrative()).get(obs19));
        } finally { seeded.close(); }

        Store recovered = new Store(context, name);
        try {
            assertNull("obs18 entry stays gone after recovery", recovered.memoryRow(obs18));
            assertNull("obs19 entry stays gone after recovery", recovered.memoryRow(obs19));
            assertNotNull("unrelated entry retained", recovered.memoryRow(normal));
            assertNotNull("history conversation retained", recovered.memoryRow(historyObs));
            assertTrue("deleted observation text not searchable",
                    recovered.searchMemories("lighthouse alpha", SqliteMemorySearch.Filter.all(), 10, true).isEmpty());
            assertTrue("deleted screen19 text not searchable",
                    recovered.searchMemories("secret map beta", SqliteMemorySearch.Filter.all(), 10, true).isEmpty());
            assertFalse("unrelated entry still searchable",
                    recovered.searchMemories("kept delta", SqliteMemorySearch.Filter.all(), 10, true).isEmpty());
            assertFalse("history conversation still searchable",
                    recovered.searchMemories("kept gamma", SqliteMemorySearch.Filter.all(), 10, true).isEmpty());

            assertEquals("consent marker completed by tombstone-only recovery", 0L,
                    scalar(recovered, "SELECT COUNT(*) FROM deletion_state WHERE key LIKE 'consent_withdraw:%'"));
            List<JSONObject> tombstones = recovered.deletionTombstones();
            assertTrue(hasTombstone(tombstones, "entry:" + obs18, PrivacySanitizer.textHash16(storedBody18)));
            assertTrue(hasTombstone(tombstones, "entry:" + obs19, PrivacySanitizer.textHash16(storedBody19)));
            assertFalse("tombstones never contain raw deleted body text",
                    tombstones.toString().contains("lighthouse alpha") || tombstones.toString().contains("secret map beta"));

            // Diary cleanup must remove deleted-entry items/body lines while preserving manual/unrelated/history diary data.
            Diary.Book recoveredBook = new Diary.Book(recovered.narrative());
            String mixedRaw = recovered.narrative().read("diary:2026-12-19");
            assertNotNull("mixed diary retained", mixedRaw);
            assertFalse("obs18 ref removed from diary DB", mixedRaw.contains("entry:" + obs18));
            assertFalse("obs19 ref removed from diary DB", mixedRaw.contains("entry:" + obs19));
            assertFalse("obs18 diary line removed", mixedRaw.contains(deletedLine18));
            assertFalse("obs19 diary line removed", mixedRaw.contains(deletedLine19));
            assertTrue("manual diary line retained", mixedRaw.contains(manualLine));
            assertTrue("unrelated diary item retained", mixedRaw.contains(keptLine));
            assertTrue("unrelated entry ref retained in diary", mixedRaw.contains("entry:" + normal));
            assertTrue("history diary item retained", mixedRaw.contains(historyDiaryLine));
            assertTrue("history entry ref retained in diary", mixedRaw.contains("entry:" + historyObs));
            Diary.Entry mixed = recoveredBook.get("2026-12-19");
            assertNotNull("mixed diary readable", mixed);
            assertEquals("only unrelated and history items remain", 2, mixed.items().size());
            assertTrue(mixed.items().stream().anyMatch(it -> it.ref().equals("entry:" + normal)));
            assertTrue(mixed.items().stream().anyMatch(it -> it.ref().equals("entry:" + historyObs)));
            assertTrue(mixed.body().contains(manualLine));
            assertFalse(mixed.body().contains(deletedLine18) || mixed.body().contains(deletedLine19));
            assertNull("target-only diary entry deleted", recoveredBook.get("2026-12-18"));
            String unrelatedDiaryRaw = recovered.narrative().read("diary:2026-12-20");
            assertNotNull("unrelated-only diary retained", unrelatedDiaryRaw);
            assertTrue(unrelatedDiaryRaw.contains("entry:" + normal) && unrelatedDiaryRaw.contains(keptLine));
            String manualDiaryRaw = recovered.narrative().read("diary:2026-12-21");
            assertNotNull("manual diary retained in DB", manualDiaryRaw);
            assertTrue("manual diary body untouched", manualDiaryRaw.contains(manualLine));

            // Archive cleanup must remove deleted items and flush the rewritten blob; unrelated/history stay.
            MemoryArchive archive = new MemoryArchive(recovered.narrative());
            assertNull("obs18 removed from persisted archive", archive.get(obs18));
            assertNull("obs19 removed from persisted archive", archive.get(obs19));
            assertNotNull("unrelated entry retained in archive", archive.get(normal));
            assertNotNull("history conversation retained in archive", archive.get(historyObs));
            assertTrue("archive search excludes deleted obs18 body",
                    archive.search("lighthouse alpha", MemoryArchive.Filter.all(now + 10_000), 20).stream()
                            .noneMatch(h -> h.item().id() == obs18 || h.item().body().contains("lighthouse alpha")));
            assertTrue("archive search excludes deleted obs19 body",
                    archive.search("secret map beta", MemoryArchive.Filter.all(now + 10_000), 20).stream()
                            .noneMatch(h -> h.item().id() == obs19 || h.item().body().contains("secret map beta")));
        } finally {
            recovered.close();
            context.deleteDatabase(name);
        }
    }

    private static long scalar(Store store, String sql, String... args) {
        try (Cursor c = store.getReadableDatabase().rawQuery(sql, args)) {
            return c.moveToFirst() ? c.getLong(0) : -1L;
        }
    }

    private static boolean hasTombstone(List<JSONObject> tombstones, String targetId, String hash16) {
        for (JSONObject t : tombstones) {
            if (targetId.equals(t.optString("target_id")) && hash16.equals(t.optString("text_hash16"))) return true;
        }
        return false;
    }

    private static boolean hasId(Store store, String query, long id) {
        return store.related(query).stream().anyMatch(row -> row.optLong("id") == id);
    }
}

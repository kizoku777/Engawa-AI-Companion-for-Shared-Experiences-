package dev.muse.plus;

import android.content.Context;
import android.database.sqlite.SQLiteDatabase;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;
import java.util.List;
import org.json.JSONObject;
import org.junit.Assume;
import org.junit.Test;
import org.junit.runner.RunWith;
import static org.junit.Assert.*;

/**
 * Phase 17 dedicated-device process-kill/restart recovery for shared-experience memories and their Phase 16
 * derived records (reflection, character_event, inside_joke, inside_joke_rejection). Opt-in phase17Kill=1 only;
 * skipped in normal CI runs. Phase 1 commits the durable deletion markers/tombstones before physical erase and
 * halts the process; Phase 2 reopens the same DB and verifies zero resurrection across entries, derived records
 * and the SQLite search index, with no raw text in tombstones.
 */
@RunWith(AndroidJUnit4.class)
public class Phase17DeletionRestartDeviceTest {
    private static final String DB = "phase17-kill-restart.db";

    private static boolean enabled() {
        return "1".equals(InstrumentationRegistry.getArguments().getString("phase17Kill"));
    }

    @Test public void phase1_commitDeletionMarkersForSharedExperienceAndDerivedThenHalt() throws Exception {
        Assume.assumeTrue("phase17Kill=1 required", enabled());
        Context context = InstrumentationRegistry.getInstrumentation().getTargetContext();
        context.deleteDatabase(DB);
        Store store = new Store(context, DB);
        long a = store.addDetailed("episode", "[共有体験:X投稿] 星のスープの謎の鍵を見つけた", "ai", 4, 80,
                "星降るアニメ", "evt-a", List.of(), false);
        long b = store.addDetailed("episode", "[共有体験:アニメ] 星降るアニメ 第2話 削除対象の作品記憶", "ai", 4, 80,
                "星降るアニメ", "evt-b", List.of(), false);
        assertTrue(a > 0 && b > 0);
        long generation = store.deletionGeneration();
        long reflection = store.addDerived(generation, "reflection", "memory", "星降るアニメ",
                "「星降るアニメ」の謎はまだ続きそう。", List.of("entry:" + a));
        long character = store.addDerived(generation, "character_event", "memory", "星降るアニメ",
                "{\"v\":1,\"kind\":\"EXPERIENCE\",\"topic\":\"curiosity\",\"delta\":0.03,\"attribute\":\"preference\",\"evidenceId\":\"entry:" + a + "\",\"at\":1}",
                List.of("entry:" + a));
        long joke = store.addDerived(generation, "inside_joke", "memory", "星降るアニメ",
                "{\"v\":1,\"id\":\"joke:test\",\"label\":\"星のスープ\",\"topic\":\"星降るアニメ\",\"state\":\"mature\",\"sources\":[\"entry:" + a + "\"]}",
                List.of("entry:" + a));
        long rejection = store.addDerived(generation, "inside_joke_rejection", "memory", "星降るアニメ",
                "{\"v\":1,\"jokeId\":\"joke:test\",\"label\":\"星のスープ\",\"topic\":\"星降るアニメ\",\"sources\":[\"entry:" + a + "\"]}",
                List.of("entry:" + a));
        long transitive = store.addDerived(generation, "reflection", "memory", "星降るアニメ",
                "派生の派生: 星のスープの要約", List.of("derived:" + reflection));
        assertTrue(reflection > 0 && character > 0 && joke > 0 && rejection > 0 && transitive > 0);

        SQLiteDatabase db = store.getWritableDatabase();
        long genA = generation + 1, genB = generation + 2;
        db.beginTransaction();
        try {
            db.execSQL("UPDATE deletion_state SET value=? WHERE key='generation'", new Object[]{Long.toString(genB)});
            db.execSQL("INSERT INTO deletion_state(key,value) VALUES(?,?)",
                    new Object[]{"entry_delete:" + genA, "{\"entryId\":" + a + ",\"textHash\":\"" + dev.engawa.policy.PrivacySanitizer.textHash16("[共有体験:X投稿] 星のスープの謎の鍵を見つけた") + "\"}"});
            db.execSQL("INSERT INTO deletion_tombstones(generation,scope,target_id,text_hash16,deleted_at,reason) VALUES(?,?,?,?,?,?)",
                    new Object[]{genA, "entry", "entry:" + a, dev.engawa.policy.PrivacySanitizer.textHash16("[共有体験:X投稿] 星のスープの謎の鍵を見つけた"), System.currentTimeMillis(), "delete"});
            db.execSQL("INSERT INTO deletion_state(key,value) VALUES(?,?)",
                    new Object[]{"work_delete:" + genB, "{\"title\":\"星降るアニメ 第2話\",\"workKey\":\"星降るアニメ\",\"entryIds\":[" + b + "]}"});
            db.execSQL("INSERT INTO deletion_tombstones(generation,scope,target_id,text_hash16,deleted_at,reason) VALUES(?,?,?,?,?,?)",
                    new Object[]{genB, "work", "work:星降るアニメ", "", System.currentTimeMillis(), "work_delete"});
            db.setTransactionSuccessful();
        } finally { db.endTransaction(); }
        assertNotNull(store.memoryRow(a));
        assertNotNull(store.memoryRow(b));
        assertFalse(store.derivedMemories(null, null, null).isEmpty());
        Runtime.getRuntime().halt(0);
    }

    @Test public void phase2_restartRecoveryRemovesSharedMemoryDerivedJokesAndIndex() throws Exception {
        Assume.assumeTrue("phase17Kill=1 required", enabled());
        Context context = InstrumentationRegistry.getInstrumentation().getTargetContext();
        Store store = new Store(context, DB);
        try {
            assertNull("shared experience entry removed", store.memoryRow(1));
            assertNull("work entry removed", store.memoryRow(2));
            assertTrue("entries empty after recovery", store.rows("memory", 50).isEmpty());
            assertTrue("reflection/character_event/inside_joke/rejection and transitive derived records removed",
                    store.derivedMemories(null, null, null).isEmpty());
            for (String kind : List.of("reflection", "character_event", "inside_joke", "inside_joke_rejection"))
                assertTrue(kind + " removed", store.derivedMemories(kind, null, null).isEmpty());
            assertTrue(store.searchMemories("星のスープ", SqliteMemorySearch.Filter.all(), 10, true).isEmpty());
            assertTrue(store.searchMemories("謎の鍵", SqliteMemorySearch.Filter.all(), 10, true).isEmpty());
            assertTrue(store.searchMemories("星降るアニメ", SqliteMemorySearch.Filter.all(), 10, true).isEmpty());
            List<Store.EntryDelete> entryMarkers = store.pendingEntryDeletes();
            List<Store.WorkDelete> workMarkers = store.pendingWorkDeletes();
            assertFalse(entryMarkers.isEmpty());
            assertFalse(workMarkers.isEmpty());
            for (Store.EntryDelete m : entryMarkers) store.completeEntryDelete(m.generation());
            for (Store.WorkDelete m : workMarkers) store.completeWorkDelete(m.generation());
            assertTrue(store.pendingEntryDeletes().isEmpty());
            assertTrue(store.pendingWorkDeletes().isEmpty());
            for (JSONObject t : store.deletionTombstones())
                assertFalse("tombstones keep ids/hashes only", t.toString().contains("星のスープ"));
        } finally {
            store.close();
            context.deleteDatabase(DB);
        }
    }
}

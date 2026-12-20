package dev.muse.plus;

import android.content.Context;
import android.database.sqlite.SQLiteDatabase;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;
import java.util.List;
import org.junit.Assume;
import org.junit.Test;
import org.junit.runner.RunWith;
import static org.junit.Assert.*;

/**
 * Phase 16 dedicated-device process-kill/restart recovery for entry + work deletion markers and
 * derived-memory closure (opt-in phase16Kill=1 only; skipped in normal CI runs).
 *
 * <p>Phase 1 writes the same durable marker/tombstone state a crash would leave after commit but
 * before physical deletion, then halts the process. Phase 2 opens the same DB and verifies Store
 * recovery removes primary rows, derived records and search postings with zero resurrection.</p>
 */
@RunWith(AndroidJUnit4.class)
public class Phase16DeletionRestartDeviceTest {
    private static final String DB = "phase16-kill-restart.db";
    private static boolean enabled() {
        return "1".equals(InstrumentationRegistry.getArguments().getString("phase16Kill"));
    }

    @Test public void phase1_commitMarkersBeforePhysicalDeleteThenHalt() throws Exception {
        Assume.assumeTrue("phase16Kill=1 required", enabled());
        Context context = InstrumentationRegistry.getInstrumentation().getTargetContext();
        context.deleteDatabase(DB);
        Store store = new Store(context, DB);
        long a = store.addDetailed("episode", "中断窓テスト 消える記憶 灯台の鍵", "user", 4, 90, "灯台", "evt-a", List.of(), false);
        long b = store.addDetailed("episode", "作品指定「星降るアニメ 第2話」 削除対象の作品記憶 星灯り", "user", 4, 90,
                "星降るアニメ", "", List.of(), false);
        assertTrue(a > 0 && b > 0);
        long generation = store.deletionGeneration();
        long direct = store.addDerived(generation, "summary", "memory", "灯台", "直接要約 灯台の鍵", List.of("entry:" + a));
        long transitive = store.addDerived(generation, "inside_joke", "memory", "灯台", "連鎖内輪ネタ", List.of("derived:" + direct));
        long workSummary = store.addDerived(generation, "reflection", "memory", "星降るアニメ", "作品考察", List.of("work:星降るアニメ"));
        assertTrue(direct > 0 && transitive > 0 && workSummary > 0);
        SQLiteDatabase db = store.getWritableDatabase();
        long genA = generation + 1, genB = generation + 2;
        db.beginTransaction();
        try {
            db.execSQL("UPDATE deletion_state SET value=? WHERE key='generation'", new Object[]{Long.toString(genB)});
            db.execSQL("INSERT INTO deletion_state(key,value) VALUES(?,?)",
                    new Object[]{"entry_delete:" + genA, "{\"entryId\":" + a + ",\"textHash\":\"" + dev.engawa.policy.PrivacySanitizer.textHash16("中断窓テスト 消える記憶 灯台の鍵") + "\"}"});
            db.execSQL("INSERT INTO deletion_tombstones(generation,scope,target_id,text_hash16,deleted_at,reason) VALUES(?,?,?,?,?,?)",
                    new Object[]{genA, "entry", "entry:" + a, dev.engawa.policy.PrivacySanitizer.textHash16("中断窓テスト 消える記憶 灯台の鍵"), System.currentTimeMillis(), "delete"});
            db.execSQL("INSERT INTO deletion_state(key,value) VALUES(?,?)",
                    new Object[]{"work_delete:" + genB, "{\"title\":\"星降るアニメ 第2話\",\"workKey\":\"星降るアニメ\",\"entryIds\":[" + b + "]}"});
            db.execSQL("INSERT INTO deletion_tombstones(generation,scope,target_id,text_hash16,deleted_at,reason) VALUES(?,?,?,?,?,?)",
                    new Object[]{genB, "work", "work:星降るアニメ", "", System.currentTimeMillis(), "work_delete"});
            db.setTransactionSuccessful();
        } finally { db.endTransaction(); }
        // Marker committed; primary/derived rows still exist (kill window before physical erase).
        assertNotNull(store.memoryRow(a));
        assertNotNull(store.memoryRow(b));
        assertFalse(store.derivedMemories(null, null, null).isEmpty());
        Runtime.getRuntime().halt(0);
    }

    @Test public void phase2_restartRecoveryRemovesRowsDerivedAndIndexEntries() throws Exception {
        Assume.assumeTrue("phase16Kill=1 required", enabled());
        Context context = InstrumentationRegistry.getInstrumentation().getTargetContext();
        Store store = new Store(context, DB);
        try {
            assertNull("primary row removed by startup recovery", store.memoryRow(1));
            assertNull("work row removed by startup recovery", store.memoryRow(2));
            assertTrue("Store rows empty after recovery", store.rows("memory", 50).isEmpty());
            assertTrue("derived direct/transitive/work records removed", store.derivedMemories(null, null, null).isEmpty());
            assertTrue("search index cannot recall deleted rows", store.searchMemories("灯台の鍵", SqliteMemorySearch.Filter.all(), 10, true).isEmpty());
            assertTrue(store.searchMemories("星灯り", SqliteMemorySearch.Filter.all(), 10, true).isEmpty());
            assertTrue(store.searchMemories("星降るアニメ", SqliteMemorySearch.Filter.all(), 10, true).isEmpty());
            List<Store.EntryDelete> entryMarkers = store.pendingEntryDeletes();
            List<Store.WorkDelete> workMarkers = store.pendingWorkDeletes();
            assertFalse("entry marker retained for CompanionMemory completion", entryMarkers.isEmpty());
            assertFalse("work marker retained for CompanionMemory completion", workMarkers.isEmpty());
            for (Store.EntryDelete m : entryMarkers) store.completeEntryDelete(m.generation());
            for (Store.WorkDelete m : workMarkers) store.completeWorkDelete(m.generation());
            assertTrue(store.pendingEntryDeletes().isEmpty());
            assertTrue(store.pendingWorkDeletes().isEmpty());
            assertFalse("tombstones keep ids only", store.deletionTombstones().toString().contains("灯台の鍵"));
        } finally {
            store.close();
            context.deleteDatabase(DB);
        }
    }
}

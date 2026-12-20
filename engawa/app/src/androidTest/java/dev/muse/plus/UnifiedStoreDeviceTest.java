package dev.muse.plus;

import android.content.Context;
import android.content.SharedPreferences;
import android.os.SystemClock;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;
import java.util.Map;
import org.json.JSONArray;
import org.junit.After;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import static org.junit.Assert.*;

/**
 * Phase 2 Android instrumentation checks (isolated Store DB, no network): candidate scan beyond the old
 * latest-500 window, opt-in import tombstone guard, and cited derived-summary cascade on entry/work deletion.
 */
@RunWith(AndroidJUnit4.class)
public final class UnifiedStoreDeviceTest {
    private Context context;
    private SharedPreferences prefs;
    private Map<String, ?> prefsBackup;
    private Store store;
    private String dbName;

    @Before public void setUp() {
        context = InstrumentationRegistry.getInstrumentation().getTargetContext();
        prefs = context.getSharedPreferences("muse", Context.MODE_PRIVATE);
        prefsBackup = new java.util.HashMap<>(prefs.getAll());
        dbName = "unified-store-" + SystemClock.elapsedRealtimeNanos() + ".db";
        store = new Store(context, dbName);
    }

    @After public void tearDown() {
        try { store.close(); } catch (RuntimeException ignored) {}
        try { context.deleteDatabase(dbName); } catch (RuntimeException ignored) {}
        SharedPreferences.Editor ed = prefs.edit().clear();
        for (var e : prefsBackup.entrySet()) {
            String k = e.getKey(); Object v = e.getValue();
            if (v instanceof Boolean b) ed.putBoolean(k, b);
            else if (v instanceof String s) ed.putString(k, s);
            else if (v instanceof Integer i) ed.putInt(k, i);
            else if (v instanceof Long l) ed.putLong(k, l);
            else if (v instanceof Float f) ed.putFloat(k, f);
        }
        ed.commit();
    }

    @Test public void relatedFindsOldMemoryBeyondTheLatest500Candidates() {
        long target = store.add("study", "古文書に千年前の約束が書かれていた", "user", 3);
        for (int i = 0; i < 560; i++)
            store.add("episode", "何気ない港の場面 " + i + " 料理 天気 買い物", "user", 2);
        assertTrue("row count must exceed 500", store.rows("memory", 1000).size() > 500);
        var hits = store.related("千年前の約束");
        assertFalse("old memory beyond 500 candidates must be rankable", hits.isEmpty());
        assertEquals(target, hits.get(0).optLong("id"));
        store.delete(target);
        assertTrue(store.related("千年前の約束").isEmpty());
    }

    @Test public void optInImportTombstoneBlocksDeletedBackupRow() throws Exception {
        UnifiedFeatureFlags.set(store, UnifiedFeatureFlags.MEMORY, true);
        long id = store.add("study", "削除する復元テストの記憶", "user", 3);
        JSONArray exported = new JSONArray(store.exportMemories());
        JSONArray selected = new JSONArray();
        for (int i = 0; i < exported.length(); i++) {
            var row = exported.getJSONObject(i);
            if (row.optLong("id") == id) selected.put(row);
        }
        store.delete(id);
        store.importMemories(selected.toString());
        assertTrue("tombstoned backup row must not resurrect under opt-in unified memory",
                store.related("削除する復元テスト").isEmpty());
        assertTrue(store.ledger().isHashTombstoned(MemoryLedger.textHash16("削除する復元テストの記憶")));
        // With the flag off the explicit backup-restore behaviour remains unchanged.
        UnifiedFeatureFlags.set(store, UnifiedFeatureFlags.MEMORY, false);
        store.importMemories(selected.toString());
        assertFalse(store.related("削除する復元テスト").isEmpty());
    }

    @Test public void derivedSharedDigestIsCitedAndCascadesOnEntryAndWorkDeletion() {
        UnifiedFeatureFlags.set(store, UnifiedFeatureFlags.MEMORY, true);
        long a = store.add("episode", "共同体験 作品指定「灯台の秘密 第1話」 鍵を見つけた", "user", 4);
        long b = store.add("episode", "共同体験 作品指定「灯台の秘密 第2話」 塔へ向かった", "user", 4);
        long c = store.add("episode", "共同体験 作品指定「灯台の秘密 第3話」 海を見た", "user", 4);
        store.refreshDerivedLedger("灯台の秘密", System.currentTimeMillis());
        var derived = store.ledger().derivedAll();
        assertEquals(1, derived.size());
        assertEquals("shared_digest", derived.get(0).kind);
        assertTrue(derived.get(0).sourceIds.contains("entry:" + a));
        String prompt = store.ledger().promptContext("鍵", "灯台の秘密", System.currentTimeMillis(), 3);
        assertTrue(prompt, prompt.contains("[出典: #"));
        // Deleting one source invalidates the derived summary (no citation of deleted memory remains).
        store.delete(a);
        assertTrue("derived summary citing deleted entry must be purged", store.ledger().derivedAll().isEmpty());
        String after = store.ledger().promptContext("鍵", "灯台の秘密", System.currentTimeMillis(), 3);
        assertFalse("deleted text must not reappear in prompt", after.contains("鍵を見つけた"));
        // Rebuild and delete by work -> cascades entries + any derived/metadata.
        store.refreshDerivedLedger("灯台の秘密", System.currentTimeMillis());
        assertEquals(1, store.ledger().derivedAll().size());
        store.deleteWorkEntries("灯台の秘密", "灯台の秘密");
        assertTrue(store.ledger().derivedAll().isEmpty());
        assertEquals(0, store.ledger().metaCount());
        assertTrue(store.related("灯台の秘密").stream().noneMatch(r -> r.optLong("id") == b || r.optLong("id") == c));
    }
}

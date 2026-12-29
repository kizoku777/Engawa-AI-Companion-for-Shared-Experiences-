package dev.muse.plus;

import android.content.Context;
import android.content.ContextWrapper;
import android.content.SharedPreferences;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;
import java.util.List;
import org.junit.After;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import static org.junit.Assert.*;

/**
 * Phase 16 Android runtime probes: SQLite 501st+ memory candidate retrieval, deletion propagation through
 * the real Store into ledger/humor/reflection + backup import tombstone, default-on flags and explicit rollback, and budget
 * ledger persistence cleared by full wipe. Uses an isolated Store DB/prefs sandbox.
 */
@RunWith(AndroidJUnit4.class)
public final class Phase16UnifiedDeviceTest {
    private Context context, sandbox;
    private String prefsName, dbName;
    private Store store;

    @Before public void open() {
        context = InstrumentationRegistry.getInstrumentation().getTargetContext().getApplicationContext();
        prefsName = "phase16-device-" + System.nanoTime();
        dbName = prefsName + ".db";
        sandbox = new ContextWrapper(context) {
            @Override public SharedPreferences getSharedPreferences(String name, int mode) {
                return context.getSharedPreferences(prefsName, mode);
            }
            @Override public Context getApplicationContext() { return this; }
        };
        store = new Store(sandbox, dbName);
    }

    @After public void close() {
        try { store.close(); } catch (RuntimeException ignored) {}
        context.deleteDatabase(dbName);
        context.deleteSharedPreferences(prefsName);
    }

    @Test public void previewDefaultsLoadRealPacksAndRespectRollbackWithoutConsentChanges() {
        assertTrue(CharacterAnimationFlags.layeredMotion(store));
        assertTrue(CharacterAnimationFlags.emotionDynamics(store));
        assertTrue(CharacterAnimationFlags.humor(store));
        assertTrue(CharacterAnimationFlags.stage4(store));
        assertTrue(CharacterAnimationFlags.portablePack(store));
        assertTrue(CharacterAnimationFlags.externalPipeline(store));
        assertNotNull(ExternalAnimationPipeline.loadFromAssets(context.getAssets()));
        assertTrue(CharacterAnimationFlags.psdEmotion(store));
        assertFalse(store.flag("usePsdTachie"));
        assertEquals(CharacterAnimationFlags.EngineMode.HYBRID_RIG, CharacterAnimationFlags.engineMode(store));
        PortableCharacterController controller = PortableCharacterController.create(context.getAssets(), store);
        assertNotNull(controller);
        try {
            assertEquals("itako_hybrid_rig", controller.packId());
            assertTrue(controller.pack().rig.hasLayeredParts());
        } finally { controller.release(); }
        CharacterAnimationFlags.applyEngineMode(store, CharacterAnimationFlags.EngineMode.STAGE4_MESH);
        assertEquals("itako", CharacterAnimationFlags.packId(store));
        CharacterAnimationFlags.applyEngineMode(store, CharacterAnimationFlags.EngineMode.LEGACY);
        assertFalse(CharacterAnimationFlags.externalPipeline(store));
        assertNull(PortableCharacterController.create(context.getAssets(), store));
        assertTrue(RealtimeSpeechFlags.streamingTts(store));
        assertTrue(MultiCharacterFlags.enabled(store));
        SpeechOutput silent = new SpeechOutput() {
            @Override public boolean speak(String text, boolean offline, Runnable done) {
                fail("Starting a session must not speak"); return false;
            }
            @Override public void stop() { }
        };
        assertNotNull(AutonomyHost.multiCharacterPrototype(store, silent));
        assertNotNull(AutonomyHost.multiCharacterA3Session(store, silent, "A", "B"));
        assertTrue(MultiCharacterFlags.set(store, false));
        store.prefs.edit().putBoolean(RealtimeSpeechFlags.PREF_STREAMING_TTS, false)
                .putBoolean(PsdEmotionExpressionAdapter.PREF_ENABLED, false).apply();
        assertNull(AutonomyHost.multiCharacterA3Session(store, silent, "A", "B"));
        assertFalse(RealtimeSpeechFlags.streamingTts(store));
        assertFalse(CharacterAnimationFlags.psdEmotion(store));
        for (String key : List.of("observe", "observeVision", "shareContext", "deepseekImages", "cloudVision",
                "audioContext", "history", "narrativeMemory", "logs", TurboMode.PREF_ENABLED)) {
            assertFalse("Feature defaults must not grant " + key, store.flag(key));
        }
    }

    @Test public void relatedRetrievesMemoryBeyondTheOld500RowWindow() {
        long oldRelevant = store.add("fact", "灯台のひみつの約束は古いノートにある", "user", 4);
        assertTrue(oldRelevant > 0);
        for (int i = 0; i < 515; i++) {
            long id = store.add("fact", "日常のとりとめない記録 " + i, "user", 2);
            assertTrue(id > 0);
        }
        assertTrue("store has more than 500 memories", store.rows("memory", 10000).size() > 500);
        // The old Store.related() read only the 500 newest rows and silently dropped this memory.
        List<org.json.JSONObject> hits = store.related("灯台のひみつ");
        assertTrue("501st+ relevant memory must be a candidate",
                hits.stream().anyMatch(r -> r.optLong("id") == oldRelevant));
        List<org.json.JSONObject> candidates = store.relatedCandidates("灯台のひみつ");
        assertTrue(candidates.size() <= Store.RELATED_CANDIDATE_CAP);
        assertTrue(candidates.stream().anyMatch(r -> r.optLong("id") == oldRelevant));
    }

    @Test public void storeDeletePropagatesToDerivedSummaryJokeReflectionAndBlocksReimport() throws Exception {
        long entryId = store.add("fact", "灯台の秘密の本文データ", "user", 3);
        assertTrue(entryId > 0);
        NarrativeMemory.Persistence p = store.narrative();
        long now = System.currentTimeMillis();
        String source = "entry:" + entryId;
        assertNotNull(UnifiedMemoryLedger.putDerived(p, "summary", "灯台の秘密を要約した文", List.of(source), "workA", now, 70, false));
        UnifiedHumorPolicy.Input jokeIn = new UnifiedHumorPolicy.Input(now).scene("以前、この出来事を呼んで二人で笑った。")
                .observation("灯台の秘密").memories(List.of(UnifiedHumorPolicy.MemoryRef.active(source, "jokeA", "灯台の秘密", "灯台")))
                .signals(new UnifiedHumorPolicy.Signals().receptivity(0.8f));
        assertNotNull(HumorStateStore.recordUse(p, "jokeA", "灯台", "灯台の秘密", source, "workA", now));
        assertNotNull(ReflectionIntegration.reflect(p, new ReflectionIntegration.Input(now, "灯台の秘密についての推測")
                .kind("inference").forEvidence("ev1").sources(source).target("結論:灯台"), null, null, null, null, null, null));
        assertNotNull(UnifiedMemoryLedger.putDerived(p, "reflection_raw", "灯台の秘密についての推測", List.of(source), "workA", now, 60, false));

        // Real Store deletion triggers ledger + Phase16DeletionHooks (humor/reflection propagation).
        store.delete(entryId);
        NarrativeMemory.Persistence after = store.narrative();
        assertEquals("all derived records gone", 0, UnifiedMemoryLedger.liveDerived(after, now + 5).size());
        assertTrue(UnifiedMemoryLedger.isSourceDeleted(after, source));
        assertTrue(UnifiedMemoryLedger.isTextDeleted(after, "灯台の秘密の本文データ"));
        assertEquals(HumorStateStore.STATE_DELETED, HumorStateStore.stateOf(after, "jokeA"));
        assertEquals("structured reflection removed", 0, StructuredReflectionLedger.live(after, now + 5).size());
        assertTrue(UnifiedMemoryLedger.isTextDeleted(after, "灯台の秘密についての推測"));

        // Backup import cannot resurrect the deleted memory/derived summary.
        store.importMemories("[{\"kind\":\"long\",\"body\":\"灯台の秘密の本文データ\",\"source\":\"user\",\"weight\":3}]");
        assertEquals("backup import of tombstoned text skipped", 0,
                store.rows("memory", 1000).stream().filter(r -> "灯台の秘密の本文データ".equals(r.optString("body"))).count());
        assertEquals(-1L, store.add("fact", "灯台の秘密の本文データ", "import", 3));
        assertNull(UnifiedMemoryLedger.putDerived(after, "summary", "復活要約", List.of(source), "workA", now + 10, 70, false));
        assertNull(UnifiedMemoryLedger.putDerived(after, "summary", "灯台の秘密を要約した文", List.of("entry:99999"), "workA", now + 10, 70, false));
    }

    @Test public void previewDefaultsAndLegacyRollback() {
        for (String key : Phase16Flags.ALL) assertTrue(key + " must default ON", Phase16Flags.enabled(store, key));
        assertTrue(Phase16Flags.anyEnabled(store));
        assertEquals(dev.engawa.policy.SpontaneousSpeechGate.Mode.LEGACY, SpontaneousSpeechIntegration.mode(store));
        assertEquals(SpontaneousEmbodiedRouter.Mode.UNIFIED, SpontaneousEmbodiedRouter.mode(store));
        assertTrue(Phase16Flags.set(store, Phase16Flags.EXPERIENCE, true));
        assertTrue(Phase16Flags.enabled(store, Phase16Flags.EXPERIENCE));
        assertTrue(Phase16Flags.set(store, Phase16Flags.EXPERIENCE, false));
        assertFalse(Phase16Flags.enabled(store, Phase16Flags.EXPERIENCE));
        assertTrue(Phase16Flags.set(store, Phase16Flags.EMBODIED_ROUTER, true));
        store.prefs.edit().putString(SpontaneousEmbodiedRouter.PREF_MODE, "unified").commit();
        assertEquals(SpontaneousEmbodiedRouter.Mode.UNIFIED, SpontaneousEmbodiedRouter.mode(store));
        store.prefs.edit().putString(SpontaneousEmbodiedRouter.PREF_MODE, "distilled").commit();
        assertEquals("unknown/DISTILLED mode fails closed to LEGACY", SpontaneousEmbodiedRouter.Mode.LEGACY,
                SpontaneousEmbodiedRouter.mode(store));
        assertTrue(Phase16Flags.set(store, Phase16Flags.EMBODIED_ROUTER, false));
        assertEquals(SpontaneousEmbodiedRouter.Mode.LEGACY, SpontaneousEmbodiedRouter.mode(store));
    }

    @Test public void budgetLedgerPersistsInNarrativeTableAndIsErasedByFullWipe() throws Exception {
        NarrativeMemory.Persistence p = store.narrative();
        long now = System.currentTimeMillis();
        var r = UnifiedBudgetGuard.reserve(p, "dev-call-1", UnifiedBudgetGuard.Bucket.IMAGE_CONTEXT, "deepseek-flash",
                1200, 300, 1, now, ApiUsage.JPY_PER_USD);
        assertTrue(r.accepted());
        var s = UnifiedBudgetGuard.settle(p, "dev-call-1", new UnifiedBudgetGuard.TokenUsage(1300, 120, 20, 1024, 400),
                false, true, true, now, ApiUsage.JPY_PER_USD);
        assertTrue(s.settled() && s.charged());
        String summary = UnifiedBudgetGuard.summaryJson(store.narrative(), now);
        assertTrue(summary.contains("\"calls\":1"));
        assertTrue(summary.contains("\"reasoning\":20"));
        assertTrue(summary.contains("\"image\":1024"));
        assertTrue(store.narrative().read(UnifiedBudgetGuard.KEY) != null);
        // Full wipe erases ledger (narrative table) and prefs.
        store.clearAll();
        String fresh = UnifiedBudgetGuard.summaryJson(store.narrative(), now);
        assertTrue(fresh.contains("\"calls\":0"));
        assertTrue(fresh.contains("\"spentYen\":0.0000"));
        assertNull(store.narrative().read(UnifiedBudgetGuard.KEY));
    }
}

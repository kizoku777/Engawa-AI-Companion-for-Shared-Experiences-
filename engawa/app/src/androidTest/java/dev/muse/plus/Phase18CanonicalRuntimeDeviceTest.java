package dev.muse.plus;

import android.content.Context;
import android.content.SharedPreferences;
import android.os.SystemClock;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;
import org.json.JSONObject;
import org.junit.After;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import static org.junit.Assert.*;

/**
 * P0 runtime integration on Android: the normal {@code device} and {@code deepseek} (cloud+deepseek, offline so
 * no paid API is reachable) modes run through {@link AutonomyHost}, the v3 engine path used by {@code MuseOverlay}
 * when {@code autonomous()} is true. Proves that with every experimental flag OFF nothing is written, and that
 * the preview defaults turn on the canonical Phase 16 unified controller and the real schema v6 memory / reflection /
 * humor / explicit-rejection writers. Synthetic text only; zero network or paid API calls.
 */
@RunWith(AndroidJUnit4.class)
public class Phase18CanonicalRuntimeDeviceTest {
    private record ModeSpec(String label, String mode, String provider, boolean offline) {}

    private static final ModeSpec[] MODES = {
            new ModeSpec("device", Ai.DEVICE, "deepseek", false),
            // DeepSeek mode in production is mode=cloud + provider=deepseek. Offline keeps this test hermetic.
            new ModeSpec("deepseek", "cloud", "deepseek", true),
    };

    private Context context;
    private final List<Store> stores = new ArrayList<>();
    private final List<String> dbs = new ArrayList<>();
    private Map<String, ?> prefsBefore = new HashMap<>();

    @Before public void setUp() {
        context = InstrumentationRegistry.getInstrumentation().getTargetContext();
        prefsBefore = new HashMap<>(context.getSharedPreferences("muse", Context.MODE_PRIVATE).getAll());
        Phase17Flags.resetCounters();
    }

    @After public void tearDown() {
        try { restorePrefs(); } catch (RuntimeException ignored) {}
        for (Store s : stores) try { s.close(); } catch (RuntimeException ignored) {}
        stores.clear();
        for (String name : dbs) try { context.deleteDatabase(name); } catch (RuntimeException ignored) {}
        dbs.clear();
    }

    private void restorePrefs() {
        SharedPreferences sp = context.getSharedPreferences("muse", Context.MODE_PRIVATE);
        SharedPreferences.Editor ed = sp.edit().clear();
        for (Map.Entry<String, ?> e : prefsBefore.entrySet()) {
            String k = e.getKey();
            Object v = e.getValue();
            if (v instanceof Boolean b) ed.putBoolean(k, b);
            else if (v instanceof String s) ed.putString(k, s);
            else if (v instanceof Integer i) ed.putInt(k, i);
            else if (v instanceof Long l) ed.putLong(k, l);
            else if (v instanceof Float f) ed.putFloat(k, f);
            else if (v instanceof Set<?> set) {
                Set<String> copy = new HashSet<>();
                for (Object o : set) if (o instanceof String s) copy.add(s);
                ed.putStringSet(k, copy);
            }
        }
        ed.commit();
    }

    private Store freshStore() {
        String name = "p29-runtime-" + System.nanoTime() + ".db";
        dbs.add(name);
        Store store = new Store(context, name);
        stores.add(store);
        return store;
    }

    /** Isolated prefs for one mode/scenario. Uses production feature defaults and opts in to observation memories. */
    private static void baseline(Store store, ModeSpec spec) {
        store.prefs.edit().clear()
                .putString("mode", spec.mode())
                .putString("provider", spec.provider())
                .putBoolean("offline", spec.offline())
                .putBoolean("shareContext", false)
                .putBoolean("observe", false)
                .putBoolean("observeVision", false)
                .putBoolean("cloudVision", false)
                .putBoolean("deepseekImages", false)
                .putBoolean("audioContext", false)
                .putBoolean("preferSilent", false)
                .putBoolean("narrativeMemory", true)
                .putBoolean("history", true)
                .putInt("humorReceptivity", 65)
                .commit();
    }

    private static void enable(Store store, String... keys) {
        for (String key : keys) {
            boolean ok = key.startsWith("phase18") ? Phase18Flags.set(store, key, true)
                    : Phase16Flags.set(store, key, true);
            assertTrue("debug androidTest must allow developer flag " + key, ok);
        }
    }

    private AutonomyHost newHost(Store store, AutonomyHost.Stage stage) {
        AutonomyHost[] ref = new AutonomyHost[1];
        InstrumentationRegistry.getInstrumentation().runOnMainSync(() -> ref[0] = new AutonomyHost(context, store, stage));
        return ref[0];
    }

    private static AutonomyBridge.Observation observation(long wall, String app, String work, String activity,
                                                          String screen, String subtitle, String userText) {
        return new AutonomyBridge.Observation(wall, 12, app, work, activity, screen, subtitle, 0x51a7c0deL,
                List.of(), userText, false, false, false, true, List.of(), "", -1, "", List.of(), null);
    }

    private static AutonomyTypes.Decision observe(AutonomyHost host, RecordingStage stage,
                                                  AutonomyBridge.Observation o) throws Exception {
        stage.latch = new CountDownLatch(1);
        host.observe(o, "");
        assertTrue("AutonomyHost did not deliver an observation decision", stage.latch.await(25, TimeUnit.SECONDS));
        return stage.last.get();
    }

    private static AutonomyTypes.Decision userSaid(AutonomyHost host, RecordingStage stage,
                                                   AutonomyBridge.Observation o) throws Exception {
        stage.latch = new CountDownLatch(1);
        host.userSaid(o);
        assertTrue("AutonomyHost did not deliver a user-turn decision", stage.latch.await(25, TimeUnit.SECONDS));
        return stage.last.get();
    }

    private static final class RecordingStage implements AutonomyHost.Stage {
        volatile CountDownLatch latch = new CountDownLatch(1);
        final AtomicReference<AutonomyTypes.Decision> last = new AtomicReference<>();
        final AtomicInteger performed = new AtomicInteger();
        volatile WorldModelSession world;
        volatile boolean embodied;

        @Override public boolean mayCall() { return false; }
        @Override public void callStarted() {}
        @Override public void callFinished(boolean ok) {}
        @Override public void perform(AutonomyTypes.Decision d, AutonomyBridge.Observation o) {
            last.set(d);
            performed.incrementAndGet();
            latch.countDown();
        }
        @Override public WorldModelSession worldModelForPhase17() { return world; }
        @Override public boolean embodiedReady() { return embodied; }
        @Override public RuntimeBudget.Tier runtimeTier() { return RuntimeBudget.Tier.FULL; }
    }

    @Test public void explicitRollbackIsInertInDeviceAndDeepSeekModes() throws Exception {
        for (ModeSpec spec : MODES) {
            Store store = freshStore();
            baseline(store, spec);
            for (String key : Phase16Flags.ALL) assertTrue(Phase16Flags.set(store, key, false));
            for (String key : Phase18Flags.ALL) assertTrue(Phase18Flags.set(store, key, false));
            assertTrue(Phase17Flags.setDeveloperMode(store, Phase17Flags.Mode.LEGACY));
            assertTrue(Phase19Flags.setDeveloperMode(store, Phase19Flags.Mode.LEGACY));
            CognitiveCompanionFlags.setEnabled(store, false);
            assertFalse(Phase16Flags.anyEnabled(store));
            assertFalse(Phase18Flags.anyEnabled(store));
            long wall = System.currentTimeMillis();
            int memoryBefore = store.rows("memory", 1000).size();
            long generationBefore = store.deletionGeneration();
            RecordingStage stage = new RecordingStage();
            AutonomyHost host = newHost(store, stage);
            AutonomyTypes.Decision d = observe(host, stage, observation(wall, "com.example.game", "TestGame", "ゲーム",
                    "ボス戦でまた負けた 第2形態", "", ""));
            host.close();
            assertNotNull(spec.label() + ": decision delivered", d);
            assertNotEquals(spec.label() + ": explicit rollback must disable the unified path",
                    "PHASE16_UNIFIED", d.reasonCode());
            assertEquals(spec.label() + ": no canonical memory entries written", memoryBefore,
                    store.rows("memory", 1000).size());
            assertTrue(spec.label() + ": no derived rows written",
                    store.derivedMemories(null, null, null).isEmpty());
            HumorStateStore.Data humor = HumorStateStore.load(store.narrative());
            assertTrue(spec.label() + ": no humor use persisted", humor.jokes.isEmpty());
            assertTrue(spec.label() + ": no rejected topics persisted", humor.rejectedTopics.isEmpty());
            assertTrue(spec.label() + ": no feedback persisted", humor.feedback.isEmpty());
            assertEquals(spec.label() + ": deletion generation unchanged", generationBefore, store.deletionGeneration());
            SystemClock.sleep(150);
        }
    }

    @Test public void optInUnifiedControllerRunsAndWritesMemoryAndReflectionInDeviceAndDeepSeekModes() throws Exception {
        for (ModeSpec spec : MODES) {
            Store store = freshStore();
            baseline(store, spec);
            enable(store, Phase16Flags.EXPERIENCE, Phase16Flags.PERCEPTION, Phase16Flags.EMBODIED_ROUTER,
                    Phase16Flags.REFLECTION, Phase16Flags.ESCALATION,
                    Phase18Flags.SHARED_MEMORY, Phase18Flags.REFLECTION_MEMORY);
            long wall = System.currentTimeMillis();
            RecordingStage stage = new RecordingStage();
            AutonomyHost host = newHost(store, stage);
            String screen = "宇宙船の再会シーン 第3話 感動した";
            AutonomyTypes.Decision d = observe(host, stage, observation(wall, "com.example.video", "TestAnime", "動画",
                    screen, "", ""));

            assertNotNull(spec.label() + ": decision delivered", d);
            assertEquals(spec.label() + ": UnifiedExperienceController is the canonical decision path",
                    "PHASE16_UNIFIED", d.reasonCode());

            List<JSONObject> memories = store.rows("memory", 1000);
            assertFalse(spec.label() + ": SharedExperienceMemory wrote an entry", memories.isEmpty());
            boolean found = false;
            for (JSONObject row : memories) if (row.optString("body", "").contains("宇宙船の再会シーン")) found = true;
            assertTrue(spec.label() + ": observed screen text persisted through the runtime canonical writer", found);
            assertFalse(spec.label() + ": runtime memory is indexed by SqliteMemorySearch",
                    store.searchMemories("宇宙船", SqliteMemorySearch.Filter.all(), 10, true).isEmpty());

            List<JSONObject> reflections = store.derivedMemories("reflection", null, "memory");
            assertFalse(spec.label() + ": ReflectionIntegration persisted a derived reflection", reflections.isEmpty());
            JSONObject reflection = reflections.get(0);
            assertFalse(spec.label() + ": reflection text is not blank", reflection.optString("text", "").isBlank());
            assertTrue(spec.label() + ": reflection cites the memory entry",
                    reflection.optString("source_ids", "").contains("entry:"));
            host.close();
            SystemClock.sleep(150);
        }
    }

    @Test public void unsavedChatCannotLeaveFeedbackOrMemoriesEvenWithHistoryEnabled() throws Exception {
        Store store = freshStore();
        baseline(store, MODES[0]);
        RecordingStage stage = new RecordingStage();
        AutonomyHost host = newHost(store, stage);
        try {
            long wall = System.currentTimeMillis();
            stage.latch = new CountDownLatch(1);
            host.userSaid(observation(wall, "dev.muse.fixture", "TestGame", "ゲーム",
                    "", "", "そのネタはもう言わないで"), false);
            assertTrue("unsaved chat turn still delivers in-memory stage callback",
                    stage.latch.await(25, TimeUnit.SECONDS));
            assertNotNull(observe(host, stage, observation(wall + 10, "dev.muse.fixture", "TestGame",
                    "ゲーム", "", "", "")));
            HumorStateStore.Data data = HumorStateStore.load(store.narrative());
            assertTrue(data.feedback.isEmpty());
            assertTrue(data.rejectedTopics.isEmpty());
            assertTrue(data.jokes.isEmpty());
            assertTrue(store.rows("memory", 1000).isEmpty());
            assertTrue(store.derivedMemories("reflection", null, "memory").isEmpty());
        } finally { host.close(); }
    }

    @Test public void defaultHumorUseAndExplicitRejectionAreWrittenInDeviceAndDeepSeekModes() throws Exception {
        for (ModeSpec spec : MODES) {
            Store store = freshStore();
            baseline(store, spec);
            // Regression: an eligible automatic reflection must not starve grounded humor.
            assertTrue(Phase16Flags.enabled(store, Phase16Flags.REFLECTION));
            assertTrue(Phase18Flags.enabled(store, Phase18Flags.HUMOR_MEMORY));
            long wall = System.currentTimeMillis();
            long seeded = SharedExperienceMemory.record(store, SharedExperienceMemory.Kind.GAME_FAILURE,
                    "TestGame", "seed-boss-failure", "ボス戦でまた負けた", "", 4, 90, true, wall - 1000, List.of());
            assertTrue("seeded shared game memory", seeded > 0);

            // OCC reading with foreshadow payoff: HybridSpontaneousSpeechPolicy.narrative_preserve yields SPEAK
            // deterministically, while HumorIntegration.decide grounds the tsukkomi in the canonical memory.
            WorldModelSession world = new WorldModelSession(store.narrative(), store::clearEpoch, store.clearEpoch(),
                    new CognitiveCompanion());
            world.companion().appraisal().appraise(new OccAppraisal.Input().evidence("test:payoff")
                    .payoff().actual(.5).expected(.2).intensity(.8), wall);
            RecordingStage stage = new RecordingStage();
            stage.world = world;
            AutonomyHost host = newHost(store, stage);

            AutonomyTypes.Decision d = observe(host, stage, observation(wall, "com.example.game", "TestGame", "ゲーム",
                    "ボス戦でまた負けた 第2形態", "", ""));
            assertNotNull(spec.label() + ": joke decision delivered", d);
            assertEquals(spec.label() + ": unified path produced the local humor response",
                    "PHASE16_UNIFIED", d.reasonCode());
            assertTrue(spec.label() + ": unified humor text is emitted locally", d.emitsText());
            assertFalse(spec.label() + ": the competing reflection still has its evidence",
                    store.derivedMemories("reflection", null, "memory").isEmpty());

            HumorStateStore.Data used = HumorStateStore.load(store.narrative());
            if (used.jokes.isEmpty()) {
                // Synthetic input only. Distinguish arbitration, veto and persistence regressions.
                var probe = MemoryCognitionBridge.runtimeHumor(store, "ボス戦でまた負けた 第2形態", "TestGame",
                        "ゲーム", "ボス戦でまた負けた 第2形態", false, .1f, .1f, .1f, .65f, wall + 1);
                String reason = probe == null ? "no recall" : probe.result() == null ? "no result"
                        : probe.result().reason() + " sources=" + probe.result().memoryIds().size()
                          + " veto=" + probe.result().vetoes() + " blocked=" + probe.result().blocked();
                fail(spec.label() + ": missing joke use, delivered=" + d.intent() + " probe=" + reason);
            }
            assertTrue(spec.label() + ": only a spoken joke may count as used", "joke".equals(d.intent())
                    || "inside_joke".equals(d.intent()));
            boolean hasUse = false;
            for (HumorStateStore.Joke j : used.jokes.values()) if (j.useCount >= 1) hasUse = true;
            assertTrue(spec.label() + ": spoken joke use count persisted", hasUse);

            AutonomyTypes.Decision rejectDecision = userSaid(host, stage, observation(wall + 2000,
                    "com.example.game", "TestGame", "ゲーム", "", "", "そのネタはもう言わないで"));
            assertNotNull(spec.label() + ": user turn delivered", rejectDecision);
            HumorStateStore.Data after = HumorStateStore.load(store.narrative());
            assertFalse(spec.label() + ": explicit rejection topic persisted", after.rejectedTopics.isEmpty());
            boolean rejectedJoke = false;
            for (HumorStateStore.Joke j : after.jokes.values()) if (j.rejected && j.rejectCount >= 1) rejectedJoke = true;
            assertTrue(spec.label() + ": explicit rejection persisted on the joke record", rejectedJoke);
            assertFalse(spec.label() + ": rejection feedback is recorded", after.feedback.isEmpty());

            host.close();
            SystemClock.sleep(150);
        }
    }
}

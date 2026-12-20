package dev.muse.plus;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;
import static org.junit.Assert.*;

/** Phase 16 Phase 10: generates the synthetic before/after comparison evidence and asserts hard invariants. */
public class Phase16EvaluationTest {
    @Test public void syntheticReplayProduces30PlusPairsAndHonestComparison() throws Exception {
        Path dir = Path.of("..", "quality", "phase16").normalize();
        UnifiedExperienceEvaluation.writeEvidence(dir);
        assertTrue(Files.isRegularFile(dir.resolve("experience_comparison.json")));
        assertTrue(Files.isRegularFile(dir.resolve("experience_comparison.csv")));
        JSONObject root = new JSONObject(new String(Files.readAllBytes(dir.resolve("experience_comparison.json")), StandardCharsets.UTF_8));
        JSONArray pairs = root.getJSONArray("pairs");
        assertTrue("at least 30 before/after pairs", pairs.length() >= 30);
        assertEquals(40, pairs.length());
        JSONObject summary = root.getJSONObject("summary");
        assertTrue(summary.getString("source").contains("synthetic"));
        assertFalse(summary.getBoolean("human_evaluation"));
        assertFalse(summary.getBoolean("real_device_evaluation"));
        assertEquals(5, summary.getJSONArray("domains").length());
        assertEquals(15, summary.getInt("domainMinutes"));
        assertEquals("integrated path never interrupts while user speaking", 0, summary.getInt("integratedInterruptionsWhileUserSpeaking"));
        assertEquals("integrated path never speaks over tense scene", 0, summary.getInt("integratedTenseSpeaks"));
        assertTrue("some behaviour changes vs legacy", summary.getInt("changedPairs") > 0);
        assertTrue("legacy baseline speaks more or asks API more", summary.getInt("legacySpeaks") > summary.getInt("integratedSpeaks"));
        assertTrue("integrated uses local utterances", summary.getInt("integratedLocalUtterances") > 0);
        assertTrue("legacy API calls reduced", summary.getInt("legacyApiCalls") > summary.getInt("integratedApiCalls"));
        // Every domain has pairs and timestamps within 15 minutes.
        for (String domain : new String[]{"X", "YouTube", "Web", "Anime", "StudyReading"}) {
            int n = 0;
            for (int i = 0; i < pairs.length(); i++) {
                JSONObject p = pairs.getJSONObject(i);
                if (!domain.equals(p.getString("domain"))) continue;
                n++;
                assertTrue(p.getInt("timestamp_sec") >= 0 && p.getInt("timestamp_sec") <= 900);
                assertEquals(UnifiedExperienceEvaluation.SOURCE, p.getString("synthetic"));
                assertFalse(p.getString("before_utterance").isBlank());
                assertFalse(p.getString("after_utterance").isBlank());
            }
            assertEquals(8, n);
        }

        // Component summary + local latency probe (numbers only; no network calls).
        JSONObject all = new JSONObject();
        all.put("source", UnifiedExperienceEvaluation.SOURCE);
        all.put("comparison", summary);
        all.put("components", UnifiedExperienceEvaluation.componentSummary());
        int n = 300;
        long[] micros = new long[n];
        var controller = new UnifiedExperienceController();
        for (int i = 0; i < n; i++) {
            long at = UnifiedExperienceEvaluation.T0 + i * 5_000L;
            var legacy = Phase16TestSupport.gate(false, CompanionPolicy.Action.NONE);
            var f = Phase16TestSupport.f().visual(0.9f).scene(0.8f).occ(0.8f, 0.7f, 0.6f)
                    .expectation(0.3f).payoff(1f).video(1f).embodied(1f).budget(0.8f).tense(0.1f).build();
            var input = new UnifiedExperienceController.StepInput(at)
                    .perception(new UnifiedPerceptionRouter.Input(at).app("com.crunchyroll").activity("動画")
                            .title("アニメ").text("00:12 台詞 " + i).observe(true).shareContext(true).cloudVision(true))
                    .embodied(SpontaneousEmbodiedRouter.Input.of(at, f, legacy, "動画"))
                    .humor(new UnifiedHumorPolicy.Input(at).scene("全滅した " + i).observation("全滅した")
                            .signals(new UnifiedHumorPolicy.Signals().necessity(0.8f).receptivity(0.8f)))
                    .escalation(new UnifiedEscalationRouter.Input(at).importance(0.5).ambiguity(0.5)
                            .consented(false).shareContext(false));
            long t0 = System.nanoTime();
            controller.step(input);
            micros[i] = Math.max(0, (System.nanoTime() - t0) / 1000L);
        }
        Arrays.sort(micros);
        JSONObject perf = new JSONObject();
        perf.put("controllerSteps", n);
        perf.put("controllerP50Micros", micros[n / 2]);
        perf.put("controllerP95Micros", micros[(int) (n * 0.95)]);
        perf.put("controllerMaxMicros", micros[n - 1]);
        var p = new Phase16TestSupport.MemoryPersistence();
        long t0 = System.nanoTime();
        for (int i = 0; i < 100; i++) {
            UnifiedMemoryLedger.putDerived(p, "joke", "ネタ" + i, java.util.List.of("entry:" + (i + 1)), "w", 1_000L + i, 50, false);
        }
        for (int i = 1; i <= 100; i++) UnifiedMemoryLedger.onEntryDeleted(p, i, "本文" + i, 2_000L + i);
        perf.put("ledgerOps", 200);
        perf.put("ledgerTotalMicros", Math.max(0, (System.nanoTime() - t0) / 1000L));
        perf.put("ledgerLiveAfterDeletion", UnifiedMemoryLedger.liveDerived(p, 3_000L).size());
        all.put("localPerformance", perf);
        Files.write(dir.resolve("evaluation_summary.json"), all.toString(2).getBytes(StandardCharsets.UTF_8));
        assertTrue("controller p95 under 20 ms", perf.getLong("controllerP95Micros") < 20_000L);
        assertEquals(0, perf.getInt("ledgerLiveAfterDeletion"));
    }
}

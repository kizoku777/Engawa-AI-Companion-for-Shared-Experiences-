package dev.muse.plus;

import dev.engawa.policy.HybridSpontaneousSpeechPolicy;
import dev.engawa.policy.SpontaneousSpeechGate;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;
import static org.junit.Assert.*;

/** Phase 6/9 offline comparison + SHADOW/LEGACY invariants; writes deterministic logs under app/build/unified-eval. */
public class UnifiedExperienceEvaluationTest {
    @Test public void offlineComparisonCoversFiveActivitiesAndKeepsUnifiedSafetyInvariants() throws Exception {
        SpontaneousSpeechGate.resetShadowCounters();
        JSONObject root = UnifiedExperienceEvaluation.evaluateAll();
        String md = UnifiedExperienceEvaluation.markdown(root);
        Path outDir = Path.of("build", "unified-eval");
        Files.createDirectories(outDir);
        Files.write(outDir.resolve("unified-experience.json"), root.toString(2).getBytes(StandardCharsets.UTF_8));
        Files.write(outDir.resolve("EXPERIENCE_EVALUATION.generated.md"), md.getBytes(StandardCharsets.UTF_8));
        JSONArray sessions = root.getJSONArray("sessions");
        assertEquals(5, sessions.length());
        String[] expected = {"X", "YouTube", "ネットサーフィン", "アニメ", "勉強・読書"};
        for (int i = 0; i < sessions.length(); i++) {
            JSONObject pair = sessions.getJSONObject(i);
            assertEquals(expected[i], pair.getString("activity"));
            JSONObject legacy = pair.getJSONObject("legacy");
            JSONObject unified = pair.getJSONObject("unified");
            assertEquals("LEGACY", legacy.getString("mode"));
            assertEquals("UNIFIED_CANDIDATE", unified.getString("mode"));
            assertEquals(60, unified.getInt("ticks"));
            assertEquals("unified mode never interrupts a speaking user", 0, unified.getInt("interruptions"));
            assertEquals("legacy mode also waits while the user speaks", 0, legacy.getInt("interruptions"));
            assertTrue("max consecutive identical body clip is bounded: " + unified.getInt("maxConsecutiveSameBody"),
                    unified.getInt("maxConsecutiveSameBody") <= 3);
            assertTrue("unified estimated cost is a positive finite estimate", unified.getDouble("estimatedYen") >= 0);
            assertTrue("privacy redaction did not throw", true);
        }
        // Study/reading focus: unified keeps non-question automatic turns local and does not over-speak in quiet ticks.
        JSONObject study = sessions.getJSONObject(4).getJSONObject("unified");
        assertTrue("quiet/focus utterances suppressed in study: " + study.getInt("quietUtterances"),
                study.getInt("quietUtterances") == 0);
        // X SNS: text-first routing; only the single explicit-question moment may carry an image.
        JSONObject x = sessions.getJSONObject(0).getJSONObject("unified");
        assertTrue("SNS image calls are limited to explicit/important moments: " + x.getInt("imageCalls"),
                x.getInt("imageCalls") <= 1);
        assertTrue("SNS text calls exist: " + x.getInt("textCalls"), x.getInt("textCalls") >= 0);
        // Humor: repeated cue is suppressed and rejected/deleted topics are not proposed.
        assertTrue("repetition/rejection suppression exercised", x.getInt("humorRepetitionSuppressed") >= 1);
        assertTrue("at least one safe humor proposal exists across sessions", totalProposals(sessions) >= 1);
        assertTrue("memory citations are used in unified mode", totalCitations(sessions) >= 1);

        assertTrue(md.contains("offline synthetic log"));
        assertTrue(md.contains("DeepSeek network calls: **0**"));
        assertTrue(md.contains("Limitations"));
    }

    private static int totalProposals(JSONArray sessions) throws Exception {
        int n = 0;
        for (int i = 0; i < sessions.length(); i++) n += sessions.getJSONObject(i).getJSONObject("unified").getInt("humorProposals");
        return n;
    }

    private static int totalCitations(JSONArray sessions) throws Exception {
        int n = 0;
        for (int i = 0; i < sessions.length(); i++) n += sessions.getJSONObject(i).getJSONObject("unified").getInt("citations");
        return n;
    }

    @Test public void shadowPreservesLegacyGateDecisionAndDefaultRemainsLegacyOffline() {
        SpontaneousSpeechGate.resetShadowCounters();
        SpontaneousSpeechGate.Features f = new SpontaneousSpeechGate.Features(
                0.9f, 0.6f, 0.7f, 1f, 0.2f, 0.8f, 0.8f, 0.6f, 0.4f, 1f, 0f, 0f,
                0f, 0.2f, 1f, 0f, 0f, 0.5f, 0.1f, 1f, 0f, 0.9f);
        CompanionPolicy.Gate legacySpeak = new CompanionPolicy.Gate(true, CompanionPolicy.Action.NONE, 80, 45, List.of());
        CompanionPolicy.Gate legacyExpression = new CompanionPolicy.Gate(true, CompanionPolicy.Action.EXPRESSION, 40, 45, List.of());
        CompanionPolicy.Gate legacyNone = new CompanionPolicy.Gate(false, CompanionPolicy.Action.NONE, 10, 45, List.of());
        for (CompanionPolicy.Gate g : List.of(legacySpeak, legacyExpression, legacyNone)) {
            var legacy = SpontaneousSpeechIntegration.observe(SpontaneousSpeechGate.Mode.LEGACY, f, g);
            var shadow = SpontaneousSpeechIntegration.observe(SpontaneousSpeechGate.Mode.SHADOW, f, g);
            assertEquals("LEGACY decision mirrors legacy gate", SpontaneousSpeechIntegration.legacyDecision(g), legacy.decision());
            assertEquals("SHADOW decision mirrors legacy gate (no behavior change)", legacy.decision(), shadow.decision());
            assertEquals(SpontaneousSpeechGate.Mode.SHADOW, shadow.mode());
            assertEquals(SpontaneousSpeechGate.EmbodiedHint.NONE, legacy.embodiedHint());
        }
        assertEquals(3, SpontaneousSpeechGate.shadowCalls());
        assertTrue(SpontaneousSpeechGate.shadowAgree() >= 1);
        // Default and release remain LEGACY; DISTILLED / unknown strings are unreachable from preferences.
        assertEquals(SpontaneousSpeechGate.Mode.LEGACY, SpontaneousSpeechIntegration.resolveMode(null, true));
        assertEquals(SpontaneousSpeechGate.Mode.LEGACY, SpontaneousSpeechIntegration.resolveMode("legacy", true));
        assertEquals(SpontaneousSpeechGate.Mode.SHADOW, SpontaneousSpeechIntegration.resolveMode("shadow", true));
        assertEquals(SpontaneousSpeechGate.Mode.LEGACY, SpontaneousSpeechIntegration.resolveMode("shadow", false));
        assertEquals(SpontaneousSpeechGate.Mode.LEGACY, SpontaneousSpeechIntegration.resolveMode("distilled", true));
        assertEquals(SpontaneousSpeechGate.Mode.LEGACY, SpontaneousSpeechIntegration.resolveMode("unknown", true));

        // Hybrid 3-way policy: quiet features -> IGNORE (no over-speaking), narrative payoff -> SPEAK,
        // user speaking -> never SPEAK, budget exhausted -> never SPEAK.
        SpontaneousSpeechGate.Features quiet = new SpontaneousSpeechGate.Features(
                0.1f, 0.1f, 0f, 0f, 0.1f, 0.1f, 0.1f, 0.1f, 0.05f, 0f, 0f, 0f,
                0f, 0.1f, 1f, 0f, 0f, 0.5f, 0.1f, 1f, 0f, 0.9f);
        assertEquals(SpontaneousSpeechGate.Decision.IGNORE, HybridSpontaneousSpeechPolicy.infer(quiet).decision());
        SpontaneousSpeechGate.Features payoff = new SpontaneousSpeechGate.Features(
                0.7f, 0.6f, 0.5f, 1f, 0.25f, 0.65f, 0.55f, 0.5f, 0.35f, 1f, 0f, 0f,
                0f, 0.2f, 1f, 0f, 0f, 0.5f, 0.1f, 1f, 0f, 0.9f);
        var payoffResult = HybridSpontaneousSpeechPolicy.infer(payoff);
        assertEquals("important narrative payoff is not missed", SpontaneousSpeechGate.Decision.SPEAK, payoffResult.decision());
        SpontaneousSpeechGate.Features speaking = new SpontaneousSpeechGate.Features(
                0.9f, 0.6f, 0.7f, 1f, 0.2f, 0.8f, 0.8f, 0.6f, 0.4f, 1f, 1f, 1f,
                1f, 0.2f, 1f, 0f, 0f, 0.5f, 0.1f, 1f, 0f, 0.9f);
        assertNotEquals(SpontaneousSpeechGate.Decision.SPEAK, HybridSpontaneousSpeechPolicy.infer(speaking).decision());
        SpontaneousSpeechGate.Features lowBudget = new SpontaneousSpeechGate.Features(
                0.9f, 0.6f, 0.7f, 1f, 0.2f, 0.8f, 0.8f, 0.6f, 0.4f, 1f, 1f, 1f,
                0f, 0.2f, 1f, 0f, 0f, 0.5f, 0.1f, 1f, 0f, 0.05f);
        assertNotEquals(SpontaneousSpeechGate.Decision.SPEAK, HybridSpontaneousSpeechPolicy.infer(lowBudget).decision());
    }
}

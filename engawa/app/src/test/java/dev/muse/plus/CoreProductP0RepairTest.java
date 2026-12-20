package dev.muse.plus;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Instant;
import org.json.JSONObject;
import org.junit.Test;
import static org.junit.Assert.*;

/**
 * P0 repair contracts from the independent core-product acceptance audit:
 * MB-P0-01/02/04/05 wiring, conservative monthly-500-yen budget defaults and the PR #23 privacy fix.
 * Complements the Android runtime integration test {@code Phase18CanonicalRuntimeDeviceTest}.
 */
public class CoreProductP0RepairTest {
    private static final long NOW = Instant.parse("2026-12-16T02:00:00Z").toEpochMilli();
    private static final long YEN = UnifiedBudgetGuard.YEN;

    @Test public void monthly500YenContractDefaultsAndConservativeFxAreUnified() {
        // Legacy display/API rows keep 150.0 for compatibility; every enforcement/planning path uses >=165.
        assertEquals(150.0, ApiUsage.JPY_PER_USD, 0.0);
        assertTrue("budget FX must be conservative (>=165 JPY/USD)", ApiUsage.BUDGET_JPY_PER_USD >= 165.0);
        assertEquals(ApiUsage.BUDGET_JPY_PER_USD, UnifiedBudgetGuard.DEFAULT_JPY_PER_USD, 0.0);
        assertEquals(ApiUsage.BUDGET_JPY_PER_USD, Phase17Budget.FX_JPY_PER_USD, 0.0);
        // Default monthly cap in cents must not exceed the 500-yen contract at the conservative rate.
        double capYen = UsageBudget.DEFAULT_MONTHLY_BUDGET_CENTS * 0.01 * UnifiedBudgetGuard.DEFAULT_JPY_PER_USD;
        assertTrue("default monthly cap " + capYen + " yen must stay within 500 yen", capYen <= 500.0);
        assertTrue("default monthly cap should use most of the 500-yen budget", capYen > 495.0);
        assertEquals(303, UsageBudget.DEFAULT_MONTHLY_BUDGET_CENTS);
        assertTrue(Phase17Budget.defaultPlan().withinCap());
    }

    @Test public void remainingFractionUsesLiveGuardBalanceIncludingHeldAndUnknownCalls() throws Exception {
        var p = new Phase16TestSupport.MemoryPersistence();
        assertEquals("fresh ledger has the full budget remaining", 1.0, UnifiedBudgetGuard.remainingFraction(p, NOW), 1e-9);

        long maxOut = 500;
        long estIn = 1000;
        long expectedHold = UnifiedBudgetGuard.costMicroYen(ApiUsage.FLASH_PEAK,
                estIn + UnifiedBudgetGuard.IMAGE_TOKENS, maxOut, 0, UnifiedBudgetGuard.DEFAULT_JPY_PER_USD);
        var reservation = UnifiedBudgetGuard.reserve(p, "hold-1", UnifiedBudgetGuard.Bucket.CHAT_SPONTANEOUS,
                "deepseek-flash", estIn, maxOut, 1, NOW, UnifiedBudgetGuard.DEFAULT_JPY_PER_USD);
        assertTrue(reservation.accepted());
        double expectedWithHold = (500 * YEN - reservation.holdMicroYen()) / (double) (500 * YEN);
        assertEquals("held/unsettled reservations reduce the live fraction", expectedWithHold,
                UnifiedBudgetGuard.remainingFraction(p, NOW), 1e-9);
        assertTrue(UnifiedBudgetGuard.remainingFraction(p, NOW) < 1.0);

        // Not sent -> refunded and the fraction recovers.
        UnifiedBudgetGuard.settle(p, "hold-1", null, false, false, false, NOW, UnifiedBudgetGuard.DEFAULT_JPY_PER_USD);
        assertEquals(1.0, UnifiedBudgetGuard.remainingFraction(p, NOW), 1e-9);

        // Unreported post-send keeps the hold as spent (conservative unknown cost).
        var unknownHold = UnifiedBudgetGuard.reserve(p, "unknown-1", UnifiedBudgetGuard.Bucket.MEMORY_REFLECTION,
                "deepseek-flash", 400, 100, 0, NOW, UnifiedBudgetGuard.DEFAULT_JPY_PER_USD);
        assertTrue(unknownHold.accepted());
        UnifiedBudgetGuard.settle(p, "unknown-1", null, false, true, false, NOW, UnifiedBudgetGuard.DEFAULT_JPY_PER_USD);
        double afterUnknown = (500 * YEN - unknownHold.holdMicroYen()) / (double) (500 * YEN);
        assertEquals(UnifiedBudgetGuard.remainingFraction(p, NOW), afterUnknown, 1e-9);

        // Actual persisted spend: 400 yen spent -> 0.2 remaining, live from the ledger (no hardcoded 0.8).
        JSONObject ledger = new JSONObject().put("v", 1).put("month", UnifiedBudgetGuard.monthOf(NOW))
                .put("spent_micro_yen", 400 * YEN)
                .put("buckets", new JSONObject().put("MEMORY_REFLECTION", 400 * YEN))
                .put("holds", new JSONObject());
        p.write(UnifiedBudgetGuard.KEY, ledger.toString());
        assertEquals(0.2, UnifiedBudgetGuard.remainingFraction(p, NOW), 1e-9);

        // A previous month's ledger never depresses the new month's fraction.
        JSONObject old = new JSONObject().put("v", 1).put("month", "2020-01")
                .put("spent_micro_yen", 500 * YEN)
                .put("buckets", new JSONObject().put("MEMORY_REFLECTION", 500 * YEN))
                .put("holds", new JSONObject());
        p.write(UnifiedBudgetGuard.KEY, old.toString());
        assertEquals(1.0, UnifiedBudgetGuard.remainingFraction(p, NOW), 1e-9);
    }

    @Test public void p0RuntimeCallPathsAndRemovedHardcodedBudgetAreWired() throws Exception {
        Path base = EvalLineEndingsTest.engawaDir().resolve("app/src/main/java/dev/muse/plus");
        String host = read(base.resolve("AutonomyHost.java"));
        String overlay = read(base.resolve("MuseOverlay.java"));
        String ai = read(base.resolve("Ai.java"));
        String perception = read(base.resolve("UnifiedPerceptionRouter.java"));
        String companionMemory = read(base.resolve("CompanionMemory.java"));
        String coordinator = read(base.resolve("Phase17Coordinator.java"));
        String mainActivity = read(base.resolve("MainActivity.java"));
        String onboarding = read(base.resolve("OnboardingView.java"));

        // MB-P0-01: canonical unified orchestration lives in AutonomyHost (the real v3 device/deepseek path).
        assertTrue(host.contains("new UnifiedExperienceController("));
        assertTrue(host.contains("unified.step("));
        assertTrue(host.contains("SpontaneousSpeechIntegration.observe("));
        assertTrue(host.contains("stage.acousticGate()"));
        // MB-P0-02: runtime writers for canonical memory, reflection, humor use and user rejection.
        assertTrue(host.contains("SharedExperienceMemory.record("));
        assertTrue(host.contains("MemoryCognitionBridge.reflect("));
        assertTrue(host.contains("ReflectionIntegration.reflect("));
        assertTrue(host.contains("HumorIntegration.recordUse("));
        assertTrue(host.contains("HumorIntegration.onFeedback("));
        assertTrue(host.contains("HumorIntegration.onExplicitReject("));
        // MB-P0-04: PersonalityEvolution remains the long-term personality owner in the Phase17 seam.
        assertTrue(coordinator.contains("new PersonalityEvolution()"));
        // MB-P0-05: no fixed 0.8 remaining-budget fraction; real ledger fraction reaches the routers.
        assertFalse(overlay.contains(".budgetRemainingFraction(0.8)"));
        assertFalse(host.contains("budgetRemainingFraction(0.8)"));
        assertTrue(host.contains("UnifiedBudgetGuard.remainingFraction(store, wallNow)"));
        assertTrue(overlay.contains("UnifiedBudgetGuard.remainingFraction(store, wallNow)"));
        // Budget guard is always active for DeepSeek and uses conservative FX; defaults match the 500-yen contract.
        assertTrue(ai.contains("boolean guardOn = deepseek;"));
        assertTrue(ai.contains("UnifiedBudgetGuard.DEFAULT_JPY_PER_USD"));
        assertFalse(ai.contains("guardOn = deepseek && Phase16Flags"));
        assertFalse(mainActivity.contains("monthlyBudgetCents\",1000"));
        assertFalse(mainActivity.contains("monthlyBudgetCents\", 1000"));
        assertFalse(onboarding.contains("monthlyBudgetCents\", 1000"));
        assertTrue(onboarding.contains("UsageBudget.DEFAULT_MONTHLY_BUDGET_CENTS"));
        // MB-P0-06 / DUP-08: one shared Stage11AcousticGate receives real playback availability + VAD; the
        // overlay no longer owns a second UnifiedExperienceController instance (AutonomyHost is the sole owner).
        assertFalse("MuseOverlay must not keep a duplicate UnifiedExperienceController",
                overlay.contains("new UnifiedExperienceController("));
        assertFalse(overlay.contains("unifiedExperienceStep("));
        assertTrue(overlay.contains("Stage11AcousticGate acousticGate() { return stage11AcousticGate; }"));
        assertTrue(overlay.contains("stage11AcousticGate.audioAvailable(playbackAudioAvailable())"));
        assertTrue(overlay.contains("stage11AcousticGate.vadFrame("));
        assertTrue(host.contains(".audio(store.flag(\"audioContext\"), stage.playbackAudioAvailable(), stage.vadSpeechNow())"));
        assertTrue(overlay.contains("public boolean playbackAudioAvailable() { return MuseOverlay.this.playbackAudioAvailable(); }"));
        assertTrue(overlay.contains("public boolean vadSpeechNow() { return vadState.available() && vadState.speech(); }"));
        assertFalse(perception.contains("new AcousticEventStateMachine"));
        assertFalse(overlay.contains("new AcousticEventStateMachine"));
        // DUP-02: Phase18 schema v6 context takes precedence instead of concatenating the retired JSON ledger.
        int phase18Context = companionMemory.indexOf("Phase18Flags.enabled(store, Phase18Flags.MEMORY_CONTEXT)");
        int legacyDerived = companionMemory.indexOf("UnifiedMemoryIntegration.derivedContext", phase18Context);
        assertTrue(phase18Context > 0 && legacyDerived > phase18Context);
        assertTrue(companionMemory.substring(phase18Context, legacyDerived).contains("else if (Phase16Flags.enabled"));
    }

    private static String read(Path p) throws Exception {
        return new String(Files.readAllBytes(p), StandardCharsets.UTF_8);
    }
}

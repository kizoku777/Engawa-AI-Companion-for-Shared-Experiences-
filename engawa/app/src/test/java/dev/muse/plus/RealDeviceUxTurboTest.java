package dev.muse.plus;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import org.junit.Test;
import static org.junit.Assert.*;

/**
 * Verifies real-device UX improvements:
 * 1. Smooth render cadence and suppression of rapid meaningless expression switches (ExpressionPaceGuard).
 * 2. Double-tap immediate screen commentary and screen-first topic priority (TurboMode + MuseOverlay + AutonomyHost).
 * 3. Opt-in Turbo Mode (default OFF, fast X/scroll cadence, API budget bypass while keeping accounting & privacy intact).
 */
public class RealDeviceUxTurboTest {

    @Test public void expressionPaceGuardPreventsTwicePerSecondFlicker() {
        ExpressionPaceGuard guard = new ExpressionPaceGuard();
        assertTrue("first reflex passes", guard.allowReflex(1000L, false));
        assertFalse("reflex 500ms later is blocked", guard.allowReflex(1500L, false));
        assertFalse("reflex 2000ms later is still blocked", guard.allowReflex(3000L, false));
        assertFalse("ambient decision 1000ms after reflex is blocked", guard.allowDecision(2000L, false));
        assertTrue("urgent event (win/loss/user) always passes", guard.allowReflex(2100L, true));
        assertFalse("ambient reflex right after urgent event yields", guard.allowReflex(3000L, false));
        assertTrue("decision passes after MIN_DECISION_GAP_MS", guard.allowDecision(2100L + ExpressionPaceGuard.MIN_DECISION_GAP_MS, false));
        assertTrue("reflex passes after MIN_REFLEX_GAP_MS", guard.allowReflex(2100L + ExpressionPaceGuard.MIN_DECISION_GAP_MS + ExpressionPaceGuard.MIN_REFLEX_GAP_MS, false));
    }

    @Test public void expressionPaceGuardStabilizesIdleFaceAndSmoothsRenderCaps() {
        ExpressionPaceGuard guard = new ExpressionPaceGuard();
        assertEquals("idle", guard.stabilizeFace(1000L, "idle", false));
        assertEquals("rapid non-urgent face change held", "idle", guard.stabilizeFace(1500L, "think", false));
        assertEquals("face updates after hold window", "think", guard.stabilizeFace(1000L + ExpressionPaceGuard.MIN_FACE_HOLD_MS, "think", false));
        assertEquals("immediate state bypasses hold", "happy", guard.stabilizeFace(3000L, "happy", true));
        assertEquals("sleep bypasses hold", "sleep", guard.stabilizeFace(3200L, "sleep", false));

        // FULL tier (38/84/160 ms) upgraded to smooth 60/30/20 FPS; thermal/saving caps preserved.
        assertEquals(16, ExpressionPaceGuard.smoothRenderIntervalMs(38, true, false, false));
        assertEquals(16, ExpressionPaceGuard.smoothRenderIntervalMs(38, false, true, false));
        assertEquals(33, ExpressionPaceGuard.smoothRenderIntervalMs(84, false, false, false));
        assertEquals(50, ExpressionPaceGuard.smoothRenderIntervalMs(160, false, false, false));
        assertEquals(200, ExpressionPaceGuard.smoothRenderIntervalMs(200, true, false, false));
        assertEquals(400, ExpressionPaceGuard.smoothRenderIntervalMs(400, true, true, true));

        // Crossfade blends pose/oblique/expression changes, keeps blink and lip-sync crisp.
        assertTrue(ExpressionPaceGuard.shouldCrossfade("expressions/idle", "poses/coview_left"));
        assertTrue(ExpressionPaceGuard.shouldCrossfade("expressions/idle", "expressions/happy"));
        assertFalse(ExpressionPaceGuard.shouldCrossfade("expressions/idle", "expressions/blink"));
        assertFalse(ExpressionPaceGuard.shouldCrossfade("expressions/idle", "expressions/talk_small"));
        assertFalse(ExpressionPaceGuard.shouldCrossfade("expressions/talk_small", "expressions/talk_large"));
        assertFalse(ExpressionPaceGuard.shouldCrossfade("expressions/idle", "expressions/idle"));
    }

    @Test public void turboModeSuppressesOldMemoryHijackAndPrioritizesCurrentScreen() {
        // Turbo Mode always suppresses unprompted old memories.
        assertFalse(TurboMode.allowSpontaneousMemory(true, 100_000L, 1_000L, 1_000_000L, 0L, true));
        assertFalse(TurboMode.allowSpontaneousMemory(true, 100_000L, 1_000L, 1_000_000L, 0L, false));

        // Normal mode: actively scrolling/changing screen suppresses old-memory hijack.
        assertFalse("active screen change within 25s suppresses old memory",
                TurboMode.allowSpontaneousMemory(false, 20_000L, 10_000L, 500_000L, 0L, true));
        assertFalse("short gap < 180s with screen text suppresses old memory",
                TurboMode.allowSpontaneousMemory(false, 60_000L, 10_000L, 500_000L, 400_000L, true));
        assertTrue("quiet settled screen after 180s allows occasional memory",
                TurboMode.allowSpontaneousMemory(false, 60_000L, 10_000L, 600_000L, 400_000L, true));

        // Screen-first priority header strips player clock and marks screen content as top priority.
        String header = TurboMode.buildScreenPriorityHeader("04:20 / 24:00 Xの最新ポスト: 新しいゲーム発表！", "");
        assertTrue(header.contains("いま画面に見えている内容（最優先）"));
        assertTrue(header.contains("新しいゲーム発表"));
        assertFalse("player clock stripped", header.contains("04:20 / 24:00"));
        assertEquals("", TurboMode.buildScreenPriorityHeader("   ", ""));

        // Double-tap and Turbo prompts both prioritize live screen and forbid silence on double-tap.
        String tapPrompt = TurboMode.buildScreenCommentPrompt(true, "自動", "穏やか", "");
        assertTrue(tapPrompt.contains("2回タップ"));
        assertTrue(tapPrompt.contains("最優先"));
        String turboPrompt = TurboMode.buildScreenCommentPrompt(false, "自動", "穏やか", "");
        assertTrue(turboPrompt.contains("ターボモード"));
        assertTrue(turboPrompt.contains("最優先"));
    }

    @Test public void turboModeReplyParsingAndCadence() {
        assertEquals("おっ、新作発表すごいですね！",
                TurboMode.extractSpokenLine("{\"speak\":true,\"message\":\"おっ、新作発表すごいですね！\",\"emotion\":\"surprise\"}"));
        assertEquals("surprise",
                TurboMode.extractEmotion("{\"speak\":true,\"message\":\"おっ、新作発表すごいですね！\",\"emotion\":\"surprise\"}"));
        assertEquals("", TurboMode.extractSpokenLine("{\"speak\":false,\"message\":\"\"}"));
        assertEquals("これは気になりますね",
                TurboMode.extractSpokenLine("<think>internal</think>これは気になりますね"));
        assertEquals("面白い展開ですね",
                TurboMode.extractSpokenLine("{\"text\":\"面白い展開ですね\",\"emotion\":\"funny\"}"));

        // Healthy turbo uses burst/base; thermal warning or backpressure backs off safely.
        assertEquals(TurboMode.SAMPLE_BURST_MS, TurboMode.nextTurboObservationIntervalMs(false, false, true));
        assertEquals(TurboMode.SAMPLE_BASE_MS, TurboMode.nextTurboObservationIntervalMs(false, false, false));
        assertEquals(AdaptiveTurbo.BASE_MS, TurboMode.nextTurboObservationIntervalMs(true, false, true));
        assertEquals(AdaptiveTurbo.BASE_MS, TurboMode.nextTurboObservationIntervalMs(false, true, true));
    }

    @Test public void wiringContractsForDoubleTapTurboAndSafetyAreIntact() throws Exception {
        Path base = EvalLineEndingsTest.engawaDir().resolve("app/src/main/java/dev/muse/plus");
        String overlay = read(base.resolve("MuseOverlay.java"));
        String ai = read(base.resolve("Ai.java"));
        String host = read(base.resolve("AutonomyHost.java"));
        String mainActivity = read(base.resolve("MainActivity.java"));

        // Double-tap triggers immediate speech commentary instead of silent pet only.
        assertTrue(overlay.contains("requestImmediateSpeech();"));
        assertTrue(overlay.contains("TurboMode.enabled(store)"));
        assertTrue(overlay.contains("TurboMode.allowSpontaneousMemory("));
        assertTrue(overlay.contains("expressionPace.allowReflex("));
        assertTrue(overlay.contains("expressionPace.stabilizeFace("));

        // Ai keeps guardOn contract and passes !unlimitedTurbo to reserve so accounting continues.
        assertTrue(ai.contains("boolean guardOn = deepseek;"));
        assertTrue(ai.contains("boolean unlimitedTurbo = TurboMode.enabled(store);"));
        assertTrue(ai.contains("budget.reserve(estimate,body.getInt(\"max_tokens\"),!unlimitedTurbo)"));

        // AutonomyHost prioritizes screen content and computes real screenChanged.
        assertTrue(host.contains("TurboMode.buildScreenPriorityHeader("));
        assertTrue(host.contains("if (!TurboMode.enabled(store))"));

        // MainActivity confirms before turning on unlimited Turbo Mode.
        assertTrue(mainActivity.contains("ターボモードを有効にしますか？"));
        assertTrue(mainActivity.contains("TurboMode.setEnabled(store, true)"));

        // Overlay speech bubble uses dynamic width + bounded ScrollView without TruncateAt.END clipping.
        assertTrue(overlay.contains("SpeechBubbleStyle.overlayBubbleWidthPx("));
        assertTrue(overlay.contains("SpeechBubbleStyle.overlayBubbleMaxHeightPx("));
        assertTrue(overlay.contains("suggestion.setMaxLines(Integer.MAX_VALUE);"));
        assertTrue(overlay.contains("suggestion.setEllipsize(null);"));
    }

    @Test public void overlayBubbleSizingUsesAvailableWidthAndBoundedHeight() {
        // Typical 1080px phone (~360-412dp at ~2.75-3x density), badge ~336px, margin 60px, max 816px, min 420px:
        int w = SpeechBubbleStyle.overlayBubbleWidthPx(1080, 336, 60, 816, 420);
        assertEquals("uses available width without colliding with badge", 684, w);
        // Wide tablet (2000px) still caps at maxBubblePx (816px).
        assertEquals(816, SpeechBubbleStyle.overlayBubbleWidthPx(2000, 336, 60, 816, 420));
        // Narrow viewport respects available space cleanly.
        assertEquals(300, SpeechBubbleStyle.overlayBubbleWidthPx(600, 240, 60, 816, 420));
        // Height caps at min(maxBubbleHeightPx, 36% of screen height).
        assertEquals(720, SpeechBubbleStyle.overlayBubbleMaxHeightPx(2400, 720));
        assertEquals(360, SpeechBubbleStyle.overlayBubbleMaxHeightPx(1000, 720));
    }

    private static String read(Path p) throws Exception {
        return new String(Files.readAllBytes(p), StandardCharsets.UTF_8);
    }
}

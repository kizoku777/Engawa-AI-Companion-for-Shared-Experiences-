package dev.muse.plus;

import dev.engawa.policy.DeepSeekContextBridge;
import dev.engawa.policy.SpontaneousSpeechGate;
import java.util.List;
import org.junit.Test;
import static org.junit.Assert.*;

/**
 * Phase 5: five priority experiences (X/SNS, YouTube, web, anime, study/reading), Stage 11
 * acoustic post-processing + availability gate, and DeepSeek bridge prefix/privacy/route integrity.
 */
public class UnifiedPerceptionIntegrationTest {
    private static PerceptionRouter.Input in(String pkg, String text, String activity, boolean hasImage,
                                             boolean imageConsent, boolean question, boolean important) {
        return new PerceptionRouter.Input(pkg, pkg, text, activity, hasImage, false, false, true, imageConsent,
                imageConsent, false, true, RuntimeBudget.Tier.FULL, question, important, true, 0.8f, true);
    }

    @Test public void routerClassifiesTheFivePriorityDomains() {
        assertEquals(PerceptionRouter.Domain.X_SNS, PerceptionRouter.classify("com.twitter.android", "X", "ホーム タイムライン", "自動"));
        assertEquals(PerceptionRouter.Domain.YOUTUBE, PerceptionRouter.classify("com.google.android.youtube", "YouTube", "おすすめ", "動画"));
        assertEquals(PerceptionRouter.Domain.WEB_BROWSING, PerceptionRouter.classify("com.android.chrome", "Chrome", "ニュース記事の見出し", "自動"));
        assertEquals(PerceptionRouter.Domain.ANIME, PerceptionRouter.classify("com.android.chrome", "Chrome", "アニメ 第3話 あらすじ", "動画"));
        assertEquals(PerceptionRouter.Domain.STUDY_READING, PerceptionRouter.classify("com.android.chrome", "Chrome", "参考書 英単語 第2章", "自動"));
        assertEquals(PerceptionRouter.Domain.STUDY_READING, PerceptionRouter.classify("com.amazon.kindle", "Kindle", "本文ページ", "読書"));
        assertEquals(PerceptionRouter.Domain.OTHER, PerceptionRouter.classify("com.example.unknown", "unknown", "", "自動"));
    }

    @Test public void consentScreenOffOfflineAndThermalFailClosedToLocal() {
        assertTrue(PerceptionRouter.plan(in("com.twitter.android", "タイムライン", "自動", true, true, false, false)).cloudAllowed());
        PerceptionRouter.Input offline = new PerceptionRouter.Input("com.twitter.android", "X", "タイムライン", "自動", true,
                true, false, true, true, true, false, true, RuntimeBudget.Tier.FULL, false, false, true, 0.8f, true);
        assertEquals(PerceptionRouter.Mode.LOCAL_ONLY, PerceptionRouter.plan(offline).mode());
        assertEquals("offline_local_only", PerceptionRouter.plan(offline).reasonCode());
        PerceptionRouter.Input device = new PerceptionRouter.Input("com.twitter.android", "X", "タイムライン", "自動", true,
                false, true, true, true, true, false, true, RuntimeBudget.Tier.FULL, false, false, true, 0.8f, true);
        assertEquals(PerceptionRouter.Mode.LOCAL_ONLY, PerceptionRouter.plan(device).mode());
        PerceptionRouter.Input noShare = new PerceptionRouter.Input("com.twitter.android", "X", "タイムライン", "自動", true,
                false, false, false, true, true, false, true, RuntimeBudget.Tier.FULL, false, false, true, 0.8f, true);
        assertEquals("share_context_not_consented", PerceptionRouter.plan(noShare).reasonCode());
        PerceptionRouter.Input dark = new PerceptionRouter.Input("com.twitter.android", "X", "タイムライン", "自動", true,
                false, false, true, true, true, false, false, RuntimeBudget.Tier.FULL, false, false, true, 0.8f, true);
        assertEquals("screen_off_local_only", PerceptionRouter.plan(dark).reasonCode());
        assertEquals("thermal_severe_local_only", PerceptionRouter.plan(new PerceptionRouter.Input("com.twitter.android", "X",
                "タイムライン", "自動", true, false, false, true, true, true, false, true, RuntimeBudget.Tier.SEVERE,
                false, false, true, 0.8f, true)).reasonCode());
        assertEquals("no_input", PerceptionRouter.plan(null).reasonCode());
    }

    @Test public void domainSpecificLocalTextAndImageRouting() {
        // X: text first; image only with explicit question/importance and image consent.
        PerceptionRouter.Plan x = PerceptionRouter.plan(in("com.twitter.android", "タイムライン", "自動", true, true, false, false));
        assertEquals(PerceptionRouter.Mode.TEXT_ONLY, x.mode());
        assertFalse(x.sendsImage());
        PerceptionRouter.Plan xAsk = PerceptionRouter.plan(in("com.twitter.android", "投稿の画像は？", "自動", true, true, true, false));
        assertEquals(PerceptionRouter.Mode.IMAGE_AND_TEXT, xAsk.mode());
        PerceptionRouter.Plan xNoConsent = PerceptionRouter.plan(in("com.twitter.android", "投稿の画像は？", "自動", true, false, true, false));
        assertEquals(PerceptionRouter.Mode.TEXT_ONLY, xNoConsent.mode());

        // YouTube/anime: image+text for important/asked moments, otherwise text context.
        PerceptionRouter.Plan yt = PerceptionRouter.plan(in("com.google.android.youtube", "再生中", "動画", true, true, false, false));
        assertEquals(PerceptionRouter.Mode.TEXT_ONLY, yt.mode());
        PerceptionRouter.Plan ytImportant = PerceptionRouter.plan(in("com.google.android.youtube", "再生中", "動画", true, true, false, true));
        assertEquals(PerceptionRouter.Mode.IMAGE_AND_TEXT, ytImportant.mode());
        PerceptionRouter.Plan anime = PerceptionRouter.plan(in("com.android.chrome", "アニメ 第3話", "動画", true, true, true, false));
        assertEquals(PerceptionRouter.Domain.ANIME, anime.domain());
        assertEquals(PerceptionRouter.Mode.IMAGE_AND_TEXT, anime.mode());
        PerceptionRouter.Plan animeLow = PerceptionRouter.plan(in("com.android.chrome", "アニメ 第3話", "動画", true, true, false, false));
        assertEquals(PerceptionRouter.Mode.TEXT_ONLY, animeLow.mode());

        // Web: text first; image only on an explicit user question.
        PerceptionRouter.Plan web = PerceptionRouter.plan(in("com.android.chrome", "記事", "自動", true, true, false, true));
        assertEquals(PerceptionRouter.Mode.TEXT_ONLY, web.mode());
        PerceptionRouter.Plan webAsk = PerceptionRouter.plan(in("com.android.chrome", "この記事を説明して", "自動", true, true, true, false));
        assertEquals(PerceptionRouter.Mode.IMAGE_AND_TEXT, webAsk.mode());

        // Study/reading: local OCR first unless a cloud-worthy question/moment occurs under consent.
        PerceptionRouter.Plan study = PerceptionRouter.plan(in("com.amazon.kindle", "本文", "読書", false, false, false, false));
        assertEquals(PerceptionRouter.Mode.LOCAL_ONLY, study.mode());
        assertTrue(study.localOcrFirst());
        PerceptionRouter.Plan studyAsk = PerceptionRouter.plan(in("com.android.chrome", "参考書 問題集", "勉強", true, true, true, false));
        assertEquals(PerceptionRouter.Mode.IMAGE_AND_TEXT, studyAsk.mode());
        PerceptionRouter.Plan studyImportant = PerceptionRouter.plan(in("com.android.chrome", "参考書 問題集", "勉強", true, true, false, true));
        assertEquals(PerceptionRouter.Mode.TEXT_ONLY, studyImportant.mode());
        assertNull("local-only frame creates no Ai request", PerceptionRouter.toAiRequest(study, "observe", "q", "screen", "", "img", "screen"));
        Ai.Request textOnly = PerceptionRouter.toAiRequest(x, "observe", "q", "x".repeat(3000), "mem", "base64img", "screen");
        assertNotNull(textOnly);
        assertEquals("", textOnly.image());
        assertTrue(textOnly.screen().length() <= x.maxScreenChars());
        Ai.Request withImage = PerceptionRouter.toAiRequest(xAsk, "observe", "q", "screen", "mem", "base64img", "screen");
        assertNotNull(withImage);
        assertEquals("base64img", withImage.image());
        Ai.Request local = PerceptionRouter.toAiRequest(xNoConsent, "observe", "q", "screen", "mem", "base64img", "screen");
        assertEquals("", local.image());
        assertTrue(PerceptionRouter.promptHint(web).contains("domain=WEB_BROWSING"));
    }

    @Test public void stage11AudioAvailabilityGateAndPostProcessorSuppressDuplicatesWithoutWeightModels() {
        assertEquals(0.0, AcousticEventStateMachine.applyAudioGate(0.9, 0.49), 1e-9);
        assertEquals(0.8, AcousticEventStateMachine.applyAudioGate(0.8, 0.5), 1e-9);
        assertEquals(1.0, AcousticEventStateMachine.applyAudioGate(1.5, 1.0), 1e-9);
        assertEquals(0.0, AcousticEventStateMachine.applyAudioGate(-0.2, 1.0), 1e-9);
        assertEquals(0.0, AcousticEventStateMachine.applyAudioGate(Double.NaN, 1.0), 1e-9);
        assertEquals(0.25, AcousticEventStateMachine.combineWithVisual(0.5, 0.8, 0.0), 1e-9);
        assertEquals(0.65, AcousticEventStateMachine.combineWithVisual(0.5, 0.8, 1.0), 1e-9);
        assertEquals(0.0, Stage11AcousticGate.audioCue(0.8f, 0.2f), 1e-9);
        assertEquals(0.25, Stage11AcousticGate.fuse(0.5f, 0.8f, 0.0f), 1e-9);

        AcousticEventStateMachine sm = new AcousticEventStateMachine(new double[]{0.5, 0.6},
                new double[]{0.05, 0.1}, 10, 0.2, 0.3, 0.5);
        double[][] frames = {
                {0, 0}, {0.6, 0}, {0.7, 0}, {0.2, 0}, {0, 0}, {0, 0},
                {0.55, 0}, {0.6, 0}, {0.1, 0}, {0, 0}, {0, 0}, {0, 0},
                {0.7, 0.65}, {0.8, 0.7}, {0.0, 0.0}, {0, 0}, {0, 0}, {0, 0}, {0, 0}, {0, 0}
        };
        for (double[] f : frames) sm.acceptFrame(f);
        List<AcousticEventStateMachine.Event> events = sm.flush();
        assertFalse(events.isEmpty());
        boolean cls0 = false, cls1 = false, firstStart = false;
        for (var e : events) {
            if (e.cls == 0) { cls0 = true; assertTrue(e.peak >= 0.5); if (e.startMs == 100) firstStart = true; }
            if (e.cls == 1) { cls1 = true; assertTrue(e.peak >= 0.6); }
        }
        assertTrue("both classes decoded, first class-0 event starts at frame 1 (100 ms)", cls0 && cls1 && firstStart);

        Stage11AcousticGate gate = new Stage11AcousticGate();
        var first = gate.accept(1000, List.of(new AcousticEvents.Hit("拍手", 1000, 300, 0.8f)));
        assertEquals(1, first.size());
        var dup = gate.accept(1200, List.of(new AcousticEvents.Hit("拍手", 1200, 300, 0.8f)));
        assertTrue("same-category duplicate within 400 ms suppressed", dup.isEmpty());
        var repeated = gate.accept(1700, List.of(new AcousticEvents.Hit("拍手", 1700, 300, 0.8f)));
        assertEquals("repeated cue after merge gap survives", 1, repeated.size());
        assertTrue("weak hit rejected", gate.accept(3000, List.of(new AcousticEvents.Hit("拍手", 3000, 200, 0.15f))).isEmpty());
        assertEquals(2, gate.accepted());
        assertTrue(gate.suppressed() >= 1 && gate.rejected() >= 1);
        gate.reset();
        assertEquals(1, gate.accept(3100, List.of(new AcousticEvents.Hit("拍手", 3100, 300, 0.9f))).size());
    }

    @Test public void deepSeekBridgeKeepsStablePrefixRedactsPiiAndRoutesFastDeliberate() {
        SpontaneousSpeechGate.Outcome speakPrediction = new SpontaneousSpeechGate.Outcome(
                SpontaneousSpeechGate.Decision.SPEAK, new float[]{0f, 0f, 1f}, "speak_prediction_outcome",
                SpontaneousSpeechGate.EmbodiedHint.NONE, SpontaneousSpeechGate.Mode.DISTILLED, false);
        DeepSeekContextBridge.SceneContext ctx = new DeepSeekContextBridge.SceneContext("アニメ",
                "第3話 akira@example.com 090-1234-5678 4111 1111 1111 1111",
                "surprise", 0.8f, "prediction: ミナが戻る", List.of("記憶1", "記憶2", "記憶3"));
        DeepSeekContextBridge.RequestPlan deliberate = DeepSeekContextBridge.buildPlan(speakPrediction, ctx);
        assertTrue(deliberate.shouldCallDeepSeek());
        assertEquals(DeepSeekContextBridge.Route.DELIBERATE, deliberate.route());
        assertEquals(DeepSeekContextBridge.STABLE_SYSTEM_PREFIX, deliberate.systemPrompt());
        assertEquals(40000, deliberate.readTimeoutMs());
        assertFalse(deliberate.canonicalUserJson().contains("akira@example.com"));
        assertFalse(deliberate.canonicalUserJson().contains("090-1234-5678"));
        assertFalse("canonical=" + deliberate.canonicalUserJson(),
                deliberate.canonicalUserJson().contains("4111 1111 1111 1111"));
        assertTrue("card after phone still redacted by shared sanitizer",
                dev.engawa.policy.PrivacySanitizer.redact("電話 090-1234-5678 カード 4111 1111 1111 1111")
                        .contains("[REDACTED_CARD]"));
        assertTrue("unlabelled card right after phone is redacted",
                dev.engawa.policy.PrivacySanitizer.redact("電話 090-1234-5678 4111 1111 1111 1111")
                        .contains("[REDACTED_CARD]"));
        String cardThenYear = dev.engawa.policy.PrivacySanitizer.redact("remember 4111 1111 1111 1111 2026年");
        assertTrue(cardThenYear.contains("[REDACTED_CARD]"));
        assertTrue("year after a card is preserved", cardThenYear.contains("2026年"));
        assertFalse(cardThenYear.contains("4111"));
        assertFalse("only two memories are included", deliberate.canonicalUserJson().contains("記憶3"));
        assertTrue(deliberate.canonicalUserJson().startsWith("{"));
        assertTrue(deliberate.canonicalUserJson().contains("\"mode\":\"DELIBERATE\""));

        SpontaneousSpeechGate.Outcome speakFast = new SpontaneousSpeechGate.Outcome(
                SpontaneousSpeechGate.Decision.SPEAK, new float[]{0f, 0f, 1f}, "speak_salient_clear_window",
                SpontaneousSpeechGate.EmbodiedHint.NONE, SpontaneousSpeechGate.Mode.DISTILLED, false);
        DeepSeekContextBridge.RequestPlan fast = DeepSeekContextBridge.buildPlan(speakFast, ctx);
        assertEquals(DeepSeekContextBridge.Route.FAST, fast.route());
        assertEquals(20000, fast.readTimeoutMs());
        DeepSeekContextBridge.RequestPlan none = DeepSeekContextBridge.buildPlan(new SpontaneousSpeechGate.Outcome(
                SpontaneousSpeechGate.Decision.IGNORE, new float[]{1f, 0f, 0f}, "ignore_low_salience",
                SpontaneousSpeechGate.EmbodiedHint.NONE, SpontaneousSpeechGate.Mode.DISTILLED, false), ctx);
        assertFalse(none.shouldCallDeepSeek());
        assertEquals(DeepSeekContextBridge.Route.NONE, none.route());
        assertNull(PerceptionRouter.toAiRequest(PerceptionRouter.plan(null), "observe", "u", "s", "m", "i", "screen"));
        // Outbound payload builder keeps privacy boundary: screen/memory redacted when shared, omitted when not.
        try {
            String shared = ApiPayload.build("observe", "u", "電話 090-1234-5678", "カード 4111 1111 1111 1111", true, false);
            assertFalse(shared.contains("090-1234-5678"));
            assertFalse(shared.contains("4111 1111 1111 1111"));
            String unshared = ApiPayload.build("observe", "u", "画面秘密", "記憶秘密", false, false);
            assertFalse(unshared.contains("画面秘密"));
            assertFalse(unshared.contains("記憶秘密"));
        } catch (Exception e) { throw new AssertionError(e); }
    }
}

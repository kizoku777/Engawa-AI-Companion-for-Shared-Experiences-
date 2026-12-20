package dev.muse.plus;

import java.util.List;
import org.junit.Test;
import static org.junit.Assert.*;

/** Phase 16 Phase 5: screen/acoustic router (X/YouTube/web/reading/anime), Stage 11 gate, input contracts. */
public class Phase16PerceptionAcousticTest {
    private static final long NOW = 5_000_000L;

    @Test public void platformDetectionAndInputContractsCoverAllFiveDomains() {
        assertEquals(UnifiedPerceptionRouter.Platform.X, UnifiedPerceptionRouter.detectPlatform("com.twitter.android", "", "タイムライン"));
        assertEquals(UnifiedPerceptionRouter.Platform.YOUTUBE, UnifiedPerceptionRouter.detectPlatform("com.google.android.youtube", "動画", "動画"));
        assertEquals(UnifiedPerceptionRouter.Platform.WEB, UnifiedPerceptionRouter.detectPlatform("com.android.chrome", "", "記事"));
        assertEquals(UnifiedPerceptionRouter.Platform.READING_STUDY, UnifiedPerceptionRouter.detectPlatform("com.example.reader", "読書", "第3章"));
        assertEquals(UnifiedPerceptionRouter.Platform.READING_STUDY, UnifiedPerceptionRouter.detectPlatform("com.android.chrome", "勉強", "参考書"));
        assertEquals(UnifiedPerceptionRouter.Platform.ANIME, UnifiedPerceptionRouter.detectPlatform("com.crunchyroll", "動画", "アニメ"));
        assertTrue(UnifiedPerceptionRouter.contractFor(UnifiedPerceptionRouter.Platform.X).startsWith("social_web:"));
        assertTrue(UnifiedPerceptionRouter.contractFor(UnifiedPerceptionRouter.Platform.WEB).startsWith("social_web:"));
        assertEquals("anime:subtitle_contract_v1", UnifiedPerceptionRouter.contractFor(UnifiedPerceptionRouter.Platform.ANIME));
        assertEquals("youtube:caption_contract_v1", UnifiedPerceptionRouter.contractFor(UnifiedPerceptionRouter.Platform.YOUTUBE));
        assertEquals("study:page_contract_v1", UnifiedPerceptionRouter.contractFor(UnifiedPerceptionRouter.Platform.READING_STUDY));
    }

    @Test public void linesAreRoleClassifiedFilteredAndHandlesRedacted() {
        var router = new UnifiedPerceptionRouter();
        String text = """
                広告 今だけ半額
                ログイン
                おすすめ動画
                @secret_user が投稿
                灯台の秘密についての記事
                本文の段落がここに続いていて、詳しい説明が書かれている。
                コメント 12件
                00:12 灯台へ行こう
                太郎: それは危険だ
                """;
        var plan = router.plan(new UnifiedPerceptionRouter.Input(NOW)
                .app("com.android.chrome").activity("").title("記事").text(text)
                .observe(true).shareContext(true).tier(RuntimeBudget.Tier.FULL));
        assertEquals(UnifiedPerceptionRouter.Platform.WEB, plan.platform());
        assertTrue(plan.reasons().contains("social_web_contract_only"));
        assertFalse("ads filtered", plan.lines().stream().anyMatch(l -> l.contains("半額")));
        assertFalse("nav filtered", plan.lines().stream().anyMatch(l -> l.equals("ログイン")));
        assertFalse("comments filtered", plan.lines().stream().anyMatch(l -> l.startsWith("コメント")));
        assertTrue("handles are never stored raw", plan.lines().stream().anyMatch(l -> l.contains("[user]")));
        assertTrue(plan.lines().stream().noneMatch(l -> l.contains("@secret_user")));
        assertFalse(plan.lines().isEmpty());

        var anime = new UnifiedPerceptionRouter().plan(new UnifiedPerceptionRouter.Input(NOW + 10)
                .app("com.crunchyroll").activity("動画").title("アニメ 第2話")
                .text("00:12 灯台へ行こう\n太郎: それは危険だ\n第2話 灯台の秘密\n広告\n").image(true)
                .observe(true).shareContext(true).cloudVision(true).tier(RuntimeBudget.Tier.FULL));
        assertEquals(UnifiedPerceptionRouter.Platform.ANIME, anime.platform());
        assertTrue(anime.roles().contains(UnifiedPerceptionRouter.Role.SUBTITLE) || anime.roles().contains(UnifiedPerceptionRouter.Role.DIALOGUE));
        assertTrue(anime.roles().contains(UnifiedPerceptionRouter.Role.DIALOGUE));
        assertTrue(anime.reasons().contains("subtitle_platform"));
        assertTrue("multi-frame only as candidate under full tier + consent", anime.multiFrameAllowed());
        var read = new UnifiedPerceptionRouter().plan(new UnifiedPerceptionRouter.Input(NOW + 20)
                .app("com.example.reader").activity("読書").title("参考書").text("第3章 関数\n本文の説明\n")
                .observe(true).shareContext(true).tier(RuntimeBudget.Tier.LIGHT));
        assertTrue(read.reasons().contains("reading_study_focus"));
        assertFalse(read.multiFrameAllowed());
    }

    @Test public void nearDuplicateSuppressedAfterExtractionAndTierConsentGateCloud() {
        var router = new UnifiedPerceptionRouter();
        var in = new UnifiedPerceptionRouter.Input(NOW).app("com.google.android.youtube").activity("動画")
                .text("00:01 燈台の約束\n00:05 次の台詞\n").observe(true).shareContext(true)
                .cloudVision(true).tier(RuntimeBudget.Tier.FULL);
        var first = router.plan(in);
        assertFalse(first.duplicateSuppressed());
        assertTrue(first.cloudTextAllowed());
        assertTrue(first.cloudImageAllowed() || !in.hasImage);
        // Same content 2 s later -> duplicate suppression, no repeated capture/reaction.
        var second = router.plan(new UnifiedPerceptionRouter.Input(NOW + 2_000).app("com.google.android.youtube").activity("動画")
                .text("00:01 燈台の約束\n00:05 次の台詞\n").observe(true).shareContext(true)
                .cloudVision(true).tier(RuntimeBudget.Tier.FULL));
        assertTrue(second.duplicateSuppressed());
        assertTrue(second.lines().isEmpty());
        assertTrue(second.reasons().contains("no_repeat_capture"));
        // Different content is not duplicate.
        var third = router.plan(new UnifiedPerceptionRouter.Input(NOW + 3_000).app("com.google.android.youtube").activity("動画")
                .text("00:09 まったく別の場面\n00:12 別の台詞\n").observe(true).shareContext(true)
                .cloudVision(true).tier(RuntimeBudget.Tier.FULL));
        assertFalse(third.duplicateSuppressed());

        // Consent/tier hard gates for cloud image; cloud text needs observe + shareContext, not device/offline/SEVERE.
        var noConsent = new UnifiedPerceptionRouter().plan(new UnifiedPerceptionRouter.Input(NOW)
                .app("com.crunchyroll").activity("動画").text("台詞").image(true)
                .observe(true).shareContext(false).cloudVision(true));
        assertFalse(noConsent.cloudTextAllowed());
        assertFalse(noConsent.cloudImageAllowed());
        var severe = new UnifiedPerceptionRouter().plan(new UnifiedPerceptionRouter.Input(NOW)
                .app("com.crunchyroll").activity("動画").text("台詞").image(true)
                .observe(true).shareContext(true).cloudVision(true).tier(RuntimeBudget.Tier.SEVERE));
        assertFalse(severe.cloudTextAllowed());
        assertTrue(severe.reasons().contains("tier_severe"));
        var device = new UnifiedPerceptionRouter().plan(new UnifiedPerceptionRouter.Input(NOW)
                .app("com.crunchyroll").activity("動画").text("台詞").deviceOnly(true).observe(true).shareContext(true));
        assertFalse(device.cloudTextAllowed());
    }

    @Test public void audioUnavailableForcesZeroContributionAndAudioAloneNeverReacts() {
        var router = new UnifiedPerceptionRouter();
        var noAudio = router.plan(new UnifiedPerceptionRouter.Input(NOW).app("com.crunchyroll").activity("動画")
                .text("台詞").audio(false, true, true));
        assertFalse(noAudio.audioAvailable());
        assertFalse(noAudio.audioCandidateOnly());
        assertFalse(noAudio.speechReactionAllowed());
        assertFalse(noAudio.asrGateOpen());
        assertTrue(noAudio.reasons().contains("audio_unavailable"));
        var withAudio = router.plan(new UnifiedPerceptionRouter.Input(NOW + 1).app("com.crunchyroll").activity("動画")
                .text("台詞").audio(true, true, true));
        assertTrue(withAudio.audioAvailable());
        assertTrue(withAudio.audioCandidateOnly());
        assertFalse(withAudio.speechReactionAllowed());
    }

    @Test public void stage11AcousticGateHysteresisRefractoryAsrAndFrameStateMachine() {
        var gate = new Stage11AcousticGate();
        var strong = new AcousticEvents.Hit("笑い声", NOW, 600, 0.8f);
        assertEquals(1, gate.accept(NOW, List.of(strong)).size());
        // Refractory period suppresses repeated same-category reaction.
        assertEquals(0, gate.accept(NOW + 500, List.of(new AcousticEvents.Hit("笑い声", NOW + 500, 600, 0.8f))).size());
        // Weak detection is candidate-only / rejected.
        assertEquals(0, gate.accept(NOW + 1_000, List.of(new AcousticEvents.Hit("歓声", NOW + 1_000, 600, 0.3f))).size());
        // After refractory window an event is accepted again.
        assertTrue(!gate.accept(NOW + 5_000, List.of(new AcousticEvents.Hit("笑い声", NOW + 5_000, 600, 0.8f))).isEmpty());
        // Audio unavailable clears state and emits nothing.
        gate.audioAvailable(false);
        assertTrue(gate.accept(NOW + 10_000, List.of(new AcousticEvents.Hit("笑い声", NOW + 10_000, 600, 0.9f))).isEmpty());
        assertFalse("audio alone never triggers speech/body", gate.speechReactionAllowed());
        assertTrue(gate.candidateOnly());
        assertTrue(gate.summaryJson().contains("\"speechReactionAllowed\":false"));

        // ASR gate: requires audio, VAD speech, and >= 0.6 s gap since last speech activity.
        assertFalse(Stage11AcousticGate.asrAllowed(false, true, NOW, NOW + 700));
        assertFalse(Stage11AcousticGate.asrAllowed(true, false, NOW, NOW + 700));
        assertFalse(Stage11AcousticGate.asrAllowed(true, true, NOW, NOW + 599));
        assertTrue(Stage11AcousticGate.asrAllowed(true, true, NOW, NOW + 600));
        var g2 = new Stage11AcousticGate();
        g2.audioAvailable(true);
        g2.vadFrame(NOW, true);
        assertFalse(g2.asrGateOpen(NOW + 300));
        assertTrue(g2.asrGateOpen(NOW + 900));
        assertEquals("off", g2.asrMode(RuntimeBudget.Tier.SEVERE));
        assertEquals("priority", g2.asrMode(RuntimeBudget.Tier.MODERATE));

        // Frame-level state machine: hysteresis + min duration + merge gap.
        var sm = new AcousticEventStateMachine(new double[]{0.5}, new double[]{0.2}, 10.0, 0.2, 0.4, 0.5);
        for (double v : new double[]{0.6, 0.6, 0.6, 0.1, 0.6, 0.6, 0.1}) sm.acceptFrame(new double[]{v});
        var events = sm.flush();
        assertEquals(1, events.size());
        assertEquals(0, events.get(0).cls);
        assertTrue(events.get(0).peak >= 0.6);
        assertTrue(events.get(0).endMs >= events.get(0).startMs + 200);
        // Short blip below min duration yields no event.
        var sm2 = new AcousticEventStateMachine(new double[]{0.5}, new double[]{0.2}, 10.0, 0.3, 0.4, 0.5);
        sm2.acceptFrame(new double[]{0.9});
        sm2.acceptFrame(new double[]{0.1});
        assertTrue(sm2.flush().isEmpty());
    }
}

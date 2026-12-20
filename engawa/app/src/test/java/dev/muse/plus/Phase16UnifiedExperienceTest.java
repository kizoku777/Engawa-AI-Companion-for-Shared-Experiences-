package dev.muse.plus;

import dev.engawa.policy.HybridSpontaneousSpeechPolicy;
import org.junit.Test;
import static org.junit.Assert.*;

/** Phase 16 Phase 9/10: single entry orchestrator contract, activation/fallback/deletion eligibility. */
public class Phase16UnifiedExperienceTest {
    private static final long NOW = 1_000_000L;

    private static Phase16TestSupport.F payoff() {
        return Phase16TestSupport.f().visual(0.9f).scene(0.8f).occ(0.8f, 0.7f, 0.6f)
                .expectation(0.3f).payoff(1f).video(1f).recency(0.2f).load(0.1f).embodied(1f).budget(0.8f).tense(0.1f);
    }

    private static SpontaneousEmbodiedRouter.Input embodied(Phase16TestSupport.F f, CompanionPolicy.Gate legacy, String activity) {
        return SpontaneousEmbodiedRouter.Input.of(NOW, f.build(), legacy, activity);
    }

    private static UnifiedPerceptionRouter.Input perception(String text) {
        return new UnifiedPerceptionRouter.Input(NOW).app("com.google.android.youtube").activity("動画")
                .title("動画").text(text).observe(true).shareContext(true).cloudVision(true).tier(RuntimeBudget.Tier.FULL);
    }

    private static UnifiedHumorPolicy.Input humorJump() {
        return new UnifiedHumorPolicy.Input(NOW)
                .scene("ゲームで「今度こそ慎重に行く」と言った直後に全滅した。")
                .observation("全滅した").userUtterance("今度こそ慎重に行く").activity("game")
                .signals(new UnifiedHumorPolicy.Signals().receptivity(0.75f).boredom(0.1f));
    }

    private static UnifiedEscalationRouter.Input escalation(boolean imageConsent) {
        return new UnifiedEscalationRouter.Input(NOW).importance(0.65).ambiguity(0.7).budgetRemainingFraction(0.8)
                .tier(RuntimeBudget.Tier.FULL).platform("YOUTUBE").screenText("台詞テキスト")
                .requestText("今の場面は？").consented(true).shareContext(true)
                .image(true, imageConsent, imageConsent, false);
    }

    @Test public void safeJokePathIsLocalAndFullyTraced() {
        var c = new UnifiedExperienceController();
        var legacy = Phase16TestSupport.gate(true, CompanionPolicy.Action.NONE);
        var in = new UnifiedExperienceController.StepInput(NOW).perception(perception("00:12 今日も平和だね"))
                .embodied(embodied(payoff(), legacy, "動画")).humor(humorJump()).escalation(escalation(true));
        var d = c.step(in);
        assertTrue(d.speaks());
        assertEquals("joke", d.classification());
        assertEquals("joke", d.actionType());
        assertFalse(d.text().isBlank());
        assertFalse("local humor candidate must not add an API call", d.apiCall());
        assertEquals(UnifiedEscalationRouter.Level.IMAGE_TEXT, d.escalation().level());
        assertTrue(d.trace().stream().anyMatch(s -> s.startsWith("activation:unifiedExperience=true")));
        assertTrue(d.trace().stream().anyMatch(s -> s.startsWith("perception:platform=YOUTUBE")));
        assertTrue(d.trace().stream().anyMatch(s -> s.startsWith("embodied:mode=UNIFIED:contract=SPEAK")));
        assertTrue(d.trace().stream().anyMatch(s -> s.startsWith("humor:decision=joke")));
        assertTrue(d.trace().stream().anyMatch(s -> s.startsWith("escalation:level=IMAGE_TEXT")));
        assertTrue(d.trace().stream().anyMatch(s -> s.startsWith("output:SPEAK:classification=joke")));
        assertEquals("none_generated", d.deletionEligibility());
        assertEquals("unifiedExperience=true && phase16EmbodiedRouter=true", d.activationCondition());
        assertTrue(d.fallback().contains("legacy"));
        assertEquals("SPEAK", UnifiedExperienceController.describe(d).split("\"")[3]);
    }

    @Test public void reflectionSelectedFirstIsLocalAndCarriesSourceDeletionEligibility() {
        var p = new Phase16TestSupport.MemoryPersistence();
        OccAppraisal occ = new OccAppraisal();
        occ.appraise(new OccAppraisal.Input().actual(0.7).expected(0.0), NOW);
        var out = ReflectionIntegration.reflect(p, new ReflectionIntegration.Input(NOW, "灯台は内側から開いた")
                .kind("inference").forEvidence("ev1").sources("entry:1").target("結論:灯台").markSpoken(true),
                null, null, null, occ, null, new ReflectionTiming());
        assertNotNull(out);
        var c = new UnifiedExperienceController();
        var legacy = Phase16TestSupport.gate(true, CompanionPolicy.Action.NONE);
        var d = c.step(new UnifiedExperienceController.StepInput(NOW).perception(perception("記事の本文"))
                .embodied(embodied(payoff(), legacy, "動画")).reflection(out).reflectionFirst(true)
                .escalation(escalation(false)).humor(humorJump()));
        assertTrue(d.speaks());
        assertEquals("reflection", d.classification());
        assertTrue(d.text().contains("灯台は内側から開いた"));
        assertFalse(d.apiCall());
        assertTrue(d.deletionEligibility().contains("entry:1"));
        assertEquals("reflection", d.actionType());
    }

    @Test public void apiEscalationOnlyWhenNoLocalTextAndAllowed() {
        var c = new UnifiedExperienceController();
        var legacy = Phase16TestSupport.gate(true, CompanionPolicy.Action.NONE);
        // Flags: perception + escalation on, humor off; no reflection text -> SPEAK requires API.
        var d = c.step(new UnifiedExperienceController.StepInput(NOW).perception(perception("00:05 シーン"))
                .embodied(embodied(payoff(), legacy, "動画")).flags(true, false, true)
                .escalation(escalation(true)));
        assertTrue(d.speaks());
        assertTrue(d.apiCall());
        assertTrue(d.text().isEmpty());
        assertEquals(UnifiedEscalationRouter.Level.IMAGE_TEXT, d.escalation().level());
        // Without consent the escalation plan is NO_SEND -> no local text and no API -> IGNORE.
        var blocked = c.step(new UnifiedExperienceController.StepInput(NOW + 10).perception(perception("00:05 シーン"))
                .embodied(embodied(payoff(), legacy, "動画")).flags(true, false, true)
                .escalation(new UnifiedEscalationRouter.Input(NOW + 10).importance(0.7).consented(false)));
        assertTrue(blocked.ignored());
        assertEquals("silence", blocked.classification());
        assertFalse(blocked.apiCall());
    }

    @Test public void interruptTenseStopDeleteAndDuplicateScreenAreSuppressed() {
        var legacy = Phase16TestSupport.gate(true, CompanionPolicy.Action.NONE);
        var speaking = new UnifiedExperienceController().step(new UnifiedExperienceController.StepInput(NOW)
                .perception(perception("00:03 台詞")).embodied(embodied(payoff().userSpeaking(1f), legacy, "動画"))
                .humor(humorJump().userSpeaking(true)).escalation(escalation(true)));
        assertNotEquals(SpontaneousEmbodiedRouter.Contract.SPEAK, speaking.output());
        assertFalse(speaking.apiCall());
        assertFalse(speaking.classification().equals("joke"));

        var tense = new UnifiedExperienceController().step(new UnifiedExperienceController.StepInput(NOW + 1)
                .perception(perception("00:04 緊張の場面")).embodied(embodied(payoff().payoff(0f).tense(0.9f), legacy, "動画"))
                .humor(humorJump().signals(new UnifiedHumorPolicy.Signals().seriousness(0.9f).tense(0.9f)))
                .escalation(escalation(true)));
        assertNotEquals(SpontaneousEmbodiedRouter.Contract.SPEAK, tense.output());

        var stopped = new UnifiedExperienceController().step(new UnifiedExperienceController.StepInput(NOW + 2)
                .perception(perception("00:05 台詞")).embodied(embodied(payoff(), legacy, "動画").stop(true))
                .humor(humorJump()).escalation(escalation(true)));
        assertTrue(stopped.ignored());
        assertFalse(stopped.apiCall());

        var deleted = new UnifiedExperienceController().step(new UnifiedExperienceController.StepInput(NOW + 3)
                .perception(perception("00:06 台詞")).embodied(embodied(payoff(), legacy, "動画").deletionPending(true))
                .humor(humorJump()).escalation(escalation(true)));
        assertTrue(deleted.ignored());
        // Humor-level stop/deletion alone is also absolute: no SPEAK, no silent body.
        var humorStop = new UnifiedExperienceController().step(new UnifiedExperienceController.StepInput(NOW + 4)
                .perception(perception("00:07 台詞")).embodied(embodied(payoff(), legacy, "動画"))
                .humor(humorJump().stop(true)).escalation(escalation(true)));
        assertTrue(humorStop.ignored());
        assertEquals("silence", humorStop.classification());
        assertFalse(humorStop.embodiedOnly());

        // Duplicate near-identical screen lines suppress a would-be SPEAK observation.
        var c = new UnifiedExperienceController();
        var first = c.step(new UnifiedExperienceController.StepInput(NOW).perception(perception("00:12 同じ台詞です"))
                .embodied(embodied(payoff(), legacy, "動画")).humor(humorJump()).escalation(escalation(true)));
        assertTrue(first.speaks());
        var dup = c.step(new UnifiedExperienceController.StepInput(NOW + 2_000).perception(perception("00:12 同じ台詞です"))
                .embodied(embodied(payoff(), legacy, "動画")).humor(humorJump()).escalation(escalation(true)));
        assertTrue(dup.ignored());
        assertEquals("silence", dup.classification());
        assertEquals("duplicate_suppressed", dup.actionType());
        assertEquals("duplicate_screen", dup.reason());
    }

    @Test public void silentEmbodiedPathAndDisplayConfirmation() {
        var f = Phase16TestSupport.f().visual(0.88f).scene(0.6f).audio(1f, 0.85f, 0.65f)
                .occ(0.85f, 0.92f, 0.8f).expectation(0.45f).tense(0.92f)
                .video(1f).recency(0.9f).load(0.1f).embodied(1f).budget(0.9f);
        assertEquals(dev.engawa.policy.SpontaneousSpeechGate.Decision.SILENT_EMBODIED,
                HybridSpontaneousSpeechPolicy.infer(f.build()).decision());
        var legacy = Phase16TestSupport.gate(false, CompanionPolicy.Action.EXPRESSION);
        var c = new UnifiedExperienceController();
        var d = c.step(new UnifiedExperienceController.StepInput(NOW).perception(perception("台詞"))
                .embodied(embodied(f, legacy, "動画")).flags(true, false, true).escalation(escalation(false)));
        assertTrue(d.embodiedOnly());
        assertEquals("nonverbal", d.classification());
        assertTrue(EmbodiedBody.known(d.bodyClip()));
        assertFalse(d.apiCall());
        c.confirmDisplayed(d);
        // Same evidence bucket is now committed; a replay is suppressed.
        var replay = c.step(new UnifiedExperienceController.StepInput(NOW + 1).perception(perception("別の台詞"))
                .embodied(embodied(f, legacy, "動画")).flags(true, false, true).escalation(escalation(false)));
        assertTrue(replay.ignored());
        assertEquals("duplicate_evidence_gate", replay.reason());
    }

    @Test public void failClosedNullInputAndFlagsDefaultOff() {
        var c = new UnifiedExperienceController();
        var d = c.step(null);
        assertTrue(d.ignored());
        assertEquals("silence", d.classification());
        assertEquals("null_input", d.reason());
        assertTrue(d.trace().contains("fallback:silence"));
        var empty = c.step(new UnifiedExperienceController.StepInput(NOW));
        assertTrue(empty.ignored());
        assertEquals("no_embodied_input", empty.reason());
        assertFalse(Phase16Flags.active(false, true));
        assertTrue(Phase16Flags.active(true, true));
        assertFalse(Phase16Flags.active(true, false));
        assertFalse(Phase16Flags.enabled(null, Phase16Flags.EXPERIENCE));
        assertFalse("release builds cannot enable integration", Phase16Flags.set(null, Phase16Flags.EXPERIENCE, true));
        assertEquals(SpontaneousEmbodiedRouter.Mode.LEGACY, SpontaneousEmbodiedRouter.resolveMode("unified", false));
    }
}

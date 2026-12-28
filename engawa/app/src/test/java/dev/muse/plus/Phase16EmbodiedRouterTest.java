package dev.muse.plus;

import dev.engawa.policy.HybridSpontaneousSpeechPolicy;
import dev.engawa.policy.SpontaneousSpeechGate;
import org.junit.Test;
import static org.junit.Assert.*;

/** Phase 16 Phase 4: unified spontaneous/embodied router, legacy preserved, SHADOW comparison counters. */
public class Phase16EmbodiedRouterTest {
    private static final long NOW = 1_000_000L;

    private static Phase16TestSupport.F payoffFeatures() {
        return Phase16TestSupport.f().visual(0.9f).scene(0.8f)
                .occ(0.8f, 0.7f, 0.6f).expectation(0.3f).payoff(1f)
                .video(1f).recency(0.2f).load(0.1f).embodied(1f).budget(0.8f).tense(0.1f);
    }

    private static Phase16TestSupport.F silentFeatures() {
        // Fixed TENSE contract vector: base gate = SILENT_EMBODIED (ATTENTIVE_TENSE), no narrative cue.
        return Phase16TestSupport.f().visual(0.88f).scene(0.6f).audio(1f, 0.85f, 0.65f)
                .occ(0.85f, 0.92f, 0.8f).expectation(0.45f).tense(0.92f)
                .video(1f).recency(0.9f).load(0.1f).embodied(1f).budget(0.9f);
    }

    private static SpontaneousEmbodiedRouter.Input input(long now, Phase16TestSupport.F f,
                                                         CompanionPolicy.Gate legacy, String activity) {
        return SpontaneousEmbodiedRouter.Input.of(now, f.build(), legacy, activity);
    }

    @Test public void legacyIsUntouchedDefaultAndShadowOnlyCompares() {
        var router = new SpontaneousEmbodiedRouter();
        var legacy = Phase16TestSupport.gate(true, CompanionPolicy.Action.NONE);
        var in = input(NOW, payoffFeatures(), legacy, "動画");
        var out = router.route(in, SpontaneousEmbodiedRouter.Mode.LEGACY);
        assertEquals(SpontaneousEmbodiedRouter.Contract.SPEAK, out.contract());
        assertEquals(SpontaneousSpeechGate.Decision.SPEAK, out.decision());
        assertFalse(out.shadowCompared());
        assertEquals(0, router.shadowCalls());
        assertEquals(0, router.unifiedCalls());

        // SHADOW returns legacy decision without mutating scheduler/evidence; counters compare.
        var shadow = router.route(in, SpontaneousEmbodiedRouter.Mode.SHADOW);
        assertEquals(SpontaneousEmbodiedRouter.Contract.SPEAK, shadow.contract());
        assertTrue(shadow.shadowCompared());
        assertEquals(1, router.shadowCalls());
        assertEquals(1, router.shadowAgree());
        assertEquals(0, router.unifiedCalls());

        // Legacy consult + user speaking is counted as an avoided API call/interruption in SHADOW only.
        var speaking = input(NOW + 10, payoffFeatures().userSpeaking(1f), legacy, "動画");
        var shadow2 = router.route(speaking, SpontaneousEmbodiedRouter.Mode.SHADOW);
        assertEquals("legacy result is preserved in SHADOW", SpontaneousEmbodiedRouter.Contract.SPEAK, shadow2.contract());
        assertEquals(1, router.shadowAvoidedApi());
        assertEquals(1, router.shadowInterruptions());
        assertTrue(shadow2.guards().contains("user_speaking") || shadow2.guards().contains("guard_speak_blocked")
                || shadow2.guards().contains("user_speaking"));

        // Legacy IGNORE while unified would speak = missed opportunity only in SHADOW counter.
        var idle = Phase16TestSupport.gate(false, CompanionPolicy.Action.NONE);
        var before = router.shadowMissedOpportunity();
        router.route(input(NOW + 20, payoffFeatures(), idle, "動画"), SpontaneousEmbodiedRouter.Mode.SHADOW);
        assertEquals(before + 1, router.shadowMissedOpportunity());
        assertTrue(router.summary().contains("\"shadowMissedOpportunity\""));
    }

    @Test public void unifiedSingleContractAndHardGuards() {
        var router = new SpontaneousEmbodiedRouter();
        var legacy = Phase16TestSupport.gate(true, CompanionPolicy.Action.NONE);
        var speak = router.route(input(NOW, payoffFeatures(), legacy, "動画"), SpontaneousEmbodiedRouter.Mode.UNIFIED);
        assertEquals(SpontaneousEmbodiedRouter.Contract.SPEAK, speak.contract());
        assertTrue(speak.speaks());
        assertEquals("SPEAK", speak.contract().name());

        // Interruption: never SPEAK while user is speaking.
        var interrupting = router.route(input(NOW + 100, payoffFeatures().userSpeaking(1f), legacy, "動画"),
                SpontaneousEmbodiedRouter.Mode.UNIFIED);
        assertNotEquals(SpontaneousEmbodiedRouter.Contract.SPEAK, interrupting.contract());

        // Tense scene without narrative payoff: never SPEAK.
        var tense = router.route(input(NOW + 200, payoffFeatures().payoff(0f).tense(0.9f), legacy, "動画"),
                SpontaneousEmbodiedRouter.Mode.UNIFIED);
        assertNotEquals(SpontaneousEmbodiedRouter.Contract.SPEAK, tense.contract());

        // Budget guard.
        var budget = router.route(input(NOW + 300, payoffFeatures().budget(0.05f), legacy, "動画"),
                SpontaneousEmbodiedRouter.Mode.UNIFIED);
        assertNotEquals(SpontaneousEmbodiedRouter.Contract.SPEAK, budget.contract());

        // Duplicate evidence never fires speech or body.
        var dup = router.route(input(NOW + 400, payoffFeatures().duplicate(1f), legacy, "動画"),
                SpontaneousEmbodiedRouter.Mode.UNIFIED);
        assertEquals(SpontaneousEmbodiedRouter.Contract.IGNORE, dup.contract());
        assertEquals("guard_duplicate_evidence", dup.reason());
        assertTrue(dup.guards().contains("duplicate_evidence"));

        // Stop / consent withdrawal / deletion pending / busy all fail closed to IGNORE.
        for (var blocked : new SpontaneousEmbodiedRouter.Input[]{
                input(NOW + 500, payoffFeatures(), legacy, "動画").stop(true),
                input(NOW + 500, payoffFeatures(), legacy, "動画").consent(false),
                input(NOW + 500, payoffFeatures(), legacy, "動画").deletionPending(true),
                input(NOW + 500, payoffFeatures(), legacy, "動画").busy(true, false, false)}) {
            var r = router.route(blocked, SpontaneousEmbodiedRouter.Mode.UNIFIED);
            assertEquals(SpontaneousEmbodiedRouter.Contract.IGNORE, r.contract());
            assertEquals("stopped_or_consent".equals(r.reason()) || "busy".equals(r.reason()), true);
        }
    }

    @Test public void silentEmbodiedSchedulesExistingClipWithCooldownAndEvidenceGate() {
        var router = new SpontaneousEmbodiedRouter();
        var legacy = Phase16TestSupport.gate(false, CompanionPolicy.Action.EXPRESSION);
        var f = silentFeatures();
        assertEquals("fixture should classify as silent embodied", SpontaneousSpeechGate.Decision.SILENT_EMBODIED,
                HybridSpontaneousSpeechPolicy.infer(f.build()).decision());
        var first = router.route(input(NOW, f, legacy, "動画"), SpontaneousEmbodiedRouter.Mode.UNIFIED);
        assertEquals(SpontaneousEmbodiedRouter.Contract.SILENT_EMBODIED, first.contract());
        assertTrue(EmbodiedBody.known(first.clip()));
        assertFalse(first.evidenceKey().isEmpty());
        assertFalse(first.speaks());

        // Duplicate within same evidence bucket is suppressed before scheduling.
        var same = router.route(input(NOW + 10, f, legacy, "動画"), SpontaneousEmbodiedRouter.Mode.UNIFIED);
        assertEquals(SpontaneousEmbodiedRouter.Contract.IGNORE, same.contract());
        assertEquals("duplicate_evidence_gate", same.reason());

        // Next 4 s bucket still within the 5 s video activity cooldown -> no clip over-firing.
        var cooled = router.route(input(NOW + 4_000, f, legacy, "動画"), SpontaneousEmbodiedRouter.Mode.UNIFIED);
        assertEquals(SpontaneousEmbodiedRouter.Contract.IGNORE, cooled.contract());
        assertEquals("embodied_cooldown_or_unmapped", cooled.reason());

        // Confirm display commits the evidence id in BodyEvidenceGate.
        var gate = new BodyEvidenceGate();
        var router2 = new SpontaneousEmbodiedRouter(new EmbodiedReactionScheduler(), gate);
        var accepted = router2.route(input(NOW, f, legacy, "動画"), SpontaneousEmbodiedRouter.Mode.UNIFIED);
        assertEquals(SpontaneousEmbodiedRouter.Contract.SILENT_EMBODIED, accepted.contract());
        assertFalse(gate.acceptedContains(NOW + 1, accepted.evidenceKey()));
        router2.confirmDisplayed(accepted);
        assertTrue(gate.acceptedContains(NOW + 1, accepted.evidenceKey()));
        // After confirm, next bucket schedules a different compatible existing clip.
        var later = router2.route(input(NOW + 5_000, f, legacy, "動画"), SpontaneousEmbodiedRouter.Mode.UNIFIED);
        assertEquals(SpontaneousEmbodiedRouter.Contract.SILENT_EMBODIED, later.contract());
        assertTrue(EmbodiedBody.known(later.clip()));
        assertNotEquals(first.evidenceKey(), later.evidenceKey());
    }

    @Test public void modeResolutionAndReset() {
        assertEquals(SpontaneousEmbodiedRouter.Mode.UNIFIED, SpontaneousEmbodiedRouter.resolveMode("unified", false));
        assertEquals(SpontaneousEmbodiedRouter.Mode.LEGACY, SpontaneousEmbodiedRouter.resolveMode("distilled", true));
        assertEquals(SpontaneousEmbodiedRouter.Mode.SHADOW, SpontaneousEmbodiedRouter.resolveMode("shadow", true));
        assertEquals(SpontaneousEmbodiedRouter.Mode.UNIFIED, SpontaneousEmbodiedRouter.resolveMode("unified", true));
        assertEquals(SpontaneousEmbodiedRouter.Contract.SPEAK,
                SpontaneousEmbodiedRouter.contractOf(SpontaneousSpeechGate.Decision.SPEAK));
        assertEquals(SpontaneousSpeechGate.Decision.IGNORE,
                SpontaneousEmbodiedRouter.decisionOf(SpontaneousEmbodiedRouter.Contract.IGNORE));
        var router = new SpontaneousEmbodiedRouter();
        router.route(input(NOW, payoffFeatures(), Phase16TestSupport.gate(true, CompanionPolicy.Action.NONE), "動画"),
                SpontaneousEmbodiedRouter.Mode.UNIFIED);
        assertEquals(1, router.unifiedCalls());
        router.resetCounters();
        router.reset();
        assertEquals(0, router.unifiedCalls());
    }
}

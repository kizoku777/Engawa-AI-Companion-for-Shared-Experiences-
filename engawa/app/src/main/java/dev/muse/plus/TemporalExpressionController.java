package dev.muse.plus;

/**
 * Pure-Java Phase D temporal expression controller for PSD standing art:
 * - Reuses existing {@link BodyEvidenceGate} (30s TTL / 64 cap) to prevent duplicate reactions.
 * - Handles topic-switch reset so stale reactions never linger into a new topic.
 * - Applies soft landing (surprise/shock -> relief lands on sleepy_calm).
 * - Applies anti-repetition fatigue step-down when a peak preset repeats >= 3 consecutive turns.
 * - Computes two-phase guarded onset lag & hold durations without altering PsdTachieDrawable curves.
 */
final class TemporalExpressionController {
    static final int REPEAT_FATIGUE_COUNT = 3;

    private final BodyEvidenceGate evidenceGate;
    private String lastPreset = "normal_close";
    private int repeatCount;

    TemporalExpressionController() {
        this(new BodyEvidenceGate());
    }

    TemporalExpressionController(BodyEvidenceGate evidenceGate) {
        this.evidenceGate = evidenceGate == null ? new BodyEvidenceGate() : evidenceGate;
    }

    synchronized void reset() {
        evidenceGate.reset();
        lastPreset = "normal_close";
        repeatCount = 0;
    }

    synchronized PsdEmotionExpressionAdapter.Decision apply(
            long nowMs,
            PsdEmotionExpressionAdapter.Context ctx,
            String candidatePreset,
            String role,
            boolean abstained,
            String baseReason,
            PsdEmotionExpressionAdapter.MotionResolver motionResolver) {

        String prevPreset = (ctx.prevPreset != null && !ctx.prevPreset.isEmpty()) ? ctx.prevPreset : lastPreset;
        int prevRepeats = Math.max(ctx.prevRepeatCount, repeatCount);

        // 1. Duplicate evidence gate (30s TTL)
        boolean dupFlag = ctx.duplicateEvidence;
        if (!dupFlag && ctx.evidenceId != null && !ctx.evidenceId.isEmpty()) {
            if (evidenceGate.contains(nowMs, ctx.evidenceId)) {
                dupFlag = true;
            }
        }
        if (dupFlag) {
            return new PsdEmotionExpressionAdapter.Decision(
                    prevPreset, motionResolver.motionOf(prevPreset),
                    "dedup_suppressed", "gate:duplicate_evidence_suppressed",
                    true, true, 0, 0);
        }

        String preset = candidatePreset;
        String reason = baseReason;

        // 2. Topic switch resets repetition & afterglow carry-over
        if (ctx.topicChanged) {
            prevRepeats = 0;
            repeatCount = 0;
        }

        // 3. Soft landing from surprise/shock into relief
        if (("shock_scream".equals(prevPreset) || "surprise".equals(prevPreset))
                && "relief".equals(ctx.occDominant)) {
            preset = "sleepy_calm";
            reason = reason + "+soft_landing";
        }

        // 4. Anti-repetition fatigue step-down (keeps empathy intact)
        if (prevRepeats >= REPEAT_FATIGUE_COUNT && isPeakPreset(preset)) {
            preset = ("big_smile".equals(preset) || "wink_giggle".equals(preset))
                    ? "smile_small" : "normal_open";
            reason = reason + "+anti_repeat";
        }

        // 5. Commit evidence acceptance
        if (ctx.evidenceId != null && !ctx.evidenceId.isEmpty()) {
            evidenceGate.markAttempt(nowMs, ctx.evidenceId);
            evidenceGate.commit(nowMs, ctx.evidenceId);
        }

        // 6. Track repetition streak
        if (preset.equals(lastPreset)) {
            repeatCount++;
        } else {
            lastPreset = preset;
            repeatCount = 1;
        }

        // 7. Two-phase guarded onset lag & hold duration
        int lagMs;
        int holdMs;
        String phase;
        if (abstained) {
            lagMs = 60;
            holdMs = 1200;
            phase = "two_phase_abstain";
        } else if (ctx.topicChanged) {
            lagMs = 120;
            holdMs = 1800;
            phase = "topic_reset_verified";
            reason = reason + "+topic_reset";
        } else if (ctx.utterance == null || ctx.utterance.isEmpty()) {
            lagMs = 80;
            holdMs = 1500;
            phase = "silent_presence";
        } else {
            lagMs = ("joy_peak".equals(role) || "shock_peak".equals(role) || "surprise_mild".equals(role))
                    ? 90 : 180;
            holdMs = ctx.continuityAfterglow >= 0.18 ? 2100 : 1600;
            phase = "two_phase_verified";
        }

        return new PsdEmotionExpressionAdapter.Decision(
                preset, motionResolver.motionOf(preset),
                phase, reason, true, abstained, lagMs, holdMs);
    }

    private static boolean isPeakPreset(String p) {
        return "big_smile".equals(p) || "wink_giggle".equals(p)
                || "shock_scream".equals(p) || "angry_shout".equals(p);
    }
}

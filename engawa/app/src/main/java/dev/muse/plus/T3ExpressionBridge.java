package dev.muse.plus;

import java.util.List;

/**
 * Stable, minimal integration interface between T3 Code (GPU dialogue/emotion outputs)
 * and Engawa's PSD standing-art expression control pipeline.
 *
 * <p>Design invariants:</p>
 * <ul>
 *   <li>Zero coupling to {@link MuseOverlay} or {@link PsdTachieDrawable} internals.</li>
 *   <li>Zero extra paid API calls; zero bundled/embedded character artwork.</li>
 *   <li>Synchronizes {@code presetKey}, {@code motionHint}, and {@code bubbleEmotion} from one call.</li>
 *   <li>Thread-safe facade; null/invalid inputs fail closed to neutral idle.</li>
 * </ul>
 */
public final class T3ExpressionBridge {
    /** Immutable input packet from T3 Code dialogue/emotion/cognition pipelines. */
    public record SignalPacket(
            long nowMs,
            String activity,
            String userUtterance,
            String aiUtterance,
            String occDominant,
            double occIntensity,
            String occSecondary,
            double occSecondaryIntensity,
            double moodValence,
            double moodArousal,
            double moodEnergy,
            double moodSleepiness,
            double continuityAfterglow,
            boolean userDistress,
            String humorMode,
            boolean humorSerious,
            double confidence,
            boolean contested,
            boolean topicChanged,
            double sharedHistoryValence,
            double familiarity,
            double personaExpressiveness,
            String embodiedActiveClip,
            String evidenceId,
            boolean duplicateEvidence
    ) {
        public static SignalPacket minimal(long nowMs, String activity, String aiUtterance,
                                           String occDominant, double occIntensity) {
            return new SignalPacket(
                    nowMs, activity, "", aiUtterance,
                    occDominant, occIntensity, "", 0.0,
                    0.0, 0.25, 0.6, 0.2, 0.0,
                    false, "none", false,
                    0.9, false, false,
                    0.0, 0.5, 1.0,
                    "", "", false
            );
        }
    }

    /** Immutable synchronized output consumed by PSD立ち絵描画 and speech bubble styling. */
    public record ExpressionOutput(
            String presetKey,
            String motionHint,
            String phase,
            String reason,
            List<String> contributors,
            boolean abstained,
            int lagMs,
            int holdMs,
            SpeechBubbleStyle.Emotion bubbleEmotion
    ) {}

    private final PsdEmotionExpressionAdapter adapter;

    public T3ExpressionBridge() {
        this(new PsdEmotionExpressionAdapter());
    }

    T3ExpressionBridge(PsdEmotionExpressionAdapter adapter) {
        this.adapter = adapter == null ? new PsdEmotionExpressionAdapter() : adapter;
    }

    public synchronized ExpressionOutput evaluate(SignalPacket packet) {
        if (packet == null) {
            return new ExpressionOutput(
                    "normal_close", "idle", "null_fallback", "null_packet",
                    List.of("Guard"), true, 0, 1200, SpeechBubbleStyle.Emotion.NORMAL
            );
        }
        var ctx = new PsdEmotionExpressionAdapter.Context();
        ctx.activity = safe(packet.activity());
        ctx.userUtterance = safe(packet.userUtterance());
        ctx.utterance = safe(packet.aiUtterance());
        ctx.occDominant = safe(packet.occDominant(), "neutral");
        ctx.occIntensity = clamp01(packet.occIntensity());
        ctx.occSecondary = safe(packet.occSecondary());
        ctx.occSecondaryIntensity = clamp01(packet.occSecondaryIntensity());
        ctx.moodValence = clamp(packet.moodValence(), -1.0, 1.0, 0.0);
        ctx.moodArousal = clamp(packet.moodArousal(), 0.0, 1.0, 0.2);
        ctx.moodEnergy = clamp(packet.moodEnergy(), 0.0, 1.0, 0.6);
        ctx.moodSleepiness = clamp(packet.moodSleepiness(), 0.0, 1.0, 0.2);
        ctx.continuityAfterglow = clamp01(packet.continuityAfterglow());
        ctx.userDistress = packet.userDistress();
        ctx.humorMode = safe(packet.humorMode(), "none");
        ctx.humorSerious = packet.humorSerious();
        ctx.confidence = clamp(packet.confidence(), 0.0, 1.0, 0.9);
        ctx.contested = packet.contested();
        ctx.topicChanged = packet.topicChanged();
        ctx.sharedHistoryValence = clamp(packet.sharedHistoryValence(), -1.0, 1.0, 0.0);
        ctx.familiarity = clamp(packet.familiarity(), 0.0, 1.0, 0.5);
        ctx.personaExpressiveness = clamp(packet.personaExpressiveness(), 0.5, 1.5, 1.0);
        ctx.embodiedActiveClip = safe(packet.embodiedActiveClip());
        ctx.evidenceId = safe(packet.evidenceId());
        ctx.duplicateEvidence = packet.duplicateEvidence();

        var d = adapter.decide(packet.nowMs(), ctx);
        var bubbleEmotion = bubbleEmotionForPreset(d.presetKey(), d.abstained());
        return new ExpressionOutput(
                d.presetKey(),
                d.motionHint(),
                d.phase(),
                d.reason(),
                d.contributors(),
                d.abstained(),
                d.lagMs(),
                d.holdMs(),
                bubbleEmotion
        );
    }

    public synchronized void reset() {
        adapter.reset();
    }

    /** Maps resolved PSD preset deterministically to matching SpeechBubbleStyle.Emotion so bubble & face never clash. */
    static SpeechBubbleStyle.Emotion bubbleEmotionForPreset(String presetKey, boolean abstained) {
        if (abstained || presetKey == null) return SpeechBubbleStyle.Emotion.NORMAL;
        return switch (presetKey) {
            case "big_smile", "smile_small", "wink_giggle", "smug_cat" -> SpeechBubbleStyle.Emotion.JOY;
            case "shy_happy" -> SpeechBubbleStyle.Emotion.SHY;
            case "surprise", "shock_scream" -> SpeechBubbleStyle.Emotion.SURPRISE;
            case "sweat_panic" -> SpeechBubbleStyle.Emotion.URGENT;
            case "angry_shout" -> SpeechBubbleStyle.Emotion.EXASPERATED;
            case "jito_tsukkomi" -> SpeechBubbleStyle.Emotion.TSUKKOMI;
            case "question", "sparkle_excited" -> SpeechBubbleStyle.Emotion.INSIGHT;
            case "confused" -> SpeechBubbleStyle.Emotion.CONFUSED;
            case "normal2_close", "normal2_open" -> SpeechBubbleStyle.Emotion.SAD;
            default -> SpeechBubbleStyle.Emotion.NORMAL;
        };
    }

    private static String safe(String s) {
        return s == null ? "" : s;
    }

    private static String safe(String s, String fallback) {
        return (s == null || s.isBlank()) ? fallback : s;
    }

    private static double clamp01(double v) {
        return clamp(v, 0.0, 1.0, 0.0);
    }

    private static double clamp(double v, double lo, double hi, double fallback) {
        return Double.isFinite(v) ? Math.max(lo, Math.min(hi, v)) : fallback;
    }
}

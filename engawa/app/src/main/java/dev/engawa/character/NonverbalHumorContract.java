package dev.engawa.character;

import java.util.Collections;
import java.util.EnumMap;
import java.util.List;
import java.util.Map;

/**
 * Phase 6: Non-verbal humor physical expression catalog and read-only Stage 12 interface contract.
 *
 * <p>Responsibility boundary:</p>
 * <ul>
 *   <li><strong>Owned here:</strong> physical expression staging (pre-beat, main-beat, afterglow),
 *       emotion/routine mapping, fallback semantic action IDs, and honest inventory of expressions
 *       that require new original artwork ({@code needsNewArt = true}) rather than forcing broken warps.</li>
 *   <li><strong>Owned by Stage 12 humor researcher (NOT implemented here):</strong> deciding WHEN or
 *       WHETHER humor should trigger, joke topic policy, inside-joke memory, or joke text generation.</li>
 * </ul>
 */
public final class NonverbalHumorContract {

    /** 10 canonical Phase 6 non-verbal humor expressions emphasizing before/after timing & beat. */
    public enum Expression {
        EXASPERATED_STARE("呆れ顔", "humor/exasperated_stare", "dry_stare", "extra/head_shake",
                "serious", "pout", "relaxed", 180L, 620L, 500L, false, ""),
        HALF_LID_DEADPAN("半目", "humor/half_lid_deadpan", "deadpan_freeze", "extra/emotional_silence",
                "idle", "smug", "idle", 140L, 760L, 420L, false, ""),
        WRY_SMILE("苦笑", "humor/wry_smile", "awkward_smile", "extra/laugh_shoulder",
                "confused", "shy", "relaxed", 200L, 580L, 650L, false, ""),
        SMUG_PROUD("得意げな顔", "humor/smug_proud", "proud_puff", "win",
                "idle", "smug", "happy", 120L, 680L, 700L, true,
                "腕組み・胸張りポーズの専用原画があると説得力が大きく向上（現行は眉・口角・上体傾き近似）"),
        SURPRISE_TO_LAUGH("驚きから笑いへの変化", "humor/surprise_to_laugh", "double_take", "laugh",
                "surprise", "laugh", "happy", 160L, 720L, 850L, false, ""),
        SILENT_TSUKKOMI("無言のツッコミ", "humor/silent_tsukkomi", "side_eye_tilt", "extra/curious_lean",
                "surprise_mild", "confused", "pout", 220L, 560L, 600L, true,
                "画面側へのツッコミ視線＋手振り原画があると無言ツッコミの意図がより明瞭（現行は首傾げ＋横目近似）"),
        MICRO_SILENCE_BEAT("一瞬の沈黙", "humor/micro_silence_beat", "freeze_beat", "extra/emotional_silence",
                "surprise_mild", "serious", "idle", 340L, 480L, 380L, false, ""),
        SHY_COVERUP("照れ隠し", "humor/shy_coverup", "flustered_recover", "extra/pet_shy",
                "blush", "shy", "happy", 160L, 640L, 820L, true,
                "顔を隠す・髪をいじる手ポーズの専用原画が必須（現行は赤面＋視線逸らし＋耳伏せ近似）"),
        HOPE_AND_LET_DOWN("期待と落胆", "humor/hope_and_let_down", "hope_deflate", "lose",
                "curious", "sad", "relaxed", 260L, 740L, 900L, false, ""),
        VICTORY_AFTERGLOW("勝利後の喜びの余韻", "humor/victory_afterglow", "victory_linger", "extra/victory",
                "excited", "happy", "relaxed", 90L, 760L, 1400L, false, "");

        public final String labelJa;
        public final String semanticActionId;
        public final String v2RoutineId;
        public final String fallback53ActionId;
        public final String preExpression;
        public final String mainExpression;
        public final String afterglowExpression;
        public final long preBeatMs;
        public final long mainBeatMs;
        public final long afterglowMs;
        public final boolean needsNewArt;
        public final String artRequirementNote;

        Expression(String labelJa, String semanticActionId, String v2RoutineId, String fallback53ActionId,
                   String preExpression, String mainExpression, String afterglowExpression,
                   long preBeatMs, long mainBeatMs, long afterglowMs,
                   boolean needsNewArt, String artRequirementNote) {
            this.labelJa = labelJa;
            this.semanticActionId = semanticActionId;
            this.v2RoutineId = v2RoutineId;
            this.fallback53ActionId = fallback53ActionId;
            this.preExpression = preExpression;
            this.mainExpression = mainExpression;
            this.afterglowExpression = afterglowExpression;
            this.preBeatMs = preBeatMs;
            this.mainBeatMs = mainBeatMs;
            this.afterglowMs = afterglowMs;
            this.needsNewArt = needsNewArt;
            this.artRequirementNote = artRequirementNote;
        }
    }

    /**
     * Read-only Stage 12 handoff DTO matching {@code UnifiedHumorPolicy.Result} fields
     * (decision / humorType / intensity / timing / bodyId) without importing Stage 12 logic.
     */
    public record Stage12HumorSignal(
            String decision,   // "joke" | "normal" | "silent" | "refrain"
            String humorType,  // e.g. "tsukkomi", "deadpan", "wry", "smug", "surprise_laugh", "shy"
            int intensity,     // 1..3
            String timing,     // "immediate" | "after_user_finishes" | "silent_beat"
            String bodyId      // optional semantic body action ID
    ) {}

    public record StagedHumorPlan(
            boolean playable,
            Expression expression,
            double normalizedIntensity,
            boolean speakSuppressed,
            String reason
    ) {}

    private static final Map<Expression, String> ART_GAPS;
    static {
        Map<Expression, String> gaps = new EnumMap<>(Expression.class);
        for (Expression e : Expression.values()) {
            if (e.needsNewArt) gaps.put(e, e.artRequirementNote);
        }
        ART_GAPS = Collections.unmodifiableMap(gaps);
    }

    /** Returns the honest list of non-verbal humor expressions requiring new original artwork. */
    public static Map<Expression, String> expressionsNeedingNewArt() {
        return ART_GAPS;
    }

    /**
     * Translates a read-only Stage 12 decision into a staged physical expression plan.
     * Respects {@code refrain} (plays nothing), user speaking (defers/suppresses), and emergency stop.
     */
    public static StagedHumorPlan planFromStage12(Stage12HumorSignal signal, boolean userSpeaking, boolean emergencyStopped) {
        if (signal == null || emergencyStopped) {
            return new StagedHumorPlan(false, null, 0.0, true, "emergency_or_null");
        }
        String dec = signal.decision() == null ? "" : signal.decision().trim().toLowerCase(java.util.Locale.ROOT);
        if ("refrain".equals(dec) || dec.isEmpty()) {
            return new StagedHumorPlan(false, null, 0.0, true, "refrained_by_policy");
        }
        if (userSpeaking && !"silent".equals(dec)) {
            return new StagedHumorPlan(false, null, 0.0, true, "deferred_while_user_speaking");
        }
        Expression expr = mapTypeToExpression(signal.humorType(), signal.bodyId());
        double normIntensity = Math.max(0.35, Math.min(1.0, signal.intensity() / 3.0));
        boolean silentOnly = "silent".equals(dec) || "silent_beat".equals(signal.timing());
        return new StagedHumorPlan(true, expr, normIntensity, silentOnly, "mapped_from_stage12");
    }

    public static Expression mapTypeToExpression(String humorType, String bodyId) {
        String key = ((humorType == null ? "" : humorType) + " " + (bodyId == null ? "" : bodyId))
                .toLowerCase(java.util.Locale.ROOT);
        if (key.contains("tsukkomi") || key.contains("side_eye")) return Expression.SILENT_TSUKKOMI;
        if (key.contains("deadpan") || key.contains("half")) return Expression.HALF_LID_DEADPAN;
        if (key.contains("exasperat") || key.contains("dry_stare")) return Expression.EXASPERATED_STARE;
        if (key.contains("wry") || key.contains("awkward")) return Expression.WRY_SMILE;
        if (key.contains("smug") || key.contains("proud")) return Expression.SMUG_PROUD;
        if (key.contains("surprise") && key.contains("laugh")) return Expression.SURPRISE_TO_LAUGH;
        if (key.contains("silence") || key.contains("freeze")) return Expression.MICRO_SILENCE_BEAT;
        if (key.contains("shy") || key.contains("fluster")) return Expression.SHY_COVERUP;
        if (key.contains("deflate") || key.contains("let_down") || key.contains("lose")) return Expression.HOPE_AND_LET_DOWN;
        if (key.contains("victory") || key.contains("win")) return Expression.VICTORY_AFTERGLOW;
        return Expression.WRY_SMILE;
    }

    public static List<Expression> allExpressions() {
        return List.of(Expression.values());
    }

    private NonverbalHumorContract() {}
}

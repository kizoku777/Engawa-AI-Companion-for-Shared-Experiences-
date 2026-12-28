package dev.muse.plus;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * Character-pack-agnostic input-side adapter connecting Engawa's existing emotion/cognition
 * systems (Appraisal, OccAppraisal, EmotionContinuity, Mood, AutonomyEmotion, TruthMaintenanceLayer,
 * AdaptiveProfile, NarrativeMemory, JapaneseHumor, EmbodiedBody, BodyEvidenceGate) to the untouched
 * {@link PsdTachieDrawable}.
 *
 * <p>Opt-in only via preference {@value #PREF_ENABLED} (defaults to {@code false}).
 * Adds zero paid API calls, embeds zero artwork, and never deletes or modifies WebpMascot.</p>
 */
final class PsdEmotionExpressionAdapter {
    static final String PREF_ENABLED = "psdEmotionIntegration";

    interface MotionResolver {
        String motionOf(String presetKey);
    }

    /** Controlled ablation configuration (all true in full Method E). */
    record Config(
            boolean useMemory,
            boolean usePersona,
            boolean useIntensity,
            boolean usePragmaticGuard,
            boolean useTemporal
    ) {
        static final Config FULL = new Config(true, true, true, true, true);
        static final Config E_LITE = new Config(false, false, true, true, true);
    }

    static final class Context {
        String activity = "";
        String utterance = "";
        String userUtterance = "";
        String utteranceIntent = ""; // optional; natural speech works with empty string
        String moodLabel = "idle";
        double moodValence;
        double moodArousal = 0.2;
        double moodEnergy = 0.6;
        double moodSleepiness = 0.2;
        String occDominant = "neutral";
        double occIntensity;
        String occSecondary = "";
        double occSecondaryIntensity;
        double continuityAfterglow;
        boolean userDistress;
        String humorMode = "none";
        boolean humorSerious;
        double humorReceptivity = 0.6;
        double confidence = 0.9;
        boolean contested;
        boolean topicChanged;
        double sharedHistoryValence;   // -1..1 from NarrativeMemory / bond
        double familiarity = 0.5;      // 0..1 from Bond / SharedHistory
        double personaExpressiveness = 1.0; // ~0.65 calm, 1.0 standard, ~1.35 lively
        String embodiedActiveClip = "";
        String prevPreset = "normal_close";
        int prevRepeatCount;
        String evidenceId = "";
        boolean duplicateEvidence;
    }

    record Decision(
            String presetKey,
            String motionHint,
            String phase,
            String reason,
            boolean consistencyChecked,
            boolean abstained,
            int lagMs,
            int holdMs,
            List<String> contributors
    ) {
        Decision(String presetKey, String motionHint, String phase, String reason,
                 boolean consistencyChecked, boolean abstained, int lagMs, int holdMs) {
            this(presetKey, motionHint, phase, reason, consistencyChecked, abstained, lagMs, holdMs, List.of());
        }
    }

    private static final Map<String, String> ROLE_TO_PRESET = new LinkedHashMap<>();
    private static final Map<String, String> PRESET_TO_MOTION = new LinkedHashMap<>();
    private static final Map<String, String[]> OCC_TO_ROLES = new LinkedHashMap<>();
    private static final Map<String, String> EMBODIED_TO_ROLE = new LinkedHashMap<>();

    static {
        putRole("neutral_idle",     "normal_close",    "idle");
        putRole("neutral_talk",     "normal_open",     "talk");
        putRole("gentle_smile",     "smile_small",     "gentle_bounce");
        putRole("calm_talk",        "normal2_open",    "talk_calm");
        putRole("calm_empathy",     "normal2_close",   "idle_slow");
        putRole("surprise_mild",    "surprise",        "jump");
        putRole("shy_happy",        "shy_happy",       "shy_sway");
        putRole("joy_peak",         "big_smile",       "hop_happy");
        putRole("excited_focus",    "sparkle_excited", "lean_in");
        putRole("smug_playful",     "smug_cat",        "smug_nod");
        putRole("tsukkomi_dry",     "jito_tsukkomi",   "tilt_side");
        putRole("angry_firm",       "angry_shout",     "angry_shake");
        putRole("question_curious", "question",        "question_tilt");
        putRole("confused_chaos",   "confused",        "wobble");
        putRole("panic_sweat",      "sweat_panic",     "panic_shiver");
        putRole("shock_peak",       "shock_scream",    "big_shock");
        putRole("sleepy_relaxed",   "sleepy_calm",     "slow_drift");
        putRole("giggle_laugh",     "wink_giggle",     "laugh_bounce");

        // {low (<0.35), mid (0.35..0.72), high (>=0.72)}
        OCC_TO_ROLES.put("joy",            new String[]{"gentle_smile", "gentle_smile", "joy_peak"});
        OCC_TO_ROLES.put("satisfaction",   new String[]{"calm_empathy", "gentle_smile", "joy_peak"});
        OCC_TO_ROLES.put("pride",          new String[]{"gentle_smile", "smug_playful", "joy_peak"});
        OCC_TO_ROLES.put("gratitude",      new String[]{"gentle_smile", "shy_happy", "shy_happy"});
        OCC_TO_ROLES.put("love",           new String[]{"gentle_smile", "shy_happy", "shy_happy"});
        OCC_TO_ROLES.put("admiration",     new String[]{"calm_talk", "excited_focus", "excited_focus"});
        OCC_TO_ROLES.put("hope",           new String[]{"neutral_idle", "excited_focus", "gentle_smile"});
        OCC_TO_ROLES.put("relief",         new String[]{"calm_empathy", "sleepy_relaxed", "gentle_smile"});
        OCC_TO_ROLES.put("surprise",       new String[]{"question_curious", "surprise_mild", "shock_peak"});
        OCC_TO_ROLES.put("distress",       new String[]{"calm_empathy", "calm_empathy", "calm_empathy"});
        OCC_TO_ROLES.put("fear",           new String[]{"calm_empathy", "panic_sweat", "shock_peak"});
        OCC_TO_ROLES.put("fear_confirmed", new String[]{"calm_empathy", "panic_sweat", "shock_peak"});
        OCC_TO_ROLES.put("disappointment", new String[]{"calm_empathy", "calm_empathy", "calm_talk"});
        OCC_TO_ROLES.put("anger",          new String[]{"tsukkomi_dry", "angry_firm", "angry_firm"});
        OCC_TO_ROLES.put("reproach",       new String[]{"tsukkomi_dry", "tsukkomi_dry", "angry_firm"});
        OCC_TO_ROLES.put("hate",           new String[]{"tsukkomi_dry", "tsukkomi_dry", "angry_firm"});
        OCC_TO_ROLES.put("shame",          new String[]{"calm_empathy", "shy_happy", "panic_sweat"});

        EMBODIED_TO_ROLE.put("win", "joy_peak");
        EMBODIED_TO_ROLE.put("victory", "joy_peak");
        EMBODIED_TO_ROLE.put("laugh", "giggle_laugh");
        EMBODIED_TO_ROLE.put("laugh_hard", "giggle_laugh");
        EMBODIED_TO_ROLE.put("pet", "shy_happy");
        EMBODIED_TO_ROLE.put("pet_shy", "shy_happy");
        EMBODIED_TO_ROLE.put("surprise", "surprise_mild");
        EMBODIED_TO_ROLE.put("startled", "shock_peak");
        EMBODIED_TO_ROLE.put("angry", "angry_firm");
        EMBODIED_TO_ROLE.put("frustrated", "tsukkomi_dry");
        EMBODIED_TO_ROLE.put("head_shake", "tsukkomi_dry");
        EMBODIED_TO_ROLE.put("sad", "calm_empathy");
        EMBODIED_TO_ROLE.put("moved", "calm_empathy");
        EMBODIED_TO_ROLE.put("emotional_silence", "calm_empathy");
        EMBODIED_TO_ROLE.put("interesting", "excited_focus");
        EMBODIED_TO_ROLE.put("curious_lean", "question_curious");
        EMBODIED_TO_ROLE.put("sleep", "sleepy_relaxed");
        EMBODIED_TO_ROLE.put("tea", "sleepy_relaxed");
        EMBODIED_TO_ROLE.put("rest", "sleepy_relaxed");
        EMBODIED_TO_ROLE.put("tense", "panic_sweat");
    }

    private static void putRole(String role, String preset, String motion) {
        ROLE_TO_PRESET.put(role, preset);
        PRESET_TO_MOTION.put(preset, motion);
    }

    private final TemporalExpressionController temporal;
    private final Map<String, String> roleToPreset;
    private final Config config;

    PsdEmotionExpressionAdapter() {
        this(new TemporalExpressionController(), ROLE_TO_PRESET, Config.FULL);
    }

    PsdEmotionExpressionAdapter(Config config) {
        this(new TemporalExpressionController(), ROLE_TO_PRESET, config == null ? Config.FULL : config);
    }

    PsdEmotionExpressionAdapter(TemporalExpressionController temporal, Map<String, String> customRoleMap) {
        this(temporal, customRoleMap, Config.FULL);
    }

    PsdEmotionExpressionAdapter(TemporalExpressionController temporal, Map<String, String> customRoleMap, Config config) {
        this.temporal = temporal == null ? new TemporalExpressionController() : temporal;
        this.roleToPreset = customRoleMap == null ? ROLE_TO_PRESET : customRoleMap;
        this.config = config == null ? Config.FULL : config;
    }

    void reset() {
        temporal.reset();
    }

    Decision decide(long nowMs, Context ctx) {
        if (ctx == null) {
            String p = roleToPreset.getOrDefault("neutral_idle", "normal_close");
            return new Decision(p, motionOf(p), "null_fallback", "null_context", true, true, 0, 1200, List.of("Guard"));
        }

        List<String> contributors = new ArrayList<>(8);

        // Stage 1: Emotion intensity + Mood + Memory + Persona arbitration
        double baseOi = config.useIntensity ? ctx.occIntensity : 0.50;
        double sleepiness = config.useIntensity ? ctx.moodSleepiness : 0.20;
        double energy = config.useIntensity ? ctx.moodEnergy : 0.60;
        double sharedHist = config.useMemory ? ctx.sharedHistoryValence : 0.0;
        double familiarity = config.useMemory ? ctx.familiarity : 0.50;
        double personaExp = config.usePersona ? ctx.personaExpressiveness : 1.0;

        if (ctx.occDominant != null && !"neutral".equals(ctx.occDominant)) contributors.add("OCC");
        if (config.useIntensity) contributors.add("Mood");
        if (config.useMemory && (Math.abs(sharedHist) >= 0.15 || Math.abs(familiarity - 0.5) >= 0.15)) {
            contributors.add("Memory");
        }
        if (config.usePersona && Math.abs(personaExp - 1.0) >= 0.10) {
            contributors.add("Persona");
        }
        if (ctx.contested || ctx.confidence < SpeechGestureConsistencyGuard.ABSTAIN_CONFIDENCE_MIN) {
            contributors.add("Truth");
        }
        if (ctx.humorMode != null && !"none".equals(ctx.humorMode)) {
            contributors.add("Humor");
        }

        double mod = 1.0 + 0.12 * sharedHist + 0.18 * (personaExp - 1.0);
        double effOi = Math.max(0.0, Math.min(1.0, baseOi * mod));
        String dom = ctx.occDominant == null ? "neutral" : ctx.occDominant.toLowerCase(Locale.ROOT);
        String role = occRole(dom, effOi);

        // EmbodiedBody active clip contributes as secondary hint when OCC is neutral
        if ("neutral_idle".equals(role) && ctx.embodiedActiveClip != null && !ctx.embodiedActiveClip.isEmpty()) {
            String er = EMBODIED_TO_ROLE.get(ctx.embodiedActiveClip);
            if (er != null) {
                role = er;
                contributors.add("Embodied");
            }
        }

        // Competing secondary emotion balancing
        String sec = ctx.occSecondary == null ? "" : ctx.occSecondary.toLowerCase(Locale.ROOT);
        if (("fear".equals(sec) || "distress".equals(sec)) && ctx.occSecondaryIntensity >= baseOi * 0.8) {
            if ("joy_peak".equals(role) || "giggle_laugh".equals(role)) {
                role = "gentle_smile";
            }
        } else if ("joy".equals(sec) && ctx.occSecondaryIntensity >= 0.65 && "disappointment".equals(dom)) {
            role = "giggle_laugh";
        }

        // Long-term afterglow during silence
        if ((ctx.utterance == null || ctx.utterance.isEmpty())
                && ctx.continuityAfterglow >= 0.18 && !ctx.topicChanged) {
            role = "gentle_smile";
            contributors.add("Continuity");
        }

        // Stage 2: Pragmatic Speech-Gesture Consistency Guard (Phase C)
        SpeechGestureConsistencyGuard.GuardResult g =
                SpeechGestureConsistencyGuard.check(ctx, role, config.usePragmaticGuard);
        role = g.role();
        String reason = g.reason();
        boolean abstained = g.abstained();
        if (config.usePragmaticGuard) contributors.add("Guard");

        // Stage 3: Nuance modulation by Intensity/Fatigue, Memory/Familiarity, and Persona (post-guard, safety-preserving!)
        if (!abstained && !"calm_empathy".equals(role) && !"calm_talk".equals(role)) {
            boolean quietStudy = "勉強".equals(ctx.activity) || "読書".equals(ctx.activity);
            if (!quietStudy) {
                // 3a. Fatigue / sleepiness shifts relaxed / low-energy idle states to sleepy_calm
                if (config.useIntensity && (sleepiness >= 0.72 || energy <= 0.28)
                        && ("neutral_idle".equals(role) || "gentle_smile".equals(role))) {
                    role = "sleepy_relaxed";
                    reason = reason + "+fatigue_calm";
                }
                // 3b. Memory / familiarity warmth modulation
                if (config.useMemory) {
                    if (familiarity >= 0.72 && sharedHist >= 0.35 && "gentle_smile".equals(role) && effOi >= 0.50) {
                        role = "joy_peak";
                        reason = reason + "+mem_warm_peak";
                    } else if (familiarity >= 0.72 && sharedHist >= 0.30 && "neutral_talk".equals(role) && ctx.moodValence >= 0.25) {
                        role = "gentle_smile";
                        reason = reason + "+mem_warm_smile";
                    } else if (familiarity <= 0.25 && ("joy_peak".equals(role) || "giggle_laugh".equals(role) || "smug_playful".equals(role))) {
                        role = "gentle_smile";
                        reason = reason + "+mem_polite";
                    } else if (sharedHist <= -0.35 && "gentle_smile".equals(role)) {
                        role = "neutral_talk";
                        reason = reason + "+mem_guarded";
                    }
                }
                // 3c. Persona expressiveness modulation (calm/reserved vs lively)
                if (config.usePersona) {
                    if (personaExp <= 0.78) {
                        if ("joy_peak".equals(role) || "giggle_laugh".equals(role)) {
                            role = "gentle_smile";
                            reason = reason + "+persona_calm";
                        } else if ("shock_peak".equals(role)) {
                            role = "surprise_mild";
                            reason = reason + "+persona_calm";
                        } else if ("angry_firm".equals(role)) {
                            role = "tsukkomi_dry";
                            reason = reason + "+persona_calm";
                        }
                    } else if (personaExp >= 1.22) {
                        if ("gentle_smile".equals(role) && effOi >= 0.58) {
                            role = "joy_peak";
                            reason = reason + "+persona_lively";
                        } else if ("surprise_mild".equals(role) && effOi >= 0.65) {
                            role = "shock_peak";
                            reason = reason + "+persona_lively";
                        }
                    }
                }
            }
        }

        String preset = roleToPreset.getOrDefault(role, "normal_close");

        // Stage 4: Temporal controller (Phase D)
        if (!config.useTemporal) {
            return new Decision(preset, motionOf(preset), "no_temporal", reason,
                    config.usePragmaticGuard, abstained, 0, 1600, List.copyOf(contributors));
        }
        contributors.add("Temporal");
        Decision d = temporal.apply(nowMs, ctx, preset, role, abstained, reason, this::motionOf);
        return new Decision(d.presetKey(), d.motionHint(), d.phase(), d.reason(),
                d.consistencyChecked(), d.abstained(), d.lagMs(), d.holdMs(), List.copyOf(contributors));
    }

    /** Convenience builder from existing Engawa runtime signals (zero new API calls). */
    static Context fromRuntime(String activity, String moodExpression, double moodValence, double moodArousal,
                               double moodEnergy, double moodSleepiness,
                               OccAppraisal.Reading occReading, EmotionContinuity.Snapshot continuity,
                               String utterance, String userUtterance, String utteranceIntent, boolean userDistress,
                               String humorMode, boolean humorSerious,
                               double confidence, boolean contested,
                               boolean topicChanged, double sharedHistoryValence, double familiarity,
                               double personaExpressiveness, String embodiedActiveClip, String evidenceId) {
        Context c = new Context();
        c.activity = activity == null ? "" : activity;
        c.moodLabel = moodExpression == null ? "idle" : moodExpression;
        c.moodValence = moodValence;
        c.moodArousal = moodArousal;
        c.moodEnergy = moodEnergy;
        c.moodSleepiness = moodSleepiness;
        if (occReading != null) {
            c.occDominant = occReading.dominant == null ? "neutral" : occReading.dominant;
            c.occIntensity = occReading.intensity;
            c.confidence = Math.min(confidence, occReading.confidence > 0 ? occReading.confidence : confidence);
        } else {
            c.occDominant = moodToOccFallback(c.moodLabel);
            c.occIntensity = Math.min(1.0, Math.max(0.15, Math.abs(moodValence) * 0.7 + moodArousal * 0.3));
            c.confidence = confidence;
        }
        if (continuity != null) {
            c.continuityAfterglow = continuity.afterglow();
        }
        c.utterance = utterance == null ? "" : utterance;
        c.userUtterance = userUtterance == null ? "" : userUtterance;
        c.utteranceIntent = utteranceIntent == null ? "" : utteranceIntent;
        c.userDistress = userDistress;
        c.humorMode = humorMode == null ? "none" : humorMode;
        c.humorSerious = humorSerious;
        c.contested = contested;
        c.topicChanged = topicChanged;
        c.sharedHistoryValence = sharedHistoryValence;
        c.familiarity = familiarity;
        c.personaExpressiveness = personaExpressiveness;
        c.embodiedActiveClip = embodiedActiveClip == null ? "" : embodiedActiveClip;
        c.evidenceId = evidenceId == null ? "" : evidenceId;
        return c;
    }

    private static String occRole(String dom, double intensity) {
        String[] tbl = OCC_TO_ROLES.get(dom);
        if (tbl == null) return "neutral_idle";
        if (intensity < 0.35) return tbl[0];
        if (intensity >= 0.72) return tbl[2];
        return tbl[1];
    }

    private static String moodToOccFallback(String mood) {
        if (mood == null) return "neutral";
        return switch (mood.toLowerCase(Locale.ROOT)) {
            case "happy", "laugh", "win" -> "joy";
            case "sad", "tear", "moved" -> "distress";
            case "angry", "pout" -> "anger";
            case "worry", "scared" -> "fear";
            case "surprise", "startled" -> "surprise";
            case "shy" -> "gratitude";
            case "relaxed", "sleep" -> "relief";
            case "think", "interesting" -> "admiration";
            default -> "neutral";
        };
    }

    String motionOf(String presetKey) {
        return PRESET_TO_MOTION.getOrDefault(presetKey, "idle");
    }
}

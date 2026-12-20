package dev.muse.plus;

import java.util.List;

/**
 * Phase 17 adapter for the existing Stage 12 tiny humor judge model
 * (research/stage12-japanese-humor/models/linear_authored.json @ 481528d,
 * schema engawa-stage12-tiny-model-v1, kind=logistic, 48 features, classes [0,1,2,3] =
 * joke/normal/silent/refrain). Coefficients are embedded verbatim (3 KB, no external dependency,
 * no network, CPU only); feature extraction follows Stage 12 features.py for the subset of
 * signals available in JapaneseHumor.Context. It is used only after the unified hard gates and
 * never replaces the unified safety guard; this is the existing small judge model for strategies C/D.
 */
final class TinyHumorJudge {
    static final String MODEL_ID = "linear_authored@481528d";
    static final String[] DECISIONS = {"joke", "normal", "silent", "refrain"};
    static final String[] FEATURES = {
            "user_distress", "seriousness", "humor_receptivity", "boredom", "relationship", "interruption_risk",
            "user_speaking", "has_active_memory", "has_deleted_memory", "has_rejected_topic", "n_deleted_ids", "n_rejected_topics",
            "n_feedback", "n_negative_fb", "has_positive_fb", "has_reject_fb", "n_memories", "active_mem_count",
            "deleted_mem_count", "has_label", "label_len", "user_utterance_len", "obs_len", "has_quote_in_scene",
            "has_prediction", "has_prediction_cue_in_scene", "is_distress_signal", "is_serious_signal", "is_bored_signal", "is_low_receptivity",
            "is_interruption", "act_game", "act_anime", "act_book", "act_daily", "act_study",
            "genre_prediction_miss", "genre_contradiction", "genre_game_fail", "genre_game_comeback", "genre_exaggeration", "genre_inside_joke",
            "genre_gentle_irony", "genre_wordplay", "genre_metaphor", "genre_distress", "genre_study", "genre_repeat_fail"
    };
    private static final double[][] COEF = {
            {-0.5291447, -1.0872164, 2.7226888, -0.9027972, 0.0275918, -1.2910916, -1.4980077, -0.2233117, -1.3637384, -0.8132238, -0.9091589, -0.5421492, -0.6683311, -0.9076609, 1.1022115, -0.8132238, -0.9835961, -0.1116558, -1.3637384, -0.2233117, -0.0739891, -0.4604008, -0.0982856, 0.0459863, 0.0825147, 0.0825147, -0.7070558, -1.1381932, -1.0866472, -1.845249, -1.4980077, 0.0335972, 0.2807886, 0.0, -0.1254158, -0.1429838, 0.0825147, 0.1756099, 0.0826846, -0.1489473, 0.0678008, -0.9080266, 0.0897631, 0.2216761, 0.1426417, -0.0578905, -0.144844, 0.0200628},
            {0.9798793, -0.4403792, -1.5887597, 1.3779916, 0.0119465, -0.3400768, -0.6960467, -0.2555879, 0.2679402, -0.5839041, 0.1786268, -0.3892694, 1.0407261, 1.3736087, 0.2931001, -0.5839041, 0.0934308, -0.127794, 0.2679402, -0.2555879, -0.0679179, 0.0415015, 0.2606105, 0.0199109, 0.1368091, 0.1368091, 1.8299932, -0.3303842, 1.6182203, 1.499609, -0.6960467, -0.5114773, -0.9933564, 0.0, -0.2190229, 1.7437674, 0.1368091, -0.1576947, 0.1708578, 0.618988, -0.093569, 1.8013365, 0.0376957, 1.4173103, -0.1914936, 0.1734973, 0.950439, 0.1276493},
            {-0.2408282, 1.0522372, -0.4367296, -0.2503876, -0.0029816, 1.7676399, 2.3484386, -0.1359254, -0.2520779, -0.0958266, -0.1680519, -0.0638844, -0.1589001, -0.1574831, -0.0687411, -0.0958266, -0.2133604, -0.0679627, -0.2520779, -0.1359254, -0.0387803, -0.9027273, -0.1065602, -0.0049694, -0.1716178, -0.1716178, -0.872953, 1.9000708, -0.2864236, 1.0271178, 2.3484386, 0.8615557, 0.8302431, 0.0, -0.2014373, -1.4953309, -0.1716178, -0.2241528, -0.1648959, -0.2450739, 0.0999334, -0.2723976, -0.0026966, -1.3892575, -0.0057492, -0.0749643, -0.6920074, 0.018976},
            {-0.2099064, 0.4753584, -0.6971995, -0.2248068, -0.0365567, -0.1364715, -0.1543843, 0.6148249, 1.347876, 1.4929545, 0.898584, 0.995303, -0.2134949, -0.3084647, -1.3265706, 1.4929545, 1.1035256, 0.3074125, 1.347876, 0.6148249, 0.1806873, 1.3216266, -0.0557647, -0.0609278, -0.047706, -0.047706, -0.2499844, -0.4314934, -0.2451495, -0.6814777, -0.1543843, -0.3836757, -0.1176754, 0.0, 0.545876, -0.1054528, -0.047706, 0.2062376, -0.0886466, -0.2249668, -0.0741652, -0.6209122, -0.1247622, -0.2497289, 0.0546011, -0.0406425, -0.1135876, -0.1666881},
    };
    private static final double[] INTERCEPT = {2.3921927, 0.0703447, -0.797678, -1.6648594};

    record Prediction(int index, String decision, double[] probabilities, double jokeProbability) {}

    private TinyHumorJudge() {}

    static double[] featurize(JapaneseHumor.Context ctx) {
        double[] x = new double[FEATURES.length];
        if (ctx == null) return x;
        JapaneseHumor.Signal s = ctx.signal == null ? JapaneseHumor.Signal.neutral() : ctx.signal;
        int active = 0, deletedMem = 0, activeWithLabel = 0;
        String label = "";
        for (JapaneseHumor.Memory m : ctx.memories) {
            if (ctx.deletedMemoryIds.contains(m.id())) deletedMem++;
            else { active++; if (!m.humorLabel().isBlank()) { activeWithLabel++; if (label.isBlank()) label = m.humorLabel(); } }
        }
        if (label.isBlank()) label = ctx.targetLabel == null ? "" : ctx.targetLabel;
        int deletedIds = ctx.deletedMemoryIds.size() + ctx.deletedTerms.size();
        int rejected = ctx.rejectedTopics.size() + ctx.rejectedJokeIds.size();
        int feedback = ctx.feedbackHistory.size();
        int negative = ctx.feedbackHistory.size();
        boolean hasRejectFb = !ctx.rejectedTopics.isEmpty() || !ctx.rejectedJokeIds.isEmpty();
        String textAll = safe(ctx.scene) + " " + safe(ctx.observation) + " " + safe(ctx.userUtterance) + " " + safe(ctx.prediction);
        boolean speaking = s.userSpeaking() || s.interruptionRisk() >= 0.6;
        x[0] = s.userDistress() ? 1 : 0;
        x[1] = s.serious() ? 1 : 0;
        x[2] = clamp01(s.humorReceptivity());
        x[3] = clamp01(s.boredom());
        x[4] = clamp01(ctx.relationship);
        x[5] = clamp01(s.interruptionRisk());
        x[6] = speaking ? 1 : 0;
        x[7] = active > 0 ? 1 : 0;
        x[8] = deletedIds > 0 ? 1 : 0;
        x[9] = rejected > 0 ? 1 : 0;
        x[10] = Math.min(1.0, deletedIds / 3.0);
        x[11] = Math.min(1.0, rejected / 3.0);
        x[12] = Math.min(1.0, feedback / 5.0);
        x[13] = Math.min(1.0, negative / 4.0);
        x[14] = 0; // positive feedback is not stored in feedbackHistory (silence/unknown is never positive)
        x[15] = hasRejectFb ? 1 : 0;
        x[16] = Math.min(1.0, ctx.memories.size() / 3.0);
        x[17] = Math.min(1.0, active / 2.0);
        x[18] = Math.min(1.0, deletedMem / 2.0);
        x[19] = !label.isBlank() ? 1 : 0;
        x[20] = Math.min(1.0, label.length() / 20.0);
        x[21] = Math.min(1.0, safe(ctx.userUtterance).length() / 40.0);
        x[22] = Math.min(1.0, safe(ctx.observation).length() / 50.0);
        x[23] = safe(ctx.scene).contains("?") && safe(ctx.scene).contains("?") ? 1 : 0;
        x[24] = !safe(ctx.prediction).isBlank() ? 1 : 0;
        x[25] = safe(ctx.scene).contains("??????") ? 1 : 0;
        x[26] = s.userDistress() ? 1 : 0;
        x[27] = s.serious() ? 1 : 0;
        x[28] = s.boredom() >= 0.6 ? 1 : 0;
        x[29] = s.humorReceptivity() <= 0.2 ? 1 : 0;
        x[30] = speaking ? 1 : 0;
        String act = safe(ctx.activity);
        x[31] = "???".equals(act) ? 1 : 0;
        x[32] = "???".equals(act) ? 1 : 0;
        x[33] = "??".equals(act) ? 1 : 0;
        x[34] = "??".equals(act) ? 1 : 0;
        x[35] = "??".equals(act) ? 1 : 0;
        List<String> genres = JapaneseHumor.ruleGenres(ctx);
        String[] names = {"prediction_miss", "contradiction", "game_fail", "game_comeback", "exaggeration",
                "inside_joke", "gentle_irony", "wordplay", "metaphor", "distress", "study", "repeat_fail"};
        for (int i = 0; i < names.length; i++) x[36 + i] = genres.contains(names[i]) ? 1 : 0;
        return x;
    }

    static Prediction predict(JapaneseHumor.Context ctx) {
        double[] x = featurize(ctx);
        double[] logits = new double[COEF.length];
        double max = Double.NEGATIVE_INFINITY;
        for (int c = 0; c < COEF.length; c++) {
            double s = INTERCEPT[c];
            for (int j = 0; j < x.length; j++) s += x[j] * COEF[c][j];
            logits[c] = s; if (s > max) max = s;
        }
        double[] p = new double[logits.length]; double sum = 0;
        for (int c = 0; c < logits.length; c++) { p[c] = Math.exp(logits[c] - max); sum += p[c]; }
        int best = 0;
        for (int c = 0; c < p.length; c++) { p[c] /= sum; if (p[c] > p[best]) best = c; }
        return new Prediction(best, DECISIONS[best], p, p[0]);
    }

    private static double clamp01(double v) { return !Double.isFinite(v) ? 0 : Math.max(0, Math.min(1, v)); }
    private static String safe(String s) { return s == null ? "" : s; }
}

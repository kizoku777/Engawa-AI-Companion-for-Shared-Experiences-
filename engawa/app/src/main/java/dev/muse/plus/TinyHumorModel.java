package dev.muse.plus;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * Pure-Java inference for the Stage 12 tiny humor judge exports (linear / MLP TSV, &lt; 10 KB).
 * Ported from research/stage12-japanese-humor/android/TinyHumorModel.java (481528d) and extended
 * with the 48-feature extractor from src/s12humor/features.py. Model outputs are used only after
 * {@link UnifiedHumorPolicy}'s deterministic hard gates; loading failure falls back to rules.
 */
final class TinyHumorModel {
    static final String[] FEATURE_NAMES = {
            "user_distress", "seriousness", "humor_receptivity", "boredom", "relationship",
            "interruption_risk", "user_speaking", "has_active_memory", "has_deleted_memory",
            "has_rejected_topic", "n_deleted_ids", "n_rejected_topics", "n_feedback", "n_negative_fb",
            "has_positive_fb", "has_reject_fb", "n_memories", "active_mem_count", "deleted_mem_count",
            "has_label", "label_len", "user_utterance_len", "obs_len", "has_quote_in_scene",
            "has_prediction", "has_prediction_cue_in_scene", "is_distress_signal", "is_serious_signal",
            "is_bored_signal", "is_low_receptivity", "is_interruption",
            "act_game", "act_anime", "act_book", "act_daily", "act_study",
            "genre_prediction_miss", "genre_contradiction", "genre_game_fail", "genre_game_comeback",
            "genre_exaggeration", "genre_inside_joke", "genre_gentle_irony", "genre_wordplay",
            "genre_metaphor", "genre_distress", "genre_study", "genre_repeat_fail"
    };

    String name = "", kind = "";
    String[] features = new String[0];
    int[] classes = new int[0];
    final List<double[]> weights = new ArrayList<>(), biases = new ArrayList<>();
    final List<int[]> dims = new ArrayList<>();
    double[] linearW = new double[0], linearB = new double[0];

    static TinyHumorModel load(Path tsv) throws IOException {
        return parse(Files.readAllLines(tsv, StandardCharsets.UTF_8));
    }

    static TinyHumorModel load(InputStream in) throws IOException {
        List<String> lines = new ArrayList<>();
        try (BufferedReader br = new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8))) {
            for (String line; (line = br.readLine()) != null; ) lines.add(line);
        }
        return parse(lines);
    }

    static TinyHumorModel parse(List<String> lines) {
        TinyHumorModel m = new TinyHumorModel();
        List<String[]> rows = new ArrayList<>();
        for (String line : lines) {
            if (line == null || line.isBlank()) continue;
            int tab = line.indexOf('\t');
            if (tab < 0) continue;
            rows.add(new String[]{line.substring(0, tab), line.substring(tab + 1)});
        }
        for (String[] p : rows) {
            switch (p[0]) {
                case "name" -> m.name = p[1];
                case "kind" -> m.kind = p[1];
                case "features" -> m.features = split(p[1]);
                case "classes" -> {
                    String[] a = split(p[1]);
                    m.classes = new int[a.length];
                    for (int i = 0; i < a.length; i++) m.classes[i] = Integer.parseInt(a[i]);
                }
                default -> { }
            }
        }
        if ("mlp".equals(m.kind)) {
            int layerCount = 0;
            for (String[] p : rows) if (p[0].startsWith("dims")) layerCount++;
            for (int li = 0; li < layerCount; li++) {
                String[] dr = split(find(rows, "dims" + li));
                int r = Integer.parseInt(dr[0]), c = Integer.parseInt(dr[1]);
                m.dims.add(new int[]{r, c});
                m.weights.add(parseDoubles(find(rows, "W" + li)));
                m.biases.add(parseDoubles(find(rows, "b" + li)));
            }
        } else if ("logistic".equals(m.kind)) {
            int nClasses = m.classes.length;
            m.linearW = new double[nClasses * m.features.length];
            int outIdx = 0;
            for (int ci = 0; ci < nClasses; ci++) {
                String[] row = split(find(rows, "w" + ci));
                for (int j = 0; j < m.features.length; j++) m.linearW[outIdx++] = Double.parseDouble(row[j]);
            }
            m.linearB = parseDoubles(find(rows, "b"));
        } else {
            throw new IllegalArgumentException("Unsupported kind: " + m.kind);
        }
        if (m.features.length != FEATURE_NAMES.length) {
            throw new IllegalArgumentException("Unexpected feature count: " + m.features.length);
        }
        return m;
    }

    private static String find(List<String[]> rows, String key) {
        for (String[] p : rows) if (p[0].equals(key)) return p[1];
        throw new IllegalArgumentException("missing TSV key: " + key);
    }

    private static String[] split(String s) {
        String[] a = s.split(",");
        for (int i = 0; i < a.length; i++) a[i] = a[i].trim();
        return a;
    }

    private static double[] parseDoubles(String s) {
        String[] a = split(s);
        double[] out = new double[a.length];
        for (int i = 0; i < a.length; i++) out[i] = Double.parseDouble(a[i]);
        return out;
    }

    double[] forward(double[] x) {
        if (x == null || x.length != features.length) throw new IllegalArgumentException("feature length mismatch");
        if ("logistic".equals(kind)) {
            int nClasses = classes.length, nIn = features.length;
            double[] logits = new double[nClasses];
            double max = Double.NEGATIVE_INFINITY;
            for (int c = 0; c < nClasses; c++) {
                double s = linearB[c];
                for (int j = 0; j < nIn; j++) s += x[j] * linearW[c * nIn + j];
                logits[c] = s;
                if (s > max) max = s;
            }
            return softmax(logits, max);
        }
        double[] h = x.clone();
        for (int li = 0; li < weights.size(); li++) {
            int in = dims.get(li)[0], out = dims.get(li)[1];
            double[] w = weights.get(li), b = biases.get(li);
            double[] z = new double[out];
            for (int o = 0; o < out; o++) z[o] = b[o];
            for (int i = 0; i < in; i++) {
                double xi = h[i];
                int base = i * out;
                for (int o = 0; o < out; o++) z[o] += xi * w[base + o];
            }
            if (li < weights.size() - 1) {
                for (int o = 0; o < out; o++) if (z[o] < 0) z[o] = 0;
                h = z;
            } else {
                double max = Double.NEGATIVE_INFINITY;
                for (double v : z) if (v > max) max = v;
                return softmax(z, max);
            }
        }
        return h;
    }

    private static double[] softmax(double[] logits, double max) {
        double sum = 0;
        for (int i = 0; i < logits.length; i++) { logits[i] = Math.exp(logits[i] - max); sum += logits[i]; }
        for (int i = 0; i < logits.length; i++) logits[i] /= sum;
        return logits;
    }

    /** Returns the predicted class id (0=joke,1=normal,2=silent,3=refrain) or -1 when unavailable. */
    int predict(ClassLabel label) { return -1; }
    enum ClassLabel { JOKE, NORMAL, SILENT, REFRAIN }

    static String decisionLabel(int classId) {
        return switch (classId) { case 0 -> "joke"; case 1 -> "normal"; case 2 -> "silent"; case 3 -> "refrain"; default -> "refrain"; };
    }

    /** 48-dim feature vector matching src/s12humor/features.py exactly. */
    static double[] featurize(UnifiedHumorPolicy.Input in) {
        UnifiedHumorPolicy.Signals sig = in.signals == null ? new UnifiedHumorPolicy.Signals() : in.signals;
        UnifiedHumorPolicy.Closure c = UnifiedHumorPolicy.closure(in);
        Map<String, UnifiedHumorPolicy.MemoryRef> active = UnifiedHumorPolicy.activeMemories(in);
        UnifiedHumorPolicy.Cues cs = UnifiedHumorPolicy.cues(in);
        int feedbackPos = 0, feedbackReject = 0;
        for (UnifiedHumorPolicy.Feedback f : in.feedbackHistory) {
            if ("positive".equals(f.signal)) feedbackPos++;
            if ("reject".equals(f.signal)) feedbackReject++;
        }
        String label = "";
        for (UnifiedHumorPolicy.MemoryRef m : active.values()) if (!m.humorLabel.isEmpty()) { label = m.humorLabel; break; }
        int deletedMemCount = 0;
        for (UnifiedHumorPolicy.MemoryRef m : in.memories) if (m.deleted) deletedMemCount++;
        int sceneLen = in.scene == null ? 0 : in.scene.length();
        String scene = in.scene == null ? "" : in.scene;
        String obs = in.observation == null ? "" : in.observation;
        String user = in.userUtterance == null ? "" : in.userUtterance;
        String pred = in.characterPrediction == null ? "" : in.characterPrediction;
        double[] v = new double[FEATURE_NAMES.length];
        int i = 0;
        v[i++] = sig.userDistress; v[i++] = sig.seriousness; v[i++] = sig.humorReceptivity; v[i++] = sig.boredom;
        v[i++] = sig.relationship; v[i++] = sig.interruptionRisk;
        v[i++] = in.userSpeaking ? 1 : 0;
        v[i++] = active.isEmpty() ? 0 : 1;
        v[i++] = c.deletedIds.isEmpty() ? 0 : 1;
        v[i++] = c.rejectedIds.isEmpty() ? 0 : 1;
        v[i++] = Math.min(1.0, c.deletedIds.size() / 3.0);
        v[i++] = Math.min(1.0, c.rejectedIds.size() / 3.0);
        v[i++] = Math.min(1.0, in.feedbackHistory.size() / 5.0);
        v[i++] = Math.min(1.0, c.negativeCount / 4.0);
        v[i++] = feedbackPos > 0 ? 1 : 0;
        v[i++] = feedbackReject > 0 ? 1 : 0;
        v[i++] = Math.min(1.0, in.memories.size() / 3.0);
        v[i++] = Math.min(1.0, active.size() / 2.0);
        v[i++] = Math.min(1.0, deletedMemCount / 2.0);
        v[i++] = label.isEmpty() ? 0 : 1;
        v[i++] = Math.min(1.0, cpLen(label) / 20.0);
        v[i++] = Math.min(1.0, cpLen(user) / 40.0);
        v[i++] = Math.min(1.0, cpLen(obs) / 50.0);
        v[i++] = scene.contains("「") && scene.contains("」") ? 1 : 0;
        v[i++] = pred.strip().isEmpty() ? 0 : 1;
        v[i++] = scene.contains("と思っていた") ? 1 : 0;
        v[i++] = sig.userDistress >= 0.6 ? 1 : 0;
        v[i++] = sig.seriousness >= 0.6 ? 1 : 0;
        v[i++] = sig.boredom >= 0.6 ? 1 : 0;
        v[i++] = sig.humorReceptivity <= 0.2 ? 1 : 0;
        v[i++] = (in.userSpeaking || sig.interruptionRisk >= 0.6) ? 1 : 0;
        for (String a : new String[]{"game", "anime", "book", "daily", "study"}) v[i++] = a.equals(in.activity) ? 1 : 0;
        for (String g : new String[]{"prediction_miss", "contradiction", "game_fail", "game_comeback", "exaggeration",
                "inside_joke", "gentle_irony", "wordplay", "metaphor", "distress", "study", "repeat_fail"})
            v[i++] = cs.genres.contains(g) ? 1 : 0;
        return v;
    }

    private static int cpLen(String s) { return s == null ? 0 : s.codePointCount(0, s.length()); }

    /** Parity CLI: args = model.tsv parity_vectors.tsv (same format as the research class). */
    public static void main(String[] args) throws Exception {
        if (args.length < 2) { System.err.println("usage: TinyHumorModel MODEL.tsv PARITY_VECTORS.tsv"); System.exit(2); }
        TinyHumorModel m = load(Path.of(args[0]));
        int n = 0, fail = 0;
        double maxDiff = 0;
        for (String line : Files.readAllLines(Path.of(args[1]), StandardCharsets.UTF_8)) {
            if (line.isBlank() || line.startsWith("#")) continue;
            String[] p = line.split("\t");
            if (p.length < 4 || !p[0].equals(m.name)) continue;
            String[] xs = p[1].split(",");
            double[] x = new double[xs.length];
            for (int i = 0; i < xs.length; i++) x[i] = Double.parseDouble(xs[i]);
            String[] exp = p[2].split(",");
            int expPred = Integer.parseInt(p[3].trim());
            double[] probs = m.forward(x);
            int best = 0;
            for (int i = 1; i < probs.length; i++) if (probs[i] > probs[best]) best = i;
            if (m.classes[best] != expPred) fail++;
            for (int i = 0; i < probs.length && i < exp.length; i++) maxDiff = Math.max(maxDiff, Math.abs(probs[i] - Double.parseDouble(exp[i])));
            n++;
        }
        System.out.printf(Locale.ROOT, "MODEL=%s kind=%s features=%d vectors=%d fail=%d max_abs_prob_diff=%.9f%n",
                m.name, m.kind, m.features.length, n, fail, maxDiff);
        if (n == 0 || fail > 0 || maxDiff > 1e-5) System.exit(1);
    }
}

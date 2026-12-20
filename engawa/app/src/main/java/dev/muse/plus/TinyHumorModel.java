package dev.muse.plus;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;

/**
 * Pure-Java inference for the Stage 12 tiny humor judge (linear or MLP TSV exports, &lt;100 KB, no native
 * dependency). Ported from research/stage12-japanese-humor/android/TinyHumorModel.java. Missing or corrupt
 * assets fail closed to null so {@link UnifiedHumorPolicy} falls back to deterministic rules only.
 */
final class TinyHumorModel {
    static final String ASSET_LINEAR = "humor/linear_authored.tsv";
    static final String ASSET_MLP = "humor/mlp_authored.tsv";
    static final String[] FEATURES = {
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
    static final String[] DECISIONS = {"joke", "normal", "silent", "refrain"};

    final String name;
    final String kind;
    final String[] features;
    final int[] classes;
    private final List<double[]> weights = new ArrayList<>();
    private final List<double[]> biases = new ArrayList<>();
    private final List<int[]> dims = new ArrayList<>();
    private double[] linearW = new double[0];
    private double[] linearB = new double[0];

    private TinyHumorModel(String name, String kind, String[] features, int[] classes) {
        this.name = name; this.kind = kind; this.features = features; this.classes = classes;
    }

    static TinyHumorModel load(InputStream in) throws IOException {
        if (in == null) throw new IOException("missing humor model");
        List<String[]> rows = new ArrayList<>();
        try (BufferedReader reader = new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8))) {
            for (String line; (line = reader.readLine()) != null;) {
                if (line.isBlank() || line.startsWith("#")) continue;
                int tab = line.indexOf('\t');
                if (tab < 0) continue;
                rows.add(new String[]{line.substring(0, tab), line.substring(tab + 1)});
            }
        }
        String name = "", kind = "";
        String[] features = new String[0];
        int[] classes = new int[0];
        for (String[] p : rows) {
            switch (p[0]) {
                case "name" -> name = p[1].strip();
                case "kind" -> kind = p[1].strip();
                case "features" -> {
                    String[] a = p[1].split(",");
                    features = new String[a.length];
                    for (int i = 0; i < a.length; i++) features[i] = a[i].strip();
                }
                case "classes" -> {
                    String[] a = p[1].split(",");
                    classes = new int[a.length];
                    for (int i = 0; i < a.length; i++) classes[i] = Integer.parseInt(a[i].strip());
                }
                default -> { }
            }
        }
        if (features.length == 0 || classes.length == 0) throw new IOException("incomplete humor model");
        TinyHumorModel m = new TinyHumorModel(name, kind, features, classes);
        if ("mlp".equals(kind)) {
            int layerCount = 0;
            while (find(rows, "dims" + layerCount) != null) layerCount++;
            if (layerCount == 0) throw new IOException("mlp has no dims");
            for (int li = 0; li < layerCount; li++) {
                String[] dr = find(rows, "dims" + li).split(",");
                int r = Integer.parseInt(dr[0].strip()), c = Integer.parseInt(dr[1].strip());
                if (r <= 0 || c <= 0 || r > 256 || c > 256) throw new IOException("bad dims");
                m.dims.add(new int[]{r, c});
                double[] w = parseDoubles(find(rows, "W" + li));
                double[] b = parseDoubles(find(rows, "b" + li));
                if (w.length != r * c || b.length != c) throw new IOException("layer shape mismatch");
                m.weights.add(w);
                m.biases.add(b);
            }
            if (m.dims.get(0)[0] != features.length) throw new IOException("feature dim mismatch");
            if (m.dims.get(layerCount - 1)[1] != classes.length) throw new IOException("class dim mismatch");
        } else if ("logistic".equals(kind)) {
            int nClasses = classes.length;
            m.linearW = new double[nClasses * features.length];
            int outIdx = 0;
            for (int ci = 0; ci < nClasses; ci++) {
                double[] row = parseDoubles(find(rows, "w" + ci));
                if (row.length != features.length) throw new IOException("linear shape mismatch");
                for (int j = 0; j < features.length; j++) m.linearW[outIdx++] = row[j];
            }
            m.linearB = parseDoubles(find(rows, "b"));
            if (m.linearB.length != nClasses) throw new IOException("linear bias mismatch");
        } else {
            throw new IOException("unsupported humor model kind: " + kind);
        }
        return m;
    }

    /** Loads from an Android asset; returns null on any failure (caller uses rules-only fallback). */
    static TinyHumorModel loadAsset(android.content.Context context, String path) {
        if (context == null || path == null) return null;
        try (InputStream in = context.getAssets().open(path)) {
            return load(in);
        } catch (Exception missing) {
            return null;
        }
    }

    private static String find(List<String[]> rows, String key) {
        for (String[] p : rows) if (p[0].equals(key)) return p[1];
        return null;
    }

    private static double[] parseDoubles(String s) throws IOException {
        if (s == null) throw new IOException("missing model row");
        String[] a = s.split(",");
        double[] out = new double[a.length];
        for (int i = 0; i < a.length; i++) {
            out[i] = Double.parseDouble(a[i].strip());
            if (!Double.isFinite(out[i])) throw new IOException("non-finite weight");
        }
        return out;
    }

    int featureCount() { return features.length; }
    boolean supports(double[] x) { return x != null && x.length == features.length; }

    /** Returns class probabilities in {@link #classes} order (0=joke,1=normal,2=silent,3=refrain). */
    double[] forward(double[] x) {
        if (!supports(x)) return new double[]{0.25, 0.25, 0.25, 0.25};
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
            double[] p = new double[nClasses];
            double sum = 0;
            for (int c = 0; c < nClasses; c++) { p[c] = Math.exp(logits[c] - max); sum += p[c]; }
            for (int c = 0; c < nClasses; c++) p[c] /= sum;
            return p;
        }
        double[] h = x.clone();
        for (int li = 0; li < weights.size(); li++) {
            int in = dims.get(li)[0], out = dims.get(li)[1];
            double[] w = weights.get(li), b = biases.get(li);
            double[] z = new double[out];
            System.arraycopy(b, 0, z, 0, Math.min(b.length, out));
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
                double sum = 0;
                for (int o = 0; o < out; o++) { z[o] = Math.exp(z[o] - max); sum += z[o]; }
                for (int o = 0; o < out; o++) z[o] /= sum;
                return z;
            }
        }
        return new double[]{0.25, 0.25, 0.25, 0.25};
    }

    /** Argmax class index mapped through {@link #classes}. */
    int predictClass(double[] x) {
        double[] p = forward(x);
        int best = 0;
        for (int i = 1; i < p.length; i++) if (p[i] > p[best]) best = i;
        return classes[best];
    }

    /**
     * Model suggestion mapped to the policy decision vocabulary. Safety gates remain deterministic and always
     * take precedence in {@link UnifiedHumorPolicy}; this is only consulted after hard gates pass.
     */
    String suggest(double[] x, double minConfidence) {
        double[] p = forward(x);
        int best = 0;
        for (int i = 1; i < p.length; i++) if (p[i] > p[best]) best = i;
        if (p[best] < Math.max(0, Math.min(1, minConfidence))) return "";
        int cls = classes[best];
        return cls >= 0 && cls < DECISIONS.length ? DECISIONS[cls] : "";
    }
}

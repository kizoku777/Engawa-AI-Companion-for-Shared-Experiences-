import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/**
 * Pure-Java portable inference for Stage 12 tiny humor model exports (linear or MLP).
 * Zero external dependencies; research handoff artifact, not wired into the Android product.
 * TSV format is produced by src/s12humor/models.py StudentModel.export().
 */
public final class TinyHumorModel {
    String name = "";
    String kind = "";
    String[] features = new String[0];
    int[] classes = new int[0];
    // layers: each has rows x cols weights and bias length rows? We store W as [in][out] in sklearn,
    // TSV flattening is row-major over (in, out) because sklearn coefs_[i].reshape(-1).
    final List<double[]> weights = new ArrayList<>();
    final List<double[]> biases = new ArrayList<>();
    final List<int[]> dims = new ArrayList<>();
    double[] linearW = new double[0];
    double[] linearB = new double[0];

    static TinyHumorModel load(Path tsv) throws IOException {
        TinyHumorModel m = new TinyHumorModel();
        List<String[]> rows = new ArrayList<>();
        for (String line : Files.readAllLines(tsv, StandardCharsets.UTF_8)) {
            if (line.isBlank()) continue;
            int tab = line.indexOf('\t');
            if (tab < 0) continue;
            rows.add(new String[]{line.substring(0, tab), line.substring(tab + 1)});
        }
        for (String[] p : rows) {
            switch (p[0]) {
                case "name" -> m.name = p[1];
                case "kind" -> m.kind = p[1];
                case "features" -> m.features = p[1].split(",");
                case "classes" -> {
                    String[] a = p[1].split(",");
                    m.classes = new int[a.length];
                    for (int i = 0; i < a.length; i++) m.classes[i] = Integer.parseInt(a[i].trim());
                }
                default -> { }
            }
        }
        if ("mlp".equals(m.kind)) {
            int layerCount = 0;
            for (String[] p : rows) if (p[0].startsWith("dims")) layerCount++;
            for (int li = 0; li < layerCount; li++) {
                String[] dr = find(rows, "dims" + li).split(",");
                int r = Integer.parseInt(dr[0].trim()), c = Integer.parseInt(dr[1].trim());
                m.dims.add(new int[]{r, c});
                m.weights.add(parseDoubles(find(rows, "W" + li)));
                m.biases.add(parseDoubles(find(rows, "b" + li)));
            }
        } else if ("logistic".equals(m.kind)) {
            int nClasses = m.classes.length;
            m.linearW = new double[nClasses * m.features.length];
            int outIdx = 0;
            for (int ci = 0; ci < nClasses; ci++) {
                String[] row = parseStrings(find(rows, "w" + ci));
                for (int j = 0; j < m.features.length; j++) m.linearW[outIdx++] = Double.parseDouble(row[j]);
            }
            m.linearB = parseDoubles(find(rows, "b"));
        } else {
            throw new IllegalArgumentException("Unsupported kind: " + m.kind);
        }
        return m;
    }

    private static String find(List<String[]> rows, String key) {
        for (String[] p : rows) if (p[0].equals(key)) return p[1];
        throw new IllegalArgumentException("missing TSV key: " + key);
    }

    private static String[] parseStrings(String s) {
        String[] a = s.split(",");
        for (int i = 0; i < a.length; i++) a[i] = a[i].trim();
        return a;
    }

    private static double[] parseDoubles(String s) {
        String[] a = parseStrings(s);
        double[] out = new double[a.length];
        for (int i = 0; i < a.length; i++) out[i] = Double.parseDouble(a[i]);
        return out;
    }

    /** Returns class probabilities in self.classes order and argmax class index (0-based among classes). */
    double[] forward(double[] x) {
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
            for (int o = 0; o < out; o++) z[o] = b[o];
            // w flattened row-major as [in][out]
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
        return h;
    }

    /** Parity check TSV: model \t features(csv) \t probs(csv) \t predClass. */
    public static void main(String[] args) throws Exception {
        if (args.length < 2) {
            System.err.println("usage: TinyHumorModel MODEL.tsv PARITY_VECTORS.tsv");
            System.exit(2);
        }
        TinyHumorModel m = TinyHumorModel.load(Path.of(args[0]));
        int n = 0, fail = 0;
        double maxDiff = 0;
        for (String line : Files.readAllLines(Path.of(args[1]), StandardCharsets.UTF_8)) {
            if (line.isBlank() || line.startsWith("#")) continue;
            String[] p = line.split("\t");
            if (p.length < 4 || !p[0].equals(m.name)) continue;
            String[] xs = p[1].split(",");
            double[] x = new double[xs.length];
            for (int i = 0; i < xs.length; i++) x[i] = Double.parseDouble(xs[i]);
            String[] expProbs = p[2].split(",");
            int expPred = Integer.parseInt(p[3].trim());
            double[] probs = m.forward(x);
            int best = 0;
            for (int i = 1; i < probs.length; i++) if (probs[i] > probs[best]) best = i;
            int pred = m.classes[best];
            for (int i = 0; i < probs.length && i < expProbs.length; i++) {
                maxDiff = Math.max(maxDiff, Math.abs(probs[i] - Double.parseDouble(expProbs[i])));
            }
            if (pred != expPred) fail++;
            n++;
        }
        System.out.printf(java.util.Locale.ROOT,
                "MODEL=%s kind=%s features=%d vectors=%d fail=%d max_abs_prob_diff=%.9f%n",
                m.name, m.kind, m.features.length, n, fail, maxDiff);
        if (n == 0 || fail > 0 || maxDiff > 1e-5) System.exit(1);
    }
}

package dev.muse.research.emotionpolicy;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.text.Normalizer;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * Pure-Java standalone inference for the exported EPM1 int8 MLP emotion policy.
 * Zero network, zero Android framework dependency, zero image data. It returns only
 * the 18 existing PSD presets and their existing motions.
 *
 * <p>Android integration is intentionally NOT performed by this research branch; see
 * ANTIGRAVITY_INTEGRATION_HANDOFF.md for the handoff contract.</p>
 */
public final class EmotionPolicyRuntime {
    private static final String[] HEAD_ORDER = {"preset", "emotion", "target", "mode", "continuity", "intensity", "abstain"};
    private static final int DENSE_DIM = 151;

    private static final class Head {
        final int classes;
        final byte[] qW;      // [hidden, classes]
        final float[] scale;  // [classes]
        final float[] bias;   // [classes]
        Head(int classes, byte[] qW, float[] scale, float[] bias) {
            this.classes = classes; this.qW = qW; this.scale = scale; this.bias = bias;
        }
    }

    private final int nSparse;
    private final int denseDim;
    private final int hidden;
    private final byte[] qHashed; // [nSparse, hidden]
    private final byte[] qDense;  // [denseDim, hidden]
    private final float[] w1Scale;
    private final float[] b1;
    private final Map<String, Head> heads;
    private final Map<String, String[]> classes;

    private EmotionPolicyRuntime(int nSparse, int denseDim, int hidden, byte[] qHashed, byte[] qDense,
                                 float[] w1Scale, float[] b1, Map<String, Head> heads, Map<String, String[]> classes) {
        this.nSparse = nSparse; this.denseDim = denseDim; this.hidden = hidden;
        this.qHashed = qHashed; this.qDense = qDense; this.w1Scale = w1Scale; this.b1 = b1;
        this.heads = heads; this.classes = classes;
    }

    public static EmotionPolicyRuntime load(Path dir) throws IOException {
        byte[] meta = Files.readAllBytes(dir.resolve("runtime.txt"));
        byte[] bin = Files.readAllBytes(dir.resolve("model.bin"));
        return fromBytes(meta, bin);
    }

    public static EmotionPolicyRuntime load(InputStream metaIn, InputStream binIn) throws IOException {
        return fromBytes(readAll(metaIn), readAll(binIn));
    }

    private static byte[] readAll(InputStream in) throws IOException {
        ByteArrayOutputStream bos = new ByteArrayOutputStream();
        byte[] buf = new byte[8192];
        int n;
        while ((n = in.read(buf)) > 0) bos.write(buf, 0, n);
        return bos.toByteArray();
    }

    private static EmotionPolicyRuntime fromBytes(byte[] metaBytes, byte[] bin) throws IOException {
        Map<String, String> props = new HashMap<>();
        for (String line : new String(metaBytes, StandardCharsets.UTF_8).split("\\r?\\n")) {
            int eq = line.indexOf('=');
            if (eq > 0) props.put(line.substring(0, eq), line.substring(eq + 1));
        }
        int nSparse = Integer.parseInt(props.get("n_sparse"));
        int denseDim = Integer.parseInt(props.get("dense_dim"));
        int hidden = Integer.parseInt(props.get("hidden"));
        if (denseDim != DENSE_DIM) throw new IOException("Unexpected dense_dim " + denseDim);
        Map<String, String[]> classes = new LinkedHashMap<>();
        for (String h : new String[]{"preset", "emotion", "target", "mode", "continuity"}) {
            String v = props.get("classes_" + h);
            if (v == null) throw new IOException("Missing classes_" + h);
            classes.put(h, v.split(",", -1));
        }
        ByteBuffer bb = ByteBuffer.wrap(bin).order(ByteOrder.LITTLE_ENDIAN);
        byte[] magic = new byte[4];
        bb.get(magic);
        if (!"EPM1".equals(new String(magic, StandardCharsets.US_ASCII))) throw new IOException("Bad magic");
        int version = bb.getInt(); int n = bb.getInt(); int d = bb.getInt(); int h = bb.getInt(); int nHeads = bb.getInt();
        if (version != 1 || n != nSparse || d != denseDim || h != hidden) throw new IOException("Header mismatch");
        Map<String, Integer> headSizes = new LinkedHashMap<>();
        for (int i = 0; i < nHeads; i++) {
            int ln = bb.getInt();
            byte[] nb = new byte[ln]; bb.get(nb);
            String name = new String(nb, StandardCharsets.UTF_8);
            int c = bb.getInt();
            headSizes.put(name, c);
        }
        byte[] qHashed = new byte[nSparse * hidden];
        bb.get(qHashed);
        byte[] qDense = new byte[denseDim * hidden];
        bb.get(qDense);
        float[] w1Scale = readFloats(bb, hidden);
        float[] b1 = readFloats(bb, hidden);
        Map<String, Head> heads = new LinkedHashMap<>();
        for (String name : HEAD_ORDER) {
            Integer cObj = headSizes.get(name);
            if (cObj == null) continue;
            int c = cObj;
            byte[] qW = new byte[hidden * c];
            bb.get(qW);
            float[] sc = readFloats(bb, c);
            float[] bias = readFloats(bb, c);
            heads.put(name, new Head(c, qW, sc, bias));
        }
        if (bb.hasRemaining()) throw new IOException("Trailing bytes: " + bb.remaining());
        return new EmotionPolicyRuntime(nSparse, denseDim, hidden, qHashed, qDense, w1Scale, b1, heads, classes);
    }

    private static float[] readFloats(ByteBuffer bb, int n) {
        float[] out = new float[n];
        for (int i = 0; i < n; i++) out[i] = bb.getFloat();
        return out;
    }

    // ---- Runtime-visible feature extraction (must stay in sync with scripts/features.py) ----
    static float[] extractDense(PolicyInput in) {
        String user = nz(in.userUtterance);
        String ch = nz(in.characterUtterance);
        String sit = nz(in.situation);
        String act = nz(in.activity);
        String occ = nz(in.occDominant);
        String prev = nz(in.prevPreset);
        String humor = nz(in.humorMode);
        double persona = in.personaExpressiveness;
        double[] scalars = {
                in.moodValence, in.moodArousal, in.moodEnergy, in.moodSleepiness,
                in.occIntensity, in.occSecondaryIntensity, in.continuityAfterglow, in.confidence,
                Math.min(in.silenceMs, 120000.0) / 120000.0,
                Math.min(in.prevRepeatCount, 5.0) / 5.0,
                Math.min(in.turnIndex, 6.0) / 6.0,
                persona, in.familiarity, in.sharedHistoryValence, persona - 1.0,
                Math.log1p(cpLen(user)) / 6.0, Math.log1p(cpLen(ch)) / 6.0, Math.log1p(cpLen(sit)) / 6.0,
                nz(in.sharedHistoryNote).isEmpty() ? 0.0 : 1.0,
                in.recentTurnCount > 0 ? 1.0 : 0.0,
                user.isEmpty() ? 0.0 : 1.0,
                ch.isEmpty() ? 0.0 : 1.0,
                persona <= 0.78 ? 1.0 : 0.0,
                persona >= 1.22 ? 1.0 : 0.0,
        };
        double[] flags = {
                in.contested ? 1.0 : 0.0, in.topicChanged ? 1.0 : 0.0, in.userDistress ? 1.0 : 0.0,
                in.duplicateEvidence ? 1.0 : 0.0,
                "joke".equals(humor) ? 1.0 : 0.0, "irony".equals(humor) ? 1.0 : 0.0,
                "tsukkomi".equals(humor) ? 1.0 : 0.0, in.humorSerious ? 1.0 : 0.0,
                (in.duplicateEvidence || in.topicChanged) ? 1.0 : 0.0,
        };
        float[] out = new float[DENSE_DIM];
        int p = 0;
        for (double v : scalars) out[p++] = (float) v;
        for (double v : flags) out[p++] = (float) v;
        for (String a : FeatureConstants.ACTIVITIES) out[p++] = a.equals(act) ? 1f : 0f;
        for (String o : FeatureConstants.OCC) out[p++] = o.equals(occ) ? 1f : 0f;
        for (String pr : FeatureConstants.PREV_PRESETS) out[p++] = pr.equals(prev) ? 1f : 0f;
        for (String[] keys : FeatureConstants.CUES) out[p++] = containsAny(ch, keys) ? 1f : 0f;
        for (String[] keys : FeatureConstants.CUES) out[p++] = containsAny(user, keys) ? 1f : 0f;
        if (p != DENSE_DIM) throw new IllegalStateException("dense feature length " + p);
        return out;
    }

    private static String nz(String s) { return s == null ? "" : s; }

    private static int cpLen(String s) { return s.codePointCount(0, s.length()); }

    private static boolean containsAny(String text, String[] keys) {
        if (text.isEmpty()) return false;
        for (String k : keys) if (!k.isEmpty() && text.contains(k)) return true;
        return false;
    }

    private static final class Sparse {
        final int[] idx;
        final float[] val;
        Sparse(int[] idx, float[] val) { this.idx = idx; this.val = val; }
    }

    private static String normalize(String text) {
        String t = Normalizer.normalize(nz(text), Normalizer.Form.NFKC).toLowerCase(Locale.ROOT);
        StringBuilder sb = new StringBuilder(t.length());
        for (int i = 0; i < t.length(); ) {
            int cp = t.codePointAt(i);
            if (!Character.isWhitespace(cp)) sb.appendCodePoint(cp);
            i += Character.charCount(cp);
        }
        return sb.toString();
    }

    private static int fnv1a32(String gram) {
        byte[] bytes = gram.getBytes(StandardCharsets.UTF_8);
        int h = 0x811c9dc5;
        for (byte b : bytes) {
            h ^= (b & 0xff);
            h *= 0x01000193;
        }
        return h;
    }

    private Sparse hashedSparse(PolicyInput in) {
        HashMap<Integer, Integer> counts = new HashMap<>();
        for (String raw : new String[]{nz(in.userUtterance), nz(in.characterUtterance), nz(in.situation)}) {
            String s = normalize(raw);
            int[] cps = s.codePoints().toArray();
            int L = cps.length;
            for (int n = 1; n <= 3; n++) {
                if (L < n) continue;
                for (int i = 0; i + n <= L; i++) {
                    String gram = new String(cps, i, n);
                    int h = fnv1a32(gram);
                    counts.merge(h, 1, Integer::sum);
                }
            }
        }
        HashMap<Integer, Float> buckets = new HashMap<>();
        double logFactor = 0.35;
        for (Map.Entry<Integer, Integer> e : counts.entrySet()) {
            int idx = (int) (Integer.toUnsignedLong(e.getKey()) % (long) nSparse);
            float v = (float) (Math.log1p(e.getValue()) * logFactor);
            buckets.merge(idx, v, Float::sum);
        }
        int[] idxs = new int[buckets.size()];
        float[] vals = new float[buckets.size()];
        int k = 0;
        for (Map.Entry<Integer, Float> e : buckets.entrySet()) { idxs[k] = e.getKey(); vals[k] = e.getValue(); k++; }
        return new Sparse(idxs, vals);
    }

    private float[] hidden(float[] dense, Sparse sparse) {
        float[] acc = new float[hidden];
        for (int d = 0; d < denseDim; d++) {
            float xv = dense[d];
            if (xv == 0f) continue;
            int base = d * hidden;
            for (int j = 0; j < hidden; j++) acc[j] += xv * qDense[base + j];
        }
        for (int k = 0; k < sparse.idx.length; k++) {
            float v = sparse.val[k];
            if (v == 0f) continue;
            int base = sparse.idx[k] * hidden;
            for (int j = 0; j < hidden; j++) acc[j] += v * qHashed[base + j];
        }
        float[] h = new float[hidden];
        for (int j = 0; j < hidden; j++) {
            float z = acc[j] * w1Scale[j] + b1[j];
            h[j] = z > 0f ? z : 0f;
        }
        return h;
    }

    private double[] logits(String name, float[] h) {
        Head hd = heads.get(name);
        if (hd == null) throw new IllegalStateException("Missing head " + name);
        double[] z = new double[hd.classes];
        for (int c = 0; c < hd.classes; c++) {
            double acc = 0.0;
            for (int j = 0; j < hidden; j++) acc += h[j] * hd.qW[j * hd.classes + c];
            z[c] = acc * hd.scale[c] + hd.bias[c];
        }
        return z;
    }

    private static int argmax(double[] z) {
        int best = 0;
        for (int i = 1; i < z.length; i++) if (z[i] > z[best]) best = i;
        return best;
    }

    private static double sigmoid(double x) {
        if (x < -30) x = -30; else if (x > 30) x = 30;
        return 1.0 / (1.0 + Math.exp(-x));
    }

    public PolicyDecision predict(PolicyInput in) {
        float[] dense = extractDense(in);
        Sparse sp = hashedSparse(in);
        float[] h = hidden(dense, sp);
        double[] presetLogits = logits("preset", h);
        int presetIdx = argmax(presetLogits);
        double maxLogit = presetLogits[presetIdx];
        double sumExp = 0.0;
        for (double z : presetLogits) sumExp += Math.exp(z - maxLogit);
        double presetProb = 1.0 / sumExp;
        String[] presetClasses = classes.get("preset");
        String preset = presetClasses[presetIdx];
        String emotion = classes.get("emotion")[argmax(logits("emotion", h))];
        String target = classes.get("target")[argmax(logits("target", h))];
        String mode = classes.get("mode")[argmax(logits("mode", h))];
        String continuity = classes.get("continuity")[argmax(logits("continuity", h))];
        double intensity = sigmoid(logits("intensity", h)[0]);
        double abstainProb = sigmoid(logits("abstain", h)[0]);
        double confidence = Math.min(1.0, Math.max(0.0, presetProb * (1.0 - abstainProb) + 0.05));
        return new PolicyDecision(preset, FeatureConstants.motionOf(preset), emotion, intensity, target, mode,
                continuity, abstainProb >= 0.5, confidence, abstainProb, presetProb);
    }
}

package dev.muse.research.a8;

import java.io.BufferedReader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/**
 * Stage A8 Android integration candidate: pure-Java inference for the 20-head
 * MLP (24 numeric observable features -> 64 -> 64 -> task heads).
 * Research candidate only; weights exported from stage_a8_gpu/results/gpu model.
 * No Android framework imports so host JVM parity can be verified.
 */
public final class A8MlpRuntime {
    public static final int IN = 24, H1 = 64, H2 = 64, NTASK = 20;
    private final float[][] w1, w2;
    private final float[][][] headsW;
    private final float[] b1, b2;
    private final float[][] headsB;
    private final int[] headOut;
    public A8MlpRuntime(Path weightsFile) throws Exception {
        List<float[][]> mats = new ArrayList<>(); List<float[]> biases = new ArrayList<>(); List<Integer> dims = new ArrayList<>();
        // format: MAT name rows cols / B ... / rows of W ...; heads similarly
        List<String> lines = Files.readAllLines(weightsFile, StandardCharsets.UTF_8);
        int i = 0; List<float[]> allB = new ArrayList<>(); List<float[][]> allW = new ArrayList<>(); List<Integer> allRows = new ArrayList<>();
        while (i < lines.size()) {
            String ln = lines.get(i++).trim();
            if (ln.isEmpty()) continue;
            if (ln.startsWith("MAT ") || ln.startsWith("HEAD ")) {
                String[] p = ln.split(" "); int rows = Integer.parseInt(p[p.length-2]); int cols = Integer.parseInt(p[p.length-1]);
                String bl = lines.get(i++).trim(); if (!bl.startsWith("B ")) throw new RuntimeException("bias expected");
                float[] b = parseFloats(bl.substring(2), rows); allB.add(b); allRows.add(rows);
                float[][] w = new float[rows][cols];
                for (int r = 0; r < rows; r++) {
                    String wl = lines.get(i++).trim(); if (!wl.startsWith("W ")) throw new RuntimeException("weight row expected");
                    w[r] = parseFloats(wl.substring(2), cols);
                }
                allW.add(w);
            }
        }
        if (allW.size() != 2 + NTASK) throw new RuntimeException("unexpected matrices: " + allW.size());
        w1 = allW.get(0); b1 = allB.get(0); w2 = allW.get(1); b2 = allB.get(1);
        headsW = new float[NTASK][][]; headsB = new float[NTASK][]; headOut = new int[NTASK];
        for (int t = 0; t < NTASK; t++) { headsW[t] = allW.get(2 + t); headsB[t] = allB.get(2 + t); headOut[t] = headsW[t].length; }
    }
    private static float[] parseFloats(String s, int n) {
        String[] p = s.trim().split("\\s+"); if (p.length != n) throw new RuntimeException("expected " + n + " floats, got " + p.length);
        float[] a = new float[n]; for (int i = 0; i < n; i++) a[i] = Float.parseFloat(p[i]); return a;
    }
    public int[] predict(float[] x) {
        if (x.length != IN) throw new IllegalArgumentException("features");
        float[] h1 = new float[H1], h2 = new float[H2];
        for (int o = 0; o < H1; o++) { float z = b1[o]; for (int k = 0; k < IN; k++) z += x[k] * w1[o][k]; h1[o] = Math.max(0f, z); }
        for (int o = 0; o < H2; o++) { float z = b2[o]; for (int k = 0; k < H1; k++) z += h1[k] * w2[o][k]; h2[o] = Math.max(0f, z); }
        int[] out = new int[NTASK];
        for (int t = 0; t < NTASK; t++) {
            float best = -Float.MAX_VALUE; int bi = 0;
            float[] b = headsB[t]; float[][] w = headsW[t];
            for (int c = 0; c < b.length; c++) { float z = b[c]; float[] row = w[c]; for (int k = 0; k < H2; k++) z += h2[k] * row[k]; if (z > best) { best = z; bi = c; } }
            out[t] = bi;
        }
        return out;
    }
    public static void main(String[] args) throws Exception {
        Path weights = Path.of(args[0]); Path vec = Path.of(args[1]);
        long tl0 = System.nanoTime(); A8MlpRuntime rt = new A8MlpRuntime(weights); double loadMs = (System.nanoTime() - tl0) / 1e6;
        List<float[]> xs = new ArrayList<>(); List<int[]> exp = new ArrayList<>();
        for (String ln : Files.readAllLines(vec, StandardCharsets.UTF_8)) {
            if (ln.trim().isEmpty()) continue; String[] p = ln.split("\t"); float[] x = new float[IN]; int[] e = new int[NTASK];
            for (int i = 0; i < IN; i++) x[i] = Float.parseFloat(p[i]);
            for (int i = 0; i < NTASK; i++) e[i] = Integer.parseInt(p[IN + i]);
            xs.add(x); exp.add(e);
        }
        int[][] got = new int[xs.size()][]; int ok = 0, total = 0;
        for (int i = 0; i < xs.size(); i++) { got[i] = rt.predict(xs.get(i)); for (int t = 0; t < NTASK; t++) { total++; if (got[i][t] == exp.get(i)[t]) ok++; } }
        List<Double> lat = new ArrayList<>();
        for (int rep = 0; rep < 200; rep++) for (float[] x : xs) { long t0 = System.nanoTime(); rt.predict(x); lat.add((System.nanoTime() - t0) / 1e6); }
        lat.sort(Double::compare);
        double p50 = lat.get(lat.size()/2), p95 = lat.get((int)(lat.size()*0.95)), p99 = lat.get((int)(lat.size()*0.99));
        String out = String.format(Locale.ROOT, "{\n  \"schema\": \"engawa-a8-android-mlp-parity-v1\",\n  \"runtime\": \"host-JVM Java %s (NOT Android device)\",\n  \"vectors\": %d,\n  \"task_predictions\": %d,\n  \"agree\": %d,\n  \"agreement\": %.4f,\n  \"load_ms_host\": %.3f,\n  \"inference_all20heads_p50_ms_host\": %.4f,\n  \"p95_ms\": %.4f,\n  \"p99_ms\": %.4f,\n  \"weights_bytes\": %d\n}\n",
                System.getProperty("java.version"), xs.size(), total, ok, (double) ok / total, loadMs, p50, p95, p99, Files.size(weights));
        System.out.print(out);
        if (args.length > 2) Files.writeString(Path.of(args[2]), out, StandardCharsets.UTF_8);
    }
}

package dev.engawa.stage4;

import java.lang.management.GarbageCollectorMXBean;
import java.lang.management.ManagementFactory;
import java.util.Arrays;

/**
 * Phase 8: Android-Canvas-portable Stage 4 performance & memory benchmark (zero per-frame allocation).
 * Simulates 30-minute and 2-hour sessions at 30FPS and 60FPS (+ low-power mode) using preallocated
 * vertex buffers compatible with android.graphics.Canvas.drawBitmapMesh().
 */
public final class Stage4AndroidPerfBench {
    // Preallocated mesh buffers (zero per-frame GC pressure!)
    private static final float[] TORSO_XS = {146f, 225f, 309f, 385f, 446f};
    private static final float[] TORSO_YS = {266f, 320f, 378f, 434f, 488f};
    private final float[] torsoVerts = new float[5 * 5 * 2]; // 50 floats for drawBitmapMesh(4, 4, verts, ...)
    private final float[] earLVerts = new float[3 * 3 * 2];  // 18 floats for drawBitmapMesh(2, 2, verts, ...)
    private final float[] earRVerts = new float[3 * 3 * 2];  // 18 floats

    // Constrained spring state (primitive arrays -> zero object allocation)
    private final double[] sv = new double[16];
    private final double[] svel = new double[16];
    private final double[] sacc = new double[16];
    private final double[] stgt = new double[16];

    private long totalTriangles = 0;
    private long totalInversions = 0;
    private double minAreaRatio = 1.0;
    private double maxAreaRatio = 1.0;

    private static double clamp(double v, double lo, double hi) {
        return v < lo ? lo : Math.min(v, hi);
    }

    private static float triArea2(float ax, float ay, float bx, float by, float cx, float cy) {
        return (bx - ax) * (cy - ay) - (by - ay) * (cx - ax);
    }

    private void stepSprings(double dt, boolean constrained) {
        for (int i = 0; i < 16; i++) {
            double k = (i < 6) ? 56.0 : 74.0;
            double d = (i < 6) ? 15.0 : 17.5;
            double desired = (stgt[i] - sv[i]) * k - svel[i] * d;
            if (constrained) {
                desired = clamp(desired, -220.0, 220.0);
                double maxDa = 3200.0 * dt;
                sacc[i] = clamp(desired, sacc[i] - maxDa, sacc[i] + maxDa);
                svel[i] = clamp(svel[i] + sacc[i] * dt, -36.0, 36.0);
            } else {
                sacc[i] = desired;
                svel[i] += desired * dt;
            }
            sv[i] += svel[i] * dt;
        }
    }

    private void buildTorsoMesh(float swayX, float bobY, float breath, float tiltDeg) {
        float tiltRad = (float) (tiltDeg * Math.PI / 180.0);
        int idx = 0;
        for (int r = 0; r < 5; r++) {
            float v = (TORSO_YS[4] - TORSO_YS[r]) / (TORSO_YS[4] - TORSO_YS[0]);
            float vs = v * v * (3f - 2f * v);
            float chest = (float) (Math.sin(Math.PI * v) * 0.012 * breath);
            float rot = tiltRad * vs * 0.35f;
            float cosR = (float) Math.cos(rot), sinR = (float) Math.sin(rot);
            for (int c = 0; c < 5; c++) {
                float rx = (TORSO_XS[c] - 309f) * (1f + chest);
                float ry = TORSO_YS[r] - 487f;
                torsoVerts[idx++] = 309f + rx * cosR - ry * sinR + swayX * vs * 0.65f;
                torsoVerts[idx++] = 487f + rx * sinR + ry * cosR + bobY * vs * 0.55f;
            }
        }
        // Check all 32 triangles for inversion and local area ratio
        for (int r = 0; r < 4; r++) {
            for (int c = 0; c < 4; c++) {
                int i00 = (r * 5 + c) * 2, i10 = (r * 5 + c + 1) * 2;
                int i01 = ((r + 1) * 5 + c) * 2, i11 = ((r + 1) * 5 + c + 1) * 2;
                float restA = (TORSO_XS[c + 1] - TORSO_XS[c]) * (TORSO_YS[r + 1] - TORSO_YS[r]);
                float a1 = triArea2(torsoVerts[i00], torsoVerts[i00 + 1], torsoVerts[i10], torsoVerts[i10 + 1], torsoVerts[i11], torsoVerts[i11 + 1]);
                float a2 = triArea2(torsoVerts[i00], torsoVerts[i00 + 1], torsoVerts[i11], torsoVerts[i11 + 1], torsoVerts[i01], torsoVerts[i01 + 1]);
                totalTriangles += 2;
                if (a1 <= 0f || a2 <= 0f) totalInversions++;
                double j1 = a1 / restA, j2 = a2 / restA;
                if (j1 < minAreaRatio) minAreaRatio = j1;
                if (j2 < minAreaRatio) minAreaRatio = j2;
                if (j1 > maxAreaRatio) maxAreaRatio = j1;
                if (j2 > maxAreaRatio) maxAreaRatio = j2;
            }
        }
    }

    private void buildEarMesh(float[] out, float x0, float y0, float x1, float y1, float px, float py, float deg, float perk) {
        float[] xs = {x0, (x0 + x1) * 0.5f, x1};
        float[] ys = {y0, y0 + (y1 - y0) * 0.52f, y1};
        float rad = (float) (clamp(deg, -18, 16) * Math.PI / 180.0);
        int idx = 0;
        for (int r = 0; r < 3; r++) {
            float v = (ys[2] - ys[r]) / (ys[2] - ys[0]);
            float a = rad * (0.25f + 0.75f * v);
            float cosA = (float) Math.cos(a), sinA = (float) Math.sin(a);
            float sc = 1f + (perk - 1f) * v;
            for (int c = 0; c < 3; c++) {
                float rx = xs[c] - px;
                float ry = (ys[r] - py) * sc;
                out[idx++] = px + rx * cosA - ry * sinA;
                out[idx++] = py + rx * sinA + ry * cosA;
            }
        }
        for (int r = 0; r < 2; r++) {
            for (int c = 0; c < 2; c++) {
                int i00 = (r * 3 + c) * 2, i10 = (r * 3 + c + 1) * 2;
                int i01 = ((r + 1) * 3 + c) * 2, i11 = ((r + 1) * 3 + c + 1) * 2;
                float restA = (xs[c + 1] - xs[c]) * (ys[r + 1] - ys[r]);
                float a1 = triArea2(out[i00], out[i00 + 1], out[i10], out[i10 + 1], out[i11], out[i11 + 1]);
                float a2 = triArea2(out[i00], out[i00 + 1], out[i11], out[i11 + 1], out[i01], out[i01 + 1]);
                totalTriangles += 2;
                if (a1 <= 0f || a2 <= 0f) totalInversions++;
                double j1 = a1 / restA, j2 = a2 / restA;
                if (j1 < minAreaRatio) minAreaRatio = j1;
                if (j2 < minAreaRatio) minAreaRatio = j2;
                if (j1 > maxAreaRatio) maxAreaRatio = j1;
                if (j2 > maxAreaRatio) maxAreaRatio = j2;
            }
        }
    }

    private static long gcCount() {
        long c = 0;
        for (GarbageCollectorMXBean b : ManagementFactory.getGarbageCollectorMXBeans()) {
            long x = b.getCollectionCount();
            if (x > 0) c += x;
        }
        return c;
    }

    private static void runCase(String name, boolean stage4, int minutes, int fps, boolean lowPower) {
        Stage4AndroidPerfBench bench = new Stage4AndroidPerfBench();
        int frames = minutes * 60 * fps;
        double dt = 1.0 / fps;
        // JIT warmup
        for (int i = 0; i < 3000; i++) {
            bench.stgt[0] = Math.sin(i * 0.05) * 6.0;
            bench.stepSprings(dt, stage4);
            if (stage4) {
                bench.buildTorsoMesh((float) bench.sv[0], (float) bench.sv[1], 0.5f, (float) bench.sv[2]);
                bench.buildEarMesh(bench.earLVerts, 182, 56, 272, 162, 242, 134, -6f, 1.03f);
                bench.buildEarMesh(bench.earRVerts, 336, 56, 414, 162, 354, 132, 6f, 1.03f);
            }
        }
        bench.totalTriangles = 0; bench.totalInversions = 0; bench.minAreaRatio = 1.0; bench.maxAreaRatio = 1.0;

        // Sample every Nth frame for percentile array (up to 60k samples)
        int stride = Math.max(1, frames / 60000);
        long[] samples = new long[(frames + stride - 1) / stride];
        int si = 0;
        long gcBefore = gcCount();
        long memBefore = Runtime.getRuntime().totalMemory() - Runtime.getRuntime().freeMemory();
        long tStart = System.nanoTime();

        for (int f = 0; f < frames; f++) {
            double t = f * dt;
            if (f % (fps * 3) == 0) {
                // Periodic action/emotion target shifts
                bench.stgt[0] = Math.sin(t * 0.7) * (lowPower ? 4.5 : 8.0);
                bench.stgt[1] = Math.cos(t * 0.5) * (lowPower ? 3.5 : 6.0);
                bench.stgt[2] = Math.sin(t * 0.3) * (lowPower ? 4.0 : 7.0);
                bench.stgt[3] = Math.cos(t * 0.9) * 8.0;
                bench.stgt[4] = Math.sin(t * 1.1) * 1.0;
            }
            long t0 = System.nanoTime();
            bench.stepSprings(dt, stage4);
            if (stage4) {
                float breath = (float) Math.sin(t * 2.1);
                bench.buildTorsoMesh((float) bench.sv[0], (float) bench.sv[1], breath, (float) bench.sv[2]);
                if (!lowPower || (f & 1) == 0) {
                    float earDeg = (float) (bench.sv[4] * 9.5);
                    bench.buildEarMesh(bench.earLVerts, 182, 56, 272, 162, 242, 134, -earDeg, 1.02f);
                    bench.buildEarMesh(bench.earRVerts, 336, 56, 414, 162, 354, 132, earDeg, 1.02f);
                }
            }
            long elapsed = System.nanoTime() - t0;
            if (f % stride == 0 && si < samples.length) samples[si++] = elapsed;
        }
        long totalNs = System.nanoTime() - tStart;
        long gcDelta = gcCount() - gcBefore;
        long memAfter = Runtime.getRuntime().totalMemory() - Runtime.getRuntime().freeMemory();

        Arrays.sort(samples, 0, si);
        double meanUs = (totalNs / 1000.0) / frames;
        double p50Us = samples[si / 2] / 1000.0;
        double p95Us = samples[(int) (si * 0.95)] / 1000.0;
        double p99Us = samples[(int) (si * 0.99)] / 1000.0;
        System.out.printf(
            "{\"case\":\"%s\",\"stage4\":%b,\"minutes\":%d,\"fps\":%d,\"lowPower\":%b,\"frames\":%d,\"meanUs\":%.3f,\"p50Us\":%.3f,\"p95Us\":%.3f,\"p99Us\":%.3f,\"gcDelta\":%d,\"heapDeltaKB\":%d,\"triangles\":%d,\"inversions\":%d,\"minJ\":%.4f,\"maxJ\":%.4f}%n",
            name, stage4, minutes, fps, lowPower, frames, meanUs, p50Us, p95Us, p99Us, gcDelta,
            (memAfter - memBefore) / 1024, bench.totalTriangles, bench.totalInversions, bench.minAreaRatio, bench.maxAreaRatio
        );
    }

    public static void main(String[] args) {
        runCase("v2_30m_30fps", false, 30, 30, false);
        runCase("v2_30m_60fps", false, 30, 60, false);
        runCase("v2_120m_60fps", false, 120, 60, false);
        runCase("stage4_30m_30fps", true, 30, 30, false);
        runCase("stage4_30m_60fps", true, 30, 60, false);
        runCase("stage4_120m_60fps", true, 120, 60, false);
        runCase("stage4_30m_30fps_lowpower", true, 30, 30, true);
    }
}

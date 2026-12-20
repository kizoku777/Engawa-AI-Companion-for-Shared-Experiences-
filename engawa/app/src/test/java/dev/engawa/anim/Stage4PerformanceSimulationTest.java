package dev.engawa.anim;

import java.util.List;
import org.junit.Test;
import static org.junit.Assert.*;

/**
 * Virtual-time long-horizon CPU simulation for the Stage 4 Java renderer and rig (30 min and 2 h at 60 FPS).
 * This is a JVM/mock-adapter benchmark, NOT an Android device GPU/Canvas frame-rate measurement.
 */
public class Stage4PerformanceSimulationTest {
    private static final int FPS = 60;
    private static final List<String> EMOTIONS = List.of(
            "idle", "happy", "curious", "surprise", "sad", "excited", "relaxed", "serious", "laugh_big", "sleep");
    private static final List<String> EXPRESSIONS = List.of(
            "idle", "happy", "curious", "surprise", "sad", "sleep", "relaxed", "serious", "blink", "tear");

    /** Allocation-free counting adapter; never records per-frame lists so long runs stay memory bounded. */
    static final class CountingCanvas implements CanvasAdapter {
        long triangles, regions, ovals, strokes, clips, saves, meshCalls;
        boolean finite = true;
        private void ck(float... vals) { for (float v : vals) if (!Float.isFinite(v)) finite = false; }
        @Override public void save() { saves++; }
        @Override public void restore() { saves--; }
        @Override public void translate(float dx, float dy) { ck(dx, dy); }
        @Override public void rotate(float deg) { ck(deg); }
        @Override public void scale(float sx, float sy) { ck(sx, sy); }
        @Override public void drawBitmapRegion(String key, float sx, float sy, float sw, float sh,
                                               float dx, float dy, float dw, float dh) {
            regions++; ck(sx, sy, sw, sh, dx, dy, dw, dh);
        }
        @Override public void fillOval(float cx, float cy, float rx, float ry, int argb) { ovals++; ck(cx, cy, rx, ry); }
        @Override public void strokeQuad(float x0, float y0, float cx, float cy, float x1, float y1, float w, int c) {
            strokes++; ck(x0, y0, cx, cy, x1, y1, w);
        }
        @Override public void clipRect(float x, float y, float w, float h) { clips++; ck(x, y, w, h); }
        @Override public void drawTexturedTriangle(String key, float sx0, float sy0, float sx1, float sy1,
                                                   float sx2, float sy2, float dx0, float dy0, float dx1,
                                                   float dy1, float dx2, float dy2) {
            triangles++; ck(sx0, sy0, sx1, sy1, sx2, sy2, dx0, dy0, dx1, dy1, dx2, dy2);
        }
        @Override public void drawBitmapMesh(String key, int mw, int mh, float[] verts, int color) {
            meshCalls++; ck(verts);
        }
    }

    static final class Result {
        int frames, inversions, saveBalance;
        long triangles, elapsedNs;
        double msPerFrame, maxFootDrift, minAreaRatio, maxAreaRatio, virtualSeconds, finalTime;
        long heapAfterBytes;
        boolean finite;
    }

    private static Result simulate(String packId, double virtualSeconds, String label) throws Exception {
        CharacterPack pack = PackTestSupport.load(packId);
        CharacterRigState rig = new CharacterRigState();
        rig.setStage4Mode(true);
        Stage4CharacterRenderer renderer = new Stage4CharacterRenderer(pack);
        CountingCanvas canvas = new CountingCanvas();
        List<String> actions = Action53Bridge.legacy53Ids();
        int frames = (int) Math.round(virtualSeconds * FPS);
        double dt = 1.0 / FPS;
        int inversions = 0;
        double maxDrift = 0, minArea = 10, maxArea = 0;
        long t0 = System.nanoTime();
        for (int f = 0; f < frames; f++) {
            if (f % 83 == 0) {
                String action = actions.get((f / 83) % actions.size());
                rig.triggerAction53(action, 1 + (f / 83) % 7, true);
            }
            if (f % 151 == 0) {
                rig.setEmotion(EMOTIONS.get((f / 151) % EMOTIONS.size()), 0.55 + 0.4 * ((f / 151) % 3) / 2.0);
            }
            if (f % 227 == 0 && (f / 227) % 4 == 3) {
                rig.playHumorRoutine("idea_spark", 1.0, 1 + (f / 227) % 3);
            }
            double talk = (f % 240 < 96) ? 0.35 + 0.55 * Math.abs(Math.sin(f * 0.21)) : 0.0;
            rig.setTalkLevel(talk);
            rig.step(dt);
            renderer.render(canvas, rig, EXPRESSIONS.get((f / 47) % EXPRESSIONS.size()), 512f, 512f);
            Stage4CharacterRenderer.Telemetry t = renderer.telemetry();
            inversions += t.inversions;
            if (t.maxFootDriftPx > maxDrift) maxDrift = t.maxFootDriftPx;
            if (t.minAreaRatio < minArea) minArea = t.minAreaRatio;
            if (t.maxAreaRatio > maxArea) maxArea = t.maxAreaRatio;
        }
        long elapsed = System.nanoTime() - t0;
        Result res = new Result();
        res.frames = frames;
        res.inversions = inversions;
        res.triangles = canvas.triangles;
        res.elapsedNs = elapsed;
        res.msPerFrame = elapsed / 1e6 / frames;
        res.maxFootDrift = maxDrift;
        res.minAreaRatio = minArea;
        res.maxAreaRatio = maxArea;
        res.saveBalance = (int) canvas.saves;
        res.virtualSeconds = virtualSeconds;
        res.finalTime = rig.time;
        res.finite = canvas.finite;
        Runtime rt = Runtime.getRuntime();
        System.gc();
        res.heapAfterBytes = rt.totalMemory() - rt.freeMemory();
        System.out.printf(
                "PERF %s pack=%s frames=%d virtualSec=%.0f elapsedMs=%.1f msPerFrame=%.4f triangles=%d inversions=%d maxFootDrift=%.6f area=[%.3f,%.3f] finite=%s saveBalance=%d finalTime=%.3f heapAfterMB=%.1f%n",
                label, packId, res.frames, virtualSeconds, elapsed / 1e6, res.msPerFrame, res.triangles,
                res.inversions, res.maxFootDrift, res.minAreaRatio, res.maxAreaRatio, res.finite, res.saveBalance,
                res.finalTime, res.heapAfterBytes / (1024.0 * 1024.0));
        return res;
    }

    @Test public void thirtyMinuteVirtualTime108kFramesSustains60FpsBudget() throws Exception {
        Result r = simulate("itako", 30 * 60.0, "30m");
        assertEquals(108000, r.frames);
        assertEquals(0, r.inversions);
        assertTrue("foot drift <= 1px", r.maxFootDrift <= 1.0);
        assertTrue(r.finite);
        assertTrue("area ratios healthy: " + r.minAreaRatio + ".." + r.maxAreaRatio,
                r.minAreaRatio > 0.60 && r.maxAreaRatio < 1.50);
        assertEquals("virtual time advanced", 30 * 60.0, r.finalTime, 0.25);
        assertEquals("48 textured triangles/frame (32 torso + 16 ear mesh): " + r.triangles,
                48L * r.frames, r.triangles);
        assertTrue("JVM CPU per simulated frame must fit under 16.67ms budget: " + r.msPerFrame,
                r.msPerFrame < 16.67);
    }

    @Test public void twoHourVirtualTime432kFramesLongHorizonStability() throws Exception {
        Result r = simulate("itako", 2 * 3600.0, "2h");
        assertEquals(432000, r.frames);
        assertEquals(0, r.inversions);
        assertTrue("foot drift <= 1px", r.maxFootDrift <= 1.0);
        assertTrue(r.finite);
        assertTrue("area ratios healthy: " + r.minAreaRatio + ".." + r.maxAreaRatio,
                r.minAreaRatio > 0.60 && r.maxAreaRatio < 1.50);
        assertEquals("2h virtual time advanced", 2 * 3600.0, r.finalTime, 0.5);
        assertTrue("JVM CPU per simulated frame must fit under 16.67ms budget: " + r.msPerFrame,
                r.msPerFrame < 16.67);
    }

    @Test public void secondPackThirtyMinuteVirtualTimeAlsoStable() throws Exception {
        Result r = simulate("aurora_pixel", 30 * 60.0, "30m-small-pack");
        assertEquals(108000, r.frames);
        assertEquals(0, r.inversions);
        assertTrue(r.maxFootDrift <= 1.0);
        assertTrue(r.finite);
        assertEquals(30 * 60.0, r.finalTime, 0.25);
    }
}

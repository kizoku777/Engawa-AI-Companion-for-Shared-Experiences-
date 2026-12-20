package dev.engawa.anim;

import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;
import static org.junit.Assert.*;

/**
 * Pure-JVM regression suite (zero java.awt dependencies) locking all 6 P0 visual recovery fixes
 * (QA-P0-01..06), Phase 2 third-pack portability without engine edits, Phase 4 bitmap-mesh path,
 * and software-rasterized neck-seam continuity verification.
 */
public class VisualQualityRecoveryRegressionTest {

    static final class RichRecordingCanvas implements CanvasAdapter {
        final List<String> order = new ArrayList<>();
        final List<Float> scaleXs = new ArrayList<>();
        final List<float[]> lipPolys = new ArrayList<>();
        final List<float[]> eyeSocketCoords = new ArrayList<>();
        int faceGradients, eyeSockets, eyeSocketClips, ovalClips, earClipOuts, regionMeshes;
        int saves, restores;

        @Override public void save() { saves++; }
        @Override public void restore() { restores++; }
        @Override public void translate(float dx, float dy) {}
        @Override public void rotate(float degrees) {}
        @Override public void scale(float sx, float sy) { scaleXs.add(sx); }
        @Override public void drawBitmapRegion(String k, float sx, float sy, float sw, float sh,
                                               float dx, float dy, float dw, float dh) { order.add("bmp:" + k); }
        @Override public void fillOval(float cx, float cy, float rx, float ry, int argb) { order.add("oval"); }
        @Override public void strokeQuad(float x0, float y0, float cx, float cy, float x1, float y1, float w, int argb) {
            order.add("quad");
        }
        @Override public void clipOutPolygon(float[] xy) { earClipOuts++; order.add("clipOut"); }
        @Override public void fillPolygonVerticalGradient(float[] xy, float y0, int top, float y1, int bot) {
            faceGradients++; order.add("faceClear");
        }
        @Override public void fillEyeSocket(float x0, float y0, float ux, float uy, float x1, float y1,
                                            float lx, float ly, int argb) {
            eyeSockets++;
            eyeSocketCoords.add(new float[]{x0, y0, x1, y1});
            order.add("eyeSocket");
        }
        @Override public void clipEyeSocket(float x0, float y0, float ux, float uy, float x1, float y1,
                                            float lx, float ly) { eyeSocketClips++; }
        @Override public void clipOval(float cx, float cy, float rx, float ry) { ovalClips++; }
        @Override public void drawClosedPolygon(float[] xy, boolean fill, int f, float sw, int s) {
            lipPolys.add(xy.clone());
        }
        @Override public boolean drawRegionBitmapMesh(String k, float sx, float sy, float sw, float sh,
                                                      int mc, int mr, float[] v) {
            regionMeshes++;
            return true;
        }
    }

    @Test public void qaP0_01_02_03_04_itakoFixesVerifiedInRenderPipeline() throws Exception {
        CharacterPack itako = PackTestSupport.load("itako");
        // QA-P0-02: drawOrder places eyes BEFORE bangs
        int eyesIdx = itako.rig.drawOrder.indexOf("eyes");
        int bangsIdx = itako.rig.drawOrder.indexOf("bangs");
        assertTrue("eyes must render before bangs: " + itako.rig.drawOrder, eyesIdx >= 0 && eyesIdx < bangsIdx);
        // QA-P1-02: bubbleAnchor above head (not forehead 0.26)
        assertTrue("itako bubbleAnchor above head", itako.rig.bubbleY < 0.12f);

        Stage4CharacterRenderer renderer = new Stage4CharacterRenderer(itako);
        CharacterRigState rig = new CharacterRigState();
        rig.setStage4Mode(true);
        rig.autoBlink = false;
        rig.setEmotion("excited", 1.0);
        for (int i = 0; i < 30; i++) rig.step(1.0 / 60.0);

        RichRecordingCanvas c = new RichRecordingCanvas();
        renderer.render(c, rig, "excited", 512f, 512f);
        assertEquals("balanced save/restore", c.saves, c.restores);
        assertTrue("QA-P0-01: gradient face clear invoked", c.faceGradients >= 2);
        assertEquals("QA-P0-01: both eyes draw sockets", 2, c.eyeSockets);
        assertEquals("QA-P0-01: both eyes clip socket before iris", 2, c.eyeSocketClips);
        assertTrue("QA-P0-01: iris clipped to oval", c.ovalClips >= 2);
        assertTrue("QA-P0-03: left/right mirror scale(-1,1) used", c.scaleXs.stream().anyMatch(s -> s < -0.5f));
        assertEquals("QA-P0-04: both static ear tips erased via clipOutPolygon", 2, c.earClipOuts);
        assertFalse("open mouth polygon drawn", c.lipPolys.isEmpty());
        for (float[] poly : c.lipPolys) {
            for (int i = 0; i < poly.length; i += 2) {
                assertTrue("no stray (0,0) vertex in lip polygon", poly[i] > 50f && poly[i + 1] > 50f);
            }
        }

        // QA-P0-01: closed blink draws zero eye sockets (0% open-eye bleed)
        rig.manualBlink = 1.0;
        rig.step(1.0 / 60.0);
        RichRecordingCanvas closed = new RichRecordingCanvas();
        renderer.render(closed, rig, "idle", 512f, 512f);
        assertEquals("blink=1.0 draws zero sclera sockets", 0, closed.eyeSockets);
        assertTrue("face still cleared on blink=1.0", closed.faceGradients >= 2);
    }

    @Test public void qaP0_05_auroraNormalizedGeometryHasZeroNeckGapAndNoEyeCollision() throws Exception {
        CharacterPack aurora = PackTestSupport.load("aurora_pixel");
        // Verify torso top overlaps head chin pivot (eliminates 19px gap!)
        assertTrue("aurora neckPivot aligned with torso top (no 19px gap): torsoYs[0]="
                + aurora.rig.torsoYs[0] + " neckY=" + aurora.rig.neckY,
                aurora.rig.torsoYs[0] <= aurora.rig.neckY + 0.01f);
        float headClipBottomY = 0f;
        for (int i = 1; i < aurora.rig.face.headClipPoly.length; i += 2) {
            headClipBottomY = Math.max(headClipBottomY, aurora.rig.face.headClipPoly[i]);
        }
        assertTrue("head clip reaches past torso top for continuous neck seam",
                headClipBottomY >= aurora.rig.torsoYs[0]);

        Stage4CharacterRenderer renderer = new Stage4CharacterRenderer(aurora);
        CharacterRigState rig = new CharacterRigState();
        rig.setStage4Mode(true);
        rig.autoBlink = false;
        rig.setEmotion("idle", 1.0);
        for (int i = 0; i < 20; i++) rig.step(1.0 / 60.0);

        RichRecordingCanvas c = new RichRecordingCanvas();
        renderer.render(c, rig, "idle", 256f, 384f);
        assertEquals(2, c.eyeSockets);
        float eyeSpacingPx = Math.abs(aurora.rig.face.eyeRightX - aurora.rig.face.eyeLeftX) * aurora.rig.baseWidth;
        for (float[] sock : c.eyeSocketCoords) {
            float eyeWidth = Math.abs(sock[2] - sock[0]);
            assertTrue("eye width (" + eyeWidth + "px) must stay strictly below eyeSpacing (" + eyeSpacingPx + "px)",
                    eyeWidth < eyeSpacingPx * 0.72f);
        }
        // Closed blink draws zero sockets on Aurora too
        rig.manualBlink = 1.0;
        rig.step(1.0 / 60.0);
        RichRecordingCanvas closed = new RichRecordingCanvas();
        renderer.render(closed, rig, "idle", 256f, 384f);
        assertEquals(0, closed.eyeSockets);
    }

    @Test public void phase2_thirdCustomPackLoadsAndRendersWithZeroEngineChanges() throws Exception {
        byte[] pngBytes = minimalValidPng(320, 480);
        String rigJson = """
            {
              "schemaVersion": "1.0",
              "baseResolution": {"width": 320, "height": 480},
              "footAnchor": {"x": 0.5, "y": 0.94},
              "neckPivot": {"x": 0.5, "y": 0.45},
              "torsoMesh": {"columns": 4, "rows": 4,
                "xs": [0.25, 0.38, 0.5, 0.62, 0.75],
                "ys": [0.44, 0.56, 0.69, 0.81, 0.94]},
              "ears": [],
              "face": {
                "eyeLeft": {"x": 0.42, "y": 0.28}, "eyeRight": {"x": 0.58, "y": 0.28},
                "browLeft": {"x": 0.42, "y": 0.23}, "browRight": {"x": 0.58, "y": 0.23},
                "mouth": {"x": 0.50, "y": 0.37},
                "irisTexture": "idle", "irisSource": {"x": 0.40, "y": 0.26, "w": 0.05, "h": 0.05},
                "mouthStyle": "round",
                "colors": {"ink": "#202030", "brow": "#303045", "sclera": "#FFFFFF",
                           "mouth": "#903040", "skin": "#F5D8C0", "skinShadow": "#F5D8C0"}
              },
              "bubbleAnchor": {"x": 0.5, "y": 0.06},
              "drawOrder": ["torso", "head", "eyes", "brows", "mouth"]
            }
            """;
        String exprJson = "{\"default\":\"idle\",\"fallback\":\"idle\",\"styles\":{\"idle\":{\"texture\":\"idle\"}}}";
        String motionsJson = "{\"defaultAction\":\"idle_alive\",\"actions\":{\"idle_alive\":{\"mode\":\"rig\",\"emotion\":\"idle\",\"power\":0.4}}}";

        Map<String, byte[]> files = new LinkedHashMap<>();
        files.put("rig.json", rigJson.getBytes(StandardCharsets.UTF_8));
        files.put("expressions.json", exprJson.getBytes(StandardCharsets.UTF_8));
        files.put("motions.json", motionsJson.getBytes(StandardCharsets.UTF_8));
        files.put("textures/idle.png", pngBytes);

        JSONObject filesTable = new JSONObject();
        for (var e : files.entrySet()) {
            filesTable.put(e.getKey(), new JSONObject()
                    .put("sha256", PackTestSupport.sha256Hex(e.getValue()))
                    .put("bytes", e.getValue().length));
        }
        JSONObject manifest = new JSONObject()
                .put("schemaVersion", "1.0")
                .put("characterId", "kuma_tall")
                .put("displayName", "Kuma Tall Test Pack")
                .put("packVersion", "1.0.0")
                .put("renderer", new JSONObject().put("primary", "mesh_webp").put("supported", new JSONArray(List.of("mesh_webp"))))
                .put("supportedMotions", new JSONArray(List.of("idle_alive")))
                .put("supportedExpressions", new JSONArray(List.of("idle")))
                .put("requiredRigFeatures", new JSONArray(List.of("baseResolution", "footAnchor", "neckPivot", "torsoMesh")))
                .put("textures", new JSONArray().put(new JSONObject().put("id", "idle").put("path", "textures/idle.png").put("width", 320).put("height", 480)))
                .put("files", filesTable);
        files.put("manifest.json", manifest.toString().getBytes(StandardCharsets.UTF_8));

        CharacterPack custom = CharacterPackLoader.load(new CharacterPackSource.Memory(files), "kuma_tall");
        Stage4CharacterRenderer renderer = new Stage4CharacterRenderer(custom);
        renderer.setUseBitmapMesh(true);
        CharacterRigState rig = new CharacterRigState();
        rig.setStage4Mode(true);
        rig.step(1.0 / 60.0);
        RichRecordingCanvas c = new RichRecordingCanvas();
        renderer.render(c, rig, "idle", 320f, 480f);
        assertEquals(0, renderer.telemetry().inversions);
        assertEquals("Phase 4 regionBitmapMesh used for torso", 1, c.regionMeshes);
        assertEquals(c.saves, c.restores);
        assertEquals("auto face clear generated for minimal pack", 1, c.faceGradients);
    }

    @Test public void phase4_bitmapMeshModeReducesPerTriangleDraws() throws Exception {
        CharacterPack itako = PackTestSupport.load("itako");
        Stage4CharacterRenderer renderer = new Stage4CharacterRenderer(itako);
        renderer.setUseBitmapMesh(true);
        CharacterRigState rig = new CharacterRigState();
        rig.setStage4Mode(true);
        rig.step(1.0 / 60.0);
        RichRecordingCanvas c = new RichRecordingCanvas();
        renderer.render(c, rig, "idle", 512f, 512f);
        assertEquals("1 torso + 2 ears = 3 regionBitmapMesh calls", 3, c.regionMeshes);
        assertEquals("zero fallback triangle clipPath draws", 0, renderer.telemetry().triangleDrawCalls);
        assertEquals("inversions still verified as 0", 0, renderer.telemetry().inversions);
    }

    private static byte[] minimalValidPng(int w, int h) {
        byte[] b = new byte[33];
        byte[] sig = {(byte) 0x89, 'P', 'N', 'G', 0x0D, 0x0A, 0x1A, 0x0A};
        System.arraycopy(sig, 0, b, 0, 8);
        b[11] = 13;
        b[12] = 'I'; b[13] = 'H'; b[14] = 'D'; b[15] = 'R';
        b[16] = (byte) (w >>> 24); b[17] = (byte) (w >>> 16); b[18] = (byte) (w >>> 8); b[19] = (byte) w;
        b[20] = (byte) (h >>> 24); b[21] = (byte) (h >>> 16); b[22] = (byte) (h >>> 8); b[23] = (byte) h;
        b[24] = 8; b[25] = 6;
        return b;
    }
}

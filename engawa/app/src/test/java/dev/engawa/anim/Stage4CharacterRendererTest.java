package dev.engawa.anim;

import java.util.List;
import org.junit.Test;
import static org.junit.Assert.*;

/** Stage 4 Method G pack-driven Java renderer tests (JVM/mock CanvasAdapter, not device pixels). */
public class Stage4CharacterRendererTest {
    private static CharacterPack pack(String id) throws Exception { return PackTestSupport.load(id); }

    private static void step(CharacterRigState rig, double seconds, double dt) {
        int n = (int) Math.ceil(seconds / dt);
        for (int i = 0; i < n; i++) rig.step(dt);
    }

    @Test public void itakoPackRendersGroundedMeshWithoutInversionsAndSingleBangsPass() throws Exception {
        CharacterPack p = pack("itako");
        CharacterRigState rig = new CharacterRigState();
        rig.setStage4Mode(true);
        step(rig, 0.4, 1 / 60.0);
        Stage4CharacterRenderer renderer = new Stage4CharacterRenderer(p);
        PackTestSupport.RecordingCanvas c = new PackTestSupport.RecordingCanvas();
        renderer.render(c, rig, "idle", 512f, 512f);
        var t = renderer.telemetry();
        assertTrue("mesh triangles checked: " + t.trianglesChecked, t.trianglesChecked >= 32 + 2 * 8);
        assertEquals("no inverted triangles", 0, t.inversions);
        assertTrue("area ratio bounded: " + t.minAreaRatio + ".." + t.maxAreaRatio,
                t.minAreaRatio > 0.65 && t.maxAreaRatio < 1.45);
        assertTrue("foot anchor from pack", Math.abs(t.footAnchorX - 309f) < 0.01 && Math.abs(t.footAnchorY - 487f) < 0.01);
        assertTrue("foot drift <= 1px: " + t.maxFootDriftPx, t.maxFootDriftPx <= 1.0);
        assertEquals("one clean bangs pass", 1, t.bangsPasses);
        assertEquals("two ear meshes for Itako pack", 2, t.earMeshes);
        assertTrue("triangles drawn: " + t.triangleDrawCalls, t.triangleDrawCalls > 40);
        assertTrue("features drawn", t.featurePasses >= 3);
        assertTrue("mouth drawn", t.mouthDraws >= 1);
        assertTrue("canvas ops finite", c.finite);
        assertEquals("save/restore balanced", c.saves, c.restores);
        assertTrue("clips used for head/bangs/brow", c.clips >= 2);
        assertTrue("no flat face skin fill (art-preserving)", c.ovalColors.stream().noneMatch(a -> a[0] == 0xFFFEE9DE));
        assertTrue("pack ink used", c.strokeColors.stream().anyMatch(s -> s.equals("ff300e20")));
        assertEquals("ear mesh texture ids come from pack", true, c.triangleTextures.stream().anyMatch("idle"::equals));
    }

    @Test public void footIsLockedAcrossExtremeActionsAndEmotions() throws Exception {
        CharacterPack p = pack("itako");
        Stage4CharacterRenderer renderer = new Stage4CharacterRenderer(p);
        for (String action : List.of("win", "dance_excited", "head_shake", "surprise", "lose", "tilt_dummy")) {
            CharacterRigState rig = new CharacterRigState();
            rig.setStage4Mode(true);
            if (!"tilt_dummy".equals(action)) {
                assertNotNull(rig.triggerAction53(action, 7));
            } else {
                rig.setEmotion("surprised", 1.5);
                rig.bodyTilt.target = 14; rig.bodySwayX.target = 18; rig.bodyBobY.target = -20;
            }
            for (int i = 0; i < 90; i++) {
                rig.step(1 / 60.0);
                PackTestSupport.RecordingCanvas c = new PackTestSupport.RecordingCanvas();
                renderer.render(c, rig, "idle", 640f, 640f);
                var t = renderer.telemetry();
                assertEquals("inversions " + action, 0, t.inversions);
                assertTrue("foot drift " + action + " = " + t.maxFootDriftPx, t.maxFootDriftPx <= 1.0);
                assertTrue(c.finite);
                assertEquals(c.saves, c.restores);
                if (i == 0 && !"tilt_dummy".equals(action)) assertTrue(t.stage4Mode);
            }
        }
    }

    @Test public void testPackWithoutEarsDiffersInResolutionMouthBubbleAndColors() throws Exception {
        CharacterPack aurora = pack("aurora_pixel");
        CharacterRigState rig = new CharacterRigState();
        rig.setStage4Mode(true);
        step(rig, 0.2, 1 / 60.0);
        Stage4CharacterRenderer renderer = new Stage4CharacterRenderer(aurora);
        assertEquals(0.5f, renderer.bubbleAnchorX(), 1e-6f);
        assertEquals(0.085f, renderer.bubbleAnchorY(), 1e-6f);
        PackTestSupport.RecordingCanvas c = new PackTestSupport.RecordingCanvas();
        renderer.render(c, rig, "happy", 256f, 384f);
        var t = renderer.telemetry();
        assertEquals("no ears in test pack → skipped", 0, t.earMeshes);
        assertTrue(t.trianglesChecked > 0 && t.inversions == 0);
        assertTrue(t.maxFootDriftPx <= 1.0);
        assertTrue("round mouth style still draws mouth", t.mouthDraws >= 1);
        assertTrue("aurora ink color used", c.strokeColors.stream().anyMatch(s -> s.equals("ff1c2030")));
        assertFalse("Itako ink not used", c.strokeColors.stream().anyMatch(s -> s.equals("ff300e20")));
        assertTrue(c.finite);
        assertEquals(c.saves, c.restores);
    }

    @Test public void fullWebpModeRendersWithoutMeshUsingPackAnchor() throws Exception {
        CharacterPack p = pack("aurora_pixel");
        // Build an equivalent pack object with rendererMode full_webp by loading a mutated in-memory copy.
        var files = PackTestSupport.readPackFiles("aurora_pixel");
        var manifest = new org.json.JSONObject(new String(files.get("manifest.json"), java.nio.charset.StandardCharsets.UTF_8));
        manifest.getJSONObject("renderer").put("primary", "full_webp");
        manifest.getJSONObject("renderer").put("supported", new org.json.JSONArray(List.of("full_webp", "mesh_webp")));
        manifest.put("files", new org.json.JSONObject(new String(files.get("manifest.json"), java.nio.charset.StandardCharsets.UTF_8)).getJSONObject("files"));
        files.put("manifest.json", manifest.toString().getBytes(java.nio.charset.StandardCharsets.UTF_8));
        CharacterPack full = CharacterPackLoader.load(new CharacterPackSource.Memory(files), "aurora_pixel");
        assertEquals("full_webp", full.rendererMode);
        CharacterRigState rig = new CharacterRigState();
        rig.setStage4Mode(true);
        Stage4CharacterRenderer renderer = new Stage4CharacterRenderer(full);
        PackTestSupport.RecordingCanvas c = new PackTestSupport.RecordingCanvas();
        renderer.render(c, rig, "idle", 256f, 384f);
        assertEquals("mesh skipped in full_webp", 0, renderer.telemetry().trianglesChecked);
        assertEquals("no ears", 0, renderer.telemetry().earMeshes);
        assertTrue("base region drawn", c.regions >= 1);
        assertTrue(c.finite);
    }

    @Test public void emotionPowerIsSoftClampedAndLipSyncMouthStaysOpen() throws Exception {
        CharacterPack p = pack("itako");
        CharacterRigState rig = new CharacterRigState();
        rig.setStage4Mode(true);
        rig.setEmotion("excited", 1.5);
        assertEquals(1.5, rig.emotionPower, 1e-9);
        double soft = rig.effectiveEmotionPower();
        assertTrue("soft clamp compresses 1.5 into (1.0,1.18): " + soft, soft > 1.0 && soft <= 1.181);
        assertEquals(1.0, CharacterRigState.softClampPower(1.0), 1e-9);
        for (int i = 0; i < 60; i++) rig.step(1 / 60.0);
        Stage4CharacterRenderer renderer = new Stage4CharacterRenderer(p);
        PackTestSupport.RecordingCanvas c = new PackTestSupport.RecordingCanvas();
        renderer.render(c, rig, "happy", 512f, 512f);
        assertEquals(0, renderer.telemetry().inversions);
        assertTrue("aperture bounded", rig.styleSprings[0].value >= 0 && rig.styleSprings[0].value <= 1.4201);

        rig.triggerEmergency("sad", 1.0, 1.0, 1.0);
        rig.setTalkLevel(0.85);
        for (int i = 0; i < 20; i++) rig.step(1 / 60.0);
        assertTrue("lip sync protected during emergency", rig.speaking && rig.mouthOpenEffective >= 8.0);
        PackTestSupport.RecordingCanvas talkCanvas = new PackTestSupport.RecordingCanvas();
        renderer.render(talkCanvas, rig, "sad", 512f, 512f);
        float mouthRy = 0f;
        for (int i = 0; i < talkCanvas.ovalParams.size(); i++) {
            float[] o = talkCanvas.ovalParams.get(i);
            if (o[1] > 240 && o[1] < 270) mouthRy = Math.max(mouthRy, o[3]);
        }
        assertTrue("speaking mouth visibly open: " + mouthRy, mouthRy > 3.0f);
        rig.setTalkLevel(0);
        rig.setEmotion("idle", 1.0);
        rig.setPaused(false);
        for (int i = 0; i < 240; i++) rig.step(1 / 60.0);
        PackTestSupport.RecordingCanvas silent = new PackTestSupport.RecordingCanvas();
        renderer.render(silent, rig, "sad", 512f, 512f);
        float silentRy = 0f;
        for (float[] o : silent.ovalParams) if (o[1] > 240 && o[1] < 270) silentRy = Math.max(silentRy, o[3]);
        assertTrue("mouth closes after speech: " + silentRy, silentRy < mouthRy);
    }

    @Test public void loopBoundaryContinuityKeepsSpringStateWithoutJump() throws Exception {
        CharacterPack p = pack("itako");
        CharacterRigState rig = new CharacterRigState();
        rig.setStage4Mode(true);
        rig.triggerAction53("win", 2);
        for (int i = 0; i < 20; i++) rig.step(1 / 60.0);
        double vBefore = rig.styleSprings[0].value, velBefore = rig.styleSprings[0].velocity;
        double posBefore = rig.bodySwayX.value, bvelBefore = rig.bodySwayX.velocity;
        rig.wrapLoopContinuously();
        assertEquals(0.0, rig.time, 0);
        assertEquals("spring position preserved", vBefore, rig.styleSprings[0].value, 1e-12);
        assertEquals("spring velocity preserved", velBefore, rig.styleSprings[0].velocity, 1e-12);
        assertEquals(posBefore, rig.bodySwayX.value, 1e-12);
        assertEquals(bvelBefore, rig.bodySwayX.velocity, 1e-12);
        rig.step(1 / 60.0);
        assertTrue("no discontinuity after wrap", Math.abs(rig.styleSprings[0].value - vBefore) < 2.0);
    }

    @Test public void all53ActionsRenderWithFiniteOpsZeroInversionsAndOptionalBitmapMeshBoundary() throws Exception {
        CharacterPack p = pack("itako");
        Stage4CharacterRenderer renderer = new Stage4CharacterRenderer(p);
        int n = 0;
        for (String id : Action53Bridge.legacy53Ids()) {
            CharacterRigState rig = new CharacterRigState();
            rig.setStage4Mode(true);
            assertNotNull(rig.triggerAction53(id, 1));
            for (int i = 0; i < 15; i++) rig.step(1 / 60.0);
            PackTestSupport.RecordingCanvas c = new PackTestSupport.RecordingCanvas();
            renderer.render(c, rig, "idle", 512f, 512f);
            assertEquals("inversions for " + id, 0, renderer.telemetry().inversions);
            assertTrue("foot drift for " + id, renderer.telemetry().maxFootDriftPx <= 1.0);
            assertTrue(c.finite);
            assertEquals(c.saves, c.restores);
            n++;
        }
        assertEquals(53, n);
        // Uniform whole-bitmap mesh candidate boundary (Android adapter maps to Canvas.drawBitmapMesh).
        PackTestSupport.RecordingCanvas c = new PackTestSupport.RecordingCanvas();
        float[] verts = new float[8];
        Stage4CharacterRenderer.drawUniformBitmapMesh(c, "idle", 1, 1, verts, 0xffffffff);
        assertEquals(1, c.bitmapMeshes);
        assertEquals(1, c.meshCalls.size());
    }

    @Test public void uniformBitmapMeshIsValidatedForFutureFullBitmapMeshPath() {
        PackTestSupport.RecordingCanvas c = new PackTestSupport.RecordingCanvas();
        Stage4CharacterRenderer.drawUniformBitmapMesh(c, "idle", 1, 1, new float[8], 0);
        assertEquals(1, c.bitmapMeshes);
        Stage4CharacterRenderer.drawUniformBitmapMesh(c, "idle", 2, 2, new float[4], 0); // too short -> ignored
        Stage4CharacterRenderer.drawUniformBitmapMesh(c, "idle", 0, 0, new float[8], 0);
        assertEquals(1, c.bitmapMeshes);
    }

    @Test public void nonVerbalHumorRoutineRendersPackColoredAccentWithoutNewArt() throws Exception {
        CharacterPack p = pack("itako");
        Stage4CharacterRenderer renderer = new Stage4CharacterRenderer(p);
        for (String routineId : List.of("idea_spark", "awkward_pause", "wry_chuckle", "silent_tsukkomi")) {
            CharacterRigState rig = new CharacterRigState();
            rig.setStage4Mode(true);
            rig.setEmotion("relaxed", 0.6);
            assertNotNull(rig.playHumorRoutine(routineId, 1.0, 1));
            for (int i = 0; i < 12; i++) rig.step(1 / 60.0);
            PackTestSupport.RecordingCanvas c = new PackTestSupport.RecordingCanvas();
            renderer.render(c, rig, "relaxed", 512f, 512f);
            var t = renderer.telemetry();
            assertEquals("humor accent for " + routineId, 1, t.humorAccents);
            assertEquals(0, t.inversions);
            assertTrue(t.maxFootDriftPx <= 1.0);
            assertTrue(c.finite);
            assertEquals(c.saves, c.restores);
        }
        CharacterRigState idleRig = new CharacterRigState();
        idleRig.setStage4Mode(true);
        idleRig.step(1 / 60.0);
        PackTestSupport.RecordingCanvas plain = new PackTestSupport.RecordingCanvas();
        renderer.render(plain, idleRig, "idle", 512f, 512f);
        assertEquals("no humor accent during normal idle", 0, renderer.telemetry().humorAccents);
        assertEquals(0, renderer.telemetry().inversions);
    }

    @Test public void lipSyncProtectedAcrossAll53ActionsWithZeroLosses() throws Exception {
        CharacterPack p = pack("itako");
        Stage4CharacterRenderer renderer = new Stage4CharacterRenderer(p);
        int losses = 0, samples = 0, renderedSpeechFrames = 0;
        for (String id : Action53Bridge.legacy53Ids()) {
            CharacterRigState rig = new CharacterRigState();
            rig.autoBlink = false;
            rig.setStage4Mode(true);
            rig.setEmotion("idle", 1.0);
            assertNotNull(rig.triggerAction53(id, 2, false));
            for (int f = 0; f < 64; f++) {
                double level = f < 42 ? 0.45 + 0.4 * Math.abs(Math.sin(f * 0.37)) : 0.0;
                rig.setTalkLevel(level);
                rig.step(1 / 60.0);
                double speech = Math.max(0, Math.min(1, rig.talkOpen.value));
                if (rig.speaking && speech > 0.05) {
                    samples++;
                    if (!rig.lipsyncProtected || rig.mouthOpenEffective + 1e-9 < speech * 9.5) losses++;
                    if (f == 24) {
                        PackTestSupport.RecordingCanvas c = new PackTestSupport.RecordingCanvas();
                        renderer.render(c, rig, "happy", 512f, 512f);
                        renderedSpeechFrames++;
                        double mouthRy = 0;
                        for (int i = 0; i < c.ovalParams.size(); i++) {
                            float[] o = c.ovalParams.get(i);
                            if (o[1] > 240 && o[1] < 270) mouthRy = Math.max(mouthRy, o[3]);
                        }
                        if (speech * 9.5 * 0.55 > 1.0 && mouthRy < 1.0) losses++;
                        if (renderer.telemetry().mouthDraws < 1 || renderer.telemetry().inversions != 0) losses++;
                    }
                }
                if (f == 30) {
                    // Emergency expressions must never steal the mouth from active lip-sync.
                    rig.triggerEmergency("sad", 1.0, 0.5, 0.5);
                    rig.setTalkLevel(0.8);
                    rig.step(1 / 60.0);
                    samples++;
                    if (!rig.lipsyncProtected || rig.mouthOpenEffective + 1e-9 < 0.8 * 9.5) losses++;
                }
            }
        }
        System.out.printf("lipsync: samples=%d losses=%d renderedSpeechFrames=%d%n", samples, losses, renderedSpeechFrames);
        assertTrue("lip-sync samples exercised: " + samples, samples > 2000);
        assertEquals("53 rendered speech actions", 53, renderedSpeechFrames);
        assertEquals("lip-sync losses must be 0", 0, losses);
    }
}

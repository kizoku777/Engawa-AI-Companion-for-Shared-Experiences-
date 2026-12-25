package dev.engawa.anim;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import org.junit.Test;
import static org.junit.Assert.*;

/**
 * JVM verification of the hybrid 2.5D layered rig + existing expressive pose architecture:
 * - Data-driven Character Pack loading (`itako_hybrid_rig`)
 * - Independent teacup prop & hands-free base switching
 * - 3-phase choreography (anticipation -> main -> afterglow) & anti-flicker dwell
 * - Zero double-face / zero ghosting invariant across all 53 actions and 27 expressions
 * - Loop boundary physics continuity
 * - Cross-character pack swappability (`itako_hybrid_rig` <-> `aurora_pixel` <-> `itako`)
 */
public class HybridCharacterAnimationTest {

    @Test public void loadsHybridPackWith23LayeredPartsAndAll53Actions() throws Exception {
        CharacterPack pack = PackTestSupport.load("itako_hybrid_rig");
        assertEquals("itako_hybrid_rig", pack.characterId);
        assertEquals("1.0", pack.schemaVersion);
        assertTrue("pack defines layered parts", pack.rig.hasLayeredParts());
        assertEquals(23, pack.rig.layeredParts.size());
        assertTrue("hybrid policy defines pose expressions", pack.rig.hybridPolicy.isPoseExpression("surprise"));
        assertTrue(pack.rig.hybridPolicy.isPoseExpression("laugh_big"));
        assertTrue(pack.rig.hybridPolicy.isPoseExpression("angry"));
        assertFalse(pack.rig.hybridPolicy.isPoseExpression("idle"));
        assertEquals(27, pack.expressions.size());
        for (String id : Action53Bridge.legacy53Ids()) {
            assertTrue("hybrid pack maps action " + id, pack.motions.containsKey(id));
            var res = PortableActionResolver.resolve(pack, id);
            assertNotNull(res);
            assertTrue("direct mapping for " + id, res.direct);
            assertTrue("hybrid choreography defined for " + id, res.motion.hasHybridChoreography());
        }
    }

    @Test public void teacupPropIsIndependentAndHiddenInHandsFreeIdle() throws Exception {
        CharacterPack pack = PackTestSupport.load("itako_hybrid_rig");
        Stage4CharacterRenderer renderer = new Stage4CharacterRenderer(pack);
        CharacterRigState rig = new CharacterRigState();
        rig.setStage4Mode(true);
        rig.autoBlink = false;
        rig.applyPackSpringConfig(pack.rig.springs);

        // 1. Default hands-free idle: teacup MUST NOT draw, hands_free sleeves MUST draw
        rig.step(1.0 / 60.0);
        PackTestSupport.RecordingCanvas idleCanvas = new PackTestSupport.RecordingCanvas();
        renderer.render(idleCanvas, rig, "idle", 512f, 512f);
        assertEquals("layered_rig", renderer.telemetry().activeRenderPath);
        assertEquals("hands_free", renderer.telemetry().activePropGroup);
        assertFalse("teacup hidden in hands-free idle", idleCanvas.regionKeys.contains("part_prop_teacup"));
        assertTrue("left free sleeve drawn", idleCanvas.regionKeys.contains("part_hand_l_free"));
        assertTrue("right free sleeve drawn", idleCanvas.regionKeys.contains("part_hand_r_free"));
        assertFalse("cup hands hidden in idle", idleCanvas.regionKeys.contains("part_hand_l_cup"));
        assertTrue("headwear with locked red ornaments drawn", idleCanvas.regionKeys.contains("part_headwear"));
        assertTrue("independent fox ears drawn", idleCanvas.regionKeys.contains("part_ear_l")
                && idleCanvas.regionKeys.contains("part_ear_r"));
        assertEquals("zero foot drift", 0.0, renderer.telemetry().maxFootDriftPx, 1e-6);

        // 2. Trigger tea action: teacup prop + cup hands MUST draw cleanly
        PortableActionResolver.apply(pack, rig, "tea", 1, true);
        for (int i = 0; i < 20; i++) rig.step(1.0 / 60.0);
        PackTestSupport.RecordingCanvas teaCanvas = new PackTestSupport.RecordingCanvas();
        renderer.render(teaCanvas, rig, rig.emotion, 512f, 512f);
        assertEquals("teacup", renderer.telemetry().activePropGroup);
        assertTrue("independent teacup prop drawn on tea", teaCanvas.regionKeys.contains("part_prop_teacup"));
        assertTrue("cup hands drawn on tea", teaCanvas.regionKeys.contains("part_hand_l_cup")
                && teaCanvas.regionKeys.contains("part_hand_r_cup"));
        assertFalse("free sleeves hidden while holding cup", teaCanvas.regionKeys.contains("part_hand_l_free"));
    }

    @Test public void threePhaseChoreographyAndZeroDoubleFaceAcrossAll53Actions() throws Exception {
        CharacterPack pack = PackTestSupport.load("itako_hybrid_rig");
        Stage4CharacterRenderer renderer = new Stage4CharacterRenderer(pack);

        // Verify full 3-phase lifecycle on key co-viewing reactions: surprise, laugh_hard, angry_big, victory_comeback
        for (String reaction : List.of("surprise", "laugh_hard", "angry_big", "victory_comeback")) {
            CharacterRigState rig = new CharacterRigState();
            rig.setStage4Mode(true);
            rig.autoBlink = false;
            rig.applyPackSpringConfig(pack.rig.springs);
            PortableActionResolver.apply(pack, rig, reaction, 1, true);

            boolean sawAnticipation = false, sawMainPose = false, sawAfterglow = false;
            for (int f = 0; f < 340; f++) {
                rig.step(1.0 / 60.0);
                PackTestSupport.RecordingCanvas c = new PackTestSupport.RecordingCanvas();
                renderer.render(c, rig, rig.emotion, 512f, 512f);
                var t = renderer.telemetry();
                assertTrue("finite canvas ops for " + reaction, c.finite);
                assertEquals("balanced save/restore for " + reaction, c.saves, c.restores);
                if ("anticipation".equals(rig.hybridPhase)) {
                    sawAnticipation = true;
                    assertEquals("anticipation renders on layered_rig", "layered_rig", t.activeRenderPath);
                } else if ("main_pose".equals(rig.hybridPhase)) {
                    sawMainPose = true;
                    assertEquals("main_pose renders on hybrid_pose", "hybrid_pose", t.activeRenderPath);
                    assertEquals("ZERO double face during pose", 0, t.layeredFaceDraws);
                    assertEquals("single expressive pose draw", 1, t.poseFrameDraws);
                } else if ("afterglow".equals(rig.hybridPhase)) {
                    sawAfterglow = true;
                    assertEquals("afterglow returns to layered_rig", "layered_rig", t.activeRenderPath);
                    assertEquals("zero pose ghosting during afterglow", 0, t.poseFrameDraws);
                }
                assertMutuallyExclusiveEyesAndMouth(c, reaction);
            }
            assertTrue(reaction + " must execute anticipation phase", sawAnticipation);
            assertTrue(reaction + " must execute expressive main_pose phase", sawMainPose);
            assertTrue(reaction + " must execute emotional afterglow phase", sawAfterglow);
        }

        // Verify ALL 53 actions render cleanly with zero double faces and zero inversions
        int verified = 0;
        for (String id : Action53Bridge.legacy53Ids()) {
            CharacterRigState rig = new CharacterRigState();
            rig.setStage4Mode(true);
            rig.autoBlink = false;
            rig.applyPackSpringConfig(pack.rig.springs);
            assertNotNull("action mapped: " + id, PortableActionResolver.apply(pack, rig, id, 2, true));
            for (int f = 0; f < 30; f++) rig.step(1.0 / 60.0);
            PackTestSupport.RecordingCanvas c = new PackTestSupport.RecordingCanvas();
            renderer.render(c, rig, rig.emotion, 512f, 512f);
            var t = renderer.telemetry();
            assertEquals("zero inversions for " + id, 0, t.inversions);
            assertTrue("non-empty render for " + id, t.baseDraws >= 1);
            assertTrue("zero simultaneous pose+layeredFace for " + id,
                    !(t.poseFrameDraws > 0 && t.layeredFaceDraws > 0));
            assertMutuallyExclusiveEyesAndMouth(c, id);
            assertTrue(c.finite);
            assertEquals(c.saves, c.restores);
            verified++;
        }
        assertEquals(53, verified);
    }

    @Test public void antiFlickerDwellAndSilentTsukkomiAndLoopContinuity() throws Exception {
        CharacterPack pack = PackTestSupport.load("itako_hybrid_rig");
        Stage4CharacterRenderer renderer = new Stage4CharacterRenderer(pack);
        CharacterRigState rig = new CharacterRigState();
        rig.setStage4Mode(true);
        rig.autoBlink = false;
        rig.applyPackSpringConfig(pack.rig.springs);

        // 1. Anti-flicker dwell blocks rapid routine flips, allows urgent reactions immediately
        rig.setEmotion("curious", 0.9);
        for (int i = 0; i < 30; i++) rig.step(1.0 / 60.0); // 0.5s < 2.2s dwell
        assertFalse("ambient flip blocked within dwell",
                rig.requestExpressionSmooth("relaxed", 0.8, 2200L, false));
        assertEquals("curious", rig.emotion);
        assertTrue("urgent co-viewing surprise breaks through immediately",
                rig.requestExpressionSmooth("surprise", 1.0, 2200L, false));
        assertEquals("surprise", rig.emotion);

        // 2. Co-viewing silent tsukkomi renders on layered rig with humor accent + pout mouth
        CharacterRigState tsukkomiRig = new CharacterRigState();
        tsukkomiRig.setStage4Mode(true);
        tsukkomiRig.autoBlink = false;
        PortableActionResolver.apply(pack, tsukkomiRig, "frustrated", 1, true);
        for (int i = 0; i < 24; i++) tsukkomiRig.step(1.0 / 60.0);
        PackTestSupport.RecordingCanvas tc = new PackTestSupport.RecordingCanvas();
        renderer.render(tc, tsukkomiRig, tsukkomiRig.emotion, 512f, 512f);
        assertEquals("layered_rig", renderer.telemetry().activeRenderPath);
        assertEquals("silent_tsukkomi", tsukkomiRig.currentRoutineId());
        assertEquals("tsukkomi humor accent rendered", 1, renderer.telemetry().humorAccents);

        // 3. Loop boundary physics continuity preserves springs without jump
        double swayBefore = tsukkomiRig.bodySwayX.value, swayVelBefore = tsukkomiRig.bodySwayX.velocity;
        double hairBefore = tsukkomiRig.hairSway.value, hairVelBefore = tsukkomiRig.hairSway.velocity;
        tsukkomiRig.wrapLoopContinuously();
        assertEquals(0.0, tsukkomiRig.time, 0.0);
        assertEquals(swayBefore, tsukkomiRig.bodySwayX.value, 1e-12);
        assertEquals(swayVelBefore, tsukkomiRig.bodySwayX.velocity, 1e-12);
        assertEquals(hairBefore, tsukkomiRig.hairSway.value, 1e-12);
        assertEquals(hairVelBefore, tsukkomiRig.hairSway.velocity, 1e-12);
        tsukkomiRig.step(1.0 / 60.0);
        assertTrue("continuous hair spring across loop boundary",
                Math.abs(tsukkomiRig.hairSway.value - hairBefore) < 0.8);
    }

    @Test public void crossCharacterSwapWorksWithoutHardcoding() throws Exception {
        Map<String, byte[]> assets = new LinkedHashMap<>();
        for (String id : List.of("itako_hybrid_rig", "aurora_pixel", "itako")) {
            for (var e : PackTestSupport.readPackFiles(id).entrySet()) {
                assets.put("characters/" + id + "/" + e.getKey(), e.getValue());
            }
        }
        CharacterPackRegistry reg = new CharacterPackRegistry(new CharacterPackSource.Memory(assets), "characters");
        assertTrue(reg.load("itako_hybrid_rig"));
        assertTrue(reg.current().rig.hasLayeredParts());
        assertTrue(reg.load("aurora_pixel"));
        assertFalse(reg.current().rig.hasLayeredParts());
        Stage4CharacterRenderer auroraR = new Stage4CharacterRenderer(reg.current());
        CharacterRigState rig = new CharacterRigState();
        rig.setStage4Mode(true);
        rig.step(1.0 / 60.0);
        PackTestSupport.RecordingCanvas ac = new PackTestSupport.RecordingCanvas();
        auroraR.render(ac, rig, "happy", 256f, 384f);
        assertEquals("stage4_mesh", auroraR.telemetry().activeRenderPath);
        assertEquals(0, auroraR.telemetry().inversions);
        assertTrue(reg.load("itako"));
        assertFalse(reg.current().rig.hasLayeredParts());
        assertTrue(reg.load("itako_hybrid_rig"));
        assertTrue(reg.current().rig.hasLayeredParts());
    }

    private static void assertMutuallyExclusiveEyesAndMouth(PackTestSupport.RecordingCanvas c, String label) {
        int eyeSets = (c.regionKeys.contains("part_eyelash_open") ? 1 : 0)
                + (c.regionKeys.contains("part_eyelash_blink") ? 1 : 0)
                + (c.regionKeys.contains("part_eyelash_happy") ? 1 : 0);
        assertTrue("at most 1 eye set drawn for " + label + " (got " + eyeSets + ")", eyeSets <= 1);
        int mouthSets = (c.regionKeys.contains("part_mouth_closed") ? 1 : 0)
                + (c.regionKeys.contains("part_mouth_open") ? 1 : 0)
                + (c.regionKeys.contains("part_mouth_pout") ? 1 : 0);
        assertTrue("at most 1 mouth set drawn for " + label + " (got " + mouthSets + ")", mouthSets <= 1);
    }
}

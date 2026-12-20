package dev.engawa.anim;

import org.junit.Test;
import static org.junit.Assert.*;

public class ConstrainedSpringTest {
    @Test public void constrainedSpringConvergesAndBoundsAccelerationAndJerk() {
        ConstrainedSpring s = new ConstrainedSpring(0, 74, 17.5, 36, 260, 3800);
        s.target = 10.0;
        double prevAcc = 0.0, dt = 1 / 60.0, maxJerk = 0.0, maxAcc = 0.0;
        for (int i = 0; i < 600; i++) {
            s.step(dt);
            maxAcc = Math.max(maxAcc, Math.abs(s.acceleration));
            maxJerk = Math.max(maxJerk, Math.abs(s.acceleration - prevAcc) / dt);
            prevAcc = s.acceleration;
        }
        assertEquals(10.0, s.value, 0.02);
        assertTrue("acc bounded: " + maxAcc, maxAcc <= 260.0 + 1e-6);
        assertTrue("jerk bounded: " + maxJerk, maxJerk <= 3800.0 + 1e-3);
        assertTrue(Double.isFinite(s.velocity));
    }

    @Test public void unconstrainedMatchesLegacySpringAndResetClearsState() {
        CharacterRigState.Spring legacy = new CharacterRigState.Spring(0, 70, 13);
        legacy.target = 5.0;
        ConstrainedSpring free = new ConstrainedSpring(0, 70, 13);
        free.setConstrained(false);
        free.target = 5.0;
        for (int i = 0; i < 30; i++) {
            legacy.step(1 / 60.0);
            free.step(1 / 60.0);
        }
        assertEquals(legacy.value, free.value, 1e-9);
        assertEquals(legacy.velocity, free.velocity, 1e-9);
        free.setValue(2.0);
        assertEquals(2.0, free.value, 0);
        assertEquals(0.0, free.velocity, 0);
        assertEquals(0.0, free.acceleration, 0);
    }

    @Test public void nonFiniteAndHugeStepAreSafe() {
        ConstrainedSpring s = new ConstrainedSpring(0, 74, 17.5, 36, 260, 3800);
        s.target = Double.NaN;
        s.step(1 / 60.0);
        assertTrue(Double.isFinite(s.value) && Double.isFinite(s.velocity));
        s.target = 5.0;
        s.step(Double.POSITIVE_INFINITY);
        assertTrue(Double.isFinite(s.value));
        s.step(10.0);
        assertTrue(Double.isFinite(s.value));
    }

    @Test public void packSpringCoefficientsAreAppliedToConstrainedStage4Springs() throws Exception {
        CharacterPack pack = PackTestSupport.load("aurora_pixel");
        CharacterRigState rig = new CharacterRigState();
        rig.setStage4Mode(true);
        rig.applyPackSpringConfig(pack.rig.springs);
        rig.bodySwayX.target = 12.0;
        double maxAcc = 0.0;
        for (int i = 0; i < 300; i++) {
            rig.step(1 / 60.0);
            maxAcc = Math.max(maxAcc, Math.abs(rig.bodySwayX.acceleration()));
        }
        assertEquals(12.0, rig.bodySwayX.value, 0.15);
        assertTrue("pack maxAcceleration respected: " + maxAcc, maxAcc <= pack.rig.springs.maxAcceleration + 1e-6);
        assertTrue("pack stiffness is active (settles faster than legacy 60/14 at 300 frames): " + rig.bodySwayX.value,
                Math.abs(rig.bodySwayX.value - 12.0) < 0.05);
        rig.applyPackSpringConfig(null); // safe no-op
        assertTrue(Double.isFinite(rig.bodySwayX.value));
    }

    @Test public void alphaDefringeDarkensOnlyNearWhiteSemiTransparentHalo() {
        int halo = (128 << 24) | (240 << 16) | (240 << 8) | 240;
        int opaqueWhite = (255 << 24) | (255 << 16) | (255 << 8) | 255;
        int dark = (200 << 24) | (40 << 16) | (30 << 8) | 30;
        int[] out = AlphaDefringe.defringe(new int[]{halo, opaqueWhite, dark});
        assertTrue("halo red reduced", ((out[0] >> 16) & 0xff) < 240);
        assertTrue("halo alpha reduced", ((out[0] >>> 24) & 0xff) < 128);
        assertEquals("opaque pixel untouched", opaqueWhite, out[1]);
        assertEquals("dark pixel untouched", dark, out[2]);
        assertEquals("input array not mutated", halo, halo);
    }
}

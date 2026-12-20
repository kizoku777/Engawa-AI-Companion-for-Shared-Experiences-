package dev.engawa.anim;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import org.junit.Test;
import static org.junit.Assert.*;

/**
 * Java-port equivalent of Stage 4 Phase 5 53x53 transition jerk evaluation (60 FPS, virtual time).
 * Measures the pose vector (13 style channels + body/turn/nod/ear) third derivative after switching actions.
 */
public class Stage4TransitionMetricsTest {
    static final class Metrics {
        int pairs;
        int highJerk;
        double medianJerk, p95Jerk, meanAmp, maxJerk;
    }

    private static double[] pose(CharacterRigState r) {
        double[] v = new double[19];
        for (int i = 0; i < 13; i++) v[i] = r.styleSprings[i].value;
        v[13] = r.bodySwayX.value;
        v[14] = r.bodyBobY.value;
        v[15] = r.bodyTilt.value;
        v[16] = r.headTurnX.value;
        v[17] = r.headNodY.value;
        v[18] = r.earMood.value * 10.0;
        return v;
    }

    private static double l2(double[] a, double[] b) {
        double s = 0;
        for (int i = 0; i < a.length; i++) { double d = a[i] - b[i]; s += d * d; }
        return Math.sqrt(s);
    }

    static Metrics evaluate(boolean stage4, List<String> ids) {
        Metrics m = new Metrics();
        List<Double> jerks = new ArrayList<>();
        double dt = 1 / 60.0;
        List<String> actionIds = new ArrayList<>(Action53Bridge.ACTIONS.keySet());
        // 53 unique legacy IDs (sad_extra alias excluded when running the canonical 53x53 matrix).
        if (ids != null) actionIds = ids;
        double idleAmpSum = 0; int ampSamples = 0;
        for (String a : actionIds) {
            for (String b : actionIds) {
                CharacterRigState rig = new CharacterRigState();
                rig.autoBlink = false;
                rig.setStage4Mode(stage4);
                rig.setEmotion("idle", 1.0);
                for (int i = 0; i < 18; i++) rig.step(dt);
                rig.triggerAction53(a, 1, false);
                for (int i = 0; i < 6; i++) rig.step(dt);
                rig.triggerAction53(b, 2, false);
                double[][] ring = new double[4][];
                double[] idleBase = pose(rig);
                double maxJ = 0;
                for (int f = 0; f < 26 + 4; f++) {
                    rig.step(dt);
                    double[] cur = pose(rig);
                    ring[f % 4] = cur;
                    if (f >= 3) {
                        double[] x0 = ring[(f - 3) % 4], x1 = ring[(f - 2) % 4], x2 = ring[(f - 1) % 4], x3 = ring[f % 4];
                        double jerkSq = 0;
                        for (int i = 0; i < cur.length; i++) {
                            // third finite difference of position / dt^3
                            double j = (x3[i] - 3 * x2[i] + 3 * x1[i] - x0[i]) / (dt * dt * dt);
                            jerkSq += j * j;
                        }
                        double jerk = Math.sqrt(jerkSq);
                        if (f >= 6) maxJ = Math.max(maxJ, jerk);
                    }
                    if (f >= 8 && f < 20) {
                        double[] cur2 = pose(rig);
                        idleAmpSum += l2(cur2, idleBase);
                        ampSamples++;
                    }
                }
                jerks.add(maxJ);
                if (maxJ > 45000.0) m.highJerk++;
                m.maxJerk = Math.max(m.maxJerk, maxJ);
                m.pairs++;
            }
        }
        double[] arr = jerks.stream().mapToDouble(Double::doubleValue).sorted().toArray();
        m.medianJerk = arr.length == 0 ? 0 : arr[arr.length / 2];
        m.p95Jerk = arr.length == 0 ? 0 : arr[(int) Math.min(arr.length - 1, Math.ceil(arr.length * 0.95) - 1)];
        m.meanAmp = ampSamples == 0 ? 0 : idleAmpSum / ampSamples;
        return m;
    }

    @Test public void all53x53TransitionsHaveZeroHighJerkAndPreserveMotionAmplitude() {
        List<String> ids = Action53Bridge.legacy53Ids();
        assertEquals(53, ids.size());
        Metrics stage4 = evaluate(true, ids);
        System.out.printf("stage4 53x53: pairs=%d highJerk=%d medianJerk=%.1f p95Jerk=%.1f maxJerk=%.1f meanAmp=%.3f%n",
                stage4.pairs, stage4.highJerk, stage4.medianJerk, stage4.p95Jerk, stage4.maxJerk, stage4.meanAmp);
        assertEquals("53x53 transition pairs", 53 * 53, stage4.pairs);
        assertEquals("Stage 4 jerk constraint must eliminate high-jerk transitions", 0, stage4.highJerk);
        assertTrue("motion amplitude must not be shrunk away: " + stage4.meanAmp, stage4.meanAmp >= 3.0);
        assertTrue("median jerk finite/positive: " + stage4.medianJerk, stage4.medianJerk > 0);

        // Legacy V2 (unconstrained) reference on a deterministic subset to demonstrate the port's effect.
        List<String> subset = ids.subList(0, 12);
        Metrics legacy = evaluate(false, subset);
        Metrics stage4Subset = evaluate(true, subset);
        System.out.printf("legacy subset: pairs=%d highJerk=%d maxJerk=%.1f meanAmp=%.3f | stage4 subset maxJerk=%.1f%n",
                legacy.pairs, legacy.highJerk, legacy.maxJerk, legacy.meanAmp, stage4Subset.maxJerk);
        assertTrue("legacy unconstrained reference has higher peak jerk than constrained port",
                legacy.maxJerk > stage4Subset.maxJerk);
    }
}

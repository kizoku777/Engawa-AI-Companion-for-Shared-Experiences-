package dev.muse.research.emotionpolicy;

import java.nio.file.Path;
import java.util.Arrays;
import java.util.HashSet;
import java.util.Set;

/**
 * Dependency-free JVM contract test for the standalone Android inference prototype.
 * Usage: java -cp <classes> dev.muse.research.emotionpolicy.EmotionPolicyRuntimeTest <modelDir>
 */
public final class EmotionPolicyRuntimeTest {
    private static void check(boolean cond, String msg) {
        if (!cond) throw new AssertionError(msg);
    }
    public static void main(String[] args) throws Exception {
        if (args.length < 1) {
            System.err.println("usage: EmotionPolicyRuntimeTest <modelDir>");
            System.exit(2);
        }
        EmotionPolicyRuntime rt = EmotionPolicyRuntime.load(Path.of(args[0]));
        Set<String> presets = new HashSet<>(Arrays.asList(FeatureConstants.PRESETS));
        Set<String> motions = new HashSet<>(Arrays.asList(FeatureConstants.MOTIONS));

        PolicyInput a = new PolicyInput();
        a.activity = "雑談"; a.userUtterance = "今日も話せてよかったね"; a.characterUtterance = "ええ、嬉しいです";
        a.personaExpressiveness = 1.0; a.familiarity = 0.8; a.sharedHistoryValence = 0.6;
        a.occDominant = "joy"; a.occIntensity = 0.6; a.moodValence = 0.5;
        PolicyDecision da = rt.predict(a);
        check(presets.contains(da.preset), "preset not in existing 18: " + da.preset);
        check(motions.contains(da.gesture), "motion not in existing 18: " + da.gesture);
        check(FeatureConstants.motionOf(da.preset).equals(da.gesture), "gesture must derive from preset");
        check(da.confidence >= 0.0 && da.confidence <= 1.0, "confidence range");
        check(da.emotionIntensity >= 0.0 && da.emotionIntensity <= 1.0, "intensity range");

        PolicyInput b = new PolicyInput();
        b.activity = "勉強"; b.userUtterance = ""; b.characterUtterance = "";
        b.silenceMs = 45000; b.prevPreset = "normal2_close"; b.prevRepeatCount = 2;
        PolicyDecision db = rt.predict(b);
        check(presets.contains(db.preset) && motions.contains(db.gesture), "valid vocab");

        PolicyInput c = new PolicyInput();
        c.activity = "雑談"; c.userUtterance = "大切な人と会えなくなった"; c.characterUtterance = "";
        c.userDistress = true; c.occDominant = "distress"; c.occIntensity = 0.7; c.prevPreset = "normal2_close";
        PolicyDecision dc = rt.predict(c);
        check(presets.contains(dc.preset) && motions.contains(dc.gesture), "valid vocab (distress)");

        PolicyInput d = new PolicyInput();
        d.activity = "ゲーム"; d.duplicateEvidence = true; d.prevPreset = "big_smile"; d.prevRepeatCount = 3;
        PolicyDecision dd = rt.predict(d);
        check(presets.contains(dd.preset), "valid vocab (duplicate)");

        // Deterministic: same input twice gives the same output.
        PolicyDecision da2 = rt.predict(a);
        check(da.preset.equals(da2.preset) && da.mode.equals(da2.mode) && da.continuity.equals(da2.continuity), "non-deterministic");

        System.out.println("OK: " + da);
        System.out.println("OK: " + db);
        System.out.println("OK: " + dc);
        System.out.println("OK: " + dd);
    }
}

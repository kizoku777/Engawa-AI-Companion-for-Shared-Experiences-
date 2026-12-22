package dev.muse.research.emotionpolicy;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;

/**
 * Plain-JVM CLI used only by research parity/latency tests. Not part of the Android app.
 * Input TSV columns (29):
 * id, activity, situation, user_utterance, character_utterance, persona_exp, familiarity,
 * shared_history_valence, shared_history_note, turn_index, recent_turn_count, mood_valence,
 * mood_arousal, mood_energy, mood_sleepiness, occ_dominant, occ_intensity,
 * occ_secondary_intensity, continuity_afterglow, confidence, contested, topic_changed,
 * user_distress, humor_mode, humor_serious, prev_preset, prev_repeat_count,
 * duplicate_evidence, silence_ms
 */
public final class EmotionPolicyCli {
    public static void main(String[] args) throws Exception {
        if (args.length < 3) {
            System.err.println("usage: EmotionPolicyCli <modelDir> <input.tsv> <output.tsv>");
            System.exit(2);
        }
        EmotionPolicyRuntime runtime = EmotionPolicyRuntime.load(Path.of(args[0]));
        List<String> lines = Files.readAllLines(Path.of(args[1]), StandardCharsets.UTF_8);
        StringBuilder out = new StringBuilder();
        out.append("id\tpreset\tgesture\temotion\tintensity\ttarget\tmode\tcontinuity\tabstained\tconfidence\tabstain_prob\tpreset_prob\tlatency_us\n");
        int count = 0;
        for (String line : lines) {
            if (line.trim().isEmpty()) continue;
            String[] c = line.split("\t", -1);
            if (c.length < 29) throw new IllegalArgumentException("Expected 29 columns, got " + c.length + " in line: " + line);
            PolicyInput in = new PolicyInput();
            in.activity = c[1]; in.situation = c[2]; in.userUtterance = c[3]; in.characterUtterance = c[4];
            in.personaExpressiveness = Double.parseDouble(c[5]); in.familiarity = Double.parseDouble(c[6]);
            in.sharedHistoryValence = Double.parseDouble(c[7]); in.sharedHistoryNote = c[8];
            in.turnIndex = Integer.parseInt(c[9]); in.recentTurnCount = Integer.parseInt(c[10]);
            in.moodValence = Double.parseDouble(c[11]); in.moodArousal = Double.parseDouble(c[12]);
            in.moodEnergy = Double.parseDouble(c[13]); in.moodSleepiness = Double.parseDouble(c[14]);
            in.occDominant = c[15]; in.occIntensity = Double.parseDouble(c[16]);
            in.occSecondaryIntensity = Double.parseDouble(c[17]); in.continuityAfterglow = Double.parseDouble(c[18]);
            in.confidence = Double.parseDouble(c[19]); in.contested = Boolean.parseBoolean(c[20]);
            in.topicChanged = Boolean.parseBoolean(c[21]); in.userDistress = Boolean.parseBoolean(c[22]);
            in.humorMode = c[23]; in.humorSerious = Boolean.parseBoolean(c[24]); in.prevPreset = c[25];
            in.prevRepeatCount = Integer.parseInt(c[26]); in.duplicateEvidence = Boolean.parseBoolean(c[27]);
            in.silenceMs = Integer.parseInt(c[28]);
            long t0 = System.nanoTime();
            PolicyDecision d = runtime.predict(in);
            long dtUs = (System.nanoTime() - t0) / 1000L;
            out.append(c[0]).append('\t').append(d.preset).append('\t').append(d.gesture).append('\t')
                    .append(d.emotion).append('\t').append(String.format(java.util.Locale.ROOT, "%.6f", d.emotionIntensity)).append('\t')
                    .append(d.target).append('\t').append(d.mode).append('\t').append(d.continuity).append('\t')
                    .append(d.abstained).append('\t').append(String.format(java.util.Locale.ROOT, "%.6f", d.confidence)).append('\t')
                    .append(String.format(java.util.Locale.ROOT, "%.6f", d.abstainProbability)).append('\t')
                    .append(String.format(java.util.Locale.ROOT, "%.6f", d.presetProbability)).append('\t')
                    .append(dtUs).append('\n');
            count++;
        }
        Files.writeString(Path.of(args[2]), out.toString(), StandardCharsets.UTF_8);
        System.out.println("predictions=" + count);
    }
}

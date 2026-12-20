package dev.muse.plus;

import dev.engawa.policy.SpontaneousSpeechGate;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** Shared pure-JVM fixtures for Phase 16 integration tests (no Android runtime required). */
final class Phase16TestSupport {
    private Phase16TestSupport() {}

    static final class MemoryPersistence implements NarrativeMemory.Persistence {
        final Map<String, String> rows = new LinkedHashMap<>();
        @Override public String read(String key) { return rows.get(key); }
        @Override public void write(String key, String value) { rows.put(key, value); }
        @Override public void delete(String key) { rows.remove(key); }
        @Override public List<String> keys(String prefix) {
            List<String> out = new ArrayList<>();
            for (String k : rows.keySet()) if (k.startsWith(prefix)) out.add(k);
            return out;
        }
    }

    /** Fluent feature builder with neutral defaults; only the fields relevant to a test are changed. */
    static final class F {
        float visual = 0.1f, scene = 0.1f, audioConf = 0f, audioAvail = 0f, dialogue = 0f;
        float occIntensity = 0.1f, occArousal = 0.1f, valenceAbs = 0.1f, expectation = 0.05f;
        float payoff = 0f, prediction = 0f, correction = 0f;
        float userSpeaking = 0f, tense = 0.1f;
        float video = 0f, game = 0f, reading = 0f, recency = 0.25f, load = 0.05f;
        float embodiedReady = 1f, duplicate = 0f, budget = 1f;

        F visual(float v) { visual = v; return this; }
        F scene(float v) { scene = v; return this; }
        F audio(float avail, float conf, float dialogue) { audioAvail = avail; audioConf = conf; this.dialogue = dialogue; return this; }
        F occ(float intensity, float arousal, float valenceAbs) { occIntensity = intensity; occArousal = arousal; this.valenceAbs = valenceAbs; return this; }
        F expectation(float v) { expectation = v; return this; }
        F payoff(float v) { payoff = v; return this; }
        F prediction(float v) { prediction = v; return this; }
        F correction(float v) { correction = v; return this; }
        F userSpeaking(float v) { userSpeaking = v; return this; }
        F tense(float v) { tense = v; return this; }
        F video(float v) { video = v; return this; }
        F game(float v) { game = v; return this; }
        F reading(float v) { reading = v; return this; }
        F recency(float v) { recency = v; return this; }
        F load(float v) { load = v; return this; }
        F embodied(float v) { embodiedReady = v; return this; }
        F duplicate(float v) { duplicate = v; return this; }
        F budget(float v) { budget = v; return this; }

        SpontaneousSpeechGate.Features build() {
            return new SpontaneousSpeechGate.Features(visual, scene, audioConf, audioAvail, dialogue,
                    occIntensity, occArousal, valenceAbs, expectation, payoff, prediction, correction,
                    userSpeaking, tense, video, game, reading, recency, load, embodiedReady, duplicate, budget);
        }
    }

    static F f() { return new F(); }

    static CompanionPolicy.Gate gate(boolean consult, CompanionPolicy.Action local) {
        return new CompanionPolicy.Gate(consult, local, consult ? 80 : 20, 50, List.of("test"));
    }
}

package dev.muse.research.emotionpolicy;

/** Output contract limited to the 18 existing PSD presets and their existing motions. */
public final class PolicyDecision {
    public final String preset;
    public final String gesture;
    public final String emotion;
    public final double emotionIntensity;
    public final String target;
    public final String mode;
    public final String continuity;
    public final boolean abstained;
    public final double confidence;
    public final double abstainProbability;
    public final double presetProbability;

    public PolicyDecision(String preset, String gesture, String emotion, double emotionIntensity,
                          String target, String mode, String continuity, boolean abstained,
                          double confidence, double abstainProbability, double presetProbability) {
        this.preset = preset;
        this.gesture = gesture;
        this.emotion = emotion;
        this.emotionIntensity = emotionIntensity;
        this.target = target;
        this.mode = mode;
        this.continuity = continuity;
        this.abstained = abstained;
        this.confidence = confidence;
        this.abstainProbability = abstainProbability;
        this.presetProbability = presetProbability;
    }

    @Override
    public String toString() {
        return "PolicyDecision{preset=" + preset + ", gesture=" + gesture + ", emotion=" + emotion
                + ", intensity=" + emotionIntensity + ", target=" + target + ", mode=" + mode
                + ", continuity=" + continuity + ", abstained=" + abstained + ", confidence=" + confidence + "}";
    }
}

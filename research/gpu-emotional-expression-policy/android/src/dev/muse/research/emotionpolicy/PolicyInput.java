package dev.muse.research.emotionpolicy;

/**
 * Runtime-visible inputs available on Android Engawa for the standalone PSD emotion policy.
 * This is an independent research prototype and is NOT wired into product code.
 * All fields are optional; defaults are conservative. No label/teacher-only fields exist.
 */
public final class PolicyInput {
    public String activity = "";
    public String situation = "";
    public String userUtterance = "";
    public String characterUtterance = "";

    public double personaExpressiveness = 1.0;
    public double familiarity = 0.5;
    public double sharedHistoryValence = 0.0;
    public String sharedHistoryNote = "";
    public int turnIndex = 0;
    public int recentTurnCount = 0;

    public double moodValence = 0.0;
    public double moodArousal = 0.3;
    public double moodEnergy = 0.6;
    public double moodSleepiness = 0.2;
    public String occDominant = "neutral";
    public double occIntensity = 0.3;
    public double occSecondaryIntensity = 0.0;
    public double continuityAfterglow = 0.0;
    public double confidence = 0.88;
    public boolean contested = false;
    public boolean topicChanged = false;
    public boolean userDistress = false;
    public String humorMode = "none";
    public boolean humorSerious = false;
    public String prevPreset = "normal_close";
    public int prevRepeatCount = 0;
    public boolean duplicateEvidence = false;
    public int silenceMs = 0;

    public static PolicyInput minimal() { return new PolicyInput(); }
}

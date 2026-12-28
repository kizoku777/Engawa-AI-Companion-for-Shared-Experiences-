package dev.muse.plus;

/**
 * Staged rollout flags for real-time streaming speech. Experimental streaming TTS is debug-only
 * and default OFF; release builds always fail closed to the existing single-shot speech path.
 */
final class RealtimeSpeechFlags {
    /** Incremental sentence splitting + sequential TTS during chat streaming (default OFF). */
    static final String PREF_STREAMING_TTS = "realtimeStreamingTts";

    private RealtimeSpeechFlags() {}

    /** Pure resolver: release builds always fail closed. */
    static boolean resolveStreamingTts(boolean debugBuild, boolean streamingPref) {
        return debugBuild && streamingPref;
    }

    static boolean streamingTts(Store store) {
        if (store == null) return false;
        return resolveStreamingTts(BuildConfig.DEBUG, RuntimeFlags.on(store, PREF_STREAMING_TTS, false));
    }
}

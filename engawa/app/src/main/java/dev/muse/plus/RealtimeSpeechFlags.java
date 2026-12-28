package dev.muse.plus;

/** Preview defaults apply only to missing preferences. Stored choices take precedence. */
final class RealtimeSpeechFlags {
    /** Incremental sentence splitting + sequential TTS during chat streaming (default OFF). */
    static final String PREF_STREAMING_TTS = "realtimeStreamingTts";

    private RealtimeSpeechFlags() {}

    static boolean resolveStreamingTts(boolean debugBuild, boolean streamingPref) {
        return streamingPref;
    }

    static boolean streamingTts(Store store) {
        if (store == null) return false;
        return resolveStreamingTts(BuildConfig.DEBUG, RuntimeFlags.on(store, PREF_STREAMING_TTS, true));
    }
}

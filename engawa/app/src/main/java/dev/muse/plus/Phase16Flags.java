package dev.muse.plus;

/**
 * Phase 16 unified-experience rollout flags. Every new capability is opt-in and OFF by default;
 * LEGACY behaviour is unchanged while a flag is false. Flags are only writable in debug builds so a
 * release build cannot enable an unverified integration through preferences.
 */
final class Phase16Flags {
    static final String MEMORY = "phase16Memory";
    static final String REFLECTION = "phase16Reflection";
    static final String HUMOR = "phase16Humor";
    static final String EMBODIED_ROUTER = "phase16EmbodiedRouter";
    static final String PERCEPTION = "phase16Perception";
    static final String ESCALATION = "phase16Escalation";
    static final String BUDGET = "phase16Budget";
    static final String EXPERIENCE = "phase16Experience";
    static final String TINY_HUMOR_MODEL = "phase16TinyHumorModel";
    static final String INSIDE_JOKES = "phase16InsideJokes";

    static final String[] ALL = {MEMORY, REFLECTION, HUMOR, EMBODIED_ROUTER, PERCEPTION, ESCALATION,
            BUDGET, EXPERIENCE, TINY_HUMOR_MODEL, INSIDE_JOKES};

    private Phase16Flags() {}

    /** Pure check used by tests: an integration is active only in a debug build with its preference set. */
    static boolean active(boolean debugBuild, boolean preference) {
        return debugBuild && preference;
    }

    static boolean enabled(Store store, String key) {
        if (store == null || key == null || !BuildConfig.DEBUG) return false;
        try { return store.prefs.getBoolean(key, false); } catch (RuntimeException ignored) { return false; }
    }

    /** Developer-only switch; release builds fail closed and return false. */
    static boolean set(Store store, String key, boolean on) {
        if (store == null || key == null || !BuildConfig.DEBUG) return false;
        store.prefs.edit().putBoolean(key, on).apply();
        return true;
    }

    static boolean anyEnabled(Store store) {
        if (store == null || !BuildConfig.DEBUG) return false;
        for (String key : ALL) if (enabled(store, key)) return true;
        return false;
    }
}

package dev.muse.plus;

/**
 * Phase 18 shared long-term memory rollout flags. Every new capability is debug-only and OFF by default;
 * schema v6 migration, tombstone safety and the durable search index are data-safety fixes enabled for all
 * builds, while new memory-context/retention/bridge behavior stays opt-in for evaluation.
 */
final class Phase18Flags {
    static final String SHARED_MEMORY = "phase18SharedMemory";
    static final String MEMORY_CONTEXT = "phase18MemoryContext";
    static final String RETENTION = "phase18Retention";
    static final String REFLECTION_MEMORY = "phase18ReflectionMemory";
    static final String HUMOR_MEMORY = "phase18HumorMemory";
    static final String EVALUATION = "phase18Evaluation";

    static final String[] ALL = {SHARED_MEMORY, MEMORY_CONTEXT, RETENTION,
            REFLECTION_MEMORY, HUMOR_MEMORY, EVALUATION};

    private Phase18Flags() {}

    static boolean active(boolean debugBuild, boolean preference) {
        return debugBuild && preference;
    }

    static boolean enabled(Store store, String key) {
        if (store == null || key == null || !BuildConfig.DEBUG) return false;
        try { return store.prefs.getBoolean(key, false); } catch (RuntimeException ignored) { return false; }
    }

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

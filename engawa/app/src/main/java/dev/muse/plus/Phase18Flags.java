package dev.muse.plus;

/** Preview defaults apply only to missing preferences. Stored choices take precedence. */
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
        return preference;
    }

    static boolean enabled(Store store, String key) {
        if (store == null || key == null) return false;
        try { return store.prefs.getBoolean(key, true); } catch (RuntimeException ignored) { return false; }
    }

    static boolean set(Store store, String key, boolean on) {
        if (store == null || key == null) return false;
        store.prefs.edit().putBoolean(key, on).apply();
        return true;
    }

    static boolean anyEnabled(Store store) {
        if (store == null) return false;
        for (String key : ALL) if (enabled(store, key)) return true;
        return false;
    }
}

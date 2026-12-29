package dev.muse.plus;

/** Preview defaults apply only to missing preferences. Stored choices take precedence. */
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

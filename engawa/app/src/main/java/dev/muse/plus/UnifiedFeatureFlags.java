package dev.muse.plus;

/**
 * Unified Engawa Experience integration flags (Phase 2-8). Every new capability added by the unified
 * integration branch is opt-in and OFF by default. Existing LEGACY / Phase 14 behaviour is unchanged while a
 * flag is false. Flags are independent so a single feature can be evaluated or rolled back without touching the
 * others or the existing safety / privacy / budget gates.
 */
final class UnifiedFeatureFlags {
    static final String MEMORY = "unifiedMemory";
    static final String COGNITION = "unifiedCognition";
    static final String HUMOR = "unifiedHumor";
    static final String PERCEPTION = "unifiedPerception";
    static final String BUDGET = "unifiedBudgetGuard";
    static final String EXPERIENCE = "unifiedExperience";

    private UnifiedFeatureFlags() {}

    static boolean enabled(Store store, String key) {
        if (store == null || key == null) return false;
        try { return store.prefs.getBoolean(key, false); } catch (RuntimeException ignored) { return false; }
    }

    static void set(Store store, String key, boolean on) {
        if (store == null || key == null) return;
        store.prefs.edit().putBoolean(key, on).apply();
    }
}

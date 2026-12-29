package dev.muse.plus;

/** Preview defaults apply only to missing preferences. Stored choices take precedence. */
final class MultiCharacterFlags {
    static final String PREF_ENABLED = "multiCharacterDialoguePrototype";
    private MultiCharacterFlags() {}

    static boolean resolve(boolean debugBuild, boolean preference) { return preference; }

    static boolean enabled(Store store) {
        if (store == null) return false;
        try { return resolve(BuildConfig.DEBUG, store.prefs.getBoolean(PREF_ENABLED, true)); }
        catch (RuntimeException ignored) { return false; }
    }
    static boolean set(Store store, boolean on) {
        if (store == null) return false;
        store.prefs.edit().putBoolean(PREF_ENABLED, on).apply(); return true;
    }
}

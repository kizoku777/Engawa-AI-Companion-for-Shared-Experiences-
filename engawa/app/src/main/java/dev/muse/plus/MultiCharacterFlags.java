package dev.muse.plus;

/** Debug-only default-OFF flag for the multi-character dialogue integration prototype. */
final class MultiCharacterFlags {
    static final String PREF_ENABLED = "multiCharacterDialoguePrototype";
    private MultiCharacterFlags() {}

    static boolean resolve(boolean debugBuild, boolean preference) { return debugBuild && preference; }

    static boolean enabled(Store store) {
        if (store == null || !BuildConfig.DEBUG) return false;
        try { return resolve(true, store.prefs.getBoolean(PREF_ENABLED, false)); }
        catch (RuntimeException ignored) { return false; }
    }
    static boolean set(Store store, boolean on) {
        if (store == null || !BuildConfig.DEBUG) return false;
        store.prefs.edit().putBoolean(PREF_ENABLED, on).apply(); return true;
    }
}

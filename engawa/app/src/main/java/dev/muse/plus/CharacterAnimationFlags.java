package dev.muse.plus;

/** Preview defaults apply only to missing preferences. Stored choices take precedence. */
final class CharacterAnimationFlags {
    enum Mode { LEGACY, V2 }

    static final String PREF_V2 = "characterAnimationV2";
    static final String PREF_LAYERED = "characterAnimationLayeredMotion";
    static final String PREF_EMOTION_DYNAMICS = "characterAnimationEmotionDynamics";
    static final String PREF_HUMOR = "characterAnimationHumor";
    static final String PREF_STAGE4 = "characterAnimationStage4";
    static final String PREF_PORTABLE = "characterAnimationPortablePack";
    /** Fresh installations use the hybrid rig. Explicit Stage4 and legacy choices survive upgrades. */
    static final String DEFAULT_PACK_ID = "itako_hybrid_rig";
    static final String PREF_PACK_ID = "characterPackId";
    static final String PREF_EXTERNAL_PIPELINE = "characterAnimationExternalPipeline";

    private CharacterAnimationFlags() {}

    static Mode resolve(boolean debugBuild, boolean masterPref) {
        return masterPref ? Mode.V2 : Mode.LEGACY;
    }

    static Mode mode(Store store) {
        if (store == null) return Mode.LEGACY;
        boolean master = false;
        try { master = store.prefs.getBoolean(PREF_V2, true); } catch (RuntimeException ignored) {}
        return resolve(BuildConfig.DEBUG, master);
    }

    static boolean layeredMotion(Store store) { return mode(store) == Mode.V2 && flag(store, PREF_LAYERED); }
    static boolean emotionDynamics(Store store) { return mode(store) == Mode.V2 && flag(store, PREF_EMOTION_DYNAMICS); }
    static boolean humor(Store store) { return mode(store) == Mode.V2 && flag(store, PREF_HUMOR); }

    private static boolean flag(Store store, String key) {
        if (store == null) return false;
        try { return store.prefs.getBoolean(key, true); } catch (RuntimeException ignored) { return false; }
    }

    static boolean resolveStage4(boolean debugBuild, boolean masterPref, boolean stage4Pref) {
        return masterPref && stage4Pref;
    }

    static boolean resolvePortable(boolean debugBuild, boolean masterPref, boolean stage4Pref, boolean portablePref) {
        return masterPref && stage4Pref && portablePref;
    }

    static boolean stage4(Store store) {
        return resolveStage4(BuildConfig.DEBUG, flag(store, PREF_V2), flag(store, PREF_STAGE4));
    }

    static boolean resolveExternalPipeline(boolean debugBuild, boolean externalPref) {
        return externalPref;
    }

    static boolean externalPipeline(Store store) {
        return mode(store) == Mode.V2 && resolveExternalPipeline(BuildConfig.DEBUG, flag(store, PREF_EXTERNAL_PIPELINE));
    }

    static boolean psdEmotion(Store store) {
        return flag(store, PsdEmotionExpressionAdapter.PREF_ENABLED);
    }

    /** Portable pack-driven renderer enabled only when Stage4 and portable pref are both on. */
    static boolean portablePack(Store store) {
        return resolvePortable(BuildConfig.DEBUG, flag(store, PREF_V2), flag(store, PREF_STAGE4), flag(store, PREF_PORTABLE));
    }

    /** Unknown or invalid overrides fall back to the original Itako pack. */
    static String packId(Store store) {
        if (store == null) return "itako";
        try {
            String v = store.prefs.getString(PREF_PACK_ID, DEFAULT_PACK_ID);
            return v == null || !v.matches("[a-z0-9_]+") ? "itako" : v;
        } catch (RuntimeException ignored) { return "itako"; }
    }

    /** High-level runtime engine selector for switching between legacy WebP and new hybrid/Stage4 engines. */
    enum EngineMode { LEGACY, HYBRID_RIG, STAGE4_MESH }

    static EngineMode engineMode(Store store) {
        if (!portablePack(store)) return EngineMode.LEGACY;
        String id = packId(store);
        return id.contains("hybrid") ? EngineMode.HYBRID_RIG : EngineMode.STAGE4_MESH;
    }

    static void applyEngineMode(Store store, EngineMode mode) {
        if (store == null || mode == null) return;
        var ed = store.prefs.edit();
        switch (mode) {
            case LEGACY -> ed.putBoolean(PREF_PORTABLE, false)
                    .putBoolean(PREF_STAGE4, false)
                    .putBoolean(PREF_V2, false);
            case HYBRID_RIG -> ed.putBoolean(PREF_V2, true)
                    .putBoolean(PREF_STAGE4, true)
                    .putBoolean(PREF_PORTABLE, true)
                    .putBoolean(PREF_LAYERED, true)
                    .putBoolean(PREF_EMOTION_DYNAMICS, true)
                    .putBoolean(PREF_HUMOR, true)
                    .putString(PREF_PACK_ID, DEFAULT_PACK_ID);
            case STAGE4_MESH -> ed.putBoolean(PREF_V2, true)
                    .putBoolean(PREF_STAGE4, true)
                    .putBoolean(PREF_PORTABLE, true)
                    .putString(PREF_PACK_ID, "itako");
        }
        ed.apply();
    }

    /** Switches active portable character pack id cleanly (leaves cognitive/memory state untouched). */
    static void setPackId(Store store, String packId) {
        if (store == null || packId == null || !packId.matches("[a-z0-9_]+")) return;
        store.prefs.edit()
                .putBoolean(PREF_V2, true)
                .putBoolean(PREF_STAGE4, true)
                .putBoolean(PREF_PORTABLE, true)
                .putString(PREF_PACK_ID, packId)
                .apply();
    }

    static String engineModeLabel(EngineMode mode) {
        if (mode == null) return "既存方式 (Legacy WebP)";
        return switch (mode) {
            case HYBRID_RIG -> "ハイブリッド 2.5D リグ（新方式）";
            case STAGE4_MESH -> "Stage4 メッシュ（比較用）";
            case LEGACY -> "既存方式 (Legacy WebP)";
        };
    }
}

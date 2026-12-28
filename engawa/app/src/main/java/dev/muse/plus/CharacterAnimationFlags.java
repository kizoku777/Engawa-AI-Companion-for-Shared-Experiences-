package dev.muse.plus;

/**
 * Staged rollout flags for the character animation engine (Phase 15: Stage 4 portable pack path).
 * Default is LEGACY. New engines are reachable only in debug builds with the master preference enabled,
 * and each stage is default OFF. Release builds always fail closed to LEGACY.
 */
final class CharacterAnimationFlags {
    enum Mode { LEGACY, V2 }

    static final String PREF_V2 = "characterAnimationV2";
    static final String PREF_LAYERED = "characterAnimationLayeredMotion";
    static final String PREF_EMOTION_DYNAMICS = "characterAnimationEmotionDynamics";
    static final String PREF_HUMOR = "characterAnimationHumor";
    /** Stage 4 Method G mesh/physics integration; default false (debug-only developer switch). */
    static final String PREF_STAGE4 = "characterAnimationStage4";
    /** Pack-driven portable renderer; requires Stage 4 flag; default false. */
    static final String PREF_PORTABLE = "characterAnimationPortablePack";
    /** Selected pack id override; empty = default bundled "itako". */
    static final String PREF_PACK_ID = "characterPackId";
    /** Experimental external-animation-pipeline runtime (Arm C): debug-only, default OFF; release fails closed. */
    static final String PREF_EXTERNAL_PIPELINE = "characterAnimationExternalPipeline";

    private CharacterAnimationFlags() {}

    /** Pure resolver (unit-testable): release builds always fail closed to LEGACY. */
    static Mode resolve(boolean debugBuild, boolean masterPref) {
        return debugBuild && masterPref ? Mode.V2 : Mode.LEGACY;
    }

    static Mode mode(Store store) {
        if (store == null) return Mode.LEGACY;
        boolean master = false;
        try { master = store.prefs.getBoolean(PREF_V2, false); } catch (RuntimeException ignored) {}
        return resolve(BuildConfig.DEBUG, master);
    }

    static boolean layeredMotion(Store store) { return mode(store) == Mode.V2 && flag(store, PREF_LAYERED); }
    static boolean emotionDynamics(Store store) { return mode(store) == Mode.V2 && flag(store, PREF_EMOTION_DYNAMICS); }
    static boolean humor(Store store) { return mode(store) == Mode.V2 && flag(store, PREF_HUMOR); }

    private static boolean flag(Store store, String key) {
        if (store == null) return false;
        try { return store.prefs.getBoolean(key, false); } catch (RuntimeException ignored) { return false; }
    }

    static boolean resolveStage4(boolean debugBuild, boolean masterPref, boolean stage4Pref) {
        return debugBuild && masterPref && stage4Pref;
    }

    static boolean resolvePortable(boolean debugBuild, boolean masterPref, boolean stage4Pref, boolean portablePref) {
        return debugBuild && masterPref && stage4Pref && portablePref;
    }

    /** Stage 4 Method G enabled only in debug builds with master + Stage4 prefs; release is LEGACY. */
    static boolean stage4(Store store) {
        return resolveStage4(BuildConfig.DEBUG, flag(store, PREF_V2), flag(store, PREF_STAGE4));
    }

    /** Pure resolver for Arm C external animation pipeline: release builds always fail closed to false. */
    static boolean resolveExternalPipeline(boolean debugBuild, boolean externalPref) {
        return debugBuild && externalPref;
    }

    /** Arm C external animation pipeline enabled only in debug builds with explicit opt-in pref. */
    static boolean externalPipeline(Store store) {
        return resolveExternalPipeline(BuildConfig.DEBUG, flag(store, PREF_EXTERNAL_PIPELINE));
    }

    /** Portable pack-driven renderer enabled only when Stage4 and portable pref are both on. */
    static boolean portablePack(Store store) {
        return resolvePortable(BuildConfig.DEBUG, flag(store, PREF_V2), flag(store, PREF_STAGE4), flag(store, PREF_PORTABLE));
    }

    /** Requested pack id (default "itako"); validated by the registry before use. */
    static String packId(Store store) {
        if (store == null) return "itako";
        try {
            String v = store.prefs.getString(PREF_PACK_ID, "itako");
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

    /** Switches runtime rendering mode between Legacy WebP, Hybrid 2.5D Rig, and Stage 4 Mesh (debug builds). */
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
                    .putString(PREF_PACK_ID, "itako_hybrid_rig");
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

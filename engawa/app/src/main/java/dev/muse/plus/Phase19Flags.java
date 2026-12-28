package dev.muse.plus;

import java.util.Locale;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicLong;

/** Preview defaults apply only to missing preferences. Stored choices take precedence. */
final class Phase19Flags {
    static final String PREF_MODE = "phase19Mode";
    static final String PREF_OPT_IN = "phase19ExplicitOptIn";
    static final String LEGACY = "legacy", SHADOW = "shadow", ON = "on";

    enum Mode { LEGACY, SHADOW, EXPLICIT_OPT_IN }

    private static final AtomicLong SHADOW_CALLS = new AtomicLong();
    private static final AtomicLong SHADOW_ATTRIBUTED = new AtomicLong();
    private static final AtomicLong SHADOW_DUPLICATE = new AtomicLong();
    private static final AtomicLong SHADOW_UNCERTAIN = new AtomicLong();
    private static final AtomicLong SHADOW_DEVICE_ONLY = new AtomicLong();
    private static final AtomicLong SHADOW_TEXT = new AtomicLong();
    private static final AtomicLong SHADOW_IMAGE = new AtomicLong();
    private static final AtomicLong SHADOW_SILENT = new AtomicLong();
    private static final AtomicInteger SHADOW_INJECTION = new AtomicInteger();
    private static volatile String LAST_SHADOW = "";

    private Phase19Flags() {}

    /** Pure resolver; also used by JVM tests without Android. Release or unknown values fail closed. */
    static Mode resolveMode(String raw, boolean explicitOptIn, boolean debugBuild) {
        if (raw == null) return Mode.LEGACY;
        String v = raw.strip().toLowerCase(Locale.ROOT);
        if (SHADOW.equals(v)) return Mode.SHADOW;
        if (ON.equals(v) && explicitOptIn) return Mode.EXPLICIT_OPT_IN;
        return Mode.LEGACY;
    }

    static Mode mode(Store store) {
        if (store == null) return Mode.LEGACY;
        String raw = null;
        boolean optIn = false;
        try {
            raw = store.prefs.getString(PREF_MODE, ON);
            optIn = store.prefs.getBoolean(PREF_OPT_IN, true);
        } catch (RuntimeException ignored) {}
        return resolveMode(raw, optIn, BuildConfig.DEBUG);
    }

    static boolean active(Store store) { return mode(store) != Mode.LEGACY; }

    static boolean optIn(Store store) { return mode(store) == Mode.EXPLICIT_OPT_IN; }

    static boolean shadow(Store store) { return mode(store) == Mode.SHADOW; }

    static boolean setDeveloperMode(Store store, Mode mode) {
        if (store == null) return false;
        Mode next = mode == null ? Mode.LEGACY : mode;
        boolean ok = store.prefs.edit()
                .putString(PREF_MODE, next == Mode.SHADOW ? SHADOW : next == Mode.EXPLICIT_OPT_IN ? ON : LEGACY)
                .putBoolean(PREF_OPT_IN, next == Mode.EXPLICIT_OPT_IN)
                .commit();
        if (ok) resetCounters();
        return ok;
    }

    static void resetCounters() {
        SHADOW_CALLS.set(0); SHADOW_ATTRIBUTED.set(0); SHADOW_DUPLICATE.set(0); SHADOW_UNCERTAIN.set(0);
        SHADOW_DEVICE_ONLY.set(0); SHADOW_TEXT.set(0); SHADOW_IMAGE.set(0); SHADOW_SILENT.set(0);
        SHADOW_INJECTION.set(0); LAST_SHADOW = "";
    }

    /** Numeric/short-code-only shadow diagnostics; never stores raw screen text or handles. */
    static void shadowObserved(String platform, boolean attributionPresent, boolean duplicate, boolean uncertain,
                               String consultation, boolean injection) {
        SHADOW_CALLS.incrementAndGet();
        if (attributionPresent) SHADOW_ATTRIBUTED.incrementAndGet();
        if (duplicate) SHADOW_DUPLICATE.incrementAndGet();
        if (uncertain) SHADOW_UNCERTAIN.incrementAndGet();
        if (injection) SHADOW_INJECTION.incrementAndGet();
        String c = consultation == null ? "" : consultation;
        if (c.contains("DEVICE")) SHADOW_DEVICE_ONLY.incrementAndGet();
        else if (c.contains("SILENT")) SHADOW_SILENT.incrementAndGet();
        else if (c.contains("IMAGE")) SHADOW_IMAGE.incrementAndGet();
        else if (c.contains("TEXT")) SHADOW_TEXT.incrementAndGet();
        LAST_SHADOW = "platform=" + (platform == null ? "UNKNOWN" : platform)
                + " attributed=" + (attributionPresent ? 1 : 0) + " duplicate=" + (duplicate ? 1 : 0)
                + " uncertain=" + (uncertain ? 1 : 0) + " consult=" + c
                + " injection=" + (injection ? 1 : 0);
    }

    static String lastShadow() { return LAST_SHADOW; }

    static String summaryJson() {
        return String.format(Locale.ROOT,
                "{\"calls\":%d,\"attributed\":%d,\"duplicate\":%d,\"uncertain\":%d,\"deviceOnly\":%d,"
                        + "\"text\":%d,\"image\":%d,\"silent\":%d,\"injection\":%d,\"last\":\"%s\"}",
                SHADOW_CALLS.get(), SHADOW_ATTRIBUTED.get(), SHADOW_DUPLICATE.get(), SHADOW_UNCERTAIN.get(),
                SHADOW_DEVICE_ONLY.get(), SHADOW_TEXT.get(), SHADOW_IMAGE.get(), SHADOW_SILENT.get(),
                SHADOW_INJECTION.get(), LAST_SHADOW.replace("\"", "'"));
    }
}

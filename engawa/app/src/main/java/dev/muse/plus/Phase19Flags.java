package dev.muse.plus;

import java.util.Locale;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicLong;

/**
 * Phase 19 rollout gate for Social &amp; Web screen understanding. The default is LEGACY (nothing changes).
 * SHADOW and the explicit verification opt-in are reachable only in debug builds through developer preferences
 * ({@code phase19Mode=shadow} or {@code phase19Mode=on} together with {@code phase19ExplicitOptIn=true}).
 * Release builds always resolve to LEGACY; an unknown value also fails closed to LEGACY. SHADOW only computes
 * numeric diagnostics and never changes lines, decisions, memory, body, budget or API calls.
 *
 * <p>No normal settings UI is added. Existing Phase 16 flags remain independent; when Phase 19 is explicitly
 * opted in, the unified experience path can run without requiring the Phase 16 flags.</p>
 */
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
        if (!debugBuild || raw == null) return Mode.LEGACY;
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
            raw = store.prefs.getString(PREF_MODE, LEGACY);
            optIn = store.prefs.getBoolean(PREF_OPT_IN, false);
        } catch (RuntimeException ignored) {}
        return resolveMode(raw, optIn, BuildConfig.DEBUG);
    }

    static boolean active(Store store) { return mode(store) != Mode.LEGACY; }

    static boolean optIn(Store store) { return mode(store) == Mode.EXPLICIT_OPT_IN; }

    static boolean shadow(Store store) { return mode(store) == Mode.SHADOW; }

    /** Developer-only switch: debug builds may select SHADOW or the explicit verification opt-in. */
    static boolean setDeveloperMode(Store store, Mode mode) {
        if (store == null || !BuildConfig.DEBUG) return false;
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

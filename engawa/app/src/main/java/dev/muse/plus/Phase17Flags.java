package dev.muse.plus;

import java.util.Locale;
import java.util.concurrent.atomic.AtomicLong;

/**
 * Phase 17 rollout gate. The default is LEGACY (nothing read, written or called). SHADOW and the explicit
 * verification opt-in are reachable only in debug builds through developer preferences
 * ({@code phase17Mode=shadow} or {@code phase17Mode=on} together with {@code phase17ExplicitOptIn=true}).
 * Release builds always resolve to LEGACY; an unknown value also fails closed to LEGACY. In SHADOW the new
 * path may only compute diagnostic values and numeric counters: it must never alter decisions, memory, body,
 * budget or API calls. EXPLICIT_OPT_IN is the only mode in which the Phase 17 coordinator may write Phase 16
 * derived records and arbitrate output, and it still never adds a paid API call by itself.
 */
final class Phase17Flags {
    static final String PREF_MODE = "phase17Mode";
    static final String PREF_OPT_IN = "phase17ExplicitOptIn";
    static final String LEGACY = "legacy", SHADOW = "shadow", ON = "on";

    enum Mode { LEGACY, SHADOW, EXPLICIT_OPT_IN }

    private static final AtomicLong SHADOW_CALLS = new AtomicLong();
    private static final AtomicLong SHADOW_SPEAK_LEGACY = new AtomicLong();
    private static final AtomicLong SHADOW_SPEAK_PROPOSED = new AtomicLong();
    private static final AtomicLong SHADOW_AGREE = new AtomicLong();
    private static final AtomicLong SHADOW_VETOES = new AtomicLong();
    private static final AtomicLong OPT_IN_CALLS = new AtomicLong();
    private static final AtomicLong OPT_IN_ACTIONS = new AtomicLong();
    private static final AtomicLong OPT_IN_VETOES = new AtomicLong();
    private static volatile String LAST_CHANNEL = "";

    private Phase17Flags() {}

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
        SHADOW_CALLS.set(0); SHADOW_SPEAK_LEGACY.set(0); SHADOW_SPEAK_PROPOSED.set(0);
        SHADOW_AGREE.set(0); SHADOW_VETOES.set(0); OPT_IN_CALLS.set(0); OPT_IN_ACTIONS.set(0);
        OPT_IN_VETOES.set(0); LAST_CHANNEL = "";
    }

    static void shadowObserved(boolean legacySpeaks, boolean proposedSpeaks, boolean vetoed) {
        SHADOW_CALLS.incrementAndGet();
        if (legacySpeaks) SHADOW_SPEAK_LEGACY.incrementAndGet();
        if (proposedSpeaks) SHADOW_SPEAK_PROPOSED.incrementAndGet();
        if (legacySpeaks == proposedSpeaks) SHADOW_AGREE.incrementAndGet();
        if (vetoed) SHADOW_VETOES.incrementAndGet();
    }

    static void optInAction(boolean replaced, boolean vetoed, String channel) {
        OPT_IN_CALLS.incrementAndGet();
        if (replaced) OPT_IN_ACTIONS.incrementAndGet();
        if (vetoed) OPT_IN_VETOES.incrementAndGet();
        if (channel != null) LAST_CHANNEL = channel;
    }

    static String lastChannel() { return LAST_CHANNEL; }

    /** Numbers only; safe for developer diagnostics. */
    static String summary() {
        return "shadow calls=" + SHADOW_CALLS.get() + " speakLegacy=" + SHADOW_SPEAK_LEGACY.get()
                + " speakProposed=" + SHADOW_SPEAK_PROPOSED.get() + " agree=" + SHADOW_AGREE.get()
                + " vetoes=" + SHADOW_VETOES.get() + " / optIn calls=" + OPT_IN_CALLS.get()
                + " actions=" + OPT_IN_ACTIONS.get() + " vetoes=" + OPT_IN_VETOES.get()
                + (LAST_CHANNEL.isEmpty() ? "" : " last=" + LAST_CHANNEL);
    }
}

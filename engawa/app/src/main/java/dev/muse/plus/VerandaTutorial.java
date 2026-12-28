package dev.muse.plus;

import android.content.SharedPreferences;

/**
 * Progressive, non-blocking touch-to-learn tutorial controller (Phase 4).
 *
 * <p>Shows at most ONE gentle contextual hint at a time, permanently records each hint once
 * seen/completed, never blocks user gestures with stacked modals, never enables observation or
 * external sending on completion, and can be replayed anytime from Settings.</p>
 */
final class VerandaTutorial {
    enum Step {
        TAP_CHARACTER("uxTutTap", "キャラクターをタップすると、すぐにお話しできます", "nod"),
        TOGETHER_START("uxTutTogether", "下の「一緒に過ごす」から、他のアプリの上でも一緒に過ごせます", "happy"),
        TACHIE_SETUP("uxTutTachie", "「人物 → プロフィール」から東北イタコさんのPSD立ち絵を取り込めます", "happy"),
        DRAG_OVERLAY("uxTutDrag", "ドラッグで好きな位置へ動かせます。長押しでメニューも開けます", "curious_lean"),
        STOP_OBSERVATION("uxTutStop", "観察は長押しメニューや設定からいつでもすぐに止められます", "rest"),
        MEMORIES_VIEW("uxTutMemories", "共同体験や日記はここで見返したり、いつでも訂正・削除できます", "read");

        final String prefKey;
        final String message;
        final String hintClip;

        Step(String prefKey, String message, String hintClip) {
            this.prefKey = prefKey;
            this.message = message;
            this.hintClip = hintClip;
        }
    }

    static boolean isDone(SharedPreferences prefs, Step step) {
        if (prefs == null || step == null) return true;
        if (step == Step.TAP_CHARACTER && prefs.getBoolean("seenVerandaHint", false)) return true;
        return prefs.getBoolean(step.prefKey, false);
    }

    static void markDone(SharedPreferences prefs, Step step) {
        if (prefs == null || step == null) return;
        SharedPreferences.Editor edit = prefs.edit().putBoolean(step.prefKey, true);
        if (step == Step.TAP_CHARACTER) edit.putBoolean("seenVerandaHint", true);
        edit.apply();
    }

    /** Returns the next single contextual hint for the Veranda home screen, or null if all home hints are done. */
    static Step nextHomeHint(SharedPreferences prefs, boolean overlayRunning) {
        if (prefs == null) return null;
        if (!isDone(prefs, Step.TAP_CHARACTER)) return Step.TAP_CHARACTER;
        if (!overlayRunning && !isDone(prefs, Step.TOGETHER_START)) return Step.TOGETHER_START;
        if (overlayRunning && !isDone(prefs, Step.STOP_OBSERVATION)) return Step.STOP_OBSERVATION;
        return null;
    }

    /**
     * Extended home hint selector that also points users without a PSD standing-art pack to the
     * optional Tohoku Itako PSD import screen once the core hints have been acknowledged.
     */
    static Step nextHomeHint(SharedPreferences prefs, boolean overlayRunning, boolean hasPsdTachie) {
        Step base = nextHomeHint(prefs, overlayRunning);
        if (base != null) return base;
        if (!overlayRunning && !hasPsdTachie && !isDone(prefs, Step.TACHIE_SETUP)) {
            return Step.TACHIE_SETUP;
        }
        return null;
    }

    /** Returns the single one-time hint for the overlay badge, or null if already seen. */
    static Step nextOverlayHint(SharedPreferences prefs) {
        if (prefs == null) return null;
        if (!isDone(prefs, Step.DRAG_OVERLAY)) return Step.DRAG_OVERLAY;
        return null;
    }

    /** Returns the single one-time hint for the Memories tab, or null if already seen. */
    static Step nextMemoriesHint(SharedPreferences prefs) {
        if (prefs == null) return null;
        if (!isDone(prefs, Step.MEMORIES_VIEW)) return Step.MEMORIES_VIEW;
        return null;
    }

    /** Resets all interactive tutorial hints so the user can replay them from Settings. */
    static void resetAll(SharedPreferences prefs) {
        if (prefs == null) return;
        SharedPreferences.Editor edit = prefs.edit().putBoolean("seenVerandaHint", false);
        for (Step s : Step.values()) edit.putBoolean(s.prefKey, false);
        edit.apply();
    }

    private VerandaTutorial() {}
}

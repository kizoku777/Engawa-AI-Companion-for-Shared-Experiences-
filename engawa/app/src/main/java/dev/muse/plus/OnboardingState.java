package dev.muse.plus;

import android.content.SharedPreferences;

/**
 * Pure Java state machine and persistence contract for the 6-step first-run onboarding
 * formally adopted in Issue #5 §9 & §8.4 (Phase 3).
 *
 * <p>Guarantees:</p>
 * <ul>
 *   <li>Zero mandatory inputs: every step can be skipped or changed later.</li>
 *   <li>Existing users (with prior prefs/data) are never forced through onboarding and never lose data.</li>
 *   <li>Mid-flow app kill or rotation resumes cleanly at the saved step.</li>
 *   <li>Observation ({@code observe}, {@code audioContext}) and cloud sharing ({@code shareContext},
 *       {@code deepseekImages}) remain OFF unless explicitly confirmed on Step 5.</li>
 * </ul>
 */
final class OnboardingState {
    static final int STEP_WELCOME = 0;       // 1. はじめまして
    static final int STEP_TACHIE_SETUP = 1;  // 2. 立ち絵の準備（任意）
    static final int STEP_ABOUT_YOU = 2;     // 3. あなたのことを教えてください
    static final int STEP_HOW_TO_SPEND = 3;  // 4. どんなふうに過ごしましょうか？
    static final int STEP_CHAT_PREP = 4;     // 5. 会話の準備
    static final int STEP_OBSERVE_PREP = 5;  // 6. 一緒に見るための準備
    static final int STEP_READY = 6;         // 7. これからよろしくお願いしますね
    static final int TOTAL_STEPS = 7;

    static final String KEY_COMPLETED = "uxOnboardingCompleted";
    static final String KEY_STARTED = "uxOnboardingStarted";
    static final String KEY_STEP = "uxOnboardingStep";

    // Optional personalization & UX preferences (mapped cleanly to existing or minimal keys)
    static final String KEY_USER_CALL_NAME = "userCallName";
    static final String KEY_SPEECH_TONE = "userSpeechTone";       // auto / polite / friendly
    static final String KEY_USER_LIKES = "userLikes";
    static final String KEY_THINKING_DEPTH = "thinkingDepth";     // light / natural / deep
    static final String KEY_REACTION_MODE = "reactionMode";       // body_only / bubble_and_body
    static final String KEY_OVERLAY_SIDE = "overlayStartSide";    // right / left
    static final String KEY_SPOILER_GUARD = "spoilerGuard";       // default true

    static final String TONE_AUTO = "auto";
    static final String TONE_POLITE = "polite";
    static final String TONE_FRIENDLY = "friendly";

    static final String DEPTH_LIGHT = "light";
    static final String DEPTH_NATURAL = "natural";
    static final String DEPTH_DEEP = "deep";

    static final String REACT_BODY_ONLY = "body_only";
    static final String REACT_BUBBLE_BODY = "bubble_and_body";

    static final String SIDE_RIGHT = "right";
    static final String SIDE_LEFT = "left";

    static final String PSD_TACHIE_SOURCE_URL = "https://seiga.nicovideo.jp/seiga/im10573336";
    static final String PSD_TACHIE_SOURCE_LABEL = "立ち東北イタコ素材（akihiyo 様 / ニコニコ静画 im10573336）";

    record PreviewReaction(String clipId, String expression, String bubbleText) {}

    /**
     * Determines whether onboarding should open at startup.
     *
     * @param prefs SharedPreferences captured BEFORE SettingsMigration runs (or already migrated)
     * @param brandNewBeforeMigration true only when prefs were completely empty prior to migration
     * @param hasExistingUserData true when SQLite already holds chat/memory/narrative rows
     * @param forceReplay true when explicitly triggered from Settings or instrumentation extra
     */
    static boolean shouldShow(SharedPreferences prefs, boolean brandNewBeforeMigration,
                              boolean hasExistingUserData, boolean forceReplay) {
        if (forceReplay) return true;
        if (prefs == null) return false;
        if (prefs.getBoolean(KEY_COMPLETED, false)) return false;
        // Resuming an interrupted onboarding session
        if (prefs.getBoolean(KEY_STARTED, false)) return true;
        // Existing user protection: never force onboarding if prior preferences or data exist
        if (hasExistingUserData
                || prefs.contains("joinedV1")
                || prefs.contains("mode")
                || (!brandNewBeforeMigration && prefs.getInt(SettingsMigration.KEY_VERSION, 0) > 0)) {
            prefs.edit().putBoolean(KEY_COMPLETED, true).apply();
            return false;
        }
        return brandNewBeforeMigration;
    }

    static int savedStep(SharedPreferences prefs) {
        if (prefs == null) return STEP_WELCOME;
        int step = prefs.getInt(KEY_STEP, STEP_WELCOME);
        return Math.max(STEP_WELCOME, Math.min(STEP_READY, step));
    }

    static void saveStep(SharedPreferences prefs, int step) {
        if (prefs == null) return;
        int clamped = Math.max(STEP_WELCOME, Math.min(STEP_READY, step));
        prefs.edit()
                .putBoolean(KEY_STARTED, true)
                .putInt(KEY_STEP, clamped)
                .apply();
    }

    /** Step 2: Saves optional personalization fields (empty values allowed). */
    static void saveAboutYou(SharedPreferences prefs, String callName, String tone, String likes) {
        if (prefs == null) return;
        String cleanName = callName == null ? "" : callName.strip();
        if (cleanName.length() > 32) cleanName = cleanName.substring(0, 32);
        String cleanLikes = likes == null ? "" : likes.strip();
        if (cleanLikes.length() > 160) cleanLikes = cleanLikes.substring(0, 160);
        String validTone = (TONE_POLITE.equals(tone) || TONE_FRIENDLY.equals(tone)) ? tone : TONE_AUTO;
        prefs.edit()
                .putString(KEY_USER_CALL_NAME, cleanName)
                .putString(KEY_SPEECH_TONE, validTone)
                .putString(KEY_USER_LIKES, cleanLikes)
                .apply();
    }

    /**
     * Step 3: Saves companion spending style without ever enabling observation or cloud sharing.
     * Maps thinking depth presets to conservative hourly call caps per Issue #5 §8.3.
     */
    static void saveHowToSpend(SharedPreferences prefs, String frequencyPreset, String thinkingDepth,
                               String reactionMode, int characterSizeDp, String startSide,
                               boolean saveHistory, boolean saveNarrative, boolean spoilerGuard,
                               int lifeSupportLevel) {
        if (prefs == null) return;
        String preset = switch (frequencyPreset == null ? "" : frequencyPreset) {
            case SettingsMigration.PRESET_QUIET -> SettingsMigration.PRESET_QUIET;
            case SettingsMigration.PRESET_LIVELY -> SettingsMigration.PRESET_LIVELY;
            default -> SettingsMigration.PRESET_BALANCED;
        };
        SettingsMigration.applyPreset(prefs, preset);

        String depth = (DEPTH_LIGHT.equals(thinkingDepth) || DEPTH_DEEP.equals(thinkingDepth))
                ? thinkingDepth : DEPTH_NATURAL;
        int callsPerHour = switch (depth) {
            case DEPTH_LIGHT -> 30;
            case DEPTH_DEEP -> 100;
            default -> 60;
        };

        String react = REACT_BODY_ONLY.equals(reactionMode) ? REACT_BODY_ONLY : REACT_BUBBLE_BODY;
        int clampedSize = Math.max(84, Math.min(148, characterSizeDp));
        String side = SIDE_LEFT.equals(startSide) ? SIDE_LEFT : SIDE_RIGHT;
        int clampedLife = Math.max(0, Math.min(3, lifeSupportLevel));

        SharedPreferences.Editor edit = prefs.edit()
                .putString(KEY_THINKING_DEPTH, depth)
                .putInt("observeCallsPerHour", callsPerHour)
                .putString(KEY_REACTION_MODE, react)
                .putBoolean("preferSilent", REACT_BODY_ONLY.equals(react) || SettingsMigration.PRESET_QUIET.equals(preset))
                .putInt("characterSize", clampedSize)
                .putString(KEY_OVERLAY_SIDE, side)
                .putBoolean("history", saveHistory)
                .putBoolean("narrativeMemory", saveNarrative)
                .putBoolean(KEY_SPOILER_GUARD, spoilerGuard)
                .putInt("lifeSupport", clampedLife);
        if (SIDE_LEFT.equals(side)) edit.putInt("x", 0);
        edit.apply();
    }

    /**
     * Step 4: Saves chat preparation (API optional; defers cleanly to device-only if skipped).
     * Never writes raw API key into SharedPreferences (caller stores key via Android Keystore).
     */
    static void saveChatPrep(SharedPreferences prefs, boolean useDeepSeek, boolean keyRegistered,
                             int dailyBudgetCents, int monthlyBudgetCents) {
        if (prefs == null) return;
        int day = Math.max(0, Math.min(9_999_999, dailyBudgetCents));
        int month = Math.max(0, Math.min(9_999_999, monthlyBudgetCents));
        SharedPreferences.Editor edit = prefs.edit()
                .putInt("dailyBudgetCents", day)
                .putInt("monthlyBudgetCents", month);
        if (useDeepSeek && keyRegistered) {
            edit.putString("mode", "cloud").putString("provider", "deepseek");
        } else if (!"mock".equals(prefs.getString("mode", ""))) {
            edit.putString("mode", Ai.DEVICE);
        }
        edit.apply();
    }

    /**
     * Step 5: Saves explicit observation & external sharing consent separately (Issue #5 §8.4).
     * Observation is NEVER enabled unless {@code confirmedObserve} is explicitly true.
     * Cloud sharing is strictly separate and cannot enable images without sharing.
     */
    static void saveObserveConsent(SharedPreferences prefs, boolean confirmedObserve,
                                   boolean allowAudioContext, boolean allowCloudShare,
                                   boolean allowCloudImages) {
        if (prefs == null) return;
        boolean audio = confirmedObserve && allowAudioContext;
        boolean images = allowCloudShare && allowCloudImages;
        SharedPreferences.Editor edit = prefs.edit()
                .putBoolean("observe", confirmedObserve)
                .putBoolean("audioContext", audio)
                .putBoolean("shareContext", allowCloudShare)
                .putBoolean("deepseekImages", images)
                .putBoolean("ordinaryApps", confirmedObserve);
        if (confirmedObserve) {
            edit.putBoolean("joinedV1", true);
        }
        edit.apply();
    }

    /** Completes onboarding so it will not repeat on subsequent launches. */
    static void complete(SharedPreferences prefs) {
        if (prefs == null) return;
        prefs.edit()
                .putBoolean(KEY_COMPLETED, true)
                .putBoolean(KEY_STARTED, false)
                .putInt(KEY_STEP, STEP_READY)
                .apply();
    }

    /**
     * Skips onboarding safely: marks complete and guarantees fail-closed defaults
     * (observation OFF, cloud sharing OFF, no unintended consent expansion).
     */
    static void skipSafely(SharedPreferences prefs) {
        if (prefs == null) return;
        SharedPreferences.Editor edit = prefs.edit()
                .putBoolean(KEY_COMPLETED, true)
                .putBoolean(KEY_STARTED, false)
                .putInt(KEY_STEP, STEP_WELCOME);
        if (!prefs.contains("observe")) edit.putBoolean("observe", false);
        if (!prefs.contains("audioContext")) edit.putBoolean("audioContext", false);
        if (!prefs.contains("shareContext")) edit.putBoolean("shareContext", false);
        if (!prefs.contains("deepseekImages")) edit.putBoolean("deepseekImages", false);
        if (!prefs.contains("mode")) edit.putString("mode", Ai.DEVICE);
        edit.apply();
    }

    /** Resets onboarding flags when the user chooses "初回ガイドをもう一度見る" in Settings. */
    static void resetForReplay(SharedPreferences prefs) {
        if (prefs == null) return;
        prefs.edit()
                .putBoolean(KEY_COMPLETED, false)
                .putBoolean(KEY_STARTED, true)
                .putInt(KEY_STEP, STEP_WELCOME)
                .apply();
    }

    /** Local preview reaction for Step 3 interactive controls (0 API calls, reuses existing 53 clips). */
    static PreviewReaction previewForFrequency(String preset) {
        return switch (preset == null ? "" : preset) {
            case SettingsMigration.PRESET_QUIET ->
                    new PreviewReaction("rest", "relaxed", "静かに寄り添いますね。必要なときだけそっと反応しますわ。");
            case SettingsMigration.PRESET_LIVELY ->
                    new PreviewReaction("win", "happy", "わあ、にぎやかに過ごしましょう！面白い場面はすぐ反応しますね！");
            default ->
                    new PreviewReaction("nod", "happy", "ほどよい距離感でお話ししながら、一緒に楽しみましょうね。");
        };
    }

    static PreviewReaction previewForReactionMode(String mode) {
        if (REACT_BODY_ONLY.equals(mode)) {
            return new PreviewReaction("pet", "happy", "声や吹き出しは控えめにして、表情と身振りでお伝えしますわ。");
        }
        return new PreviewReaction("interesting", "happy", "吹き出しと身振りの両方で、その場の気持ちを共有しますね。");
    }

    static PreviewReaction previewForSize(int sizeDp) {
        if (sizeDp < 100) {
            return new PreviewReaction("nod", "relaxed", "小さめサイズですね。画面の邪魔にならないよう控えめにいますわ。");
        }
        if (sizeDp > 124) {
            return new PreviewReaction("win", "happy", "大きめサイズですね！表情や動きがはっきり見えますわ。");
        }
        return new PreviewReaction("idle_alive", "happy", "標準サイズですね。見やすさと画面の広さのバランスがよいですわ。");
    }

    static String greetingForName(String callName) {
        String clean = callName == null ? "" : callName.strip();
        if (clean.isEmpty()) {
            return "これから、よろしくお願いしますね。縁側でいつでもお待ちしていますわ。";
        }
        return clean + "さん、これからよろしくお願いしますね。縁側でいつでもお待ちしていますわ。";
    }

    static String tachieStatusSummary(boolean imported, boolean bundled, String sourceName, int presetCount) {
        if (imported || bundled) {
            String tag = bundled ? "内蔵（検証用）" : "取り込み済み";
            String cleanName = (sourceName == null || sourceName.isBlank()) ? "PSD立ち絵" : sourceName.strip();
            return tag + "：" + cleanName + "（" + Math.max(0, presetCount) + "表情）";
        }
        return "未取り込み（このまま内蔵立ち絵でも始められます）";
    }

    static PreviewReaction previewForTachieExpression(String expression) {
        return switch (expression == null ? "" : expression) {
            case "happy" ->
                    new PreviewReaction("win", "happy", "わあ、にっこり笑顔ですわ！一緒に楽しみましょうね。");
            case "surprise" ->
                    new PreviewReaction("surprise", "surprise", "あっ、驚きの表情ですの！すごい展開になりそうですわね！");
            case "shy" ->
                    new PreviewReaction("blush", "shy", "もう、そんなに見つめられると照れますわ……！");
            case "think" ->
                    new PreviewReaction("interesting", "think", "ふむふむ、ここは少し考えてみる価値がありそうですの。");
            default ->
                    new PreviewReaction("nod", "idle", "いつもの落ち着いた表情ですわ。");
        };
    }

    /**
     * Saves only the PSD standing-art preference without touching observation or cloud consent keys.
     */
    static void saveTachiePreference(SharedPreferences prefs, boolean usePsdTachie) {
        if (prefs == null) return;
        prefs.edit().putBoolean("usePsdTachie", usePsdTachie).apply();
    }

    static String stepTitle(int step) {
        return switch (step) {
            case STEP_WELCOME -> "はじめまして";
            case STEP_TACHIE_SETUP -> "立ち絵の準備（任意）";
            case STEP_ABOUT_YOU -> "あなたのことを教えてください";
            case STEP_HOW_TO_SPEND -> "どんなふうに過ごしましょうか？";
            case STEP_CHAT_PREP -> "会話の準備";
            case STEP_OBSERVE_PREP -> "一緒に見るための準備";
            default -> "これから、よろしくお願いしますね。";
        };
    }

    private OnboardingState() {}
}

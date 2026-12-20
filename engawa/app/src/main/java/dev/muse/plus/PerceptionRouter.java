package dev.muse.plus;

import java.util.Locale;

/**
 * Phase 5 unified scene-understanding router for the five priority experiences
 * (X/SNS, YouTube, web browsing, anime, study/reading). It reuses ML Kit OCR text,
 * Accessibility screen text, SenseVoice ASR, Silero VAD, YAMNet and ScreenChangeAnalyzer
 * through the existing callers, and only decides which already-collected signal to use and
 * whether an image/text may be sent to DeepSeek under the current consent, budget and thermal
 * constraints. Social &amp; Web Understanding research is not complete, so no web-specific
 * model is bundled; this router is an opt-in orchestration guard only.
 */
final class PerceptionRouter {
    enum Domain { X_SNS, YOUTUBE, WEB_BROWSING, ANIME, STUDY_READING, OTHER }
    enum Mode { LOCAL_ONLY, TEXT_ONLY, IMAGE_AND_TEXT }

    record Input(String packageName, String appLabel, String screenText, String activity, boolean hasImage,
                 boolean offline, boolean deviceOnly, boolean shareContext, boolean cloudImageConsent,
                 boolean observeVision, boolean localVisionConsent, boolean interactive, RuntimeBudget.Tier tier,
                 boolean userQuestion, boolean highImportance, boolean audioAvailable, float audioConfidence,
                 boolean shareAudioContext) {}

    record Plan(Domain domain, Mode mode, String reasonCode, boolean cloudTextAllowed, boolean cloudImageAllowed,
                int maxScreenChars, boolean localOcrFirst, boolean allowAudioContext, float gatedAudioCue) {
        boolean cloudAllowed() { return mode != Mode.LOCAL_ONLY; }
        boolean sendsImage() { return mode == Mode.IMAGE_AND_TEXT; }
    }

    private PerceptionRouter() {}

    static Domain classify(String packageName, String appLabel, String screenText, String activity) {
        String pkg = lower(packageName), label = lower(appLabel), text = lower(screenText), act = activity == null ? "" : activity;
        if (pkg.contains("twitter") || pkg.startsWith("com.x.") || label.equals("x") || label.contains("twitter")
                || pkg.contains("tweet") || label.contains("threads")) return Domain.X_SNS;
        if (pkg.contains("youtube") || label.contains("youtube")) return Domain.YOUTUBE;
        boolean animeWord = text.contains("アニメ") || text.contains("anime") || pkg.contains("bilibili")
                || pkg.contains("crunchyroll") || pkg.contains("abema") || pkg.contains("anime") || label.contains("アニメ");
        boolean episodeCue = text.matches("(?s).*第\\s*[0-9０-９一二三四五六七八九十]+\\s*[話回].*");
        boolean animeCue = animeWord || episodeCue || text.contains("オープニング") || text.contains("エンディング");
        boolean studyKeyword = text.contains("参考書") || text.contains("問題集") || text.contains("英単語")
                || text.contains("過去問") || text.contains("教科書") || text.contains("レポート")
                || text.contains("暗記") || text.contains("第") && text.contains("章");
        boolean readingOrStudy = "読書".equals(act) || "勉強".equals(act) || pkg.contains("kindle") || pkg.contains("reader")
                || pkg.contains("goodnotes") || pkg.contains("notion") || pkg.contains("study")
                || studyKeyword || text.contains("ページ");
        boolean browser = pkg.contains("chrome") || pkg.contains("firefox") || pkg.contains("emmx")
                || pkg.contains("browser") || pkg.contains("opera") || pkg.contains("brave") || pkg.contains("vivaldi")
                || pkg.contains("duckduckgo") || label.contains("chrome") || label.contains("ブラウザ") || label.contains("browser");
        if (animeCue && !(studyKeyword && !animeWord)
                && (browser || pkg.contains("netflix") || "動画".equals(act) || pkg.contains("video") || label.contains("アニメ")))
            return Domain.ANIME;
        if (browser) return readingOrStudy && !"動画".equals(act) ? Domain.STUDY_READING : Domain.WEB_BROWSING;
        if (readingOrStudy && !"動画".equals(act) && !"ゲーム".equals(act)) return Domain.STUDY_READING;
        if ("動画".equals(act)) return Domain.YOUTUBE;
        if ("読書".equals(act) || "勉強".equals(act)) return Domain.STUDY_READING;
        return Domain.OTHER;
    }

    private static String lower(String s) { return s == null ? "" : s.toLowerCase(Locale.ROOT); }

    static Plan plan(Input in) {
        if (in == null) return new Plan(Domain.OTHER, Mode.LOCAL_ONLY, "no_input", false, false, 0, false, false, 0f);
        Domain domain = classify(in.packageName(), in.appLabel(), in.screenText(), in.activity());
        int maxChars = switch (domain) {
            case X_SNS -> 1200; case YOUTUBE, ANIME -> 1200; case WEB_BROWSING -> 1600; case STUDY_READING -> 1000; default -> 1200;
        };
        boolean audioAvail = in.audioAvailable() && in.shareAudioContext();
        float audioCue = audioAvail ? (float) Stage11AcousticGate.audioCue(in.audioConfidence(), 1f) : 0f;
        boolean allowAudio = audioAvail && audioCue > 0f;
        boolean interactive = in.interactive();
        RuntimeBudget.Tier tier = in.tier() == null ? RuntimeBudget.Tier.FULL : in.tier();
        if (in.offline() || in.deviceOnly())
            return new Plan(domain, Mode.LOCAL_ONLY, in.offline() ? "offline_local_only" : "device_only_local_only",
                    false, false, maxChars, true, false, 0f);
        if (!in.shareContext())
            return new Plan(domain, Mode.LOCAL_ONLY, "share_context_not_consented", false, false, maxChars, true, false, 0f);
        if (!interactive || tier == RuntimeBudget.Tier.SEVERE)
            return new Plan(domain, Mode.LOCAL_ONLY, !interactive ? "screen_off_local_only" : "thermal_severe_local_only",
                    false, false, maxChars, true, false, 0f);
        boolean imagePolicyOk = in.hasImage() && in.cloudImageConsent() && in.observeVision()
                && (tier == RuntimeBudget.Tier.FULL || tier == RuntimeBudget.Tier.LIGHT);
        boolean userOrImportant = in.userQuestion() || in.highImportance();
        boolean textAllowed = true;
        Mode mode;
        String reason;
        boolean localOcrFirst = false;
        switch (domain) {
            case X_SNS -> {
                // Feeds are text-first; an image is sent only for an explicit question or important moment.
                if (imagePolicyOk && userOrImportant) { mode = Mode.IMAGE_AND_TEXT; reason = "sns_explicit_or_important_image"; }
                else { mode = Mode.TEXT_ONLY; reason = "sns_text_first"; }
            }
            case YOUTUBE, ANIME -> {
                if (imagePolicyOk && userOrImportant) { mode = Mode.IMAGE_AND_TEXT; reason = domain == Domain.ANIME ? "anime_image_and_text" : "youtube_image_and_text"; }
                else { mode = Mode.TEXT_ONLY; reason = "video_text_context"; }
            }
            case WEB_BROWSING -> {
                if (imagePolicyOk && in.userQuestion()) { mode = Mode.IMAGE_AND_TEXT; reason = "web_explicit_question_image"; }
                else { mode = Mode.TEXT_ONLY; reason = "web_text_first"; }
            }
            case STUDY_READING -> {
                localOcrFirst = true;
                if (imagePolicyOk && in.userQuestion()) { mode = Mode.IMAGE_AND_TEXT; reason = "study_explicit_question_image"; }
                else if (userOrImportant) { mode = Mode.TEXT_ONLY; reason = "study_cloud_text_with_consent"; }
                else { mode = Mode.LOCAL_ONLY; reason = "study_focus_local_first"; textAllowed = false; }
            }
            default -> {
                if (imagePolicyOk && userOrImportant) { mode = Mode.IMAGE_AND_TEXT; reason = "other_image_and_text"; }
                else { mode = Mode.TEXT_ONLY; reason = "other_text_context"; }
            }
        }
        if (mode == Mode.LOCAL_ONLY) textAllowed = false;
        return new Plan(domain, mode, reason, textAllowed, mode == Mode.IMAGE_AND_TEXT, maxChars, localOcrFirst,
                allowAudio, audioCue);
    }

    /** Builds the existing Ai request, or null when the router keeps this frame on-device. */
    static Ai.Request toAiRequest(Plan plan, String task, String user, String screen, String memory, String image, String purpose) {
        if (plan == null || !plan.cloudAllowed()) return null;
        String clippedScreen = screen == null ? "" : screen.strip();
        if (clippedScreen.length() > plan.maxScreenChars()) clippedScreen = clippedScreen.substring(0, plan.maxScreenChars());
        String outImage = plan.sendsImage() ? (image == null ? "" : image) : "";
        return new Ai.Request(task, user, clippedScreen, memory, outImage, purpose);
    }

    /** Compact, privacy-safe context hint for the existing DeepSeek prompt (no extra API call). */
    static String promptHint(Plan plan) {
        if (plan == null) return "";
        return "[知覚ルーティング] domain=" + plan.domain + " / mode=" + plan.mode + " / audio="
                + (plan.allowAudioContext() ? String.format(Locale.ROOT, "%.2f", plan.gatedAudioCue()) : "unavailable")
                + " / 画面から確認できない意図・人物・記憶は補わない。";
    }

    static int estimatedInputTokens(Plan plan, String screenText, boolean hasImage) {
        if (plan == null || !plan.cloudAllowed()) return 0;
        int chars = screenText == null ? 0 : Math.min(screenText.length(), plan.maxScreenChars());
        int textTokens = chars / 2 + 180;
        return textTokens + (plan.sendsImage() && hasImage ? 1024 : 0);
    }
}

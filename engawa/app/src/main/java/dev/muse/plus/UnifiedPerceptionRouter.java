package dev.muse.plus;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.regex.Pattern;

/**
 * Phase 16 unified screen/acoustic perception router for X, YouTube, web, reading/study, anime (and game).
 *
 * <p>It reuses existing product signals only (ML Kit OCR / Accessibility text and lines, existing
 * ScreenChangeAnalyzer frame-change flags, YAMNet hits / VAD flags, RuntimeBudget tiers and consent
 * preferences). No model is bundled and no Stage 8/9/10/11 weight is shipped. Social &amp; Web Understanding
 * research is incomplete (RESEARCH_STATE in_progress, no product code), so X/web produce an explicit input
 * contract only; this router does not pretend to integrate that research.</p>
 */
final class UnifiedPerceptionRouter {
    enum Platform { X, YOUTUBE, WEB, READING_STUDY, ANIME, GAME, UNKNOWN }
    enum Role { HEADING, BODY, SUBTITLE, DIALOGUE, NAV, COMMENT, AD, UNKNOWN,
        AUTHOR, QUOTE, REPLY, META, RELATED, CLAIM, EVIDENCE }

    static final int MAX_LINES = 40;
    static final int MAX_LINE_CHARS = 240;
    private static final Pattern TIMESTAMP = Pattern.compile("^\\s*\\d{1,2}:\\d{2}(?::\\d{2})?\\s*");
    private static final Pattern SPEAKER = Pattern.compile("^[^:：\\n]{1,12}[:：]\\s*\\S.*");
    private static final Pattern HANDLE = Pattern.compile("@[A-Za-z0-9_]{2,}");

    static final class Input {
        long nowMs;
        String appPackage = "", activity = "", windowTitle = "", visibleText = "";
        boolean hasImage, screenChanged, offline, deviceOnly, observeAllowed, shareContext;
        boolean cloudVision, localVision, deepseekImages;
        boolean audioConsent, audioAvailable, vadSpeech, userSpeaking;
        RuntimeBudget.Tier tier = RuntimeBudget.Tier.FULL;
        Phase19Flags.Mode phase19Mode = Phase19Flags.Mode.LEGACY;
        SocialWebScreenEngine.Input socialWeb;

        Input(long nowMs) { this.nowMs = nowMs; }
        Input phase19(Phase19Flags.Mode mode, SocialWebScreenEngine.Input structured) {
            phase19Mode = mode == null ? Phase19Flags.Mode.LEGACY : mode;
            socialWeb = structured;
            return this;
        }
        Input app(String pkg) { appPackage = pkg == null ? "" : pkg; return this; }
        Input activity(String v) { activity = v == null ? "" : v; return this; }
        Input title(String v) { windowTitle = v == null ? "" : v; return this; }
        Input text(String v) { visibleText = v == null ? "" : v; return this; }
        Input image(boolean v) { hasImage = v; return this; }
        Input screenChanged(boolean v) { screenChanged = v; return this; }
        Input offline(boolean v) { offline = v; return this; }
        Input deviceOnly(boolean v) { deviceOnly = v; return this; }
        Input observe(boolean v) { observeAllowed = v; return this; }
        Input shareContext(boolean v) { shareContext = v; return this; }
        Input cloudVision(boolean v) { cloudVision = v; return this; }
        Input localVision(boolean v) { localVision = v; return this; }
        Input deepseekImages(boolean v) { deepseekImages = v; return this; }
        Input audio(boolean consent, boolean available, boolean vadSpeech) {
            audioConsent = consent; audioAvailable = available; this.vadSpeech = vadSpeech; return this;
        }
        Input userSpeaking(boolean v) { userSpeaking = v; return this; }
        Input tier(RuntimeBudget.Tier v) { tier = v == null ? RuntimeBudget.Tier.FULL : v; return this; }
    }

    record Plan(Platform platform, String contract, List<String> lines, List<Role> roles,
                boolean duplicateSuppressed, long simhash, boolean cloudTextAllowed, boolean cloudImageAllowed,
                boolean multiFrameAllowed, boolean audioAvailable, boolean audioCandidateOnly,
                boolean speechReactionAllowed, boolean asrGateOpen, List<String> reasons, long nowMs,
                Phase19Flags.Mode phase19Mode, SocialWebScreenEngine.Observation socialWeb,
                boolean socialWebActive) {}

    private long previousHash;
    private long previousAt = Long.MIN_VALUE / 4;
    private Platform previousPlatform = Platform.UNKNOWN;
    private final Stage11AcousticGate acoustic;
    private final SocialWebScreenEngine screenEngine = new SocialWebScreenEngine();

    UnifiedPerceptionRouter() { this(null); }

    /** Shares one Stage11AcousticGate with the runtime playback/VAD wiring and MuseOverlay YAMNet gate. */
    UnifiedPerceptionRouter(Stage11AcousticGate acoustic) {
        this.acoustic = acoustic == null ? new Stage11AcousticGate() : acoustic;
    }

    Stage11AcousticGate acousticGate() { return acoustic; }

    static Platform detectPlatform(String pkg, String activity, String title) {
        String p = pkg == null ? "" : pkg.toLowerCase(Locale.ROOT);
        String a = activity == null ? "" : activity;
        String t = title == null ? "" : title;
        if (p.contains("twitter") || p.equals("com.x.android") || p.contains(".x.")) return Platform.X;
        if (p.contains("youtube")) return Platform.YOUTUBE;
        if (p.contains("crunchyroll") || p.contains("funimation") || p.contains("abema") || p.contains("aniwatch")
                || p.contains("bangumi")) return Platform.ANIME;
        if ("読書".equals(a) || "勉強".equals(a) || p.contains("kindle") || p.contains("reader")
                || p.contains("study") || p.contains("notion")) return Platform.READING_STUDY;
        if ("ゲーム".equals(a) || p.contains("game")) return Platform.GAME;
        if ("動画".equals(a)) return t.contains("アニメ") || t.contains("第") && t.contains("話") ? Platform.ANIME : Platform.YOUTUBE;
        if (p.contains("chrome") || p.contains("browser") || p.contains("firefox") || p.contains("edge")
                || p.contains("webkit")) return Platform.WEB;
        return Platform.UNKNOWN;
    }

    static String contractFor(Platform p) {
        if (p == null) return "generic:screen_contract_v1";
        return switch (p) {
            case X -> "social_web:post_thread_contract_v1";
            case YOUTUBE -> "youtube:caption_contract_v1";
            case WEB -> "social_web:article_contract_v1";
            case READING_STUDY -> "study:page_contract_v1";
            case ANIME -> "anime:subtitle_contract_v1";
            case GAME -> "game:event_contract_v1";
            case UNKNOWN -> "generic:screen_contract_v1";
        };
    }

    static boolean isAd(String line) {
        String l = line.toLowerCase(Locale.ROOT);
        return l.contains("広告") || l.contains("スポンサー") || l.contains("sponsored") || l.startsWith("pr:")
                || l.startsWith("pr ") || l.equals("pr") || l.contains("promotion");
    }

    static boolean isNav(String line) {
        String l = line.strip();
        if (l.isEmpty()) return true;
        String low = l.toLowerCase(Locale.ROOT);
        if (l.length() > 24) return false;
        return l.contains("ログイン") || l.contains("新規登録") || l.contains("チャンネル登録") || l.contains("高評価")
                || l.contains("低評価") || l.contains("共有") || l.contains("保存") || l.contains("おすすめ")
                || l.contains("ホーム") || l.contains("検索") || l.contains("メニュー") || l.contains("設定")
                || l.contains("フォロー") || l.contains("フォロワー") || l.contains("タイムライン")
                || l.contains("再生") || l.contains("次へ") || l.contains("前へ") || l.contains("もっと見る")
                || low.equals("sign in") || low.equals("subscribe") || low.equals("share") || low.equals("like")
                || low.equals("home") || low.equals("search") || low.equals("settings") || low.equals("follow");
    }

    static boolean isComment(String line) {
        String l = line.strip();
        return l.startsWith("コメント") || l.startsWith("返信") || l.contains("件のコメント") || l.contains("にいいね")
                || l.startsWith("RE:") || l.startsWith("@") && l.length() < 32 && !l.contains(" ");
    }

    static Role classifyLine(String line, Platform platform, int index, boolean titleMatch) {
        String l = line == null ? "" : line.strip();
        if (l.isEmpty()) return Role.UNKNOWN;
        if (isAd(l)) return Role.AD;
        if (isNav(l)) return Role.NAV;
        if (isComment(l)) return Role.COMMENT;
        String noTs = TIMESTAMP.matcher(l).replaceFirst("").strip();
        if ((platform == Platform.ANIME || platform == Platform.YOUTUBE) && !noTs.isEmpty() && noTs.length() <= 46) {
            if (noTs.contains("「") || noTs.contains("」") || SPEAKER.matcher(noTs).matches()) return Role.DIALOGUE;
            return Role.SUBTITLE;
        }
        if (noTs.contains("「") && noTs.contains("」") && noTs.length() <= 60) return Role.DIALOGUE;
        if (titleMatch || index == 0 || (noTs.length() <= 32 && (noTs.endsWith("?") || noTs.endsWith("？")))) {
            return Role.HEADING;
        }
        return Role.BODY;
    }

    private static long simhash64(String text) {
        String norm = (text == null ? "" : text).toLowerCase(Locale.ROOT).replaceAll("\\s+", " ").strip();
        if (norm.isEmpty()) return 0L;
        int[] acc = new int[64];
        for (int i = 0; i + 2 <= norm.length(); i++) {
            long h = fnv1a(norm.substring(i, i + 2));
            for (int b = 0; b < 64; b++) acc[b] += ((h >>> b) & 1L) != 0 ? 1 : -1;
        }
        long out = 0L;
        for (int b = 0; b < 64; b++) if (acc[b] > 0) out |= (1L << b);
        return out;
    }

    private static long fnv1a(String s) {
        long h = 0xcbf29ce484222325L;
        for (int i = 0; i < s.length(); i++) {
            h ^= s.charAt(i);
            h *= 0x100000001b3L;
        }
        return h;
    }

    static int hamming(long a, long b) { return Long.bitCount(a ^ b); }

    synchronized Plan plan(Input in) {
        if (in == null) in = new Input(System.currentTimeMillis());
        Platform platform = detectPlatform(in.appPackage, in.activity, in.windowTitle);
        List<String> reasons = new ArrayList<>();
        List<String> lines = new ArrayList<>();
        List<Role> roles = new ArrayList<>();
        String raw = in.visibleText == null ? "" : in.visibleText;
        String[] rawLines = raw.split("\\r?\\n");
        int idx = 0;
        StringBuilder content = new StringBuilder();
        for (String rawLine : rawLines) {
            String clean = Rules.redact(rawLine == null ? "" : rawLine).strip();
            if (clean.isEmpty()) continue;
            clean = HANDLE.matcher(clean).replaceAll("[user]");
            if (clean.length() > MAX_LINE_CHARS) clean = clean.substring(0, MAX_LINE_CHARS - 1) + "…";
            Role role = classifyLine(clean, platform, idx, !in.windowTitle.isBlank() && clean.contains(in.windowTitle));
            idx++;
            if (role == Role.AD || role == Role.NAV || role == Role.COMMENT || role == Role.UNKNOWN) continue;
            if (lines.size() >= MAX_LINES) break;
            String body = TIMESTAMP.matcher(clean).replaceFirst("").strip();
            if (body.isEmpty()) continue;
            lines.add(body);
            roles.add(role);
            content.append(body).append('\n');
        }
        long hash = simhash64(content.toString());
        boolean duplicate = !lines.isEmpty() && previousPlatform == platform && in.nowMs >= previousAt
                && in.nowMs - previousAt <= 5_000L && hamming(hash, previousHash) <= 3;
        if (duplicate) {
            reasons.add("duplicate_simhash");
            lines = List.of();
            roles = List.of();
        } else if (!lines.isEmpty()) {
            previousHash = hash;
            previousAt = in.nowMs;
            previousPlatform = platform;
        }
        if (platform == Platform.X || platform == Platform.WEB) reasons.add("social_web_contract_only");
        if (platform == Platform.READING_STUDY) reasons.add("reading_study_focus");
        if (platform == Platform.ANIME || platform == Platform.YOUTUBE) reasons.add("subtitle_platform");

        boolean audioOk = in.audioConsent && in.audioAvailable;
        acoustic.audioAvailable(audioOk);
        if (!audioOk) {
            reasons.add("audio_unavailable");
        } else {
            acoustic.vadFrame(in.nowMs, in.vadSpeech);
            reasons.add("audio_candidate_only");
        }
        boolean asrOpen = audioOk && in.vadSpeech && acoustic.asrGateOpen(in.nowMs);
        if (asrOpen) reasons.add("asr_gate_open");

        boolean severe = in.tier == RuntimeBudget.Tier.SEVERE;
        boolean cloudText = in.observeAllowed && in.shareContext && !in.offline && !in.deviceOnly && !severe;
        boolean cloudImage = cloudText && in.hasImage && (in.cloudVision || in.deepseekImages);
        boolean multiFrame = cloudImage && !in.userSpeaking && in.tier == RuntimeBudget.Tier.FULL
                && (platform == Platform.YOUTUBE || platform == Platform.ANIME);
        if (!cloudText) reasons.add("cloud_text_blocked");
        if (!cloudImage) reasons.add("cloud_image_blocked");
        if (multiFrame) reasons.add("multi_frame_candidate");
        if (severe) reasons.add("tier_severe");
        if (in.userSpeaking) reasons.add("user_speaking");
        if (duplicate) reasons.add("no_repeat_capture");
        // Phase 19 Method C (Social & Web screen understanding): LEGACY is untouched. SHADOW computes numeric
        // diagnostics only; EXPLICIT_OPT_IN replaces the contract-only handling with the structured observation.
        // Observation consent is fail-closed at the shared planner boundary: without in.observeAllowed (and the
        // structured input's own consent flag when supplied) no Observation is produced, no Phase19 active plan,
        // no local reaction, no cloud text/image permission and no memory write can follow.
        Phase19Flags.Mode p19mode = in.phase19Mode == null ? Phase19Flags.Mode.LEGACY : in.phase19Mode;
        SocialWebScreenEngine.Observation sw = null;
        boolean swActive = false;
        boolean p19Consent = in.observeAllowed && (in.socialWeb == null || in.socialWeb.observe);
        if (p19mode != Phase19Flags.Mode.LEGACY && !p19Consent) {
            reasons.add("phase19_consent_required");
        }
        if (p19mode != Phase19Flags.Mode.LEGACY && p19Consent) {
            try {
                SocialWebScreenEngine.Input si = in.socialWeb;
                if (si == null) {
                    si = new SocialWebScreenEngine.Input(in.nowMs).platform(platform).app(in.appPackage).activity(in.activity)
                            .windowTitle(in.windowTitle).text(in.visibleText)
                            .image(in.hasImage, in.cloudVision, in.deepseekImages, in.localVision)
                            .consent(in.observeAllowed, in.shareContext).mode(in.offline, in.deviceOnly)
                            .tier(in.tier).social(in.userSpeaking, false, false);
                }
                if (si.nowMs <= 0) si.nowMs = in.nowMs;
                if (si.platformHint == null || si.platformHint == Platform.UNKNOWN) si.platformHint = platform;
                sw = screenEngine.observe(si);
                if (p19mode == Phase19Flags.Mode.SHADOW) {
                    Phase19Flags.shadowObserved(platform.name(), !sw.attribution().isEmpty(), sw.duplicateSuppressed(),
                            sw.uncertain(), sw.consultation().name(), sw.injectionQuarantined());
                } else {
                    swActive = true;
                    Platform improved = sw.platform() != Platform.UNKNOWN ? sw.platform() : platform;
                    List<String> contentLines = new ArrayList<>();
                    List<Role> contentRoles = new ArrayList<>();
                    for (SocialWebScreenEngine.ScreenLine sl : sw.lines()) {
                        Role role = sl.role();
                        if (role == Role.AD || role == Role.NAV || role == Role.COMMENT || role == Role.AUTHOR
                                || role == Role.META || role == Role.RELATED || role == Role.UNKNOWN) continue;
                        contentLines.add(sl.text());
                        contentRoles.add(role);
                        if (contentLines.size() >= MAX_LINES) break;
                    }
                    boolean dup = duplicate || sw.duplicateSuppressed();
                    if (dup) {
                        contentLines = List.of();
                        contentRoles = List.of();
                        if (!reasons.contains("no_repeat_capture")) reasons.add("no_repeat_capture");
                        if (sw.duplicateSuppressed()) reasons.add("phase19_revisit_or_duplicate");
                    }
                    if (sw.injectionQuarantined()) reasons.add("social_web_injection_quarantined");
                    reasons.add("phase19_screen_understanding");
                    reasons.add("phase19_consult=" + sw.consultation().name().toLowerCase(Locale.ROOT));
                    if (!sw.missingFields().isEmpty()) reasons.add("phase19_missing_fields");
                    boolean consultAllowsText = sw.consultation() == SocialWebScreenEngine.Consult.TEXT_ONLY
                            || sw.consultation() == SocialWebScreenEngine.Consult.ONE_IMAGE_PLUS_TEXT
                            || sw.consultation() == SocialWebScreenEngine.Consult.MULTI_IMAGE_PLUS_TEXT;
                    boolean swCloudText = cloudText && consultAllowsText;
                    boolean swCloudImage = swCloudText && cloudImage
                            && sw.consultation() == SocialWebScreenEngine.Consult.ONE_IMAGE_PLUS_TEXT;
                    boolean swMulti = multiFrame && swCloudImage
                            && sw.consultation() == SocialWebScreenEngine.Consult.ONE_IMAGE_PLUS_TEXT;
                    platform = improved;
                    lines = contentLines;
                    roles = contentRoles;
                    duplicate = dup;
                    cloudText = swCloudText;
                    cloudImage = swCloudImage;
                    multiFrame = swMulti;
                }
            } catch (RuntimeException ignored) {
                sw = null;
                swActive = false;
            }
        }
        return new Plan(platform, contractFor(platform), List.copyOf(lines), List.copyOf(roles), duplicate, hash,
                cloudText, cloudImage, multiFrame, audioOk, audioOk, false, asrOpen, List.copyOf(reasons), in.nowMs,
                p19mode, sw, swActive);
    }

    synchronized void reset() {
        previousHash = 0;
        previousAt = Long.MIN_VALUE / 4;
        previousPlatform = Platform.UNKNOWN;
        acoustic.reset();
        screenEngine.reset();
    }
}

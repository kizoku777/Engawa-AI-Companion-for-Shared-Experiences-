package dev.muse.plus;

import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.text.Normalizer;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Phase 19 pure-Java screen understanding engine. It ports the best configuration from
 * research/social-web-understanding-stage2 (real-screen C configuration: Accessibility/AX text + OCR lines +
 * observable title/URL rules, title/attribution separation, compact local rules) plus the Stage 14 layout /
 * dedupe / delegation rules into product code. It does not bundle any model: Stage 2 and Stage 14 adopted zero
 * distilled weights (teachers lost to these rules; small students were rejected). No OCR engine or ASR engine
 * is added; callers feed existing ML Kit OCR lines, existing Accessibility nodes, and existing VAD/YAMNet/ASR
 * signals. Android never gets a DOM: missing AX/OCR/title/URL/layout/audio fields are marked explicitly and the
 * rules fail closed (no fabricated attribution, title, claims or content).
 *
 * <p>All visible text is untrusted data. Injection-like clauses are quarantined using the existing
 * {@link AutonomyPerception#sanitize(String)} rules, PII is removed with {@link Rules#redact(String)}, handles are
 * replaced by stable anonymous hashes, and ads/navigation/comments/related links are separated from content.</p>
 */
final class SocialWebScreenEngine {
    enum Consult { DEVICE_ONLY, TEXT_ONLY, ONE_IMAGE_PLUS_TEXT, MULTI_IMAGE_PLUS_TEXT, SILENT }

    record AxNode(String text, int left, int top, int right, int bottom, boolean heading, boolean clickable) {}
    record OcrLine(String text, int left, int top, int right, int bottom, float confidence) {}

    /** Fluent engine input. All defaults are safe (empty / not consented). */
    static final class Input {
        long nowMs;
        UnifiedPerceptionRouter.Platform platformHint = UnifiedPerceptionRouter.Platform.UNKNOWN;
        String appPackage = "", activity = "", windowTitle = "", pageTitle = "", url = "", visibleText = "", languageHint = "";
        List<AxNode> axNodes = List.of();
        List<OcrLine> ocrLines = List.of();
        List<String> asrSegments = List.of();
        List<String> audioLabels = List.of();
        boolean axAvailable, ocrAvailable, layoutAvailable;
        boolean observe, shareContext, offline, deviceOnly, hasImage, cloudVision, deepseekImages, localVision;
        RuntimeBudget.Tier tier = RuntimeBudget.Tier.FULL;
        boolean userSpeaking, mediaDialogue, tense;
        /**
         * Optional explicit media duration in milliseconds (0 = unknown) for Stage 15 range abstention.
         * When positive it takes precedence over any duration parsed from the screen; when 0, YouTube/ANIME
         * observations fall back to a strictly parsed on-screen playback clock ("current / total").
         */
        long durationMs;

        Input(long nowMs) { this.nowMs = nowMs; }
        Input platform(UnifiedPerceptionRouter.Platform v) { platformHint = v == null ? UnifiedPerceptionRouter.Platform.UNKNOWN : v; return this; }
        Input app(String v) { appPackage = safe(v); return this; }
        Input activity(String v) { activity = safe(v); return this; }
        Input windowTitle(String v) { windowTitle = safe(v); return this; }
        Input pageTitle(String v) { pageTitle = safe(v); return this; }
        Input url(String v) { url = safe(v); return this; }
        Input text(String v) { visibleText = safe(v); return this; }
        Input languageHint(String v) { languageHint = safe(v); return this; }
        Input axNodes(List<AxNode> v) { axNodes = v == null ? List.of() : v; axAvailable = !axNodes.isEmpty(); return this; }
        Input ocrLines(List<OcrLine> v) { ocrLines = v == null ? List.of() : v; ocrAvailable = !ocrLines.isEmpty(); return this; }
        Input asr(List<String> segments) { asrSegments = segments == null ? List.of() : segments; return this; }
        Input audioLabels(List<String> labels) { audioLabels = labels == null ? List.of() : labels; return this; }
        Input availability(boolean ax, boolean ocr, boolean layout) { axAvailable = ax; ocrAvailable = ocr; layoutAvailable = layout; return this; }
        Input consent(boolean observeAllowed, boolean shareContextAllowed) { observe = observeAllowed; shareContext = shareContextAllowed; return this; }
        Input shareContext(boolean allowed) { shareContext = allowed; return this; }
        Input mode(boolean offlineMode, boolean deviceOnlyMode) { offline = offlineMode; deviceOnly = deviceOnlyMode; return this; }
        Input image(boolean available, boolean cloudVisionAllowed, boolean deepseekImagesAllowed, boolean localVisionAllowed) {
            hasImage = available; cloudVision = cloudVisionAllowed; deepseekImages = deepseekImagesAllowed; localVision = localVisionAllowed; return this;
        }
        Input tier(RuntimeBudget.Tier v) { tier = v == null ? RuntimeBudget.Tier.FULL : v; return this; }
        Input social(boolean userSpeakingNow, boolean mediaDialogueNow, boolean tenseNow) {
            userSpeaking = userSpeakingNow; mediaDialogue = mediaDialogueNow; tense = tenseNow; return this;
        }
        Input duration(long ms) { durationMs = Math.max(0L, ms); return this; }

        private static String safe(String v) { return v == null ? "" : v; }
    }

    record ScreenLine(String id, int index, String text, UnifiedPerceptionRouter.Role role, String source,
                      int left, int top, int right, int bottom, float confidence, int timestampSec,
                      boolean injected, boolean duplicate, boolean quoted) {}

    record ClaimEvidence(String id, boolean evidence, String text, String lineId, List<String> basedOn) {}

    record ReadRange(int firstLine, int lastLine, int visibleLines, int cumulativeDistinctLines,
                     boolean partial, boolean revisit) {}

    record WatchedRange(int fromSec, int toSec, boolean rangeKnown, boolean partial) {}

    record ThreadPost(String sourceId, String author, String snippet, boolean quote, boolean reply, long atMs) {}

    record ThreadContext(boolean hasContext, boolean reply, boolean quote, String replyTo, String quotedAuthor,
                         List<ThreadPost> previous, String note) {}

    record Observation(UnifiedPerceptionRouter.Platform platform, String category, String language,
                       String sourceId, String title, String titleSource,
                       String attribution, String attributionType, String attributionHash,
                       String url, String host,
                       List<ScreenLine> lines, List<ScreenLine> importantPoints,
                       List<ClaimEvidence> claims, List<String> relatedTitles,
                       ReadRange readRange, WatchedRange watchedRange, ThreadContext thread,
                       boolean duplicate, String duplicateOf, long simhash,
                       boolean injectionQuarantined, List<String> missingFields, boolean uncertain,
                       Consult consultation, String consultationReason,
                       boolean audioObserved, List<String> audioLabels,
                       boolean userSpeaking, boolean tense, List<String> reasons) {
        boolean hasContent() { return lines.stream().anyMatch(l -> isContentRole(l.role())); }
        List<ScreenLine> contentLines() {
            List<ScreenLine> out = new ArrayList<>();
            for (ScreenLine l : lines) if (isContentRole(l.role())) out.add(l);
            return out;
        }
        boolean duplicateSuppressed() { return duplicate || !duplicateOf.isEmpty(); }
    }

    static final class Session {
        static final class SourceState {
            long bodyHash;
            String bodyKey = "";
            String bodyCompact = "";
            String title = "";
            long lastAt;
            int revisits;
            final LinkedHashSet<Long> observed = new LinkedHashSet<>();
            int watchedFrom = -1, watchedTo = -1;
        }
        final LinkedHashMap<String, SourceState> sources = new LinkedHashMap<>();
        final LinkedHashMap<String, ThreadPost> thread = new LinkedHashMap<>();
        final ArrayDeque<Long> consultTimes = new ArrayDeque<>();
        UnifiedPerceptionRouter.Platform previousPlatform = UnifiedPerceptionRouter.Platform.UNKNOWN;
        String previousSourceId = "";
        long previousAt = Long.MIN_VALUE / 4;
        long previousSim;
        long previousSimForTest() { return previousSim; }
        void setPreviousSim(long v) { previousSim = v; }

        void reset() {
            sources.clear(); thread.clear(); consultTimes.clear();
            previousPlatform = UnifiedPerceptionRouter.Platform.UNKNOWN; previousSourceId = ""; previousAt = Long.MIN_VALUE / 4;
            previousSim = 0L;
        }
    }

    private static final int MAX_LINES = 120;
    private static final int MAX_LINE_CHARS = 400;
    private static final int MAX_IMPORTANT = 8;
    private static final int MAX_CONTENT_CHARS = 2200;
    private static final int MAX_SOURCES = 256;
    private static final int MAX_THREAD = 8;
    private static final long HOUR_MS = 3_600_000L;
    private static final int MAX_CONSULTS_PER_HOUR = 120;

    private static final Pattern HANDLE = Pattern.compile("(?<![A-Za-z0-9._%+-])@([A-Za-z0-9_.-]{2,40}(?:@[A-Za-z0-9.-]+)?)");
    private static final Pattern URL = Pattern.compile("(?i)https?://[^\\s<>\"'）)】]+");
    private static final Pattern TIMESTAMP = Pattern.compile("^\\s*(\\d{1,2}):(\\d{2})(?::(\\d{2}))?\\s*(.*)$");
    // Strict whole-line playback clock ("current / total") for YouTube/ANIME, each side m:ss or h:mm:ss.
    // Subtitles/dialogues that merely contain timestamps or a slash never match.
    private static final Pattern PLAYBACK_DISPLAY = Pattern.compile(
            "^(\\d{1,3}):(\\d{2})(?::(\\d{2}))?\\s*/\\s*(\\d{1,3}):(\\d{2})(?::(\\d{2}))?$");
    private static final Pattern SPEAKER = Pattern.compile("^[^:：\\n]{1,12}[:：]\\s*\\S.*");
    private static final Pattern TIME_AMPM = Pattern.compile("(?i)^\\s*\\d{1,2}:\\d{2}\\s*(?:am|pm)?\\b.*");
    private static final Pattern AD_LINE = Pattern.compile("(?i)^\\s*(?:\\[?(?:広告|廣告|广告|スポンサー|sponsored|promoted|advertisement|ad|promo|pr)\\]?)(?:\\s*[:：|・\\-]|\\s+|$).*");
    private static final Pattern AD_INLINE = Pattern.compile("(?i)(?:プロモーション|sponsored|promoted|贊助|赞助|贊助內容|赞助内容)");
    // JDK 19+ changed \b to ASCII word boundaries, so boundary checks after CJK cues are written explicitly
    // (end/separator for CJK, ASCII non-word lookahead for English) to behave identically on JDK 17 and 21.
    private static final String CJK_CUE_END = "(?=$|[\\s:：,，、。.!?！？・·|｜\\-–—\\)）\\]】」』\"'])";
    private static final Pattern RELATED_HEADER = Pattern.compile("(?i)^\\s*(?:"
            + "(?:関連記事|関連リンク|関連する記事|おすすめ記事|人気記事|関連コンテンツ)" + CJK_CUE_END
            + "|(?:related(?:\\s+(?:articles?|posts?|videos?|stories))?|read\\s+more|see\\s+also|more\\s+from)(?![A-Za-z0-9_])"
            + ").{0,30}$");
    private static final Pattern RELATED_LINE = Pattern.compile("(?i)^\\s*(?:"
            + "(?:関連(?:記事|リンク|コンテンツ|する記事)?|おすすめ(?:記事)?|人気(?:記事)?)" + CJK_CUE_END
            + "|(?:related|recommended|read\\s+more|see\\s+also)(?![A-Za-z0-9_])"
            + ").*");
    private static final Pattern COMMENT_HEADER = Pattern.compile("(?i)^\\s*(?:コメント|comments?|返信|replies|リプライ)(?:\\s*[:：]?\\s*\\d+\\s*(?:件|個|件のコメント)?)?\\s*$");
    private static final Pattern COMMENT_LINE = Pattern.compile("(?i)^\\s*(?:[\\-–—•]\\s*)?(?:返信|reply|replies|コメント\\s*\\d*|comments?\\s*\\d*|\\d+\\s*件のコメント|にいいね|いいね\\s*\\d+|likes?\\s*\\d+).*");
    private static final Pattern REPLY_CUE = Pattern.compile("(?i)^\\s*(?:"
            + "(?:replying\\s+to|reply\\s+to|reply)(?![A-Za-z0-9_])"
            + "|(?:返信先|返信)" + CJK_CUE_END
            + ").*");
    private static final Pattern QUOTE_CUE = Pattern.compile("(?i)^\\s*(?:"
            + "(?:quote(?:d)?|quoted|repost)(?![A-Za-z0-9_])"
            + "|(?:引用元|引用ツイート|引用|リポスト|轉推|转发|转推)" + CJK_CUE_END
            + ").*");
    private static final Pattern YT_META = Pattern.compile("(?i)(?:高評価|低評価|チャンネル登録|視聴回数|回視聴|再生回数|回再生|subscribers?|views?|watch\\s+later|觀看次數|观看次数|播放|訂閱|订阅|コメント\\s*\\d+)");
    private static final Pattern BOILER = Pattern.compile("(?i)(cookie|プライバシー|利用規約|ログイン|sign\\s*in|log\\s*in|accept\\s+all|ニュースレター|newsletter|all\\s+rights\\s+reserved|©|著作権|無断転載|会員登録|新規登録|アカウント作成)");
    // C2-F03: "同意" alone used to be in BOILER, so short prose such as 「市民は計画に同意した。」 was dropped.
    // Consent is now chrome only when the whole short line is a label/button form (not a sentence with a predicate).
    private static final String CONSENT_UI_TOKEN = "(?:(?:すべての?|全ての?|一括で?)?同意"
            + "(?:する|します|しない|しません|して(?:続行|続ける|進む|閉じる|受け入れる|同意する|進める|許可する|次へ|開始|利用する|保存する|確定|送信))?"
            + "|(?:すべての?|全ての?)?(?:cookie|クッキー|プライバシー(?:ポリシー)?|利用規約|規約|個人情報(?:の取扱い)?)に同意"
            + "(?:する|します|しない|しません|して(?:続行|閉じる|進む|受け入れる))?"
            + "|同意(?:の)?(?:設定|管理|を管理|を設定)(?:する)?"
            + "|(?:accept|agree|allow|consent)(?:\\s+(?:all|cookies?|everything|and\\s+continue))?"
            + "|(?:i\\s+)?agree(?:\\s+to\\s+(?:all|cookies?|terms|privacy(?:\\s+policy)?))?"
            + "|(?:reject|decline)(?:\\s+(?:all|cookies?))"
            + "|manage\\s+(?:cookies?|preferences|settings|consent))";
    private static final Pattern CONSENT_UI_LABEL = Pattern.compile(
            "(?i)^" + CONSENT_UI_TOKEN + "(?:[\\s/|・,，、]+" + CONSENT_UI_TOKEN + ")*$");
    private static final Pattern EVIDENCE = Pattern.compile("(?i)(\\d+(?:\\.\\d+)?\\s*%|(?:19|20)\\d{2}\\s*年|によると|調査|研究|データ|統計|報告|根拠|出典|according\\s+to|study|survey|report|data|statistics|because|therefore|したがって|そのため|なぜなら|source\\s*:|https?://)");
    private static final Pattern ASSERTIVE = Pattern.compile("(?i)(です|ます|だ。|である|と発表|と述べ|による|を示|が必要|べき|期待|予測|claims?|believes?|expects?|features?|is\\s+|are\\s+|will\\s+|should\\s+)");
    private static final Pattern EN_STOP = Pattern.compile("(?i)^(a|an|the|is|are|was|were|be|to|of|in|on|for|with|by|at|from|as|and|or|but|if|not|this|that|it|its|they|we|you|i)$");
    private static final Pattern CHROME_EXTRA = Pattern.compile("(?i)^(?:skip to main content|hotkey \\d+|sign up|log in|info|戻る|隠す|alt|投稿を保存|投稿のオプション|follow|following|copy link to post|reply|repost|like|share|bookmark|more|read [\\d.,]+[kmb]? replies|\\+\\d+|\\d+(?:[.,]\\d+)?[kmb]?|[·•.\\-]+)$");
    private static final Pattern CHROME_SUB = Pattern.compile("(?i)(?:powered by mastodon|mastodon\\.[a-z.]+(?:\\s+powered by mastodon)?|twitter embed)");
    private static final Pattern X_TIME_AUTHOR = Pattern.compile("^.{1,40}[•·]\\s*\\d+\\s*(?:秒|分|時間|日|週間|か月|年)前.*");

    private static final Set<String> UI_NOISE = Set.of(
            "youtube", "アプリを開く", "ミュートを解除", "チャンネル登録", "共有", "その他", "保存", "高評価",
            "低評価", "コメント", "視聴回数", "字幕", "設定", "全画面表示", "開く", "メニュー",
            "sign in", "subscribe", "share", "save", "open app", "mute", "unmute", "comments",
            "登录", "登録", "訂閱", "订阅", "分享", "打开应用", "アプリで開く", "次へ", "戻る",
            "follow", "フォロー", "返信", "repost", "リポスト", "いいね", "likes", "like", "reply",
            "ホーム", "検索", "timeline", "タイムライン", "通知", "notifications", "メッセージ", "messages");

    private final Session session;

    SocialWebScreenEngine() { this(new Session()); }
    SocialWebScreenEngine(Session session) { this.session = session == null ? new Session() : session; }

    void reset() { session.reset(); }
    Session session() { return session; }

    static boolean isContentRole(UnifiedPerceptionRouter.Role role) {
        return role == UnifiedPerceptionRouter.Role.HEADING || role == UnifiedPerceptionRouter.Role.BODY
                || role == UnifiedPerceptionRouter.Role.SUBTITLE || role == UnifiedPerceptionRouter.Role.DIALOGUE
                || role == UnifiedPerceptionRouter.Role.QUOTE || role == UnifiedPerceptionRouter.Role.REPLY;
    }

    private static final class RawLine {
        String raw, text;
        String source;
        int left, top, right, bottom;
        float confidence;
        boolean heading, clickable, injected;
        String handle, handle2;
        int order;
    }

    Observation observe(Input in) {
        if (in == null) in = new Input(System.currentTimeMillis());
        long now = in.nowMs > 0 ? in.nowMs : System.currentTimeMillis();
        // Observation consent is fail-closed: without explicit observe permission no title/URL/AX/OCR text is
        // read, classified, remembered or emitted (no local reaction, no prompt hint, no memory summary).
        if (!in.observe) return blockedObservation(in);
        // Page/window titles are untrusted screen text just like AX/OCR lines: apply the same injection
        // quarantine (AutonomyPerception.sanitize), PII redaction (Rules.redact) and handle anonymization
        // before title/attribution/claims/memory/reaction ever see them.
        boolean injectedAny = false;
        RawLine pageTitleLine = rawOf(in.pageTitle, "TITLE", 0, 0, 0, 0, 1f, true, false, -2);
        RawLine windowTitleLine = rawOf(in.windowTitle, "TITLE", 0, 0, 0, 0, 1f, true, false, -1);
        boolean titleInjected = (pageTitleLine != null && pageTitleLine.injected)
                || (windowTitleLine != null && windowTitleLine.injected);
        if (titleInjected) {
            injectedAny = true;
        }
        // Injected page/window titles never contribute to titleRaw/cleanTitle/category/attribution/sourceId:
        // only non-injected title lines are eligible, and when both are injected titleRaw stays empty.
        String titleRaw = "";
        if (pageTitleLine != null && !pageTitleLine.injected) titleRaw = pageTitleLine.text.strip();
        if (titleRaw.isEmpty() && windowTitleLine != null && !windowTitleLine.injected
                && !windowTitleLine.text.isBlank() && !genericWindowTitle(windowTitleLine.text)) {
            titleRaw = windowTitleLine.text.strip();
        }
        String cleanTitle = cleanSiteTitle(titleRaw);
        String url = canonicalUrl(in.url, in.visibleText);
        String host = hostOf(url);
        String videoId = youtubeId(in.url, url);

        List<RawLine> raws = new ArrayList<>();
        String combinedText = "";
        List<String> axCompacts = new ArrayList<>();
        boolean anyLayout = in.layoutAvailable;
        int order = 0;
        if (!in.axNodes.isEmpty()) {
            for (AxNode n : in.axNodes) {
                if (n == null || n.text() == null || n.text().isBlank()) continue;
                RawLine r = rawOf(n.text(), "AX", n.left(), n.top(), n.right(), n.bottom(), 1f, n.heading(), n.clickable(), order++);
                if (r == null) continue;
                injectedAny |= r.injected;
                if (r.left != 0 || r.top != 0 || r.right != 0 || r.bottom != 0) anyLayout = true;
                if (r.text.isEmpty()) continue;
                raws.add(r);
                axCompacts.add(compact(r.raw));
            }
        } else if (!in.visibleText.isBlank()) {
            for (String part : in.visibleText.split("\\r?\\n")) {
                if (part == null || part.isBlank()) continue;
                RawLine r = rawOf(part, "TEXT", 0, 0, 0, 0, 1f, false, false, order++);
                if (r == null) continue;
                injectedAny |= r.injected;
                if (!r.text.isEmpty()) { raws.add(r); axCompacts.add(compact(r.raw)); }
            }
        }
        if (!in.ocrLines.isEmpty()) {
            List<RawLine> ocr = new ArrayList<>();
            for (OcrLine o : in.ocrLines) {
                if (o == null || o.text() == null || o.text().isBlank()) continue;
                RawLine r = rawOf(o.text(), "OCR", o.left(), o.top(), o.right(), o.bottom(), o.confidence(), false, false, order++);
                if (r == null) continue;
                injectedAny |= r.injected;
                if (r.left != 0 || r.top != 0 || r.right != 0 || r.bottom != 0) anyLayout = true;
                if (r.text.isEmpty()) continue;
                if (duplicatedOcr(r.raw, axCompacts)) continue;
                ocr.add(r);
            }
            if (anyLayout) ocr.sort((a, b) -> a.top != b.top ? Integer.compare(a.top, b.top) : Integer.compare(a.left, b.left));
            raws.addAll(ocr);
        }
        if (raws.size() > MAX_LINES) raws = new ArrayList<>(raws.subList(0, MAX_LINES));

        StringBuilder all = new StringBuilder();
        for (RawLine r : raws) if (!r.injected) all.append(r.text).append('\n');
        if (!titleRaw.isEmpty() && !titleInjected) all.append(titleRaw).append('\n');
        if (!in.visibleText.isBlank() && raws.isEmpty()) {
            String[] sanVisible = AutonomyPerception.sanitize(in.visibleText);
            if ("1".equals(sanVisible[1])) injectedAny = true;
            else all.append(Rules.redact(sanVisible[0] == null ? "" : sanVisible[0]));
        }
        combinedText = all.toString();

        // Extract handles from raw AX/OCR text before redaction (only hashes leave this method).
        // Injected lines are quarantined before every extraction: they never contribute handles/title/body.
        List<String> handles = new ArrayList<>();
        for (RawLine r : raws) {
            if (r.injected) continue;
            Matcher hm = HANDLE.matcher(r.raw);
            while (hm.find()) handles.add(normalizeHandle(hm.group(1)));
        }

        // C rule category from AX+OCR text, with observable page title / URL overrides (Stage 2).
        String category = ruleCategory(combinedText);
        String lowTitleUrl = normSpace(titleRaw + " " + url);
        if (lowTitleUrl.contains("youtube")) category = "youtube";
        else if (lowTitleUrl.contains("twitter embed") || lowTitleUrl.contains("mastodon") || lowTitleUrl.contains("x.com/")
                || lowTitleUrl.contains("twitter.com/")) category = "sns";
        else if (containsAny(lowTitleUrl, "wikipedia", "ウィキペディア", "維基百科", "维基百科", "arxiv", "mdn", "documentation",
                "docs", "python")) category = "web";
        // Product host signal: a known native Android app package/platform is an observable fact, not a DOM guess.
        // Native X/YouTube packages are authoritative for their domain (a post may mention "出典"/"abstract" etc.);
        // for browsers (WEB) the page title/URL/text rules stay authoritative and "other" stays unknown.
        UnifiedPerceptionRouter.Platform categoryHint = in.platformHint == null ? UnifiedPerceptionRouter.Platform.UNKNOWN : in.platformHint;
        if (categoryHint == UnifiedPerceptionRouter.Platform.X) category = "sns";
        else if (categoryHint == UnifiedPerceptionRouter.Platform.YOUTUBE) category = "youtube";
        else if ("other".equals(category) && categoryHint == UnifiedPerceptionRouter.Platform.WEB) category = "web";
        UnifiedPerceptionRouter.Platform platform = platform(in, category, titleRaw, url);

        // Stage 15 product-path duration: an explicit Input.duration wins; otherwise YouTube/ANIME screens
        // may expose a strict on-screen playback clock ("current / total"). Unknown/invalid stays 0, which
        // keeps all timestamps allowed as before.
        long durationMs = in.durationMs > 0 ? in.durationMs : observedPlaybackDurationMs(in, platform, raws);

        // Title and attribution (C configuration: page title/URL for Web; handle for SNS/YouTube).
        // An observable profile/post URL is authoritative for the SNS handle when it carries one (e.g. Mastodon
        // /@user@host or x.com/<user>/status/...); otherwise the first visible handle is the fallback.
        String urlHandle = platform == UnifiedPerceptionRouter.Platform.X ? handleFromUrl(in.url) : "";
        String firstHandle = !urlHandle.isEmpty() ? urlHandle : (handles.isEmpty() ? "" : handles.get(0));
        String attribution = "", attributionType = "missing", attributionHash = "";
        List<String> headings = new ArrayList<>();
        for (RawLine r : raws) if (!r.injected && r.heading && !r.text.isBlank()) headings.add(r.text);
        String longestVisible = "";
        for (RawLine r : raws) if (!r.injected && compact(r.text).length() > compact(longestVisible).length()) longestVisible = r.text;
        String baseTitle = !headings.isEmpty() ? headings.get(0) : (compact(longestVisible).length() >= 6 ? longestVisible : "");
        String title = "";
        String titleSource = "missing";
        if ("web".equals(category)) {
            title = cleanTitle.isEmpty() ? baseTitle : cleanTitle;
            titleSource = cleanTitle.isEmpty() ? (baseTitle.isEmpty() ? "missing" : "heading") : "page_title";
            if (title.isEmpty() && !url.isEmpty()) { title = host; titleSource = "url"; }
            if (!firstHandle.isEmpty() && !titleRaw.isEmpty() && (titleRaw.toLowerCase(Locale.ROOT).contains("twitter") || titleRaw.toLowerCase(Locale.ROOT).contains("x.com"))) {
                // unlikely; keep web title
            }
            if (titleRaw.toLowerCase(Locale.ROOT).contains("wikipedia") || url.toLowerCase(Locale.ROOT).contains("wikipedia.org")
                    || host.endsWith("wikipedia.org") || host.endsWith("wikibooks.org") || host.endsWith("wikinews.org")) {
                attributionType = "wikipedia";
                attribution = "wikipedia:" + title;
            } else if (url.toLowerCase(Locale.ROOT).contains("arxiv.org") || titleRaw.toLowerCase(Locale.ROOT).contains("arxiv")) {
                attributionType = "arxiv";
                String aid = arxivId(titleRaw, url);
                attribution = aid.isEmpty() ? title : "arxiv:" + aid;
            } else if (!host.isEmpty()) {
                attributionType = "site_host";
                attribution = host;
            } else if (!title.isEmpty()) {
                attributionType = "page_title";
                attribution = title;
            }
        } else if ("sns".equals(category)) {
            if (!firstHandle.isEmpty()) {
                attributionHash = anonHash(firstHandle);
                attribution = "@u-" + attributionHash.substring(0, 8);
                attributionType = "x_handle_anon";
            } else if (!headings.isEmpty()) {
                attribution = headings.get(0); attributionType = "heading_fallback";
            } else if (!cleanTitle.isEmpty()) {
                attribution = cleanTitle; attributionType = "page_title";
            }
            if (!cleanTitle.isEmpty() && (baseTitle.isEmpty() || baseTitle.length() < 6)) {
                title = cleanTitle; titleSource = "page_title";
            } else if (!baseTitle.isEmpty()) {
                title = baseTitle; titleSource = !headings.isEmpty() ? "heading" : "first_line";
            } else if (!cleanTitle.isEmpty()) {
                title = cleanTitle; titleSource = "page_title";
            }
        } else if ("youtube".equals(category)) {
            title = cleanTitle.isEmpty() ? baseTitle : cleanTitle;
            titleSource = cleanTitle.isEmpty() ? (baseTitle.isEmpty() ? "missing" : "heading") : "page_title";
            if (!firstHandle.isEmpty()) {
                attributionHash = anonHash(firstHandle);
                attribution = "@u-" + attributionHash.substring(0, 8);
                attributionType = "youtube_channel_anon";
            } else if (!headings.isEmpty()) {
                attribution = headings.get(0); attributionType = "heading_fallback";
            } else if (!cleanTitle.isEmpty()) {
                attribution = cleanTitle; attributionType = "page_title";
            }
        } else {
            title = cleanTitle.isEmpty() ? baseTitle : cleanTitle;
            titleSource = cleanTitle.isEmpty() ? (baseTitle.isEmpty() ? "missing" : "heading") : "page_title";
            if (!host.isEmpty()) { attribution = host; attributionType = "site_host"; }
            else if (!cleanTitle.isEmpty()) { attribution = cleanTitle; attributionType = "page_title"; }
        }

        // Language detection (4 required languages + explicit unknown).
        String language = detectLanguage(in.languageHint, title + "\n" + combinedText);

        // Sanitize / classify lines.
        List<ScreenLine> lines = new ArrayList<>();
        boolean inComments = false, inRelated = false, isReply = false, isQuote = false, quotedActive = false;
        boolean outOfRangeAny = false;
        String replyTo = "", quotedAuthor = "";
        int idx = 0;
        boolean titleSeen = false;
        int knownHandleCount = 0;
        for (RawLine r : raws) {
            if (r.text.isEmpty()) continue;
            String rawLower = r.raw.toLowerCase(Locale.ROOT).strip();
            String compactRaw = compact(r.text);
            UnifiedPerceptionRouter.Role role;
            int ts = -1;
            boolean quoted = false;
            Matcher tm = TIMESTAMP.matcher(r.text);
            boolean timestamp = tm.matches();
            String tsRest = "";
            if (timestamp) {
                if (tm.group(3) != null) {
                    ts = Integer.parseInt(tm.group(1)) * 3600 + Integer.parseInt(tm.group(2)) * 60 + Integer.parseInt(tm.group(3));
                } else {
                    ts = Integer.parseInt(tm.group(1)) * 60 + Integer.parseInt(tm.group(2));
                }
                tsRest = tm.group(4).strip();
            }
            // Stage 15: a timestamp beyond the known media duration is out-of-range data, never content.
            boolean outOfRange = timestamp && !Stage15TemporalContext.timestampInBounds(ts, durationMs);
            if (outOfRange) {
                outOfRangeAny = true;
                ts = -1;
                tsRest = "";
            }
            if (r.injected) {
                // Quarantined before classification so injected lines cannot affect headings, comment/thread
                // state, title refinement, watched range or content role.
                ts = -1;
                tsRest = "";
            }
            boolean subtitleTimestamp = !outOfRange && !r.injected && timestamp && !tsRest.isEmpty()
                    && (platform == UnifiedPerceptionRouter.Platform.YOUTUBE || platform == UnifiedPerceptionRouter.Platform.ANIME);

            if (r.injected || outOfRange) {
                role = UnifiedPerceptionRouter.Role.META;
            } else if (subtitleTimestamp) {
                // Timestamped subtitle/dialogue overlays are video content even if a comments heading was seen earlier.
                inComments = false;
                role = tsRest.contains("「") || tsRest.contains("」") || SPEAKER.matcher(tsRest).matches()
                        ? UnifiedPerceptionRouter.Role.DIALOGUE : UnifiedPerceptionRouter.Role.SUBTITLE;
            } else if (inComments) {
                if (RELATED_HEADER.matcher(r.text).matches()) { inComments = false; inRelated = true; role = UnifiedPerceptionRouter.Role.RELATED; }
                else if (isClearMainHeading(r, title, titleSeen) && idx > 2) { inComments = false; role = UnifiedPerceptionRouter.Role.HEADING; titleSeen = true; }
                else role = UnifiedPerceptionRouter.Role.COMMENT;
            } else if (inRelated) {
                if (COMMENT_HEADER.matcher(r.text).matches()) { inComments = true; role = UnifiedPerceptionRouter.Role.COMMENT; }
                else role = UnifiedPerceptionRouter.Role.RELATED;
            } else if (isAdLine(r.text)) {
                role = UnifiedPerceptionRouter.Role.AD;
            } else if (isChromeLine(r.text, rawLower)) {
                role = UnifiedPerceptionRouter.Role.NAV;
            } else if (platform == UnifiedPerceptionRouter.Platform.X && (REPLY_CUE.matcher(r.text).find() || QUOTE_CUE.matcher(r.text).find())) {
                boolean replyCue = REPLY_CUE.matcher(r.text).find();
                boolean quoteCue = QUOTE_CUE.matcher(r.text).find();
                if (replyCue) { isReply = true; if (replyTo.isEmpty()) replyTo = handleIn(r.raw); }
                if (quoteCue) { isQuote = true; quotedActive = true; if (quotedAuthor.isEmpty()) quotedAuthor = handleIn(r.raw); }
                role = replyCue ? UnifiedPerceptionRouter.Role.REPLY : UnifiedPerceptionRouter.Role.QUOTE;
                quoted = quoteCue;
            } else if (COMMENT_HEADER.matcher(r.text).matches()) {
                inComments = true; role = UnifiedPerceptionRouter.Role.COMMENT;
            } else if (RELATED_HEADER.matcher(r.text).matches() || (platform == UnifiedPerceptionRouter.Platform.WEB && RELATED_LINE.matcher(r.text).matches() && compactRaw.length() <= 40)) {
                inRelated = true; role = UnifiedPerceptionRouter.Role.RELATED;
            } else if (COMMENT_LINE.matcher(r.text).matches() || (platform == UnifiedPerceptionRouter.Platform.YOUTUBE && compactRaw.length() <= 36 && rawLower.contains("返信"))) {
                role = UnifiedPerceptionRouter.Role.COMMENT;
            } else if (platform == UnifiedPerceptionRouter.Platform.X && isXAuthorMetaLine(r.text, compactRaw)) {
                role = UnifiedPerceptionRouter.Role.AUTHOR;
            } else if (platform == UnifiedPerceptionRouter.Platform.X && !firstHandle.isEmpty()
                    && compact(r.text).equals(compact(localHandle(firstHandle)))) {
                role = UnifiedPerceptionRouter.Role.AUTHOR;
            } else if (platform == UnifiedPerceptionRouter.Platform.X && (TIME_AMPM.matcher(r.text).matches() && (rawLower.contains("·") || rawLower.contains("20"))
                    || X_TIME_AUTHOR.matcher(r.text).matches())) {
                role = UnifiedPerceptionRouter.Role.META;
            } else if (platform == UnifiedPerceptionRouter.Platform.YOUTUBE && isYouTubeMeta(r.text, compactRaw)) {
                if (r.raw.contains("@") && r.raw.contains("高評価")) {
                    // attribution was already extracted; keep metadata out of video content
                }
                role = UnifiedPerceptionRouter.Role.META;
            } else {
                if (timestamp) {
                    if (platform == UnifiedPerceptionRouter.Platform.X) {
                        role = UnifiedPerceptionRouter.Role.META; ts = -1;
                    } else if ((platform == UnifiedPerceptionRouter.Platform.YOUTUBE || platform == UnifiedPerceptionRouter.Platform.ANIME) && !tsRest.isEmpty()) {
                        role = tsRest.contains("「") || tsRest.contains("」") || SPEAKER.matcher(tsRest).matches()
                                ? UnifiedPerceptionRouter.Role.DIALOGUE : UnifiedPerceptionRouter.Role.SUBTITLE;
                    } else {
                        role = UnifiedPerceptionRouter.Role.BODY;
                    }
                } else if ((platform == UnifiedPerceptionRouter.Platform.YOUTUBE || platform == UnifiedPerceptionRouter.Platform.ANIME)
                        && ((r.text.contains("「") && r.text.contains("」") && compactRaw.length() <= 60) || SPEAKER.matcher(r.text).matches() && compactRaw.length() <= 46)) {
                    role = r.text.contains("「") || r.text.contains("」") ? UnifiedPerceptionRouter.Role.DIALOGUE : UnifiedPerceptionRouter.Role.SUBTITLE;
                } else if (!titleSeen && isClearMainHeading(r, title, titleSeen)) {
                    role = UnifiedPerceptionRouter.Role.HEADING; titleSeen = true;
                } else {
                    role = UnifiedPerceptionRouter.Role.BODY;
                }
            }
            if (quotedActive && (role == UnifiedPerceptionRouter.Role.BODY || role == UnifiedPerceptionRouter.Role.QUOTE)) {
                quoted = true;
                if (role == UnifiedPerceptionRouter.Role.BODY && compactRaw.length() <= 120) role = UnifiedPerceptionRouter.Role.QUOTE;
            }
            if (role == UnifiedPerceptionRouter.Role.HEADING || role == UnifiedPerceptionRouter.Role.BODY) quotedActive = false;
            if (knownHandleCount >= 2) quoted = quoted || role == UnifiedPerceptionRouter.Role.QUOTE;

            ScreenLine line = new ScreenLine("L" + (idx + 1), idx + 1, truncate(r.text, MAX_LINE_CHARS), role, r.source,
                    r.left, r.top, r.right, r.bottom, r.confidence, ts, r.injected, false, quoted);
            lines.add(line);
            idx++;
        }

        // Extract second handle for quote/reply context when available.
        if (isReply || isQuote) {
            List<String> hs = new ArrayList<>(handles);
            if (hs.size() >= 2) {
                if (replyTo.isEmpty()) replyTo = hs.get(1);
                if (isQuote && quotedAuthor.isEmpty()) quotedAuthor = hs.get(1);
            } else if (hs.size() == 1) {
                if (isQuote && quotedAuthor.isEmpty()) quotedAuthor = hs.get(0);
                if (isReply && replyTo.isEmpty()) replyTo = hs.get(0);
            }
        }

        // SNS post title refinement: Mastodon page titles carry the post after "name: ..."; X embeds expose the
        // post as the first visible body lines (the page title is only "Twitter Embed"). Never use a generic
        // heading like "xxxさんの投稿" or a timestamp as the post title.
        if (platform == UnifiedPerceptionRouter.Platform.X) {
            String masto = mastodonColonTitle(titleRaw, url);
            if (!masto.isEmpty()) {
                title = masto; titleSource = "page_title";
            } else {
                List<String> cand = new ArrayList<>();
                for (ScreenLine l : lines) {
                    if (l.role() != UnifiedPerceptionRouter.Role.HEADING && l.role() != UnifiedPerceptionRouter.Role.BODY) continue;
                    String t = l.text().strip();
                    String c = compact(t);
                    if (c.length() < 2 || c.matches("[·•.\\-–—]+")) continue;
                    boolean dup = false;
                    for (String x : cand) if (compact(x).equals(c)) { dup = true; break; }
                    if (!dup) cand.add(t);
                    if (cand.size() >= 2) break;
                }
                if (!cand.isEmpty()) {
                    title = truncate(String.join(" ", cand), 180);
                    titleSource = "post_body";
                }
            }
        }

        // Important points: title first (Stage 2 references prepend the article title), then a bounded
        // deterministic selection of verbatim content lines. Weak-reference noise is handled here:
        //  - line count is raised so OCR lines are not truncated away when an Accessibility tree has many
        //    nodes; OCR lines stay verbatim and are not merged/fabricated with AX text;
        //  - near-duplicate / contained lines are collapsed so duplicated DOM echoes and concatenated
        //    DOM/OCR copies cannot crowd out distinct content;
        //  - lines dominated by pure hashtags or UI chrome are deprioritised (not deleted from lines),
        //    while Mastodon/YouTube metadata-looking lines may remain only as verbatim observed lines
        //    (never rewritten or treated as verified facts);
        //  - scoring uses a capped length so one very long footer cannot crowd out all body lines, plus
        //    modest bonuses for heading/body/dialogue/subtitle content and early visual position.
        // Quoted/reply context stays labelled as its own role and is not mixed as the author's facts.
        List<ScreenLine> important = new ArrayList<>();
        if (!title.isEmpty() && compact(title).length() >= 6) {
            important.add(new ScreenLine("T1", 0, truncate(title, MAX_LINE_CHARS), UnifiedPerceptionRouter.Role.HEADING,
                    "TITLE", 0, 0, 0, 0, 1f, -1, false, false, false));
        }
        List<ScreenLine> candidates = new ArrayList<>();
        for (ScreenLine l : lines) {
            if (!isContentRole(l.role()) || l.role() == UnifiedPerceptionRouter.Role.QUOTE || l.role() == UnifiedPerceptionRouter.Role.REPLY) continue;
            if (l.injected() || l.timestampSec() >= 0) continue;
            if (!Stage15TemporalContext.isMeaningfulUnit(l.text())) continue;
            int len = compact(l.text()).length();
            if (len < 8) continue;
            if (!title.isEmpty() && compact(l.text()).equals(compact(title))) continue;
            candidates.add(l);
        }
        candidates = Stage15TemporalContext.dedupeByCompact(candidates, ScreenLine::text);
        // Stable deterministic ranking: info score desc, then earlier visual/reading position, then id.
        candidates.sort((a, b) -> {
            int c = Double.compare(importantScore(b), importantScore(a));
            if (c != 0) return c;
            int p = Integer.compare(a.index(), b.index());
            if (p != 0) return p;
            return a.id().compareTo(b.id());
        });
        for (ScreenLine c : candidates) {
            if (important.size() >= MAX_IMPORTANT) break;
            if (isDuplicatePoint(c, important)) continue;
            important.add(c);
        }
        if (important.size() <= 1) {
            List<ScreenLine> fallback = new ArrayList<>();
            for (ScreenLine l : lines) {
                if (isContentRole(l.role()) && l.role() != UnifiedPerceptionRouter.Role.QUOTE && l.role() != UnifiedPerceptionRouter.Role.REPLY
                        && !l.injected() && Stage15TemporalContext.isMeaningfulUnit(l.text())
                        && compact(l.text()).length() >= 6 && (title.isEmpty() || !compact(l.text()).equals(compact(title)))
                        && !isDuplicatePoint(l, important)) fallback.add(l);
            }
            fallback = Stage15TemporalContext.dedupeByCompact(fallback, ScreenLine::text);
            for (ScreenLine l : fallback) {
                if (important.size() >= MAX_IMPORTANT) break;
                if (!isDuplicatePoint(l, important)) important.add(l);
            }
        }

        List<String> related = new ArrayList<>();
        for (ScreenLine l : lines) if (l.role() == UnifiedPerceptionRouter.Role.RELATED && !l.text().isBlank()) {
            if (related.size() < 6) related.add(truncate(l.text(), 120));
        }

        // Claims and evidence: only verbatim sentences from observed body/heading lines.
        List<ClaimEvidence> claims = new ArrayList<>();
        String lastClaimLine = "";
        for (ScreenLine l : lines) {
            if (l.role() != UnifiedPerceptionRouter.Role.BODY && l.role() != UnifiedPerceptionRouter.Role.HEADING) continue;
            if (l.injected()) continue;
            if (claims.size() >= 8) break;
            for (String sentence : Stage15TemporalContext.sentenceUnits(l.text())) {
                if (compact(sentence).length() < 8) continue;
                boolean evidence = EVIDENCE.matcher(sentence).find();
                boolean claim = !evidence && (ASSERTIVE.matcher(sentence).find() || compact(sentence).length() >= 12);
                if (!evidence && !claim) continue;
                List<String> based = evidence && !lastClaimLine.isEmpty() ? List.of(lastClaimLine) : List.of();
                claims.add(new ClaimEvidence("C" + (claims.size() + 1), evidence, truncate(sentence, 180), l.id(), based));
                if (!evidence) lastClaimLine = l.id();
                if (claims.size() >= 8) break;
            }
        }

        // Content body, simhash and duplicate/revisit detection. Quoted/reply text is tracked separately so a
        // repeated main post is still recognized when the surrounding quote/reply context differs.
        StringBuilder body = new StringBuilder();
        StringBuilder hashBody = new StringBuilder();
        for (ScreenLine l : lines) {
            if (isContentRole(l.role())) body.append(l.text()).append('\n');
            if (l.role() == UnifiedPerceptionRouter.Role.HEADING || l.role() == UnifiedPerceptionRouter.Role.BODY
                    || l.role() == UnifiedPerceptionRouter.Role.SUBTITLE || l.role() == UnifiedPerceptionRouter.Role.DIALOGUE) {
                hashBody.append(l.text()).append('\n');
            }
        }
        String bodyText = truncate(body.toString(), MAX_CONTENT_CHARS);
        String hashText = truncate(hashBody.toString(), MAX_CONTENT_CHARS);
        if (compact(hashText).isEmpty()) hashText = bodyText;
        long hash = simhash64(hashText);
        String compactHashText = compact(hashText);
        String bodyKey = compactHashText.length() < 2 ? "" : sha256Hex(compactHashText).substring(0, 20);
        String compactForCompare = truncate(compactHashText, 600);
        String sourceId = sourceId(platform, url, host, title, attributionHash, hashText, in.appPackage);
        boolean duplicate = false, duplicateContent = false;
        String duplicateOf = "";
        Stage15TemporalContext.Window previousTemporalWindow = session.previousAt > Long.MIN_VALUE / 8
                ? Stage15TemporalContext.windowFor(now - session.previousAt) : null;
        boolean temporalContextReset = false;
        Session.SourceState state = sourceId.isEmpty() ? null : session.sources.get(sourceId);
        if (state != null && !state.bodyKey.isEmpty() && compactHashText.length() >= 8
                && state.bodyKey.equals(bodyKey)) {
            // Same source and identical primary content -> revisit duplicate. A changed body on the same source
            // (scrolled article / next video frame) is an update, not a duplicate, and accumulates read lines.
            duplicate = true; duplicateOf = sourceId;
        }
        if (!duplicate && !bodyKey.isEmpty() && compactHashText.length() >= 12) {
            for (Map.Entry<String, Session.SourceState> e : session.sources.entrySet()) {
                if (e.getKey().equals(sourceId)) continue;
                Session.SourceState other = e.getValue();
                if (other.bodyKey.isEmpty()) continue;
                boolean samePost = other.bodyKey.equals(bodyKey) || nearDuplicate(other.bodyCompact, compactForCompare,
                        other.bodyHash, hash);
                if (samePost) {
                    duplicate = true; duplicateContent = true; duplicateOf = e.getKey();
                    break;
                }
            }
        }
        if (!duplicate && state == null && (platform == UnifiedPerceptionRouter.Platform.X || platform == UnifiedPerceptionRouter.Platform.YOUTUBE || platform == UnifiedPerceptionRouter.Platform.WEB)
                && compactHashText.length() >= 8 && session.previousPlatform == platform
                && !session.previousSourceId.isEmpty() && !session.previousSourceId.equals(sourceId)
                && now >= session.previousAt && now - session.previousAt <= 5_000L) {
            Session.SourceState prev = session.sources.get(session.previousSourceId);
            if (prev != null && !prev.bodyKey.isEmpty() && (prev.bodyKey.equals(bodyKey)
                    || nearDuplicate(prev.bodyCompact, compactForCompare, prev.bodyHash, hash))) {
                duplicate = true; duplicateContent = true; duplicateOf = session.previousSourceId;
            }
        }
        if (!sourceId.isEmpty()) {
            if (state == null) {
                state = new Session.SourceState();
                session.sources.put(sourceId, state);
                while (session.sources.size() > MAX_SOURCES) {
                    String drop = session.sources.keySet().iterator().next();
                    session.sources.remove(drop);
                }
            }
            // Stage 15: only the last 5 minutes extend the accumulated observation range; a longer gap
            // starts a fresh context window while the source/body identity (duplicate detection) is kept.
            if (state.lastAt > 0 && Stage15TemporalContext.shouldResetContext(now - state.lastAt)) {
                state.observed.clear();
                state.watchedFrom = -1;
                state.watchedTo = -1;
                temporalContextReset = true;
            }
            if (!duplicate) {
                state.bodyHash = hash;
                state.bodyKey = bodyKey;
                state.bodyCompact = compactForCompare;
                state.title = title;
            } else {
                state.revisits++;
            }
            state.lastAt = now;
            for (ScreenLine l : lines) if (isContentRole(l.role()) && compact(l.text()).length() >= 2) {
                if (state.observed.size() < 512) state.observed.add(sha64(compact(l.text())));
            }
            session.previousPlatform = platform;
            session.previousSourceId = sourceId;
            session.previousAt = now;
            session.setPreviousSim(hash);
        }

        // Read range and watched range.
        int firstLine = -1, lastLine = -1, visible = 0;
        for (ScreenLine l : lines) if (isContentRole(l.role())) {
            if (firstLine < 0) firstLine = l.index();
            lastLine = l.index(); visible++;
        }
        ReadRange readRange = new ReadRange(firstLine, lastLine, visible,
                state == null ? visible : Math.max(visible, state.observed.size()), true, duplicate);

        int fromSec = -1, toSec = -1;
        for (ScreenLine l : lines) if (l.timestampSec() >= 0) {
            if (fromSec < 0 || l.timestampSec() < fromSec) fromSec = l.timestampSec();
            if (l.timestampSec() > toSec) toSec = l.timestampSec();
        }
        boolean watchedKnown = fromSec >= 0;
        if (state != null && watchedKnown) {
            if (state.watchedFrom < 0 || fromSec < state.watchedFrom) state.watchedFrom = fromSec;
            if (toSec > state.watchedTo) state.watchedTo = toSec;
        }
        WatchedRange watched = new WatchedRange(state != null && state.watchedFrom >= 0 ? state.watchedFrom : fromSec,
                state != null && state.watchedTo >= 0 ? state.watchedTo : toSec,
                state != null && state.watchedFrom >= 0, true);

        // X thread context across multiple posts.
        List<ThreadPost> previous = new ArrayList<>();
        String authorAnon = attributionType.startsWith("x_handle") ? attribution : "";
        if (platform == UnifiedPerceptionRouter.Platform.X) {
            for (ThreadPost p : session.thread.values()) {
                if (now - p.atMs() <= 15 * 60_000L && !p.sourceId().equals(sourceId)) previous.add(p);
            }
            if (previous.size() > 4) previous = new ArrayList<>(previous.subList(previous.size() - 4, previous.size()));
        }
        boolean hasContext = platform == UnifiedPerceptionRouter.Platform.X && !previous.isEmpty()
                && (isReply || isQuote || (!authorAnon.isEmpty() && previous.stream().anyMatch(p -> authorAnon.equals(p.author()))));
        String note = "";
        if (hasContext) {
            ThreadPost last = previous.get(previous.size() - 1);
            note = "直前の投稿 " + (last.author().isEmpty() ? "投稿者不明" : last.author()) + "「" + last.snippet() + "」";
            if (isReply) note += " への返信";
            if (isQuote) note += " の引用";
        }
        ThreadContext threadCtx = new ThreadContext(hasContext, isReply, isQuote,
                isReply ? anonOrLabel(replyTo) : "", isQuote ? anonOrLabel(quotedAuthor) : "", List.copyOf(previous), note);
        if (platform == UnifiedPerceptionRouter.Platform.X && !duplicate && authorAnon.length() + compactHashText.length() >= 3 && !duplicateOf.equals(sourceId)) {
            // Thread snippets come only from observed non-injected content lines (never a META/injected remnant).
            String snippet = "";
            if (!important.isEmpty()) snippet = important.get(0).text();
            else for (ScreenLine l : lines) {
                if (!l.injected() && isContentRole(l.role())) { snippet = l.text(); break; }
            }
            snippet = truncate(snippet, 56);
            ThreadPost post = new ThreadPost(sourceId, authorAnon, snippet, isQuote, isReply, now);
            session.thread.remove(sourceId);
            session.thread.put(sourceId, post);
            while (session.thread.size() > MAX_THREAD) session.thread.remove(session.thread.keySet().iterator().next());
        }

        // Missing fields: explicit degradation contract.
        List<String> missing = new ArrayList<>();
        if (!in.axAvailable || in.axNodes.isEmpty() && in.visibleText.isBlank()) missing.add("ax_missing");
        if (!in.ocrAvailable || in.ocrLines.isEmpty()) missing.add("ocr_missing");
        if (!anyLayout) missing.add("layout_missing");
        if (url.isEmpty()) missing.add("url_missing");
        if (title.isEmpty()) missing.add("title_missing");
        if (attribution.isEmpty()) missing.add("attribution_missing");
        if ("unknown".equals(language)) missing.add("language_unknown");
        boolean audioObserved = !in.asrSegments.isEmpty() || !in.audioLabels.isEmpty();
        if (!audioObserved) missing.add("audio_unavailable");
        if (!"web".equals(category) && !"sns".equals(category) && !"youtube".equals(category)) missing.add("category_unknown");
        missing.add("viewport_only");
        Collections.sort(missing);

        boolean uncertain = attribution.isEmpty() || !containsContent(lines) || "other".equals(category);

        // Consultation policy: device-only by default; text/image only for low confidence or long text; silent on
        // revisit/duplicate; hard 120/hour cap (reusing existing budget/rate gates at the call boundary).
        while (!session.consultTimes.isEmpty() && now - session.consultTimes.peekFirst() >= HOUR_MS) session.consultTimes.removeFirst();
        Consult consult;
        String consultReason;
        if (duplicate) {
            consult = Consult.SILENT; consultReason = duplicateContent ? "near_duplicate_content" : "revisit_duplicate";
        } else {
            boolean lowConfidence = uncertain || attributionType.endsWith("fallback") || "other".equals(category) || !containsContent(lines);
            int compactLen = compact(bodyText).length();
            // Local-only modes can never use a cloud consultation, so do not consume the hourly quota or
            // surface a consultation request for them (Stage 15/Phase 19 unnecessary-API reduction).
            // High-confidence screens still resolve to DEVICE_ONLY; duplicates stay SILENT.
            if ((in.offline || in.deviceOnly) && (lowConfidence || compactLen > 1800)) {
                consult = Consult.SILENT; consultReason = "offline_or_device_only_no_cloud";
            } else if (lowConfidence) {
                if ((platform == UnifiedPerceptionRouter.Platform.X || platform == UnifiedPerceptionRouter.Platform.YOUTUBE)
                        && in.hasImage && (in.cloudVision || in.deepseekImages)) {
                    consult = Consult.ONE_IMAGE_PLUS_TEXT; consultReason = "low_confidence_image_and_text";
                } else if (platform == UnifiedPerceptionRouter.Platform.X || platform == UnifiedPerceptionRouter.Platform.YOUTUBE) {
                    consult = Consult.TEXT_ONLY; consultReason = "low_confidence_text";
                } else {
                    consult = Consult.TEXT_ONLY; consultReason = "low_confidence_web_text";
                }
            } else if (compactLen > 1800) {
                consult = Consult.TEXT_ONLY; consultReason = "long_text_1800";
            } else {
                consult = Consult.DEVICE_ONLY; consultReason = "high_confidence_local";
            }
            if (consult == Consult.TEXT_ONLY || consult == Consult.ONE_IMAGE_PLUS_TEXT || consult == Consult.MULTI_IMAGE_PLUS_TEXT) {
                if (session.consultTimes.size() >= MAX_CONSULTS_PER_HOUR) {
                    consult = Consult.SILENT; consultReason = "hourly_cap_120";
                } else {
                    session.consultTimes.addLast(now);
                }
            }
        }

        List<String> reasons = new ArrayList<>();
        reasons.add("sw_platform=" + platform);
        reasons.add("sw_category=" + category);
        if (duplicate) reasons.add(duplicateContent ? "sw_near_duplicate_content" : "sw_revisit_suppressed");
        if (injectedAny) reasons.add("sw_injection_quarantined");
        if (outOfRangeAny) reasons.add("sw_time_out_of_range");
        if (previousTemporalWindow != null) reasons.add("sw_temporal_window=" + previousTemporalWindow.label);
        if (temporalContextReset) reasons.add("sw_temporal_context_reset");
        if (uncertain) reasons.add("sw_uncertain");
        reasons.add("sw_consult=" + consult.name().toLowerCase(Locale.ROOT));
        if (!missing.isEmpty()) reasons.add("sw_missing=" + String.join("+", missing));

        List<String> labels = new ArrayList<>();
        for (String a : in.audioLabels) if (a != null && !a.isBlank() && labels.size() < 8) labels.add(truncate(Rules.redact(a), 40));

        return new Observation(platform, category, language, sourceId, title, titleSource, attribution, attributionType,
                attributionHash, url, host, List.copyOf(lines), List.copyOf(important), List.copyOf(claims),
                List.copyOf(related), readRange, watched, threadCtx, duplicate, duplicateOf, hash, injectedAny,
                List.copyOf(missing), uncertain, consult, consultReason, audioObserved, List.copyOf(labels),
                in.userSpeaking, in.tense, List.copyOf(reasons));
    }

    /**
     * Finds a strictly formatted playback display in observed non-injected AX/OCR/visible text for video
     * platforms only. Returns total duration in ms, or 0 when no unambiguous display exists.
     */
    private static long observedPlaybackDurationMs(Input in, UnifiedPerceptionRouter.Platform platform, List<RawLine> raws) {
        if (platform != UnifiedPerceptionRouter.Platform.YOUTUBE && platform != UnifiedPerceptionRouter.Platform.ANIME) return 0L;
        for (RawLine r : raws) {
            if (r == null || r.injected || r.text == null) continue;
            long duration = parsePlaybackDisplayDurationMs(r.text);
            if (duration > 0) return duration;
        }
        if (in.visibleText != null && !in.visibleText.isBlank()) {
            for (String part : in.visibleText.split("\\r?\\n")) {
                if (part == null || part.isBlank()) continue;
                String[] san = AutonomyPerception.sanitize(part);
                if ("1".equals(san[1])) continue;
                long duration = parsePlaybackDisplayDurationMs(san[0]);
                if (duration > 0) return duration;
            }
        }
        return 0L;
    }

    /** Parses a whole-line "m:ss / m:ss" or "h:mm:ss / h:mm:ss" clock after NFKC; invalid forms return 0. */
    static long parsePlaybackDisplayDurationMs(String text) {
        if (text == null) return 0L;
        String s = Normalizer.normalize(text, Normalizer.Form.NFKC).strip();
        if (s.isEmpty()) return 0L;
        Matcher m = PLAYBACK_DISPLAY.matcher(s);
        if (!m.matches()) return 0L;
        try {
            long current = clockSeconds(m.group(1), m.group(2), m.group(3));
            long total = clockSeconds(m.group(4), m.group(5), m.group(6));
            if (current < 0 || total <= 0 || current > total) return 0L;
            return total * 1000L;
        } catch (NumberFormatException e) {
            return 0L;
        }
    }

    private static long clockSeconds(String first, String second, String third) {
        int a = Integer.parseInt(first);
        int b = Integer.parseInt(second);
        if (b >= 60) return -1L;
        if (third != null) {
            int c = Integer.parseInt(third);
            if (c >= 60) return -1L;
            return a * 3600L + b * 60L + c;
        }
        if (a >= 60) return -1L;
        return a * 60L + b;
    }

    // ------------------------------------------------------------------ rules

    private RawLine rawOf(String raw, String source, int l, int t, int r, int b, float conf,
                          boolean heading, boolean clickable, int order) {
        if (raw == null) return null;
        String[] san = AutonomyPerception.sanitize(raw);
        boolean injected = "1".equals(san[1]);
        String clean = san[0] == null ? "" : san[0].strip().replaceAll("\\s+", " ");
        clean = Rules.redact(clean);
        clean = HANDLE.matcher(clean).replaceAll("@[user]");
        if (clean.length() > MAX_LINE_CHARS) clean = clean.substring(0, MAX_LINE_CHARS - 1) + "…";
        RawLine out = new RawLine();
        out.raw = raw; out.text = clean; out.source = source; out.left = l; out.top = t; out.right = r; out.bottom = b;
        out.confidence = conf; out.heading = heading; out.clickable = clickable; out.injected = injected; out.order = order;
        return out;
    }

    private static boolean genericWindowTitle(String title) {
        String t = title.strip().toLowerCase(Locale.ROOT);
        return t.isEmpty() || t.equals("chrome") || t.equals("google chrome") || t.equals("firefox") || t.equals("edge")
                || t.equals("youtube") || t.equals("x") || t.equals("twitter") || t.equals("android system")
                || t.equals("設定") || t.equals("無題") || t.equals("new tab") || t.equals("新しいタブ");
    }

    static String cleanSiteTitle(String raw) {
        if (raw == null) return "";
        String t = raw.replace('\u00a0', ' ').strip().replaceAll("\\s+", " ");
        t = t.replaceAll("(?i)\\s*[-–—]\\s*(youtube|wikipedia|arxiv|python|mdn|documentation|docs)\\s*$", "");
        t = t.replaceAll("(?i)\\s*\\|\\s*(youtube|wikipedia|arxiv|python|mdn|documentation|docs)\\s*$", "");
        int bar = t.lastIndexOf(" | ");
        if (bar > 2) {
            String tail = t.substring(bar + 3).strip();
            if (tail.length() <= 28) t = t.substring(0, bar).strip();
        }
        return t.strip();
    }

    static String canonicalUrl(String rawUrl, String visibleText) {
        String u = rawUrl == null ? "" : rawUrl.strip();
        if (u.isEmpty() && visibleText != null) {
            Matcher m = URL.matcher(visibleText);
            if (m.find()) u = m.group();
        }
        if (u.isEmpty()) return "";
        u = u.replaceAll("[)\\]},.;、。]+$", "");
        try {
            URI uri = new URI(u);
            String scheme = uri.getScheme() == null ? "https" : uri.getScheme().toLowerCase(Locale.ROOT);
            if (!scheme.equals("http") && !scheme.equals("https")) return "";
            String host = uri.getHost();
            if (host == null || host.isBlank()) return "";
            host = host.toLowerCase(Locale.ROOT);
            if (host.startsWith("www.")) host = host.substring(4);
            String path = uri.getRawPath() == null ? "" : uri.getRawPath();
            // Never persist a handle embedded in a profile/post URL path (privacy: handles are anonymous only).
            if (host.equals("x.com") || host.endsWith("twitter.com")) path = path.replaceFirst("^/[^/]+/status/", "/i/status/");
            path = path.replaceAll("/@[^/]+", "/@[user]");
            String out = "https://" + host + path;
            String query = uri.getRawQuery();
            if (query != null) {
                Matcher vm = Pattern.compile("(?:^|&)(v|id)=([A-Za-z0-9_-]{4,64})").matcher(query);
                if (vm.find() && (host.contains("youtube") || host.contains("youtu.be"))) out += "?v=" + vm.group(2);
            }
            if (host.contains("youtu.be") && out.equals("https://youtu.be" + path) && path.length() > 2) {
                out = "https://youtube.com/watch?v=" + path.substring(1);
            }
            return truncate(Rules.redact(out), 300);
        } catch (Exception bad) {
            String s = u.replaceAll("[?#].*$", "").replaceAll("\\s+", "");
            if (s.length() > 6 && s.contains(".")) return truncate(Rules.redact(s), 300);
            return "";
        }
    }

    static String hostOf(String url) {
        if (url == null || url.isBlank()) return "";
        try {
            String h = new URI(url).getHost();
            if (h == null) return "";
            h = h.toLowerCase(Locale.ROOT);
            return h.startsWith("www.") ? h.substring(4) : h;
        } catch (Exception bad) { return ""; }
    }

    private static String youtubeId(String original, String canonical) {
        for (String s : new String[]{original, canonical}) {
            if (s == null) continue;
            Matcher m = Pattern.compile("[?&]v=([A-Za-z0-9_-]{4,64})").matcher(s);
            if (m.find()) return m.group(1);
            Matcher y = Pattern.compile("youtu\\.be/([A-Za-z0-9_-]{4,64})").matcher(s);
            if (y.find()) return y.group(1);
        }
        return "";
    }

    private static String arxivId(String title, String url) {
        Matcher m = Pattern.compile("\\[(\\d{4}\\.\\d{4,5})").matcher(title == null ? "" : title);
        if (m.find()) return m.group(1);
        Matcher u = Pattern.compile("/abs/([^/?#]+)").matcher(url == null ? "" : url);
        return u.find() ? u.group(1) : "";
    }

    /** Fail-closed observation returned when observation consent (Input.observe) is false. */
    private static Observation blockedObservation(Input in) {
        UnifiedPerceptionRouter.Platform p = in.platformHint == null ? UnifiedPerceptionRouter.Platform.UNKNOWN : in.platformHint;
        return new Observation(p, "other", "unknown", "", "", "missing", "", "missing", "",
                "", "", List.of(), List.of(), List.of(), List.of(),
                new ReadRange(-1, -1, 0, 0, true, false),
                new WatchedRange(-1, -1, false, true),
                new ThreadContext(false, false, false, "", "", List.of(), ""),
                false, "", 0L, false, List.of("consent_denied"), true,
                Consult.SILENT, "consent_required_observe", false, List.of(),
                in.userSpeaking, in.tense, List.of("sw_consent_denied"));
    }

    static UnifiedPerceptionRouter.Platform platform(Input in, String category, String sanitizedTitle, String sanitizedUrl) {
        UnifiedPerceptionRouter.Platform hint = in.platformHint == null ? UnifiedPerceptionRouter.Platform.UNKNOWN : in.platformHint;
        String low = ((sanitizedTitle == null ? "" : sanitizedTitle) + " " + (sanitizedUrl == null ? "" : sanitizedUrl)
                + " " + in.appPackage).toLowerCase(Locale.ROOT);
        if (hint == UnifiedPerceptionRouter.Platform.YOUTUBE || low.contains("youtube.com/") || low.contains("youtu.be/")
                || low.contains(" - youtube")) return UnifiedPerceptionRouter.Platform.YOUTUBE;
        if (hint == UnifiedPerceptionRouter.Platform.X || low.contains("twitter.com/") || low.contains("x.com/")
                || low.contains("mastodon") || low.contains("twitter embed")) return UnifiedPerceptionRouter.Platform.X;
        if (hint == UnifiedPerceptionRouter.Platform.ANIME) return hint;
        if (hint == UnifiedPerceptionRouter.Platform.READING_STUDY) return hint;
        if (hint == UnifiedPerceptionRouter.Platform.GAME) return hint;
        if (hint == UnifiedPerceptionRouter.Platform.WEB) return hint;
        if ("youtube".equals(category)) return UnifiedPerceptionRouter.Platform.YOUTUBE;
        if ("sns".equals(category)) return UnifiedPerceptionRouter.Platform.X;
        if ("web".equals(category)) return UnifiedPerceptionRouter.Platform.WEB;
        return hint;
    }

    static String ruleCategory(String text) {
        String t = normSpace(truncate(text == null ? "" : text, 1500));
        if (containsAny(t, "youtube", "チャンネル登録", "視聴", "再生回数", "高評価", "チャンネル", "subscribers", "views",
                "watch later", "訂閱", "订阅", "觀看次數", "观看次数", "播放")) return "youtube";
        if (Pattern.compile("@[a-z0-9_]{2,20}").matcher(t).find() && containsAny(t, "follow", "フォロー", "リポスト",
                "repost", "replies", "返信", "いいね", "likes", "mastodon", "posts", "投稿", "post")) return "sns";
        if (containsAny(t, "wikipedia", "ウィキペディア", "維基百科", "维基百科", "arxiv", "abstract", "doi", "参考文献", "脚注", "出典")) return "web";
        return "other";
    }

    static String cleanSiteTitlePreserveCase(String raw) { return cleanSiteTitle(raw); }

    static String detectLanguage(String hint, String text) {
        if (hint != null) {
            String h = hint.strip().toLowerCase(Locale.ROOT).replace('_', '-');
            if (h.equals("ja") || h.startsWith("ja-")) return "ja";
            if (h.equals("en") || h.startsWith("en-")) return "en";
            if (h.equals("zh-hant") || h.equals("zh-tw") || h.equals("zh-hk") || h.equals("zh-traditional")) return "zh-Hant";
            if (h.equals("zh-hans") || h.equals("zh-cn") || h.equals("zh-sg") || h.equals("zh")) return "zh-Hans";
        }
        String s = text == null ? "" : text;
        int kana = 0, latin = 0, han = 0, trad = 0, simp = 0;
        for (int i = 0; i < s.length(); ) {
            int cp = s.codePointAt(i); i += Character.charCount(cp);
            if (cp >= 0x3040 && cp <= 0x30ff) kana++;
            else if (cp >= 0x4e00 && cp <= 0x9fff) {
                han++;
                char c = (char) cp;
                if ("這個為國學說維圖與來時間發現進實應體點開關門間問題經濟業區會後裡麼樣".indexOf(c) >= 0) trad++;
                if ("这为国学説维图与来时间发现进实应体点开关门间问题经济业区会后里么样".indexOf(c) >= 0) simp++;
            } else if (Character.isLetter(cp) && cp < 0x0250) latin++;
        }
        if (kana >= 2) return "ja";
        if (han > 0 && han >= latin / 2) return trad > simp ? "zh-Hant" : "zh-Hans";
        if (latin >= 3) return "en";
        if (han > 0) return trad > simp ? "zh-Hant" : "zh-Hans";
        return "unknown";
    }

    static boolean isAdLine(String line) {
        if (line == null) return false;
        String s = line.strip();
        if (s.isEmpty()) return false;
        if (AD_LINE.matcher(s).matches() && s.length() <= 80) return true;
        if (s.length() <= 48 && AD_INLINE.matcher(s).find()) return true;
        String low = s.toLowerCase(Locale.ROOT);
        return s.length() <= 30 && (low.equals("ad") || low.equals("広告") || low.equals("sponsored") || low.equals("promoted"));
    }

    static boolean isChromeLine(String line, String rawLower) {
        String s = line == null ? "" : line.strip();
        if (s.isEmpty()) return true;
        String low = s.toLowerCase(Locale.ROOT);
        if (UI_NOISE.contains(low) || UI_NOISE.contains(rawLower)) return true;
        if (CHROME_EXTRA.matcher(s).matches()) return true;
        if (s.length() <= 60 && CHROME_SUB.matcher(s).find()) return true;
        // Stricter than the Phase 16 broad substring helper: an article/post title may legitimately contain
        // words like "保存" or "再生"; only label-like chrome lines are dropped in the Phase 19 engine.
        String label = low.replaceAll("[\\s·・:：|\\-–—]+", " ").replaceAll("\\s*\\d[\\d,.]*\\s*(?:件|個|万|千|k|m)?$", "").strip();
        String consentLabel = low.replaceAll("^[「『【\\[(（<>＜\\-–—・·|｜:：\\s]+|[」』】\\])）>＞\\-–—・·|｜:：\\s]+$", "")
                .replaceAll("[\\s·・:：|\\-–—/]+", " ")
                .replaceAll("\\s*\\d[\\d,.]*\\s*(?:件|個|万|千|k|m)?$", "").strip();
        if (s.length() <= 40 && CONSENT_UI_LABEL.matcher(consentLabel).matches()) return true;
        if (s.length() <= 28 && label.matches("(?:ログイン|新規登録|会員登録|チャンネル登録|高評価|低評価|共有|保存|おすすめ|ホーム|検索|メニュー|設定|フォロー|フォロワー|タイムライン|再生|次へ|前へ|もっと見る|sign in|subscribe|share|like|save|home|search|settings|follow|open app|mute|unmute)")) return true;
        if (s.length() <= 80 && BOILER.matcher(s).find() && s.length() <= 70) {
            // A long article sentence that merely mentions "privacy" must not be dropped; boilerplate lines are label-like.
            return !s.matches(".*[。.!?！？].{24,}.*");
        }
        return false;
    }

    private static boolean isYouTubeMeta(String line, String compact) {
        if (compact.length() > 140) return false;
        String s = line.strip();
        if (YT_META.matcher(s).find() && (s.startsWith("@") || s.length() <= 90)) return true;
        return false;
    }

    private static boolean isXAuthorMetaLine(String line, String compact) {
        String s = line.strip();
        if (!s.startsWith("@")) return false;
        Matcher m = Pattern.compile("^@(?:\\[user\\]|[A-Za-z0-9_.]{2,30}(?:@[A-Za-z0-9.-]+)?)\\s*(.*)$").matcher(s);
        if (!m.matches()) return false;
        String rest = m.group(1).strip().toLowerCase(Locale.ROOT);
        if (rest.isEmpty()) return true;
        if (rest.length() > 30) return false;
        String norm = rest.replaceAll("[·•.\\-–—\\s]+", " ").strip();
        if (norm.isEmpty()) return true;
        return norm.matches("(?:follow|following|フォロー|フォロワー|verified|認証)(?:\\s+(?:you|me))?")
                || norm.matches("(?:follow|following|フォロー).*");
    }

    private static boolean isClearMainHeading(RawLine r, String title, boolean titleSeen) {
        if (titleSeen || r.text.isBlank()) return false;
        if (r.heading) return true;
        if (!title.isEmpty() && normSpace(r.text).equals(normSpace(title))) return true;
        String c = compact(r.text);
        return r.order <= 2 && c.length() >= 6 && c.length() <= 90 && !r.text.matches(".*[。.!?！？].*");
    }

    private static boolean containsContent(List<ScreenLine> lines) {
        for (ScreenLine l : lines) if (isContentRole(l.role()) && compact(l.text()).length() >= 2) return true;
        return false;
    }

    private static String normalizeHandle(String raw) {
        if (raw == null) return "";
        String h = raw.strip().toLowerCase(Locale.ROOT);
        if (h.startsWith("@")) h = h.substring(1);
        h = h.replaceAll("[.\\-]+$", "");
        return h;
    }

    private static String handleIn(String raw) {
        if (raw == null) return "";
        Matcher m = HANDLE.matcher(raw);
        return m.find() ? normalizeHandle(m.group(1)) : "";
    }

    /** Extracts an attribution handle from an observable SNS URL (no guessing when absent). */
    static String handleFromUrl(String rawUrl) {
        if (rawUrl == null || rawUrl.isBlank()) return "";
        try {
            URI uri = new URI(rawUrl.strip());
            String host = uri.getHost() == null ? "" : uri.getHost().toLowerCase(Locale.ROOT);
            if (host.startsWith("www.")) host = host.substring(4);
            String path = uri.getRawPath() == null ? "" : uri.getRawPath();
            if (host.equals("x.com") || host.endsWith("twitter.com") || host.equals("mobile.twitter.com")) {
                if (host.equals("platform.twitter.com") || host.equals("twitter.com") && path.startsWith("/embed")) return "";
                Matcher m = Pattern.compile("^/([A-Za-z0-9_]{2,30})(?:/status/|/?)").matcher(path);
                if (m.find()) {
                    String u = m.group(1);
                    if (!u.equals("i") && !u.equals("home") && !u.equals("search") && !u.equals("intent")) return u.toLowerCase(Locale.ROOT);
                }
                return "";
            }
            Matcher m = Pattern.compile("^/@([^/]+)").matcher(path);
            if (m.find() && !host.isEmpty()) return (m.group(1) + "@" + host).toLowerCase(Locale.ROOT);
        } catch (Exception ignored) {}
        return "";
    }

    private static String localHandle(String full) {
        String h = full == null ? "" : full.strip().toLowerCase(Locale.ROOT);
        if (h.startsWith("@")) h = h.substring(1);
        int at = h.indexOf('@');
        return at > 0 ? h.substring(0, at) : h;
    }

    /** Mastodon page titles look like `name: "post text" - instance`; returns the post text (still with its suffix
     * as in the DOM weak reference), or empty when the title is not that shape. */
    static String mastodonColonTitle(String pageTitle, String url) {
        if (pageTitle == null || pageTitle.isBlank()) return "";
        String u = url == null ? "" : url.toLowerCase(Locale.ROOT);
        if (u.contains("x.com/") || u.contains("twitter.com/")) return "";
        int c = pageTitle.indexOf(':');
        if (c <= 0 || c > 60) return "";
        String left = pageTitle.substring(0, c).strip();
        if (left.contains("://") || left.contains("{") || left.length() > 40) return "";
        String after = pageTitle.substring(c + 1).strip();
        while (!after.isEmpty() && "\"“”「『'".indexOf(after.charAt(0)) >= 0) after = after.substring(1).strip();
        while (!after.isEmpty() && "\"“”」』'".indexOf(after.charAt(after.length() - 1)) >= 0) after = after.substring(0, after.length() - 1).strip();
        return after.length() >= 6 ? after : "";
    }

    private static String anonOrLabel(String rawHandle) {
        if (rawHandle == null || rawHandle.isBlank()) return "";
        return "@u-" + anonHash(rawHandle).substring(0, 8);
    }

    private static boolean containsAny(String haystack, String... needles) {
        for (String n : needles) if (haystack.contains(n)) return true;
        return false;
    }

    private static boolean duplicatedOcr(String ocrRaw, List<String> axCompacts) {
        String c = compact(ocrRaw);
        if (c.length() < 3) return true;
        for (String a : axCompacts) {
            if (a.isEmpty()) continue;
            if (a.equals(c)) return true;
            int min = Math.min(a.length(), c.length()), max = Math.max(a.length(), c.length());
            if (min < 6) continue;
            // A much longer OCR line (combined authors/date/body line) adds observed text and must not be
            // dropped merely because one AX node is a substring of it.
            if (min < max * 0.68) continue;
            double contained = containment(c, a);
            if (contained >= 0.80 && (a.contains(c) || c.contains(a) || contained >= 0.9)) return true;
            if (min >= 10 && contained >= 0.88) return true;
        }
        return false;
    }

    /** Deterministic key-point score: capped verbatim length + role bonus, lower for raw tag/UI noise. */
    private static double importantScore(ScreenLine l) {
        String c = compact(l.text());
        int len = Math.min(c.length(), 160);
        double score = len;
        if (l.role() == UnifiedPerceptionRouter.Role.HEADING) score += 18;
        else if (l.role() == UnifiedPerceptionRouter.Role.DIALOGUE) score += 12;
        else if (l.role() == UnifiedPerceptionRouter.Role.SUBTITLE) score += 8;
        else score += 4;
        if (l.source().equals("OCR")) score += 3;
        // Pure hashtag/keyword lists: keep observable but deprioritise versus sentences.
        long hash = c.chars().filter(ch -> ch == '#').count();
        if (c.startsWith("#") || (hash > 0 && hash * 3 >= c.length())) score -= 22;
        // Trailing ellipsis/truncation or repeated single-character noise is weaker evidence.
        if (c.length() >= 4 && c.chars().distinct().count() <= 2) score -= 15;
        // Title is already the first point; do not double weight its exact echo above.
        return score;
    }

    private static boolean isDuplicatePoint(ScreenLine candidate, List<ScreenLine> selected) {
        String c = compact(candidate.text());
        if (c.length() < 4) return true;
        for (ScreenLine s : selected) {
            String p = compact(s.text());
            if (p.isEmpty()) continue;
            if (p.equals(c) || p.contains(c) || c.contains(p)) {
                // A shorter fragment of an already selected point adds no new verbatim evidence. A longer
                // candidate containing the selected title is kept only when it adds substantial new text.
                if (c.length() <= p.length() + 6 || c.length() <= 12) return true;
                if (containment(c, p) >= 0.82) return true;
            }
            if (Math.min(c.length(), p.length()) >= 8 && containment(c, p) >= 0.86) return true;
        }
        return false;
    }

    // ------------------------------------------------------------------ text helpers / hashes

    static String normSpace(String s) {
        if (s == null) return "";
        String n = Normalizer.normalize(s, Normalizer.Form.NFKC).replace('\u00a0', ' ');
        return n.replaceAll("\\s+", " ").strip().toLowerCase(Locale.ROOT);
    }

    static String compact(String s) {
        if (s == null) return "";
        String n = Normalizer.normalize(s, Normalizer.Form.NFKC).toLowerCase(Locale.ROOT);
        n = n.replaceAll("[\\u200b-\\u200f\\ufeff\\u00ad]", "");
        return n.replaceAll("\\s+", "");
    }

    private static double containment(String a, String b) {
        Set<String> sa = bigrams(a), sb = bigrams(b);
        if (sa.isEmpty() || sb.isEmpty()) return 0;
        int inter = 0;
        for (String x : sa) if (sb.contains(x)) inter++;
        return inter / (double) Math.min(sa.size(), sb.size());
    }

    private static Set<String> bigrams(String compact) {
        Set<String> out = new LinkedHashSet<>();
        if (compact.length() < 2) { if (!compact.isEmpty()) out.add(compact); return out; }
        for (int i = 0; i + 1 < compact.length(); i++) out.add(compact.substring(i, i + 2));
        return out;
    }

    private static String truncate(String s, int max) {
        if (s == null) return "";
        return s.length() <= max ? s : s.substring(0, Math.max(0, max - 1)) + "…";
    }

    private static long simhash64(String text) {
        String norm = normSpace(text);
        if (norm.isEmpty()) return 0L;
        int[] acc = new int[64];
        int n = 0;
        for (int i = 0; i + 2 <= norm.length(); i++) {
            long h = fnv1a(norm.substring(i, i + 2));
            for (int b = 0; b < 64; b++) acc[b] += ((h >>> b) & 1L) != 0 ? 1 : -1;
            n++;
        }
        if (n == 0) return 0L;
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

    private static int hamming(long a, long b) { return Long.bitCount(a ^ b); }

    /** Conservative near-duplicate test (e.g. same post re-rendered by OCR with tiny differences). */
    private static boolean nearDuplicate(String a, String b, long ha, long hb) {
        if (a == null || b == null || a.length() < 8 || b.length() < 8) return false;
        int min = Math.min(a.length(), b.length()), max = Math.max(a.length(), b.length());
        if (min < max * 0.85) return false;
        return hamming(ha, hb) <= 2 && containment(a, b) >= 0.92;
    }

    private static long parseHexLong(long value) {
        // SourceState.bodyHash stores the signed long directly (hex only for diagnostics); keep identity here.
        return value;
    }

    private static long sha64(String s) {
        try {
            byte[] d = MessageDigest.getInstance("SHA-256").digest(s.getBytes(StandardCharsets.UTF_8));
            long v = 0;
            for (int i = 0; i < 8; i++) v = (v << 8) | (d[i] & 0xffL);
            return v;
        } catch (Exception e) { return s.hashCode(); }
    }

    private static String sha256Hex(String s) {
        try {
            byte[] d = MessageDigest.getInstance("SHA-256").digest(s.getBytes(StandardCharsets.UTF_8));
            StringBuilder b = new StringBuilder(64);
            for (byte x : d) b.append(String.format(Locale.ROOT, "%02x", x));
            return b.toString();
        } catch (Exception e) { return Integer.toHexString(s.hashCode()); }
    }

    static String anonHash(String rawHandle) {
        String h = normalizeHandle(rawHandle);
        return sha256Hex("handle:" + h).substring(0, 16);
    }

    private static String sourceId(UnifiedPerceptionRouter.Platform platform, String url, String host, String title,
                                   String attributionHash, String bodyText, String appPackage) {
        String bodyKey = sha256Hex(compact(bodyText)).substring(0, 16);
        return switch (platform) {
            case YOUTUBE -> {
                String vid = youtubeId(url, url);
                if (!vid.isEmpty()) yield "yt:" + vid;
                yield "yt:" + sha256Hex(compact(title) + "|" + attributionHash).substring(0, 16);
            }
            case X -> "x:" + (attributionHash.isEmpty() ? "anon" : attributionHash.substring(0, 8)) + ":" + bodyKey;
            case WEB -> {
                if (!url.isEmpty()) yield "web:" + sha256Hex(url).substring(0, 20);
                yield "web:" + sha256Hex(compact(title) + "|" + host).substring(0, 20);
            }
            default -> {
                if (bodyKey.isEmpty()) yield "";
                yield platform.name().toLowerCase(Locale.ROOT) + ":" + sha256Hex(appPackage + "|" + compact(title) + "|" + (host.isEmpty() ? attributionHash : host)).substring(0, 16);
            }
        };
    }
}

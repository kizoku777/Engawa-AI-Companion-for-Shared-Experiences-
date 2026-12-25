package dev.muse.plus;

import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.regex.Pattern;

/**
 * Text-First vision routing and incremental screen text-delta compression.
 *
 * <p>Prevents sending redundant screenshots on text-heavy apps (X/SNS, browsers, reading, menus)
 * when local Accessibility + ML Kit OCR text is already clear, and trims 4,500-char screen dumps
 * down to ~300-550 chars of newly appeared body lines with UI chrome stripped.</p>
 *
 * <p>Pure Java (no Android runtime dependency except reading {@link Store} prefs via static helper).</p>
 */
final class ScreenTextCompressor {
    static final String PREF_TEXT_FIRST = "visionTextFirst";
    static final int DEFAULT_MAX_DELTA_CHARS = 550;
    static final int FALLBACK_ANCHOR_CHARS = 180;
    static final int MIN_MEANINGFUL_CHARS = 45;
    static final float LOW_OCR_CONFIDENCE = 0.65f;
    static final int SEEN_LINE_CAPACITY = 64;

    private static final Pattern CLOCK_LINE = Pattern.compile("^\\d{1,2}:\\d{2}(?::\\d{2})?$");
    private static final Pattern PERCENT_LINE = Pattern.compile("^\\d{1,3}%$");
    private static final Pattern NUMERIC_CHROME = Pattern.compile("^[\\d,./:kKmM万億千\\s+\\-–—·•|（）()]+$");
    private static final Set<String> EXACT_CHROME_TOKENS = Set.of(
            "ホーム", "検索", "みつける", "見つける", "話題を検索", "通知", "メッセージ", "dm",
            "戻る", "進む", "共有", "シェア", "いいね", "リポスト", "リツイート", "返信", "コメント",
            "ブックマーク", "保存", "フォロー", "フォロー中", "フォロワー", "おすすめ", "トレンド",
            "広告", "プロモーション", "スポンサー", "メニュー", "設定", "もっと見る", "さらに表示",
            "閉じる", "完了", "キャンセル", "home", "search", "explore", "notifications",
            "messages", "back", "share", "like", "likes", "repost", "reply", "bookmark",
            "follow", "following", "for you", "trending", "menu", "settings", "ad", "promoted"
    );
    private static final List<String> TEXT_FIRST_PACKAGE_HINTS = List.of(
            "twitter", "com.x.android", "chrome", "firefox", "browser", "emmx", "opera",
            "kindle", "line.android", "reddit", "discord", "threads", "bsky",
            "notion", "obsidian", "wikipedia", "docs", "hatena", "note.mu"
    );
    private static final List<String> ALWAYS_VISUAL_PACKAGE_HINTS = List.of(
            "youtube", "netflix", "twitch", "nicovideo", "bilibili", "primevideo", "screenfixture"
    );

    record RoutingDecision(boolean skipImage, String reason) {}
    record CompressionResult(String text, int rawChars, int compressedChars, int newLineCount) {}
    record Stats(long totalCompressed, long imagesSkippedTextFirst, long totalRawChars, long totalCompressedChars) {
        int charSavingsPercent() {
            if (totalRawChars <= 0L) return 0;
            long saved = Math.max(0L, totalRawChars - totalCompressedChars);
            return (int) Math.min(100L, Math.round(saved * 100.0 / totalRawChars));
        }
    }

    private String currentApp = "";
    private final LinkedHashSet<String> seenLines = new LinkedHashSet<>();
    private long totalCompressed;
    private long imagesSkippedTextFirst;
    private long totalRawChars;
    private long totalCompressedChars;

    static boolean isTextFirstEnabled(Store store) {
        return store == null || store.prefs.getBoolean(PREF_TEXT_FIRST, true);
    }

    static boolean isTextFirstPackage(String pkg) {
        if (pkg == null || pkg.isBlank()) return false;
        String lower = pkg.toLowerCase(Locale.ROOT);
        for (String visualHint : ALWAYS_VISUAL_PACKAGE_HINTS) {
            if (lower.contains(visualHint)) return false;
        }
        for (String textHint : TEXT_FIRST_PACKAGE_HINTS) {
            if (lower.contains(textHint)) return true;
        }
        return false;
    }

    static float averageOcrConfidence(ScreenAccess.Layout layout) {
        if (layout == null || layout.ocrLines() == null || layout.ocrLines().isEmpty()) return -1f;
        double sum = 0.0;
        int count = 0;
        for (ScreenAccess.OcrLine line : layout.ocrLines()) {
            if (line != null && line.confidence() > 0f && Float.isFinite(line.confidence())) {
                sum += line.confidence();
                count++;
            }
        }
        return count == 0 ? -1f : (float) (sum / count);
    }

    synchronized void reset() {
        currentApp = "";
        seenLines.clear();
    }

    synchronized void resetStats() {
        totalCompressed = 0L;
        imagesSkippedTextFirst = 0L;
        totalRawChars = 0L;
        totalCompressedChars = 0L;
    }

    synchronized Stats stats() {
        return new Stats(totalCompressed, imagesSkippedTextFirst, totalRawChars, totalCompressedChars);
    }

    synchronized RoutingDecision decideVisionRouting(boolean textFirstEnabled, String pkg, String activity,
                                                     String rawText, float avgOcrConfidence,
                                                     boolean userExplicitRequest) {
        if (!textFirstEnabled) return new RoutingDecision(false, "Text-First無効");
        if (userExplicitRequest) return new RoutingDecision(false, "ユーザー明示要求");
        boolean textPkg = isTextFirstPackage(pkg);
        if (("ゲーム".equals(activity) || "動画".equals(activity)) && !textPkg) {
            return new RoutingDecision(false, "動画・ゲーム優先");
        }
        if (avgOcrConfidence >= 0f && avgOcrConfidence < LOW_OCR_CONFIDENCE) {
            return new RoutingDecision(false, "OCR低信頼度");
        }
        int meaningfulChars = meaningfulCharCount(rawText);
        if (meaningfulChars < MIN_MEANINGFUL_CHARS) {
            return new RoutingDecision(false, "文字少ない(画像投稿候補)");
        }
        if (textPkg || "読書".equals(activity) || "勉強".equals(activity)) {
            imagesSkippedTextFirst++;
            return new RoutingDecision(true, "Text-First(差分テキスト優先)");
        }
        return new RoutingDecision(false, "通常ルーティング");
    }

    synchronized CompressionResult compress(String app, String rawText, int maxChars) {
        String normalizedApp = app == null ? "" : app;
        if (!normalizedApp.equals(currentApp)) {
            currentApp = normalizedApp;
            seenLines.clear();
        }
        int cap = Math.max(80, maxChars);
        if (rawText == null || rawText.isBlank()) {
            return new CompressionResult("", 0, 0, 0);
        }
        int rawLen = rawText.length();
        List<String> cleaned = extractMeaningfulLines(rawText);
        List<String> newLines = new ArrayList<>();
        List<String> fallbackLines = new ArrayList<>();

        for (String line : cleaned) {
            if (!seenLines.contains(line)) {
                newLines.add(line);
                rememberSeenLine(line);
            } else {
                fallbackLines.add(line);
            }
        }

        String out;
        if (!newLines.isEmpty()) {
            out = joinUpTo(newLines, cap);
        } else if (!fallbackLines.isEmpty()) {
            String anchor = joinUpTo(fallbackLines, Math.min(cap, FALLBACK_ANCHOR_CHARS));
            out = anchor.isEmpty() ? "" : "[画面変化小] " + anchor;
        } else {
            out = truncate(rawText.replace('\n', ' ').strip(), Math.min(cap, FALLBACK_ANCHOR_CHARS));
        }

        totalCompressed++;
        totalRawChars += rawLen;
        totalCompressedChars += out.length();
        return new CompressionResult(out, rawLen, out.length(), newLines.size());
    }

    static String compressStateless(String rawText, int maxChars) {
        if (rawText == null || rawText.isBlank()) return "";
        int cap = Math.max(80, maxChars);
        List<String> cleaned = extractMeaningfulLines(rawText);
        if (cleaned.isEmpty()) {
            return truncate(rawText.replace('\n', ' ').strip(), cap);
        }
        return joinUpTo(cleaned, cap);
    }

    static int meaningfulCharCount(String rawText) {
        if (rawText == null || rawText.isBlank()) return 0;
        int total = 0;
        for (String line : extractMeaningfulLines(rawText)) {
            total += line.length();
        }
        return total;
    }

    private void rememberSeenLine(String line) {
        seenLines.remove(line);
        while (seenLines.size() >= SEEN_LINE_CAPACITY) {
            var it = seenLines.iterator();
            if (!it.hasNext()) break;
            it.next();
            it.remove();
        }
        seenLines.add(line);
    }

    private static List<String> extractMeaningfulLines(String rawText) {
        LinkedHashSet<String> unique = new LinkedHashSet<>();
        String[] lines = rawText.split("\\r?\\n");
        for (String raw : lines) {
            if (raw == null) continue;
            String line = raw.replace('\t', ' ').replaceAll("\\s{2,}", " ").strip();
            if (line.length() < 2) continue;
            if (isBoilerplate(line)) continue;
            unique.add(line);
        }
        return new ArrayList<>(unique);
    }

    static boolean isBoilerplate(String line) {
        if (line == null || line.isBlank()) return true;
        String trimmed = line.strip();
        if (trimmed.length() <= 1) return true;
        if (CLOCK_LINE.matcher(trimmed).matches()) return true;
        if (PERCENT_LINE.matcher(trimmed).matches()) return true;
        if (NUMERIC_CHROME.matcher(trimmed).matches()) return true;
        String lower = trimmed.toLowerCase(Locale.ROOT);
        return EXACT_CHROME_TOKENS.contains(lower);
    }

    private static String joinUpTo(List<String> lines, int maxChars) {
        StringBuilder sb = new StringBuilder();
        for (String line : lines) {
            int added = (sb.length() == 0 ? 0 : 1) + line.length();
            if (sb.length() + added <= maxChars) {
                if (sb.length() > 0) sb.append('\n');
                sb.append(line);
            } else {
                int remain = maxChars - sb.length() - (sb.length() == 0 ? 0 : 1);
                if (remain >= 16) {
                    if (sb.length() > 0) sb.append('\n');
                    sb.append(truncate(line, remain));
                }
                break;
            }
        }
        return sb.toString();
    }

    private static String truncate(String s, int maxChars) {
        if (s.length() <= maxChars) return s;
        return maxChars <= 1 ? s.substring(0, maxChars) : s.substring(0, maxChars - 1) + "…";
    }
}

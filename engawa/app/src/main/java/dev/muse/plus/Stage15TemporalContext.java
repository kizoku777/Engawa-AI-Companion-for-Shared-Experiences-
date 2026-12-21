package dev.muse.plus;

import java.text.Normalizer;
import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.regex.Pattern;

/**
 * Pure-Java helpers distilled from the Stage 15 semantic experience research (read-only reuse, no weights,
 * no new dependency): temporal context windows (5 s / 30 s / 2 m / 5 m), timestamp bounds, meaningful
 * article/post units, sentence units for evidence citations and line-id grounding.
 */
final class Stage15TemporalContext {
    enum Window {
        FIVE_SECONDS(5_000L, "5s"),
        THIRTY_SECONDS(30_000L, "30s"),
        TWO_MINUTES(120_000L, "2m"),
        FIVE_MINUTES(300_000L, "5m");

        final long millis;
        final String label;

        Window(long millis, String label) { this.millis = millis; this.label = label; }
    }

    private static final Pattern URL = Pattern.compile("(?i)https?://\\S+");
    private static final Pattern HASHTAG = Pattern.compile("(?<![A-Za-z0-9_])#[\\p{L}\\p{N}_]+");
    private static final Pattern HANDLE = Pattern.compile("(?<![A-Za-z0-9_])@[A-Za-z0-9_.@-]+");
    private static final Pattern TIME_ONLY = Pattern.compile(
            "(?i)^[\\d\\s:：/\\-.,+年月日時分秒前後·•]+$");
    private static final Pattern RELATIVE_TIME_ONLY = Pattern.compile(
            "(?i)^[\\d.,]+\\s*(?:秒|分|時間|日|週間|か月|カ月|年|hours?|minutes?|days?|weeks?|months?|years?)\\s*(?:前|ago)?$");

    private Stage15TemporalContext() {}

    /** Bedrock Stage 15 temporal window for a gap between observations (null when older than 5 minutes). */
    static Window windowFor(long deltaMs) {
        if (deltaMs < 0) return null;
        for (Window w : Window.values()) if (deltaMs <= w.millis) return w;
        return null;
    }

    /** Long gaps open a new context window instead of extending the previous 5-minute context. */
    static boolean shouldResetContext(long deltaMs) {
        return deltaMs < 0 || deltaMs > Window.FIVE_MINUTES.millis;
    }

    /** Stage 15 fails closed on video timestamps beyond a known duration. Unknown duration stays allowed. */
    static boolean timestampInBounds(int timestampSec, long durationMs) {
        if (timestampSec < 0 || durationMs <= 0) return true;
        return timestampSec * 1000L <= durationMs;
    }

    /** Whether a timed claim lies inside the explicitly observed watched range. */
    static boolean inWatchedRange(int timestampSec, int fromSec, int toSec, boolean rangeKnown) {
        if (!rangeKnown || timestampSec < 0 || fromSec < 0 || toSec < fromSec) return false;
        return timestampSec >= fromSec && timestampSec <= toSec;
    }

    /**
     * A meaningful article/post unit for key-point selection: not URL-only, hashtag/handle-only, a bare
     * timestamp/relative-time label or punctuation noise. Content with substantive text is kept.
     */
    static boolean isMeaningfulUnit(String text) {
        if (text == null) return false;
        String s = Normalizer.normalize(text, Normalizer.Form.NFKC).strip();
        if (s.isEmpty()) return false;
        if (TIME_ONLY.matcher(s).matches() || RELATIVE_TIME_ONLY.matcher(s).matches()) return false;
        String remaining = URL.matcher(s).replaceAll(" ");
        remaining = HASHTAG.matcher(remaining).replaceAll(" ");
        remaining = HANDLE.matcher(remaining).replaceAll(" ");
        remaining = remaining.replaceAll("[\\s\\p{Punct}、。・·]+", "");
        return remaining.codePointCount(0, remaining.length()) >= 6;
    }

    /** Substance length used to rank important units without letting long URLs dominate. */
    static int substanceLength(String text) {
        if (text == null) return 0;
        String s = Normalizer.normalize(text, Normalizer.Form.NFKC).toLowerCase(Locale.ROOT);
        s = URL.matcher(s).replaceAll(" ");
        s = HASHTAG.matcher(s).replaceAll(" ");
        s = HANDLE.matcher(s).replaceAll(" ");
        return s.replaceAll("\\s+", "").length();
    }

    /** Sentence/paragraph units with stable order for evidence claims (same split contract as Phase 19). */
    static List<String> sentenceUnits(String text) {
        List<String> out = new ArrayList<>();
        if (text == null || text.isBlank()) return out;
        for (String part : text.split("(?<=[。．.!?！？])|\\s*\\|\\s*")) {
            String s = part == null ? "" : part.strip();
            if (!s.isEmpty()) out.add(s);
        }
        return out;
    }

    /** Deduplicates lines by compact text while preserving first-seen order. */
    static <T> List<T> dedupeByCompact(List<T> items, java.util.function.Function<T, String> textOf) {
        List<T> out = new ArrayList<>();
        Set<String> seen = new LinkedHashSet<>();
        if (items == null) return out;
        for (T item : items) {
            if (item == null) continue;
            String c = SocialWebScreenEngine.compact(textOf.apply(item));
            if (c.isEmpty() || !seen.add(c)) continue;
            out.add(item);
        }
        return out;
    }

    /** Verifies that an important point is backed by an observed content line (or the observed title). */
    static boolean groundedPoint(SocialWebScreenEngine.Observation ob, SocialWebScreenEngine.ScreenLine point) {
        if (ob == null || point == null || point.injected() || point.text() == null || point.text().isBlank()) return false;
        if ("TITLE".equals(point.source()) || point.id() != null && point.id().startsWith("T")) {
            String c = SocialWebScreenEngine.compact(point.text());
            return !c.isEmpty() && c.equals(SocialWebScreenEngine.compact(ob.title()));
        }
        if (point.id() == null || ob.lines() == null) return false;
        for (SocialWebScreenEngine.ScreenLine line : ob.lines()) {
            if (line == null || line.id() == null) continue;
            if (line.id().equals(point.id()) && point.text().equals(line.text())
                    && SocialWebScreenEngine.isContentRole(line.role()) && !line.injected()) return true;
        }
        return false;
    }
}

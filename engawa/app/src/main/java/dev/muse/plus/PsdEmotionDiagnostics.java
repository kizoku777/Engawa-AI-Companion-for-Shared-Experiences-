package dev.muse.plus;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/**
 * Developer-only, strictly IN-MEMORY ring buffer for PSD emotion/gesture decisions.
 * - Never persists to disk, SharedPreferences, or SQLite.
 * - Truncates AI output text only (<= 48 chars); NEVER stores raw user utterances or PII.
 * - Cleared automatically on service stop, destroy, or explicit wipe.
 */
final class PsdEmotionDiagnostics {
    static final int MAX_ENTRIES = 40;
    static final int MAX_PREVIEW_CHARS = 48;

    record Entry(
            long atMs,
            String aiUtterancePreview,
            String presetKey,
            String motionHint,
            String phase,
            String reason,
            List<String> contributors,
            int lagMs,
            int holdMs,
            boolean abstained
    ) {}

    private static final ArrayDeque<Entry> RING = new ArrayDeque<>(MAX_ENTRIES);

    private PsdEmotionDiagnostics() {}

    static synchronized void record(long atMs, String aiUtterance, PsdEmotionExpressionAdapter.Decision d) {
        if (d == null) return;
        String preview = truncate(aiUtterance, MAX_PREVIEW_CHARS);
        Entry e = new Entry(
                atMs,
                preview,
                d.presetKey(),
                d.motionHint(),
                d.phase(),
                d.reason(),
                d.contributors() == null ? List.of() : List.copyOf(d.contributors()),
                d.lagMs(),
                d.holdMs(),
                d.abstained()
        );
        if (RING.size() >= MAX_ENTRIES) {
            RING.removeFirst();
        }
        RING.addLast(e);
    }

    static synchronized List<Entry> snapshot() {
        List<Entry> out = new ArrayList<>(RING);
        Collections.reverse(out);
        return Collections.unmodifiableList(out);
    }

    static synchronized void clear() {
        RING.clear();
    }

    static synchronized int size() {
        return RING.size();
    }

    static synchronized String summary() {
        if (RING.isEmpty()) return "履歴なし";
        Entry last = RING.peekLast();
        return RING.size() + "件 / 直近: " + last.presetKey() + " (" + last.phase() + ", " + last.lagMs() + "ms)";
    }

    private static String truncate(String s, int maxChars) {
        if (s == null || s.isEmpty()) return "(無言)";
        String clean = s.replace('\n', ' ').replace('\r', ' ').trim();
        int cp = clean.codePointCount(0, clean.length());
        if (cp <= maxChars) return clean;
        return clean.substring(0, clean.offsetByCodePoints(0, maxChars)) + "…";
    }
}

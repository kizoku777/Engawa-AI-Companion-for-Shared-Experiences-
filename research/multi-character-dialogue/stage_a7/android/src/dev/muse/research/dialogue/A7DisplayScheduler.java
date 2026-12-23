package dev.muse.research.dialogue;

import java.util.ArrayList;
import java.util.List;

/**
 * Stage A7 Android integration candidate: deterministic local display scheduler and
 * lookahead cancellation guard, kept independent from PSD/TTS/product code.
 *
 * Existing app classes to integrate with (not modified here):
 *   MultiSpeakerStreamParser / A3StreamingDialogueParser (parser compatibility)
 *   LookaheadQueue / SemanticDeltaReplanner (prefetch expiry/cancel)
 *   T3ExpressionBridge IC-001 (emotion/gesture for confirmed-displayed lines only)
 */
public final class A7DisplayScheduler {
    public static final long MIN_GAP_MS = 150;
    public static final long MAX_GAP_MS = 600;
    public static final double SEMANTIC_DELTA_CANCEL = 0.5;

    public static final class PlannedLine {
        public final String speaker;
        public final String text;
        public final long displayAtMs;
        PlannedLine(String speaker, String text, long displayAtMs) {
            this.speaker = speaker; this.text = text; this.displayAtMs = displayAtMs;
        }
    }

    private A7DisplayScheduler() {}

    /** Same formula as Stage A7 Python simulation: clamp(150, 600, 120 + 12*len). */
    public static long gapForText(String text) {
        long g = 120L + 12L * (text == null ? 0 : text.length());
        return Math.max(MIN_GAP_MS, Math.min(MAX_GAP_MS, g));
    }

    public static List<PlannedLine> plan(List<A7DialogueParser.DialogueLine> lines, long baseDisplayAtMs) {
        List<PlannedLine> out = new ArrayList<>();
        long t = baseDisplayAtMs;
        for (int i = 0; i < lines.size(); i++) {
            A7DialogueParser.DialogueLine ln = lines.get(i);
            out.add(new PlannedLine(ln.speaker, ln.text, t));
            if (i + 1 < lines.size()) t += gapForText(ln.text);
        }
        return out;
    }

    /** A prefetched turn is discarded if semantic delta exceeds threshold or user interrupts. */
    public static boolean shouldCancelPrefetch(double semanticDelta, boolean userInterrupted) {
        return userInterrupted || semanticDelta > SEMANTIC_DELTA_CANCEL;
    }

    /** Lines disposable only before confirmation; displayed lines never change expressions retroactively. */
    public static long totalDisplayWindowMs(List<A7DialogueParser.DialogueLine> lines) {
        long total = 0;
        for (int i = 0; i + 1 < lines.size(); i++) total += gapForText(lines.get(i).text);
        return total;
    }
}

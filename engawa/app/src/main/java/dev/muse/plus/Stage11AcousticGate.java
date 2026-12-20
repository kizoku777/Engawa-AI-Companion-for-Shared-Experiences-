package dev.muse.plus;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * Phase 5 Stage 11 acoustic post-processing adapter for the product's existing YAMNet hits.
 * Adopts only the verified dependency-free post-processing: confidence floor, same-category
 * duplicate merging (<= 400 ms; the research 0.9 s value collapsed repeated cues), and the
 * fail-closed audio availability gate. No acoustic teacher/student weights are bundled or run.
 */
final class Stage11AcousticGate {
    static final long MERGE_GAP_MS = 400L;
    static final float HIGH = 0.50f;
    private static final float MIN_SCORE = 0.29f;

    private final Map<String, Long> lastAcceptedAt = new HashMap<>();
    private long accepted, suppressed, rejected;

    /** Returns the filtered hits (immediate, no delay) for the existing callers. */
    synchronized List<AcousticEvents.Hit> accept(long evaluatedAtMs, List<AcousticEvents.Hit> hits) {
        if (hits == null || hits.isEmpty()) return List.of();
        Map<String, AcousticEvents.Hit> strongest = new HashMap<>();
        for (AcousticEvents.Hit h : hits) {
            if (h == null || h.category() == null || !Float.isFinite(h.score())) { rejected++; continue; }
            if (!h.strong() || h.score() < MIN_SCORE) { rejected++; continue; }
            AcousticEvents.Hit prev = strongest.get(h.category());
            if (prev == null || h.score() > prev.score()) strongest.put(h.category(), h);
        }
        List<AcousticEvents.Hit> out = new ArrayList<>();
        long now = evaluatedAtMs > 0 ? evaluatedAtMs : 0L;
        for (AcousticEvents.Hit h : strongest.values()) {
            long at = h.at() > 0 ? h.at() : now;
            Long last = lastAcceptedAt.get(h.category());
            if (last != null && at - last <= MERGE_GAP_MS) { suppressed++; continue; }
            if (last != null && at < last) continue;
            lastAcceptedAt.put(h.category(), at);
            // Normalize to the gate's firing timestamp for Stage8 TTL windows while retaining duration/peak.
            out.add(new AcousticEvents.Hit(h.category(), now > 0 ? now : at, Math.max(100L, h.duration()), h.score()));
            accepted++;
        }
        out.sort((a, b) -> Float.compare(b.score(), a.score()));
        return out;
    }

    synchronized void reset() { lastAcceptedAt.clear(); }

    static double audioCue(float confidence, float audioAvailable) {
        return AcousticEventStateMachine.applyAudioGate(confidence, audioAvailable);
    }

    static double fuse(float visual, float audio, float audioAvailable) {
        return AcousticEventStateMachine.combineWithVisual(visual, audio, audioAvailable);
    }

    synchronized long accepted() { return accepted; }
    synchronized long suppressed() { return suppressed; }
    synchronized long rejected() { return rejected; }
}

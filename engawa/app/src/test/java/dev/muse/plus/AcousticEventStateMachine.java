package dev.muse.plus;

import java.util.ArrayList;
import java.util.List;

/**
 * Stage 11 pure-Java acoustic event state machine (no external dependencies; research artifact
 * research/real-world-cognition-lab/stage11/scripts/java/AcousticEventStateMachine.java).
 * Online per-class hysteresis, minimum duration, same-event gap merging and refractory period.
 * Used only for candidate hints / abstention; audio alone never triggers an automatic spoken or
 * embodied reaction (Stage 11 handoff constraint).
 */
    /**
     * Legacy Phase 16 standalone hysteresis helper retained for existing unit tests only.
     * Production acoustic decisions go through the single {@link Stage11AcousticGate} instance shared by
     * {@link MuseOverlay} (playback availability + Silero VAD + YAMNet) and {@link UnifiedPerceptionRouter}.
     */
    @Deprecated
final class AcousticEventStateMachine {
    static final class Event {
        final int cls;
        final long startMs, endMs;
        final double peak;

        Event(int cls, long startMs, long endMs, double peak) {
            this.cls = cls; this.startMs = startMs; this.endMs = endMs; this.peak = peak;
        }
    }

    private static final class Seg {
        int a, b;
        double peak;
        Seg(int a, int b, double peak) { this.a = a; this.b = b; this.peak = peak; }
    }

    private final int nClasses;
    private final double[] high, low;
    private final double fps, minDurSec, mergeGapSec, refractorySec, refractoryFrames;
    private final int minFrames;
    private final boolean[] active;
    private final int[] startFrame;
    private final double[] peak, lastOffFrame;
    private final List<List<Seg>> segs = new ArrayList<>();
    private int frame;

    AcousticEventStateMachine(double[] high, double[] low, double fps, double minDurSec, double mergeGapSec,
                              double refractorySec) {
        if (high == null || low == null || high.length == 0 || low.length != high.length) {
            throw new IllegalArgumentException("threshold length mismatch");
        }
        this.nClasses = high.length;
        this.high = high.clone();
        this.low = low.clone();
        this.fps = fps > 0 ? fps : 10.0;
        this.minDurSec = Math.max(0, minDurSec);
        this.mergeGapSec = Math.max(0, mergeGapSec);
        this.refractorySec = Math.max(0, refractorySec);
        this.minFrames = Math.max(1, (int) Math.round(this.minDurSec * this.fps));
        this.refractoryFrames = this.refractorySec * this.fps;
        this.active = new boolean[nClasses];
        this.startFrame = new int[nClasses];
        this.peak = new double[nClasses];
        this.lastOffFrame = new double[nClasses];
        for (int c = 0; c < nClasses; c++) {
            lastOffFrame[c] = -1e18;
            segs.add(new ArrayList<>());
        }
    }

    void acceptFrame(double[] scores) {
        if (scores == null || scores.length != nClasses) throw new IllegalArgumentException("scores length mismatch");
        int i = frame;
        for (int c = 0; c < nClasses; c++) {
            double v = scores[c];
            if (!Double.isFinite(v)) v = 0.0;
            if (!active[c]) {
                if (v >= high[c] && (i - lastOffFrame[c]) > refractoryFrames) {
                    active[c] = true;
                    startFrame[c] = i;
                    peak[c] = v;
                }
            } else {
                if (v > peak[c]) peak[c] = v;
                if (v < low[c]) {
                    int a = startFrame[c], b = i - 1;
                    if (i - a >= minFrames) segs.get(c).add(new Seg(a, b, peak[c]));
                    active[c] = false;
                    lastOffFrame[c] = i;
                }
            }
        }
        frame++;
    }

    List<Event> flush() {
        int t = frame;
        for (int c = 0; c < nClasses; c++) {
            if (active[c]) {
                int a = startFrame[c];
                if (t - a >= minFrames) segs.get(c).add(new Seg(a, t - 1, peak[c]));
                active[c] = false;
            }
        }
        List<Event> out = new ArrayList<>();
        for (int c = 0; c < nClasses; c++) {
            List<Seg> list = segs.get(c);
            if (list.isEmpty()) continue;
            List<Seg> merged = new ArrayList<>();
            for (Seg s : list) {
                if (merged.isEmpty()) {
                    merged.add(new Seg(s.a, s.b, s.peak));
                } else {
                    Seg prev = merged.get(merged.size() - 1);
                    double gapSec = (s.a - prev.b - 1) / fps;
                    if (gapSec <= mergeGapSec) {
                        prev.b = s.b;
                        prev.peak = Math.max(prev.peak, s.peak);
                    } else {
                        merged.add(new Seg(s.a, s.b, s.peak));
                    }
                }
            }
            for (Seg s : merged) {
                out.add(new Event(c, Math.round(s.a * 1000.0 / fps), Math.round((s.b + 1) * 1000.0 / fps), s.peak));
            }
        }
        segs.forEach(List::clear);
        frame = 0;
        for (int c = 0; c < nClasses; c++) lastOffFrame[c] = -1e18;
        return out;
    }

    void reset() {
        frame = 0;
        for (int c = 0; c < nClasses; c++) {
            active[c] = false;
            peak[c] = 0;
            lastOffFrame[c] = -1e18;
            segs.get(c).clear();
        }
    }
}

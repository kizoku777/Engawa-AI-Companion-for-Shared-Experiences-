package dev.muse.plus;

import java.util.ArrayList;
import java.util.List;

/**
 * Stage 11 pure-Java acoustic event state machine (ported from
 * research/stage11-acoustic-understanding/.../AcousticEventStateMachine.java @ 1982e06).
 * Hysteresis, minimum duration, same-event gap merging and refractory period per class.
 * No model weights are bundled; only this dependency-free verified post-processor and the
 * audio-availability gate are adopted.
 */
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
        int a, b; double peak;
        Seg(int a, int b, double peak) { this.a = a; this.b = b; this.peak = peak; }
    }

    private final int nClasses;
    private final double[] high, low;
    private final double fps, mergeGapSec, refractoryFrames;
    private final int minFrames;
    private final boolean[] active;
    private final int[] startFrame;
    private final double[] peak, lastOffFrame;
    private final List<List<Seg>> segs;
    private int frame;

    AcousticEventStateMachine(double[] high, double[] low, double fps, double minDurSec,
                              double mergeGapSec, double refractorySec) {
        if (high == null || low == null || high.length != low.length || high.length == 0)
            throw new IllegalArgumentException("threshold length mismatch");
        this.nClasses = high.length; this.high = high.clone(); this.low = low.clone();
        this.fps = fps > 0 ? fps : 25.0; this.mergeGapSec = Math.max(0, mergeGapSec);
        this.refractoryFrames = Math.max(0, refractorySec) * this.fps;
        this.minFrames = Math.max(1, (int) Math.round(Math.max(0, minDurSec) * this.fps));
        active = new boolean[nClasses]; startFrame = new int[nClasses]; peak = new double[nClasses];
        lastOffFrame = new double[nClasses];
        for (int c = 0; c < nClasses; c++) lastOffFrame[c] = -1e18;
        segs = new ArrayList<>();
        for (int c = 0; c < nClasses; c++) segs.add(new ArrayList<>());
    }

    void acceptFrame(double[] scores) {
        if (scores == null || scores.length != nClasses) throw new IllegalArgumentException("scores length mismatch");
        int i = frame;
        for (int c = 0; c < nClasses; c++) {
            double v = scores[c];
            if (!Double.isFinite(v)) v = 0.0;
            if (!active[c]) {
                if (v >= high[c] && (i - lastOffFrame[c]) > refractoryFrames) {
                    active[c] = true; startFrame[c] = i; peak[c] = v;
                }
            } else {
                if (v > peak[c]) peak[c] = v;
                if (v < low[c]) {
                    int a = startFrame[c], b = i - 1;
                    if (i - a >= minFrames) segs.get(c).add(new Seg(a, b, peak[c]));
                    active[c] = false; lastOffFrame[c] = i;
                }
            }
        }
        frame++;
    }

    List<Event> flush() {
        int T = frame;
        for (int c = 0; c < nClasses; c++) if (active[c]) {
            int a = startFrame[c];
            if (T - a >= minFrames) segs.get(c).add(new Seg(a, T - 1, peak[c]));
            active[c] = false;
        }
        List<Event> out = new ArrayList<>();
        for (int c = 0; c < nClasses; c++) {
            List<Seg> merged = new ArrayList<>();
            for (Seg s : segs.get(c)) {
                if (merged.isEmpty()) { merged.add(new Seg(s.a, s.b, s.peak)); continue; }
                Seg prev = merged.get(merged.size() - 1);
                double gapSec = (s.a - prev.b - 1) / fps;
                if (gapSec <= mergeGapSec) { prev.b = s.b; prev.peak = Math.max(prev.peak, s.peak); }
                else merged.add(new Seg(s.a, s.b, s.peak));
            }
            for (Seg s : merged) out.add(new Event(c, Math.round(s.a * 1000.0 / fps),
                    Math.round(s.b * 1000.0 / fps), s.peak));
        }
        return out;
    }

    static double clamp01(double v) { return Double.isFinite(v) ? Math.max(0.0, Math.min(1.0, v)) : 0.0; }

    /** Stage 11 audio-availability fail-closed gate: audio contribution is zero below 0.5 availability. */
    static double applyAudioGate(double audioSignal, double audioAvailable) {
        double a = clamp01(audioSignal);
        return audioAvailable >= 0.5 ? a : 0.0;
    }

    static double combineWithVisual(double visualSignal, double audioSignal, double audioAvailable) {
        return 0.5 * clamp01(visualSignal) + 0.5 * applyAudioGate(audioSignal, audioAvailable);
    }
}

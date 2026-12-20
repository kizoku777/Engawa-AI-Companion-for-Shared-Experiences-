import java.io.BufferedReader;
import java.io.FileReader;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/**
 * Stage-11 pure-Java acoustic event state machine (no external dependencies).
 *
 * Online per-class event decoder: per-class thresholds (optional hysteresis), minimum duration,
 * same-event gap merging and refractory period. Mirrors s11_common.decode_trace (fps grid) for
 * offline parity when fed frame scores at a fixed frame rate.
 *
 * Also contains the Stage-8 GateSignals-compatible acoustic availability guard:
 * audio contribution is forced to zero when audioAvailable < 0.5.
 */
public final class AcousticEventStateMachine {
    public static final class Event {
        public final int cls;
        public final long startMs;
        public final long endMs;
        public final double peak;
        public Event(int cls, long startMs, long endMs, double peak) {
            this.cls = cls; this.startMs = startMs; this.endMs = endMs; this.peak = peak;
        }
    }

    private static final class Seg {
        int a, b; double peak;
        Seg(int a, int b, double peak) { this.a = a; this.b = b; this.peak = peak; }
    }

    private final int nClasses;
    private final double[] high;
    private final double[] low;
    private final double fps;
    private final double minDurSec;
    private final double mergeGapSec;
    private final double refractorySec;
    private final int minFrames;
    private final double refractoryFrames;

    private final boolean[] active;
    private final int[] startFrame;
    private final double[] peak;
    private final double[] lastOffFrame;
    private final List<List<Seg>> segs;
    private int frame = 0;

    public AcousticEventStateMachine(double[] high, double[] low, double fps,
                                     double minDurSec, double mergeGapSec, double refractorySec) {
        this.nClasses = high.length;
        if (low.length != nClasses) throw new IllegalArgumentException("threshold length mismatch");
        this.high = high.clone();
        this.low = low.clone();
        this.fps = fps;
        this.minDurSec = minDurSec;
        this.mergeGapSec = mergeGapSec;
        this.refractorySec = refractorySec;
        this.minFrames = Math.max(1, (int) Math.round(minDurSec * fps));
        this.refractoryFrames = refractorySec * fps;
        this.active = new boolean[nClasses];
        this.startFrame = new int[nClasses];
        this.peak = new double[nClasses];
        this.lastOffFrame = new double[nClasses];
        for (int c = 0; c < nClasses; c++) lastOffFrame[c] = -1e18;
        this.segs = new ArrayList<>();
        for (int c = 0; c < nClasses; c++) segs.add(new ArrayList<>());
    }

    /** Feed one frame of class scores (already smoothed/adaptive-transformed if desired). */
    public void acceptFrame(double[] scores) {
        if (scores.length != nClasses) throw new IllegalArgumentException("scores length mismatch");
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
                    int a = startFrame[c];
                    int b = i - 1;
                    if (i - a >= minFrames) segs.get(c).add(new Seg(a, b, peak[c]));
                    active[c] = false;
                    lastOffFrame[c] = i;
                }
            }
        }
        frame++;
    }

    /** Close open events and merge same-class events separated by <= mergeGapSec; returns all events. */
    public List<Event> flush() {
        int T = frame;
        for (int c = 0; c < nClasses; c++) {
            if (active[c]) {
                int a = startFrame[c];
                if (T - a >= minFrames) segs.get(c).add(new Seg(a, T - 1, peak[c]));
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
                long startMs = Math.round(s.a * 1000.0 / fps);
                long endMs = Math.round(s.b * 1000.0 / fps);
                out.add(new Event(c, startMs, endMs, s.peak));
            }
        }
        return out;
    }

    // ---- Stage-8 GateSignals-compatible acoustic availability guard ----
    public static double clamp01(double v) {
        if (Double.isNaN(v)) return 0.0;
        return Math.max(0.0, Math.min(1.0, v));
    }

    public static double applyAudioGate(double audioSignal, double audioAvailable) {
        double a = clamp01(audioSignal);
        return (audioAvailable >= 0.5) ? a : 0.0;
    }

    public static double combineWithVisual(double visualSignal, double audioSignal, double audioAvailable) {
        double v = clamp01(visualSignal);
        double a = applyAudioGate(audioSignal, audioAvailable);
        return 0.5 * v + 0.5 * a;
    }

    public static void main(String[] args) throws Exception {
        Locale.setDefault(Locale.US);
        if (args.length == 1 && args[0].equals("--gate-test")) {
            double[][] tests = {{0.0, 0.0, 0.0}, {0.0, 1.0, 0.0}, {0.0, 1.5, 0.0}, {0.0, -0.2, 0.0},
                                {0.5, 0.8, 0.0}, {1.0, 1.0, 1.0}, {0.5, 0.8, 1.0}, {0.5, 0.8, 0.49}};
            for (double[] t : tests) {
                double v = clamp01(t[0]);
                double a = applyAudioGate(t[1], t[2]);
                System.out.printf("GATE %.4f %.4f %.4f %.4f %.4f %n", t[0], t[1], t[2], v, a);
            }
            return;
        }
        if (args.length < 2) {
            System.err.println("usage: AcousticEventStateMachine <scores.csv> <config.txt> | --gate-test");
            System.exit(2);
        }
        // config.txt: line1 = fps,minDurSec,mergeGapSec,refractorySec ; line2 = high[] ; line3 = low[]
        List<String> cfg = new ArrayList<>();
        try (BufferedReader br = new BufferedReader(new FileReader(args[1]))) {
            String line;
            while ((line = br.readLine()) != null) if (!line.trim().isEmpty()) cfg.add(line.trim());
        }
        String[] head = cfg.get(0).split(",");
        double fps = Double.parseDouble(head[0].trim());
        double minDur = Double.parseDouble(head[1].trim());
        double mergeGap = Double.parseDouble(head[2].trim());
        double refractory = Double.parseDouble(head[3].trim());
        double[] high = parseDoubles(cfg.get(1));
        double[] low = parseDoubles(cfg.get(2));
        AcousticEventStateMachine sm = new AcousticEventStateMachine(high, low, fps, minDur, mergeGap, refractory);
        try (BufferedReader br = new BufferedReader(new FileReader(args[0]))) {
            String line;
            while ((line = br.readLine()) != null) {
                line = line.trim();
                if (line.isEmpty()) continue;
                sm.acceptFrame(parseDoubles(line));
            }
        }
        for (Event e : sm.flush()) {
            System.out.printf(Locale.US, "%d,%d,%d,%.6f%n", e.cls, e.startMs, e.endMs, e.peak);
        }
    }

    private static double[] parseDoubles(String line) {
        String[] p = line.split(",");
        double[] out = new double[p.length];
        for (int i = 0; i < p.length; i++) out[i] = Double.parseDouble(p[i].trim());
        return out;
    }
}

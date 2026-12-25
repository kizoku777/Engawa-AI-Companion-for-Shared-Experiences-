package dev.muse.plus;

import java.util.ArrayDeque;
import java.util.Arrays;

/**
 * Pure-Java pre-cloud screen filter that eliminates redundant VLM calls caused by camera pans,
 * scrolling feeds, repeating animated UI elements, visual echoes, and DRM blackouts.
 *
 * <p>Also enforces a sliding 1-hour vision call budget governor and thermal cooldown scaling.</p>
 */
final class VisionEscalationFilter {
    enum Action {
        DROP_STATIC,
        DROP_PAN_SCROLL,
        VISUAL_ECHO,
        ALLOW_VISION
    }

    record Fingerprint(int w, int h, float[] luma, float[] hsvHist64, long dHash, boolean blackout) {
        boolean usable() {
            return w >= 8 && h >= 8 && luma != null && luma.length >= w * h
                    && hsvHist64 != null && hsvHist64.length == 64;
        }

        static Fingerprint fromArgb(int[] argb, int width, int height, long dHash) {
            if (argb == null || width < 8 || height < 8 || argb.length < width * height) return null;
            int n = width * height;
            float[] luma = new float[n];
            float[] hist = new float[64]; // H=16 x S=4
            double sum = 0;
            double sumSq = 0;
            for (int i = 0; i < n; i++) {
                int p = argb[i];
                int r = (p >> 16) & 255;
                int g = (p >> 8) & 255;
                int b = p & 255;
                float y = (float) (0.299 * r + 0.587 * g + 0.114 * b);
                luma[i] = y;
                sum += y;
                sumSq += y * y;

                int max = Math.max(r, Math.max(g, b));
                int min = Math.min(r, Math.min(g, b));
                int delta = max - min;
                float sat = max == 0 ? 0f : (float) delta / max;
                float hue = 0f;
                if (delta > 0) {
                    if (max == r) hue = ((g - b) / (float) delta) % 6f;
                    else if (max == g) hue = (b - r) / (float) delta + 2f;
                    else hue = (r - g) / (float) delta + 4f;
                    hue *= 60f;
                    if (hue < 0f) hue += 360f;
                }
                int sBin = Math.min(3, (int) (sat * 4f));
                // Achromatic pixels (white/gray/black) have undefined hue; collapse them into bin 0
                // so 1-bit RGB/JPEG noise does not scatter across all 16 hue bins and inflate hsvDist.
                int hBin = sBin == 0 ? 0 : Math.min(15, (int) (hue / 22.5f));
                hist[hBin * 4 + sBin] += 1f;
            }
            for (int i = 0; i < 64; i++) hist[i] /= n;
            double mean = sum / n;
            double var = Math.max(0.0, sumSq / n - mean * mean);
            boolean blackout = mean < 6.0 && var < 4.0;
            return new Fingerprint(width, height, luma, hist, dHash, blackout);
        }
    }

    record Decision(Action action, double hsvDist, double mcResidual, int shiftX, int shiftY,
                    long matchedEchoHash, long recommendedCooldownMs, String reason) {
        boolean allowCloudVision() { return action == Action.ALLOW_VISION; }
        boolean isEcho() { return action == Action.VISUAL_ECHO; }
    }

    record Stats(long totalEvaluated, long droppedStatic, long droppedPanScroll,
                 long droppedVisualEcho, long droppedBudgetOrCooldown, long allowedVision) {}

    static final int ECHO_RING_CAPACITY = 12;
    static final int ECHO_MAX_HAMMING = 6;
    static final int MAX_SHIFT_CELLS = 16;
    static final double HARD_CUT_HSV = 0.28;
    static final double GRADUAL_MIN_HSV = 0.12;
    static final double GRADUAL_RESET_HSV = 0.08;
    static final double GRADUAL_ACCUM_TRIGGER = 0.35;
    static final double PAN_MAX_RESIDUAL = 0.055;
    static final double STICKY_PAN_MAX_RESIDUAL = 0.060;
    static final double PAN_IMPROVEMENT_RATIO = 0.65;
    static final double PAN_MAX_HSV = 0.24;
    static final double EMA_ALPHA = 0.25;
    static final double EMA_ANIMATED_THRESHOLD = 0.14;
    static final double EMA_ANIMATED_WEIGHT = 0.25;
    static final double STATIC_RESIDUAL_BASE = 0.045;
    static final double STATIC_RESIDUAL_LOW_BUDGET = 0.075;
    static final long HOUR_MS = 3_600_000L;
    static final long BASE_COOLDOWN_MS = 8_000L;
    static final long CUT_COOLDOWN_MS = 3_000L;
    static final int DEFAULT_HOURLY_LIMIT = 180;

    private final ArrayDeque<Long> echoHashes = new ArrayDeque<>(ECHO_RING_CAPACITY);
    private final ArrayDeque<Long> sentTimestamps = new ArrayDeque<>();
    private final int hourlyLimit;

    private String currentApp = "";
    private Fingerprint prev;
    private float[] cellDiffEma = new float[0];
    private double gradualAccum;
    private long lastSentAtMs = -1L;

    private long totalEvaluated;
    private long droppedStatic;
    private long droppedPanScroll;
    private long droppedVisualEcho;
    private long droppedBudgetOrCooldown;
    private long allowedVision;

    VisionEscalationFilter() {
        this(DEFAULT_HOURLY_LIMIT);
    }

    VisionEscalationFilter(int hourlyLimit) {
        this.hourlyLimit = Math.max(10, hourlyLimit);
    }

    synchronized void clear() {
        echoHashes.clear();
        prev = null;
        cellDiffEma = new float[0];
        gradualAccum = 0.0;
        lastSentAtMs = -1L;
        currentApp = "";
    }

    synchronized void onAppChanged(String app) {
        String normalized = app == null ? "" : app;
        if (!normalized.equals(currentApp)) {
            clear();
            currentApp = normalized;
        }
    }

    synchronized void resetStats() {
        totalEvaluated = 0;
        droppedStatic = 0;
        droppedPanScroll = 0;
        droppedVisualEcho = 0;
        droppedBudgetOrCooldown = 0;
        allowedVision = 0;
    }

    synchronized Stats stats() {
        return new Stats(totalEvaluated, droppedStatic, droppedPanScroll,
                droppedVisualEcho, droppedBudgetOrCooldown, allowedVision);
    }

    synchronized int recentVisionCalls(long nowMs) {
        pruneHourly(nowMs);
        return sentTimestamps.size();
    }

    synchronized void noteVisionSent(long dHash, long nowMs) {
        if (dHash != 0L) {
            echoHashes.remove(dHash);
            while (echoHashes.size() >= ECHO_RING_CAPACITY) echoHashes.removeFirst();
            echoHashes.addLast(dHash);
        }
        pruneHourly(nowMs);
        sentTimestamps.addLast(nowMs);
        lastSentAtMs = nowMs;
    }

    synchronized Decision evaluate(String app, Fingerprint curr, long nowMs, int thermalStatus) {
        return evaluate(app, curr, nowMs, thermalStatus, BASE_COOLDOWN_MS);
    }

    synchronized Decision evaluate(String app, Fingerprint curr, long nowMs, int thermalStatus, long baseCooldownMs) {
        totalEvaluated++;
        String normalized = app == null ? "" : app;
        if (!normalized.equals(currentApp)) {
            clear();
            currentApp = normalized;
        }
        if (curr == null || !curr.usable()) {
            droppedStatic++;
            return new Decision(Action.DROP_STATIC, 0, 0, 0, 0, 0L,
                    scaleCooldown(baseCooldownMs, false, thermalStatus), "無効なフレーム");
        }
        if (curr.blackout()) {
            clear();
            currentApp = normalized;
            droppedStatic++;
            return new Decision(Action.DROP_STATIC, 0, 0, 0, 0, 0L,
                    scaleCooldown(baseCooldownMs, false, thermalStatus), "DRM黒画面/暗転");
        }

        pruneHourly(nowMs);
        boolean lowBudget = sentTimestamps.size() >= (int) Math.ceil(hourlyLimit * 0.70);
        boolean hardBudget = sentTimestamps.size() >= hourlyLimit;
        double staticThreshold = lowBudget ? STATIC_RESIDUAL_LOW_BUDGET : STATIC_RESIDUAL_BASE;

        if (prev == null || prev.w() != curr.w() || prev.h() != curr.h()) {
            prev = curr;
            cellDiffEma = new float[curr.w() * curr.h()];
            gradualAccum = 0.0;
            long echoMatch = findEcho(curr.dHash());
            if (echoMatch != 0L) {
                droppedVisualEcho++;
                return new Decision(Action.VISUAL_ECHO, 0, 0, 0, 0, echoMatch,
                        scaleCooldown(baseCooldownMs, lowBudget, thermalStatus), "視覚エコー再利用");
            }
            if (hardBudget) {
                droppedBudgetOrCooldown++;
                return new Decision(Action.DROP_STATIC, 0, 1, 0, 0, 0L,
                        scaleCooldown(baseCooldownMs, true, thermalStatus), "1時間予算上限");
            }
            allowedVision++;
            return new Decision(Action.ALLOW_VISION, 1.0, 1.0, 0, 0, 0L,
                    scaleCooldown(CUT_COOLDOWN_MS, lowBudget, thermalStatus), "初回フレーム");
        }

        double hsvDist = bhattacharyyaDistance(prev.hsvHist64(), curr.hsvHist64());
        double rawDiff = rawDiffAndUpdateEma(prev, curr);

        // Twin-comparison shot/transition detector.
        boolean hardCut = hsvDist >= HARD_CUT_HSV;
        boolean gradualCut = false;
        if (hsvDist >= GRADUAL_MIN_HSV) {
            gradualAccum += hsvDist;
            if (gradualAccum >= GRADUAL_ACCUM_TRIGGER) {
                gradualCut = true;
                gradualAccum = 0.0;
            }
        } else if (hsvDist < GRADUAL_RESET_HSV) {
            gradualAccum = 0.0;
        }
        boolean sceneCut = hardCut || gradualCut;

        // 1D luminance projection shift estimation for pan/scroll suppression.
        Fingerprint base = prev;
        int[] shift = estimateShift1D(base, curr, 0, curr.h());
        int dx = shift[0];
        int dy = shift[1];
        double mcResidual = motionCompensatedWeightedResidual(base, curr, dx, dy);

        boolean fullPan = !sceneCut && (dx != 0 || dy != 0)
                && mcResidual < PAN_MAX_RESIDUAL
                && mcResidual < rawDiff * PAN_IMPROVEMENT_RATIO
                && hsvDist < PAN_MAX_HSV;
        boolean stickyPan = false;
        int panDx = dx, panDy = dy;
        double panResidual = mcResidual;
        if (!sceneCut && !fullPan && hsvDist < PAN_MAX_HSV) {
            int bandTop = curr.h() / 6;
            int bandBottom = curr.h() - bandTop;
            if (bandBottom - bandTop >= 8) {
                int[] cShift = estimateShift1D(base, curr, bandTop, bandBottom);
                int cDx = dx != 0 ? dx : cShift[0];
                int cDy = cShift[1] != 0 ? cShift[1] : dy;
                if (cDx != 0 || cDy != 0) {
                    double[] cStats = bandRawAndMcResidual(base, curr, cDx, cDy, bandTop, bandBottom);
                    double cRaw = cStats[0];
                    double cMc = cStats[1];
                    if (cMc < STICKY_PAN_MAX_RESIDUAL && cMc < cRaw * PAN_IMPROVEMENT_RATIO) {
                        stickyPan = true;
                        panDx = cDx;
                        panDy = cDy;
                        panResidual = cMc;
                    }
                }
            }
        }

        // Always advance reference frame for smooth sequential tracking.
        prev = curr;

        // Visual Echo ring buffer check (skipped on clear hard cuts to keep transitions accurate).
        if (!hardCut) {
            long echoMatch = findEcho(curr.dHash());
            if (echoMatch != 0L) {
                droppedVisualEcho++;
                return new Decision(Action.VISUAL_ECHO, hsvDist, mcResidual, dx, dy, echoMatch,
                        scaleCooldown(baseCooldownMs, lowBudget, thermalStatus), "視覚エコー再利用");
            }
        }

        // Camera pan / scrolling feed check (including sticky-header vertical scroll).
        if (fullPan || stickyPan) {
            droppedPanScroll++;
            return new Decision(Action.DROP_PAN_SCROLL, hsvDist, panResidual, panDx, panDy, 0L,
                    scaleCooldown(baseCooldownMs, lowBudget, thermalStatus), "カメラパン/スクロール除外");
        }

        // Static / repeating-UI only change check.
        if (!sceneCut && mcResidual < staticThreshold) {
            droppedStatic++;
            return new Decision(Action.DROP_STATIC, hsvDist, mcResidual, dx, dy, 0L,
                    scaleCooldown(baseCooldownMs, lowBudget, thermalStatus), "静止/反復UIのみ");
        }

        // Budget governor & cooldown gate.
        long minCooldown = scaleCooldown(sceneCut ? CUT_COOLDOWN_MS : baseCooldownMs, lowBudget, thermalStatus);
        if (hardBudget) {
            droppedBudgetOrCooldown++;
            return new Decision(Action.DROP_STATIC, hsvDist, mcResidual, dx, dy, 0L,
                    minCooldown, "1時間予算上限");
        }
        if (lastSentAtMs >= 0L && nowMs >= lastSentAtMs && nowMs - lastSentAtMs < minCooldown) {
            droppedBudgetOrCooldown++;
            return new Decision(Action.DROP_STATIC, hsvDist, mcResidual, dx, dy, 0L,
                    minCooldown, "クールダウン中");
        }

        allowedVision++;
        String reason = hardCut ? "HSVハードカット" : gradualCut ? "HSVフェード遷移" : "有意な視覚変化";
        return new Decision(Action.ALLOW_VISION, hsvDist, mcResidual, dx, dy, 0L, minCooldown, reason);
    }

    private long findEcho(long dHash) {
        if (dHash == 0L || echoHashes.isEmpty()) return 0L;
        for (Long h : echoHashes) {
            if (Long.bitCount(h ^ dHash) <= ECHO_MAX_HAMMING) return h;
        }
        return 0L;
    }

    private void pruneHourly(long nowMs) {
        while (!sentTimestamps.isEmpty() && nowMs - sentTimestamps.peekFirst() > HOUR_MS) {
            sentTimestamps.removeFirst();
        }
    }

    private double rawDiffAndUpdateEma(Fingerprint a, Fingerprint b) {
        int n = a.w() * a.h();
        if (cellDiffEma.length != n) cellDiffEma = new float[n];
        double sum = 0.0;
        for (int i = 0; i < n; i++) {
            double d = Math.abs(a.luma()[i] - b.luma()[i]) / 255.0;
            sum += d;
            cellDiffEma[i] = (float) ((1.0 - EMA_ALPHA) * cellDiffEma[i] + EMA_ALPHA * d);
        }
        return sum / n;
    }

    private int[] estimateShift1D(Fingerprint a, Fingerprint b, int yStart, int yEnd) {
        int w = a.w(), h = a.h();
        int bandY0 = Math.max(0, yStart);
        int bandY1 = Math.min(h, yEnd);
        int bandH = Math.max(1, bandY1 - bandY0);
        float[] pxA = new float[w], pxB = new float[w];
        float[] pyA = new float[bandH], pyB = new float[bandH];
        for (int y = bandY0; y < bandY1; y++) {
            int row = y * w;
            int by = y - bandY0;
            for (int x = 0; x < w; x++) {
                float va = a.luma()[row + x];
                float vb = b.luma()[row + x];
                pxA[x] += va;
                pxB[x] += vb;
                pyA[by] += va;
                pyB[by] += vb;
            }
        }
        for (int x = 0; x < w; x++) { pxA[x] /= bandH; pxB[x] /= bandH; }
        for (int by = 0; by < bandH; by++) { pyA[by] /= w; pyB[by] /= w; }

        int maxDx = Math.min(MAX_SHIFT_CELLS, w / 3);
        int maxDy = Math.min(MAX_SHIFT_CELLS, bandH / 3);
        int bestDx = best1DShift(pxA, pxB, maxDx);
        int bestDy = best1DShift(pyA, pyB, maxDy);
        return new int[]{bestDx, bestDy};
    }

    static int best1DShift(float[] a, float[] b, int maxShift) {
        double zeroErr = projectionError(a, b, 0);
        int bestS = 0;
        double bestErr = zeroErr;
        for (int s = -maxShift; s <= maxShift; s++) {
            if (s == 0) continue;
            double err = projectionError(a, b, s);
            if (err < bestErr) {
                bestErr = err;
                bestS = s;
            }
        }
        return (bestErr < zeroErr * 0.90 && bestErr < zeroErr - 0.5) ? bestS : 0;
    }

    private static double[] bandRawAndMcResidual(Fingerprint a, Fingerprint b, int dx, int dy,
                                                 int bandY0, int bandY1) {
        int w = a.w(), h = a.h();
        int top = Math.max(0, bandY0);
        int bottom = Math.min(h, bandY1);
        int bandH = bottom - top;
        if (bandH < 4) return new double[]{1.0, 1.0};
        double rawSum = 0.0;
        int rawCount = 0;
        for (int y = top; y < bottom; y++) {
            int row = y * w;
            for (int x = 0; x < w; x++) {
                rawSum += Math.abs(a.luma()[row + x] - b.luma()[row + x]) / 255.0;
                rawCount++;
            }
        }
        int x0 = Math.max(0, -dx);
        int x1 = Math.min(w, w - dx);
        int y0 = Math.max(top, top - dy);
        int y1 = Math.min(bottom, bottom - dy);
        if (x1 - x0 < w / 3 || y1 - y0 < bandH / 3) return new double[]{rawSum / Math.max(1, rawCount), 1.0};
        double mcSum = 0.0;
        int mcCount = 0;
        for (int y = y0; y < y1; y++) {
            int rowA = y * w;
            int rowB = (y + dy) * w;
            for (int x = x0; x < x1; x++) {
                mcSum += Math.abs(a.luma()[rowA + x] - b.luma()[rowB + x + dx]) / 255.0;
                mcCount++;
            }
        }
        return new double[]{rawSum / Math.max(1, rawCount), mcSum / Math.max(1, mcCount)};
    }

    private static double projectionError(float[] a, float[] b, int shift) {
        int n = a.length;
        int start = Math.max(0, -shift);
        int end = Math.min(n, n - shift);
        if (end - start < n / 2) return Double.MAX_VALUE;
        double sum = 0.0;
        for (int i = start; i < end; i++) {
            sum += Math.abs(a[i] - b[i + shift]);
        }
        return sum / (end - start);
    }

    private double motionCompensatedWeightedResidual(Fingerprint a, Fingerprint b, int dx, int dy) {
        int w = a.w(), h = a.h();
        int x0 = Math.max(0, -dx);
        int x1 = Math.min(w, w - dx);
        int y0 = Math.max(0, -dy);
        int y1 = Math.min(h, h - dy);
        if (x1 - x0 < w / 3 || y1 - y0 < h / 3) return 1.0;

        double weightedSum = 0.0;
        double weightTotal = 0.0;
        boolean hasEma = cellDiffEma.length == w * h;
        for (int y = y0; y < y1; y++) {
            int rowA = y * w;
            int rowB = (y + dy) * w;
            for (int x = x0; x < x1; x++) {
                int idxA = rowA + x;
                int idxB = rowB + x + dx;
                double d = Math.abs(a.luma()[idxA] - b.luma()[idxB]) / 255.0;
                double wt = (hasEma && cellDiffEma[idxB] > EMA_ANIMATED_THRESHOLD) ? EMA_ANIMATED_WEIGHT : 1.0;
                weightedSum += d * wt;
                weightTotal += wt;
            }
        }
        return weightTotal == 0.0 ? 0.0 : weightedSum / weightTotal;
    }

    static double bhattacharyyaDistance(float[] p, float[] q) {
        if (p == null || q == null || p.length != q.length) return 1.0;
        double bc = 0.0;
        for (int i = 0; i < p.length; i++) {
            double pi = Math.max(0.0, p[i]);
            double qi = Math.max(0.0, q[i]);
            bc += Math.sqrt(pi * qi);
        }
        return Math.sqrt(Math.max(0.0, 1.0 - Math.min(1.0, bc)));
    }

    static long scaleCooldown(long baseMs, boolean lowBudget, int thermalStatus) {
        double ms = Math.max(1000L, baseMs);
        if (lowBudget) ms *= 1.5;
        if (thermalStatus >= 3) ms *= 3.0;
        else if (thermalStatus >= 2) ms *= 2.0;
        return Math.round(ms);
    }

    static float[] copyOf(float[] src) {
        return src == null ? new float[0] : Arrays.copyOf(src, src.length);
    }
}

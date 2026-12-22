package dev.muse.plus;

/**
 * Stabilizes character animation and expression pacing on real devices:
 * - Prevents rapid meaningless expression/gesture churn (e.g. 2x/sec switching from overlapping reflex + presence + decision calls).
 * - Maps FULL-tier render caps to smooth 30-60 FPS intervals while keeping thermal/battery throttling intact.
 * - Filters sprite crossfades so pose/expression/oblique switches blend smoothly while lip-sync and blink stay crisp.
 * Pure Java, deterministic and JVM unit-testable.
 */
final class ExpressionPaceGuard {
    static final long MIN_REFLEX_GAP_MS = 3500L;
    static final long MIN_DECISION_GAP_MS = 2200L;
    static final long MIN_FACE_HOLD_MS = 1800L;
    static final long CROSSFADE_MS = 220L;

    private long lastMotionAt = Long.MIN_VALUE;
    private String lastFace = "";
    private long lastFaceAt = Long.MIN_VALUE;

    /** Whether a pre-semantic screen/scroll reflex may trigger a body clip right now. */
    synchronized boolean allowReflex(long nowMs, boolean urgent) {
        if (urgent) {
            lastMotionAt = nowMs;
            return true;
        }
        if (lastMotionAt != Long.MIN_VALUE && nowMs >= lastMotionAt && nowMs - lastMotionAt < MIN_REFLEX_GAP_MS) {
            return false;
        }
        lastMotionAt = nowMs;
        return true;
    }

    /** Whether a semantic/presence expression may replace the current body clip right now. */
    synchronized boolean allowDecision(long nowMs, boolean urgent) {
        if (urgent) {
            lastMotionAt = nowMs;
            return true;
        }
        if (lastMotionAt != Long.MIN_VALUE && nowMs >= lastMotionAt && nowMs - lastMotionAt < MIN_DECISION_GAP_MS) {
            return false;
        }
        lastMotionAt = nowMs;
        return true;
    }

    /** Records an external urgent motion (e.g. pet, speech, user tap) so ambient reflexes yield afterwards. */
    synchronized void noteMotion(long nowMs) {
        lastMotionAt = nowMs;
    }

    /**
     * Hysteresis for idle/mood facial expression updates so micro-fluctuations never flicker the face twice a second.
     * Immediate states (speaking, sleep, explicit user interaction) bypass the hold window.
     */
    synchronized String stabilizeFace(long nowMs, String desired, boolean immediate) {
        String target = (desired == null || desired.isBlank()) ? "idle" : desired;
        if (lastFace.isEmpty() || target.equals(lastFace)) {
            lastFace = target;
            if (lastFaceAt == Long.MIN_VALUE) lastFaceAt = nowMs;
            return lastFace;
        }
        if (immediate || "sleep".equals(target) || lastFaceAt == Long.MIN_VALUE
                || nowMs < lastFaceAt || nowMs - lastFaceAt >= MIN_FACE_HOLD_MS) {
            lastFace = target;
            lastFaceAt = nowMs;
        }
        return lastFace;
    }

    synchronized void reset() {
        lastMotionAt = Long.MIN_VALUE;
        lastFace = "";
        lastFaceAt = Long.MIN_VALUE;
    }

    /**
     * Smooth render interval in ms. Upgrades FULL-tier caps (38/84/160 ms) to smooth 60/30/20 FPS while preserving
     * thermal/power-saving throttling (MODERATE/SEVERE/conserveBattery).
     */
    static int smoothRenderIntervalMs(int rawCapMs, boolean active, boolean crossfading, boolean saving) {
        if (saving || rawCapMs >= 200) return Math.max(16, rawCapMs);
        if (crossfading) return rawCapMs <= 66 ? 16 : 33;
        if (active) {
            if (rawCapMs <= 40) return 16;
            if (rawCapMs <= 70) return 33;
            return rawCapMs;
        }
        // Idle breathing / subtle gaze: 30 FPS on FULL tier, 20 FPS on deep static so breathing never looks like a flipbook.
        if (rawCapMs <= 90) return 33;
        if (rawCapMs <= 165) return 50;
        return rawCapMs;
    }

    /** Crossfade pose/expression/oblique changes, but keep rapid lip-sync and blink crisp. */
    static boolean shouldCrossfade(String fromKey, String toKey) {
        if (fromKey == null || toKey == null || fromKey.isEmpty() || toKey.isEmpty() || fromKey.equals(toKey)) {
            return false;
        }
        return !isInstantSwapSprite(fromKey) && !isInstantSwapSprite(toKey);
    }

    private static boolean isInstantSwapSprite(String key) {
        return "expressions/talk_small".equals(key)
                || "expressions/talk_large".equals(key)
                || "expressions/blink".equals(key);
    }

    static float smoothstep(float t) {
        float x = Math.max(0f, Math.min(1f, t));
        return x * x * (3f - 2f * x);
    }
}

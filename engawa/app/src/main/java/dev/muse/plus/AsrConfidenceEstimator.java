package dev.muse.plus;

/**
 * Deterministic, evidence-based ASR confidence estimator (Phase 1.4).
 *
 * <p>Replaces hardcoded probability literals (such as {@code 0.72}) with a bounded estimate derived
 * only from observable pipeline signals: Silero VAD probability, RMS dB headroom, utterance length,
 * decode freshness, and optional subtitle corroboration/conflict. When no usable acoustic evidence is
 * available, {@link Level#UNKNOWN} is returned with {@link Double#NaN} rather than fabricating a number.</p>
 */
final class AsrConfidenceEstimator {
    enum Level {
        UNKNOWN,
        LOW,
        MEDIUM,
        HIGH
    }

    record Signals(boolean vadAvailable, double vadProbability, double rmsDb, long durationMs,
                   long deliveryLagMs, boolean subtitleMatched, boolean subtitleConflict,
                   double subtitleSimilarity) {
        static Signals unknown() {
            return new Signals(false, Double.NaN, Double.NaN, 0L, -1L, false, false, Double.NaN);
        }
    }

    record Estimate(double score, Level level, String basis) {
        boolean known() {
            return level != Level.UNKNOWN && Double.isFinite(score);
        }

        /** Safe numeric fallback strictly for legacy APIs that require a double in [0, 1]. */
        double scoreOrZero() {
            return known() ? score : 0.0;
        }
    }

    private AsrConfidenceEstimator() {}

    static Estimate estimate(String text, Signals s) {
        if (text == null || text.isBlank() || s == null) {
            return new Estimate(Double.NaN, Level.UNKNOWN, "empty_or_missing_signals");
        }
        boolean hasVad = s.vadAvailable() && Double.isFinite(s.vadProbability());
        boolean hasDb = Double.isFinite(s.rmsDb()) && s.rmsDb() > -89.5;
        boolean hasSub = s.subtitleMatched() || s.subtitleConflict();
        if (!hasVad && !hasDb && !hasSub) {
            return new Estimate(Double.NaN, Level.UNKNOWN, "no_observable_evidence");
        }

        double weightSum = 0.0;
        double valueSum = 0.0;
        StringBuilder basis = new StringBuilder();

        if (hasVad) {
            double v = clamp01(s.vadProbability());
            valueSum += 0.35 * v;
            weightSum += 0.35;
            basis.append("vad");
        }
        if (hasDb) {
            // Map usable playback RMS dB (-55 dB -> 0.0, -18 dB -> 1.0).
            double dbNorm = clamp01((s.rmsDb() + 55.0) / 37.0);
            valueSum += 0.20 * dbNorm;
            weightSum += 0.20;
            appendTag(basis, "db");
        }
        if (s.durationMs() > 0L) {
            // Very short clips (< 250 ms) are less reliable; >= 900 ms reaches full duration credit.
            double durNorm = clamp01((s.durationMs() - 120.0) / 780.0);
            valueSum += 0.15 * durNorm;
            weightSum += 0.15;
            appendTag(basis, "dur");
        }
        if (s.deliveryLagMs() >= 0L) {
            // Fresh delivery (<= 2 s) gets 1.0; stale delivery (>= 10 s) drops toward 0.25.
            double fresh = s.deliveryLagMs() <= 2_000L ? 1.0
                    : clamp01(1.0 - 0.75 * ((s.deliveryLagMs() - 2_000.0) / 8_000.0));
            valueSum += 0.10 * fresh;
            weightSum += 0.10;
            appendTag(basis, "fresh");
        }
        if (s.subtitleMatched()) {
            double sim = Double.isFinite(s.subtitleSimilarity()) ? clamp01(s.subtitleSimilarity()) : 0.80;
            valueSum += 0.30 * Math.max(0.70, sim);
            weightSum += 0.30;
            appendTag(basis, "sub_match");
        } else if (s.subtitleConflict()) {
            valueSum += 0.30 * 0.15;
            weightSum += 0.30;
            appendTag(basis, "sub_conflict");
        }

        double raw = weightSum > 0.0 ? clamp01(valueSum / weightSum) : Double.NaN;
        if (!Double.isFinite(raw)) {
            return new Estimate(Double.NaN, Level.UNKNOWN, "insufficient_evidence");
        }
        if (s.subtitleConflict()) {
            raw = Math.min(raw, 0.38);
        }
        Level level = raw >= 0.72 ? Level.HIGH : (raw >= 0.45 ? Level.MEDIUM : Level.LOW);
        return new Estimate(raw, level, basis.toString());
    }

    private static void appendTag(StringBuilder sb, String tag) {
        if (sb.length() > 0) sb.append('+');
        sb.append(tag);
    }

    private static double clamp01(double v) {
        if (!Double.isFinite(v)) return 0.0;
        return Math.max(0.0, Math.min(1.0, v));
    }
}

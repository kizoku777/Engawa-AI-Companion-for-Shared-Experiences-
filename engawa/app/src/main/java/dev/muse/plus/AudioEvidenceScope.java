package dev.muse.plus;

/**
 * Scoped holder for the latest recognized playback speech (Phase 1.3).
 *
 * <p>Prevents a transcript from one app, work, or observation session generation from leaking into
 * another app, work, scene, or after observation stop / consent revocation.</p>
 */
final class AudioEvidenceScope {
    record ScopedSpeech(String app, String work, long generation, long startMs, long endMs,
                        String text, String rawText, AsrConfidenceEstimator.Estimate confidence,
                        boolean subtitleAligned, boolean subtitleConflict) {}

    private long generation = 1L;
    private String activeApp = "";
    private String activeWork = "";
    private ScopedSpeech latest;

    synchronized long generation() {
        return generation;
    }

    /** Updates active app/work scope; invalidates cached speech whenever app or work changes. */
    synchronized long bind(String app, String work) {
        String a = normalize(app);
        String w = normalize(work);
        if (!a.equals(activeApp) || !w.equals(activeWork)) {
            activeApp = a;
            activeWork = w;
            latest = null;
            generation++;
        }
        return generation;
    }

    /** Fail-closed invalidation on observation stop, clearAudio(), resetScene(), or consent loss. */
    synchronized void invalidate() {
        latest = null;
        activeApp = "";
        activeWork = "";
        generation++;
    }

    synchronized boolean recordSpeech(String app, String work, long expectedGeneration,
                                      long startMs, long endMs, String text, String rawText,
                                      AsrConfidenceEstimator.Estimate confidence,
                                      boolean subtitleAligned, boolean subtitleConflict) {
        String a = normalize(app);
        String w = normalize(work);
        if (text == null || text.isBlank() || a.isEmpty()) return false;
        if (expectedGeneration > 0L && expectedGeneration != generation) return false;
        if (!activeApp.isEmpty() && !activeApp.equals(a)) return false;
        if (!activeWork.isEmpty() && !activeWork.equals(w)) return false;
        if (activeApp.isEmpty()) activeApp = a;
        if (activeWork.isEmpty()) activeWork = w;
        long safeStart = Math.max(0L, startMs);
        long safeEnd = Math.max(safeStart, endMs);
        latest = new ScopedSpeech(a, w, generation, safeStart, safeEnd, text,
                rawText == null ? text : rawText,
                confidence == null ? AsrConfidenceEstimator.estimate(text, AsrConfidenceEstimator.Signals.unknown()) : confidence,
                subtitleAligned, subtitleConflict);
        return true;
    }

    synchronized ScopedSpeech latestMatching(String app, String work, long nowMs, long maxAgeMs) {
        if (latest == null) return null;
        String a = normalize(app);
        String w = normalize(work);
        if (latest.generation() != generation) return null;
        if (a.isEmpty() || !latest.app().equals(a)) return null;
        if (!latest.work().equals(w)) return null;
        if (maxAgeMs >= 0L && (nowMs < latest.endMs() || nowMs - latest.endMs() > maxAgeMs)) return null;
        return latest;
    }

    synchronized String latestTextMatching(String app, String work, long nowMs, long maxAgeMs) {
        ScopedSpeech s = latestMatching(app, work, nowMs, maxAgeMs);
        return s == null ? "" : s.text();
    }

    private static String normalize(String v) {
        return v == null ? "" : v.strip();
    }
}

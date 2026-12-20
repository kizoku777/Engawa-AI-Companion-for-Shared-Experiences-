package dev.muse.plus;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Phase 16 selective Stage 11 acoustic gate for existing YAMNet hits + ASR/VAD timing.
 *
 * <p>Constraints from research stage11 ANDROID_INTEGRATION_HANDOFF.md: no new model is bundled; weak or
 * unconfirmed audio cues never trigger automatic speech/body reactions (candidate only); if audio is not
 * available every audio contribution is forced to zero and visual state is untouched; short gaps under
 * 0.6 s are not treated as end-of-utterance/barge-in; repeated/refractory hits are suppressed.</p>
 */
final class Stage11AcousticGate {
    static final float HIGH_THRESHOLD = 0.56f;
    static final float LOW_THRESHOLD = 0.28f;
    static final long MIN_EVENT_MS = 160L;
    static final long MERGE_GAP_MS = 400L;
    static final long REFRACTORY_MS = 1_500L;
    static final long ASR_FINAL_GAP_MS = 600L;

    private static final class Track {
        boolean active;
        long startAt, lastAt, peakStart;
        float peak;
        long lastClosedAt = Long.MIN_VALUE / 4;
        long lastAcceptedAt = Long.MIN_VALUE / 4;
    }

    private final Map<String, Track> tracks = new HashMap<>();
    private boolean audioAvailable = true;
    private boolean vadSpeech;
    private long lastSpeechActivityAt = Long.MIN_VALUE / 4;
    private long accepted, suppressedDuplicate, weakOnly, droppedUnavailable;

    /** Explicit audio availability flag; false forces empty output (visual path is never changed). */
    synchronized void audioAvailable(boolean available) {
        this.audioAvailable = available;
        if (!available) {
            tracks.clear();
            vadSpeech = false;
            droppedUnavailable++;
        }
    }

    synchronized void vadFrame(long atMs, boolean speaking) {
        if (!audioAvailable) { vadSpeech = false; return; }
        if (speaking) { vadSpeech = true; lastSpeechActivityAt = Math.max(lastSpeechActivityAt, atMs); }
        else if (vadSpeech && atMs - lastSpeechActivityAt >= 200) vadSpeech = false;
    }

    /** ASR is only opened when audio is available, VAD saw speech and the phrase gap is >= 0.6 s. */
    synchronized boolean asrGateOpen(long nowMs) {
        return audioAvailable && vadSpeech && nowMs - lastSpeechActivityAt >= ASR_FINAL_GAP_MS;
    }

    static boolean asrAllowed(boolean audioAvailable, boolean vadSpeech, long lastSpeechAt, long nowMs) {
        return audioAvailable && vadSpeech && nowMs >= lastSpeechAt && nowMs - lastSpeechAt >= ASR_FINAL_GAP_MS;
    }

    String asrMode(RuntimeBudget.Tier tier) {
        if (tier == null) return "off";
        return switch (tier) {
            case FULL, LIGHT -> "all";
            case MODERATE -> "priority";
            case SEVERE -> "off";
        };
    }

    boolean speechReactionAllowed() { return false; } // Stage 11: audio alone never triggers speech/body
    boolean candidateOnly() { return true; }

    synchronized List<AcousticEvents.Hit> accept(long atMs, List<AcousticEvents.Hit> hits) {
        if (!audioAvailable || hits == null || hits.isEmpty()) return List.of();
        List<AcousticEvents.Hit> out = new ArrayList<>();
        Map<String, AcousticEvents.Hit> best = new LinkedHashMap<>();
        for (AcousticEvents.Hit h : hits) {
            if (h == null || h.category() == null) continue;
            String cat = h.category();
            Track t = tracks.computeIfAbsent(cat, k -> new Track());
            float score = Float.isFinite(h.score()) ? h.score() : 0f;
            long dur = Math.max(MIN_EVENT_MS, h.duration());
            if (!t.active) {
                if (score < HIGH_THRESHOLD || dur < MIN_EVENT_MS) { weakOnly++; continue; }
                if (atMs - t.lastAcceptedAt < REFRACTORY_MS) { suppressedDuplicate++; continue; }
                t.active = true;
                t.startAt = atMs;
                t.lastAt = atMs + dur;
                t.peak = score;
                t.peakStart = atMs;
                t.lastAcceptedAt = atMs;
                accepted++;
                best.merge(cat, new AcousticEvents.Hit(cat, atMs, dur, score), Stage11AcousticGate::stronger);
            } else {
                // A repeated hit inside the refractory period is the same reaction, never a second event.
                if (atMs - t.lastAcceptedAt < REFRACTORY_MS) { suppressedDuplicate++; continue; }
                if (score < LOW_THRESHOLD) continue;
                if (atMs - t.lastAt <= MERGE_GAP_MS) {
                    long mergedDur = Math.max(dur, atMs + dur - t.peakStart);
                    boolean update = score >= t.peak;
                    if (update) t.peak = score;
                    if (update) best.put(cat, new AcousticEvents.Hit(cat, t.peakStart, mergedDur, t.peak));
                    t.lastAt = Math.max(t.lastAt, atMs + dur);
                } else {
                    t.active = false;
                    t.lastClosedAt = t.lastAt;
                    if (atMs - t.lastAcceptedAt >= REFRACTORY_MS && score >= HIGH_THRESHOLD) {
                        t.active = true;
                        t.startAt = atMs;
                        t.lastAt = atMs + dur;
                        t.peak = score;
                        t.peakStart = atMs;
                        t.lastAcceptedAt = atMs;
                        accepted++;
                        best.put(cat, new AcousticEvents.Hit(cat, atMs, dur, score));
                    }
                }
            }
        }
        out.addAll(best.values());
        return out;
    }

    private static AcousticEvents.Hit stronger(AcousticEvents.Hit a, AcousticEvents.Hit b) {
        if (a == null) return b;
        if (b == null) return a;
        if (b.score() != a.score()) return b.score() > a.score() ? b : a;
        return b.duration() > a.duration() ? b : a;
    }

    synchronized void reset() {
        tracks.clear();
        audioAvailable = true;
        vadSpeech = false;
        lastSpeechActivityAt = Long.MIN_VALUE / 4;
        accepted = suppressedDuplicate = weakOnly = droppedUnavailable = 0;
    }

    synchronized String summaryJson() {
        return "{\"accepted\":" + accepted + ",\"suppressedDuplicate\":" + suppressedDuplicate
                + ",\"weakOnly\":" + weakOnly + ",\"droppedUnavailable\":" + droppedUnavailable
                + ",\"audioAvailable\":" + audioAvailable + ",\"speechReactionAllowed\":false}";
    }
}

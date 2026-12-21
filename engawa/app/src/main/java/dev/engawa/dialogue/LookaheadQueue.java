package dev.engawa.dialogue;

import java.util.ArrayList;
import java.util.Iterator;
import java.util.List;

/** Lookahead queue with generationId/worldRevision/expiry staleness cancellation. */
public final class LookaheadQueue {
    public static final class Candidate {
        public final long generationId, worldRevision, expiresAtMs;
        public final String speakerId, text, emotion, priority;
        public final boolean interruptible;
        public Candidate(long generationId, long worldRevision, long expiresAtMs, String speakerId, String text,
                         String emotion, String priority, boolean interruptible) {
            this.generationId = generationId; this.worldRevision = worldRevision; this.expiresAtMs = expiresAtMs;
            this.speakerId = speakerId; this.text = text; this.emotion = emotion == null ? "neutral" : emotion;
            this.priority = priority == null ? "normal" : priority; this.interruptible = interruptible;
        }
    }
    public static final class DiscardReport {
        public int expired, staleRevision, clearedGeneration, interrupted;
        public int total() { return expired + staleRevision + clearedGeneration + interrupted; }
    }
    private final List<Candidate> items = new ArrayList<>();

    public void offer(Candidate c) { if (c != null) items.add(c); }
    public int size() { return items.size(); }
    public List<Candidate> snapshot() { return new ArrayList<>(items); }

    /** Remove expired or stale-revision items; returns surviving items in priority/expiry order. */
    public List<Candidate> poll(long nowMs, long currentWorldRevision) {
        DiscardReport r = new DiscardReport(); return poll(nowMs, currentWorldRevision, r);
    }
    public List<Candidate> poll(long nowMs, long currentWorldRevision, DiscardReport report) {
        Iterator<Candidate> it = items.iterator();
        while (it.hasNext()) {
            Candidate c = it.next();
            if (c.expiresAtMs <= nowMs) { it.remove(); report.expired++; }
            else if (c.worldRevision < currentWorldRevision) { it.remove(); report.staleRevision++; }
        }
        items.sort((a, b) -> {
            int pa = "high".equals(a.priority) ? 1 : 0, pb = "high".equals(b.priority) ? 1 : 0;
            if (pa != pb) return Integer.compare(pb, pa);
            return Long.compare(a.expiresAtMs, b.expiresAtMs);
        });
        return new ArrayList<>(items);
    }
    public int clearGeneration(long generationId, DiscardReport report) {
        int n = 0; Iterator<Candidate> it = items.iterator();
        while (it.hasNext()) { if (it.next().generationId == generationId) { it.remove(); n++; } }
        if (report != null) report.clearedGeneration += n; return n;
    }
    /** User interruption: drop undelivered interruptible low/medium priority lookahead to respond quickly. */
    public int onUserInterrupt(DiscardReport report) {
        int n = 0; Iterator<Candidate> it = items.iterator();
        while (it.hasNext()) { Candidate c = it.next(); if (c.interruptible) { it.remove(); n++; } }
        if (report != null) report.interrupted += n; return n;
    }
    public void clear() { items.clear(); }
}

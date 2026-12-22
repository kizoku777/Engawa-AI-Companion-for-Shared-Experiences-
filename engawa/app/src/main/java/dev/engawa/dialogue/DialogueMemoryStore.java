package dev.engawa.dialogue;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Debug-only shared dialogue memory store with derived-entry deletion/consent propagation.
 * Shared facts/events are separate from per-character opinions/emotions. Deletion removes derived
 * summaries/entries with n-gram overlap, tombstones text hashes, and clears lookahead/relationship refs.
 */
public final class DialogueMemoryStore {
    public static final class Entry {
        public final String id, kind, subject, text, source;
        public final List<String> derivedFrom;
        public boolean deleted;
        Entry(String id, String kind, String subject, String text, String source, List<String> derivedFrom) {
            this.id = id; this.kind = kind; this.subject = subject; this.text = text; this.source = source;
            this.derivedFrom = new ArrayList<>(derivedFrom == null ? List.of() : derivedFrom);
        }
    }
    private final Map<String, Entry> entries = new LinkedHashMap<>();
    private final Map<String, String> tombstones = new LinkedHashMap<>(); // id -> text hash; never raw text
    private final ThreeEdgeRelationship relationship;
    private final LookaheadQueue lookahead;

    public DialogueMemoryStore(ThreeEdgeRelationship relationship, LookaheadQueue lookahead) {
        this.relationship = relationship; this.lookahead = lookahead;
    }
    public boolean addSharedEvent(String id, String text) { return add(id, "shared_event", "shared", text, "observed", null); }
    public boolean addOpinionOrEmotion(String charId, String id, String kind, String text, List<String> derivedFrom) {
        if (!kind.equals("opinion") && !kind.equals("emotion")) throw new IllegalArgumentException("kind");
        return add(id, kind, charId, text, "derived_character", derivedFrom);
    }
    public boolean addSummary(String id, String text, List<String> sourceIds) { return add(id, "summary", "shared", text, "summary", sourceIds); }
    private boolean add(String id, String kind, String subject, String text, String source, List<String> derivedFrom) {
        String h = hash(text);
        if (tombstones.containsKey(id) || tombstones.containsValue(h)) return false;
        entries.put(id, new Entry(id, kind, subject, text, source, derivedFrom)); return true;
    }
    public List<Entry> retrieve(String query) {
        String q = query.toLowerCase();
        List<Entry> out = new ArrayList<>();
        for (Entry e : entries.values()) {
            if (e.deleted || tombstones.containsKey(e.id) || tombstones.containsValue(hash(e.text))) continue;
            if (q.isBlank() || e.text.toLowerCase().contains(q)) out.add(e);
        }
        return out;
    }
    public String promptContext(String query) {
        StringBuilder sb = new StringBuilder();
        for (Entry e : retrieve(query)) sb.append('[').append(e.id).append("] ").append(e.kind).append(": ").append(e.text).append('\n');
        return sb.toString();
    }
    /** A3: Japanese-unsegmented top-k retrieval by char-bigram overlap, reusing the same single memory store. */
    public List<Entry> retrieveTopK(String query, int limit) {
        java.util.Set<String> qg = bigrams(query == null ? "" : query);
        List<Entry> candidates = new ArrayList<>();
        for (Entry e : entries.values()) {
            if (e.deleted || tombstones.containsKey(e.id) || tombstones.containsValue(hash(e.text))) continue;
            candidates.add(e);
        }
        candidates.sort((a, b) -> {
            double sa = overlap(qg, bigrams(a.text)) + ("inside_joke".equals(a.kind) ? 0.25 : 0.0) + ("shared_event".equals(a.kind) ? 0.08 : 0.0);
            double sb = overlap(qg, bigrams(b.text)) + ("inside_joke".equals(b.kind) ? 0.25 : 0.0) + ("shared_event".equals(b.kind) ? 0.08 : 0.0);
            int c = Double.compare(sb, sa); return c != 0 ? c : a.id.compareTo(b.id);
        });
        List<Entry> out = new ArrayList<>();
        for (int i = 0; i < candidates.size() && out.size() < Math.max(1, limit); i++) out.add(candidates.get(i));
        for (String kind : new String[]{"shared_event", "inside_joke"}) {
            boolean has = false; for (Entry e : out) if (kind.equals(e.kind)) { has = true; break; }
            if (!has) { for (Entry e : candidates) if (kind.equals(e.kind)) { if (out.size() >= limit) out.remove(out.size() - 1); out.add(e); break; } }
        }
        return out;
    }
    private static java.util.Set<String> bigrams(String s) {
        String t = s.replaceAll("[\\s\\u3000]+", "");
        java.util.Set<String> g = new java.util.HashSet<>();
        if (t.length() < 2) { if (!t.isEmpty()) g.add(t); return g; }
        for (int i = 0; i < t.length() - 1; i++) g.add(t.substring(i, i + 2));
        return g;
    }
    private static double overlap(java.util.Set<String> a, java.util.Set<String> b) {
        if (a.isEmpty() || b.isEmpty()) return 0.0;
        int inter = 0; for (String x : a) if (b.contains(x)) inter++;
        return (double) inter / (a.size() + b.size() - inter);
    }
    public int deleteMemory(String id) {
        Entry target = entries.get(id); if (target == null) return 0;
        target.deleted = true; tombstones.put(id, hash(target.text));
        int removed = 0; boolean changed = true;
        while (changed) {
            changed = false;
            for (Entry e : entries.values()) {
                if (e.deleted || e.id.equals(id)) continue;
                boolean derived = e.kind.equals("summary") || e.kind.equals("opinion") || e.kind.equals("emotion");
                if (e.derivedFrom.contains(id) || hash(e.text).equals(hash(target.text)) || (derived && sharesNgram(e.text, target.text))) {
                    e.deleted = true; tombstones.put(e.id, hash(e.text)); removed++; changed = true;
                }
            }
        }
        // discard lookahead candidates that mention the deleted text or cite it (no evidence-id field in this minimal queue)
        int discarded = 0; LookaheadQueue.DiscardReport rep = new LookaheadQueue.DiscardReport();
        List<LookaheadQueue.Candidate> survivors = new ArrayList<>();
        for (LookaheadQueue.Candidate c : lookahead.poll(Long.MIN_VALUE, 0)) {
            if (ThreeEdgeRelationship.sharesNgram(c.text, target.text)) discarded++; else survivors.add(c);
        }
        lookahead.clear(); for (LookaheadQueue.Candidate c : survivors) lookahead.offer(c);
        relationship.forgetMatching(target.text);
        rep.total();
        return removed + discarded;
    }
    public int withdrawConsent() {
        int n = 0;
        for (Entry e : entries.values()) if (!e.deleted) { e.deleted = true; tombstones.put(e.id, hash(e.text)); n++; }
        n += lookahead.size(); lookahead.clear(); relationship.reset();
        return n;
    }
    public boolean correctMemory(String id, String replacementId, String newText) {
        Entry old = entries.get(id); if (old == null) return false;
        String oldText = old.text; old.deleted = true; tombstones.put(id, hash(oldText));
        for (Entry e : entries.values()) {
            if (!e.deleted && e.derivedFrom.contains(id)) { e.deleted = true; tombstones.put(e.id, hash(e.text)); }
        }
        // discard stale lookahead referring to old text
        List<LookaheadQueue.Candidate> survivors = new ArrayList<>();
        for (LookaheadQueue.Candidate c : lookahead.snapshot()) if (!ThreeEdgeRelationship.sharesNgram(c.text, oldText)) survivors.add(c);
        lookahead.clear(); for (LookaheadQueue.Candidate c : survivors) lookahead.offer(c);
        return add(replacementId, old.kind, old.subject, newText, "correction", null);
    }
    static boolean sharesNgram(String a, String b) { return ThreeEdgeRelationship.sharesNgram(a, b); }
    static String hash(String text) {
        try {
            byte[] d = MessageDigest.getInstance("SHA-256").digest(text.replaceAll("\\s+", " ").trim().toLowerCase().getBytes(StandardCharsets.UTF_8));
            StringBuilder sb = new StringBuilder(); for (int i = 0; i < 8; i++) sb.append(String.format("%02x", d[i])); return sb.toString();
        } catch (Exception e) { throw new IllegalStateException(e); }
    }
    public int entryCount() { return entries.size(); }
    public boolean containsEntry(String id) { Entry e = entries.get(id); return e != null && !e.deleted; }
}

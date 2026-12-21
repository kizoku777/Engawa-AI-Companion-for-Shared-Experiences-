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

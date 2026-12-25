package dev.engawa.dialogue;

import java.util.List;

/**
 * Debug-only multi-character dialogue prototype controller (default OFF; not wired to default product path).
 * Single owner for one generationId/worldRevision stream, shared memory/relationship state, lookahead queue,
 * semantic-delta replanning and phone/TTS-agnostic speech event output.
 */
public final class MultiCharacterDialogueController {
    private final SpeechOutputAdapter output;
    private final LookaheadQueue lookahead = new LookaheadQueue();
    private final ThreeEdgeRelationship relationship = new ThreeEdgeRelationship();
    private final DialogueMemoryStore memory = new DialogueMemoryStore(relationship, lookahead);
    private final SemanticDeltaReplanner replanner = new SemanticDeltaReplanner();
    private DialogueQualityStudent debugQualityStudent;
    private A3ContinuousDialogueSession a3Session;
    private MultiSpeakerStreamParser parser;
    private long generationId = -1;
    private long worldRevision = 0;
    private long deliveredCount = 0, discardedCount = 0, staleDiscardCount = 0;

    public MultiCharacterDialogueController(SpeechOutputAdapter output) {
        if (output == null) throw new IllegalArgumentException("output");
        this.output = output;
    }
    public LookaheadQueue lookahead() { return lookahead; }
    public ThreeEdgeRelationship relationship() { return relationship; }
    public DialogueMemoryStore memory() { return memory; }
    public long worldRevision() { return worldRevision; }
    public long generationId() { return generationId; }
    public long deliveredCount() { return deliveredCount; }
    public long discardedCount() { return discardedCount; }

    /** Single-flight: only one active generation parser may own the stream. */
    public synchronized MultiSpeakerStreamParser beginGeneration(long newGenerationId) {
        if (parser != null && !parser.isDone()) {
            output.cancelGeneration(generationId);
            discardedCount++;
        }
        generationId = newGenerationId;
        parser = new MultiSpeakerStreamParser(newGenerationId, worldRevision);
        return parser;
    }
    public synchronized List<DialogueEvent> feed(String chunk) {
        if (parser == null) throw new DialogueProtocolException("no active generation");
        List<DialogueEvent> events = parser.feed(chunk);
        for (DialogueEvent e : events) output.present(e);
        return events;
    }
    public synchronized void finishGeneration() {
        if (parser == null) throw new DialogueProtocolException("no active generation");
        parser.finish();
    }
    public synchronized SemanticDeltaReplanner.Decision onWorldDelta(SemanticDeltaReplanner.Delta delta, SemanticDeltaReplanner.Action modelHint) {
        SemanticDeltaReplanner.Decision decision = replanner.decide(delta, modelHint);
        worldRevision++;
        LookaheadQueue.DiscardReport report = new LookaheadQueue.DiscardReport();
        if (decision.action() == SemanticDeltaReplanner.Action.REGENERATE_NOW) {
            int n = lookahead.size();
            if (parser != null && !parser.isDone()) { output.cancelGeneration(generationId); parser = null; }
            lookahead.clear(); discardedCount += n; staleDiscardCount += n;
        } else if (decision.action() == SemanticDeltaReplanner.Action.PARTIAL_DISCARD) {
            List<LookaheadQueue.Candidate> survivors = new java.util.ArrayList<>();
            List<LookaheadQueue.Candidate> cur = lookahead.poll(Long.MIN_VALUE, worldRevision, report);
            int toDrop = Math.max(1, cur.size() / 2);
            for (int i = 0; i < cur.size(); i++) {
                if (i < toDrop) { discardedCount++; staleDiscardCount++; } else survivors.add(cur.get(i));
            }
            lookahead.clear(); for (LookaheadQueue.Candidate c : survivors) lookahead.offer(c);
        }
        return decision;
    }
    public synchronized int onUserInterrupt() {
        LookaheadQueue.DiscardReport r = new LookaheadQueue.DiscardReport();
        int n = lookahead.onUserInterrupt(r);
        if (parser != null && !parser.isDone()) { output.cancelGeneration(generationId); parser = null; }
        discardedCount += n; staleDiscardCount += n;
        return n;
    }
    public synchronized void offerLookahead(LookaheadQueue.Candidate c) { lookahead.offer(c); }
    /** Debug-only opt-in: attach the A2 distilled surface-text quality student (default null = disabled). */
    public synchronized void enableDebugQualityStudent(DialogueQualityStudent student) { this.debugQualityStudent = student; }
    /**
     * Debug-only opt-in A3 stateful multi-character session sharing this controller's single memory,
     * relationship and lookahead state. Default behavior is unchanged until explicitly called.
     */
    public synchronized A3ContinuousDialogueSession a3Session(String personaA, String personaB) {
        if (a3Session == null) a3Session = new A3ContinuousDialogueSession(personaA, personaB, memory, relationship, lookahead, output);
        return a3Session;
    }
    public synchronized A3ContinuousDialogueSession a3SessionOrNull() { return a3Session; }
    /**
     * Offer a multi-line lookahead plan only if the opt-in A2 quality student accepts the whole dialogue.
     * Default behavior (student disabled) is unchanged. Returns true if offered.
     */
    public synchronized boolean offerLookaheadGroupIfQuality(java.util.List<LookaheadQueue.Candidate> candidates, String contextText) {
        if (candidates == null || candidates.isEmpty()) return false;
        if (debugQualityStudent != null) {
            java.util.List<String> speakers = new java.util.ArrayList<>();
            java.util.List<String> texts = new java.util.ArrayList<>();
            for (LookaheadQueue.Candidate c : candidates) { speakers.add(c.speakerId); texts.add(c.text); }
            if (!debugQualityStudent.accepts(speakers, texts, contextText)) { discardedCount += candidates.size(); return false; }
        }
        for (LookaheadQueue.Candidate c : candidates) lookahead.offer(c);
        return true;
    }
    public synchronized DialogueEvent nextDeliverable(long nowMs) {
        List<LookaheadQueue.Candidate> ready = lookahead.poll(nowMs, worldRevision);
        if (ready.isEmpty()) return null;
        LookaheadQueue.Candidate c = ready.get(0);
        lookahead.clear(); for (int i = 1; i < ready.size(); i++) lookahead.offer(ready.get(i));
        deliveredCount++;
        DialogueEvent ev = new DialogueEvent(c.speakerId, c.text, c.emotion, "normal",
                "high".equals(c.priority) ? 2 : 1, c.interruptible, c.generationId, c.worldRevision);
        output.present(ev); return ev;
    }
    public synchronized int deleteMemory(String id) { int n = memory.deleteMemory(id); discardedCount += n; return n; }
    public synchronized int withdrawConsent() { int n = memory.withdrawConsent(); discardedCount += lookahead.size(); return n; }
    public synchronized void resetRelationship() { relationship.reset(); }
    public synchronized void stop() { if (parser != null && !parser.isDone()) { output.cancelGeneration(generationId); parser = null; } lookahead.clear(); output.cancelAll(); }
}

package dev.engawa.dialogue;

import java.util.ArrayList;
import java.util.List;

/** A3 debug-only event with explicit model field presence (no parser-injected emotion/timing defaults). */
public final class A3DialogueEvent {
    public final String speaker, text, kind, emotion, stance;
    public final Integer replyToUserIndex; // null = not to user, -1 = user, >=0 = history/event index
    public final boolean replyToUser;
    public final Integer modelTimingMs;
    public final List<String> memoryIds;
    public final String validityCondition;
    public final boolean emotionPresent, stancePresent, timingPresent, replyToPresent, validityPresent;
    public final long generationId, worldRevision;

    public A3DialogueEvent(String speaker, String text, String kind, String emotion, String stance,
                           Integer replyToUserIndex, boolean replyToUser, Integer modelTimingMs,
                           List<String> memoryIds, String validityCondition,
                           boolean emotionPresent, boolean stancePresent, boolean timingPresent,
                           boolean replyToPresent, boolean validityPresent, long generationId, long worldRevision) {
        this.speaker = speaker; this.text = text == null ? "" : text; this.kind = kind;
        this.emotion = emotion; this.stance = stance; this.replyToUserIndex = replyToUserIndex;
        this.replyToUser = replyToUser; this.modelTimingMs = modelTimingMs;
        this.memoryIds = memoryIds == null ? List.of() : new ArrayList<>(memoryIds);
        this.validityCondition = validityCondition;
        this.emotionPresent = emotionPresent; this.stancePresent = stancePresent; this.timingPresent = timingPresent;
        this.replyToPresent = replyToPresent; this.validityPresent = validityPresent;
        this.generationId = generationId; this.worldRevision = worldRevision;
    }

    public boolean isSilence() { return "SILENCE".equals(speaker) || "silence".equals(kind); }
}

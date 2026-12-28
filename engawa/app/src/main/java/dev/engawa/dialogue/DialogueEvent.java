package dev.engawa.dialogue;

/** Phone/TTS-agnostic speech event contract for multi-character dialogue (debug prototype). */
public record DialogueEvent(String speakerId, String text, String emotion, String deliveryStyle,
                            int priority, boolean interruptible, long generationId, long worldRevision) {
    public DialogueEvent {
        if (speakerId == null || speakerId.isEmpty()) throw new IllegalArgumentException("speakerId");
        if (text == null || text.isEmpty() || text.length() > 160) throw new IllegalArgumentException("text");
        if (emotion == null) emotion = "neutral";
        if (deliveryStyle == null) deliveryStyle = "normal";
        if (priority < 0 || priority > 2) throw new IllegalArgumentException("priority");
        if (generationId < 0 || worldRevision < 0) throw new IllegalArgumentException("generation/revision");
    }
}

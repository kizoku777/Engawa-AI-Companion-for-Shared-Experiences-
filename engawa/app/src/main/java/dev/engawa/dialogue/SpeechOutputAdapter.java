package dev.engawa.dialogue;

/**
 * Future TTS/subtitle/bubble boundary. Implementations may show a bubble now (debug prototype) and
 * later synthesize audio; the dialogue engine only emits speaker-id events and never depends on TTS.
 */
public interface SpeechOutputAdapter {
    void present(DialogueEvent event);
    void cancelGeneration(long generationId);
    void cancelAll();
}

package dev.engawa.dialogue;

/** Fail-closed protocol violation for multi-speaker streams. */
public final class DialogueProtocolException extends RuntimeException {
    public DialogueProtocolException(String message) { super(message); }
}

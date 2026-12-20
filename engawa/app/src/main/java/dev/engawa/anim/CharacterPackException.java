package dev.engawa.anim;

/** Validation/loading failure for a character pack. Caller must fall back to last-good pack or LEGACY. */
public final class CharacterPackException extends Exception {
    public final String code;

    public CharacterPackException(String code, String message) {
        super(message);
        this.code = code;
    }

    public CharacterPackException(String code, String message, Throwable cause) {
        super(message, cause);
        this.code = code;
    }
}

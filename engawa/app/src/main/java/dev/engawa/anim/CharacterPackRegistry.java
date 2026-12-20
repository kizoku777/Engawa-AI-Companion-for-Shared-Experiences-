package dev.engawa.anim;

/**
 * Last-good pack registry: failed pack loads/switches never destroy the previously working pack.
 * Pure Java (no Android types), used by PortableCharacterController and JVM tests.
 */
public final class CharacterPackRegistry {
    private final CharacterPackSource source;
    private final String rootPrefix;
    private CharacterPack current, lastGood;
    private String lastError = "";
    private String lastErrorPackId = "";

    public CharacterPackRegistry(CharacterPackSource source, String rootPrefix) {
        this.source = source;
        this.rootPrefix = rootPrefix == null ? "" : (rootPrefix.endsWith("/") ? rootPrefix : rootPrefix + "/");
    }

    /** Loads (or switches to) a pack. On error, keeps last-good pack and returns false. */
    public synchronized boolean load(String packId) {
        if (packId == null || !packId.matches("[a-z0-9_]+")) {
            lastError = "INVALID_PACK_ID"; lastErrorPackId = String.valueOf(packId); return false;
        }
        try {
            CharacterPackSource scoped = rel -> source.read(rootPrefix + packId + "/" + rel);
            CharacterPack loaded = CharacterPackLoader.load(scoped, packId);
            current = loaded;
            lastGood = loaded;
            lastError = "";
            lastErrorPackId = "";
            return true;
        } catch (CharacterPackException e) {
            lastError = e.code;
            lastErrorPackId = packId;
            if (current == null) current = lastGood; // fall back to last-good (possibly null → caller LEGACY)
            return false;
        } catch (RuntimeException e) {
            lastError = "LOAD_FAILED";
            lastErrorPackId = packId;
            if (current == null) current = lastGood;
            return false;
        }
    }

    /** Loads the first valid pack from a list of candidate ids (eliminates hardcoded default pack literals). */
    public synchronized boolean loadFirstAvailable(java.util.List<String> candidatePackIds) {
        if (candidatePackIds == null) return false;
        for (String id : candidatePackIds) {
            if (id != null && !id.isBlank() && load(id)) return true;
        }
        return false;
    }

    public synchronized CharacterPack current() { return current != null ? current : lastGood; }
    public synchronized CharacterPack lastGood() { return lastGood; }
    public synchronized String lastError() { return lastError; }
    public synchronized String lastErrorPackId() { return lastErrorPackId; }
    public synchronized void clear() { current = null; lastGood = null; lastError = ""; lastErrorPackId = ""; }
}

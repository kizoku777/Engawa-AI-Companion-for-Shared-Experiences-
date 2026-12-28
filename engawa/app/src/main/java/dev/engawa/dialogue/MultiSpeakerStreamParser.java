package dev.engawa.dialogue;

import java.util.ArrayList;
import java.util.List;

/**
 * Incremental parser for {"v":[[speakerInt,"text",actionInt],...]} streamed chunks.
 * A record is emitted only after the complete array element is parsed. Fail-closed on malformed JSON,
 * unknown ids, oversized output, too many records, or trailing data. Never executes model output.
 */
public final class MultiSpeakerStreamParser {
    public static final int MAX_CHARS = 64 * 1024;
    public static final int MAX_RECORDS = 16;
    public static final int MAX_TEXT = 160;
    private static final String[] SPEAKERS = {"A", "B"};
    private static final String[] ACTIONS = {"neutral", "tease", "agree", "surprise", "laugh", "correct", "concern", "backchannel"};

    private final long generationId;
    private final long worldRevision;
    private final StringBuilder buffer = new StringBuilder();
    private final List<DialogueEvent> emitted = new ArrayList<>();
    private int scanPos = 0;
    private boolean done = false;

    public MultiSpeakerStreamParser(long generationId, long worldRevision) {
        if (generationId < 0 || worldRevision < 0) throw new IllegalArgumentException("ids");
        this.generationId = generationId; this.worldRevision = worldRevision;
    }

    public List<DialogueEvent> feed(String chunk) {
        if (done) throw new DialogueProtocolException("parser already closed");
        if (chunk == null) throw new DialogueProtocolException("null chunk");
        if (buffer.length() + chunk.length() > MAX_CHARS) throw new DialogueProtocolException("output exceeds max chars");
        buffer.append(chunk);
        String text = buffer.toString();
        List<DialogueEvent> out = new ArrayList<>();
        String trimmedStart = text.stripLeading();
        if (trimmedStart.length() < 5) return out;
        if (!trimmedStart.startsWith("{\"v\":")) throw new DialogueProtocolException("unexpected protocol prefix");
        // allow optional whitespace around structural chars
        int start = text.indexOf('[');
        if (start < 0) return out;
        if (scanPos < start + 1) scanPos = start + 1;
        int n = text.length();
        while (scanPos < n) {
            while (scanPos < n && Character.isWhitespace(text.charAt(scanPos)) || (scanPos < n && text.charAt(scanPos) == ',')) scanPos++;
            if (scanPos >= n) break;
            char ch = text.charAt(scanPos);
            if (ch == ']') {
                String tail = text.substring(scanPos + 1).strip();
                if (tail.isEmpty()) break;
                if (tail.equals("}")) { done = true; scanPos = scanPos + 2; break; }
                if (tail.startsWith("}") && tail.substring(1).strip().isEmpty()) { done = true; scanPos = n; break; }
                throw new DialogueProtocolException("trailing data after stream");
            }
            if (ch != '[') throw new DialogueProtocolException("record must start with '['");
            int depth = 0; boolean inStr = false; boolean esc = false; int j = scanPos; int end = -1;
            while (j < n) {
                char c = text.charAt(j);
                if (inStr) {
                    if (esc) esc = false; else if (c == '\\') esc = true; else if (c == '"') inStr = false;
                } else {
                    if (c == '"') inStr = true; else if (c == '[') depth++; else if (c == ']') { depth--; if (depth == 0) { end = j; break; } }
                }
                j++;
            }
            if (end < 0) break;
            if (emitted.size() >= MAX_RECORDS) throw new DialogueProtocolException("too many records");
            DialogueEvent ev = decodeRecord(text.substring(scanPos, end + 1));
            emitted.add(ev); out.add(ev); scanPos = end + 1;
        }
        return out;
    }

    private DialogueEvent decodeRecord(String raw) {
        // raw is [speakerInt,"text",actionInt] or [speakerInt,"text"]
        int i = 1; int n = raw.length() - 1;
        while (i < n && Character.isWhitespace(raw.charAt(i))) i++;
        int numStart = i; while (i < n && (raw.charAt(i) == '-' || Character.isDigit(raw.charAt(i)))) i++;
        if (i == numStart) throw new DialogueProtocolException("invalid speaker id");
        int speaker; try { speaker = Integer.parseInt(raw.substring(numStart, i)); } catch (NumberFormatException e) { throw new DialogueProtocolException("invalid speaker id"); }
        if (speaker < 0 || speaker >= SPEAKERS.length) throw new DialogueProtocolException("invalid speaker id");
        while (i < n && Character.isWhitespace(raw.charAt(i))) i++;
        if (i >= n || raw.charAt(i) != ',') throw new DialogueProtocolException("missing text");
        i++;
        while (i < n && Character.isWhitespace(raw.charAt(i))) i++;
        if (i >= n || raw.charAt(i) != '"') throw new DialogueProtocolException("text must be string");
        i++;
        StringBuilder sb = new StringBuilder(); boolean closed = false;
        while (i < n) {
            char c = raw.charAt(i++);
            if (c == '\\') {
                if (i >= n) throw new DialogueProtocolException("dangling escape");
                char e = raw.charAt(i++);
                switch (e) {
                    case '"' -> sb.append('"'); case '\\' -> sb.append('\\'); case '/' -> sb.append('/');
                    case 'n' -> sb.append('\n'); case 'r' -> sb.append('\r'); case 't' -> sb.append('\t');
                    case 'b' -> sb.append('\b'); case 'f' -> sb.append('\f');
                    case 'u' -> {
                        if (i + 4 > n) throw new DialogueProtocolException("bad unicode escape");
                        try { sb.append((char) Integer.parseInt(raw.substring(i, i + 4), 16)); } catch (NumberFormatException ex) { throw new DialogueProtocolException("bad unicode escape"); }
                        i += 4;
                    }
                    default -> throw new DialogueProtocolException("invalid escape");
                }
            } else if (c == '"') { closed = true; break; }
            else if (c < 0x20) throw new DialogueProtocolException("control char in text");
            else sb.append(c);
        }
        if (!closed) throw new DialogueProtocolException("unterminated text");
        String text = sb.toString();
        if (text.isEmpty() || text.length() > MAX_TEXT || text.indexOf('\0') >= 0) throw new DialogueProtocolException("invalid text");
        int action = 0;
        while (i < n && Character.isWhitespace(raw.charAt(i))) i++;
        if (i < n) {
            if (raw.charAt(i) != ',') throw new DialogueProtocolException("invalid record");
            i++;
            while (i < n && Character.isWhitespace(raw.charAt(i))) i++;
            int a0 = i; while (i < n && (raw.charAt(i) == '-' || Character.isDigit(raw.charAt(i)))) i++;
            if (i == a0) throw new DialogueProtocolException("invalid action id");
            try { action = Integer.parseInt(raw.substring(a0, i)); } catch (NumberFormatException e) { throw new DialogueProtocolException("invalid action id"); }
            if (action < 0 || action >= ACTIONS.length) throw new DialogueProtocolException("invalid action id");
            while (i < n && Character.isWhitespace(raw.charAt(i))) i++;
            if (i != n) throw new DialogueProtocolException("invalid record fields");
        }
        // alternative action ordering is not accepted; explicit [speaker,text,action]
        return new DialogueEvent(SPEAKERS[speaker], text, ACTIONS[action], "normal", 1, true, generationId, worldRevision);
    }

    public void finish() {
        if (!done) throw new DialogueProtocolException("incomplete stream");
        String rest = buffer.substring(Math.min(scanPos, buffer.length())).strip();
        if (!rest.isEmpty()) throw new DialogueProtocolException("trailing data");
    }
    public boolean isDone() { return done; }
    public int emittedCount() { return emitted.size(); }
}

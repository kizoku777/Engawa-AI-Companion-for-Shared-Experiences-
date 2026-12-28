package dev.engawa.dialogue;

import java.nio.ByteBuffer;
import java.nio.CharBuffer;
import java.nio.charset.CharsetDecoder;
import java.nio.charset.CodingErrorAction;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import org.json.JSONArray;
import org.json.JSONObject;

/**
 * A3 debug-only incremental streaming parser (UTF-8 byte chunks, JSON {"events":[...]} or NDJSON).
 * Emits only complete, validated events; incomplete/malformed input is buffered or fails closed;
 * cancel() discards undelivered buffered data. No model-emotion/timing defaults are injected.
 */
public final class A3StreamingDialogueParser {
    private final CharsetDecoder decoder = StandardCharsets.UTF_8.newDecoder()
            .onMalformedInput(CodingErrorAction.REPORT).onUnmappableCharacter(CodingErrorAction.REPORT);
    private final StringBuilder buf = new StringBuilder();
    private byte[] pendingBytes = new byte[0];
    private boolean inEvents = false;
    private int pos = 0;
    private boolean ndjson = false;
    private long generationId, worldRevision;
    private boolean cancelled = false, failed = false, finished = false;
    private String error;
    private int emitted = 0;

    public A3StreamingDialogueParser(long generationId, long worldRevision) {
        this.generationId = generationId; this.worldRevision = worldRevision;
    }
    public boolean isCancelled() { return cancelled; }
    public boolean isFailed() { return failed; }
    public String error() { return error; }
    public int emittedCount() { return emitted; }
    public int bufferedChars() { return buf.length(); }

    public void cancel() { cancelled = true; buf.setLength(0); pos = 0; }

    public List<A3DialogueEvent> feed(byte[] chunk) {
        if (cancelled || failed) return List.of();
        List<A3DialogueEvent> out = new ArrayList<>();
        if (chunk == null || chunk.length == 0) return out;
        try {
            byte[] merged = new byte[pendingBytes.length + chunk.length];
            System.arraycopy(pendingBytes, 0, merged, 0, pendingBytes.length);
            System.arraycopy(chunk, 0, merged, pendingBytes.length, chunk.length);
            int validLen = completeUtf8Prefix(merged);
            byte[] complete = java.util.Arrays.copyOf(merged, validLen);
            pendingBytes = java.util.Arrays.copyOfRange(merged, validLen, merged.length);
            if (complete.length > 0) {
                CharBuffer cb = decoder.decode(ByteBuffer.wrap(complete));
                buf.append(cb);
            }
        } catch (Exception e) {
            fail("utf8_error: " + e.getMessage()); throw new DialogueProtocolException(error);
        }
        return parseBuffered(out, false);
    }

    public List<A3DialogueEvent> finish() {
        if (cancelled || failed) return List.of();
        finished = true;
        List<A3DialogueEvent> out = new ArrayList<>();
        if (pendingBytes.length > 0) { fail("utf8_truncated"); throw new DialogueProtocolException(error); }
        parseBuffered(out, true);
        if (failed) throw new DialogueProtocolException(error);
        // buffered incomplete trailing object is not emitted and is reported as truncation
        String rem = buf.substring(Math.min(pos, buf.length())).trim();
        if (!inEvents && !ndjson && !rem.isEmpty() && rem.startsWith("{")) {
            fail("truncated_json"); throw new DialogueProtocolException(error);
        }
        if (inEvents && !rem.startsWith("]")) {
            fail("truncated_event"); throw new DialogueProtocolException(error);
        }
        return out;
    }

    private void fail(String msg) { failed = true; error = msg; }

    private static int completeUtf8Prefix(byte[] b) {
        int i = 0, len = b.length;
        while (i < len) {
            int b0 = b[i] & 0xff, need;
            if (b0 < 0x80) need = 1;
            else if ((b0 & 0xE0) == 0xC0) need = 2;
            else if ((b0 & 0xF0) == 0xE0) need = 3;
            else if ((b0 & 0xF8) == 0xF0) need = 4;
            else return len; // invalid lead: let strict decoder reject all complete bytes
            if (i + need > len) break; // incomplete trailing multibyte sequence: keep pending
            i += need;
        }
        return i;
    }

    private List<A3DialogueEvent> parseBuffered(List<A3DialogueEvent> out, boolean finishing) {
        if (buf.length() == 0) return out;
        String s = buf.toString();
        if (!ndjson && !inEvents && s.stripLeading().startsWith("{\"speaker\"")) ndjson = true;
        if (ndjson) {
            int nl;
            while ((nl = buf.indexOf("\n")) >= 0) {
                String line = buf.substring(0, nl).trim(); buf.delete(0, nl + 1);
                if (line.isEmpty()) continue;
                if (line.startsWith("```")) continue;
                try {
                    JSONObject obj = new JSONObject(line);
                    emitObject(obj, out);
                } catch (Exception e) {
                    fail("invalid_ndjson: " + e.getMessage()); throw new DialogueProtocolException(error);
                }
            }
            if (finishing && buf.length() > 0) {
                String line = buf.toString().trim(); buf.setLength(0);
                if (!line.isEmpty() && !line.startsWith("```")) {
                    try { emitObject(new JSONObject(line), out); }
                    catch (Exception e) { fail("invalid_ndjson_tail: " + e.getMessage()); throw new DialogueProtocolException(error); }
                }
            }
            return out;
        }
        if (!inEvents) {
            int idx = buf.indexOf("\"events\"");
            if (idx < 0) return out;
            int br = buf.indexOf("[", idx);
            if (br < 0) return out;
            inEvents = true; pos = br + 1;
        }
        while (true) {
            while (pos < buf.length() && " \t\r\n,".indexOf(buf.charAt(pos)) >= 0) pos++;
            if (pos >= buf.length()) break;
            char c = buf.charAt(pos);
            if (c == ']') break;
            if (c != '{') { fail("unexpected_char_at_" + pos); throw new DialogueProtocolException(error); }
            int end = scanObject(buf, pos);
            if (end < 0) break; // incomplete event: wait for more bytes, never emit partial
            String frag = buf.substring(pos, end);
            try {
                JSONObject obj = new JSONObject(frag);
                emitObject(obj, out);
            } catch (Exception e) {
                fail("invalid_event_json: " + e.getMessage()); throw new DialogueProtocolException(error);
            }
            pos = end;
        }
        // compact consumed prefix occasionally
        if (pos > 8192) { buf.delete(0, pos); pos = 0; }
        return out;
    }

    private static int scanObject(CharSequence s, int start) {
        int depth = 0; boolean inStr = false, esc = false;
        for (int i = start; i < s.length(); i++) {
            char c = s.charAt(i);
            if (inStr) {
                if (esc) esc = false; else if (c == '\\') esc = true; else if (c == '"') inStr = false;
                continue;
            }
            if (c == '"') inStr = true;
            else if (c == '{') depth++;
            else if (c == '}') { depth--; if (depth == 0) return i + 1; }
        }
        return -1;
    }

    private void emitObject(JSONObject o, List<A3DialogueEvent> out) {
        String speaker = o.optString("speaker", "").trim().toUpperCase();
        String kind = o.has("kind") && !o.isNull("kind") ? o.optString("kind") : null;
        String text = o.has("text") && !o.isNull("text") ? o.optString("text").trim() : "";
        if ("SILENCE".equals(speaker) || "silence".equals(kind)) {
            if (!"SILENCE".equals(speaker)) speaker = "SILENCE";
            out.add(new A3DialogueEvent("SILENCE", "", "silence", optField(o, "emotion", true), optField(o, "stance", true),
                    null, false, optInt(o, "timing_ms"), memoryIds(o), optField(o, "validity_condition", true),
                    o.has("emotion") && !o.isNull("emotion"), o.has("stance") && !o.isNull("stance"),
                    o.has("timing_ms") && !o.isNull("timing_ms"), false, o.has("validity_condition") && !o.isNull("validity_condition"),
                    generationId, worldRevision));
            emitted++; return;
        }
        if (!("A".equals(speaker) || "B".equals(speaker)) || text.isEmpty()) return;
        if (text.startsWith("<") && text.endsWith(">")) return;
        if (text.contains("JSON") || "え、今の見た？".equals(text) || "見た見た、すごいな。".equals(text)) return;
        if (text.length() > 160) text = text.substring(0, 160);
        boolean replyPresent = o.has("reply_to") && !o.isNull("reply_to");
        boolean replyUser = false; Integer replyIdx = null;
        if (replyPresent) {
            Object rv = o.opt("reply_to");
            if (rv instanceof String && "user".equalsIgnoreCase(((String) rv).trim())) replyUser = true;
            else if (rv instanceof Number) replyIdx = ((Number) rv).intValue();
            else if (rv instanceof String) { try { replyIdx = Integer.parseInt(((String) rv).trim()); } catch (Exception ignored) {} }
        }
        out.add(new A3DialogueEvent(speaker, text, kind, optField(o, "emotion", true), optField(o, "stance", true),
                replyIdx, replyUser, optInt(o, "timing_ms"), memoryIds(o), optField(o, "validity_condition", true),
                o.has("emotion") && !o.isNull("emotion"), o.has("stance") && !o.isNull("stance"),
                o.has("timing_ms") && !o.isNull("timing_ms"), replyPresent, o.has("validity_condition") && !o.isNull("validity_condition"),
                generationId, worldRevision));
        emitted++;
    }

    private static String optField(JSONObject o, String key, boolean nullIfMissing) {
        return o.has(key) && !o.isNull(key) ? o.optString(key) : null;
    }
    private static Integer optInt(JSONObject o, String key) {
        if (!o.has(key) || o.isNull(key)) return null;
        try { int v = (int) Math.round(o.optDouble(key)); return Math.max(100, Math.min(3000, v)); } catch (Exception e) { return null; }
    }
    private static List<String> memoryIds(JSONObject o) {
        List<String> ids = new ArrayList<>();
        if (o.has("memory_ids") && o.optJSONArray("memory_ids") != null) {
            JSONArray arr = o.optJSONArray("memory_ids");
            for (int i = 0; i < arr.length() && ids.size() < 6; i++) { Object v = arr.opt(i); if (v != null) ids.add(String.valueOf(v)); }
        }
        return ids;
    }
}

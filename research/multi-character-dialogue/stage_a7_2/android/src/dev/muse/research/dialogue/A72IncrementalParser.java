package dev.muse.research.dialogue;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Set;

/**
 * Incremental streaming parser: emits only complete utterances; partial text is
 * buffered, never displayed. Supports pipe, quote, stream_end and ndjson.
 */
public final class A72IncrementalParser {
    private final String fmt; private final String mode;
    private final Set<String> allowed;
    private String buf = ""; public final List<A7DialogueParser.DialogueLine> lines = new ArrayList<>();
    public String error = null; public boolean done = false; public boolean endRequired = false;
    public A72IncrementalParser(String fmt, String mode) {
        this.fmt = fmt; this.mode = mode;
        this.allowed = "single".equals(mode) ? Set.of("A") : Set.of("A","B");
        this.endRequired = "stream_end".equals(fmt);
    }
    private A7DialogueParser.DialogueLine acceptLine(String ln, List<A7DialogueParser.DialogueLine> out) {
        if ("stream_end".equals(fmt) && ln.equals("END")) { done = true; return null; }
        String sp = null, tx = null;
        if ("pipe".equals(fmt) || "stream_end".equals(fmt)) {
            int p = ln.indexOf('|'); if (p < 0) { error = "pipe_line_format"; return null; }
            sp = ln.substring(0, p).trim(); tx = ln.substring(p+1).trim();
        } else if ("quote".equals(fmt)) {
            int a = ln.indexOf('「'); if (a < 0 || !ln.endsWith("」")) { error = "quote_line_format"; return null; }
            sp = ln.substring(0, a).trim(); tx = ln.substring(a+1, ln.length()-1).trim();
        } else if ("ndjson".equals(fmt)) {
            try {
                Object o = MiniJson.parse(ln);
                if (!(o instanceof Map)) { error = "ndjson_item_schema_mismatch"; return null; }
                Map<?,?> im = (Map<?,?>) o;
                if (!im.keySet().equals(Set.of("s","t")) || !(im.get("s") instanceof String) || !(im.get("t") instanceof String)) { error = "ndjson_item_schema_mismatch"; return null; }
                sp = (String) im.get("s"); tx = (String) im.get("t");
            } catch (Exception e) { error = "ndjson_parse"; return null; }
        } else { error = "not_incremental_format"; return null; }
        sp = A7DialogueParser.pyStrip(sp); tx = A7DialogueParser.pyStrip(tx);
        if (!allowed.contains(sp)) { error = "invalid_speaker:" + sp; return null; }
        if (tx.isEmpty() || tx.length() > 60) { error = "text_length"; return null; }
        if (lines.size() >= 4) { error = "too_many_lines"; return null; }
        A7DialogueParser.DialogueLine dl = new A7DialogueParser.DialogueLine(sp, tx);
        lines.add(dl); out.add(dl);
        return dl;
    }
    public List<A7DialogueParser.DialogueLine> feed(String chunk) {
        List<A7DialogueParser.DialogueLine> out = new ArrayList<>();
        buf += (chunk == null ? "" : chunk);
        while (true) {
            int nl = buf.indexOf('\n');
            if (nl < 0) break;
            String ln = buf.substring(0, nl).trim(); buf = buf.substring(nl + 1);
            if (ln.isEmpty()) continue;
            acceptLine(ln, out);
            if (done) break;
        }
        return out;
    }
    /** Flush final line arriving without trailing newline at end-of-stream. */
    public List<A7DialogueParser.DialogueLine> flush() {
        List<A7DialogueParser.DialogueLine> out = new ArrayList<>();
        if (done) { buf = ""; return out; }
        String remainder = buf.trim(); buf = "";
        if (remainder.isEmpty()) {
            if (endRequired) error = "missing_END_marker";
            return out;
        }
        if ("stream_end".equals(fmt) && remainder.equals("END")) { done = true; return out; }
        acceptLine(remainder, out);
        if (done) return out;
        if (endRequired) error = "missing_END_marker";
        return out;
    }
}

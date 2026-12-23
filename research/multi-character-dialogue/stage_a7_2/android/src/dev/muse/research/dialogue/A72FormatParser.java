package dev.muse.research.dialogue;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Set;

/** A7.2 format parsers: json_full (A7 strict), json_compact, ndjson, pipe, quote, stream_end. */
public final class A72FormatParser {
    public static final class Result {
        public final boolean strictParse; public final String error;
        public final List<A7DialogueParser.DialogueLine> lines;
        Result(boolean ok, String error, List<A7DialogueParser.DialogueLine> lines) {
            this.strictParse = ok; this.error = error; this.lines = lines;
        }
    }
    private A72FormatParser() {}
    public static Result parseOutput(String text, String mode, String fmt) {
        String raw = text == null ? "" : A7DialogueParser.pyStrip(text);
        if (raw.isEmpty()) return new Result(false, "empty_output", new ArrayList<>());
        if ("json_full".equals(fmt)) {
            A7DialogueParser.Result r = A7DialogueParser.parseOutput(raw, mode);
            return new Result(r.strictParse, r.error, r.lines);
        }
        try {
            if ("json_compact".equals(fmt)) {
                Object o = MiniJson.parse(raw);
                if (!(o instanceof Map)) return new Result(false, "not_object", new ArrayList<>());
                Map<?,?> m = (Map<?,?>) o;
                if (!m.keySet().equals(Set.of("l"))) return new Result(false, "compact_schema_mismatch", new ArrayList<>());
                Object l = m.get("l");
                if (!(l instanceof List)) return new Result(false, "compact_lines_not_list", new ArrayList<>());
                List<String[]> pairs = new ArrayList<>();
                for (Object it : (List<?>) l) {
                    if (!(it instanceof Map)) return new Result(false, "compact_item_not_object", new ArrayList<>());
                    Map<?,?> im = (Map<?,?>) it;
                    if (!im.keySet().equals(Set.of("s","t"))) return new Result(false, "compact_item_schema_mismatch", new ArrayList<>());
                    Object sp = im.get("s"), tx = im.get("t");
                    if (!(sp instanceof String) || !(tx instanceof String)) return new Result(false, "compact_type_mismatch", new ArrayList<>());
                    pairs.add(new String[]{(String) sp, (String) tx});
                }
                return valid(pairs, mode);
            }
            List<String> lines = new ArrayList<>();
            for (String ln : raw.split("\\r?\\n")) if (!ln.trim().isEmpty()) lines.add(ln);
            if (lines.isEmpty()) return new Result(false, "empty_output", new ArrayList<>());
            if ("ndjson".equals(fmt)) {
                List<String[]> pairs = new ArrayList<>();
                for (String ln : lines) {
                    Object o = MiniJson.parse(ln.trim());
                    if (!(o instanceof Map)) return new Result(false, "ndjson_item_schema_mismatch", new ArrayList<>());
                    Map<?,?> im = (Map<?,?>) o;
                    if (!im.keySet().equals(Set.of("s","t"))) return new Result(false, "ndjson_item_schema_mismatch", new ArrayList<>());
                    Object sp = im.get("s"), tx = im.get("t");
                    if (!(sp instanceof String) || !(tx instanceof String)) return new Result(false, "ndjson_item_type_mismatch", new ArrayList<>());
                    pairs.add(new String[]{(String) sp, (String) tx});
                }
                return valid(pairs, mode);
            }
            if ("stream_end".equals(fmt)) {
                if (!lines.get(lines.size()-1).trim().equals("END")) return new Result(false, "missing_END_marker", new ArrayList<>());
                lines = lines.subList(0, lines.size()-1);
                if (lines.isEmpty()) return valid(new ArrayList<>(), mode);
            }
            List<String[]> pairs = new ArrayList<>();
            for (String ln : lines) {
                if ("pipe".equals(fmt) || "stream_end".equals(fmt)) {
                    int p = ln.indexOf('|');
                    if (p < 0) return new Result(false, "pipe_line_format", new ArrayList<>());
                    pairs.add(new String[]{ln.substring(0, p).trim(), ln.substring(p+1).trim()});
                } else if ("quote".equals(fmt)) {
                    int a = ln.indexOf('「');
                    if (a < 0 || !ln.endsWith("」")) return new Result(false, "quote_line_format", new ArrayList<>());
                    pairs.add(new String[]{ln.substring(0, a).trim(), ln.substring(a+1, ln.length()-1).trim()});
                } else {
                    return new Result(false, "unknown_format", new ArrayList<>());
                }
            }
            return valid(pairs, mode);
        } catch (Exception e) {
            return new Result(false, "parse_error:" + e.getClass().getSimpleName(), new ArrayList<>());
        }
    }
    private static Result valid(List<String[]> pairs, String mode) {
        if (pairs.size() > 4) return new Result(false, "too_many_lines:" + pairs.size(), new ArrayList<>());
        Set<String> allowed = "single".equals(mode) ? Set.of("A") : Set.of("A","B");
        List<A7DialogueParser.DialogueLine> out = new ArrayList<>();
        for (int i = 0; i < pairs.size(); i++) {
            String sp = A7DialogueParser.pyStrip(pairs.get(i)[0]);
            String tx = A7DialogueParser.pyStrip(pairs.get(i)[1]);
            if (!allowed.contains(sp)) return new Result(false, "line_" + i + "_invalid_speaker:" + sp, new ArrayList<>());
            if (tx.isEmpty()) return new Result(false, "line_" + i + "_empty_text", new ArrayList<>());
            if (tx.length() > 60) return new Result(false, "line_" + i + "_text_too_long:" + tx.length(), new ArrayList<>());
            out.add(new A7DialogueParser.DialogueLine(sp, tx));
        }
        return new Result(true, null, out);
    }
}

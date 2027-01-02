package dev.engawa.dialogue;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

/**
 * Stage A7 Android integration candidate: pure-Java strict parser for the DeepSeek
 * dialogue output schema {"lines":[{"speaker":"A"|"B","text":"..."}]}.
 *
 * Research artifact only (no product wiring). Mirrors prompts_a7.parse_output:
 * fail-closed, no code-fence stripping, no repair, max 4 lines, speaker A only in
 * single mode, exact keys, trimmed non-empty text <= 60 chars, sentence punctuation
 * left to caller/expression layer.
 */
public final class A7DialogueParser {
    public static final class DialogueLine {
        public final String speaker;
        public final String text;
        public DialogueLine(String speaker, String text) { this.speaker = speaker; this.text = text; }
        @Override public String toString() { return speaker + ": " + text; }
    }

    public static final class Result {
        public final boolean strictParse;
        public final String error;
        public final List<DialogueLine> lines;
        public final boolean codeFencePresent;
        Result(boolean ok, String error, List<DialogueLine> lines, boolean fence) {
            this.strictParse = ok; this.error = error; this.lines = lines; this.codeFencePresent = fence;
        }
    }

    private A7DialogueParser() {}

    public static Result parseOutput(String text, String mode) {
        String raw = text == null ? "" : pyStrip(text);
        boolean fence = raw.contains("```");
        if (raw.isEmpty()) return new Result(false, "empty_output", new ArrayList<>(), fence);
        Object root;
        try {
            root = parseJson(raw);
        } catch (Exception e) {
            return new Result(false, "json_error:" + e.getMessage(), new ArrayList<>(), fence);
        }
        if (!(root instanceof Map)) return new Result(false, "not_object", new ArrayList<>(), fence);
        @SuppressWarnings("unchecked") Map<String, Object> obj = (Map<String, Object>) root;
        if (!obj.keySet().equals(Set.of("lines"))) {
            return new Result(false, "top_keys_mismatch:" + obj.keySet(), new ArrayList<>(), fence);
        }
        Object linesObj = obj.get("lines");
        if (!(linesObj instanceof List)) return new Result(false, "lines_not_list", new ArrayList<>(), fence);
        @SuppressWarnings("unchecked") List<Object> lines = (List<Object>) linesObj;
        if (lines.size() > 4) return new Result(false, "too_many_lines:" + lines.size(), new ArrayList<>(), fence);
        Set<String> allowed = new LinkedHashSet<>();
        allowed.add("A");
        if (!"single".equals(mode)) allowed.add("B");
        List<DialogueLine> parsed = new ArrayList<>();
        for (int i = 0; i < lines.size(); i++) {
            Object item = lines.get(i);
            if (!(item instanceof Map)) return new Result(false, "line_" + i + "_not_object", new ArrayList<>(), fence);
            @SuppressWarnings("unchecked") Map<String, Object> lm = (Map<String, Object>) item;
            if (!lm.keySet().equals(Set.of("speaker", "text"))) {
                return new Result(false, "line_" + i + "_keys_mismatch:" + lm.keySet(), new ArrayList<>(), fence);
            }
            Object spObj = lm.get("speaker"); Object txObj = lm.get("text");
            if (!(spObj instanceof String)) return new Result(false, "line_" + i + "_invalid_speaker:" + spObj, new ArrayList<>(), fence);
            String sp = pyStrip((String) spObj);
            if (!sp.isEmpty()) sp = pyStrip(sp);
            if (!allowed.contains(sp)) return new Result(false, "line_" + i + "_invalid_speaker:" + spObj, new ArrayList<>(), fence);
            if (!(txObj instanceof String)) return new Result(false, "line_" + i + "_empty_text", new ArrayList<>(), fence);
            String tx = pyStrip((String) txObj);
            if (tx.isEmpty()) return new Result(false, "line_" + i + "_empty_text", new ArrayList<>(), fence);
            if (tx.length() > 60) return new Result(false, "line_" + i + "_text_too_long:" + tx.length(), new ArrayList<>(), fence);
            parsed.add(new DialogueLine(sp, tx));
        }
        return new Result(true, null, parsed, fence);
    }

    /** Python str.strip() equivalent for Unicode spaces (includes U+3000). */
    public static String pyStrip(String s) {
        int a = 0, b = s.length();
        while (a < b && isPySpace(s.charAt(a))) a++;
        while (b > a && isPySpace(s.charAt(b - 1))) b--;
        return s.substring(a, b);
    }
    private static boolean isPySpace(char c) {
        return Character.isWhitespace(c) || Character.isSpaceChar(c) || c == '\u0085' || c == '\ufeff';
    }

    static Object parseJson(String raw) {
        Parser parser = new Parser(raw);
        Object root = parser.parseValue();
        parser.skipWs();
        if (!parser.eof()) throw new IllegalArgumentException("trailing_data");
        return root;
    }

    private static final class Parser {
        final String s; int i = 0;
        Parser(String s) { this.s = s; }
        boolean eof() { return i >= s.length(); }
        void skipWs() { while (i < s.length() && (s.charAt(i) == ' ' || s.charAt(i) == '\t' || s.charAt(i) == '\n' || s.charAt(i) == '\r')) i++; }
        int depth;
        Object parseValue() {
            if (++depth > 16) throw new IllegalArgumentException("nesting_limit");
            Object value = readValue();
            depth--;
            return value;
        }
        Object readValue() {
            skipWs();
            if (eof()) throw new RuntimeException("unexpected_eof");
            char c = s.charAt(i);
            if (c == '{') return parseObject();
            if (c == '[') return parseArray();
            if (c == '"') return parseString();
            if (c == 't') { expect("true"); return Boolean.TRUE; }
            if (c == 'f') { expect("false"); return Boolean.FALSE; }
            if (c == 'n') { expect("null"); return null; }
            if (c == '-' || (c >= '0' && c <= '9')) return parseNumber();
            throw new RuntimeException("unexpected_char");
        }
        void expect(String lit) {
            if (!s.startsWith(lit, i)) throw new RuntimeException("invalid_literal");
            i += lit.length();
        }
        Map<String, Object> parseObject() {
            Map<String, Object> m = new LinkedHashMap<>();
            i++; skipWs();
            if (!eof() && s.charAt(i) == '}') { i++; return m; }
            while (true) {
                skipWs();
                if (eof() || s.charAt(i) != '"') throw new RuntimeException("object_key_expected");
                String k = parseString(); skipWs();
                if (eof() || s.charAt(i) != ':') throw new RuntimeException("colon_expected");
                if (m.containsKey(k)) throw new IllegalArgumentException("duplicate_key");
                i++; Object v = parseValue(); m.put(k, v); skipWs();
                if (eof()) throw new RuntimeException("unterminated_object");
                char c = s.charAt(i++);
                if (c == '}') return m;
                if (c != ',') throw new RuntimeException("comma_expected");
            }
        }
        List<Object> parseArray() {
            List<Object> a = new ArrayList<>();
            i++; skipWs();
            if (!eof() && s.charAt(i) == ']') { i++; return a; }
            while (true) {
                a.add(parseValue()); skipWs();
                if (eof()) throw new RuntimeException("unterminated_array");
                char c = s.charAt(i++);
                if (c == ']') return a;
                if (c != ',') throw new RuntimeException("comma_expected");
            }
        }
        String parseString() {
            if (s.charAt(i) != '"') throw new RuntimeException("string_expected");
            i++; StringBuilder sb = new StringBuilder();
            while (i < s.length()) {
                char c = s.charAt(i++);
                if (c == '"') return sb.toString();
                if (c < 0x20) throw new RuntimeException("control_char");
                if (c != '\\') { sb.append(c); continue; }
                if (i >= s.length()) throw new RuntimeException("unterminated_escape");
                char e = s.charAt(i++);
                switch (e) {
                    case '"': sb.append('"'); break;
                    case '\\': sb.append('\\'); break;
                    case '/': sb.append('/'); break;
                    case 'b': sb.append('\b'); break;
                    case 'f': sb.append('\f'); break;
                    case 'n': sb.append('\n'); break;
                    case 'r': sb.append('\r'); break;
                    case 't': sb.append('\t'); break;
                    case 'u':
                        if (i + 4 > s.length()) throw new RuntimeException("bad_unicode_escape");
                        String hex = s.substring(i, i + 4);
                        try { sb.append((char) Integer.parseInt(hex, 16)); } catch (Exception ex) { throw new RuntimeException("bad_unicode_escape"); }
                        i += 4; break;
                    default: throw new RuntimeException("bad_escape");
                }
            }
            throw new RuntimeException("unterminated_string");
        }
        Object parseNumber() {
            int st = i;
            if (s.charAt(i) == '-') i++;
            while (i < s.length() && Character.isDigit(s.charAt(i))) i++;
            boolean frac = false;
            if (i < s.length() && s.charAt(i) == '.') { frac = true; i++; while (i < s.length() && Character.isDigit(s.charAt(i))) i++; }
            if (i < s.length() && (s.charAt(i) == 'e' || s.charAt(i) == 'E')) {
                frac = true; i++;
                if (i < s.length() && (s.charAt(i) == '+' || s.charAt(i) == '-')) i++;
                while (i < s.length() && Character.isDigit(s.charAt(i))) i++;
            }
            String num = s.substring(st, i);
            if (!num.matches("-?(0|[1-9][0-9]*)(\\.[0-9]+)?([eE][+-]?[0-9]+)?"))
                throw new IllegalArgumentException("bad_number");
            try { return new java.math.BigDecimal(num); } catch (Exception ex) { throw new RuntimeException("bad_number"); }
        }
    }
}

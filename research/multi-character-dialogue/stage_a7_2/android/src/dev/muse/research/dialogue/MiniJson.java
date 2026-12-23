package dev.muse.research.dialogue;

import java.math.BigDecimal;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** Minimal strict JSON parser used by the A7.2 Android candidate format parsers. */
final class MiniJson {
    private final String s; private int i = 0;
    private MiniJson(String s) { this.s = s; }
    static Object parse(String text) {
        MiniJson p = new MiniJson(text);
        Object v = p.value();
        p.ws();
        if (!p.eof()) throw new RuntimeException("trailing_data");
        return v;
    }
    private boolean eof() { return i >= s.length(); }
    private void ws() { while (i < s.length()) { char c = s.charAt(i); if (c==' '||c=='\t'||c=='\n'||c=='\r') i++; else break; } }
    private Object value() {
        ws();
        if (eof()) throw new RuntimeException("unexpected_eof");
        char c = s.charAt(i);
        if (c=='{') return object();
        if (c=='[') return array();
        if (c=='"') return string();
        if (c=='t') { lit("true"); return Boolean.TRUE; }
        if (c=='f') { lit("false"); return Boolean.FALSE; }
        if (c=='n') { lit("null"); return null; }
        if (c=='-' || (c>='0' && c<='9')) return number();
        throw new RuntimeException("unexpected_char");
    }
    private void lit(String w) { if (!s.startsWith(w, i)) throw new RuntimeException("invalid_literal"); i += w.length(); }
    private Map<String,Object> object() {
        Map<String,Object> m = new LinkedHashMap<>();
        i++; ws();
        if (!eof() && s.charAt(i)=='}') { i++; return m; }
        while (true) {
            ws();
            if (eof() || s.charAt(i)!='"') throw new RuntimeException("object_key_expected");
            String k = string(); ws();
            if (eof() || s.charAt(i)!=':') throw new RuntimeException("colon_expected");
            i++; Object v = value(); m.put(k, v); ws();
            if (eof()) throw new RuntimeException("unterminated_object");
            char c = s.charAt(i++);
            if (c=='}') return m;
            if (c!=',') throw new RuntimeException("comma_expected");
        }
    }
    private List<Object> array() {
        List<Object> a = new ArrayList<>();
        i++; ws();
        if (!eof() && s.charAt(i)==']') { i++; return a; }
        while (true) {
            a.add(value()); ws();
            if (eof()) throw new RuntimeException("unterminated_array");
            char c = s.charAt(i++);
            if (c==']') return a;
            if (c!=',') throw new RuntimeException("comma_expected");
        }
    }
    private String string() {
        if (s.charAt(i)!='"') throw new RuntimeException("string_expected");
        i++; StringBuilder sb = new StringBuilder();
        while (i < s.length()) {
            char c = s.charAt(i++);
            if (c=='"') return sb.toString();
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
                    try { sb.append((char) Integer.parseInt(s.substring(i, i+4), 16)); } catch (Exception ex) { throw new RuntimeException("bad_unicode_escape"); }
                    i += 4; break;
                default: throw new RuntimeException("bad_escape");
            }
        }
        throw new RuntimeException("unterminated_string");
    }
    private Object number() {
        int st = i;
        if (s.charAt(i)=='-') i++;
        while (i < s.length() && Character.isDigit(s.charAt(i))) i++;
        if (i < s.length() && s.charAt(i)=='.') { i++; while (i < s.length() && Character.isDigit(s.charAt(i))) i++; }
        if (i < s.length() && (s.charAt(i)=='e'||s.charAt(i)=='E')) {
            i++; if (i < s.length() && (s.charAt(i)=='+'||s.charAt(i)=='-')) i++;
            while (i < s.length() && Character.isDigit(s.charAt(i))) i++;
        }
        String num = s.substring(st, i);
        if (num.equals("-") || num.isEmpty()) throw new RuntimeException("bad_number");
        try { return new BigDecimal(num); } catch (Exception ex) { throw new RuntimeException("bad_number"); }
    }
}

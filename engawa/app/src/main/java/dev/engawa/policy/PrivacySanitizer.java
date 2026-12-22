package dev.engawa.policy;

import java.text.Normalizer;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.Locale;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import java.util.regex.Pattern;

/**
 * Central on-device privacy filter / redactor shared by Rules.confidential, Store, prompts, diary,
 * diagnostics and DeepSeekContextBridge.
 *
 * <p>Detection runs on an NFKC-normalized copy so full-width digits, letters, separators and full-width
 * {@code @} are treated like their ASCII forms. Matches are mapped back to original UTF-16 offsets, so
 * redaction does not restyle unrelated full-width text. The filter is intentionally conservative about
 * ordinary numbers: plain 4-8 digit values (years, game scores, maths/physics numbers) are left alone;
 * OTPs are flagged with an auth/verification keyword, or as a bare 6-8 digit line (valid YYYYMMDD dates
 * are exempt). Card-shaped PANs require a known network prefix and either a valid Luhn checksum or
 * explicit grouping separators. Only ids, hashes and redaction markers are exposed to callers; matched
 * secret text is never logged or retained by this class.</p>
 */
public final class PrivacySanitizer {
    public enum Kind {
        PRIVATE_KEY("[REDACTED_PRIVATE_KEY]"),
        BEARER("[REDACTED_BEARER]"),
        API_KEY("[REDACTED_API_KEY]"),
        EMAIL("[REDACTED_EMAIL]"),
        PHONE("[REDACTED_PHONE]"),
        CARD("[REDACTED_CARD]"),
        MY_NUMBER("[REDACTED_ID]"),
        OTP("[REDACTED_OTP]"),
        SECRET("[REDACTED_SECRET]");

        public final String marker;
        Kind(String marker) { this.marker = marker; }
    }

    /** A redaction span in the original string. It deliberately carries no matched text. */
    public record Finding(Kind kind, int start, int end) {}

    private record Candidate(Kind kind, int priority, int start, int end) {}

    private static final class Norm {
        final String text;
        final int[] origStart, origEnd;
        Norm(String text, int[] origStart, int[] origEnd) {
            this.text = text; this.origStart = origStart; this.origEnd = origEnd;
        }
    }

    // Keywords already audited in Phase 10 (PS-01/06) plus expanded credential terms.
    private static final Pattern PRIVATE_KEYWORD = Pattern.compile(
            "(?iu)パスワード|暗証番号|認証コード|確認コード|ログインしてください|カード番号|口座残高|お支払い方法|ワンタイム|"
                    + "二段階認証|2要素認証|リカバリーコード|バックアップコード|秘密鍵|シードフレーズ|セキュリティコード|パスコード|口座番号|カード情報|"
                    + "シークレット|アクセストークン|銀行口座|クレジットカード|"
                    + "password|passwd|passcode|passphrase|verification code|one.time code|credit card number|"
                    + "recovery code|backup code|seed phrase|private key|security code|two.factor code|2fa code|"
                    + "access token|refresh token|api key|api[_-]?key|client secret|secret key|"
                    + "totp|(?<![a-z])pin(?![a-z])|验证码|密码");

    private static final Pattern PRIVATE_KEY_BLOCK = Pattern.compile(
            "(?is)-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?(?:-----END [A-Z0-9 ]*PRIVATE KEY-----|\\z)");
    private static final Pattern PRIVATE_KEY_HEADER = Pattern.compile(
            "(?i)-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----|BEGIN (?:RSA |EC |DSA |OPENSSH |ENCRYPTED )?PRIVATE KEY");

    private static final Pattern BEARER = Pattern.compile(
            "(?i)(?<![A-Za-z0-9])Bearer[ \\t]+[A-Za-z0-9._~+/=-]{16,}");
    private static final Pattern BASIC_AUTH = Pattern.compile(
            "(?i)(?<![A-Za-z0-9])Basic[ \\t]+[A-Za-z0-9+/=]{12,}");

    private static final Pattern API_KEY = Pattern.compile(
            "(?i)(?<![A-Za-z0-9])(?:"
                    + "sk-(?:proj-|ant-)?[A-Za-z0-9_-]{16,}"
                    + "|(?:AKIA|ASIA)[0-9A-Z]{16}"
                    + "|AIza[0-9A-Za-z_-]{30,}"
                    + "|(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}"
                    + "|github_pat_[A-Za-z0-9_]{20,}"
                    + "|xox[baprs]-[A-Za-z0-9-]{10,}"
                    + "|hf_[A-Za-z0-9]{20,}"
                    + "|(?:sk|pk|rk)_(?:live|test)_[A-Za-z0-9]{12,}"
                    + "|eyJ[A-Za-z0-9_-]{8,}\\.[A-Za-z0-9_-]{8,}\\.[A-Za-z0-9_-]{4,}"
                    + ")(?![A-Za-z0-9_-])");

    private static final Pattern SECRET_ASSIGNMENT = Pattern.compile(
            "(?iu)(?:api[_ -]?key|access[_ -]?token|refresh[_ -]?token|auth[_ -]?token|secret[_ -]?key|"
                    + "client[_ -]?secret|password|passwd|passphrase|token|密码|パスワード|暗証番号|認証コード|確認コード|"
                    + "アクセストークン|シークレット|秘密鍵|カード番号|口座番号|セキュリティコード|カード情報)"
                    + "[ \\t]*[:=：][ \\t]*[\"']?[^\\s,;、。]{1,}");

    private static final Pattern EMAIL = Pattern.compile(
            "(?i)(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\\.[A-Za-z0-9-]+)*\\.[A-Za-z]{2,}(?![A-Za-z0-9-])");

    // Explicit phone shapes; validation below checks the digit count. Plain decimals are kept: dotted phones
    // require exactly three groups (zero-leading local 0X...X.XXXX.XXXX or non-JP 3.3.4) inside strict dot
    // boundaries, so decimals, dates, IPv4 addresses, versions and timestamps are not matched. A trailing
    // sentence period is allowed, while a dot followed by another number/letter still continues the numeric token.
    // Non-JP local 3.3.4 numbers need fixed hyphen/space grouping or parentheses (a tel/phone/電話/call label is
    // required for ambiguous compact 10-digit forms), and fixed group counts stop a phone match from swallowing a
    // following year/number token ("090-1234-5678 2026").
    private static final Pattern PHONE_CANDIDATE = Pattern.compile(
            "(?<![0-9A-Za-z+])(?:"
                    + "\\(0\\d{1,3}\\)[ \\-]?\\d{1,4}[ \\-]?\\d{3,4}"                 // (03) 1234-5678
                    + "|\\([1-9]\\d{2}\\)[ \\-]?\\d{3}[ \\-]?\\d{4}"                  // (415) 555-2671
                    + "|0\\d{1,4}[ \\-]\\d{1,4}[ \\-]\\d{3,4}"                         // 090-1234-5678 / 090 1234 5678
                    + "|[1-9]\\d{2}([ \\-])\\d{3}\\1\\d{4}"                            // 415-555-2671 / 415 555 2671
                    + "|0\\d{9,10}"                                                    // compact JP 10-11 digits
                    + "|\\+[1-9]\\d{0,2}(?:[ \\-]?\\(\\d{1,4}\\))?(?:[ \\-]?\\d{1,4}){1,3}" // +81 90-1234-5678 / +1 (415) 555-2671
                    + ")(?![0-9A-Za-z])");
    private static final Pattern PHONE_DOT_CANDIDATE = Pattern.compile(
            "(?<![0-9A-Za-z.+])(?:"
                    + "0\\d{1,3}\\.\\d{1,4}\\.\\d{3,4}"                                // 090.1234.5678 / 03.1234.5678
                    + "|[1-9]\\d{2}\\.\\d{3}\\.\\d{4}"                                 // 415.555.2671
                    + ")(?![0-9A-Za-z]|\\.[0-9A-Za-z])");
    private static final String PHONE_LABEL =
            "(?:(?<![A-Za-z])(?:telephone|mobile|phone|cell|call|tel)(?![A-Za-z])"
                    + "|連絡先|電話番号|電話|携帯電話|携帯)";
    private static final Pattern PHONE_LABELED_AFTER = Pattern.compile(
            "(?iu)" + PHONE_LABEL + "[^\\n\\[\\]0-9]{0,16}?(?<![0-9A-Za-z])(\\d{10})(?![0-9A-Za-z])");
    private static final Pattern PHONE_LABELED_BEFORE = Pattern.compile(
            "(?iu)(?<![0-9A-Za-z])(\\d{10})(?![0-9A-Za-z])[^\\n\\[\\]0-9]{0,12}?" + PHONE_LABEL);
    private static final Pattern CARD_CANDIDATE = Pattern.compile(
            "(?<![0-9A-Za-z])(?:\\d[ .\\-]?){12,18}\\d(?![0-9A-Za-z])");
    private static final Pattern MYNUMBER_CANDIDATE = Pattern.compile(
            "(?<![0-9A-Za-z])(?<!\\d[ \\-])\\d(?:[ \\-]?\\d){11}(?![0-9A-Za-z])(?![ \\-]\\d)");
    // MyNumber context words allow a 12-digit run that is glued to surrounding Japanese text (e.g.
    // "マイナンバーは123456789012です") to still be redacted, while ordinary IDs/markers glued to words
    // (e.g. "検証ガウス123456789012 の法則") are not misclassified as MyNumber.
    private static final Pattern MYNUMBER_CUE = Pattern.compile("(?iu)マイナンバー|個人番号|my[\\s_-]*number|mynumber");
    private static final int MYNUMBER_CUE_WINDOW = 24;

    private static final String AUTH_KEYWORDS =
            "(?:otp|one[\\s-]?time(?:[\\s-]+(?:password|code))?|verification[\\s-]+code|"
                    + "auth(?:entication)?[\\s-]+code|security[\\s-]+code|passcode|2fa|mfa|two[\\s-]?factor|"
                    + "(?<![a-z])pin(?![a-z])|"
                    + "認証コード|確認コード|認証番号|確認番号|ワンタイムパスワード|ワンタイム|"
                    + "セキュリティコード|本人確認コード|本人確認番号|確認番号)";
    private static final String OTP_NUMBER = "(?:\\d{3,4}[ \\-]\\d{3,4}|\\d{4,8})";
    private static final Pattern OTP_AFTER_KEYWORD = Pattern.compile(
            "(?iu)" + AUTH_KEYWORDS + "[^\\n]{0,16}?(?<![\\d.,])(" + OTP_NUMBER + ")(?![\\d.,])");
    private static final Pattern OTP_BEFORE_KEYWORD = Pattern.compile(
            "(?iu)(?<![\\d.,])(" + OTP_NUMBER + ")(?![\\d.,])[^\\n]{0,12}?" + AUTH_KEYWORDS);
    private static final Pattern REDACTION_MARKER = Pattern.compile("\\[REDACTED_[A-Z_]+\\]");

    private PrivacySanitizer() {}

    public static boolean containsSensitive(String text) {
        return !findings(text).isEmpty();
    }

    /** Returns only kind/offset spans; matched sensitive text is never returned. */
    public static List<Finding> findings(String text) {
        if (text == null || text.isEmpty()) return List.of();
        Norm n = normalize(text);
        List<Candidate> raw = new ArrayList<>();
        addMatcher(n, raw, PRIVATE_KEY_BLOCK, Kind.PRIVATE_KEY, 0);
        addMatcher(n, raw, PRIVATE_KEY_HEADER, Kind.PRIVATE_KEY, 0);
        addMatcher(n, raw, BEARER, Kind.BEARER, 1);
        addMatcher(n, raw, BASIC_AUTH, Kind.API_KEY, 2);
        addMatcher(n, raw, API_KEY, Kind.API_KEY, 2);
        addMatcher(n, raw, EMAIL, Kind.EMAIL, 3);
        addPhoneFindings(n, raw);
        addCardFindings(n, raw);
        addMyNumberFindings(n, raw);
        addOtpFindings(n, raw);
        addMatcher(n, raw, SECRET_ASSIGNMENT, Kind.SECRET, 8);
        addKeywordFindings(n, raw);
        addBareOtpLineFindings(n, raw);
        if (raw.isEmpty()) return List.of();
        List<int[]> markers = new ArrayList<>();
        Matcher marker = REDACTION_MARKER.matcher(n.text);
        while (marker.find()) markers.add(new int[]{marker.start(), marker.end()});
        raw.sort(Comparator.comparingInt((Candidate c) -> c.priority)
                .thenComparingInt(c -> c.start).thenComparingInt(c -> -(c.end - c.start)));
        List<Candidate> accepted = new ArrayList<>();
        for (Candidate c : raw) {
            boolean overlap = false;
            for (Candidate a : accepted) {
                if (c.start < a.end && a.start < c.end) { overlap = true; break; }
            }
            if (!overlap) {
                for (int[] m : markers) {
                    if (c.start < m[1] && m[0] < c.end) { overlap = true; break; }
                }
            }
            if (!overlap) accepted.add(c);
        }
        accepted.sort(Comparator.comparingInt(c -> c.start));
        List<Finding> out = new ArrayList<>(accepted.size());
        for (Candidate c : accepted) {
            int start = n.origStart[c.start];
            int end = n.origEnd[c.end - 1];
            if (start >= 0 && end > start) out.add(new Finding(c.kind, start, end));
        }
        return List.copyOf(out);
    }

    /** Redacts sensitive spans with stable markers. Null/blank inputs return an empty string. */
    public static String redact(String text) {
        if (text == null || text.isBlank()) return "";
        List<Finding> found = findings(text);
        if (found.isEmpty()) return text;
        StringBuilder out = new StringBuilder(text.length() + 32);
        int at = 0;
        for (Finding f : found) {
            if (f.start() < at) continue;
            out.append(text, at, f.start()).append(f.kind().marker);
            at = f.end();
        }
        out.append(text, at, text.length());
        return out.toString();
    }

    /** Short SHA-256 prefix for tombstone/derived-key checks; raw text is not returned. */
    public static String textHash16(String text) {
        if (text == null) return "";
        String norm = text.strip().replaceAll("\\s+", " ");
        if (norm.isEmpty()) return "";
        try {
            byte[] d = java.security.MessageDigest.getInstance("SHA-256")
                    .digest(norm.getBytes(java.nio.charset.StandardCharsets.UTF_8));
            StringBuilder b = new StringBuilder(16);
            for (int i = 0; i < 8; i++) b.append(String.format(Locale.ROOT, "%02x", d[i]));
            return b.toString();
        } catch (Exception e) {
            throw new IllegalStateException(e);
        }
    }

    // ------------------------------------------------------------------ detectors

    private static void addMatcher(Norm n, List<Candidate> out, Pattern pattern, Kind kind, int priority) {
        Matcher m = pattern.matcher(n.text);
        while (m.find()) if (m.end() > m.start()) out.add(new Candidate(kind, priority, m.start(), m.end()));
    }

    private static void addPhoneFindings(Norm n, List<Candidate> out) {
        Matcher m = PHONE_CANDIDATE.matcher(n.text);
        while (m.find()) {
            String raw = m.group();
            String digits = raw.replaceAll("\\D", "");
            boolean plus = raw.startsWith("+");
            boolean paren = raw.startsWith("(");
            boolean separators = raw.matches(".*[ .\\-()].*");
            boolean valid;
            if (plus) {
                valid = digits.length() >= 9 && digits.length() <= 15 && !digits.startsWith("0");
            } else if (paren) {
                if (digits.length() == 10 || digits.length() == 11) {
                    valid = digits.startsWith("0") ? digits.charAt(1) != '0' : digits.length() == 10;
                } else {
                    valid = false;
                }
            } else if (digits.startsWith("0")) {
                // Japanese domestic numbers: 0AB-JIP-NNNN or 0X0-XXXX-XXXX / compact 10-11 digits. The second digit
                // is never 0, which keeps zero-padded IDs out.
                valid = digits.length() >= 10 && digits.length() <= 11
                        && digits.charAt(1) != '0' && (separators || digits.length() >= 10);
            } else {
                // Non-JP local 3-3-4 shapes (415-555-2671 / 415 555 2671): ten digits with a 1-9 first digit.
                valid = digits.length() == 10;
            }
            if (valid) out.add(new Candidate(Kind.PHONE, 4, m.start(), m.end()));
        }
        Matcher dots = PHONE_DOT_CANDIDATE.matcher(n.text);
        while (dots.find()) {
            String raw = dots.group();
            String digits = raw.replaceAll("\\D", "");
            boolean valid;
            if (raw.startsWith("0")) {
                valid = (digits.length() == 10 || digits.length() == 11) && digits.charAt(1) != '0';
            } else {
                valid = digits.length() == 10;
            }
            if (valid) out.add(new Candidate(Kind.PHONE, 4, dots.start(), dots.end()));
        }
        // Ambiguous compact non-JP 10-digit forms are only phones with an explicit tel/phone/電話/call label.
        Matcher labeledAfter = PHONE_LABELED_AFTER.matcher(n.text);
        while (labeledAfter.find()) {
            String digits = labeledAfter.group(1);
            if (digits.length() == 10 && digits.charAt(0) != '0') {
                out.add(new Candidate(Kind.PHONE, 4, labeledAfter.start(1), labeledAfter.end(1)));
            }
        }
        Matcher labeledBefore = PHONE_LABELED_BEFORE.matcher(n.text);
        while (labeledBefore.find()) {
            String digits = labeledBefore.group(1);
            if (digits.length() == 10 && digits.charAt(0) != '0') {
                out.add(new Candidate(Kind.PHONE, 4, labeledBefore.start(1), labeledBefore.end(1)));
            }
        }
    }

    private static void addCardFindings(Norm n, List<Candidate> out) {
        Matcher m = CARD_CANDIDATE.matcher(n.text);
        // A rejected candidate can span the beginning of a real PAN (for example a phone number followed
        // directly by a card number: "090-1234-5678 4111 1111 1111 1111"). Advance by one character after a
        // rejection instead of past the whole match so the embedded card start is still examined.
        int from = 0;
        while (from <= n.text.length() && m.find(from)) {
            String raw = m.group();
            int next = m.end();
            String digits = raw.replaceAll("\\D", "");
            boolean accepted = false;
            if (digits.length() >= 13 && digits.length() <= 19 && cardNetwork(digits)) {
                boolean grouped = raw.matches(".*[ .\\-].*");
                boolean glued = !grouped && (
                        (m.start() > 0 && Character.isLetterOrDigit(n.text.codePointBefore(m.start())))
                        || (m.end() < n.text.length() && Character.isLetterOrDigit(n.text.codePointAt(m.end()))));
                // A contiguous digit run glued directly to Unicode text/number (timestamps, IDs, test markers)
                // is not treated as a PAN unless it has explicit card grouping separators.
                if (!glued && (luhn(digits) || grouped)) {
                    out.add(new Candidate(Kind.CARD, 5, m.start(), m.end()));
                    accepted = true;
                }
            }
            from = accepted ? next : m.start() + 1;
        }
    }

    private static boolean cardNetwork(String digits) {
        if (digits.length() < 13) return false;
        int p4;
        try { p4 = Integer.parseInt(digits.substring(0, 4)); } catch (RuntimeException bad) { return false; }
        int len = digits.length();
        if (len == 15 && (p4 == 3400 || p4 == 3700 || (p4 >= 3400 && p4 <= 3499) || (p4 >= 3700 && p4 <= 3799))) return true; // Amex
        if (len == 14 && ((p4 >= 3000 && p4 <= 3059) || p4 == 3600 || p4 == 3800 || p4 == 3900)) return true; // Diners
        if ((len == 16 || len == 18 || len == 19) && (p4 >= 4000 && p4 <= 4999)) return true; // Visa
        if (len == 16 && ((p4 >= 5100 && p4 <= 5599) || (p4 >= 2221 && p4 <= 2720))) return true; // Mastercard
        if (len >= 16 && len <= 19 && ((p4 >= 3528 && p4 <= 3589) || (p4 >= 6200 && p4 <= 6299)
                || (p4 >= 6400 && p4 <= 6499) || p4 == 6011 || p4 == 6500)) return true; // JCB/UnionPay/Discover
        return false;
    }

    static boolean luhn(String digits) {
        if (digits == null || digits.length() < 12) return false;
        int sum = 0; boolean dbl = false;
        for (int i = digits.length() - 1; i >= 0; i--) {
            char c = digits.charAt(i);
            if (c < '0' || c > '9') return false;
            int d = c - '0';
            if (dbl) { d *= 2; if (d > 9) d -= 9; }
            sum += d; dbl = !dbl;
        }
        return sum % 10 == 0;
    }

    private static void addMyNumberFindings(Norm n, List<Candidate> out) {
        Matcher m = MYNUMBER_CANDIDATE.matcher(n.text);
        while (m.find()) {
            String digits = m.group().replaceAll("\\D", "");
            if (digits.length() != 12) continue;
            int start = m.start(), end = m.end();
            // A 12-digit run glued directly to word characters (Unicode letters/digits, including Japanese
            // words such as "検証ガウス" + timestamp, and _) is an identifier/marker, not a standalone
            // MyNumber. Only accept glued runs when a nearby MyNumber label makes the intent explicit.
            boolean glued = (start > 0 && isMyNumberWordChar(n.text.codePointBefore(start)))
                    || (end < n.text.length() && isMyNumberWordChar(n.text.codePointAt(end)));
            if (glued && !nearMyNumberCue(n.text, start, end)) continue;
            out.add(new Candidate(Kind.MY_NUMBER, 6, start, end));
        }
    }

    private static boolean isMyNumberWordChar(int codePoint) {
        return Character.isLetterOrDigit(codePoint) || codePoint == '_';
    }

    private static boolean nearMyNumberCue(String text, int start, int end) {
        int lineStart = text.lastIndexOf('\n', start - 1) + 1;
        int lineEnd = text.indexOf('\n', end);
        if (lineEnd < 0) lineEnd = text.length();
        int from = Math.max(lineStart, start - MYNUMBER_CUE_WINDOW);
        int to = Math.min(lineEnd, end + MYNUMBER_CUE_WINDOW);
        return MYNUMBER_CUE.matcher(text.substring(from, to)).find();
    }

    private static void addOtpFindings(Norm n, List<Candidate> out) {
        Matcher after = OTP_AFTER_KEYWORD.matcher(n.text);
        while (after.find()) {
            String digits = after.group(1).replaceAll("\\D", "");
            if (digits.length() >= 4 && digits.length() <= 8) {
                out.add(new Candidate(Kind.OTP, 7, after.start(1), after.end(1)));
            }
        }
        Matcher before = OTP_BEFORE_KEYWORD.matcher(n.text);
        while (before.find()) {
            String digits = before.group(1).replaceAll("\\D", "");
            if (digits.length() >= 4 && digits.length() <= 8) {
                out.add(new Candidate(Kind.OTP, 7, before.start(1), before.end(1)));
            }
        }
    }

    private static void addKeywordFindings(Norm n, List<Candidate> out) {
        Matcher m = PRIVATE_KEYWORD.matcher(n.text);
        while (m.find()) {
            if (m.end() > m.start()) out.add(new Candidate(Kind.SECRET, 8, m.start(), m.end()));
        }
    }

    /** A standalone 6-8 digit line is treated as a one-time code; valid YYYYMMDD dates are exempt. */
    private static void addBareOtpLineFindings(Norm n, List<Candidate> out) {
        String normalized = n.text;
        int start = 0;
        while (start <= normalized.length()) {
            int nl = normalized.indexOf('\n', start);
            int end = nl < 0 ? normalized.length() : nl;
            int a = start;
            while (a < end && Character.isWhitespace(normalized.charAt(a))) a++;
            int b = end;
            while (b > a && Character.isWhitespace(normalized.charAt(b - 1))) b--;
            String token = normalized.substring(a, b);
            if (token.matches("[0-9]{6,8}") && !validDate8(token)) {
                out.add(new Candidate(Kind.OTP, 7, a, b));
            }
            if (nl < 0) break;
            start = end + 1;
        }
    }

    private static boolean validDate8(String digits) {
        if (digits.length() != 8) return false;
        int y = Integer.parseInt(digits.substring(0, 4));
        int mo = Integer.parseInt(digits.substring(4, 6));
        int d = Integer.parseInt(digits.substring(6, 8));
        if (y < 1900 || y > 2100 || mo < 1 || mo > 12 || d < 1 || d > 31) return false;
        try {
            java.time.LocalDate.of(y, mo, d);
            return true;
        } catch (RuntimeException bad) { return false; }
    }

    // ------------------------------------------------------------------ NFKC with original-offset mapping

    private static Norm normalize(String s) {
        StringBuilder b = new StringBuilder(s.length() + 8);
        int[] starts = new int[Math.max(16, s.length() + 8)];
        int[] ends = new int[starts.length];
        int count = 0;
        for (int i = 0; i < s.length(); ) {
            int cp = s.codePointAt(i);
            int n = Character.charCount(cp);
            String piece = Normalizer.normalize(s.substring(i, i + n), Normalizer.Form.NFKC);
            for (int p = 0; p < piece.length(); p++) {
                if (count == starts.length) {
                    starts = java.util.Arrays.copyOf(starts, starts.length * 2 + 8);
                    ends = java.util.Arrays.copyOf(ends, ends.length * 2 + 8);
                }
                b.append(piece.charAt(p));
                starts[count] = i;
                ends[count] = i + n;
                count++;
            }
            i += n;
        }
        return new Norm(b.toString(), starts, ends);
    }
}

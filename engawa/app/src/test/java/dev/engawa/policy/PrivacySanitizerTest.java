package dev.engawa.policy;

import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;
import static org.junit.Assert.*;

/**
 * PS-01 synthetic regression + measurement suite for the central on-device PrivacySanitizer.
 * Pure JVM, no network, no real personal data.
 */
public class PrivacySanitizerTest {
    private static JSONObject vectors() throws Exception {
        try (InputStream in = PrivacySanitizerTest.class.getResourceAsStream("/privacy/synthetic_vectors.json")) {
            assertNotNull("synthetic vector resource present", in);
            return new JSONObject(new String(in.readAllBytes(), StandardCharsets.UTF_8));
        }
    }

    private static boolean hasKind(List<PrivacySanitizer.Finding> findings, String kind) {
        for (PrivacySanitizer.Finding f : findings) if (f.kind().name().equals(kind)) return true;
        return false;
    }

    @Test public void detectionFalsePositiveAndLatencyMetrics() throws Exception {
        JSONObject root = vectors();
        JSONArray positives = root.getJSONArray("positives");
        JSONArray negatives = root.getJSONArray("negatives");
        int detected = 0;
        List<String> missed = new ArrayList<>();
        List<String> kindMismatch = new ArrayList<>();
        for (int i = 0; i < positives.length(); i++) {
            JSONObject v = positives.getJSONObject(i);
            String text = v.getString("text");
            List<PrivacySanitizer.Finding> findings = PrivacySanitizer.findings(text);
            if (!findings.isEmpty()) detected++;
            else missed.add(v.getString("id"));
            if (!hasKind(findings, v.getString("kind"))) {
                kindMismatch.add(v.getString("id") + " expected=" + v.getString("kind"));
            }
            String redacted = PrivacySanitizer.redact(text);
            assertFalse("redacted output must differ for " + v.getString("id"), redacted.equals(text));
            for (PrivacySanitizer.Finding f : findings) {
                String secret = text.substring(f.start(), f.end());
                assertFalse("finding must not echo raw secret", f.kind().name().isEmpty() || secret.isEmpty());
            }
        }
        int falsePositives = 0;
        List<String> fpIds = new ArrayList<>();
        for (int i = 0; i < negatives.length(); i++) {
            JSONObject v = negatives.getJSONObject(i);
            String text = v.getString("text");
            if (PrivacySanitizer.containsSensitive(text)) {
                falsePositives++;
                fpIds.add(v.getString("id"));
            }
            assertEquals("safe text must be unchanged: " + v.getString("id"), text, PrivacySanitizer.redact(text));
        }
        double detectionRate = positives.length() == 0 ? 1.0 : detected / (double) positives.length();
        double falsePositiveRate = negatives.length() == 0 ? 0.0 : falsePositives / (double) negatives.length();
        assertTrue("missed vectors: " + missed, detectionRate >= 0.98);
        assertTrue("kind mismatches: " + kindMismatch, kindMismatch.isEmpty());
        assertEquals("synthetic false positives: " + fpIds, 0, falsePositives);

        // Latency over the mixed synthetic corpus (warm-up excluded).
        StringBuilder corpus = new StringBuilder();
        for (int i = 0; i < positives.length(); i++) corpus.append(positives.getJSONObject(i).getString("text")).append('\n');
        for (int i = 0; i < negatives.length(); i++) corpus.append(negatives.getJSONObject(i).getString("text")).append('\n');
        String sample = corpus.toString();
        for (int i = 0; i < 200; i++) PrivacySanitizer.redact(sample);
        int runs = 2000;
        long[] nanos = new long[runs];
        long start = System.nanoTime();
        for (int i = 0; i < runs; i++) {
            long t0 = System.nanoTime();
            PrivacySanitizer.redact(sample);
            nanos[i] = System.nanoTime() - t0;
        }
        double totalMs = (System.nanoTime() - start) / 1_000_000.0;
        java.util.Arrays.sort(nanos);
        double meanMs = totalMs / runs;
        double p95Ms = nanos[(int) Math.floor(runs * 0.95)] / 1_000_000.0;
        double maxMs = nanos[runs - 1] / 1_000_000.0;
        assertTrue("mean sanitize latency must stay interactive: " + meanMs + "ms", meanMs < 25.0);

        JSONObject metrics = new JSONObject();
        metrics.put("schema", "engawa-phase15-privacy-benchmark-v1");
        metrics.put("vectors_positive", positives.length());
        metrics.put("vectors_negative", negatives.length());
        metrics.put("detected", detected);
        metrics.put("detection_rate", detectionRate);
        metrics.put("false_positives", falsePositives);
        metrics.put("false_positive_rate", falsePositiveRate);
        metrics.put("corpus_chars", sample.length());
        metrics.put("runs", runs);
        metrics.put("mean_ms", round(meanMs));
        metrics.put("p95_ms", round(p95Ms));
        metrics.put("max_ms", round(maxMs));
        Path out = Path.of("build", "phase15", "privacy_benchmark.json");
        Files.createDirectories(out.getParent());
        Files.write(out, metrics.toString(2).getBytes(StandardCharsets.UTF_8));
    }

    private static double round(double v) { return Math.round(v * 10000.0) / 10000.0; }

    @Test public void redactionUsesStableMarkersPreservesOrdinaryNumbersAndIsIdempotent() {
        String input = "2026年 スコア1234 円周率3.14159265 認証コード 482913 カード 4111 1111 1111 1111 "
                + "mail audit-synthetic@example.invalid tel 090-1234-5678";
        String redacted = PrivacySanitizer.redact(input);
        assertTrue(redacted.contains("2026年"));
        assertTrue(redacted.contains("スコア1234"));
        assertTrue(redacted.contains("3.14159265"));
        assertTrue(redacted.contains("[REDACTED_OTP]"));
        assertTrue(redacted.contains("[REDACTED_CARD]"));
        assertTrue(redacted.contains("[REDACTED_EMAIL]"));
        assertTrue(redacted.contains("[REDACTED_PHONE]"));
        assertFalse(redacted.contains("482913"));
        assertFalse(redacted.contains("4111"));
        assertFalse(redacted.contains("audit-synthetic"));
        assertFalse(redacted.contains("090-1234"));
        assertEquals("redaction must be idempotent", redacted, PrivacySanitizer.redact(redacted));
        assertFalse("markers alone must not be re-flagged", PrivacySanitizer.containsSensitive(redacted));
    }

    @Test public void fullWidthTextIsDetectedWithoutRestylingUnrelatedCharacters() {
        String input = "２０２６ねん スコア１２３４ カード４１１１－１１１１－１１１１－１１１１ 電話０９０－１２３４－５６７８";
        String redacted = PrivacySanitizer.redact(input);
        assertTrue("ordinary full-width year/score preserved", redacted.startsWith("２０２６ねん スコア１２３４"));
        assertTrue(redacted.contains("[REDACTED_CARD]"));
        assertTrue(redacted.contains("[REDACTED_PHONE]"));
        assertFalse(redacted.contains("４１１１"));
        assertFalse(redacted.contains("０９０"));
    }

    @Test public void bareOtpLineDetectedButStandaloneValidDateExempt() {
        assertTrue(PrivacySanitizer.containsSensitive("482913"));
        assertTrue(PrivacySanitizer.containsSensitive("482913\n次の行"));
        assertTrue("full-width bare code", PrivacySanitizer.containsSensitive("４８２９１３"));
        assertFalse("valid YYYYMMDD line is a date, not an OTP", PrivacySanitizer.containsSensitive("20261220"));
        assertTrue("6-digit non-date is OTP", PrivacySanitizer.containsSensitive("202612"));
        assertFalse("4-digit game score is kept", PrivacySanitizer.containsSensitive("4829"));
        assertFalse("5-digit number is kept", PrivacySanitizer.containsSensitive("12345"));
    }

    @Test public void contextualOtpRequiresAuthKeywordAndKeepsOrdinaryNumbers() {
        assertTrue(PrivacySanitizer.redact("OTP: 482913").contains("[REDACTED_OTP]"));
        assertTrue(PrivacySanitizer.redact("認証コードは4829です").contains("[REDACTED_OTP]"));
        assertTrue(PrivacySanitizer.redact("PIN 4829").contains("[REDACTED_OTP]"));
        assertFalse("postal code is not an auth code", PrivacySanitizer.containsSensitive("postal code 123-4567"));
        assertFalse("decode is not a code keyword", PrivacySanitizer.containsSensitive("decode 482913"));
        String generic = "今日は482913歩あるいて、2026年に1234円のゲームをした";
        assertEquals("numbers inside ordinary sentences are not OTP", generic, PrivacySanitizer.redact(generic));
    }

    @Test public void structuredIdsAndSecretsCoverCommonFormats() {
        assertTrue(PrivacySanitizer.containsSensitive("4111 1111 1111 1111"));
        assertTrue(PrivacySanitizer.containsSensitive("4111111111111111"));
        assertTrue(PrivacySanitizer.containsSensitive("1234 5678 9012"));
        assertTrue(PrivacySanitizer.containsSensitive("Bearer abcdefghijklmnopqrstuvwxyz123456"));
        assertTrue(PrivacySanitizer.containsSensitive("sk-proj-abcdefghijklmnopqrstuvwxyz123456"));
        assertTrue(PrivacySanitizer.containsSensitive("-----BEGIN OPENSSH PRIVATE KEY-----"));
        assertTrue(PrivacySanitizer.containsSensitive("パスワード：synthetic"));
        assertFalse("card-shaped non-network number is not a PAN", PrivacySanitizer.containsSensitive("1234 5678 9012 3456"));
        assertFalse("timestamp-like digits are not cards", PrivacySanitizer.containsSensitive("turn:1734567890123456789"));
        assertFalse("decimals are not phones", PrivacySanitizer.containsSensitive("0.1234567890"));
    }

    @Test public void bridgeRedactionDelegatesToCentralSanitizerIncludingFullWidth() {
        String raw = "認証コード 482913 ０９０－１２３４－５６７８ カード ４１１１－１１１１－１１１１－１１１１ "
                + "mail audit-synthetic@example.invalid year 2026 score 1234";
        String clean = DeepSeekContextBridge.redactAndClip(raw, 1000);
        assertFalse(clean.contains("482913"));
        assertFalse(clean.contains("０９０"));
        assertFalse(clean.contains("４１１１"));
        assertFalse(clean.contains("audit-synthetic"));
        assertTrue(clean.contains("year 2026 score 1234"));
        assertTrue(clean.contains("[REDACTED_OTP]"));
        assertTrue(clean.contains("[REDACTED_CARD]"));
        assertTrue(clean.contains("[REDACTED_EMAIL]"));
        assertTrue(clean.contains("[REDACTED_PHONE]"));
        assertEquals("", DeepSeekContextBridge.redactAndClip(null, 10));
        assertTrue(DeepSeekContextBridge.redactAndClip("a".repeat(50), 10).length() <= 10);
    }

    @Test public void twelveDigitIdsGluedToOrdinaryTextAreNotTreatedAsMyNumber() {
        // QR-01 regression: emulator System.nanoTime() values can be 12 digits early after boot. Ordinary
        // markers/IDs glued to words must survive Rules.redact and not make AI rows look "confidential".
        String[] normal = {
                "検証ガウス123456789012 の法則",
                "検証ガウス123456789012 ベクトル",
                "思い出123456789012 / com.fixture.game / 一緒に挑戦",
                "削除試験123456789012 第1話",
                "再起動確認123456789012 勝利画面が出た",
                "作品指定「削除試験123456789012 第1話」",
                "user_123456789012",
                "説明書1234 5678 9012版"
        };
        for (String s : normal) {
            assertFalse("ordinary 12-digit marker must not be confidential: " + s,
                    PrivacySanitizer.containsSensitive(s));
            assertEquals("ordinary 12-digit marker must survive redact: " + s, s, PrivacySanitizer.redact(s));
        }
        // Standalone and explicitly labelled 12-digit MyNumber-style values remain protected.
        assertTrue(PrivacySanitizer.containsSensitive("123456789012"));
        assertTrue(PrivacySanitizer.containsSensitive("1234 5678 9012"));
        assertTrue(PrivacySanitizer.containsSensitive("１２３４－５６７８－９０１２"));
        assertTrue(PrivacySanitizer.containsSensitive("マイナンバーは123456789012です"));
        assertTrue(PrivacySanitizer.containsSensitive("個人番号 123456789012"));
        String labelled = PrivacySanitizer.redact("マイナンバーは123456789012です");
        assertTrue(labelled.contains("[REDACTED_ID]"));
        assertFalse(labelled.contains("123456789012"));
        // Longer digit runs stay ordinary timestamps/IDs, as before.
        assertEquals("turn:1734567890123456789", PrivacySanitizer.redact("turn:1734567890123456789"));
        assertEquals("1234 5678 9012 3456", PrivacySanitizer.redact("1234 5678 9012 3456"));
    }

    @Test public void phoneFollowedByCardStillRedactsCardNumber() {
        // UNI-FIX-02 regression from PR #23: a rejected phone candidate must not consume the start of a
        // following PAN, and the whole turn must stay confidential.
        String input = "090-1234-5678 4111 1111 1111 1111";
        assertTrue("phone followed by a card number is confidential", PrivacySanitizer.containsSensitive(input));
        String redacted = PrivacySanitizer.redact(input);
        assertFalse("card digits must be redacted: " + redacted, redacted.contains("4111"));
        assertFalse("card tail must be redacted: " + redacted, redacted.contains("1111"));
        assertTrue("phone marker remains: " + redacted, redacted.contains("[REDACTED_PHONE]"));
        assertTrue("card marker remains: " + redacted, redacted.contains("[REDACTED_CARD]"));
        assertEquals("redaction is idempotent", redacted, PrivacySanitizer.redact(redacted));
        assertFalse("markers alone are not re-flagged", PrivacySanitizer.containsSensitive(redacted));
        List<PrivacySanitizer.Finding> f = PrivacySanitizer.findings(input);
        assertTrue("phone finding present", hasKind(f, "PHONE"));
        assertTrue("card finding present", hasKind(f, "CARD"));
    }

    @Test public void nonJpLocalAndDotSeparatedPhonesAreRedactedAsPhone() {
        String[] phones = {
                "415-555-2671",
                "(415) 555-2671",
                "415 555 2671",
                "415.555.2671",
                "415.555.2671.",
                "090.1234.5678",
                "090.1234.5678.",
                "Call me at 415.555.2671.",
                "連絡先 090.1234.5678.",
                "03.1234.5678",
                "tel 4155552671",
                "phone: 4155552671",
                "call 4155552671",
                "電話 4155552671",
                "4155552671 に電話する",
                "４１５．５５５．２６７１",
                "０９０．１２３４．５６７８"
        };
        for (String phone : phones) {
            List<PrivacySanitizer.Finding> f = PrivacySanitizer.findings(phone);
            assertEquals("phone should be the only finding: " + phone, 1, f.size());
            assertEquals("kind must be PHONE: " + phone, "PHONE", f.get(0).kind().name());
            String redacted = PrivacySanitizer.redact(phone);
            assertTrue("phone must be redacted: " + phone, redacted.contains("[REDACTED_PHONE]"));
            assertEquals("redaction must be idempotent: " + phone, redacted, PrivacySanitizer.redact(redacted));
            assertFalse("markers alone must not be re-flagged: " + phone,
                    PrivacySanitizer.containsSensitive(redacted));
        }
        String mixed = "連絡先 415-555-2671 / (415) 555-2671 / 090.1234.5678 / 090-1234-5678 / +1 (415) 555-2671";
        String redacted = PrivacySanitizer.redact(mixed);
        assertFalse(redacted.contains("415-555"));
        assertFalse(redacted.contains("555-2671"));
        assertFalse(redacted.contains("090.1234"));
        assertFalse(redacted.contains("090-1234"));
        assertTrue(redacted.contains("[REDACTED_PHONE]"));
        assertEquals("mixed phone redaction is idempotent", redacted, PrivacySanitizer.redact(redacted));
        assertFalse("markers alone must not be re-flagged", PrivacySanitizer.containsSensitive(redacted));
    }

    @Test public void decimalsDatesIpVersionsAndUnlabeledCompactNumbersStayUnchanged() {
        String[] safe = {
                "0.1234567890",
                "3.14159265",
                "3.141592653589793",
                "2026.12.20",
                "20261220",
                "2026-12-20",
                "192.168.0.1",
                "127.0.0.1",
                "version 1.2.3",
                "version 10.12.3456",
                "turn:1734567890123456789",
                "2026-12-20T12:34:56",
                "score: 12 - 7",
                "10 20 30 40 50",
                "4155552671",
                "order 4155552671",
                "phone: 482913",
                "0.1234.5678",
                "415.555.2671.2",
                "090.1234.5678.9"
        };
        for (String text : safe) {
            assertFalse("must not be sensitive: " + text, PrivacySanitizer.containsSensitive(text));
            assertEquals("must stay unchanged: " + text, text, PrivacySanitizer.redact(text));
        }
        // Existing JP domestic, + international and MyNumber contracts remain intact.
        assertTrue(PrivacySanitizer.findings("090-1234-5678").stream()
                .anyMatch(f -> f.kind().name().equals("PHONE")));
        assertTrue(PrivacySanitizer.findings("+1 (415) 555-2671").stream()
                .anyMatch(f -> f.kind().name().equals("PHONE")));
        assertTrue(PrivacySanitizer.findings("1234 5678 9012").stream()
                .anyMatch(f -> f.kind().name().equals("MY_NUMBER")));
    }

    @Test public void nullBlankAndTinyInputsAreSafe() {
        assertEquals("", PrivacySanitizer.redact(null));
        assertEquals("", PrivacySanitizer.redact("   "));
        assertTrue(PrivacySanitizer.findings(null).isEmpty());
        assertTrue(PrivacySanitizer.findings("").isEmpty());
        assertEquals("abc", PrivacySanitizer.redact("abc"));
        String hash = PrivacySanitizer.textHash16("  synthetic   text ");
        assertEquals(16, hash.length());
        assertTrue(hash.matches("[0-9a-f]{16}"));
        assertEquals(hash, PrivacySanitizer.textHash16("synthetic text"));
    }
}

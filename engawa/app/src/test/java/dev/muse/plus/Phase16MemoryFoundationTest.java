package dev.muse.plus;

import dev.engawa.policy.PrivacySanitizer;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import org.junit.Test;
import static org.junit.Assert.*;

/**
 * Phase 16 pure-JVM regression tests: Android CI regression causes (PrivacySanitizer boundary and
 * encoding-corrupted abstention strings), retention scoring invariants and memory key helpers.
 */
public class Phase16MemoryFoundationTest {

    @Test public void twelveDigitTimestampSuffixIsNotMistakenForStructuredPii() {
        String[] safe = {
                "再起動確認123456789012 勝利画面が出た",
                "思い出123456789012 / com.fixture.game / 一緒に挑戦",
                "削除試験123456789012 第1話",
                "認知症の記録123456789012です",
                "旧データベースの灯台の記憶 あおいひかり"
        };
        for (String s : safe) {
            assertFalse("12-digit marker embedded after Japanese text is not MyNumber/PII: " + s,
                    PrivacySanitizer.containsSensitive(s));
            assertEquals("safe text must remain byte-identical", s, PrivacySanitizer.redact(s));
        }
        // Real structured values remain blocked/detected.
        assertTrue(PrivacySanitizer.containsSensitive("123456789012"));
        assertTrue(PrivacySanitizer.containsSensitive("1234 5678 9012"));
        assertTrue(PrivacySanitizer.containsSensitive("１２３４－５６７８－９０１２"));
        assertTrue(PrivacySanitizer.containsSensitive("4111 1111 1111 1111"));
        assertTrue(PrivacySanitizer.containsSensitive("090-1234-5678"));
        assertTrue(PrivacySanitizer.containsSensitive("contact audit-synthetic@example.invalid"));
        assertTrue(Rules.confidential("123456789012"));
        assertFalse(Rules.confidential("再起動確認123456789012 勝利画面が出た"));
    }

    @Test public void abstentionStringsInCompanionMemoryAreNotCorrupted() throws Exception {
        Path base = EvalLineEndingsTest.engawaDir().resolve("app/src/main/java/dev/muse/plus");
        String source = new String(Files.readAllBytes(base.resolve("CompanionMemory.java")), StandardCharsets.UTF_8);
        assertTrue("abstention text kept", source.contains("関連する記憶は見つからなかった（推測で補わない）"));
        assertTrue("legacy labels kept", source.contains("利用者の記憶") && source.contains("Engawaの推測（未確認）"));
        assertFalse("no encoding-corrupted replacement strings", source.contains("\"????????"));
    }

    @Test public void retentionPolicyIsBoundedAndNeverInflatesConfidence() {
        long now = 1_800_000_000_000L;
        long old = now - 400L * MemoryRetention.DAY_MS;
        double important = MemoryRetention.score(5, 100, true, 3, old, now);
        double noise = MemoryRetention.score(1, 50, false, 0, old, now);
        assertTrue("important shared memory retained above threshold: " + important, important >= MemoryRetention.ADAPTIVE_THRESHOLD);
        assertTrue("low-value AI noise archived below threshold: " + noise, noise < MemoryRetention.ADAPTIVE_THRESHOLD);
        double before = MemoryRetention.score(3, 80, false, 0, now - 30L * MemoryRetention.DAY_MS, now);
        double after = MemoryRetention.score(3, 80, false, 50, now - 30L * MemoryRetention.DAY_MS, now);
        assertTrue("rehearsal increases accessibility score", after > before);
        double cappedA = MemoryRetention.score(3, 80, false, 10_000, now, now);
        double cappedB = MemoryRetention.score(3, 80, false, 100_000, now, now);
        assertEquals("rehearsal boost is capped", cappedA, cappedB, 1e-12);
        assertTrue("score bounded", cappedA <= 1.0000001 && cappedA >= 0);
    }

    @Test public void stableWorkKeysAndSourceIdsSeparateTitlesAndRejectUnknownSources() {
        String a = MemoryKeys.workKey("星降るアニメ 第3話");
        String b = MemoryKeys.workKey("星降るアニメ 第4話");
        assertEquals(a, b);
        assertEquals("星降るアニメ", MemoryKeys.workKeyFromTaggedBody("共同体験（AI の推測）\n作品指定「星降るアニメ 第3話」\n詳細"));
        assertEquals("星降るアニメ", MemoryKeys.workKeyFromTaggedBody("作品指定「星降るアニメ」"));
        assertNotEquals(MemoryKeys.workKey("星降るアニメ"), MemoryKeys.workKey("星降るアニメ 続編"));
        assertEquals(java.util.List.of("entry:12", "derived:3", "work:星降るアニメ"),
                MemoryKeys.normalizeSourceIds(java.util.Arrays.asList("entry:12", "derived:3", "work:星降るアニメ", "entry:12")));
        assertThrows(IllegalArgumentException.class, () -> MemoryKeys.normalizeSourceIds(java.util.List.of("raw text without prefix")));
        assertTrue(MemoryKeys.parseSourceIds("{not json").isEmpty());
        assertTrue(MemoryKeys.validSourceId("event:evt-1"));
        assertFalse(MemoryKeys.validSourceId("entry:abc"));
    }
}

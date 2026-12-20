package dev.muse.plus;

import java.util.List;
import org.junit.Test;
import static org.junit.Assert.*;

/**
 * Phase 18 pure-JVM checks for the search normalization and abstention helpers (no Android runtime
 * dependency; the SQLite/search behavior itself is covered by the device evaluation tests).
 */
public class Phase18SearchLogicTest {
    @Test public void katakanaAndHiraganaShareTermsSoOrthographicVariantsMatch() {
        List<String> katakana = MemoryIndex.terms("トウダイの約束");
        List<String> hiragana = MemoryIndex.terms("とうだいの約束");
        assertFalse(katakana.isEmpty());
        assertEquals(hiragana, katakana);
        assertEquals(MemoryIndex.terms("コーヒー"), MemoryIndex.terms("こーひー"));
        // NFKC folds full-width Latin/digits and half-width Katakana before Hiragana folding.
        assertEquals(MemoryIndex.terms("nhk ai 2026"), MemoryIndex.terms("ＮＨＫ　ＡＩ　２０２６"));
        assertEquals(MemoryIndex.terms("トウダイ"), MemoryIndex.terms("ﾄｳﾀﾞｲ"));
    }

    @Test public void coverageTermsExcludeParticleBoundaryBigramsAndKeepHanLatin() {
        assertTrue(MemoryIndex.isCoverageTerm("灯台"));
        assertTrue(MemoryIndex.isCoverageTerm("約束"));
        assertTrue(MemoryIndex.isCoverageTerm("hi"));
        assertTrue(MemoryIndex.isCoverageTerm("2026"));
        assertTrue(MemoryIndex.isCoverageTerm("灯")); // Han unigram, half weight in the abstention floor
        assertFalse(MemoryIndex.isCoverageTerm("台の"));
        assertFalse(MemoryIndex.isCoverageTerm("な感"));
        assertFalse(MemoryIndex.isCoverageTerm("見は"));
        assertFalse(MemoryIndex.isCoverageTerm("とうだい"));
        assertFalse(MemoryIndex.isCoverageTerm(""));
    }

    @Test public void kanjiAndKanaReadingsAreNotSilentlyConflated() {
        // No reading dictionary is bundled: 灯台 and とうだい intentionally do not share terms and the
        // device evaluation expects abstention (documented limitation, never fabrication).
        assertNotEquals(MemoryIndex.terms("灯台"), MemoryIndex.terms("とうだい"));
        assertTrue(MemoryIndex.terms("灯台").contains("灯台"));
        assertFalse(MemoryIndex.terms("とうだい").contains("灯台"));
    }
}

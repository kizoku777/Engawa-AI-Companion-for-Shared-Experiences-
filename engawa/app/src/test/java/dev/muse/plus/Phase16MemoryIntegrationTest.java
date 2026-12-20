package dev.muse.plus;

import dev.engawa.episodic.EpisodicMemoryEngine;
import dev.engawa.policy.SpontaneousSpeechGate;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import org.junit.Test;
import static org.junit.Assert.*;

/** Phase 16 Phase 1: memory provenance, transitive deletion, tombstones, summary source links, vector guard. */
public class Phase16MemoryIntegrationTest {
    private static final long NOW = 1_800_000_000_000L;

    @Test public void derivedRecordsRequireLiveSourcesAndAreDeletedTransitively() {
        var p = new Phase16TestSupport.MemoryPersistence();
        var summary = UnifiedMemoryLedger.putDerived(p, "summary", "灯台の約束をまとめた要約", List.of("entry:10"), "workA", NOW, 70, false);
        assertNotNull(summary);
        var joke = UnifiedMemoryLedger.putDerived(p, "joke", "灯台の合図ネタ", List.of("entry:10"), "workA", NOW + 1, 50, false);
        assertNotNull(joke);
        // Derived from another derived record -> transitive chain.
        var reflection = UnifiedMemoryLedger.putDerived(p, "reflection", "要約からの振り返り", List.of("derived:" + summary.id()), "workA", NOW + 2, 60, false);
        assertNotNull(reflection);
        assertNotNull(UnifiedMemoryLedger.putDerived(p, "joke", "別の記憶由来", List.of("entry:99"), "workA", NOW + 3, 50, false));
        assertEquals(4, UnifiedMemoryLedger.liveDerived(p, NOW + 10).size());

        // Missing sources or empty source list never create anything.
        assertNull(UnifiedMemoryLedger.putDerived(p, "summary", "出典なし要約", List.of(), "workA", NOW, 50, false));
        assertNull(UnifiedMemoryLedger.putDerived(p, "summary", "", List.of("entry:99"), "workA", NOW, 50, false));

        // Deleting entry:10 propagates to summary, joke derived from it, and the transitive reflection.
        int removed = UnifiedMemoryLedger.onEntryDeleted(p, 10, "灯台の約束", NOW + 5);
        assertEquals(3, removed);
        var live = UnifiedMemoryLedger.liveDerived(p, NOW + 10);
        assertEquals(1, live.size());
        assertEquals("別の記憶由来", live.get(0).text());

        // Tombstoned source and text cannot be re-created (no resurrection from summaries/backups).
        assertNull(UnifiedMemoryLedger.putDerived(p, "summary", "復活しようとした要約", List.of("entry:10"), "workA", NOW + 20, 70, false));
        assertNull(UnifiedMemoryLedger.putDerived(p, "summary", "灯台の約束をまとめた要約", List.of("entry:99"), "workA", NOW + 20, 70, false));
        assertTrue(UnifiedMemoryLedger.isTextDeleted(p, "灯台の約束"));
        assertTrue(UnifiedMemoryLedger.isSourceDeleted(p, "10"));
        assertFalse(UnifiedMemoryLedger.isSourceDeleted(p, "99"));
        assertTrue(UnifiedMemoryLedger.summaryJson(p).contains("\"generation\":"));
    }

    @Test public void workDeletionAndPinnedRecordsAndDedupe() {
        var p = new Phase16TestSupport.MemoryPersistence();
        var a = UnifiedMemoryLedger.putDerived(p, "summary", "同じ要約", List.of("entry:1"), "workA", NOW, 40, false);
        var b = UnifiedMemoryLedger.putDerived(p, "summary", "同じ要約", List.of("entry:1"), "workA", NOW + 1, 80, true);
        assertNotNull(a);
        assertNotNull(b);
        assertEquals("identical content updates instead of duplicating", a.id(), b.id());
        assertEquals(1, UnifiedMemoryLedger.derivedCount(p));
        assertTrue(b.pinned());
        UnifiedMemoryLedger.putDerived(p, "joke", "workAのネタ", List.of("entry:2"), "workA", NOW + 2, 50, false);
        UnifiedMemoryLedger.putDerived(p, "summary", "workBの要約", List.of("entry:3"), "workB", NOW + 3, 50, false);
        int removed = UnifiedMemoryLedger.onWorkDeleted(p, "workA", "作品A", NOW + 4);
        assertEquals(2, removed);
        var live = UnifiedMemoryLedger.liveDerived(p, NOW + 10);
        assertEquals(1, live.size());
        assertEquals("workB", live.get(0).workKey());
        assertNull(UnifiedMemoryLedger.putDerived(p, "joke", "workAの復活", List.of("entry:3"), "workA", NOW + 5, 50, false));
    }

    @Test public void boundedLedgerAndCorruptPersistenceFailClosedForCreation() {
        var p = new Phase16TestSupport.MemoryPersistence();
        for (int i = 0; i < UnifiedMemoryLedger.MAX_DERIVED + 25; i++) {
            assertNotNull(UnifiedMemoryLedger.putDerived(p, "joke", "ネタ " + i, List.of("entry:" + (1000 + i)), "", NOW + i, 40, false));
        }
        assertEquals(UnifiedMemoryLedger.MAX_DERIVED, UnifiedMemoryLedger.derivedCount(p));
        var live = UnifiedMemoryLedger.liveDerived(p, NOW + 10_000);
        assertEquals(UnifiedMemoryLedger.MAX_DERIVED, live.size());
        assertTrue("newest records are retained", live.stream().anyMatch(d -> d.text().equals("ネタ " + (UnifiedMemoryLedger.MAX_DERIVED + 24))));

        p.write(UnifiedMemoryLedger.KEY, "{corrupt");
        assertNull(UnifiedMemoryLedger.putDerived(p, "summary", "x", List.of("entry:1"), "", NOW, 50, false));
        assertEquals(0, UnifiedMemoryLedger.liveDerived(p, NOW).size());
    }

    @Test public void narrativeRecallSuppressesDigestWhoseSourceIsMissing() {
        NarrativeRecall recall = new NarrativeRecall();
        recall.put(new NarrativeRecall.Item(1, "出来事・推測", "w", Set.of("w/1"), "灯台の約束イベント", 60, 0, NOW, 10, 70, false, "", 0));
        recall.put(new NarrativeRecall.Item(2, "digest:話", "w", Set.of(), "「作品」灯台の要約", 50, 0, NOW, 20, 70, false, "", 0, List.of(1L)));
        var opts = new NarrativeRecall.Options(true, true, true, true, false, true, true, true);
        var hits = recall.search("灯台 要約", Set.of(), "w", Long.MAX_VALUE, NOW, 5, opts);
        assertTrue("digest with live source can be retrieved", hits.stream().anyMatch(h -> h.item().id() == 2));
        // Remove the leaf; now the summary would be dangling and must never be retrievable.
        recall.remove(1);
        var after = recall.search("灯台 要約", Set.of(), "w", Long.MAX_VALUE, NOW, 5, opts);
        assertTrue("dangling digest must be suppressed", after.stream().noneMatch(h -> h.item().id() == 2));
    }

    @Test public void savedVectorIntegrityRejectsDimensionAndNonFinite() {
        assertTrue(EpisodicMemoryEngine.validVector(new float[]{0.1f, 0.2f, 0.3f}, 3));
        assertFalse(EpisodicMemoryEngine.validVector(new float[]{0.1f, 0.2f}, 3));
        assertFalse(EpisodicMemoryEngine.validVector(new float[]{0.1f, Float.NaN, 0.3f}, 3));
        assertFalse(EpisodicMemoryEngine.validVector(new float[]{0.1f, Float.POSITIVE_INFINITY, 0.3f}, 3));
        assertFalse(EpisodicMemoryEngine.validVector(new float[0], 0));
        assertFalse(EpisodicMemoryEngine.validVector(null, 3));
        assertTrue(EpisodicMemoryEngine.validVector(new float[]{1f, 2f}, 0));
    }
}

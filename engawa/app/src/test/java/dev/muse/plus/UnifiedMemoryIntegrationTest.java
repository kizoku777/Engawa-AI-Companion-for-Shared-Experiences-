package dev.muse.plus;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.atomic.AtomicLong;
import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;
import static org.junit.Assert.*;

/** Phase 2 unified memory ledger: citations, source_ids, deletion cascade, tombstones, retention. */
public class UnifiedMemoryIntegrationTest {
    private static final long T = 1_800_000_000_000L, DAY = 86_400_000L;

    static final class MapPersistence implements NarrativeMemory.Persistence {
        final Map<String, String> rows = new LinkedHashMap<>();
        @Override public String read(String key) { return rows.get(key); }
        @Override public void write(String key, String value) { rows.put(key, value == null ? "" : value); }
        @Override public void delete(String key) { rows.remove(key); }
        @Override public List<String> keys(String prefix) {
            List<String> out = new ArrayList<>();
            for (String k : rows.keySet()) if (k.startsWith(prefix)) out.add(k);
            return out;
        }
    }

    private static StoryNote note(String scene, int importance) {
        try {
            JSONObject o = new JSONObject().put("scene", scene).put("people", new JSONArray()).put("importance", importance);
            return StoryNote.parse(o);
        } catch (Exception e) { throw new AssertionError(e); }
    }

    @Test public void derivedSummaryRequiresLiveSourcesAndCarriesCitations() {
        MapPersistence p = new MapPersistence();
        AtomicLong gen = new AtomicLong(1);
        MemoryLedger ledger = new MemoryLedger(() -> p, gen::get);
        assertNull("summary without sources is rejected", ledger.derive("shared_digest", "要約", "灯台",
                List.of(), List.of(), T, 80, false, "L5"));
        MemoryLedger.Derived d = ledger.derive("shared_digest", "灯台の秘密: ミナが古い鍵を見つけた", "灯台の秘密",
                List.of("entry:1", "entry:2"), List.of("#1", "#2"), T, 82, false, "L5");
        assertNotNull(d);
        assertEquals(List.of("entry:1", "entry:2"), d.sourceIds);
        String prompt = ledger.promptContext("鍵", "灯台の秘密", T + 1000, 3);
        assertTrue(prompt, prompt.contains("[出典: #1, #2]"));
        assertTrue(prompt, prompt.contains("共有体験の要約"));
        MemoryLedger reloaded = new MemoryLedger(() -> p, gen::get);
        assertEquals(1, reloaded.derivedAll().size());
        assertEquals(List.of("entry:1", "entry:2"), reloaded.derivedAll().get(0).sourceIds);
    }

    @Test public void deletingSourcePurgesDerivedAndBlocksResurrection() {
        MapPersistence p = new MapPersistence();
        AtomicLong gen = new AtomicLong(1);
        MemoryLedger ledger = new MemoryLedger(() -> p, gen::get);
        assertNotNull(ledger.derive("shared_digest", "鍵の共有体験", "灯台", List.of("entry:1", "entry:2"),
                List.of("#1", "#2"), T, 80, false, "L5"));
        gen.set(2);
        String hash = MemoryLedger.textHash16("消す記憶");
        assertEquals(1, ledger.deleteEntry(1, hash, 2, T + 100, "user_delete"));
        assertTrue(ledger.derivedAll().isEmpty());
        assertTrue(ledger.isHashTombstoned(hash));
        assertTrue(ledger.isTombstoned("entry:1"));
        assertNull("a new derived summary may not cite a deleted source",
                ledger.derive("shared_digest", "復活", "灯台", List.of("entry:1"), List.of("#1"), T + 200, 80, false, "L5"));
        MemoryLedger reopened = new MemoryLedger(() -> p, gen::get);
        assertTrue("deleted derived record must not resurrect after reload", reopened.derivedAll().isEmpty());
        assertTrue(reopened.isHashTombstoned(hash));
        assertTrue(reopened.isTombstoned("entry:1"));
        // Another live summary still works.
        assertNotNull(reopened.derive("shared_digest", "残す要約", "灯台", List.of("entry:2"), List.of("#2"),
                T + 300, 70, false, "L5"));
    }

    @Test public void workDeletionCascadesSummaryAndTombstoneBlocksReuse() {
        MapPersistence p = new MapPersistence();
        AtomicLong gen = new AtomicLong(1);
        MemoryLedger ledger = new MemoryLedger(() -> p, gen::get);
        ledger.observeEntry(1, "episode", "共同体験 作品指定「灯台の秘密 第1話」 鍵を見つけた", "user", 4, 100, "", T);
        ledger.observeEntry(2, "episode", "共同体験 作品指定「灯台の秘密 第2話」 塔へ向かった", "user", 4, 100, "", T + 1);
        assertEquals("灯台の秘密", ledger.metaFor(1).workKey);
        MemoryLedger.Derived sum = ledger.consolidate("灯台の秘密", "灯台の秘密", List.of(
                new MemoryLedger.SourceSnippet(1, "鍵を見つけた", 80, 50, T),
                new MemoryLedger.SourceSnippet(2, "塔へ向かった", 80, 50, T + 1)), T + 2);
        assertNotNull(sum);
        assertEquals(2, sum.sourceIds.size());
        String prompt = ledger.promptContext("鍵", "灯台の秘密", T + 3, 3);
        assertTrue("prompt was: " + prompt, prompt.contains("[出典: #1, #2]"));
        gen.set(2);
        assertTrue(ledger.deleteWork("灯台の秘密", "灯台の秘密", 2, T + 10) >= 1);
        assertTrue(ledger.derivedAll().isEmpty());
        assertEquals(0, ledger.metaCount());
        assertNull(ledger.consolidate("灯台の秘密", "灯台の秘密", List.of(
                new MemoryLedger.SourceSnippet(1, "鍵を見つけた", 80, 50, T),
                new MemoryLedger.SourceSnippet(2, "塔へ向かった", 80, 50, T + 1)), T + 20));
        MemoryLedger reopened = new MemoryLedger(() -> p, gen::get);
        assertTrue(reopened.derivedAll().isEmpty());
    }

    @Test public void consentWithdrawalAndFullWipeKeepLedgerClean() {
        MapPersistence p = new MapPersistence();
        AtomicLong gen = new AtomicLong(1);
        MemoryLedger ledger = new MemoryLedger(() -> p, gen::get);
        assertNotNull(ledger.derive("inside_joke", "「合図」の内輪ネタ", "灯台", List.of("entry:1"), List.of("#1"),
                T, 60, false, "L5"));
        gen.set(2);
        ledger.consentWithdrawn("narrativeMemory", 2, T + 10);
        MemoryLedger reopened = new MemoryLedger(() -> p, gen::get);
        assertTrue(reopened.derivedAll().isEmpty());
        assertEquals(0, reopened.metaCount());
        assertTrue(reopened.tombstoneCount() >= 1);
        assertTrue(reopened.isTombstoned("consent:narrativeMemory"));
        reopened.reset(true);
        assertNull(p.read(MemoryLedger.KEY_LEDGER));
        assertNull(p.read(MemoryLedger.KEY_TOMBSTONES));
        assertFalse(p.rows.containsKey(MemoryLedger.KEY_LEDGER));
    }

    @Test public void pinnedAndImportantMemoriesAreRetainedWhileLowValueIsArchived() {
        MapPersistence p = new MapPersistence();
        MemoryLedger ledger = new MemoryLedger(() -> p, new AtomicLong(1)::get);
        ledger.observeEntry(1, "episode", "ピン留めした大切な記憶", "user", 2, 100, "灯台", T);
        ledger.observeEntry(2, "episode", "重要な共有体験", "user", 5, 100, "灯台", T);
        ledger.observeEntry(3, "episode", "些細な古い記憶", "ai", 1, 40, "灯台", T);
        ledger.setPinned(1, true);
        MemoryLedger.Meta pinned = ledger.metaFor(1), important = ledger.metaFor(2), low = ledger.metaFor(3);
        pinned.lastRetrievedAt = T - 120 * DAY;
        important.lastRetrievedAt = T - 120 * DAY;
        low.lastRetrievedAt = T - 120 * DAY;
        long now = T + 200 * DAY;
        MemoryLedger.ForgettingReport report = ledger.applyForgetting(now);
        assertFalse("pinned L6 never auto-archived", pinned.archived);
        assertFalse("importance >= 80 retained", important.archived);
        assertTrue("low-value old memory archived (metadata only)", low.archived);
        assertEquals(1, report.pinnedProtected());
        assertEquals(2, report.retained());
        assertEquals(1, report.archived());
        ledger.touchRetrieval(2, now);
        assertEquals(1, ledger.metaFor(2).retrievalCount);
        // Explicit deletion still wins over pinning.
        ledger.deleteEntry(1, MemoryLedger.textHash16("ピン留めした大切な記憶"), 2, now, "user_delete");
        assertNull(ledger.metaFor(1));
    }

    @Test public void storyDigestHasCitationsAndDeletionRemovesSourceFromSummary() {
        NarrativeScenarioTest.MapStore store = new NarrativeScenarioTest.MapStore();
        NarrativeMemory m = new NarrativeMemory(store);
        // Hierarchical digests are opt-in in the existing recall options; citation integrity is verified when enabled.
        m.options = new NarrativeRecall.Options(true, true, true, true, false, true, true, true);
        var ref = NarrativeMemory.ref("灯台の秘密 第1話");
        m.bind(ref, "player", "動画", "05:00 / 24:00", T);
        m.apply(note("ミナが古い鍵を井戸に隠した", 85), "ミナ 鍵", 90, "curious", "", T);
        m.apply(note("ミナが塔の上から海を見た", 80), "ミナ 塔 海", 85, "", "", T + 60_000);
        var ctx = m.context("灯台の秘密 鍵 井戸", T + 120_000, 900);
        assertTrue("recalled: " + ctx.recalled(), ctx.recalled().stream().anyMatch(l -> l.contains("の要約") && l.contains("[出典: #")));
        String digestLine = ctx.recalled().stream().filter(l -> l.contains("の要約")).findFirst().orElseThrow();
        assertTrue("digest must cite its source ids: " + digestLine, digestLine.matches(".*\\[出典: #\\d+.*"));
        var g = m.current();
        long eventId = g.events().stream().filter(e -> e.text.contains("井戸に隠した")).findFirst().orElseThrow().id;
        m.forgetEvent(g.key, eventId);
        var ctx2 = m.context("鍵 井戸", T + 130_000, 900);
        assertTrue("deleted event text must not remain in summaries: " + ctx2.text(),
                ctx2.recalled().stream().noneMatch(l -> l.contains("井戸に隠した")));
    }
}

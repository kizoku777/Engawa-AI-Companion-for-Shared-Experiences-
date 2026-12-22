package dev.muse.plus;

import java.util.ArrayList;
import java.util.List;
import org.junit.Test;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;

/**
 * Agent 2 (memory / personality) pure-JVM regression tests for the Phase 18 canonical memory path.
 * No SQLite / Android runtime here: covers the extracted pure helpers (context assembly, prompt
 * section packing), long-horizon retention/hedging, inside-joke deletion/rejection permanence,
 * personality evidence recompute and ledger no-resurrection.
 */
public class Phase18MemoryPersonalityJvmTest {
    private static final long NOW = 1_700_000_000_000L;

    private static SharedExperienceMemory.Stored stored(long id, SharedExperienceMemory.Kind kind,
                                                       String eventId, String body, int confidence, long updatedAt) {
        String key = SharedExperienceMemory.eventKey(kind, eventId == null || eventId.isBlank() ? "e" + id : eventId);
        return new SharedExperienceMemory.Stored(id, kind, "work", key, body, "", "user", 4, confidence,
                0, 0, List.of(), updatedAt);
    }

    private static SharedExperienceMemory.Recalled recalled(SharedExperienceMemory.Stored m) {
        return new SharedExperienceMemory.Recalled(m, 1.0, SharedExperienceMemory.uncertaintyPhrase(m.confidence()),
                "[出典: entry:" + m.id() + "]");
    }

    // ------------------------------------------------------------------ context assembly

    @Test public void contextCollapsesNearDuplicateBodiesAndRepeatedEventKeys() {
        SharedExperienceMemory.Kind web = SharedExperienceMemory.Kind.WEB_FINDING;
        List<SharedExperienceMemory.Recalled> recalls = List.of(
                recalled(stored(1, web, "e1", "[Web] 灯台の記事を読んだ。", 90, NOW)),
                // Near-identical body with different event key and punctuation.
                recalled(stored(2, web, "e2", "[Web] 灯台の記事を読んだ！", 90, NOW)),
                // Same event key with a different body.
                recalled(stored(3, web, "e1", "[Web] 別の言い回しの同じ出来事", 90, NOW)),
                recalled(stored(4, SharedExperienceMemory.Kind.GAME_SUCCESS, "e3", "[ゲーム成功] ボスを倒した", 90, NOW)));

        SharedExperienceMemory.PromptContext ctx = SharedExperienceMemory.assembleContext(recalls, 3, 240);

        assertEquals("duplicate bodies and repeated event keys collapse to 2 lines", 2, ctx.text().split("\n").length);
        assertEquals(2, ctx.citedMemoryIds().size());
        assertEquals(2, ctx.memories().size());
        assertEquals("[出典: entry:1]", ctx.citedMemoryIds().get(0));
        assertEquals("[出典: entry:4]", ctx.citedMemoryIds().get(1));
        assertEquals(CallBudget.estimateTokens(ctx.text()), ctx.tokens());
        assertTrue(ctx.tokens() <= 240);
        assertTrue(ctx.text().contains("灯台の記事を読んだ。"));
        assertTrue(ctx.text().contains("ボスを倒した"));
        assertFalse("near-duplicate punctuation variant is not repeated", ctx.text().contains("灯台の記事を読んだ！"));
    }

    @Test public void contextCapsItemsAndTokensAndKeepsCitationsUnique() {
        List<SharedExperienceMemory.Recalled> recalls = new ArrayList<>();
        for (int i = 1; i <= 6; i++) {
            recalls.add(recalled(stored(i, SharedExperienceMemory.Kind.CONVERSATION, "c" + i,
                    "[会話] 出来事その" + i + "について少し長めに話した", 95, NOW + i)));
        }
        SharedExperienceMemory.PromptContext ctx = SharedExperienceMemory.assembleContext(recalls, 3, 240);
        assertEquals("at most 3 items", 3, ctx.memories().size());
        assertEquals(3, ctx.citedMemoryIds().size());
        assertEquals(3, ctx.text().split("\n").length);
        assertEquals(3, new java.util.LinkedHashSet<>(ctx.citedMemoryIds()).size());
        assertTrue("token estimate stays within budget", ctx.tokens() <= 240);
        assertEquals(CallBudget.estimateTokens(ctx.text()), ctx.tokens());
    }

    @Test public void contextNeverReturnsEmptyWhenFirstLineExceedsBudget() {
        SharedExperienceMemory.Recalled longHit = recalled(stored(7, SharedExperienceMemory.Kind.CONVERSATION, "c7",
                "[会話] " + "とても長い会話の要約がここに続く".repeat(12), 40, NOW));
        SharedExperienceMemory.PromptContext ctx = SharedExperienceMemory.assembleContext(List.of(longHit), 3, 16);
        assertFalse("first over-budget memory is clipped instead of dropped", ctx.text().isEmpty());
        assertTrue(ctx.tokens() <= 16);
        assertEquals(1, ctx.citedMemoryIds().size());
        assertEquals("[出典: entry:7]", ctx.citedMemoryIds().get(0));
        assertTrue("uncertain memory keeps its hedge even when clipped", ctx.text().contains("はっきりしないが（推測）"));
    }

    @Test public void emptyRecallYieldsEmptyContext() {
        SharedExperienceMemory.PromptContext ctx = SharedExperienceMemory.assembleContext(List.of(), 3, 240);
        assertTrue(ctx.text().isEmpty());
        assertEquals(0, ctx.tokens());
        assertTrue(ctx.citedMemoryIds().isEmpty());
        assertTrue(ctx.memories().isEmpty());
    }

    // ------------------------------------------------------------------ long-horizon naturalness

    @Test public void longHorizonRetentionDecaysMonotonicallyWithoutCollapsingUncertainty() {
        long[] days = {0, 30, 90, 365, 1095};
        double prev = Double.MAX_VALUE;
        for (long d : days) {
            double score = MemoryRetention.score(4, 80, true, 0, NOW, NOW + d * MemoryRetention.DAY_MS);
            assertTrue("score is bounded at day " + d, score >= 0.0 && score <= 1.5);
            assertTrue("score never increases with age at day " + d, score <= prev + 1e-9);
            prev = score;
        }
        double at30 = MemoryRetention.score(4, 80, true, 0, NOW, NOW + 30 * MemoryRetention.DAY_MS);
        double at1095 = MemoryRetention.score(4, 80, true, 0, NOW, NOW + 1095 * MemoryRetention.DAY_MS);
        assertTrue("a 3-year-old memory is retained more weakly than a 1-month-old one", at1095 < at30);
        assertTrue("fresh high-value memory is not auto-archived",
                !MemoryRetention.adaptiveShouldArchive(5, 95, true, 3, NOW, NOW + MemoryRetention.DAY_MS));
        assertTrue("old low-value memory is eligible for soft archive",
                MemoryRetention.adaptiveShouldArchive(1, 0, false, 0, NOW, NOW + 1095 * MemoryRetention.DAY_MS));
    }

    @Test public void uncertaintyHedgesStayExplicitAtEveryConfidenceBand() {
        assertEquals("はっきりしないが（推測） ", SharedExperienceMemory.uncertaintyPhrase(20));
        assertEquals("おそらく ", SharedExperienceMemory.uncertaintyPhrase(60));
        assertEquals("", SharedExperienceMemory.uncertaintyPhrase(80));

        SharedExperienceMemory.Recalled low = recalled(stored(11, SharedExperienceMemory.Kind.WEB_FINDING, "w11",
                "[Web] 灯台の記事を読んだ", 30, NOW));
        SharedExperienceMemory.Recalled medium = recalled(stored(12, SharedExperienceMemory.Kind.WEB_FINDING, "w12",
                "[Web] 古い塔の話を読んだ", 60, NOW));
        SharedExperienceMemory.Recalled high = recalled(stored(13, SharedExperienceMemory.Kind.WEB_FINDING, "w13",
                "[Web] 港の歴史を調べた", 90, NOW));
        SharedExperienceMemory.PromptContext ctx = SharedExperienceMemory.assembleContext(
                List.of(low, medium, high), 3, 240);
        assertTrue(ctx.text().contains("はっきりしないが（推測） [Web] 灯台の記事を読んだ"));
        assertTrue(ctx.text().contains("おそらく [Web] 古い塔の話を読んだ"));
        assertTrue(ctx.text().contains("[Web] 港の歴史を調べた"));
        assertFalse("high-confidence line is not hedged",
                ctx.text().contains("おそらく [Web] 港の歴史を調べた"));
        assertTrue("low-confidence memory is never promoted to a plain assertion",
                low.rendered().startsWith("[Web] はっきりしないが（推測） "));
    }

    // ------------------------------------------------------------------ prompt section packing

    @Test public void recallSectionDedupesAndNeverCutsALineInHalf() {
        List<Phase17Coordinator.RecallView> views = List.of(
                new Phase17Coordinator.RecallView(1, "灯台の記事を読んだ。", "w", "Web"),
                new Phase17Coordinator.RecallView(1, "灯台の記事を読んだ。", "w", "Web"),
                new Phase17Coordinator.RecallView(2, "灯台の記事を読んだ！", "w", "Web"),
                new Phase17Coordinator.RecallView(3, "別のゲームの話", "w", "ゲーム成功"));
        String header = "共有体験の記憶（参考・未確認、閲覧は同意ではない）:";
        String full = Phase17Coordinator.recallSection(views, header, 80, 600);
        assertTrue(full.startsWith(header));
        String[] lines = full.split("\n");
        assertEquals("header + 2 distinct lines", 3, lines.length);
        assertEquals("- [Web] 灯台の記事を読んだ。", lines[1]);
        assertEquals("- [ゲーム成功] 別のゲームの話", lines[2]);

        for (int cap = 1; cap <= full.length() + 5; cap++) {
            String packed = Phase17Coordinator.recallSection(views, header, 80, cap);
            assertTrue("cap is respected at " + cap, packed.length() <= Math.max(cap, header.length()));
            assertTrue("packed recall is always whole allowed lines", packed.isEmpty() || full.startsWith(packed));
        }
    }

    @Test public void joinSectionsDropsWholeTrailingSectionsInsteadOfMidLineCuts() {
        String recall = "共有体験の記憶:\n- [Web] 一つ目\n- [Web] 二つ目";
        String reflection = "直近の考察: 仮説";
        String all = Phase17Coordinator.joinSections(List.of(recall, reflection), 900);
        assertEquals(recall + "\n" + reflection, all);

        String dropped = Phase17Coordinator.joinSections(List.of(recall, reflection), recall.length() + 3);
        assertEquals("later section is dropped whole rather than clipped", recall, dropped);

        String section = "header\nline-one\nline-two";
        int secondNewline = section.indexOf('\n', section.indexOf('\n') + 1);
        String clipped = Phase17Coordinator.joinSections(List.of(section), secondNewline + 3);
        assertEquals("oversized leading section clips at its last complete line", "header\nline-one", clipped);

        String single = Phase17Coordinator.joinSections(List.of("abcdefghij"), 5);
        assertEquals("abcd…", single);
        assertTrue(Phase17Coordinator.joinSections(List.of("", "  "), 900).isEmpty());
    }

    @Test public void workScopedRecallNormalizesKeyLikeStoredMemoryKeys() {
        String title = "星降るアニメ 第3話";
        String scoped = Phase17Coordinator.recallWorkKey(title);
        assertEquals(MemoryKeys.workKey(title), scoped);
        assertEquals(MemoryKeys.workKey("星降るアニメ"), scoped);
        assertEquals("nearest stable key survives whitespace/case", Phase17Coordinator.recallWorkKey("  星降るアニメ  "), scoped);
        assertEquals("", Phase17Coordinator.recallWorkKey(null));
        assertEquals("", Phase17Coordinator.recallWorkKey("   "));
    }

    @Test public void scopedRecallPrioritizesCurrentWorkAndBoundsCrossWorkFallback() {
        List<Phase17Coordinator.RecallView> scoped = List.of(
                new Phase17Coordinator.RecallView(10, "灯台の約束の話を現在作品で確認した", "星降るアニメ", "会話"),
                new Phase17Coordinator.RecallView(11, "現在作品の二つ目の場面", "星降るアニメ", "会話"));
        List<Phase17Coordinator.RecallView> fallback = List.of(
                new Phase17Coordinator.RecallView(11, "現在作品の二つ目の場面", "星降るアニメ", "会話"),
                new Phase17Coordinator.RecallView(20, "灯台の約束の話を別作品でも確認した", "港の物語", "Web"),
                new Phase17Coordinator.RecallView(21, "灯台の約束の話を別作品でも確認した！", "港の物語", "Web"),
                new Phase17Coordinator.RecallView(22, "三つ目の関連する作品跨ぎ記憶", "海辺の物語", "Web"),
                new Phase17Coordinator.RecallView(23, "四つ目の関連する作品跨ぎ記憶", "山の物語", "Web"));

        List<Phase17Coordinator.RecallView> capped = Phase17Coordinator.mergeScopedRecall(scoped, fallback, 4);
        assertEquals(4, capped.size());
        assertEquals(10, capped.get(0).id());
        assertEquals(11, capped.get(1).id());
        assertEquals(20, capped.get(2).id());
        assertEquals(22, capped.get(3).id());
        assertEquals("current-work hits stay first", "星降るアニメ", capped.get(0).workKey());
        assertEquals("星降るアニメ", capped.get(1).workKey());
        assertTrue("duplicate ids and normalized duplicate texts are dropped",
                capped.stream().noneMatch(r -> r.id() == 21 || r.id() == 23));

        List<Phase17Coordinator.RecallView> scopedOnly = Phase17Coordinator.mergeScopedRecall(scoped, fallback, 2);
        assertEquals("scoped hits fill the cap before fallback", 2, scopedOnly.size());
        assertEquals(10, scopedOnly.get(0).id());
        assertEquals(11, scopedOnly.get(1).id());
        assertTrue(Phase17Coordinator.mergeScopedRecall(scoped, fallback, 0).isEmpty());
    }

    @Test public void scopedRecallWithNoCurrentWorkFallsBackToBoundedRelevantHits() {
        List<Phase17Coordinator.RecallView> fallback = List.of(
                new Phase17Coordinator.RecallView(30, "灯台の話", "港の物語", "Web"),
                new Phase17Coordinator.RecallView(31, "二つ目の話", "海辺の物語", "Web"),
                new Phase17Coordinator.RecallView(32, "三つ目の話", "山の物語", "Web"));
        List<Phase17Coordinator.RecallView> out = Phase17Coordinator.mergeScopedRecall(List.of(), fallback, 2);
        assertEquals(2, out.size());
        assertEquals(30, out.get(0).id());
        assertEquals(31, out.get(1).id());
    }

    @Test public void scopedFallbackPromptSectionsStayWithinExistingCaps() {
        List<Phase17Coordinator.RecallView> scoped = new ArrayList<>();
        for (int i = 0; i < 3; i++) {
            scoped.add(new Phase17Coordinator.RecallView(i + 1,
                    "現在作品の長い共有体験の要約その" + i + " " + "説明".repeat(90), "星降るアニメ", "会話"));
        }
        List<Phase17Coordinator.RecallView> fallback = List.of(new Phase17Coordinator.RecallView(9,
                "別作品の関連する共有体験 " + "詳細".repeat(90), "港の物語", "Web"));
        List<Phase17Coordinator.RecallView> merged = Phase17Coordinator.mergeScopedRecall(scoped, fallback, 4);
        String recall = Phase17Coordinator.recallSection(merged,
                "[共有体験の記憶（参考・未確認、閲覧は同意ではない）]", 90, 560);
        String context = Phase17Coordinator.joinSections(List.of(recall, "[性格: 落ち着いた相棒]"), 800);
        assertTrue("recall section stays within the 560-char cap", recall.length() <= 560);
        assertTrue("chat prompt context stays within the 800-char cap", context.length() <= 800);
        assertTrue(recall.contains("現在作品の長い共有体験"));
    }

    // ------------------------------------------------------------------ inside joke deletion / rejection

    @Test public void explicitJokeRejectionIsPermanentAcrossTime() {
        InsideJokeStateMachine jokes = new InsideJokeStateMachine();
        InsideJokeStateMachine.Joke seeded = jokes.seed("j1", "灯台ネタ", "workA", List.of("entry:10"), NOW);
        assertNotNull(seeded);
        assertEquals(InsideJokeStateMachine.State.REJECTED,
                jokes.feedback("j1", InsideJokeStateMachine.Feedback.EXPLICIT_REJECT, NOW + 1000));
        assertTrue(jokes.isBlocked("j1", "灯台ネタ", "workA", List.of("entry:10")));
        assertNull("rejected joke cannot be re-seeded", jokes.seed("j1", "灯台ネタ", "workA", List.of("entry:10"),
                NOW + 2 * InsideJokeStateMachine.DAY_MS));
        assertEquals(0.0, jokes.freshness("j1", NOW + 1000), 1e-9);
        assertEquals(1, jokes.rejections().size());

        long muchLater = NOW + 400 * InsideJokeStateMachine.DAY_MS;
        jokes.advance(muchLater);
        assertNull("markUsed refuses rejected jokes", jokes.markUsed("j1", muchLater));
        assertEquals(InsideJokeStateMachine.State.REJECTED, jokes.joke("j1").state);
        assertEquals(0.0, jokes.freshness("j1", muchLater), 1e-9);
    }

    @Test public void sourceDeletionTombstonesJokesPermanently() {
        InsideJokeStateMachine jokes = new InsideJokeStateMachine();
        assertNotNull(jokes.seed("j2", "合図ネタ", "workB", List.of("entry:20"), NOW));
        assertNotNull(jokes.seed("j3", "別ネタ", "workB", List.of("entry:20", "entry:21"), NOW));

        int changed = jokes.deleteSource("entry:20", NOW + 1000);
        assertEquals(2, changed);
        assertEquals(InsideJokeStateMachine.State.DELETED, jokes.joke("j2").state);
        assertFalse("joke with a surviving source keeps the deleted source only removed",
                jokes.joke("j3").sourceMemoryIds.contains("entry:20"));
        assertTrue(jokes.joke("j3").sourceMemoryIds.contains("entry:21"));
        assertEquals(0.0, jokes.freshness("j2", NOW + 1000), 1e-9);
        assertTrue(jokes.isBlocked("j2", "合図ネタ", "workB", List.of()));
        assertNull("deleted joke cannot be re-seeded", jokes.seed("j2", "合図ネタ", "workB", List.of("entry:30"),
                NOW + 10 * InsideJokeStateMachine.DAY_MS));

        long muchLater = NOW + 500 * InsideJokeStateMachine.DAY_MS;
        jokes.advance(muchLater);
        assertNull(jokes.markUsed("j2", muchLater));
        assertEquals(InsideJokeStateMachine.State.DELETED, jokes.joke("j2").state);
        assertEquals(0.0, jokes.freshness("j2", muchLater), 1e-9);
    }

    // ------------------------------------------------------------------ personality recompute

    @Test public void forgettingEvidenceRecomputesPersonalityFromRemainingEvents() {
        PersonalityEvolution p = new PersonalityEvolution();
        double basePref = p.preference("genre:mystery");
        double baseRel = p.relationship("familiarity");

        double afterPref = p.applyExperience("genre:mystery", 1.0, 1.0, "entry:10", NOW, null);
        p.recordRelationshipEvidence("familiarity", 0.05, "entry:10", NOW + 1);
        double afterRel = p.relationship("familiarity");
        assertTrue(afterPref > basePref);
        assertTrue(afterRel > baseRel);

        assertTrue(p.forgetEvidence("entry:10"));
        assertEquals(1, p.deletionRecomputes());
        assertEquals(basePref, p.preference("genre:mystery"), 1e-9);
        assertEquals(baseRel, p.relationship("familiarity"), 1e-9);
        assertTrue(p.events().isEmpty());
        assertFalse("second forget of the same evidence is an idempotent no-op", p.forgetEvidence("entry:10"));
        assertEquals(1, p.deletionRecomputes());

        double againPref = p.applyExperience("genre:mystery", 1.0, 1.0, "entry:20", NOW + 2, null);
        p.recordRelationshipEvidence("familiarity", 0.05, "entry:20", NOW + 3);
        PersonalityEvolution reloaded = new PersonalityEvolution();
        reloaded.loadEvents(p.events());
        assertEquals(againPref, reloaded.preference("genre:mystery"), 1e-9);
        assertEquals(p.relationship("familiarity"), reloaded.relationship("familiarity"), 1e-9);
        assertEquals(p.averageTraitDrift(), reloaded.averageTraitDrift(), 1e-9);
    }

    // ------------------------------------------------------------------ ledger no-resurrection

    @Test public void ledgerRefusesResurrectingDeletedDerivedMemory() {
        Phase16TestSupport.MemoryPersistence p = new Phase16TestSupport.MemoryPersistence();
        assertNotNull(UnifiedMemoryLedger.putDerived(p, "summary", "灯台の約束をまとめた要約",
                List.of("entry:10"), "workA", NOW, 70, false));
        UnifiedMemoryLedger.onEntryDeleted(p, 10, "灯台の約束", NOW + 1);
        assertTrue(UnifiedMemoryLedger.liveDerived(p, NOW + 10).isEmpty());

        assertNull("deleted entry source cannot be resurrected",
                UnifiedMemoryLedger.putDerived(p, "summary", "灯台の約束をまとめた要約",
                        List.of("entry:10"), "workA", NOW + 2, 70, false));
        assertNull("deleted derived text hash cannot be rescued by another source",
                UnifiedMemoryLedger.putDerived(p, "summary", "灯台の約束をまとめた要約",
                        List.of("entry:99"), "workA", NOW + 3, 70, false));
        assertNull("deleted entry id cannot back a new derived record",
                UnifiedMemoryLedger.putDerived(p, "joke", "復活しようとしたネタ",
                        List.of("entry:10"), "workA", NOW + 4, 50, false));
        assertTrue(UnifiedMemoryLedger.liveDerived(p, NOW + 20).isEmpty());
    }
}

package dev.engawa.dialogue;

import java.util.ArrayList;
import java.util.List;
import org.junit.Test;
import static org.junit.Assert.*;

public class MultiCharacterDialogueTest {
    private static final class Sink implements SpeechOutputAdapter {
        final List<DialogueEvent> events = new ArrayList<>();
        int cancelled = 0;
        public void present(DialogueEvent e) { events.add(e); }
        public void cancelGeneration(long g) { cancelled++; }
        public void cancelAll() {}
    }

    @Test public void parserPublishesOnlyCompleteRecordsAcrossChunks() {
        MultiSpeakerStreamParser p = new MultiSpeakerStreamParser(7, 3);
        String payload = "{\"v\":[[0,\"やった、勝てたね！\",1],[1,\"今の連携が効いたよ\",2]]}";
        List<DialogueEvent> got = new ArrayList<>();
        for (int i = 0; i < payload.length(); i += 3) got.addAll(p.feed(payload.substring(i, Math.min(payload.length(), i + 3))));
        assertEquals(2, got.size());
        assertEquals("A", got.get(0).speakerId()); assertEquals("やった、勝てたね！", got.get(0).text());
        assertEquals("tease", got.get(0).emotion()); assertEquals(7, got.get(0).generationId()); assertEquals(3, got.get(0).worldRevision());
        assertEquals("B", got.get(1).speakerId()); p.finish(); assertTrue(p.isDone());
    }

    @Test public void parserFailsClosedOnMalformedOrOversized() {
        for (String bad : new String[]{"{\"v\":[[2,\"x\",0]]}", "{\"v\":[[0,\"\",0]]}", "{\"v\":[[0,\"x\",99]]}", "{\"x\":1}"}) {
            MultiSpeakerStreamParser p = new MultiSpeakerStreamParser(1, 1);
            try { p.feed(bad); fail("accepted: " + bad); } catch (DialogueProtocolException expected) {}
        }
        MultiSpeakerStreamParser p = new MultiSpeakerStreamParser(1, 1);
        p.feed("{\"v\":[[0,\"ok\",0]");
        try { p.finish(); fail("incomplete accepted"); } catch (DialogueProtocolException expected) {}
    }

    @Test public void lookaheadDiscardsStaleExpiredAndInterruptible() {
        LookaheadQueue q = new LookaheadQueue();
        q.offer(new LookaheadQueue.Candidate(1, 1, 500, "A", "old", "neutral", "normal", true));
        q.offer(new LookaheadQueue.Candidate(1, 3, 5000, "B", "fresh", "tease", "high", true));
        LookaheadQueue.DiscardReport r = new LookaheadQueue.DiscardReport();
        List<LookaheadQueue.Candidate> out = q.poll(1000, 2, r);
        assertEquals(1, out.size()); assertEquals("fresh", out.get(0).text); assertEquals(1, r.total());
        assertEquals(1, q.onUserInterrupt(null)); assertEquals(0, q.size());
    }

    @Test public void replannerSafetyOverrides() {
        SemanticDeltaReplanner rep = new SemanticDeltaReplanner();
        SemanticDeltaReplanner.Delta interrupt = new SemanticDeltaReplanner.Delta(0.1, true, false, false, false, 0, 0.5, 0.5, 0, 0, 2, 0.8, 0, 0.2);
        assertEquals(SemanticDeltaReplanner.Action.REGENERATE_NOW, rep.decide(interrupt).action());
        SemanticDeltaReplanner.Delta quiet = new SemanticDeltaReplanner.Delta(0.05, false, false, false, false, 0.1, 0.1, 0.1, 0.8, 0, 2, 0.8, 0, 0.1);
        assertEquals(SemanticDeltaReplanner.Action.KEEP_ALL, rep.decide(quiet, SemanticDeltaReplanner.Action.REGENERATE_NOW).action());
        SemanticDeltaReplanner.Delta big = new SemanticDeltaReplanner.Delta(0.9, false, false, false, false, 0, 0.8, 0.8, 0, 0, 2, 0.8, 0, 0.7);
        assertEquals(SemanticDeltaReplanner.Action.REGENERATE_NOW, rep.decide(big, SemanticDeltaReplanner.Action.KEEP_ALL).action());
    }

    @Test public void relationshipBoundedAndReset() {
        ThreeEdgeRelationship rel = new ThreeEdgeRelationship();
        for (int i = 0; i < 100; i++) rel.apply("u_a", 0.5, 0.5, 0.5);
        assertTrue(rel.bounded()); assertEquals(1.0, rel.edge("u_a").trust, 0.0001);
        rel.edge("a_b").insideJokes.add("隠し通路の話");
        assertEquals(1, rel.forgetMatching("先週のゲームで隠し通路を見つけた"));
        rel.resetEdge("u_a"); assertEquals(0.5, rel.edge("u_a").trust, 0.0001);
    }

    @Test public void deletionConsentCorrectionPropagateToDerivedMemoryAndLookahead() {
        LookaheadQueue q = new LookaheadQueue();
        ThreeEdgeRelationship rel = new ThreeEdgeRelationship();
        DialogueMemoryStore mem = new DialogueMemoryStore(rel, q);
        assertTrue(mem.addSharedEvent("m1", "先週のゲームで隠し通路を見つけた"));
        assertTrue(mem.addSharedEvent("m2", "今日の紅茶は渋かった"));
        assertTrue(mem.addOpinionOrEmotion("A", "o1", "opinion", "隠し通路は面白い", List.of("m1")));
        assertTrue(mem.addSummary("s1", "隠し通路の要約", List.of("m1")));
        rel.edge("a_b").insideJokes.add("m1 隠し通路");
        q.offer(new LookaheadQueue.Candidate(1, 1, 999999, "A", "隠し通路の話、覚えてる？", "tease", "high", true));
        q.offer(new LookaheadQueue.Candidate(1, 1, 999999, "B", "紅茶の話をしよう", "neutral", "normal", true));
        assertTrue(mem.deleteMemory("m1") >= 2);
        assertEquals(0, mem.retrieve("隠し通路").size());
        assertFalse(mem.promptContext("隠し通路 ゲーム").contains("隠し通路"));
        assertEquals(1, mem.retrieve("紅茶").size());
        assertFalse(mem.containsEntry("o1")); assertFalse(mem.containsEntry("s1"));
        assertEquals(1, q.size());
        assertFalse(rel.edge("a_b").insideJokes.contains("m1 隠し通路"));
        // tombstone rejects resurrection
        assertFalse(mem.addSharedEvent("m1_again", "先週のゲームで隠し通路を見つけた"));
        // consent withdrawal clears all
        assertTrue(mem.withdrawConsent() >= 1); assertEquals(0, mem.retrieve("紅茶").size()); assertEquals(0, q.size());
    }

    @Test public void controllerSingleFlightReplanAndUserInterrupt() {
        Sink sink = new Sink();
        MultiCharacterDialogueController c = new MultiCharacterDialogueController(sink);
        c.beginGeneration(1);
        c.feed("{\"v\":[[0,\"やった、勝てたね！\",1]]}");
        c.finishGeneration(); assertEquals(1, sink.events.size());
        LookaheadQueue.Candidate cand = new LookaheadQueue.Candidate(2, 0, 999999, "B", "次はどうする？", "neutral", "normal", true);
        c.offerLookahead(cand);
        SemanticDeltaReplanner.Delta big = new SemanticDeltaReplanner.Delta(0.9, false, false, false, false, 0, 0.9, 0.8, 0, 0, 1, 0.8, 1, 0.8);
        SemanticDeltaReplanner.Decision d = c.onWorldDelta(big, SemanticDeltaReplanner.Action.KEEP_ALL);
        assertEquals(SemanticDeltaReplanner.Action.REGENERATE_NOW, d.action()); assertEquals(0, c.lookahead().size());
        c.beginGeneration(2); c.feed("{\"v\":[[0,\"?????\",0]");
        // overlapping generation cancels old one
        c.beginGeneration(3); assertTrue(sink.cancelled >= 1);
        c.offerLookahead(new LookaheadQueue.Candidate(3, c.worldRevision(), 999999, "A", "割り込み対応", "surprise", "normal", true));
        assertEquals(1, c.onUserInterrupt());
        c.stop();
    }

    @Test public void debugQualityStudentSeparatesGoodAndDegeneratePlansAndIsOptIn() {
        DialogueQualityStudent qs = new DialogueQualityStudent();
        String ctx = "近所の喫茶店で一息ついている。 店員がおすすめの季節限定スイーツを運んできた。 メニューに不思議な名前のパフェがある。 先週一緒に桜を見に行った。 世話好きで面倒見がよい。心配性だが、いざという時は頼れる。 感情派で共感力が高い。相手の気持ちを察して優しい言葉を選ぶ。";
        List<String> goodSp = List.of("A", "B", "A", "B", "A");
        List<String> goodTx = List.of("桜の季節にこんなパフェがあるの？", "見たことないけど、さわやかそうだよね。", "5日前の桜並木で一緒に写真も撮ったし…", "あそこは綺麗だったよね。", "このスイーツ、ちょっと試してみる？");
        List<String> badSp = List.of("A", "B", "A", "B", "A", "B", "A", "B");
        List<String> badTx = List.of("ゲーム終わった？", "うん。", "スタッフロール流れてる", "そう。", "静かな場所、苦手だった", "わかってる", "でも今日は…", "…");
        double goodScore = qs.score(goodSp, goodTx, ctx);
        double badScore = qs.score(badSp, badTx, ctx);
        assertTrue("good should outscore degenerate: " + goodScore + " vs " + badScore, goodScore > badScore + 0.5);
        assertTrue(goodScore >= DialogueQualityStudent.DEFAULT_THRESHOLD);
        assertTrue(badScore < DialogueQualityStudent.DEFAULT_THRESHOLD);
        Sink sink = new Sink();
        MultiCharacterDialogueController guarded = new MultiCharacterDialogueController(sink);
        guarded.enableDebugQualityStudent(qs);
        List<LookaheadQueue.Candidate> badGroup = new ArrayList<>();
        for (int i = 0; i < badSp.size(); i++) badGroup.add(new LookaheadQueue.Candidate(1, 0, 999999, badSp.get(i), badTx.get(i), "neutral", "normal", true));
        assertFalse(guarded.offerLookaheadGroupIfQuality(badGroup, ctx));
        assertEquals(0, guarded.lookahead().size());
        List<LookaheadQueue.Candidate> goodGroup = new ArrayList<>();
        for (int i = 0; i < goodSp.size(); i++) goodGroup.add(new LookaheadQueue.Candidate(1, 0, 999999, goodSp.get(i), goodTx.get(i), "neutral", "normal", true));
        assertTrue(guarded.offerLookaheadGroupIfQuality(goodGroup, ctx));
        assertEquals(goodSp.size(), guarded.lookahead().size());
        // default-off path remains unchanged: bad group is still offered when no quality student is enabled
        MultiCharacterDialogueController plain = new MultiCharacterDialogueController(new Sink());
        assertTrue(plain.offerLookaheadGroupIfQuality(badGroup, ctx));
        assertEquals(badSp.size(), plain.lookahead().size());
    }
}

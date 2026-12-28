package dev.engawa.dialogue;

import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import org.junit.Test;
import static org.junit.Assert.*;

public class A3ContinuousDialogueTest {
    private static final class Sink implements SpeechOutputAdapter {
        final List<DialogueEvent> events = new ArrayList<>();
        int cancels = 0;
        public void present(DialogueEvent e) { events.add(e); }
        public void cancelGeneration(long g) { cancels++; }
        public void cancelAll() {}
    }

    private static A3DialogueEvent ev(String speaker, String text, String kind, String emotion, String stance, boolean replyUser, Integer timing, String validity) {
        return new A3DialogueEvent(speaker, text, kind, emotion, stance, null, replyUser, timing, List.of(), validity,
                emotion != null, stance != null, timing != null, replyUser, validity != null, 1, 1);
    }

    @Test public void streamingParserHandlesUtf8ByteSplitsAndIncrementalEventsWithoutDefaults() {
        String json = "{\"events\":[{\"speaker\":\"B\",\"kind\":\"surprise\",\"text\":\"うわ、爆発した！\",\"emotion\":\"surprised\",\"timing_ms\":220,\"validity_condition\":\"爆発の話題が続く間\"},{\"speaker\":\"A\",\"kind\":\"backchannel\",\"text\":\"まだ平気！\",\"emotion\":null}]}";
        byte[] bytes = json.getBytes(StandardCharsets.UTF_8);
        A3StreamingDialogueParser p = new A3StreamingDialogueParser(7, 3);
        List<A3DialogueEvent> got = new ArrayList<>();
        // split at every byte (Japanese UTF-8 is 3 bytes per char; JSON object splits too)
        for (byte b : bytes) got.addAll(p.feed(new byte[]{b}));
        got.addAll(p.finish());
        assertEquals(2, got.size());
        assertEquals("B", got.get(0).speaker); assertEquals("うわ、爆発した！", got.get(0).text);
        assertTrue(got.get(0).emotionPresent); assertEquals("surprised", got.get(0).emotion);
        assertTrue(got.get(0).timingPresent); assertEquals(Integer.valueOf(220), got.get(0).modelTimingMs);
        assertTrue(got.get(0).validityPresent); assertFalse(got.get(0).replyToPresent);
        assertFalse(got.get(1).emotionPresent); assertNull(got.get(1).emotion);
        assertFalse(got.get(1).timingPresent); assertNull(got.get(1).modelTimingMs);
        // incremental: complete first event emitted before second object is complete
        A3StreamingDialogueParser p2 = new A3StreamingDialogueParser(1, 1);
        String firstOnly = "{\"events\":[{\"speaker\":\"A\",\"kind\":\"question\",\"text\":\"今の見た？\"}, {\"speaker\":\"B\",\"text\":\"途中";
        assertEquals(1, p2.feed(firstOnly.getBytes(StandardCharsets.UTF_8)).size());
    }

    @Test public void streamingParserFailsClosedOnMalformedTruncatedAndCancel() {
        A3StreamingDialogueParser p = new A3StreamingDialogueParser(1, 0);
        try { p.feed("{\"events\":[}".getBytes(StandardCharsets.UTF_8)); fail("malformed accepted"); }
        catch (DialogueProtocolException expected) { assertTrue(p.isFailed()); }
        assertTrue(p.feed("{\"events\":[]}".getBytes(StandardCharsets.UTF_8)).isEmpty());
        A3StreamingDialogueParser p2 = new A3StreamingDialogueParser(1, 0);
        p2.feed("{\"events\":[{\"speaker\":\"A\",\"text\":\"ok\",".getBytes(StandardCharsets.UTF_8));
        p2.cancel(); assertTrue(p2.isCancelled()); assertTrue(p2.finish().isEmpty()); assertTrue(p2.feed("}".getBytes(StandardCharsets.UTF_8)).isEmpty());
        A3StreamingDialogueParser p3 = new A3StreamingDialogueParser(1, 0);
        p3.feed("{\"events\":[{\"speaker\":\"A\",\"text\":\"ok\"}".getBytes(StandardCharsets.UTF_8));
        try { p3.finish(); fail("truncated accepted"); } catch (DialogueProtocolException expected) {}
        A3StreamingDialogueParser p4 = new A3StreamingDialogueParser(1, 0);
        try { p4.feed(new byte[]{(byte)0xff, (byte)0xfe}); fail("bad utf8 accepted"); } catch (DialogueProtocolException expected) {}
    }

    @Test public void sessionBuildsStatefulPromptWithoutExamplesAndRejectsDuplicates() {
        Sink sink = new Sink(); ThreeEdgeRelationship rel = new ThreeEdgeRelationship(); LookaheadQueue q = new LookaheadQueue();
        DialogueMemoryStore mem = new DialogueMemoryStore(rel, q);
        mem.addSharedEvent("m1", "前回は同じボスに三連敗した");
        mem.addSharedEvent("m2", "宝箱には靴下が入っているという内輪ネタ");
        A3ContinuousDialogueSession s = new A3ContinuousDialogueSession("明るく好奇心旺盛", "落ち着いて分析的", mem, rel, q, sink);
        s.setScene("ボス戦", "EXPLOSION", "トラックが爆発した");
        String p0 = s.buildPrompt(4);
        assertTrue(p0.contains("明るく好奇心旺盛")); assertTrue(p0.contains("落ち着いて分析的")); assertTrue(p0.contains("トラックが爆発した"));
        assertTrue(p0.contains("前回は同じボスに三連敗した")); assertTrue(p0.contains("宝箱には靴下")); assertTrue(p0.contains("【直近の会話履歴"));
        assertFalse(p0.contains("え、今の見た？")); assertFalse(p0.contains("見た見た、すごいな。"));
        List<A3DialogueEvent> accepted = s.applyGenerated(List.of(
                ev("B", "うわ、爆発したな！", "surprise", "surprised", "add", false, 220, "爆発の話題が続く間"),
                ev("A", "うわ、爆発したな！", "surprise", "surprised", "add", false, 200, "x"),
                ev("B", "まだHPは残ってるぞ", "tsukkomi", "concerned", "tease", false, null, "HPが残っている間")), 1);
        assertEquals(2, accepted.size()); assertEquals(1, s.duplicateRejectedCount()); assertEquals(2, s.undisplayedSize());
        A3ContinuousDialogueSession.Displayed d = s.displayNext(1000);
        assertNotNull(d); assertEquals("B", d.speaker); assertEquals(220, d.scheduledGapMs); assertEquals(1, sink.events.size()); assertEquals(1, s.historySize());
        String p1 = s.buildPrompt(2); assertTrue(p1.contains("うわ、爆発したな！")); assertTrue(p1.contains("まだHPは残ってるぞ"));
        s.onUserMessage("今のキャラ誰？");
        assertEquals(0, s.undisplayedSize()); // user interrupt discards undisplayed only
        String p2 = s.buildPrompt(3); assertTrue(p2.contains("今のキャラ誰？")); assertTrue(p2.contains("reply_to=\"user\""));
        // history remains immutable
        assertEquals(2, s.historySize()); // displayed + user message
    }

    @Test public void sessionScreenChangeReplanKeepsValidAndDeletesMemoryPropagation() {
        Sink sink = new Sink(); ThreeEdgeRelationship rel = new ThreeEdgeRelationship(); LookaheadQueue q = new LookaheadQueue();
        DialogueMemoryStore mem = new DialogueMemoryStore(rel, q);
        mem.addSharedEvent("m1", "前回の近道は落とし穴で失敗した");
        A3ContinuousDialogueSession s = new A3ContinuousDialogueSession("A", "B", mem, rel, q, sink);
        s.setScene("探索", "EXPLOSION", "トラックが爆発した");
        s.applyGenerated(List.of(
                ev("A", "トラックが爆発したな！", "surprise", "surprised", "add", false, 200, "EXPLOSIONの間"),
                ev("B", "次はどうなるかな", "observation", "curious", "add", false, 200, "話題が続く間"),
                ev("A", "まだ爆発の余波が続いてるぞ", "surprise", "surprised", "add", false, 200, "EXPLOSIONの間")), 1);
        A3ContinuousDialogueSession.Displayed first = s.displayNext(100);
        int historyAfterFirst = s.historySize();
        int dropped = s.onScreenEvent("POWERUP", "ボスがパワーアップした", 0.2);
        assertEquals(1, dropped); assertEquals(1, s.undisplayedSize()); assertEquals(historyAfterFirst, s.historySize());
        assertTrue(rel.bounded()); assertTrue(s.worldRevision() >= 1);
        // memory deletion clears undisplayed and does not retrieve deleted memory
        int removed = s.deleteMemory("m1");
        assertTrue(removed >= 1); assertEquals(0, s.undisplayedSize());
        assertTrue(mem.retrieve("落とし穴").isEmpty()); assertFalse(mem.containsEntry("m1"));
        assertFalse(s.buildPrompt(2).contains("前回の近道は落とし穴で失敗した"));
    }

    @Test public void controllerSessionSharesSingleMemoryAndIsOptIn() {
        Sink sink = new Sink();
        MultiCharacterDialogueController c = new MultiCharacterDialogueController(sink);
        assertNull(c.a3SessionOrNull());
        A3ContinuousDialogueSession s = c.a3Session("A", "B");
        assertNotNull(c.a3SessionOrNull()); assertSame(s, c.a3Session("別A", "別B"));
        assertSame(c.memory(), s.memory()); assertSame(c.relationship(), s.relationship());
        assertTrue(s.applyGenerated(List.of(ev("A", "こんにちは！", "topic_intro", "happy", "add", false, 200, null)), 1).size() == 1);
        assertNotNull(s.displayNext(10));
    }
}

package dev.engawa.dialogue;

import static org.junit.Assert.*;

import java.util.List;
import org.junit.Test;

/**
 * Host-JVM parity checks for the Stage A7.2 pure-Java dialogue candidates
 * (incremental parser, format parser, user-turn arbiter, display scheduler).
 */
public class A72RuntimeParityTest {
    @Test
    public void formatParsersAcceptAllSupportedShapes() {
        var pipe = A72FormatParser.parseOutput("A|やあ\nB|どうも\n", "duo", "pipe");
        assertTrue(pipe.strictParse);
        assertEquals(2, pipe.lines.size());
        assertEquals("やあ", pipe.lines.get(0).text);

        var quote = A72FormatParser.parseOutput("A「やあ」\nB「どうも」", "duo", "quote");
        assertTrue(quote.strictParse);
        assertEquals("A", quote.lines.get(0).speaker);

        var compact = A72FormatParser.parseOutput("{\"l\":[{\"s\":\"A\",\"t\":\"やあ\"}]}", "single", "json_compact");
        assertTrue(compact.strictParse);
        assertEquals(1, compact.lines.size());

        var ndjson = A72FormatParser.parseOutput("{\"s\":\"A\",\"t\":\"やあ\"}\n{\"s\":\"B\",\"t\":\"どうも\"}\n", "duo", "ndjson");
        assertTrue(ndjson.strictParse);
        assertEquals(2, ndjson.lines.size());

        var end = A72FormatParser.parseOutput("A|やあ\nEND\n", "single", "stream_end");
        assertTrue(end.strictParse);

        var invalid = A72FormatParser.parseOutput("B|だめ\n", "single", "pipe");
        assertFalse(invalid.strictParse);
    }

    @Test
    public void incrementalParserEmitsOnlyCompleteLines() {
        A72IncrementalParser inc = new A72IncrementalParser("pipe", "duo");
        assertTrue(inc.feed("A|や").isEmpty());
        List<A7DialogueParser.DialogueLine> first = inc.feed("あ\nB|どう");
        assertEquals(1, first.size());
        assertEquals("やあ", first.get(0).text);
        List<A7DialogueParser.DialogueLine> second = inc.feed("も\n");
        assertEquals(1, second.size());
        assertEquals("どうも", second.get(0).text);

        A72IncrementalParser single = new A72IncrementalParser("pipe", "single");
        single.feed("B|だめ\n");
        assertTrue(single.lines.isEmpty());
        assertNotNull(single.error);

        A72IncrementalParser end = new A72IncrementalParser("stream_end", "duo");
        end.feed("A|やあ\nEND\n");
        assertEquals(1, end.lines.size());
        assertTrue(end.done);
    }

    @Test
    public void userArbiterPrioritizesStopAndDirectQuestions() {
        A72UserArbiter arb = new A72UserArbiter();
        assertEquals("stop_request", arb.classify("やめて"));
        var stop = arb.decide("やめて");
        assertEquals("P0", stop.priority);
        assertEquals("acknowledge_stop", stop.action);
        assertTrue(stop.respondRequired);
        assertTrue(stop.cancelPrefetch);
        assertTrue(stop.stopConversation);
        assertEquals(100, stop.deadlineMs);

        var question = arb.decide("これは何？");
        assertEquals("direct_question", question.userType);
        assertEquals("P1", question.priority);
        assertEquals("respond_now", question.action);
        assertTrue(question.cancelPrefetch);

        var ambient = arb.decide("友達が何か言ってる");
        assertEquals("FILTERED", ambient.priority);
        assertTrue(ambient.suppressApiCall);
        assertFalse(ambient.respondRequired);
    }

    @Test
    public void displaySchedulerGapBoundsPlanAndCancel() {
        assertEquals(150L, A7DisplayScheduler.gapForText(""));
        assertEquals(600L, A7DisplayScheduler.gapForText("あ".repeat(100)));
        assertEquals(360L, A7DisplayScheduler.gapForText("あ".repeat(20)));

        var planned = A7DisplayScheduler.plan(List.of(
                new A7DialogueParser.DialogueLine("A", "これ、絶対いけますって"),
                new A7DialogueParser.DialogueLine("B", "前も聞いた")), 1000L);
        assertEquals(2, planned.size());
        assertEquals(1000L, planned.get(0).displayAtMs);
        assertEquals(1000L + A7DisplayScheduler.gapForText("これ、絶対いけますって"), planned.get(1).displayAtMs);

        assertFalse(A7DisplayScheduler.shouldCancelPrefetch(0.4, false));
        assertTrue(A7DisplayScheduler.shouldCancelPrefetch(0.6, false));
        assertTrue(A7DisplayScheduler.shouldCancelPrefetch(0.1, true));
    }
}

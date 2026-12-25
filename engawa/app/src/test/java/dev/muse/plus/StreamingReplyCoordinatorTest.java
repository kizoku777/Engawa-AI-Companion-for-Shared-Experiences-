package dev.muse.plus;

import static org.junit.Assert.*;

import java.util.ArrayList;
import java.util.List;
import org.junit.Test;

public class StreamingReplyCoordinatorTest {
    private static final class FakeOutput implements SpeechOutput {
        final List<String> spoken = new ArrayList<>();
        final List<Runnable> finishes = new ArrayList<>();
        int stops = 0;
        boolean accept = true;

        @Override public boolean speak(String text, boolean offline, Runnable finished) {
            spoken.add(text);
            finishes.add(finished);
            return accept;
        }

        @Override public void stop() { stops++; }

        void finish(int index) { finishes.get(index).run(); }
    }

    @Test
    public void firstSentenceSpeaksWhileRestIsStillStreaming() {
        FakeOutput out = new FakeOutput();
        StreamingReplyCoordinator c = new StreamingReplyCoordinator(out, () -> true);
        c.begin();
        c.feed("こんにちは。");
        assertEquals(List.of("こんにちは。"), out.spoken);
        assertTrue(c.isSpeaking());
        assertFalse(c.isCompleted());

        c.feed("こんにちは。今日は");
        assertEquals("partial text without a terminator must stay buffered", 1, out.spoken.size());
        c.feed("こんにちは。今日はいい天気");
        c.complete("こんにちは。今日はいい天気ですね。");
        assertEquals("second sentence waits for the first to finish", 1, out.spoken.size());
        assertTrue(c.isCompleted());

        out.finish(0);
        assertEquals(List.of("こんにちは。", "今日はいい天気ですね。"), out.spoken);
        out.finish(1);
        assertFalse(c.isSpeaking());
        assertEquals(2, c.finishedCount());
        assertEquals(2, c.queuedCount());
    }

    @Test
    public void stopDropsQueueAndIgnoresLateFinishedCallback() {
        FakeOutput out = new FakeOutput();
        StreamingReplyCoordinator c = new StreamingReplyCoordinator(out, () -> true);
        c.begin();
        c.feed("一つ目です。二つ目です。");
        assertEquals("only the first segment is speaking", 1, out.spoken.size());
        assertEquals("second segment waits in queue", 1, c.pendingSegments());

        c.stop();
        assertEquals(1, out.stops);
        c.feed("三つ目です。");
        assertEquals("no speech after stop until a new begin()", 1, out.spoken.size());

        out.finish(0);
        assertEquals("late callback from the cancelled epoch must be ignored", 1, out.spoken.size());
        assertEquals(0, c.pendingSegments());
    }

    @Test
    public void newEpochIsolatedFromPreviousCallbacks() {
        FakeOutput out = new FakeOutput();
        StreamingReplyCoordinator c = new StreamingReplyCoordinator(out, () -> true);
        c.begin();
        c.feed("古い文です。");
        assertEquals(1, out.spoken.size());

        c.begin();
        c.feed("新しい文です。");
        assertEquals(2, out.spoken.size());
        assertEquals("新しい文です。", out.spoken.get(1));

        out.finish(0); // stale generation
        assertTrue("new epoch must still be speaking", c.isSpeaking());
        out.finish(1);
        assertFalse(c.isSpeaking());
    }

    @Test
    public void closingQuoteAndMultipleTerminatorsStayWithSegment() {
        FakeOutput out = new FakeOutput();
        StreamingReplyCoordinator c = new StreamingReplyCoordinator(out, () -> true);
        c.begin();
        c.feed("「行きます。」次！？");
        assertEquals(List.of("「行きます。」"), out.spoken);
        out.finish(0);
        assertEquals(List.of("「行きます。」", "次！？"), out.spoken);
    }

    @Test
    public void longClauseWithoutTerminatorIsSoftSplitAtCommaForLowLatency() {
        FakeOutput out = new FakeOutput();
        StreamingReplyCoordinator c = new StreamingReplyCoordinator(out, () -> true);
        c.begin();
        String clause = "あ".repeat(20) + "、";
        c.feed(clause + "い".repeat(40));
        assertEquals(1, out.spoken.size());
        assertEquals(clause, out.spoken.get(0));
        assertTrue("remainder stays buffered until a terminator or completion", c.bufferedChars() > 0);
    }

    @Test
    public void rewrittenFinalGuardDoesNotRepeatAlreadySpokenPrefix() {
        FakeOutput out = new FakeOutput();
        StreamingReplyCoordinator c = new StreamingReplyCoordinator(out, () -> true);
        c.begin();
        c.feed("こんにちは。続き");
        out.finish(0);
        c.complete("言い換えました。");
        assertEquals(List.of("こんにちは。", "続き"), out.spoken);
    }

    @Test
    public void rejectedSpeakAdvancesToNextQueuedSegment() {
        FakeOutput out = new FakeOutput();
        out.accept = false;
        StreamingReplyCoordinator c = new StreamingReplyCoordinator(out, () -> true);
        c.begin();
        c.feed("だめ。次。");
        assertEquals(2, out.spoken.size());
        assertFalse(c.isSpeaking());
    }

    @Test
    public void flagResolverFailsClosedInReleaseBuilds() {
        assertFalse(RealtimeSpeechFlags.resolveStreamingTts(false, true));
        assertFalse(RealtimeSpeechFlags.resolveStreamingTts(true, false));
        assertTrue(RealtimeSpeechFlags.resolveStreamingTts(true, true));
    }
}

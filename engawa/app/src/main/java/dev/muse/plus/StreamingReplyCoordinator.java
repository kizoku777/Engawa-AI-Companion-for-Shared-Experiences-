package dev.muse.plus;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.List;
import java.util.function.BooleanSupplier;

/**
 * Real-time streaming reply coordinator (pure Java, zero paid API calls).
 *
 * <p>Splits the accumulated partial answer from {@code Ai.run} into speakable sentence segments and
 * feeds them to the existing {@link SpeechOutput} one at a time. The first sentence starts playing
 * while the rest of the answer is still being generated, instead of waiting for the final answer
 * and flushing the whole text at once.</p>
 *
 * <p>All state is guarded by the monitor. A monotonically increasing generation invalidates
 * queued sentences and late {@code finished} callbacks after {@link #stop()}, so an interrupted
 * reply never speaks again and a new reply cannot collide with an old one.</p>
 */
final class StreamingReplyCoordinator {
    /** Soft cap to keep first-audio latency low even for long clauses without punctuation. */
    static final int MAX_SEGMENT_CHARS = 48;
    static final int MIN_SEGMENT_CHARS = 1;

    interface Listener {
        void onSegmentQueued(int index, String text);
        void onSegmentStarted(int index, String text);
        void onSegmentFinished(int index, String text);
        void onInterrupted(int generation);
    }

    private static final Listener NOOP = new Listener() {
        @Override public void onSegmentQueued(int index, String text) {}
        @Override public void onSegmentStarted(int index, String text) {}
        @Override public void onSegmentFinished(int index, String text) {}
        @Override public void onInterrupted(int generation) {}
    };

    private final SpeechOutput output;
    private final BooleanSupplier offline;
    private final Listener listener;
    private final StringBuilder pending = new StringBuilder();
    private final ArrayDeque<String> queue = new ArrayDeque<>();
    private String lastPartial = "";
    private int generation;
    private int queuedCount;
    private int startedCount;
    private int finishedCount;
    private boolean active;
    private boolean speaking;
    private boolean completed;
    private boolean pumping;

    StreamingReplyCoordinator(SpeechOutput output, BooleanSupplier offline) {
        this(output, offline, NOOP);
    }

    StreamingReplyCoordinator(SpeechOutput output, BooleanSupplier offline, Listener listener) {
        if (output == null) throw new IllegalArgumentException("output");
        this.output = output;
        this.offline = offline == null ? () -> true : offline;
        this.listener = listener == null ? NOOP : listener;
    }

    /** Starts a fresh reply epoch, discarding any queued or pending text from the previous one. */
    synchronized void begin() {
        generation++;
        pending.setLength(0);
        queue.clear();
        lastPartial = "";
        queuedCount = 0;
        startedCount = 0;
        finishedCount = 0;
        speaking = false;
        completed = false;
        active = true;
    }

    /** Feeds the accumulated partial text (same value that the UI displays). */
    synchronized void feed(String accumulated) {
        if (!active || completed || accumulated == null || accumulated.isEmpty()) return;
        String next = accumulated;
        if (next.equals(lastPartial)) return;
        String delta;
        if (next.startsWith(lastPartial)) {
            delta = next.substring(lastPartial.length());
        } else if (lastPartial.startsWith(next)) {
            // Rare: provider corrected/truncated a partial. Wait for the next consistent chunk.
            return;
        } else {
            // Provider rewrote earlier characters; only consume the unseen tail to avoid repeating speech.
            int common = commonPrefixLength(lastPartial, next);
            delta = next.substring(common);
        }
        lastPartial = next;
        if (delta.isEmpty()) return;
        pending.append(delta);
        enqueue(drain(false));
        pump();
    }

    /**
     * Finalizes the reply with the final answer text. Any remaining buffered text is spoken as the
     * last segment. If {@code finalText} only extends the streamed partial, the added tail is spoken;
     * if a post-processing guard rewrote earlier text, the already-spoken prefix is never repeated.
     */
    synchronized void complete(String finalText) {
        if (!active || completed) return;
        String text = finalText == null ? "" : finalText;
        if (!text.isEmpty()) {
            if (text.startsWith(lastPartial)) {
                String tail = text.substring(lastPartial.length());
                lastPartial = text;
                if (!tail.isEmpty()) pending.append(tail);
            } else if (lastPartial.isEmpty()) {
                lastPartial = text;
                pending.append(text);
            } else if (text.length() > lastPartial.length() && text.startsWith(lastPartial)) {
                String tail = text.substring(lastPartial.length());
                lastPartial = text;
                pending.append(tail);
            }
        }
        completed = true;
        enqueue(drain(true));
        pump();
    }

    /** Cancels everything for the current epoch and stops the active utterance. */
    synchronized void stop() {
        generation++;
        pending.setLength(0);
        queue.clear();
        lastPartial = "";
        speaking = false;
        completed = false;
        active = false;
        output.stop();
        listener.onInterrupted(generation);
    }

    synchronized boolean isSpeaking() { return speaking; }
    synchronized boolean isCompleted() { return completed; }
    synchronized int queuedCount() { return queuedCount; }
    synchronized int startedCount() { return startedCount; }
    synchronized int finishedCount() { return finishedCount; }
    synchronized int pendingSegments() { return queue.size(); }
    synchronized int generation() { return generation; }

    /** Number of pending characters not yet assigned to a segment (test/diagnostic helper). */
    synchronized int bufferedChars() { return pending.length(); }

    private void enqueue(List<String> segments) {
        int gen = generation;
        for (String segment : segments) {
            if (segment == null || segment.isBlank()) continue;
            queue.addLast(segment);
            queuedCount++;
            listener.onSegmentQueued(queuedCount - 1, segment);
        }
        if (gen != generation) queue.clear();
    }

    private void pump() {
        if (pumping) return;
        pumping = true;
        try {
            while (!speaking && !queue.isEmpty()) {
                final String segment = queue.pollFirst();
                final int gen = generation;
                final int index = startedCount;
                speaking = true;
                startedCount++;
                listener.onSegmentStarted(index, segment);
                boolean accepted;
                try {
                    accepted = output.speak(segment, offline.getAsBoolean(), () -> onFinished(gen, index, segment));
                } catch (RuntimeException failure) {
                    accepted = false;
                }
                if (!accepted) {
                    if (gen == generation) {
                        speaking = false;
                        listener.onSegmentFinished(index, segment);
                    }
                }
            }
        } finally {
            pumping = false;
        }
    }

    private void onFinished(int gen, int index, String segment) {
        synchronized (this) {
            if (gen != generation) return;
            if (!speaking) return;
            speaking = false;
            finishedCount++;
            listener.onSegmentFinished(index, segment);
            pump();
        }
    }

    /**
     * Extracts complete sentence segments from buffered streamed text.
     * Sentence terminators are 。！？!? and newlines; a closing quote/bracket right after a terminator
     * is kept with its sentence. On {@code finalChunk} all remaining text is emitted.
     */
    private List<String> drain(boolean finalChunk) {
        List<String> out = new ArrayList<>();
        while (true) {
            String text = pending.toString();
            if (text.isEmpty()) break;
            int boundary = findBoundary(text);
            if (boundary < 0) {
                if (finalChunk) {
                    emit(out, text);
                    pending.setLength(0);
                    break;
                }
                if (text.length() > MAX_SEGMENT_CHARS) {
                    int cut = chooseSoftCut(text, MAX_SEGMENT_CHARS);
                    emit(out, text.substring(0, cut));
                    pending.delete(0, cut);
                    continue;
                }
                break;
            }
            int end = consumeBoundary(text, boundary);
            emit(out, text.substring(0, end));
            pending.delete(0, end);
        }
        return out;
    }

    private void emit(List<String> out, String raw) {
        String segment = raw.strip();
        if (segment.length() < MIN_SEGMENT_CHARS) return;
        if (segment.chars().allMatch(c -> !Character.isLetterOrDigit(c))) return;
        out.add(segment);
    }

    private static int findBoundary(String text) {
        for (int i = 0; i < text.length(); i++) {
            char c = text.charAt(i);
            if (c == '。' || c == '！' || c == '？' || c == '!' || c == '?' || c == '\n') {
                return i;
            }
        }
        return -1;
    }

    private static int consumeBoundary(String text, int boundary) {
        int end = boundary + 1;
        while (end < text.length() && isClosing(text.charAt(end))) end++;
        // Include a contiguous run of terminators (e.g. "！？" or "……").
        while (end < text.length() && isTerminator(text.charAt(end))) end++;
        return end;
    }

    private static boolean isTerminator(char c) {
        return c == '。' || c == '！' || c == '？' || c == '!' || c == '?' || c == '\n';
    }

    private static boolean isClosing(char c) {
        return c == '」' || c == '』' || c == '）' || c == ')' || c == '】' || c == '”' || c == '"';
    }

    private static int chooseSoftCut(String text, int max) {
        int limit = Math.min(max, text.length());
        for (int i = limit - 1; i >= 1; i--) {
            char c = text.charAt(i);
            if (c == '、' || c == ',' || c == ' ' || c == '　' || c == '：' || c == ':') {
                return i + 1;
            }
        }
        return limit;
    }

    private static int commonPrefixLength(String a, String b) {
        int n = Math.min(a.length(), b.length());
        int i = 0;
        while (i < n && a.charAt(i) == b.charAt(i)) i++;
        return i;
    }
}

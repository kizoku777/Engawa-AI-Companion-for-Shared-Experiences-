package dev.muse.plus;

import java.util.Arrays;

/**
 * Mono 16 kHz utterance buffer. A half-second quiet tail closes a phrase. Only hard cuts overlap.
 *
 * <p>Phase 1.2: maintains a 250 ms (4,000-sample) pre-roll ring for 250 ms capture blocks so speech
 * onset is not clipped when VAD transitions {@code false -> true}, validates explicit {@code validLength}
 * for pooled/partial buffers, and keeps exact legacy behavior for 1-second blocks.</p>
 */
final class PhraseBuffer {
    static final int RATE = 16000;
    static final int PRE_ROLL_SAMPLES = RATE / 4; // 250 ms
    private static final int OVERLAP = 6400;
    private final short[] samples = new short[8 * RATE];
    private final short[] preRoll = new short[PRE_ROLL_SAMPLES];
    private int preRollLen;
    private int used, quiet, fresh;

    void reset() {
        Arrays.fill(samples, 0, used, (short) 0);
        Arrays.fill(preRoll, (short) 0);
        preRollLen = 0;
        used = 0;
        quiet = 0;
        fresh = 0;
    }

    short[] push(short[] block, boolean active) {
        return push(block, block == null ? 0 : block.length, active, false);
    }

    short[] push(short[] block, boolean active, boolean loaded) {
        return push(block, block == null ? 0 : block.length, active, loaded);
    }

    short[] push(short[] block, int validLength, boolean active, boolean loaded) {
        if (block == null || validLength <= 0 || validLength > block.length) {
            throw new IllegalArgumentException("invalid pcm block length");
        }
        boolean legacyOneSecond = validLength == RATE;
        if (!legacyOneSecond && validLength > RATE / 2) {
            throw new IllegalArgumentException("unsupported block length: " + validLength);
        }

        if (!active && fresh == 0) {
            // Keep the most recent 250 ms for 250 ms capture blocks so speech onset is preserved.
            if (!legacyOneSecond) {
                int copyLen = Math.min(validLength, PRE_ROLL_SAMPLES);
                int srcOff = validLength - copyLen;
                System.arraycopy(block, srcOff, preRoll, 0, copyLen);
                preRollLen = copyLen;
            } else {
                preRollLen = 0;
            }
            used = 0;
            quiet = 0;
            return null;
        }

        int maxSamples = (loaded ? 6 : 8) * RATE;
        if (active && fresh == 0 && !legacyOneSecond && preRollLen > 0) {
            int prepend = Math.min(preRollLen, Math.max(0, maxSamples - validLength));
            if (prepend > 0) {
                System.arraycopy(preRoll, preRollLen - prepend, samples, 0, prepend);
                used = prepend;
            }
            preRollLen = 0;
        }

        if (used + validLength > samples.length) {
            int flushLen = used;
            var result = Arrays.copyOf(samples, flushLen);
            int keep = active ? Math.min(OVERLAP, flushLen) : 0;
            System.arraycopy(samples, flushLen - keep, samples, 0, keep);
            Arrays.fill(samples, keep, flushLen, (short) 0);
            used = keep;
            fresh = 0;
            quiet = 0;
            System.arraycopy(block, 0, samples, used, Math.min(validLength, samples.length - used));
            used += Math.min(validLength, samples.length - used);
            if (active) fresh += validLength;
            return result;
        }

        System.arraycopy(block, 0, samples, used, validLength);
        used += validLength;
        if (active) {
            quiet = 0;
            fresh += validLength;
        } else {
            quiet += validLength;
        }
        if (quiet < RATE / 2 && used + validLength <= maxSamples) return null;

        var result = Arrays.copyOf(samples, used);
        int keep = active ? Math.min(OVERLAP, used) : 0;
        System.arraycopy(samples, used - keep, samples, 0, keep);
        Arrays.fill(samples, keep, used, (short) 0);
        used = keep;
        fresh = quiet = 0;
        return result;
    }
}

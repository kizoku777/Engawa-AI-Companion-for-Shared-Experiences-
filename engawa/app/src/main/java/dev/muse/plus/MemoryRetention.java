package dev.muse.plus;

/**
 * Lightweight retention scoring for optional automatic forgetting. Automatic forgetting only marks a
 * row {@code archived=1} (soft, still visible/exportable, never a user-visible deletion). Explicit
 * user deletion always physically deletes/tombstones rows, including pinned ones, and never calls
 * this policy.
 *
 * <p>Policies follow the Phase 16 comparison: CURRENT (no auto archive), LRU (capacity), FIXED_TTL
 * (age), ADAPTIVE (power-law retention + importance/confidence/source + bounded rehearsal) and
 * HIERARCHICAL (adaptive + digest summaries). The weights are small deterministic constants; no
 * LLM/API/GPU or user data is involved.</p>
 */
final class MemoryRetention {
    enum Policy { CURRENT, LRU, FIXED_TTL, ADAPTIVE, HIERARCHICAL }

    static final long DAY_MS = 86_400_000L;
    static final double ADAPTIVE_THRESHOLD = 0.30;
    static final int DEFAULT_TTL_DAYS = 30;

    private MemoryRetention() {}

    static double retentionPower(double ageDays) {
        return Math.pow(1.0 + Math.max(0, ageDays) / 30.0, -0.7);
    }

    static double score(int weight, int confidence, boolean userSource, int retrievalCount,
                        long updated, long now) {
        double ageDays = updated <= 0 ? 0 : Math.max(0, (now - updated) / (double) DAY_MS);
        double retention = retentionPower(ageDays);
        double importance = Math.max(1, Math.min(5, weight)) / 5.0;
        double conf = Math.max(0, Math.min(100, confidence)) / 100.0;
        double rehearsal = Math.min(1.65, 1.0 + 0.18 * Math.log1p(Math.max(0, retrievalCount)));
        double rehearsalNorm = (rehearsal - 1.0) / 0.65;
        return 0.34 * retention + 0.22 * importance + 0.16 * conf
                + 0.12 * (userSource ? 1.0 : 0.0) + 0.10 * rehearsalNorm
                + 0.06 * (1.0 - Math.min(1.0, ageDays / 3650.0));
    }

    static boolean adaptiveShouldArchive(int weight, int confidence, boolean userSource, int retrievalCount,
                                         long updated, long now) {
        return score(weight, confidence, userSource, retrievalCount, updated, now) < ADAPTIVE_THRESHOLD;
    }
}

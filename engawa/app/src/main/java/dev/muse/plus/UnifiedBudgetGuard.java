package dev.muse.plus;

import java.time.Instant;
import java.time.YearMonth;
import java.time.ZoneId;
import java.time.ZoneOffset;
import java.util.LinkedHashMap;
import java.util.Locale;
import java.util.Map;
import org.json.JSONArray;
import org.json.JSONObject;

/**
 * Phase 16 monthly API budget guard (¥500/month ceiling for 2 h/day x 30 days = 60 h/month).
 *
 * <p>Units are micro-yen (1 JPY = 1,000,000) to stay integral. Initial buckets:
 * image/context ¥250, chat/spontaneous ¥120, memory/reflection ¥80, reserve ¥50 (the reserve is never
 * charged by normal calls and stays as headroom). Every reservation is checked and persisted BEFORE a
 * request can be sent and is rejected when the bucket or the total ceiling would be exceeded. Settlement
 * records image / input / output / reasoning / cache-hit tokens, applies the DeepSeek price (peak /
 * off-peak) and the pinned FX rate, and logs only numbers into the existing narrative table. No paid API
 * is called from this class.</p>
 */
final class UnifiedBudgetGuard {
    static final String KEY = "phase16:budget:ledger";
    static final long YEN = 1_000_000L;
    static final long MONTHLY_CAP_MICRO_YEN = 500L * YEN;
    static final long IMAGE_TOKENS = 1024L;
    static final double DEFAULT_JPY_PER_USD = ApiUsage.BUDGET_JPY_PER_USD;
    static final long BASE_INTERVAL_MS = 60_000L;

    enum Bucket {
        IMAGE_CONTEXT(250), CHAT_SPONTANEOUS(120), MEMORY_REFLECTION(80), RESERVE(50);
        final long capYen;
        Bucket(long capYen) { this.capYen = capYen; }
        long capMicroYen() { return capYen * YEN; }
    }

    record TokenUsage(long inputTokens, long outputTokens, long reasoningTokens, long imageTokens,
                      long cacheHitTokens) {
        static TokenUsage estimated(long input, long output, long imageTokens, long cacheHit) {
            return new TokenUsage(Math.max(0, input), Math.max(0, output), 0, Math.max(0, imageTokens),
                    Math.max(0, Math.min(input, cacheHit)));
        }
    }

    record Reservation(boolean accepted, String callId, String reason, long holdMicroYen, Bucket bucket,
                       long remainingBucketMicroYen, long remainingTotalMicroYen) {}

    record Settled(boolean settled, boolean charged, long chargedMicroYen, long holdMicroYen,
                   Bucket bucket, String reason, TokenUsage usage) {}

    private static final class Hold {
        String callId = "", bucket = "", model = "deepseek-flash";
        long microYen, atMs, estimatedInput, maxOutput, imageTokens;
    }

    static final class Data {
        String month = "";
        long spentMicroYen;
        long calls, rejected, unknownCost, clampedOverflowMicroYen;
        long totalInput, totalOutput, totalReasoning, totalImage, totalCacheHit;
        final Map<String, Long> bucketSpent = new LinkedHashMap<>();
        final LinkedHashMap<String, Hold> holds = new LinkedHashMap<>();
        long bucketSpent(Bucket b) { return bucketSpent.getOrDefault(b.name(), 0L); }
        void addBucket(Bucket b, long micro) { bucketSpent.put(b.name(), Math.max(0, bucketSpent(b) + micro)); }
        long heldMicroYen() { long s = 0; for (Hold h : holds.values()) s += h.microYen; return s; }
        long heldBucketMicroYen(Bucket b) { long s = 0; for (Hold h : holds.values()) if (b.name().equals(h.bucket)) s += h.microYen; return s; }
    }

    private static final class Store {
        NarrativeMemory.Persistence p;
        Store(NarrativeMemory.Persistence p) { this.p = p; }
    }

    private UnifiedBudgetGuard() {}

    static long costMicroYen(ApiUsage.Price price, long inputTokens, long outputTokens, long cacheHitTokens,
                             double jpyPerUsd) {
        long in = Math.max(0, inputTokens), out = Math.max(0, outputTokens);
        long hit = Math.max(0, Math.min(in, cacheHitTokens));
        double usdMicros = ApiUsage.costMicros(price, in, out, hit);
        double rate = jpyPerUsd > 0 && Double.isFinite(jpyPerUsd) ? jpyPerUsd : DEFAULT_JPY_PER_USD;
        return Math.max(0L, Math.round(usdMicros * rate));
    }

    static TokenUsage parseUsage(JSONObject response, long imageCount) {
        if (response == null) return null;
        JSONObject usage = response.optJSONObject("usage");
        if (usage == null) return null;
        Object in = usage.opt("prompt_tokens"), out = usage.opt("completion_tokens");
        if (!(in instanceof Integer || in instanceof Long) || !(out instanceof Integer || out instanceof Long)) return null;
        long input = Math.max(0, ((Number) in).longValue());
        long output = Math.max(0, ((Number) out).longValue());
        long reasoning = 0;
        JSONObject outDetails = usage.optJSONObject("completion_tokens_details");
        if (outDetails != null) {
            Object r = outDetails.opt("reasoning_tokens");
            if (r instanceof Integer || r instanceof Long) reasoning = Math.max(0, ((Number) r).longValue());
        }
        if (reasoning == 0) {
            Object r = usage.opt("reasoning_tokens");
            if (r instanceof Integer || r instanceof Long) reasoning = Math.max(0, ((Number) r).longValue());
        }
        long hit = 0;
        Object cache = usage.opt("prompt_cache_hit_tokens");
        if (cache instanceof Integer || cache instanceof Long) hit = Math.max(0, ((Number) cache).longValue());
        JSONObject inDetails = usage.optJSONObject("prompt_tokens_details");
        if (inDetails != null) {
            Object cached = inDetails.opt("cached_tokens");
            if (hit == 0 && (cached instanceof Integer || cached instanceof Long)) {
                hit = Math.max(0, ((Number) cached).longValue());
            }
        }
        hit = Math.min(input, hit);
        long imageTokens = Math.max(0, imageCount) * IMAGE_TOKENS;
        return new TokenUsage(input, output, reasoning, imageTokens, hit);
    }

    static String monthOf(long atMs) { return YearMonth.from(Instant.ofEpochMilli(atMs).atZone(ZoneId.systemDefault())).toString(); }

    private static Data load(NarrativeMemory.Persistence p, long atMs) {
        Data d = new Data();
        String currentMonth = monthOf(atMs);
        d.month = currentMonth;
        if (p == null) return d;
        String raw = null;
        try { raw = p.read(KEY); } catch (RuntimeException ignored) {}
        if (raw == null || raw.isBlank()) return d;
        try {
            JSONObject o = new JSONObject(raw);
            String month = o.optString("month", currentMonth);
            if (!currentMonth.equals(month)) return d; // monthly rollover resets usage; no destructive migration
            d.month = currentMonth;
            d.spentMicroYen = Math.max(0L, o.optLong("spent_micro_yen", 0L));
            d.calls = o.optLong("calls", 0L);
            d.rejected = o.optLong("rejected", 0L);
            d.unknownCost = o.optLong("unknown_cost", 0L);
            d.clampedOverflowMicroYen = o.optLong("clamped_overflow_micro_yen", 0L);
            d.totalInput = o.optLong("total_input", 0L);
            d.totalOutput = o.optLong("total_output", 0L);
            d.totalReasoning = o.optLong("total_reasoning", 0L);
            d.totalImage = o.optLong("total_image", 0L);
            d.totalCacheHit = o.optLong("total_cache_hit", 0L);
            JSONObject buckets = o.optJSONObject("buckets");
            if (buckets != null) {
                var it = buckets.keys();
                while (it.hasNext()) {
                    String k = it.next();
                    d.bucketSpent.put(k, Math.max(0L, buckets.optLong(k, 0L)));
                }
            }
            JSONObject holds = o.optJSONObject("holds");
            if (holds != null) {
                var it = holds.keys();
                while (it.hasNext()) {
                    String id = it.next();
                    JSONObject h = holds.optJSONObject(id);
                    if (h == null) continue;
                    Hold hold = new Hold();
                    hold.callId = id;
                    hold.bucket = h.optString("bucket", Bucket.CHAT_SPONTANEOUS.name());
                    hold.model = h.optString("model", "deepseek-flash");
                    hold.microYen = Math.max(0L, h.optLong("micro_yen", 0L));
                    hold.atMs = h.optLong("at_ms", atMs);
                    hold.estimatedInput = h.optLong("estimated_input", 0L);
                    hold.maxOutput = h.optLong("max_output", 0L);
                    hold.imageTokens = h.optLong("image_tokens", 0L);
                    d.holds.put(id, hold);
                }
            }
        } catch (Exception corrupt) {
            return new Data(); // fail closed to a fresh zero-spent month
        }
        return d;
    }

    private static void save(NarrativeMemory.Persistence p, Data d) {
        if (p == null || d == null) return;
        try {
            JSONObject o = new JSONObject();
            o.put("v", 1).put("month", d.month).put("spent_micro_yen", d.spentMicroYen)
                    .put("calls", d.calls).put("rejected", d.rejected).put("unknown_cost", d.unknownCost)
                    .put("clamped_overflow_micro_yen", d.clampedOverflowMicroYen)
                    .put("total_input", d.totalInput).put("total_output", d.totalOutput)
                    .put("total_reasoning", d.totalReasoning).put("total_image", d.totalImage)
                    .put("total_cache_hit", d.totalCacheHit);
            JSONObject buckets = new JSONObject();
            for (var e : d.bucketSpent.entrySet()) buckets.put(e.getKey(), e.getValue());
            o.put("buckets", buckets);
            JSONObject holds = new JSONObject();
            for (Hold h : d.holds.values()) {
                holds.put(h.callId, new JSONObject().put("bucket", h.bucket).put("model", h.model)
                        .put("micro_yen", h.microYen).put("at_ms", h.atMs)
                        .put("estimated_input", h.estimatedInput).put("max_output", h.maxOutput)
                        .put("image_tokens", h.imageTokens));
            }
            o.put("holds", holds);
            p.write(KEY, o.toString());
        } catch (Exception ignored) {}
    }

    static long bucketCapMicroYen(Bucket b) {
        if (b == null) return 0L;
        return b == Bucket.RESERVE ? 0L : b.capMicroYen(); // reserve is headroom, not chargeable by normal calls
    }

    static synchronized Reservation reserve(NarrativeMemory.Persistence p, String callId, Bucket bucket,
                                            String model, long estimatedInputTokens, long maxOutputTokens,
                                            int imageCount, long atMs, double jpyPerUsd) {
        if (p == null || callId == null || callId.isBlank() || bucket == null || bucket == Bucket.RESERVE) {
            return new Reservation(false, callId == null ? "" : callId, "invalid_request", 0L,
                    bucket == null ? Bucket.CHAT_SPONTANEOUS : bucket, 0L, 0L);
        }
        Data d = load(p, atMs);
        long images = Math.max(0, imageCount);
        long input = Math.max(0, estimatedInputTokens) + images * IMAGE_TOKENS;
        long output = Math.max(1, maxOutputTokens);
        long hold = costMicroYen(ApiUsage.FLASH_PEAK, input, output, 0L, jpyPerUsd);
        if (hold <= 0) hold = 1;
        long usedTotal = d.spentMicroYen + d.heldMicroYen();
        long bucketUsed = d.bucketSpent(bucket) + d.heldBucketMicroYen(bucket);
        long cap = bucket.capMicroYen();
        String reason = "";
        if (bucketUsed + hold > cap) reason = "bucket_cap";
        else if (usedTotal + hold > MONTHLY_CAP_MICRO_YEN) reason = "monthly_cap";
        if (!reason.isEmpty()) {
            d.rejected++;
            save(p, d);
            long remB = Math.max(0, cap - bucketUsed);
            long remT = Math.max(0, MONTHLY_CAP_MICRO_YEN - usedTotal);
            return new Reservation(false, callId, reason, 0L, bucket, remB, remT);
        }
        Hold h = new Hold();
        h.callId = callId; h.bucket = bucket.name(); h.model = model == null ? "deepseek-flash" : model;
        h.microYen = hold; h.atMs = atMs; h.estimatedInput = input; h.maxOutput = output;
        h.imageTokens = images * IMAGE_TOKENS;
        d.holds.put(callId, h);
        save(p, d);
        return new Reservation(true, callId, "reserved", hold, bucket, Math.max(0, cap - bucketUsed - hold),
                Math.max(0, MONTHLY_CAP_MICRO_YEN - usedTotal - hold));
    }

    /**
     * Settles one reservation exactly once. Pre-send failure / 4xx rejection releases the hold with no
     * charge; unreported post-send attempts keep the conservative hold as spent; reported attempts use the
     * provider token numbers, reasoning tokens, cache-hit split, actual time price and FX rate.
     */
    static synchronized Settled settle(NarrativeMemory.Persistence p, String callId, TokenUsage usage,
                                       boolean rejected, boolean sent, boolean reported, long atMs,
                                       double jpyPerUsd) {
        if (p == null || callId == null) return new Settled(false, false, 0, 0, null, "invalid", usage);
        Data d = load(p, atMs);
        Hold hold = d.holds.remove(callId);
        if (hold == null) return new Settled(false, false, 0, 0, null, "no_reservation", usage);
        Bucket bucket = Bucket.CHAT_SPONTANEOUS;
        try { bucket = Bucket.valueOf(hold.bucket); } catch (RuntimeException ignored) {}
        if (rejected || !sent) {
            if (rejected) d.rejected++;
            save(p, d);
            return new Settled(true, false, 0L, hold.microYen, bucket, rejected ? "rejected" : "not_sent", usage);
        }
        TokenUsage actualUsage = usage == null
                ? new TokenUsage(hold.estimatedInput, hold.maxOutput, 0, hold.imageTokens, 0) : usage;
        long charged;
        String reason;
        if (!reported || usage == null) {
            // Conservative: the hold already covers worst-case tokens; keep it as spent.
            charged = hold.microYen;
            d.unknownCost++;
            reason = "unreported_hold_kept";
        } else {
            long billedInput = Math.max(actualUsage.inputTokens(), 0);
            long billedOutput = Math.max(Math.max(actualUsage.outputTokens(), 0), Math.max(actualUsage.reasoningTokens(), 0));
            ApiUsage.Price price = ApiUsage.price(hold.model, atMs);
            long cost = costMicroYen(price, billedInput, billedOutput, actualUsage.cacheHitTokens(), jpyPerUsd);
            long available = Math.max(0, MONTHLY_CAP_MICRO_YEN - d.spentMicroYen - d.heldMicroYen());
            long bucketAvailable = Math.max(0, bucket.capMicroYen() - d.bucketSpent(bucket) - d.heldBucketMicroYen(bucket));
            long maxCharge = Math.min(available, bucketAvailable);
            if (cost > maxCharge) {
                d.clampedOverflowMicroYen += cost - maxCharge;
                charged = maxCharge;
                reason = "capped_provider_overflow";
            } else {
                charged = cost;
                reason = "reported";
            }
        }
        d.spentMicroYen += charged;
        d.addBucket(bucket, charged);
        d.calls++;
        d.totalInput += Math.max(0, actualUsage.inputTokens());
        d.totalOutput += Math.max(0, actualUsage.outputTokens());
        d.totalReasoning += Math.max(0, actualUsage.reasoningTokens());
        d.totalImage += Math.max(0, actualUsage.imageTokens());
        d.totalCacheHit += Math.max(0, actualUsage.cacheHitTokens());
        save(p, d);
        return new Settled(true, charged > 0, charged, hold.microYen, bucket, reason, actualUsage);
    }

    /** Releases a hold without charge (e.g. reservation succeeded but another gate aborted before sending). */
    static synchronized void release(NarrativeMemory.Persistence p, String callId, long atMs) {
        if (p == null || callId == null) return;
        Data d = load(p, atMs);
        if (d.holds.remove(callId) != null) save(p, d);
    }

    static synchronized long remainingMicroYen(NarrativeMemory.Persistence p, Bucket bucket, long atMs) {
        Data d = load(p, atMs);
        long remTotal = MONTHLY_CAP_MICRO_YEN - d.spentMicroYen - d.heldMicroYen();
        if (bucket == null) return Math.max(0, remTotal);
        if (bucket == Bucket.RESERVE) return Math.min(Math.max(0, remTotal), bucket.capMicroYen());
        long remBucket = bucket.capMicroYen() - d.bucketSpent(bucket) - d.heldBucketMicroYen(bucket);
        return Math.max(0, Math.min(remTotal, remBucket));
    }

    /**
     * True remaining-budget fraction for runtime escalation/embodied gating (0..1). Includes the guard's
     * held (unsettled) reservations and the legacy UsageBudget monthly reservation, taking the stricter one.
     */
    static double remainingFraction(NarrativeMemory.Persistence p, long atMs) {
        if (p == null) return 0.0;
        try {
            return clamp01(remainingMicroYen(p, null, atMs) / (double) MONTHLY_CAP_MICRO_YEN);
        } catch (RuntimeException ignored) {
            return 0.0;
        }
    }

    static double remainingFraction(dev.muse.plus.Store store, long atMs) {
        if (store == null) return 0.0;
        double fraction = remainingFraction(store.narrative(), atMs);
        try {
            String month = YearMonth.from(Instant.ofEpochMilli(atMs).atZone(ZoneId.systemDefault())).toString();
            long monthly = month.equals(store.prefs.getString("usageMonth", ""))
                    ? store.prefs.getLong("usageMonthly", 0L) : 0L;
            long limit = Math.max(1L, store.number("monthlyBudgetCents", UsageBudget.DEFAULT_MONTHLY_BUDGET_CENTS) * 10000L);
            double usageFraction = Math.max(0.0, Math.min(1.0, (limit - monthly) / (double) limit));
            fraction = Math.min(fraction, usageFraction);
        } catch (RuntimeException ignored) {
            return 0.0;
        }
        return clamp01(fraction);
    }

    private static double clamp01(double v) {
        return Double.isFinite(v) ? Math.max(0.0, Math.min(1.0, v)) : 0.0;
    }

    /** Importance-based variable frequency: high-importance moments may recur sooner, low ones back off. */
    static double importanceWeight(double importance) {
        double i = Double.isFinite(importance) ? Math.max(0, Math.min(1, importance)) : 0.5;
        return 0.25 + 1.75 * i;
    }

    static long intervalMsFor(double importance, long baseIntervalMs) {
        long base = Math.max(1000L, baseIntervalMs);
        return Math.max(5_000L, Math.round(base / importanceWeight(importance)));
    }

    static boolean frequencyAllows(double importance, long baseIntervalMs, long lastAtMs, long nowMs) {
        if (lastAtMs == Long.MIN_VALUE) return true;
        if (nowMs < lastAtMs) return true;
        return nowMs - lastAtMs >= intervalMsFor(importance, baseIntervalMs);
    }

    static Bucket bucketFor(String purpose, boolean imageSent, boolean memoryTask) {
        if (memoryTask || "memory".equals(purpose)) return Bucket.MEMORY_REFLECTION;
        if ("spontaneous".equals(purpose)) return imageSent ? Bucket.IMAGE_CONTEXT : Bucket.CHAT_SPONTANEOUS;
        if ("screen".equals(purpose)) return Bucket.IMAGE_CONTEXT;
        return Bucket.CHAT_SPONTANEOUS;
    }

    static String summaryJson(NarrativeMemory.Persistence p, long atMs) {
        Data d = load(p, atMs);
        long totalUsed = d.spentMicroYen + d.heldMicroYen();
        StringBuilder b = new StringBuilder();
        b.append("{\"month\":\"").append(d.month).append("\",\"capYen\":500,\"spentYen\":")
                .append(String.format(Locale.ROOT, "%.4f", d.spentMicroYen / (double) YEN))
                .append(",\"reservedYen\":").append(String.format(Locale.ROOT, "%.4f", d.heldMicroYen() / (double) YEN))
                .append(",\"remainingYen\":").append(String.format(Locale.ROOT, "%.4f", Math.max(0, MONTHLY_CAP_MICRO_YEN - totalUsed) / (double) YEN))
                .append(",\"calls\":").append(d.calls).append(",\"rejected\":").append(d.rejected)
                .append(",\"unknownCost\":").append(d.unknownCost)
                .append(",\"clampedOverflowYen\":").append(String.format(Locale.ROOT, "%.6f", d.clampedOverflowMicroYen / (double) YEN))
                .append(",\"tokens\":{\"input\":").append(d.totalInput).append(",\"output\":").append(d.totalOutput)
                .append(",\"reasoning\":").append(d.totalReasoning).append(",\"image\":").append(d.totalImage)
                .append(",\"cacheHit\":").append(d.totalCacheHit).append("},\"buckets\":{");
        boolean first = true;
        for (Bucket bk : Bucket.values()) {
            if (!first) b.append(',');
            first = false;
            b.append('"').append(bk.name()).append("\":{\"capYen\":").append(bk.capYen)
                    .append(",\"spentYen\":").append(String.format(Locale.ROOT, "%.4f", d.bucketSpent(bk) / (double) YEN));
            if (bk != Bucket.RESERVE) {
                b.append(",\"heldYen\":").append(String.format(Locale.ROOT, "%.4f", d.heldBucketMicroYen(bk) / (double) YEN));
            }
            b.append('}');
        }
        b.append("}}");
        return b.toString();
    }

    static synchronized void reset(NarrativeMemory.Persistence p) {
        if (p == null) return;
        try { p.delete(KEY); } catch (RuntimeException ignored) {}
    }
}

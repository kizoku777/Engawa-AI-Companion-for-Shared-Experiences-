package dev.muse.plus;

import java.time.YearMonth;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * Phase 17 monthly API budget planner and gate. Reuses the single existing DeepSeek Flash price table
 * ({@link ApiUsage}) and the existing single-flight/reserve/settle/usage-log/consent path in {@link Ai};
 * this class only plans and checks a 500-yen monthly ceiling for the 60 h/month scenario (2 h/day x 30 days).
 * Cost includes input cache-miss, input cache-hit, image tokens (priced as input), output, reasoning tokens
 * and the JPY/USD exchange rate, plus a safety buffer. Phase 17 itself makes zero paid API calls; the optional
 * DeepSeek humor/reflection delegation is disabled by default and, when explicitly enabled in a debug opt-in
 * run, only uses this gate on top of the existing consent/usage accounting.
 */
final class Phase17Budget {
    static final String MODEL = "deepseek-flash";
    static final long MONTHLY_CAP_YEN = 500L;
    static final long HOURS_PER_MONTH = 60L; // 2 h/day * 30 days
    static final long INPUT_MISS_PER_CALL = 6_000L;
    static final long CACHE_HIT_PER_CALL = 2_000L;
    static final long IMAGE_TOKENS_PER_CALL = 1_500L;
    static final long OUTPUT_PER_CALL = 300L;
    static final long REASONING_PER_CALL = 0L; // deepseek-flash thought/reflect calls keep thinking disabled
    static final double FX_JPY_PER_USD = ApiUsage.BUDGET_JPY_PER_USD;
    static final double SAFETY_BUFFER = 0.20;
    static final int DESIRED_CALLS_PER_HOUR = 17;

    static final Map<String, Double> PURPOSE_ALLOCATION;
    static {
        Map<String, Double> a = new LinkedHashMap<>();
        a.put("chat_normal", 0.60);
        a.put("reflection", 0.15);
        a.put("humor", 0.10);
        a.put("inside_joke", 0.05);
        a.put("reserve", 0.10);
        PURPOSE_ALLOCATION = java.util.Collections.unmodifiableMap(a);
    }

    record Plan(String model, long monthlyCapYen, long hoursPerMonth, int desiredCallsPerHour,
                int plannedCallsPerHour, long plannedMonthlyCalls, long inputMissPerCall, long cacheHitPerCall,
                long imageTokensPerCall, long outputPerCall, long reasoningPerCall, double fxJpyPerUsd,
                double safetyBuffer, double worstYenPerCall, double typicalYenPerCall,
                double plannedMonthlyWorstYen, double plannedMonthlyTypicalYen,
                long maxAffordableCalls, int maxAffordablePerHour, Map<String, Double> allocation,
                double maxAffordableMonthlyWorstYen, boolean withinCap, List<String> notes) {}

    private Phase17Budget() {}

    static double costYen(ApiUsage.Price price, long inputMiss, long cacheHit, long imageTokens, long output,
                          long reasoning, double jpyPerUsd) {
        long miss = Math.max(0, inputMiss) + Math.max(0, imageTokens);
        long hit = Math.max(0, cacheHit);
        long totalInput = miss + hit;
        long totalOutput = Math.max(0, output) + Math.max(0, reasoning);
        double micros = ApiUsage.costMicros(price, totalInput, totalOutput, hit);
        return micros / 1e6 * jpyPerUsd;
    }

    static Plan defaultPlan() {
        return plan(ApiUsage.FLASH_PEAK, FX_JPY_PER_USD, INPUT_MISS_PER_CALL, CACHE_HIT_PER_CALL, IMAGE_TOKENS_PER_CALL,
                OUTPUT_PER_CALL, REASONING_PER_CALL, SAFETY_BUFFER, MONTHLY_CAP_YEN, HOURS_PER_MONTH, DESIRED_CALLS_PER_HOUR);
    }

    static Plan plan(ApiUsage.Price price, double fx, long inputMiss, long cacheHit, long imageTokens, long output,
                     long reasoning, double safetyBuffer, long capYen, long hoursPerMonth, int desiredCallsPerHour) {
        double rawWorst = costYen(price, inputMiss, cacheHit, imageTokens, output, reasoning, fx);
        double worst = rawWorst * (1.0 + Math.max(0, safetyBuffer));
        double typical = costYen(ApiUsage.FLASH_OFF_PEAK, inputMiss, cacheHit, imageTokens, output, reasoning, fx)
                * (1.0 + Math.max(0, safetyBuffer));
        long maxCalls = worst <= 0 ? 0 : (long) Math.floor(capYen / worst);
        int maxPerHour = hoursPerMonth <= 0 ? 0 : (int) Math.min(Integer.MAX_VALUE, maxCalls / hoursPerMonth);
        int plannedPerHour = Math.max(0, Math.min(desiredCallsPerHour, maxPerHour));
        long plannedCalls = (long) plannedPerHour * Math.max(0, hoursPerMonth);
        double plannedWorst = plannedCalls * worst;
        double plannedTypical = plannedCalls * typical;
        double maxWorst = maxCalls * worst;
        Map<String, Double> alloc = new LinkedHashMap<>();
        for (var e : PURPOSE_ALLOCATION.entrySet()) alloc.put(e.getKey(), round2(capYen * e.getValue()));
        List<String> notes = List.of(
                "deepseek-flash list price 2026-12-16 peak: cache-hit 0.006 / cache-miss 0.30 / output 1.20 USD per 1M tokens",
                "off-peak is half; typical uses off-peak, worst uses peak; both include " + Math.round(safetyBuffer * 100) + "% buffer",
                "image tokens are priced as cache-miss input; reasoning tokens are counted as output",
                "FX fixed at " + fx + " JPY/USD as in ApiUsage; actual card FX and taxes are not modeled",
                "monthly cap " + capYen + " yen over " + hoursPerMonth + " h (2 h/day x 30 days); " + maxCalls + " calls maximum",
                "single-flight, reserve/settle, usage log and consent stay in the existing Ai/UsageBudget/CallBudget path");
        return new Plan(MODEL, capYen, hoursPerMonth, desiredCallsPerHour, plannedPerHour, plannedCalls, inputMiss,
                cacheHit, imageTokens, output, reasoning, fx, safetyBuffer, round4(worst), round4(typical),
                round2(plannedWorst), round2(plannedTypical), maxCalls, maxPerHour, alloc, round2(maxWorst),
                plannedWorst <= capYen + 1e-9, notes);
    }

    static double allocationYen(Plan plan, String purpose) {
        if (plan == null || purpose == null) return 0;
        if (plan.allocation().containsKey(purpose)) return plan.allocation().get(purpose);
        return plan.monthlyCapYen();
    }

    /** Conservative spend of a month's rows; unreported calls use their reserved estimate, never zero. */
    static double spentYen(List<ApiUsage.Call> rows, YearMonth month) {
        if (rows == null || month == null) return 0;
        double yen = 0;
        for (ApiUsage.Call row : rows) {
            if (row == null || !month.toString().equals(row.month())) continue;
            if (row.costMicros() != null) yen += row.costMicros() / 1e6 * row.jpyPerUsd();
            else if (row.reservedMicros() > 0) yen += row.reservedMicros() / 1e6 * FX_JPY_PER_USD;
        }
        return yen;
    }

    static double purposeSpentYen(List<ApiUsage.Call> rows, YearMonth month, String purpose) {
        if (rows == null || month == null || purpose == null) return 0;
        double yen = 0;
        for (ApiUsage.Call row : rows) {
            if (row == null || !month.toString().equals(row.month()) || !purpose.equals(row.purpose())) continue;
            if (row.costMicros() != null) yen += row.costMicros() / 1e6 * row.jpyPerUsd();
            else if (row.reservedMicros() > 0) yen += row.reservedMicros() / 1e6 * FX_JPY_PER_USD;
        }
        return yen;
    }

    /**
     * Gate for an optional Phase 17 model delegation (e.g. DeepSeek humor candidate). Checks the monthly cap and
     * the purpose allocation using worst-case prices; never sends anything itself. Returns false on any error.
     */
    static boolean canSpend(Store store, String purpose, long inputTokens, long outputTokens, long reasoningTokens,
                            boolean image, long nowMs) {
        if (store == null) return false;
        try {
            Plan plan = defaultPlan();
            YearMonth month = YearMonth.now();
            List<ApiUsage.Call> rows = store.usageRows(month.toString());
            double spent = spentYen(rows, month);
            long imageTokens = image ? IMAGE_TOKENS_PER_CALL : 0L;
            long perCallInputMiss = Math.max(0, inputTokens - CACHE_HIT_PER_CALL);
            double estimate = costYen(ApiUsage.FLASH_PEAK, perCallInputMiss, Math.min(inputTokens, CACHE_HIT_PER_CALL),
                    imageTokens, outputTokens, reasoningTokens, FX_JPY_PER_USD) * (1.0 + SAFETY_BUFFER);
            if (spent + estimate > plan.monthlyCapYen()) return false;
            // Compatibility planner also honors the canonical UnifiedBudgetGuard ledger (holds/settled spend).
            long guardRemainingMicroYen = UnifiedBudgetGuard.remainingMicroYen(store.narrative(), null, nowMs);
            if (guardRemainingMicroYen < (long) Math.ceil(estimate * UnifiedBudgetGuard.YEN)) return false;
            String p = purpose == null ? "" : purpose;
            if (plan.allocation().containsKey(p)) {
                double purposeSpent = purposeSpentYen(rows, month, p);
                if (purposeSpent + estimate > allocationYen(plan, p) + plan.allocation().get("reserve")) return false;
            }
            return true;
        } catch (RuntimeException ignored) {
            return false;
        }
    }

    private static double round2(double v) { return Math.round(v * 100.0) / 100.0; }
    private static double round4(double v) { return Math.round(v * 10000.0) / 10000.0; }

    static String summary() {
        Plan p = defaultPlan();
        return String.format(Locale.ROOT,
                "model=%s cap=%dyen %d h/month planned=%d calls/h (%d calls) worst=%.4fyen/call totalWorst=%.2fyen max=%d calls (%d/h) typical=%.2fyen withinCap=%s",
                p.model(), p.monthlyCapYen(), p.hoursPerMonth(), p.plannedCallsPerHour(), p.plannedMonthlyCalls(),
                p.worstYenPerCall(), p.plannedMonthlyWorstYen(), p.maxAffordableCalls(), p.maxAffordablePerHour(),
                p.plannedMonthlyTypicalYen(), p.withinCap());
    }
}

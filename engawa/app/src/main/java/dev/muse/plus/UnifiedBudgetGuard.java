package dev.muse.plus;

import java.util.ArrayList;
import java.util.List;

/**
 * Phase 8 unified API budget guard and offline estimator for the operating condition:
 * 2 hours/day × 30 days = 60 hours/month, total DeepSeek spend ≤ 500 JPY, using the existing
 * deepseek-flash route and the stored price table ({@link ApiUsage}).
 *
 * <p>All values here are estimates unless explicitly supplied by the provider usage response. No paid API
 * call is made by this class. When {@link UnifiedFeatureFlags#BUDGET} is enabled, the guard narrows the
 * existing daily/monthly caps to the 500 JPY target and suppresses low-priority automatic calls
 * (spontaneous, memory extraction, reflection, low-importance automatic observation) first.</p>
 */
final class UnifiedBudgetGuard {
    static final double DEFAULT_MONTHLY_YEN = 500.0;
    static final double DEFAULT_DAYS = 30.0;
    static final double DEFAULT_HOURS_PER_DAY = 2.0;
    static final double DEFAULT_TEST_HOURS = DEFAULT_DAYS * DEFAULT_HOURS_PER_DAY;
    static final String PREF_MONTHLY_YEN = "unifiedMonthlyYen";

    enum Outcome { ALLOW, DEFER_LOCAL, DENY }
    record Decision(Outcome outcome, String reason) {
        boolean allowed() { return outcome == Outcome.ALLOW; }
    }

    record Request(String purpose, boolean automatic, double importance) {}

    record PurposeEstimate(String purpose, double callsPerHour, int inputTokens, int outputTokens,
                           double cacheHitRate, double peakUsd, double offPeakUsd, double peakYen, double offPeakYen) {}

    record Estimate(double hours, List<PurposeEstimate> rows, double totalPeakYen, double totalOffPeakYen,
                    double callsPerHour) {}

    private UnifiedBudgetGuard() {}

    static long yenToMicros(double yen) {
        return Math.max(0L, Math.round(Math.max(0, yen) / ApiUsage.JPY_PER_USD * 1_000_000.0));
    }

    static double microsToYen(long micros) { return micros / 1_000_000.0 * ApiUsage.JPY_PER_USD; }

    static double monthlyTargetYen(Store store) {
        int v = store == null ? 500 : store.number(PREF_MONTHLY_YEN, 500);
        if (v <= 0) return DEFAULT_MONTHLY_YEN;
        return Math.min(500.0, v);
    }

    static long monthlyTargetMicros(Store store) { return yenToMicros(monthlyTargetYen(store)); }

    static long dailyTargetMicros(Store store) { return yenToMicros(monthlyTargetYen(store) / DEFAULT_DAYS); }

    static double remainingFraction(long remainingMicros, long capMicros) {
        if (capMicros <= 0) return 0.0;
        return Math.max(0.0, Math.min(1.0, remainingMicros / (double) capMicros));
    }

    /**
     * Priority policy. It can only restrict calls; it never raises existing limits or bypasses consent /
     * offline / screen-off / thermal / stop gates.
     */
    static Decision evaluate(Request req, double remainingDailyFraction, double remainingMonthlyFraction,
                             boolean interactive, RuntimeBudget.Tier tier, boolean consentRevoked, boolean offline) {
        if (req == null) return new Decision(Outcome.DENY, "no_request");
        if (consentRevoked) return new Decision(Outcome.DENY, "consent_or_permission_withdrawn");
        if (offline) return new Decision(Outcome.DENY, "offline");
        if (!interactive || tier == RuntimeBudget.Tier.SEVERE) {
            return new Decision(req.automatic() ? Outcome.DEFER_LOCAL : Outcome.DENY,
                    !interactive ? "screen_off" : "thermal_or_runtime_severe");
        }
        double frac = Math.min(remainingDailyFraction, remainingMonthlyFraction);
        if (!(frac > 0.0)) return new Decision(Outcome.DENY, "budget_exhausted");
        boolean lowPriority = req.automatic() && isLowPriority(req);
        if (frac < 0.10) {
            // Reserve the remaining budget for explicit user conversation only.
            return req.automatic() ? new Decision(Outcome.DEFER_LOCAL, "budget_reserve_low_priority_suppressed")
                    : new Decision(Outcome.ALLOW, "manual_chat_within_budget");
        }
        if (frac < 0.25 && lowPriority) {
            return new Decision(Outcome.DEFER_LOCAL, "budget_warning_low_priority_suppressed");
        }
        if (frac < 0.40 && req.automatic() && ("memory".equals(req.purpose()) || "reflect".equals(req.purpose()))
                && req.importance() < 0.7) {
            return new Decision(Outcome.DEFER_LOCAL, "budget_defer_background_reflection");
        }
        return new Decision(Outcome.ALLOW, "budget_ok");
    }

    private static boolean isLowPriority(Request req) {
        String p = req.purpose() == null ? "" : req.purpose();
        if ("spontaneous".equals(p) || "memory".equals(p)) return true;
        return req.importance() < 0.55;
    }

    /** Reflect task is recorded as memory purpose by ApiUsage; guard separates it by importance. */
    static Request requestFor(String task, boolean imageSent, double importance) {
        String purpose = ApiUsage.purpose("", task, imageSent);
        boolean automatic = !"chat".equals(task);
        if ("reflect".equals(task)) return new Request("reflect", true, importance);
        return new Request(purpose, automatic, importance);
    }

    static double importanceForTask(String task, boolean imageSent) {
        return switch (task == null ? "" : task) {
            case "observe" -> imageSent ? 0.65 : 0.45;
            case "think" -> 0.55;
            case "reflect" -> 0.40;
            case "memory" -> 0.35;
            case "chat" -> 0.90;
            default -> 0.50;
        };
    }

    /** Reference call mix for 60 h/month at 2 h/day × 30 days. Estimates only, never billed usage. */
    static Estimate estimateMonthly(double monthlyYenCap, double cacheHitRate) {
        double hours = DEFAULT_TEST_HOURS;
        List<String[]> mix = List.of(
                new String[]{"screen_image", "8", "2200", "420"},
                new String[]{"screen_text", "16", "900", "300"},
                new String[]{"spontaneous", "5", "700", "80"},
                new String[]{"chat", "6", "1100", "270"},
                new String[]{"memory", "2", "500", "150"},
                new String[]{"reflect", "2", "900", "400"});
        return estimate(monthlyYenCap, cacheHitRate, hours, mix);
    }

    static Estimate estimate(double monthlyYenCap, double cacheHitRate, double hours, List<String[]> mix) {
        double hitRate = Math.max(0, Math.min(1, cacheHitRate));
        List<PurposeEstimate> rows = new ArrayList<>();
        double totalPeak = 0, totalOff = 0, callsPerHour = 0;
        for (String[] row : mix) {
            String purpose = row[0];
            double calls = Double.parseDouble(row[1]);
            long in = Long.parseLong(row[2]), out = Long.parseLong(row[3]);
            Long hit = Math.round(in * hitRate);
            double peakUsd = ApiUsage.costMicros(ApiUsage.FLASH_PEAK, in, out, hit) / 1_000_000.0 * calls * hours;
            double offUsd = ApiUsage.costMicros(ApiUsage.FLASH_OFF_PEAK, in, out, hit) / 1_000_000.0 * calls * hours;
            rows.add(new PurposeEstimate(purpose, calls, (int) in, (int) out, hitRate, peakUsd, offUsd,
                    peakUsd * ApiUsage.JPY_PER_USD, offUsd * ApiUsage.JPY_PER_USD));
            totalPeak += peakUsd * ApiUsage.JPY_PER_USD;
            totalOff += offUsd * ApiUsage.JPY_PER_USD;
            callsPerHour += calls;
        }
        return new Estimate(hours, rows, totalPeak, totalOff, callsPerHour);
    }
}

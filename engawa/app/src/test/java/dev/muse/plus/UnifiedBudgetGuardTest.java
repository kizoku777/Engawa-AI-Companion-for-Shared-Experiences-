package dev.muse.plus;

import org.junit.Test;
import static org.junit.Assert.*;

/** Phase 8: 2h/day × 30 days ≤ 500 JPY estimate and priority-aware guard. */
public class UnifiedBudgetGuardTest {
    @Test public void sixtyHourMonthlyEstimateStaysUnder500YenEvenAtPeakWithoutCache() {
        UnifiedBudgetGuard.Estimate cached = UnifiedBudgetGuard.estimateMonthly(500, 0.75);
        assertEquals(60.0, cached.hours(), 1e-9);
        assertEquals(39.0, cached.callsPerHour(), 1e-9);
        assertTrue("peak cached " + cached.totalPeakYen(), cached.totalPeakYen() > 100 && cached.totalPeakYen() < 500);
        assertTrue("off-peak cached " + cached.totalOffPeakYen(), cached.totalOffPeakYen() < cached.totalPeakYen());
        UnifiedBudgetGuard.Estimate noCache = UnifiedBudgetGuard.estimateMonthly(500, 0.0);
        assertTrue("worst-case peak no-cache " + noCache.totalPeakYen(), noCache.totalPeakYen() < 500);
        double sum = 0;
        for (UnifiedBudgetGuard.PurposeEstimate row : cached.rows()) sum += row.peakYen();
        assertEquals(cached.totalPeakYen(), sum, 1e-6);
        assertEquals(6, cached.rows().size());
        String[] purposes = cached.rows().stream().map(UnifiedBudgetGuard.PurposeEstimate::purpose).toArray(String[]::new);
        assertArrayEquals(new String[]{"screen_image", "screen_text", "spontaneous", "chat", "memory", "reflect"}, purposes);
        assertEquals(150.0, ApiUsage.JPY_PER_USD, 1e-9);
        assertEquals(3_333_333L, UnifiedBudgetGuard.yenToMicros(500));
        assertTrue(UnifiedBudgetGuard.yenToMicros(500 / 30.0) > 0);
    }

    @Test public void lowPriorityAutomaticCallsAreSuppressedBeforeManualChat() {
        UnifiedBudgetGuard.Request spontaneous = new UnifiedBudgetGuard.Request("spontaneous", true, 0.45);
        UnifiedBudgetGuard.Request screen = UnifiedBudgetGuard.requestFor("observe", true, 0.70);
        UnifiedBudgetGuard.Request chat = UnifiedBudgetGuard.requestFor("chat", false, 0.90);
        UnifiedBudgetGuard.Request memory = new UnifiedBudgetGuard.Request("memory", true, 0.45);
        UnifiedBudgetGuard.Request reflect = UnifiedBudgetGuard.requestFor("reflect", false, 0.40);
        assertTrue(chat.purpose().equals("chat") && !chat.automatic());
        assertTrue(screen.purpose().equals("screen") && screen.automatic());
        assertTrue(reflect.purpose().equals("reflect") && reflect.automatic());

        assertEquals(UnifiedBudgetGuard.Outcome.ALLOW, UnifiedBudgetGuard.evaluate(spontaneous, .8, .8, true,
                RuntimeBudget.Tier.FULL, false, false).outcome());
        assertEquals("low priority suppressed below 25%", UnifiedBudgetGuard.Outcome.DEFER_LOCAL,
                UnifiedBudgetGuard.evaluate(spontaneous, .2, .2, true, RuntimeBudget.Tier.FULL, false, false).outcome());
        assertEquals("important screen call still allowed at 20%", UnifiedBudgetGuard.Outcome.ALLOW,
                UnifiedBudgetGuard.evaluate(screen, .2, .2, true, RuntimeBudget.Tier.FULL, false, false).outcome());
        assertEquals("low-priority screen call deferred at 20%", UnifiedBudgetGuard.Outcome.DEFER_LOCAL,
                UnifiedBudgetGuard.evaluate(new UnifiedBudgetGuard.Request("screen", true, 0.45), .2, .2, true,
                        RuntimeBudget.Tier.FULL, false, false).outcome());
        assertEquals("manual chat remains available at 5%", UnifiedBudgetGuard.Outcome.ALLOW,
                UnifiedBudgetGuard.evaluate(chat, .05, .05, true, RuntimeBudget.Tier.FULL, false, false).outcome());
        assertEquals("automatic calls stop below 10%", UnifiedBudgetGuard.Outcome.DEFER_LOCAL,
                UnifiedBudgetGuard.evaluate(screen, .08, .08, true, RuntimeBudget.Tier.FULL, false, false).outcome());
        assertEquals("nothing allowed at zero budget", UnifiedBudgetGuard.Outcome.DENY,
                UnifiedBudgetGuard.evaluate(chat, 0, 0, true, RuntimeBudget.Tier.FULL, false, false).outcome());
        assertEquals("background memory/reflection deferred under 40%", UnifiedBudgetGuard.Outcome.DEFER_LOCAL,
                UnifiedBudgetGuard.evaluate(memory, .35, .35, true, RuntimeBudget.Tier.FULL, false, false).outcome());
        assertEquals(UnifiedBudgetGuard.Outcome.DEFER_LOCAL,
                UnifiedBudgetGuard.evaluate(reflect, .35, .35, true, RuntimeBudget.Tier.FULL, false, false).outcome());
        assertEquals(UnifiedBudgetGuard.Outcome.ALLOW,
                UnifiedBudgetGuard.evaluate(reflect, .45, .45, true, RuntimeBudget.Tier.FULL, false, false).outcome());
    }

    @Test public void safetyStatesAlwaysWinOverBudget() {
        UnifiedBudgetGuard.Request chat = new UnifiedBudgetGuard.Request("chat", false, 0.9);
        UnifiedBudgetGuard.Request auto = new UnifiedBudgetGuard.Request("spontaneous", true, 0.8);
        assertEquals("consent revoked", UnifiedBudgetGuard.Outcome.DENY,
                UnifiedBudgetGuard.evaluate(chat, .9, .9, true, RuntimeBudget.Tier.FULL, true, false).outcome());
        assertEquals("offline", UnifiedBudgetGuard.Outcome.DENY,
                UnifiedBudgetGuard.evaluate(chat, .9, .9, true, RuntimeBudget.Tier.FULL, false, true).outcome());
        assertEquals("screen off automatic defers local", UnifiedBudgetGuard.Outcome.DEFER_LOCAL,
                UnifiedBudgetGuard.evaluate(auto, .9, .9, false, RuntimeBudget.Tier.FULL, false, false).outcome());
        assertEquals("screen off manual chat denied", UnifiedBudgetGuard.Outcome.DENY,
                UnifiedBudgetGuard.evaluate(chat, .9, .9, false, RuntimeBudget.Tier.FULL, false, false).outcome());
        assertEquals("thermal severe automatic defers local", UnifiedBudgetGuard.Outcome.DEFER_LOCAL,
                UnifiedBudgetGuard.evaluate(auto, .9, .9, true, RuntimeBudget.Tier.SEVERE, false, false).outcome());
        assertEquals("null request denied", UnifiedBudgetGuard.Outcome.DENY,
                UnifiedBudgetGuard.evaluate(null, .9, .9, true, RuntimeBudget.Tier.FULL, false, false).outcome());
        assertTrue(UnifiedBudgetGuard.monthlyTargetYen(null) == 500.0);
    }
}

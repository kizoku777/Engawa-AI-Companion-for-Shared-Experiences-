package dev.muse.plus;

import android.content.SharedPreferences;
import java.time.LocalDate;
import java.time.ZoneId;
import java.time.ZonedDateTime;
import java.util.EnumSet;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;
import org.junit.Test;
import static org.junit.Assert.*;

/**
 * Comprehensive JVM regression suite for Engawa Immersive Veranda UX (Phases 1-9).
 * Covers TimeTheme §8.2 palettes & WCAG AA contrast, VerandaEnvironment 4-season/weather stability,
 * OnboardingState 6-step consent/skip/resume/migration safety, VerandaTutorial progressive hints,
 * SpeechBubbleStyle 11-emotion readability, and SpeechExpressionDirector cadence/interrupt guards.
 */
public class ImmersiveVerandaUxTest {

    /** Lightweight in-memory SharedPreferences fake for pure JVM unit tests. */
    private static final class MemoryPrefs implements SharedPreferences {
        final Map<String, Object> data = new HashMap<>();

        @Override public Map<String, ?> getAll() { return new HashMap<>(data); }
        @Override public String getString(String key, String def) {
            Object v = data.get(key);
            return v instanceof String s ? s : def;
        }
        @Override public Set<String> getStringSet(String key, Set<String> def) { return def; }
        @Override public int getInt(String key, int def) {
            Object v = data.get(key);
            return v instanceof Integer i ? i : def;
        }
        @Override public long getLong(String key, long def) {
            Object v = data.get(key);
            return v instanceof Long l ? l : def;
        }
        @Override public float getFloat(String key, float def) {
            Object v = data.get(key);
            return v instanceof Float f ? f : def;
        }
        @Override public boolean getBoolean(String key, boolean def) {
            Object v = data.get(key);
            return v instanceof Boolean b ? b : def;
        }
        @Override public boolean contains(String key) { return data.containsKey(key); }
        @Override public Editor edit() { return new MemEditor(); }
        @Override public void registerOnSharedPreferenceChangeListener(OnSharedPreferenceChangeListener l) {}
        @Override public void unregisterOnSharedPreferenceChangeListener(OnSharedPreferenceChangeListener l) {}

        private final class MemEditor implements Editor {
            final Map<String, Object> pending = new HashMap<>();
            final Set<String> removals = new HashSet<>();
            boolean clearAll;

            @Override public Editor putString(String k, String v) { pending.put(k, v); return this; }
            @Override public Editor putStringSet(String k, Set<String> v) { pending.put(k, v); return this; }
            @Override public Editor putInt(String k, int v) { pending.put(k, v); return this; }
            @Override public Editor putLong(String k, long v) { pending.put(k, v); return this; }
            @Override public Editor putFloat(String k, float v) { pending.put(k, v); return this; }
            @Override public Editor putBoolean(String k, boolean v) { pending.put(k, v); return this; }
            @Override public Editor remove(String k) { removals.add(k); return this; }
            @Override public Editor clear() { clearAll = true; return this; }
            @Override public boolean commit() { apply(); return true; }
            @Override public void apply() {
                if (clearAll) data.clear();
                for (String r : removals) data.remove(r);
                data.putAll(pending);
            }
        }
    }

    // ==================== Phase 2: TimeTheme §8.2 ====================

    @Test public void issue5Section82ExactPaletteHexValuesMatch() {
        assertEquals(0xFFF4F0E7, TimeTheme.MORNING.bg());
        assertEquals(0xFFFFFDF7, TimeTheme.MORNING.card());
        assertEquals(0xFF829B7C, TimeTheme.MORNING.accent());
        assertEquals(0xFFDCE5D7, TimeTheme.MORNING.aux());
        assertEquals(0xFF414B3E, TimeTheme.MORNING.text());
        assertEquals(0xFFB49A7C, TimeTheme.MORNING.deco());

        assertEquals(0xFFECF3F7, TimeTheme.DAY_SKY.bg());
        assertEquals(0xFFFBFDFF, TimeTheme.DAY_SKY.card());
        assertEquals(0xFF7C9FB5, TimeTheme.DAY_SKY.accent());
        assertEquals(0xFFD8E8F0, TimeTheme.DAY_SKY.aux());
        assertEquals(0xFF3D5466, TimeTheme.DAY_SKY.text());

        assertEquals(0xFFFAF1F0, TimeTheme.DAY_SAKURA.bg());
        assertEquals(0xFFFFFBF9, TimeTheme.DAY_SAKURA.card());
        assertEquals(0xFFBB8993, TimeTheme.DAY_SAKURA.accent());
        assertEquals(0xFFEFDDE0, TimeTheme.DAY_SAKURA.aux());
        assertEquals(0xFF654D55, TimeTheme.DAY_SAKURA.text());

        assertEquals(0xFFF5EADC, TimeTheme.EVENING.bg());
        assertEquals(0xFFFFFAEF, TimeTheme.EVENING.card());
        assertEquals(0xFFB48D58, TimeTheme.EVENING.accent());
        assertEquals(0xFFEBD8B9, TimeTheme.EVENING.aux());
        assertEquals(0xFF624C35, TimeTheme.EVENING.text());

        assertEquals(0xFF222532, TimeTheme.NIGHT.bg());
        assertEquals(0xFF303442, TimeTheme.NIGHT.card());
        assertEquals(0xFFAD9FCB, TimeTheme.NIGHT.accent());
        assertEquals(0xFF414052, TimeTheme.NIGHT.aux());
        assertEquals(0xFFE6E1EF, TimeTheme.NIGHT.text());
        assertTrue(TimeTheme.NIGHT.night());
    }

    @Test public void timeSlotBoundariesFollowIssue5Spec() {
        var prefs = new MemoryPrefs();
        LocalDate d = LocalDate.of(2026, 12, 20);
        assertEquals(TimeTheme.Slot.NIGHT, TimeTheme.slotFor(5.99, d, prefs));
        assertEquals(TimeTheme.Slot.MORNING, TimeTheme.slotFor(6.00, d, prefs));
        assertEquals(TimeTheme.Slot.MORNING, TimeTheme.slotFor(9.99, d, prefs));
        TimeTheme.Slot day10 = TimeTheme.slotFor(10.00, d, prefs);
        assertTrue(day10 == TimeTheme.Slot.DAY_SKY || day10 == TimeTheme.Slot.DAY_SAKURA);
        assertEquals(day10, TimeTheme.slotFor(15.99, d, prefs));
        assertEquals(TimeTheme.Slot.EVENING, TimeTheme.slotFor(16.00, d, prefs));
        assertEquals(TimeTheme.Slot.EVENING, TimeTheme.slotFor(18.99, d, prefs));
        assertEquals(TimeTheme.Slot.NIGHT, TimeTheme.slotFor(19.00, d, prefs));
        assertEquals(TimeTheme.Slot.NIGHT, TimeTheme.slotFor(0.00, d, prefs));
    }

    @Test public void daytimeThemeIs5050AcrossDatesAndNeverRerollsOnSameDay() {
        int skyCount = 0;
        int sakuraCount = 0;
        LocalDate start = LocalDate.of(2026, 1, 1);
        for (int i = 0; i < 400; i++) {
            TimeTheme.Slot s = TimeTheme.daySlotForDate(start.plusDays(i));
            if (s == TimeTheme.Slot.DAY_SKY) skyCount++;
            else if (s == TimeTheme.Slot.DAY_SAKURA) sakuraCount++;
            else fail("Unexpected slot: " + s);
        }
        assertTrue("Sky ratio should be near 50%: " + skyCount, skyCount >= 165 && skyCount <= 235);
        assertEquals(400, skyCount + sakuraCount);

        // Same local date stays locked across repeated calls/restarts
        var prefs = new MemoryPrefs();
        LocalDate fixed = LocalDate.of(2026, 5, 14);
        TimeTheme.Slot first = TimeTheme.stableDaySlot(fixed, prefs);
        for (int r = 0; r < 20; r++) {
            assertEquals(first, TimeTheme.stableDaySlot(fixed, prefs));
        }
    }

    @Test public void allFiveThemesMeetWcagAaContrastAndNightReducesGlare() {
        for (TimeTheme.Slot slot : TimeTheme.Slot.values()) {
            TimeTheme.Palette p = TimeTheme.paletteFor(slot);
            assertTrue(slot + " text/bg >= 4.5", TimeTheme.contrastRatio(p.text(), p.bg()) >= 4.5);
            assertTrue(slot + " text/card >= 4.5", TimeTheme.contrastRatio(p.text(), p.card()) >= 4.5);
            assertTrue(slot + " muted/card >= 4.5", TimeTheme.contrastRatio(p.muted(), p.card()) >= 4.5);
            assertTrue(slot + " accentInk/card >= 4.5", TimeTheme.contrastRatio(p.accentInk(), p.card()) >= 4.5);
            assertTrue(slot + " accentInk/accentSoft >= 4.5", TimeTheme.contrastRatio(p.accentInk(), p.accentSoft()) >= 4.5);
            assertTrue(slot + " accentOnFill/accent >= 4.5", TimeTheme.contrastRatio(p.accentOnFill(), p.accent()) >= 4.5);
            assertTrue(slot + " danger/card >= 4.5", TimeTheme.contrastRatio(p.danger(), p.card()) >= 4.5);
            assertTrue(slot + " danger/dangerSoft >= 4.5", TimeTheme.contrastRatio(p.danger(), p.dangerSoft()) >= 4.5);
        }
        // Night background luminance must be dark (< 0.05) to prevent night glare
        assertTrue(TimeTheme.relativeLuminance(TimeTheme.NIGHT.bg()) < 0.05);
        assertTrue(TimeTheme.relativeLuminance(TimeTheme.NIGHT.card()) < 0.06);
    }

    @Test public void paletteLerpTransitionsSmoothlyWithoutAbruptJumps() {
        var mid = TimeTheme.lerp(TimeTheme.EVENING, TimeTheme.NIGHT, 0.5f);
        assertNotEquals(TimeTheme.EVENING.bg(), mid.bg());
        assertNotEquals(TimeTheme.NIGHT.bg(), mid.bg());
        assertEquals(TimeTheme.EVENING.bg(), TimeTheme.lerp(TimeTheme.EVENING, TimeTheme.NIGHT, 0f).bg());
        assertEquals(TimeTheme.NIGHT.bg(), TimeTheme.lerp(TimeTheme.EVENING, TimeTheme.NIGHT, 1f).bg());
    }

    // ==================== Phase 1: VerandaEnvironment ====================

    @Test public void verandaEnvironmentMapsAllFourSeasonsAndStableThreeHourWeather() {
        assertEquals(VerandaEnvironment.Season.SPRING, VerandaEnvironment.seasonForMonth(4));
        assertEquals(VerandaEnvironment.Season.SUMMER, VerandaEnvironment.seasonForMonth(7));
        assertEquals(VerandaEnvironment.Season.AUTUMN, VerandaEnvironment.seasonForMonth(10));
        assertEquals(VerandaEnvironment.Season.WINTER, VerandaEnvironment.seasonForMonth(12));
        assertEquals(VerandaEnvironment.Season.WINTER, VerandaEnvironment.seasonForMonth(1));

        // Same 3-hour block must NEVER re-roll on tab switch or chat
        LocalDate d = LocalDate.of(2026, 6, 15);
        var w12 = VerandaEnvironment.autoWeatherFor(d, 12);
        var w13 = VerandaEnvironment.autoWeatherFor(d, 13);
        var w14 = VerandaEnvironment.autoWeatherFor(d, 14);
        assertEquals(w12, w13);
        assertEquals(w13, w14);

        // Over 60 days x 8 blocks = 480 blocks, all 5 weather states including rain & after-rain appear
        Set<VerandaEnvironment.Weather> seen = EnumSet.noneOf(VerandaEnvironment.Weather.class);
        for (int day = 0; day < 60; day++) {
            for (int h = 0; h < 24; h += 3) {
                seen.add(VerandaEnvironment.autoWeatherFor(d.plusDays(day), h));
            }
        }
        assertEquals(5, seen.size());
    }

    @Test public void verandaEnvironmentHonorsRuntimeBudgetAndReducedMotion() {
        assertEquals(50L, VerandaEnvironment.frameIntervalMs(RuntimeBudget.Tier.FULL, false, false));
        assertEquals(66L, VerandaEnvironment.frameIntervalMs(RuntimeBudget.Tier.LIGHT, false, false));
        assertEquals(120L, VerandaEnvironment.frameIntervalMs(RuntimeBudget.Tier.MODERATE, false, false));
        assertEquals(333L, VerandaEnvironment.frameIntervalMs(RuntimeBudget.Tier.SEVERE, false, false));
        assertEquals(333L, VerandaEnvironment.frameIntervalMs(RuntimeBudget.Tier.FULL, true, false));
        assertEquals(0L, VerandaEnvironment.frameIntervalMs(RuntimeBudget.Tier.FULL, false, true));

        // Night has moon/stars; winter morning has stronger teacup steam than summer midday
        var nightClear = VerandaEnvironment.compute(22.0, VerandaEnvironment.Season.WINTER, VerandaEnvironment.Weather.CLEAR);
        var daySummer = VerandaEnvironment.compute(13.0, VerandaEnvironment.Season.SUMMER, VerandaEnvironment.Weather.CLEAR);
        var morningWinter = VerandaEnvironment.compute(7.5, VerandaEnvironment.Season.WINTER, VerandaEnvironment.Weather.RAIN);
        assertTrue(nightClear.moonStarVisibility() > 0.8f);
        assertEquals(0f, daySummer.moonStarVisibility(), 0.001f);
        assertTrue(morningWinter.steamVisibility() > daySummer.steamVisibility());
    }

    // ==================== Phase 3 & 4: OnboardingState & VerandaTutorial ====================

    @Test public void onboardingShowsForBrandNewInstallAndProtectsExistingUsers() {
        var fresh = new MemoryPrefs();
        assertTrue(OnboardingState.shouldShow(fresh, true, false, false));

        // Existing user with prior data or mode must NEVER be forced into onboarding
        var existing = new MemoryPrefs();
        existing.edit().putString("mode", "cloud").putBoolean("observe", true).apply();
        assertFalse(OnboardingState.shouldShow(existing, false, true, false));
        assertTrue(existing.getBoolean(OnboardingState.KEY_COMPLETED, false));
        assertEquals("cloud", existing.getString("mode", ""));
        assertTrue(existing.getBoolean("observe", false));

        // After completion, does not repeat on relaunch
        OnboardingState.complete(fresh);
        assertFalse(OnboardingState.shouldShow(fresh, false, false, false));
        // Explicit replay from Settings opens onboarding
        assertTrue(OnboardingState.shouldShow(fresh, false, false, true));
    }

    @Test public void onboardingInterruptResumeSkipAndConsentSeparationAreFailClosed() {
        var prefs = new MemoryPrefs();
        OnboardingState.saveStep(prefs, OnboardingState.STEP_HOW_TO_SPEND);
        assertTrue(OnboardingState.shouldShow(prefs, false, false, false));
        assertEquals(OnboardingState.STEP_HOW_TO_SPEND, OnboardingState.savedStep(prefs));

        // Step 3 must NEVER enable observe or shareContext
        OnboardingState.saveHowToSpend(prefs, SettingsMigration.PRESET_QUIET, OnboardingState.DEPTH_LIGHT,
                OnboardingState.REACT_BODY_ONLY, 90, OnboardingState.SIDE_LEFT,
                false, false, true, 0);
        assertFalse(prefs.getBoolean("observe", false));
        assertFalse(prefs.getBoolean("shareContext", false));
        assertEquals(30, prefs.getInt("observeCallsPerHour", 0));
        assertEquals(90, prefs.getInt("characterSize", 0));
        assertEquals(0, prefs.getInt("x", -1));

        // Step 5: audioContext requires observe; deepseekImages requires shareContext
        OnboardingState.saveObserveConsent(prefs, false, true, false, true);
        assertFalse(prefs.getBoolean("observe", true));
        assertFalse(prefs.getBoolean("audioContext", true));
        assertFalse(prefs.getBoolean("shareContext", true));
        assertFalse(prefs.getBoolean("deepseekImages", true));

        // Explicit observe ON + cloud OFF keeps cloud strictly OFF
        OnboardingState.saveObserveConsent(prefs, true, true, false, true);
        assertTrue(prefs.getBoolean("observe", false));
        assertTrue(prefs.getBoolean("audioContext", false));
        assertFalse(prefs.getBoolean("shareContext", true));
        assertFalse(prefs.getBoolean("deepseekImages", true));

        // Skip path is fail-closed
        var skipped = new MemoryPrefs();
        OnboardingState.skipSafely(skipped);
        assertTrue(skipped.getBoolean(OnboardingState.KEY_COMPLETED, false));
        assertFalse(skipped.getBoolean("observe", true));
        assertFalse(skipped.getBoolean("shareContext", true));
        assertEquals(Ai.DEVICE, skipped.getString("mode", ""));
    }

    @Test public void onboardingLivePreviewsUseExistingClipsAndZeroApiCalls() {
        for (String p : new String[]{SettingsMigration.PRESET_QUIET, SettingsMigration.PRESET_BALANCED, SettingsMigration.PRESET_LIVELY}) {
            var rx = OnboardingState.previewForFrequency(p);
            assertFalse(rx.clipId().isEmpty());
            assertFalse(rx.bubbleText().isEmpty());
        }
        assertTrue(OnboardingState.greetingForName("太郎").contains("太郎さん"));
        assertFalse(OnboardingState.greetingForName("").contains("さん"));
    }

    @Test public void interactiveTutorialShowsOneHintAtATimeNeverRepeatsAndCanReset() {
        var prefs = new MemoryPrefs();
        assertEquals(VerandaTutorial.Step.TAP_CHARACTER, VerandaTutorial.nextHomeHint(prefs, false));
        VerandaTutorial.markDone(prefs, VerandaTutorial.Step.TAP_CHARACTER);
        assertEquals(VerandaTutorial.Step.TOGETHER_START, VerandaTutorial.nextHomeHint(prefs, false));
        VerandaTutorial.markDone(prefs, VerandaTutorial.Step.TOGETHER_START);
        assertNull(VerandaTutorial.nextHomeHint(prefs, false));
        assertEquals(VerandaTutorial.Step.STOP_OBSERVATION, VerandaTutorial.nextHomeHint(prefs, true));
        VerandaTutorial.markDone(prefs, VerandaTutorial.Step.STOP_OBSERVATION);
        assertNull(VerandaTutorial.nextHomeHint(prefs, true));

        // Completing all tutorials must NEVER turn on observe or cloud sharing
        assertFalse(prefs.getBoolean("observe", false));
        assertFalse(prefs.getBoolean("shareContext", false));

        // Reset restores replay cleanly
        VerandaTutorial.resetAll(prefs);
        assertEquals(VerandaTutorial.Step.TAP_CHARACTER, VerandaTutorial.nextHomeHint(prefs, false));
        assertEquals(VerandaTutorial.Step.MEMORIES_VIEW, VerandaTutorial.nextMemoriesHint(prefs));
    }

    @Test public void onboardingPsdTachieStepAndVerandaHintAreFailClosed() {
        assertEquals(7, OnboardingState.TOTAL_STEPS);
        assertEquals(1, OnboardingState.STEP_TACHIE_SETUP);
        assertEquals(6, OnboardingState.STEP_READY);
        for (int i = 0; i < OnboardingState.TOTAL_STEPS; i++) {
            String title = OnboardingState.stepTitle(i);
            assertNotNull(title);
            assertFalse("stepTitle(" + i + ") must not be blank", title.isBlank());
        }

        var prefs = new MemoryPrefs();
        OnboardingState.saveStep(prefs, OnboardingState.STEP_TACHIE_SETUP);
        assertEquals(OnboardingState.STEP_TACHIE_SETUP, OnboardingState.savedStep(prefs));

        assertEquals("https://seiga.nicovideo.jp/seiga/im10573336", OnboardingState.PSD_TACHIE_SOURCE_URL);
        assertTrue(OnboardingState.PSD_TACHIE_SOURCE_URL.startsWith("https://"));
        assertTrue(OnboardingState.PSD_TACHIE_SOURCE_LABEL.contains("im10573336"));
        assertTrue(OnboardingState.PSD_TACHIE_SOURCE_LABEL.contains("akihiyo"));

        assertTrue(OnboardingState.tachieStatusSummary(false, false, "", 0).contains("未取り込み"));
        assertTrue(OnboardingState.tachieStatusSummary(true, false, "itako1.01.psd", 18).contains("取り込み済み"));
        assertTrue(OnboardingState.tachieStatusSummary(true, false, "itako1.01.psd", 18).contains("18表情"));
        assertTrue(OnboardingState.tachieStatusSummary(false, true, "itako.psd", 20).contains("内蔵"));

        for (String exp : new String[]{"happy", "surprise", "shy", "think", "other"}) {
            var rx = OnboardingState.previewForTachieExpression(exp);
            assertFalse(rx.clipId().isEmpty());
            assertFalse(rx.expression().isEmpty());
            assertFalse(rx.bubbleText().isEmpty());
        }

        OnboardingState.saveTachiePreference(prefs, true);
        assertTrue(prefs.getBoolean("usePsdTachie", false));
        assertFalse(prefs.getBoolean("observe", false));
        assertFalse(prefs.getBoolean("audioContext", false));
        assertFalse(prefs.getBoolean("shareContext", false));
        assertFalse(prefs.getBoolean("deepseekImages", false));

        // Extended VerandaTutorial home hint suggests PSD setup only when not yet available
        var tutPrefs = new MemoryPrefs();
        assertEquals(VerandaTutorial.Step.TAP_CHARACTER, VerandaTutorial.nextHomeHint(tutPrefs, false, false));
        VerandaTutorial.markDone(tutPrefs, VerandaTutorial.Step.TAP_CHARACTER);
        assertEquals(VerandaTutorial.Step.TOGETHER_START, VerandaTutorial.nextHomeHint(tutPrefs, false, false));
        VerandaTutorial.markDone(tutPrefs, VerandaTutorial.Step.TOGETHER_START);
        assertEquals(VerandaTutorial.Step.TACHIE_SETUP, VerandaTutorial.nextHomeHint(tutPrefs, false, false));
        assertNull(VerandaTutorial.nextHomeHint(tutPrefs, false, true));
        VerandaTutorial.markDone(tutPrefs, VerandaTutorial.Step.TACHIE_SETUP);
        assertNull(VerandaTutorial.nextHomeHint(tutPrefs, false, false));
        VerandaTutorial.resetAll(tutPrefs);
        assertFalse(VerandaTutorial.isDone(tutPrefs, VerandaTutorial.Step.TACHIE_SETUP));
    }

    // ==================== Phase 5 & 6: SpeechBubbleStyle & SpeechExpressionDirector ====================

    @Test public void speechBubbleAllElevenEmotionsHaveNonColorCuesAndWcagAaContrastAcrossAllThemes() {
        for (SpeechBubbleStyle.Emotion emotion : SpeechBubbleStyle.Emotion.values()) {
            if (emotion != SpeechBubbleStyle.Emotion.NORMAL) {
                assertFalse("Emotion " + emotion + " must have non-color cue tag", emotion.cueTag.isEmpty());
            }
            for (TimeTheme.Slot slot : TimeTheme.Slot.values()) {
                TimeTheme.Palette palette = TimeTheme.paletteFor(slot);
                var visual = SpeechBubbleStyle.visualFor(emotion, palette, false);
                int opaqueFill = (visual.fillArgb() & 0x00FFFFFF) | 0xFF000000;
                double textContrast = TimeTheme.contrastRatio(visual.textArgb(), opaqueFill);
                assertTrue("Bubble text contrast >= 4.5 for " + emotion + " on " + slot + " (was " + textContrast + ")",
                        textContrast >= 4.5);
                var reducedVisual = SpeechBubbleStyle.visualFor(emotion, palette, true);
                assertEquals(0L, reducedVisual.beatDelayMs());
                assertEquals(0L, reducedVisual.entranceMs());
            }
        }
    }

    @Test public void speechBubbleReadingDurationAndExpandPreventSilentTruncation() {
        long shortMs = SpeechBubbleStyle.readingDurationMs("やったね！", SpeechBubbleStyle.Emotion.JOY, false);
        long medMs = SpeechBubbleStyle.readingDurationMs("今の展開はすごく面白かったですね。次の場面も気になります。", SpeechBubbleStyle.Emotion.NORMAL, false);
        long longMs = SpeechBubbleStyle.readingDurationMs(
                "さっきの台詞と最初の場面が綺麗に繋がっていましたね。主人公がなぜあの選択をしたのか、もう少し先の展開を見守りながら一緒に整理しましょう。気になることがあればいつでも話しかけてくださいね。",
                SpeechBubbleStyle.Emotion.INSIGHT, false);
        assertTrue(shortMs >= 4200L && shortMs <= 6500L);
        assertTrue(medMs > shortMs);
        assertTrue(longMs > medMs && longMs <= 26000L);
        assertEquals(0L, SpeechBubbleStyle.readingDurationMs("長文テスト", SpeechBubbleStyle.Emotion.INSIGHT, true));

        assertFalse(SpeechBubbleStyle.needsExpand("短い反応です。"));
        assertTrue(SpeechBubbleStyle.needsExpand("あ".repeat(90)));
        assertTrue(SpeechBubbleStyle.needsExpand("1行目\n2行目\n3行目\n4行目"));
    }

    @Test public void speechExpressionDirectorSeparatesBodyAndBubbleAndFencesEmergencyStop() {
        var director = new SpeechExpressionDirector();
        var failCue = director.plan(SpeechExpressionDirector.Scenario.GAME_FAIL,
                SpeechBubbleStyle.Emotion.TSUKKOMI, false, false);
        assertEquals("surprise", failCue.immediateBodyClip());
        assertEquals("head_shake", failCue.followUpBodyClip());
        assertTrue(failCue.bubbleLeadDelayMs() > 0L);
        assertTrue(director.canDeliver(failCue.generation(), false));

        var winCue = director.plan(SpeechExpressionDirector.Scenario.GAME_WIN,
                SpeechBubbleStyle.Emotion.JOY, true, false);
        assertEquals("win", winCue.immediateBodyClip());
        assertTrue(winCue.lipsyncProtected());

        // Emergency stop must immediately invalidate all pending delayed bubbles / late API replies
        director.onEmergencyStop();
        assertFalse(director.canDeliver(failCue.generation(), false));
        assertFalse(director.canDeliver(failCue.generation(), true));

        // User speaking cancels spontaneous beat immediately
        director.onResumeSession();
        var insightCue = director.plan(SpeechExpressionDirector.Scenario.ANIME_INSIGHT,
                SpeechBubbleStyle.Emotion.INSIGHT, false, false);
        assertTrue(director.canDeliver(insightCue.generation(), false));
        director.onUserSpeaking(true);
        assertFalse(director.canDeliver(insightCue.generation(), false));
    }

    @Test public void occAndLegacyEmotionClassificationNeedsZeroLlmCalls() {
        assertEquals(SpeechBubbleStyle.Emotion.JOY, SpeechBubbleStyle.fromOcc("joy", 0.7));
        assertEquals(SpeechBubbleStyle.Emotion.SURPRISE, SpeechBubbleStyle.fromOcc("surprise", 0.8));
        assertEquals(SpeechBubbleStyle.Emotion.INSIGHT, SpeechBubbleStyle.fromOcc("interest", 0.6));
        assertEquals(SpeechBubbleStyle.Emotion.URGENT, SpeechBubbleStyle.fromOcc("fear", 0.85));
        assertEquals(SpeechBubbleStyle.Emotion.TSUKKOMI, SpeechBubbleStyle.classify("", "", "ちょっと待って、そっち！？"));
        assertEquals(SpeechBubbleStyle.Emotion.RECALL, SpeechBubbleStyle.classify("思い出", "", "前にもありましたね"));
    }
}

package dev.muse.plus;

import java.time.LocalDate;
import java.time.ZonedDateTime;

/**
 * Pure Java environmental state engine for the Engawa Veranda (Phase 1 / Issue #5 §2, §10.2).
 *
 * <p>Keeps a single house and garden composition while evolving:</p>
 * <ul>
 *   <li>Local time-of-day lighting (06-10 Morning, 10-16 Day, 16-19 Evening, 19-06 Night)</li>
 *   <li>4 seasons (Spring, Summer, Autumn, Winter) from local calendar month</li>
 *   <li>In-app deterministic weather &amp; wind cycle (Clear, Breezy, Cloudy, Rain, After-Rain)
 *       locked to 3-hour local blocks so chat or tab switching never re-rolls weather</li>
 *   <li>Frame rate &amp; effect throttling aligned with RuntimeBudget, power save, and reduced motion</li>
 * </ul>
 *
 * <p>Zero external weather API calls and zero location permissions.</p>
 */
final class VerandaEnvironment {
    enum Season {
        SPRING("春"),
        SUMMER("夏"),
        AUTUMN("秋"),
        WINTER("冬");

        final String label;
        Season(String label) { this.label = label; }
    }

    enum Weather {
        CLEAR("晴れ"),
        BREEZY("そよ風"),
        CLOUDY("うす曇り"),
        RAIN("雨"),
        AFTER_RAIN("雨上がり");

        final String label;
        Weather(String label) { this.label = label; }
    }

    record State(
            Season season,
            Weather weather,
            double localHour,
            float daylight,
            float sunElevation,
            float windStrength,
            float cloudDensity,
            float rainIntensity,
            float afterRainGlow,
            float steamVisibility,
            float moonStarVisibility,
            int foliageTintArgb,
            int skyWashArgb
    ) {
        boolean isRaining() { return weather == Weather.RAIN; }
        boolean hasDrops() { return weather == Weather.RAIN || weather == Weather.AFTER_RAIN; }
    }

    /** Maps local calendar month (1..12) to the 4 Japanese veranda seasons. */
    static Season seasonForMonth(int month) {
        return switch (month) {
            case 3, 4, 5 -> Season.SPRING;
            case 6, 7, 8 -> Season.SUMMER;
            case 9, 10, 11 -> Season.AUTUMN;
            default -> Season.WINTER;
        };
    }

    /**
     * Deterministic in-app weather for a 3-hour local time block.
     * Weighted slightly toward breeze and rain (~35% breezy, ~24% rain, ~10% after-rain,
     * ~18% clear, ~13% cloudy) per Issue #5 §10.2 so living motion is gently felt,
     * while staying 100% stable across tab switches, chats, and app resumes within the same block.
     */
    static Weather autoWeatherFor(LocalDate date, int hourOfDay) {
        LocalDate d = date == null ? LocalDate.of(2026, 4, 1) : date;
        int block = Math.floorMod(hourOfDay, 24) / 3; // 0..7 (3-hour stable blocks)
        int curRoll = rollBucket(d.toEpochDay(), block);
        if (curRoll < 24) return Weather.RAIN;
        // If the immediately preceding 3-hour block was raining, gently show AFTER_RAIN
        long prevDay = block == 0 ? d.toEpochDay() - 1 : d.toEpochDay();
        int prevBlock = block == 0 ? 7 : block - 1;
        if (rollBucket(prevDay, prevBlock) < 24 && curRoll < 68) return Weather.AFTER_RAIN;
        if (curRoll < 59) return Weather.BREEZY;
        if (curRoll < 74) return Weather.CLOUDY;
        return Weather.CLEAR;
    }

    private static int rollBucket(long epochDay, int block) {
        long z = epochDay * 31L + block + 0x517CC1B727220A95L;
        z = (z ^ (z >>> 30)) * 0xBF58476D1CE4E5B9L;
        z = (z ^ (z >>> 27)) * 0x94D049BB133111EBL;
        z = z ^ (z >>> 31);
        return (int) Math.floorMod(z, 100L);
    }

    /** Computes full environmental rendering state for the veranda. */
    static State compute(ZonedDateTime now, boolean manualRainOverride,
                         Season seasonOverride, Weather weatherOverride) {
        ZonedDateTime t = now == null ? ZonedDateTime.now() : now;
        double hour = t.getHour() + t.getMinute() / 60.0;
        Season season = seasonOverride != null ? seasonOverride : seasonForMonth(t.getMonthValue());
        Weather weather = weatherOverride != null
                ? weatherOverride
                : (manualRainOverride ? Weather.RAIN : autoWeatherFor(t.toLocalDate(), t.getHour()));
        return compute(hour, season, weather);
    }

    static State compute(double localHour, Season season, Weather weather) {
        double h = ((localHour % 24.0) + 24.0) % 24.0;
        Season s = season == null ? Season.SPRING : season;
        Weather w = weather == null ? Weather.CLEAR : weather;

        float daylight;
        if (h < 5.5) daylight = 0f;
        else if (h < 7.0) daylight = (float) ((h - 5.5) / 1.5) * 0.85f;
        else if (h < 16.0) daylight = 1.0f;
        else if (h < 19.0) daylight = 1.0f - (float) ((h - 16.0) / 3.0) * 0.65f;
        else if (h < 20.0) daylight = 0.35f * (1f - (float) (h - 19.0));
        else daylight = 0f;

        // Seasonal solar peak height (Summer highest, Winter lower warm-crisp angle)
        float seasonalSunPeak = switch (s) {
            case SUMMER -> 1.00f;
            case SPRING -> 0.82f;
            case AUTUMN -> 0.72f;
            case WINTER -> 0.56f;
        };
        float sunProgress = (float) Math.max(0.0, Math.sin(Math.max(0.0, Math.min(1.0, (h - 6.0) / 13.0)) * Math.PI));
        float sunElevation = sunProgress * seasonalSunPeak;

        float windStrength = switch (w) {
            case CLEAR -> 0.28f;
            case BREEZY -> 0.82f;
            case CLOUDY -> 0.45f;
            case RAIN -> 0.68f;
            case AFTER_RAIN -> 0.38f;
        };
        float cloudDensity = switch (w) {
            case CLEAR -> s == Season.SUMMER ? 0.36f : 0.22f;
            case BREEZY -> 0.42f;
            case CLOUDY -> 0.78f;
            case RAIN -> 0.88f;
            case AFTER_RAIN -> 0.48f;
        };
        float rainIntensity = w == Weather.RAIN ? 1.0f : 0.0f;
        float afterRainGlow = w == Weather.AFTER_RAIN ? 1.0f : 0.0f;

        // Teacup steam is cozier and more visible in cooler mornings, evenings, winter, or rain
        float coolFactor = (s == Season.WINTER ? 0.45f : s == Season.AUTUMN ? 0.25f : 0.10f)
                + (w == Weather.RAIN ? 0.25f : 0f)
                + (h < 9.5 || h >= 17.5 ? 0.25f : 0f);
        float steamVisibility = Math.min(1.0f, 0.35f + coolFactor);

        // Moon & stars visible at night when not heavily raining
        float moonStarVisibility = (daylight < 0.20f)
                ? (1f - daylight * 5f) * (w == Weather.RAIN ? 0.12f : w == Weather.CLOUDY ? 0.45f : 1.0f)
                : 0f;

        // Seasonal tint washes over the composition-locked garden illustration (subtle, never obscures art)
        int foliageTint = switch (s) {
            case SPRING -> 0x10B6E3A8; // fresh tender green wash
            case SUMMER -> 0x20358A4A; // lush deep summer green
            case AUTUMN -> 0x26D97A2B; // warm crimson-amber maple autumn
            case WINTER -> 0x1EA6C0D8; // crisp cool winter air
        };
        int skyWash = switch (s) {
            case SPRING -> daylight > 0.3f ? 0x0CFFE8EE : 0x00000000;
            case SUMMER -> daylight > 0.3f ? 0x1680C8FF : 0x00000000;
            case AUTUMN -> daylight > 0.3f ? 0x18F2B06B : 0x00000000;
            case WINTER -> daylight > 0.3f ? 0x1AC8E0F4 : 0x142A3E68;
        };
        if (w == Weather.AFTER_RAIN && daylight > 0.2f) {
            skyWash = 0x1ADFF4FF; // crisp sunlit post-rain mist
        }

        return new State(s, w, h, daylight, sunElevation, windStrength, cloudDensity,
                rainIntensity, afterRainGlow, steamVisibility, moonStarVisibility,
                foliageTint, skyWash);
    }

    /**
     * Frame interval (ms) aligned with Issue #5 §10.2 (15-30fps candidate), RuntimeBudget,
     * power-save mode, and reduced-motion accessibility. Returns 0 when animation should stay static.
     */
    static long frameIntervalMs(RuntimeBudget.Tier tier, boolean powerSave, boolean reducedMotion) {
        if (reducedMotion) return 0L;
        if (powerSave || tier == RuntimeBudget.Tier.SEVERE) return 333L; // ~3 fps low-power ambient
        if (tier == RuntimeBudget.Tier.MODERATE) return 120L;            // ~8 fps thermal backoff
        if (tier == RuntimeBudget.Tier.LIGHT) return 66L;                // ~15 fps light backoff
        return 50L;                                                      // 20 fps standard lightweight veranda
    }

    private VerandaEnvironment() {}
}

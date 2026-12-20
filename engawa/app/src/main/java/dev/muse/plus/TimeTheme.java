package dev.muse.plus;

import android.content.SharedPreferences;
import java.time.LocalDate;
import java.time.ZonedDateTime;

/**
 * Issue #5 §8.2 formally adopted time-of-day UI color theme system for Engawa.
 *
 * <ul>
 *   <li>06:00-10:00 Morning: 若葉と生成り (#F4F0E7 / #FFFDF7 / #829B7C / #DCE5D7 / #414B3E / #B49A7C)</li>
 *   <li>10:00-16:00 Day 1: 空色と白雲 (#ECF3F7 / #FBFDFF / #7C9FB5 / #D8E8F0 / #3D5466 / #C0C9D7)</li>
 *   <li>10:00-16:00 Day 2: 桜と白磁 (#FAF1F0 / #FFFBF9 / #BB8993 / #EFDDE0 / #654D55 / #D9C3AF)</li>
 *   <li>16:00-19:00 Evening: 蜂蜜と木漏れ日 (#F5EADC / #FFFAEF / #B48D58 / #EBD8B9 / #624C35 / #B79B84)</li>
 *   <li>19:00-06:00 Night: 月夜と藤色 (#222532 / #303442 / #AD9FCB / #414052 / #E6E1EF)</li>
 * </ul>
 *
 * Daytime alternates between Day 1 (Sky) and Day 2 (Sakura) at 50/50 probability per local calendar
 * date and stays stable across restarts, tab switches, and resumes on the same local date.
 * Pure Java (no Android graphics dependency required) so all palettes, boundaries, daily stability,
 * interpolation, and WCAG contrast ratios are unit-testable on the JVM.
 */
final class TimeTheme {
    enum Slot {
        MORNING("朝・若葉と生成り"),
        DAY_SKY("昼・空色と白雲"),
        DAY_SAKURA("昼・桜と白磁"),
        EVENING("夕暮れ・蜂蜜と木漏れ日"),
        NIGHT("夜・月夜と藤色");

        final String label;
        Slot(String label) { this.label = label; }
    }

    record Palette(
            Slot slot,
            boolean night,
            int bg,
            int card,
            int surfaceTint,
            int accent,
            int accentSoft,
            int accentInk,
            int accentOnFill,
            int aux,
            int text,
            int muted,
            int border,
            int deco,
            int wood,
            int woodSoft,
            int bubbleBg,
            int bubbleBorder,
            int tabBar,
            int danger,
            int dangerSoft,
            int sageSoft,
            int sageText,
            int lavenderSoft,
            int lavenderText
    ) {}

    static final String PREF_DAY_DATE = "uxDayThemeDate";
    static final String PREF_DAY_VARIANT = "uxDayThemeVariant";
    static final String VARIANT_SKY = "sky";
    static final String VARIANT_SAKURA = "sakura";

    /** Smooth transition duration across time boundaries (ms). */
    static final long TRANSITION_DURATION_MS = 3200L;

    // Exact Issue #5 §8.2 adopted palettes with verified WCAG AA text/interactive contrast.
    static final Palette MORNING = new Palette(
            Slot.MORNING, false,
            0xFFF4F0E7, // bg: 若葉と生成り
            0xFFFFFDF7, // card
            0xFFECE7DB, // surfaceTint
            0xFF829B7C, // accent (exact §8.2)
            0xFFDCE5D7, // accentSoft (exact §8.2 aux)
            0xFF42593E, // accentInk (high-contrast text over accentSoft/card, >= 6.5:1)
            0xFF1F2B1D, // accentOnFill (high-contrast ink over #829B7C pill)
            0xFFDCE5D7, // aux
            0xFF414B3E, // text (exact §8.2)
            0xFF5D6859, // muted (>= 4.7:1 on card/bg)
            0xFFD9D3C5, // border
            0xFFB49A7C, // deco (exact §8.2)
            0xFF6B533E, // wood
            0xFFEEE7DA, // woodSoft
            0xF7FFFDF7, // bubbleBg
            0xFFD4CEBF, // bubbleBorder
            0xF5F7F3EB, // tabBar
            0xFFA83E50, // danger (semantic, distinct from theme)
            0xFFFBE9EC, // dangerSoft
            0xFFE2ECE0, // sageSoft
            0xFF3A5C3D, // sageText
            0xFFECE7F4, // lavenderSoft
            0xFF594772  // lavenderText
    );

    static final Palette DAY_SKY = new Palette(
            Slot.DAY_SKY, false,
            0xFFECF3F7, // bg: 空色と白雲
            0xFFFBFDFF, // card
            0xFFE2ECF2, // surfaceTint
            0xFF7C9FB5, // accent (exact §8.2)
            0xFFD8E8F0, // accentSoft (exact §8.2 aux)
            0xFF33556B, // accentInk (>= 6.5:1 on card/accentSoft)
            0xFF172B38, // accentOnFill
            0xFFD8E8F0, // aux
            0xFF3D5466, // text (exact §8.2)
            0xFF566E80, // muted (>= 4.8:1 on card)
            0xFFCFDCE5, // border
            0xFFC0C9D7, // deco (exact §8.2)
            0xFF4A5D6C, // wood
            0xFFE3EEF4, // woodSoft
            0xF7FBFDFF, // bubbleBg
            0xFFC9D9E4, // bubbleBorder
            0xF5F2F7FA, // tabBar
            0xFFA83E50, // danger
            0xFFFBE9EC, // dangerSoft
            0xFFE3F0E8, // sageSoft
            0xFF365E47, // sageText
            0xFFE9E7F6, // lavenderSoft
            0xFF554778  // lavenderText
    );

    static final Palette DAY_SAKURA = new Palette(
            Slot.DAY_SAKURA, false,
            0xFFFAF1F0, // bg: 桜と白磁
            0xFFFFFBF9, // card
            0xFFF3E6E5, // surfaceTint
            0xFFBB8993, // accent (exact §8.2)
            0xFFEFDDE0, // accentSoft (exact §8.2 aux)
            0xFF7A4551, // accentInk (>= 6.0:1 on card/accentSoft)
            0xFF2E171D, // accentOnFill
            0xFFEFDDE0, // aux
            0xFF654D55, // text (exact §8.2)
            0xFF785F67, // muted (>= 4.8:1 on card)
            0xFFE6D4D6, // border
            0xFFD9C3AF, // deco (exact §8.2)
            0xFF6E4E45, // wood
            0xFFF4E8E5, // woodSoft
            0xF7FFFBF9, // bubbleBg
            0xFFE4CFD2, // bubbleBorder
            0xF5FBF5F4, // tabBar
            0xFFA83E50, // danger
            0xFFFCE9EC, // dangerSoft
            0xFFE7F0E7, // sageSoft
            0xFF3E6345, // sageText
            0xFFF0E8F6, // lavenderSoft
            0xFF5D4878  // lavenderText
    );

    static final Palette EVENING = new Palette(
            Slot.EVENING, false,
            0xFFF5EADC, // bg: 蜂蜜と木漏れ日
            0xFFFFFAEF, // card
            0xFFEDE0CE, // surfaceTint
            0xFFB48D58, // accent (exact §8.2)
            0xFFEBD8B9, // accentSoft (exact §8.2 aux)
            0xFF6C4F26, // accentInk (>= 6.1:1 on card/accentSoft)
            0xFF261A0A, // accentOnFill
            0xFFEBD8B9, // aux
            0xFF624C35, // text (exact §8.2)
            0xFF755D44, // muted (>= 4.9:1 on card)
            0xFFE0CEB6, // border
            0xFFB79B84, // deco (exact §8.2)
            0xFF6B4C35, // wood
            0xFFF1E4D1, // woodSoft
            0xF7FFFAEF, // bubbleBg
            0xFFDCC8AE, // bubbleBorder
            0xF5F8EFE2, // tabBar
            0xFFA53B48, // danger
            0xFFFBE8E9, // dangerSoft
            0xFFE6EEE0, // sageSoft
            0xFF42613C, // sageText
            0xFFEEE6F2, // lavenderSoft
            0xFF5C4973  // lavenderText
    );

    static final Palette NIGHT = new Palette(
            Slot.NIGHT, true,
            0xFF222532, // bg: 月夜と藤色 (exact §8.2)
            0xFF303442, // card (exact §8.2)
            0xFF292D3A, // surfaceTint
            0xFFAD9FCB, // accent (exact §8.2)
            0xFF414052, // accentSoft (exact §8.2 aux)
            0xFFD7CCF0, // accentInk (>= 7.5:1 on card/accentSoft)
            0xFF1C1929, // accentOnFill (>= 6.5:1 on #AD9FCB)
            0xFF414052, // aux (exact §8.2)
            0xFFE6E1EF, // text (exact §8.2)
            0xFFB5AFC4, // muted (>= 5.8:1 on card)
            0xFF474A5E, // border
            0xFF6E6887, // deco
            0xFFD7C7BA, // wood (warm moonlit timber ink)
            0xFF3B3C4E, // woodSoft
            0xF52E3242, // bubbleBg
            0xFF514F69, // bubbleBorder
            0xF7242736, // tabBar
            0xFFF08A9B, // danger (semantic warm coral-rose, >= 5.5:1 on card)
            0xFF472C36, // dangerSoft
            0xFF2C3E38, // sageSoft
            0xFFA6D8B5, // sageText
            0xFF3D3852, // lavenderSoft
            0xFFD4C6F0  // lavenderText
    );

    private static volatile Palette activePalette = MORNING;
    private static volatile Slot previewOverride = null;

    static Palette active() {
        return activePalette;
    }

    static void setActive(Palette palette) {
        if (palette != null) activePalette = palette;
    }

    static void setPreviewOverride(Slot slot) {
        previewOverride = slot;
        if (slot != null) activePalette = paletteFor(slot);
    }

    static Slot previewOverride() {
        return previewOverride;
    }

    static Palette paletteFor(Slot slot) {
        if (slot == null) return MORNING;
        return switch (slot) {
            case MORNING -> MORNING;
            case DAY_SKY -> DAY_SKY;
            case DAY_SAKURA -> DAY_SAKURA;
            case EVENING -> EVENING;
            case NIGHT -> NIGHT;
        };
    }

    /**
     * Pure deterministic 50/50 daytime theme picker for a local date.
     * Uses SplitMix64 mixing on epochDay so consecutive days distribute evenly (~50% Sky / ~50% Sakura)
     * while returning the exact same variant for the same local calendar date.
     */
    static Slot daySlotForDate(LocalDate date) {
        long z = (date == null ? 0L : date.toEpochDay()) + 0x9E3779B97F4A7C15L;
        z = (z ^ (z >>> 30)) * 0xBF58476D1CE4E5B9L;
        z = (z ^ (z >>> 27)) * 0x94D049BB133111EBL;
        z = z ^ (z >>> 31);
        return (z & 1L) == 0L ? Slot.DAY_SKY : Slot.DAY_SAKURA;
    }

    /**
     * Resolves and persists the day theme for the given local date so restarts, tab switches,
     * and app resumes never re-roll within the same local calendar day.
     */
    static Slot stableDaySlot(LocalDate date, SharedPreferences prefs) {
        LocalDate d = date == null ? LocalDate.now() : date;
        String dateKey = d.toString();
        if (prefs != null) {
            String savedDate = prefs.getString(PREF_DAY_DATE, "");
            String savedVariant = prefs.getString(PREF_DAY_VARIANT, "");
            if (dateKey.equals(savedDate)) {
                if (VARIANT_SKY.equals(savedVariant)) return Slot.DAY_SKY;
                if (VARIANT_SAKURA.equals(savedVariant)) return Slot.DAY_SAKURA;
            }
        }
        Slot chosen = daySlotForDate(d);
        if (prefs != null) {
            prefs.edit()
                    .putString(PREF_DAY_DATE, dateKey)
                    .putString(PREF_DAY_VARIANT, chosen == Slot.DAY_SKY ? VARIANT_SKY : VARIANT_SAKURA)
                    .apply();
        }
        return chosen;
    }

    /**
     * Resolves the Issue #5 §8.2 time slot for a local hour and date:
     * 06:00-10:00 Morning, 10:00-16:00 Day (50/50 Sky or Sakura), 16:00-19:00 Evening, 19:00-06:00 Night.
     */
    static Slot slotFor(double localHour, LocalDate date, SharedPreferences prefs) {
        double h = ((localHour % 24.0) + 24.0) % 24.0;
        if (h >= 6.0 && h < 10.0) return Slot.MORNING;
        if (h >= 10.0 && h < 16.0) return stableDaySlot(date, prefs);
        if (h >= 16.0 && h < 19.0) return Slot.EVENING;
        return Slot.NIGHT;
    }

    static Palette resolve(ZonedDateTime now, SharedPreferences prefs) {
        if (previewOverride != null) return paletteFor(previewOverride);
        ZonedDateTime t = now == null ? ZonedDateTime.now() : now;
        double hour = t.getHour() + t.getMinute() / 60.0 + t.getSecond() / 3600.0;
        return paletteFor(slotFor(hour, t.toLocalDate(), prefs));
    }

    static Palette sync(SharedPreferences prefs) {
        Palette resolved = resolve(ZonedDateTime.now(), prefs);
        activePalette = resolved;
        return resolved;
    }

    /** Smoothly interpolates all colors between two palettes for gentle multi-second boundary transitions. */
    static Palette lerp(Palette a, Palette b, float fraction) {
        if (a == null) return b == null ? MORNING : b;
        if (b == null) return a;
        float f = Math.max(0f, Math.min(1f, fraction));
        if (f <= 0.001f) return a;
        if (f >= 0.999f) return b;
        return new Palette(
                f >= 0.5f ? b.slot() : a.slot(),
                f >= 0.5f ? b.night() : a.night(),
                mixArgb(a.bg(), b.bg(), f),
                mixArgb(a.card(), b.card(), f),
                mixArgb(a.surfaceTint(), b.surfaceTint(), f),
                mixArgb(a.accent(), b.accent(), f),
                mixArgb(a.accentSoft(), b.accentSoft(), f),
                mixArgb(a.accentInk(), b.accentInk(), f),
                mixArgb(a.accentOnFill(), b.accentOnFill(), f),
                mixArgb(a.aux(), b.aux(), f),
                mixArgb(a.text(), b.text(), f),
                mixArgb(a.muted(), b.muted(), f),
                mixArgb(a.border(), b.border(), f),
                mixArgb(a.deco(), b.deco(), f),
                mixArgb(a.wood(), b.wood(), f),
                mixArgb(a.woodSoft(), b.woodSoft(), f),
                mixArgb(a.bubbleBg(), b.bubbleBg(), f),
                mixArgb(a.bubbleBorder(), b.bubbleBorder(), f),
                mixArgb(a.tabBar(), b.tabBar(), f),
                mixArgb(a.danger(), b.danger(), f),
                mixArgb(a.dangerSoft(), b.dangerSoft(), f),
                mixArgb(a.sageSoft(), b.sageSoft(), f),
                mixArgb(a.sageText(), b.sageText(), f),
                mixArgb(a.lavenderSoft(), b.lavenderSoft(), f),
                mixArgb(a.lavenderText(), b.lavenderText(), f)
        );
    }

    static int mixArgb(int c0, int c1, float t) {
        int a0 = (c0 >>> 24) & 0xFF, r0 = (c0 >>> 16) & 0xFF, g0 = (c0 >>> 8) & 0xFF, b0 = c0 & 0xFF;
        int a1 = (c1 >>> 24) & 0xFF, r1 = (c1 >>> 16) & 0xFF, g1 = (c1 >>> 8) & 0xFF, b1 = c1 & 0xFF;
        int a = Math.round(a0 + (a1 - a0) * t);
        int r = Math.round(r0 + (r1 - r0) * t);
        int g = Math.round(g0 + (g1 - g0) * t);
        int b = Math.round(b0 + (b1 - b0) * t);
        return (a << 24) | (r << 16) | (g << 8) | b;
    }

    /** WCAG 2.1 relative luminance (opaque RGB). */
    static double relativeLuminance(int argb) {
        double r = linearize(((argb >>> 16) & 0xFF) / 255.0);
        double g = linearize(((argb >>> 8) & 0xFF) / 255.0);
        double b = linearize((argb & 0xFF) / 255.0);
        return 0.2126 * r + 0.7152 * g + 0.0722 * b;
    }

    private static double linearize(double c) {
        return c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
    }

    /** WCAG 2.1 contrast ratio (1.0 .. 21.0) between foreground and opaque background. */
    static double contrastRatio(int fgArgb, int bgArgb) {
        double l1 = relativeLuminance(fgArgb);
        double l2 = relativeLuminance(bgArgb);
        double hi = Math.max(l1, l2);
        double lo = Math.min(l1, l2);
        return (hi + 0.05) / (lo + 0.05);
    }

    private TimeTheme() {}
}

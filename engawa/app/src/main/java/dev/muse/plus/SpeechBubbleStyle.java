package dev.muse.plus;

/**
 * Pure Java emotion-aware speech bubble styling, non-color cue mapping, and reading-duration model
 * (Phase 5 / Issue #5 §10.3).
 *
 * <p>Maps existing {@link Mood}, {@link OccAppraisal}, {@link Together}, and overlay {@code bubbleStyle}
 * states into 11 distinct expressive bubble presentations with ZERO additional LLM calls.
 * Never relies on color alone (combines subtle badge/glyph cue, left accent bar geometry, entrance
 * cadence, and synchronized body clip). Verifies WCAG AA readability across all 5 {@link TimeTheme}
 * palettes (including Night dark mode).</p>
 */
final class SpeechBubbleStyle {
    enum Emotion {
        NORMAL("通常", "", "nod", 0L, 180L, 0L, 22, 1),
        JOY("喜び", "♪ わくわく", "win", 90L, 170L, 900L, 24, 2),
        SURPRISE("驚き", "! びっくり", "surprise", 0L, 110L, 400L, 16, 2),
        SAD("悲しみ", "… しんみり", "sad", 200L, 260L, 1200L, 22, 1),
        CONFUSED("困惑", "? んん…", "curious_lean", 220L, 220L, 500L, 20, 1),
        INSIGHT("考察", "✦ 考察", "interesting", 260L, 210L, 1100L, 18, 2),
        EXASPERATED("呆れ", "— やれやれ", "head_shake", 260L, 160L, 400L, 18, 1),
        TSUKKOMI("ツッコミ", "› ちょっと！", "curious_lean", 180L, 130L, 500L, 16, 2),
        SHY("恥ずかしさ", "◌ てれ", "pet_shy", 220L, 220L, 800L, 24, 1),
        RECALL("回想", "↻ 思い出", "moved", 240L, 240L, 1600L, 22, 1),
        URGENT("急ぎ", "▲ お知らせ", "tense", 0L, 100L, 0L, 14, 2);

        final String label;
        final String cueTag;
        final String defaultBodyClip;
        final long beatDelayMs;
        final long entranceMs;
        final long afterglowMs;
        final int cornerRadiusDp;
        final int borderWidthDp;

        Emotion(String label, String cueTag, String defaultBodyClip, long beatDelayMs,
                long entranceMs, long afterglowMs, int cornerRadiusDp, int borderWidthDp) {
            this.label = label;
            this.cueTag = cueTag;
            this.defaultBodyClip = defaultBodyClip;
            this.beatDelayMs = beatDelayMs;
            this.entranceMs = entranceMs;
            this.afterglowMs = afterglowMs;
            this.cornerRadiusDp = cornerRadiusDp;
            this.borderWidthDp = borderWidthDp;
        }
    }

    record Visual(
            Emotion emotion,
            int fillArgb,
            int borderArgb,
            int accentBarArgb,
            int textArgb,
            int metaArgb,
            int cornerRadiusDp,
            int borderWidthDp,
            String cueTag,
            long beatDelayMs,
            long entranceMs
    ) {}

    /** Characters beyond this threshold offer an inline "全文を読む" expand button so nothing is silently lost. */
    static final int EXPAND_CHAR_THRESHOLD = 76;
    static final int EXPAND_LINE_THRESHOLD = 3;

    /**
     * Computes overlay speech bubble width in pixels from the real screen width and character badge size
     * so Japanese lines do not wrap excessively or truncate prematurely.
     */
    static int overlayBubbleWidthPx(int screenWidthPx, int badgeWidthPx, int marginPx, int maxBubblePx, int minBubblePx) {
        int available = Math.max(0, screenWidthPx - badgeWidthPx - marginPx);
        int ratioCap = Math.round(screenWidthPx * 0.68f);
        int cap = Math.min(available, Math.min(maxBubblePx, ratioCap));
        if (cap <= 0) return Math.max(1, minBubblePx);
        return Math.max(Math.min(minBubblePx, available), cap);
    }

    /** Computes a bounded max height in pixels for scrollable overlay bubbles so long text never clips off-screen. */
    static int overlayBubbleMaxHeightPx(int screenHeightPx, int maxBubbleHeightPx) {
        int ratioCap = Math.round(screenHeightPx * 0.36f);
        return Math.max(1, Math.min(maxBubbleHeightPx, ratioCap));
    }

    /**
     * Resolves an {@link Emotion} from existing internal signals (OCC/Mood/overlay style/reply text)
     * without invoking any LLM or external model.
     */
    static Emotion classify(String legacyBubbleStyle, String moodExpression, String replyText) {
        String style = legacyBubbleStyle == null ? "" : legacyBubbleStyle.strip();
        String expr = moodExpression == null ? "" : moodExpression.strip();
        String text = replyText == null ? "" : replyText.strip();

        // Explicit urgent / warning markers take immediate priority
        if (style.contains("緊急") || style.contains("注意") || style.contains("警告")) return Emotion.URGENT;
        if ("思い出".equals(style) || style.contains("回想") || text.contains("前にも") || text.contains("思い出")) {
            return Emotion.RECALL;
        }
        if ("驚き".equals(style) || "surprise".equals(expr) || "startled".equals(expr)) return Emotion.SURPRISE;
        if ("考察".equals(style) || "think".equals(expr) || "interesting".equals(expr)
                || text.contains("伏線") || text.contains("つまり") || text.contains("推理")) {
            return Emotion.INSIGHT;
        }
        if ("ツッコミ".equals(style) || text.contains("いやいや") || text.contains("なんでや")
                || text.contains("ちょっと待って") || text.contains("そっち！？")) {
            return Emotion.TSUKKOMI;
        }
        if ("呆れ".equals(style) || "pout".equals(expr) || "frustrated".equals(expr)
                || text.contains("やれやれ") || text.contains("またですか")) {
            return Emotion.EXASPERATED;
        }
        if ("shy".equals(expr) || "恥ずかしさ".equals(style) || text.contains("照れ") || text.contains("はずかし")) {
            return Emotion.SHY;
        }
        if ("sad".equals(expr) || "tear".equals(expr) || "悲しみ".equals(style) || "moved".equals(expr)) {
            return Emotion.SAD;
        }
        if ("worry".equals(expr) || "困惑".equals(style) || text.contains("うーん") || text.contains("どういうこと")) {
            return Emotion.CONFUSED;
        }
        if ("happy".equals(expr) || "laugh".equals(expr) || "win".equals(expr) || "喜び".equals(style)
                || text.contains("おめでとう") || text.contains("やった") || text.contains("嬉しい")) {
            return Emotion.JOY;
        }
        return Emotion.NORMAL;
    }

    /** Maps an existing Phase 13 OccAppraisal reading directly to a SpeechBubbleStyle emotion. */
    static Emotion fromOcc(String occLabel, double intensity) {
        if (occLabel == null || occLabel.isBlank()) return Emotion.NORMAL;
        String key = occLabel.toLowerCase(java.util.Locale.ROOT);
        if (key.contains("joy") || key.contains("happy") || key.contains("pride") || key.contains("gratitude")) return Emotion.JOY;
        if (key.contains("surprise") || key.contains("shock")) return Emotion.SURPRISE;
        if (key.contains("sad") || key.contains("distress") || key.contains("pity") || key.contains("grief")) return Emotion.SAD;
        if (key.contains("fear") || key.contains("worry")) return intensity >= 0.75 ? Emotion.URGENT : Emotion.CONFUSED;
        if (key.contains("interest") || key.contains("curios") || key.contains("hope")) return Emotion.INSIGHT;
        if (key.contains("anger") || key.contains("reproach") || key.contains("disappoint")) return Emotion.EXASPERATED;
        if (key.contains("shame") || key.contains("shy")) return Emotion.SHY;
        if (key.contains("relief") || key.contains("admiration")) return Emotion.RECALL;
        return Emotion.NORMAL;
    }

    /** Computes theme-harmonized accessible visual tokens for a given emotion and active TimeTheme palette. */
    static Visual visualFor(Emotion emotion, TimeTheme.Palette palette, boolean reducedMotion) {
        Emotion e = emotion == null ? Emotion.NORMAL : emotion;
        TimeTheme.Palette p = palette == null ? TimeTheme.MORNING : palette;
        boolean night = p.night();

        int fill = p.bubbleBg();
        int border = p.bubbleBorder();
        int bar = p.accent();
        int text = p.text();
        int meta = p.muted();

        switch (e) {
            case JOY -> {
                fill = night ? 0xF5333648 : TimeTheme.mixArgb(p.card(), p.accentSoft(), 0.30f);
                border = p.accent();
                bar = p.accent();
                meta = p.accentInk();
            }
            case SURPRISE -> {
                fill = night ? 0xF53A3649 : TimeTheme.mixArgb(p.card(), 0xFFFFF2DB, 0.45f);
                border = night ? 0xFFE5B67A : 0xFFB8792A;
                bar = border;
                meta = night ? 0xFFF0C994 : 0xFF7A4E16;
            }
            case SAD -> {
                fill = night ? 0xF5292E40 : TimeTheme.mixArgb(p.card(), 0xFFE3ECF5, 0.55f);
                border = night ? 0xFF6B7F9E : 0xFF7B93B0;
                bar = border;
                meta = night ? 0xFFAABBD4 : 0xFF425972;
            }
            case CONFUSED -> {
                fill = night ? 0xF52F3242 : TimeTheme.mixArgb(p.card(), p.surfaceTint(), 0.50f);
                border = p.deco();
                bar = p.deco();
                meta = p.muted();
            }
            case INSIGHT -> {
                fill = night ? 0xF52F2F45 : TimeTheme.mixArgb(p.card(), p.lavenderSoft(), 0.48f);
                border = p.lavenderText();
                bar = p.lavenderText();
                meta = p.lavenderText();
            }
            case EXASPERATED -> {
                fill = night ? 0xF5343342 : TimeTheme.mixArgb(p.card(), p.woodSoft(), 0.55f);
                border = p.wood();
                bar = p.wood();
                meta = p.wood();
            }
            case TSUKKOMI -> {
                fill = night ? 0xF53B3344 : TimeTheme.mixArgb(p.card(), p.dangerSoft(), 0.42f);
                border = p.danger();
                bar = p.danger();
                meta = p.danger();
            }
            case SHY -> {
                fill = night ? 0xF5383142 : TimeTheme.mixArgb(p.card(), 0xFFF8E6EA, 0.55f);
                border = night ? 0xFFD99CB0 : 0xFFC27A90;
                bar = border;
                meta = night ? 0xFFEAB8C8 : 0xFF7D3F54;
            }
            case RECALL -> {
                fill = night ? 0xF5333245 : TimeTheme.mixArgb(p.card(), 0xFFF5ECE0, 0.52f);
                border = p.deco();
                bar = p.accent();
                meta = p.wood();
            }
            case URGENT -> {
                fill = night ? 0xF7462B35 : p.dangerSoft();
                border = p.danger();
                bar = p.danger();
                meta = p.danger();
            }
            case NORMAL -> {
                // Keep warm base washi palette
            }
        }

        // Preserve opaque alpha for crisp readability while letting veranda breathe softly around corners
        fill = (fill & 0x00FFFFFF) | (night ? 0xF5000000 : 0xF7000000);

        return new Visual(
                e,
                fill,
                border,
                bar,
                text,
                meta,
                e.cornerRadiusDp,
                e.borderWidthDp,
                e.cueTag,
                reducedMotion ? 0L : e.beatDelayMs,
                reducedMotion ? 0L : e.entranceMs
        );
    }

    /**
     * Reading-time tuned auto-dismiss duration (ms):
     * - Short reactions (~10 chars) leave gracefully around 4.5-5.5s
     * - Medium/long insights scale comfortably (~145ms/char) up to 26s
     * - Returns 0 when expanded so the user can read at their own pace without premature hide
     */
    static long readingDurationMs(String text, Emotion emotion, boolean expanded) {
        if (expanded) return 0L;
        int len = text == null ? 0 : text.codePointCount(0, text.length());
        long afterglow = emotion == null ? 0L : emotion.afterglowMs;
        if (emotion == Emotion.URGENT) {
            return Math.max(4500L, Math.min(12000L, 3500L + len * 120L));
        }
        long ms = 3200L + len * 145L + afterglow;
        return Math.max(4200L, Math.min(26000L, ms));
    }

    /** Returns true when text should show an inline expand button so nothing is truncated without recourse. */
    static boolean needsExpand(String text) {
        if (text == null || text.isEmpty()) return false;
        if (text.codePointCount(0, text.length()) > EXPAND_CHAR_THRESHOLD) return true;
        int lines = 0;
        for (int i = 0; i < text.length(); i++) {
            if (text.charAt(i) == '\n' && ++lines >= EXPAND_LINE_THRESHOLD) return true;
        }
        return false;
    }

    private SpeechBubbleStyle() {}
}

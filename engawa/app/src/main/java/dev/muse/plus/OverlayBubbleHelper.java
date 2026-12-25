package dev.muse.plus;

import android.content.Context;
import android.view.View;
import android.widget.TextView;

/**
 * Pure helper for overlay speech-bubble styling, emotion-tone mapping, and entrance animation.
 * Extracted from MuseOverlay to keep presentation logic focused and maintainable.
 */
final class OverlayBubbleHelper {
    private OverlayBubbleHelper() {}

    /** Maps speech bubble style to a matching facial emotion (prevents idle face on surprise/tsukkomi bubbles). */
    static String toneEmotion(String style) {
        if (style == null) return "";
        return switch (style) {
            case "驚き" -> "surprise";
            case "ツッコミ" -> "smug";
            case "予想" -> "curious";
            case "思い出" -> "relaxed";
            case "質問" -> "curious";
            default -> "";
        };
    }

    static void styleAndAnimate(Context ctx, Store store, View container, TextView textView,
                                String line, String bubbleStyle, SpeechBubbleStyle.Emotion bubbleEmotion,
                                String fallbackMoodExpression) {
        TimeTheme.Palette palette = TimeTheme.sync(store.prefs);
        boolean reduced = Ui.reducedMotion(ctx);
        SpeechBubbleStyle.Emotion em = bubbleEmotion != null ? bubbleEmotion
                : SpeechBubbleStyle.classify(bubbleStyle, fallbackMoodExpression == null ? "" : fallbackMoodExpression, line);
        SpeechBubbleStyle.Visual visual = SpeechBubbleStyle.visualFor(em, palette, reduced);
        int fill = store.flag("lightBubble") ? (palette.night() ? 0xF537324A : Ui.BUBBLE_LAVENDER) : visual.fillArgb();
        int border = visual.borderArgb();
        int textColor = store.flag("lightBubble") ? (palette.night() ? 0xFFE6E1EF : 0xff463458) : visual.textArgb();
        container.setBackground(Ui.outlined(ctx, fill, border, visual.cornerRadiusDp()));
        textView.setTextColor(textColor);
        String prefix = (visual.cueTag() != null && !visual.cueTag().isEmpty()) ? visual.cueTag() + "\n" : "";
        textView.setText(prefix + line);
        container.setContentDescription(em.label + " " + bubbleStyle + " " + line);
        textView.setContentDescription(em.label + " " + bubbleStyle + " " + line);
        container.animate().cancel();
        if (reduced || visual.entranceMs() <= 0L) {
            container.setAlpha(1f);
            container.setTranslationY(0f);
        } else {
            container.setAlpha(0f);
            float startDy = em == SpeechBubbleStyle.Emotion.SURPRISE ? Ui.dp(ctx, 10) : Ui.dp(ctx, 5);
            container.setTranslationY(startDy);
            container.animate().alpha(1f).translationY(0f).setDuration(visual.entranceMs()).start();
        }
    }
}

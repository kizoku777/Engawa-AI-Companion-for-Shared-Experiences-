package dev.muse.plus;

import android.content.Context;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.text.TextUtils;
import android.view.Gravity;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.TextView;

/**
 * Tactile, emotion-aware speech bubble shared by Veranda and Overlay (Phase 5).
 *
 * <p>Features:</p>
 * <ul>
 *   <li>11 emotion styles harmonized with active {@link TimeTheme} (light and Night dark mode)</li>
 *   <li>Never conveys emotion by color alone (uses subtle cue tag + left accent bar + cadence)</li>
 *   <li>No long character-by-character typing or flashing; respects reduced-motion</li>
 *   <li>Zero silent text loss: long replies display an inline "全文を読む / たたむ" expand control,
 *       plus quick "履歴" and dismiss ("×") controls</li>
 * </ul>
 */
final class SpeechBubbleView extends LinearLayout {
    interface Actions {
        void onDismiss();
        void onOpenHistory();
        void onExpandChanged(boolean expanded);
    }

    private final View accentBar;
    private final LinearLayout contentCol;
    private final LinearLayout headerRow;
    private final TextView cueLabel;
    private final TextView closeBtn;
    private final TextView messageView;
    private final LinearLayout footerRow;
    private final TextView expandBtn;
    private final TextView historyBtn;

    private String fullText = "";
    private SpeechBubbleStyle.Emotion currentEmotion = SpeechBubbleStyle.Emotion.NORMAL;
    private boolean expanded;
    private Actions actions;

    SpeechBubbleView(Context c) {
        super(c);
        setOrientation(HORIZONTAL);
        setGravity(Gravity.CENTER_VERTICAL);
        setElevation(Ui.dp(c, 5));
        Ui.padding(this, 12, 10);

        // Left vertical accent bar (geometric cue alongside emotion tag)
        accentBar = new View(c);
        LinearLayout.LayoutParams barLp = new LinearLayout.LayoutParams(Ui.dp(c, 4), -1);
        barLp.rightMargin = Ui.dp(c, 10);
        addView(accentBar, barLp);

        contentCol = Ui.column(c);
        addView(contentCol, new LinearLayout.LayoutParams(0, -2, 1));

        // Top meta row: subtle emotion cue tag + dismiss button
        headerRow = Ui.row(c);
        headerRow.setGravity(Gravity.CENTER_VERTICAL);
        cueLabel = Ui.text(c, "", 11, Ui.muted());
        cueLabel.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        headerRow.addView(cueLabel, new LinearLayout.LayoutParams(0, -2, 1));

        closeBtn = Ui.text(c, "×", 16, Ui.muted());
        closeBtn.setGravity(Gravity.CENTER);
        closeBtn.setContentDescription("吹き出しを閉じる");
        closeBtn.setMinWidth(Ui.dp(c, 32));
        closeBtn.setMinHeight(Ui.dp(c, 28));
        Ui.padding(closeBtn, 6, 2);
        closeBtn.setOnClickListener(v -> {
            if (actions != null) actions.onDismiss();
        });
        headerRow.addView(closeBtn, new LinearLayout.LayoutParams(-2, -2));
        contentCol.addView(headerRow, new LinearLayout.LayoutParams(-1, -2));

        // Main message text (bounded scroll prevents clipping even on long replies)
        messageView = Ui.text(c, "", 15, Ui.textColor());
        messageView.setGravity(Gravity.START);
        messageView.setMaxLines(6);
        messageView.setEllipsize(TextUtils.TruncateAt.END);
        messageView.setLineSpacing(Ui.dp(c, 2), 1.18f);
        messageView.setOnClickListener(v -> {
            if (SpeechBubbleStyle.needsExpand(fullText)) {
                setExpanded(!expanded);
            } else if (actions != null) {
                actions.onOpenHistory();
            }
        });
        int maxScrollH = Ui.dp(c, 220);
        android.widget.ScrollView msgScroll = new android.widget.ScrollView(c) {
            @Override protected void onMeasure(int widthMeasureSpec, int heightMeasureSpec) {
                int maxSpec = View.MeasureSpec.makeMeasureSpec(maxScrollH, View.MeasureSpec.AT_MOST);
                super.onMeasure(widthMeasureSpec, maxSpec);
            }
        };
        msgScroll.setVerticalScrollBarEnabled(true);
        msgScroll.addView(messageView, new android.widget.FrameLayout.LayoutParams(-1, -2));
        contentCol.addView(msgScroll, new LinearLayout.LayoutParams(-1, -2));

        // Footer actions row: inline expand toggle + history link
        footerRow = Ui.row(c);
        footerRow.setGravity(Gravity.END | Gravity.CENTER_VERTICAL);
        expandBtn = Ui.text(c, "全文を読む", 12, Ui.accentInk());
        expandBtn.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        Ui.padding(expandBtn, 8, 4);
        expandBtn.setOnClickListener(v -> setExpanded(!expanded));

        historyBtn = Ui.text(c, "履歴", 12, Ui.muted());
        Ui.padding(historyBtn, 8, 4);
        historyBtn.setOnClickListener(v -> {
            if (actions != null) actions.onOpenHistory();
        });

        footerRow.addView(expandBtn);
        footerRow.addView(historyBtn);
        LinearLayout.LayoutParams flp = new LinearLayout.LayoutParams(-1, -2);
        flp.topMargin = Ui.dp(c, 4);
        contentCol.addView(footerRow, flp);

        applyStyle(SpeechBubbleStyle.Emotion.NORMAL);
    }

    void setActions(Actions actions) {
        this.actions = actions;
    }

    void setTextSizeSp(int sp) {
        messageView.setTextSize(Math.max(12, Math.min(22, sp)));
    }

    String currentText() { return fullText; }
    SpeechBubbleStyle.Emotion currentEmotion() { return currentEmotion; }
    boolean isExpanded() { return expanded; }
    TextView messageTextView() { return messageView; }

    void setExpanded(boolean value) {
        expanded = value;
        if (expanded) {
            messageView.setMaxLines(Integer.MAX_VALUE);
            messageView.setEllipsize(null);
            expandBtn.setText("たたむ");
        } else {
            messageView.setMaxLines(6);
            messageView.setEllipsize(TextUtils.TruncateAt.END);
            expandBtn.setText("全文を読む");
        }
        if (actions != null) actions.onExpandChanged(expanded);
        requestLayout();
    }

    void showMessage(String text, SpeechBubbleStyle.Emotion emotion, boolean showHistoryAction) {
        fullText = text == null ? "" : text;
        currentEmotion = emotion == null ? SpeechBubbleStyle.Emotion.NORMAL : emotion;
        expanded = false;
        messageView.setMaxLines(6);
        messageView.setEllipsize(TextUtils.TruncateAt.END);
        messageView.setText(fullText);

        boolean expandable = SpeechBubbleStyle.needsExpand(fullText);
        expandBtn.setVisibility(expandable ? VISIBLE : GONE);
        expandBtn.setText("全文を読む");
        historyBtn.setVisibility(showHistoryAction ? VISIBLE : GONE);
        footerRow.setVisibility((expandable || showHistoryAction) ? VISIBLE : GONE);

        applyStyle(currentEmotion);
        setContentDescription(currentEmotion.label + " " + fullText);

        boolean reduced = Ui.reducedMotion(getContext());
        SpeechBubbleStyle.Visual visual = SpeechBubbleStyle.visualFor(currentEmotion, TimeTheme.active(), reduced);
        setVisibility(VISIBLE);
        animate().cancel();
        if (reduced || visual.entranceMs() <= 0L) {
            setAlpha(1f);
            setTranslationY(0f);
        } else {
            setAlpha(0f);
            float startDy = currentEmotion == SpeechBubbleStyle.Emotion.SURPRISE ? Ui.dp(getContext(), 10)
                    : currentEmotion == SpeechBubbleStyle.Emotion.JOY ? Ui.dp(getContext(), 7)
                    : Ui.dp(getContext(), 5);
            setTranslationY(startDy);
            animate().alpha(1f).translationY(0f).setDuration(visual.entranceMs()).start();
        }
    }

    void refreshTheme() {
        applyStyle(currentEmotion);
    }

    private void applyStyle(SpeechBubbleStyle.Emotion emotion) {
        Context c = getContext();
        SpeechBubbleStyle.Visual v = SpeechBubbleStyle.visualFor(emotion, TimeTheme.active(), Ui.reducedMotion(c));

        GradientDrawable bg = new GradientDrawable();
        bg.setColor(v.fillArgb());
        bg.setCornerRadius(Ui.dp(c, v.cornerRadiusDp()));
        bg.setStroke(Math.max(1, Ui.dp(c, v.borderWidthDp())), v.borderArgb());
        setBackground(bg);

        GradientDrawable barBg = new GradientDrawable();
        barBg.setColor(v.accentBarArgb());
        barBg.setCornerRadius(Ui.dp(c, 3));
        accentBar.setBackground(barBg);
        accentBar.setVisibility(emotion == SpeechBubbleStyle.Emotion.NORMAL ? GONE : VISIBLE);

        boolean hasCue = v.cueTag() != null && !v.cueTag().isEmpty();
        cueLabel.setText(v.cueTag());
        cueLabel.setTextColor(v.metaArgb());
        cueLabel.setVisibility(hasCue ? VISIBLE : INVISIBLE);

        messageView.setTextColor(v.textArgb());
        closeBtn.setTextColor(v.metaArgb());
        expandBtn.setTextColor(Ui.accentInk());
        historyBtn.setTextColor(v.metaArgb());
    }
}

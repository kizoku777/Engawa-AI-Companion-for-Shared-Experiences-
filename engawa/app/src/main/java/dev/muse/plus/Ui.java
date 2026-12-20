package dev.muse.plus;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.ColorFilter;
import android.graphics.Paint;
import android.graphics.PixelFormat;
import android.graphics.RectF;
import android.graphics.Typeface;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.provider.Settings;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;

/**
 * Time-of-day harmonized Japanese washi-and-timber design system for Engawa (Issue #5 §8.1-8.2).
 *
 * <p>Dynamic accessors ({@link #bg()}, {@link #surface()}, {@link #accent()}, {@link #textColor()},
 * etc.) resolve from {@link TimeTheme#active()} so Morning, Day (Sky/Sakura), Evening, and Night
 * dark mode apply consistently across all 5 tabs and overlays. Legacy static constants remain for
 * binary/source compatibility with existing callers.</p>
 */
final class Ui {
    // Legacy compile-time fallback constants (prefer dynamic getters below for live TimeTheme sync).
    static final int BG = 0xFFF4F0E7;
    static final int SURFACE = 0xFFFFFDF7;
    static final int SURFACE_TINT = 0xFFECE7DB;
    static final int BORDER = 0xFFD9D3C5;
    static final int TEXT = 0xFF414B3E;
    static final int MUTED = 0xFF5D6859;
    static final int ACCENT = 0xFF829B7C;
    static final int ACCENT_SOFT = 0xFFDCE5D7;
    static final int LAVENDER_SOFT = 0xFFECE7F4;
    static final int LAVENDER_TEXT = 0xFF594772;
    static final int SAGE_SOFT = 0xFFE2ECE0;
    static final int SAGE_TEXT = 0xFF3A5C3D;
    static final int WOOD = 0xFF6B533E;
    static final int WOOD_SOFT = 0xFFEEE7DA;
    static final int DANGER = 0xFFA83E50;
    static final int DANGER_SOFT = 0xFFFBE9EC;
    static final int BUBBLE_BG = 0xF7FFFDF7;
    static final int BUBBLE_LAVENDER = 0xF7F5EEFC;
    static final int TAB_BAR = 0xF5F7F3EB;

    // Live TimeTheme-driven semantic color getters
    static int bg() { return TimeTheme.active().bg(); }
    static int surface() { return TimeTheme.active().card(); }
    static int surfaceTint() { return TimeTheme.active().surfaceTint(); }
    static int border() { return TimeTheme.active().border(); }
    static int textColor() { return TimeTheme.active().text(); }
    static int muted() { return TimeTheme.active().muted(); }
    static int accent() { return TimeTheme.active().accent(); }
    static int accentSoft() { return TimeTheme.active().accentSoft(); }
    static int accentInk() { return TimeTheme.active().accentInk(); }
    static int accentOnFill() { return TimeTheme.active().accentOnFill(); }
    static int aux() { return TimeTheme.active().aux(); }
    static int deco() { return TimeTheme.active().deco(); }
    static int wood() { return TimeTheme.active().wood(); }
    static int woodSoft() { return TimeTheme.active().woodSoft(); }
    static int danger() { return TimeTheme.active().danger(); }
    static int dangerSoft() { return TimeTheme.active().dangerSoft(); }
    static int sageSoft() { return TimeTheme.active().sageSoft(); }
    static int sageText() { return TimeTheme.active().sageText(); }
    static int lavenderSoft() { return TimeTheme.active().lavenderSoft(); }
    static int lavenderText() { return TimeTheme.active().lavenderText(); }
    static int bubbleBg() { return TimeTheme.active().bubbleBg(); }
    static int bubbleBorder() { return TimeTheme.active().bubbleBorder(); }
    static int tabBar() { return TimeTheme.active().tabBar(); }
    static boolean isNight() { return TimeTheme.active().night(); }

    /** Maps legacy static palette tokens to the currently active TimeTheme token when passed to helpers. */
    static int adaptColor(int color) {
        if (color == TEXT) return textColor();
        if (color == MUTED) return muted();
        if (color == WOOD) return wood();
        if (color == ACCENT) return accentInk();
        if (color == ACCENT_SOFT) return accentSoft();
        if (color == SURFACE) return surface();
        if (color == SURFACE_TINT) return surfaceTint();
        if (color == BORDER) return border();
        if (color == BG) return bg();
        if (color == WOOD_SOFT) return woodSoft();
        if (color == DANGER) return danger();
        if (color == DANGER_SOFT) return dangerSoft();
        if (color == SAGE_SOFT) return sageSoft();
        if (color == SAGE_TEXT) return sageText();
        if (color == LAVENDER_SOFT) return lavenderSoft();
        if (color == LAVENDER_TEXT) return lavenderText();
        if (color == BUBBLE_BG) return bubbleBg();
        if (color == TAB_BAR) return tabBar();
        return color;
    }

    static boolean reducedMotion(Context c) {
        if (c == null) return false;
        try {
            float scale = Settings.Global.getFloat(c.getContentResolver(),
                    Settings.Global.ANIMATOR_DURATION_SCALE, 1.0f);
            return scale <= 0.01f;
        } catch (RuntimeException ignored) {
            return false;
        }
    }

    static int dp(Context context, float value) {
        return Math.round(context.getResources().getDisplayMetrics().density * value);
    }

    static GradientDrawable background(Context c, int color, int radius) {
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(color);
        shape.setCornerRadius(dp(c, radius));
        return shape;
    }

    static GradientDrawable outlined(Context c, int fill, int stroke, int radius) {
        GradientDrawable shape = background(c, fill, radius);
        shape.setStroke(Math.max(1, dp(c, 1)), stroke);
        return shape;
    }

    static LinearLayout column(Context c) {
        LinearLayout box = new LinearLayout(c);
        box.setOrientation(LinearLayout.VERTICAL);
        return box;
    }

    static LinearLayout row(Context c) {
        LinearLayout box = new LinearLayout(c);
        box.setBaselineAligned(false);
        return box;
    }

    static void padding(View view, int horizontal, int vertical) {
        int x = dp(view.getContext(), horizontal);
        int y = dp(view.getContext(), vertical);
        view.setPadding(x, y, x, y);
    }

    static TextView text(Context c, String value, int size, int color) {
        TextView view = new TextView(c);
        view.setText(value);
        view.setTextSize(size);
        view.setTextColor(adaptColor(color));
        view.setLineSpacing(dp(c, 2), 1.14f);
        return view;
    }

    static TextView title(Context c, String value, int size) {
        TextView view = text(c, value, size, textColor());
        view.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        return view;
    }

    static Button button(Context c, String label, Runnable action) {
        Button button = new Button(c);
        button.setText(label);
        button.setAllCaps(false);
        button.setTextColor(wood());
        button.setTextSize(14);
        button.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        button.setBackground(outlined(c, surface(), border(), 16));
        button.setStateListAnimator(null);
        button.setElevation(0);
        button.setMinHeight(dp(c, 48));
        button.setMinimumHeight(dp(c, 48));
        button.setMinWidth(0);
        button.setMinimumWidth(0);
        padding(button, 16, 10);
        button.setOnClickListener(v -> action.run());
        return button;
    }

    static Button pillButton(Context c, String label, int fill, int textColor, int stroke, Runnable action) {
        int resolvedFill = (fill == ACCENT) ? accent() : adaptColor(fill);
        int resolvedText = (fill == ACCENT && (textColor == 0xFFFFFDF9 || textColor == 0xFFFFFFFF))
                ? accentOnFill() : adaptColor(textColor);
        int resolvedStroke = stroke == 0 ? 0 : adaptColor(stroke);
        Button b = button(c, label, action);
        b.setBackground(resolvedStroke == 0 ? background(c, resolvedFill, 24) : outlined(c, resolvedFill, resolvedStroke, 24));
        b.setTextColor(resolvedText);
        padding(b, 18, 9);
        return b;
    }

    static Button subtleRowButton(Context c, String label, Runnable action) {
        Button b = button(c, label, action);
        b.setGravity(Gravity.START | Gravity.CENTER_VERTICAL);
        b.setTextColor(textColor());
        b.setTypeface(Typeface.DEFAULT, Typeface.NORMAL);
        b.setBackground(outlined(c, surfaceTint(), border(), 14));
        padding(b, 14, 11);
        return b;
    }

    static TextView chip(Context c, String label, int fill, int textColor) {
        TextView v = text(c, label, 12, textColor);
        v.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        v.setBackground(background(c, adaptColor(fill), 16));
        padding(v, 11, 5);
        return v;
    }

    static EditText input(Context c, String hint, String value) {
        EditText edit = new EditText(c);
        edit.setText(value);
        edit.setHint(hint);
        edit.setTextSize(15);
        edit.setTextColor(textColor());
        edit.setHintTextColor(muted());
        edit.setBackground(outlined(c, surface(), border(), 16));
        padding(edit, 14, 11);
        return edit;
    }

    static LinearLayout card(Context c) {
        LinearLayout box = column(c);
        box.setBackground(outlined(c, surface(), border(), 20));
        box.setElevation(dp(c, isNight() ? 1 : 2));
        padding(box, 16, 14);
        return box;
    }

    static LinearLayout stationeryCard(Context c) {
        LinearLayout box = column(c);
        box.setBackground(new StationeryDrawable(c, TimeTheme.active()));
        box.setElevation(dp(c, isNight() ? 1 : 2));
        padding(box, 18, 16);
        return box;
    }

    static View divider(Context c) {
        View line = new View(c);
        line.setBackgroundColor(border());
        line.setAlpha(isNight() ? 0.55f : 0.7f);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, Math.max(1, dp(c, 1)));
        lp.topMargin = dp(c, 8);
        lp.bottomMargin = dp(c, 8);
        line.setLayoutParams(lp);
        return line;
    }

    static void spaced(LinearLayout layout, View view, int top) {
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
        params.topMargin = dp(layout.getContext(), top);
        layout.addView(view, params);
    }

    /** Soft Japanese washi letter-paper card background harmonized with active TimeTheme (light & night). */
    private static final class StationeryDrawable extends Drawable {
        private final Paint bg = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint border = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint rule = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint accent = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final float radius, inset, step;
        private final RectF rect = new RectF();

        StationeryDrawable(Context c, TimeTheme.Palette p) {
            radius = dp(c, 18);
            inset = dp(c, 16);
            step = dp(c, 26);
            bg.setColor(p.card());
            border.setColor(p.border());
            border.setStyle(Paint.Style.STROKE);
            border.setStrokeWidth(Math.max(1, dp(c, 1)));
            rule.setColor(TimeTheme.mixArgb(p.card(), p.border(), p.night() ? 0.35f : 0.48f));
            rule.setStrokeWidth(Math.max(1, dp(c, 1)));
            accent.setColor(p.accent());
        }

        @Override public void draw(Canvas canvas) {
            var b = getBounds();
            rect.set(b.left + 1, b.top + 1, b.right - 1, b.bottom - 1);
            canvas.drawRoundRect(rect, radius, radius, bg);
            for (float y = b.top + dpLineStart(); y < b.bottom - inset; y += step) {
                canvas.drawLine(b.left + inset, y, b.right - inset, y, rule);
            }
            canvas.drawRoundRect(b.left + inset, b.top + 1, b.left + inset + step * 1.8f,
                    b.top + Math.max(4, step * 0.16f), 4, 4, accent);
            canvas.drawRoundRect(rect, radius, radius, border);
        }

        private float dpLineStart() { return step * 2.1f; }
        @Override public void setAlpha(int alpha) { bg.setAlpha(alpha); }
        @Override public void setColorFilter(ColorFilter colorFilter) { bg.setColorFilter(colorFilter); }
        @Override public int getOpacity() { return PixelFormat.TRANSLUCENT; }
    }
}

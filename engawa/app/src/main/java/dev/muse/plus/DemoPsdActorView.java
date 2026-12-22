package dev.muse.plus;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.RectF;
import android.os.SystemClock;
import android.view.View;

/**
 * Wraps ONE independent PsdTachieDrawable instance (sharing only read-only local WebP cache files).
 * Provides:
 * - Independent horizontal mirror around center foot anchor (for natural 2-person facing!)
 * - Independent breathing phase offset & randomized blink schedule (never lockstep synced!)
 * - Crisp optional foot-anchor continuity line & preset/motion debug chip.
 */
final class DemoPsdActorView extends View {
    private final String actorName;
    private final int accentColor;
    private final boolean mirrorHorizontal;
    private final long blinkPeriodMs;
    private final long blinkPhaseMs;
    private final float breathPhaseRad;
    private final boolean showGuides;
    private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final RectF rf = new RectF();

    private PsdTachieDrawable psd;
    private String currentPreset = "normal_close";
    private String currentMotion = "idle";
    private String currentPhase = "idle";
    private boolean speaking;
    private long speakingUntilMs;
    private long lastDrawMs;

    DemoPsdActorView(Context ctx, PsdTachieMapping mapping, String actorName, int accentColor,
                     boolean mirrorHorizontal, long blinkPeriodMs, long blinkPhaseMs,
                     float breathPhaseRad, boolean showGuides) {
        super(ctx);
        this.actorName = actorName;
        this.accentColor = accentColor;
        this.mirrorHorizontal = mirrorHorizontal;
        this.blinkPeriodMs = blinkPeriodMs;
        this.blinkPhaseMs = blinkPhaseMs;
        this.breathPhaseRad = breathPhaseRad;
        this.showGuides = showGuides;
        this.psd = new PsdTachieDrawable(ctx, mapping);
    }

    void reloadDrawable() {
        psd.reload();
        invalidate();
    }

    boolean isReady() {
        return psd.isReady();
    }

    void applyState(String presetKey, String motionHint, String phase, boolean isSpeaking, long holdMs) {
        this.currentPreset = presetKey == null ? "normal_close" : presetKey;
        this.currentMotion = motionHint == null ? "idle" : motionHint;
        this.currentPhase = phase == null ? "idle" : phase;
        this.speaking = isSpeaking;
        this.speakingUntilMs = isSpeaking ? (SystemClock.elapsedRealtime() + Math.max(800L, holdMs)) : 0L;
        invalidate();
    }

    String currentPreset() { return currentPreset; }
    String currentMotion() { return currentMotion; }

    @Override protected void onDraw(Canvas c) {
        int w = getWidth(), h = getHeight();
        if (w <= 0 || h <= 0) return;
        long now = SystemClock.elapsedRealtime();
        lastDrawMs = now;

        boolean activeSpeak = speaking && now < speakingUntilMs;
        // Independent natural blink (only on neutral/blink-safe presets)
        boolean blinkSafe = "normal_close".equals(currentPreset) || "normal_open".equals(currentPreset);
        long bSlot = (now + blinkPhaseMs) % Math.max(1800L, blinkPeriodMs);
        boolean blink = blinkSafe && bSlot < 135L;
        // Independent gentle secondary breath offset (does NOT alter PsdTachieDrawable internals)
        float swayY = (float) Math.sin(now / 1150.0 + breathPhaseRad) * 5.0f;

        if (showGuides) {
            float footY = h * 0.90f;
            p.setColor(0x66FF5E6C);
            p.setStrokeWidth(2.5f);
            c.drawLine(w * 0.08f, footY, w * 0.92f, footY, p);
            p.setColor(0x448AB8FF);
            c.drawLine(w * 0.5f, h * 0.14f, w * 0.5f, h * 0.96f, p);
        }

        // Update & draw untouched PsdTachieDrawable
        int drawH = (int) (h * 0.88f);
        int drawW = (int) (drawH * (520f / 640f));
        if (drawW > w * 0.98f) {
            drawW = (int) (w * 0.98f);
            drawH = (int) (drawW * (640f / 520f));
        }
        int left = (w - drawW) / 2;
        int top = (int) (h * 0.93f) - drawH;
        psd.setBounds(left, top, left + drawW, top + drawH);
        psd.update(currentPreset, "idle", activeSpeak, activeSpeak ? ((now / 160) % 2 == 0 ? "a" : "i") : "",
                blink, true, false, 1.0f);

        c.save();
        c.translate(0f, swayY);
        if (mirrorHorizontal) {
            c.scale(-1f, 1f, w * 0.5f, h * 0.93f);
        }
        psd.draw(c);
        c.restore();

        // Compact actor badge at bottom
        p.setColor(0xDD111624);
        rf.set(w * 0.08f, h * 0.91f, w * 0.92f, h * 0.985f);
        c.drawRoundRect(rf, 12f, 12f, p);
        p.setStyle(Paint.Style.STROKE);
        p.setStrokeWidth(2f);
        p.setColor(accentColor);
        c.drawRoundRect(rf, 12f, 12f, p);
        p.setStyle(Paint.Style.FILL);
        p.setColor(accentColor);
        p.setTextAlign(Paint.Align.CENTER);
        p.setFakeBoldText(true);
        p.setTextSize(Math.max(18f, w * 0.040f));
        c.drawText(actorName + " · " + currentPreset + " (" + currentMotion + ")", w * 0.5f, h * 0.960f, p);
        p.setFakeBoldText(false);

        postInvalidateOnAnimation();
    }
}

package dev.muse.plus;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.RectF;
import android.graphics.Shader;
import android.os.SystemClock;
import android.view.View;
import java.util.Random;

/**
 * Self-made, reproducible 60fps portrait mini-game ("ENGAWA QUEST") and cozy backdrops
 * rendered in the upper stage area for Android 15 demo video recording.
 * Modes: "game" | "daily" | "comparison" | "anim_studio".
 */
final class DemoMiniGameView extends View {
    private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final RectF rf = new RectF();
    private final float[] starX = new float[42];
    private final float[] starY = new float[42];
    private final float[] starSpd = new float[42];

    private String mode = "game";
    private String bannerText = "";
    private int bannerColor = 0xFFE6C37E;
    private long bannerUntilMs;
    private int score = 1200;
    private int combo = 0;
    private int hp = 100;
    private int maxHp = 100;
    private boolean bossActive;
    private boolean defeatFlash;
    private boolean victoryFlash;
    private boolean trapWarn;
    private float playerX = 0.5f;
    private float targetPlayerX = 0.5f;
    private float enemyY = -0.1f;
    private float enemyX = 0.5f;
    private float scroll = 0f;
    private long lastTickMs = SystemClock.elapsedRealtime();

    DemoMiniGameView(Context context) {
        super(context);
        Random rng = new Random(42L);
        for (int i = 0; i < starX.length; i++) {
            starX[i] = rng.nextFloat();
            starY[i] = rng.nextFloat();
            starSpd[i] = 0.08f + rng.nextFloat() * 0.25f;
        }
    }

    void setMode(String mode) {
        this.mode = mode == null ? "game" : mode;
        invalidate();
    }

    void onGameEvent(String eventType, String shortLabel) {
        long now = SystemClock.elapsedRealtime();
        switch (eventType == null ? "" : eventType) {
            case "AMBUSH" -> {
                bannerText = shortLabel.isEmpty() ? "⚠ 奇襲発生！" : shortLabel;
                bannerColor = 0xFFFF6B78;
                bannerUntilMs = now + 2600;
                enemyX = 0.25f + ((now % 50) / 100f);
                enemyY = 0.16f;
                bossActive = false;
                trapWarn = false;
                targetPlayerX = enemyX < 0.5f ? 0.72f : 0.28f;
            }
            case "BOSS_SPAWN" -> {
                bannerText = shortLabel.isEmpty() ? "★ BOSS 出現 ★" : shortLabel;
                bannerColor = 0xFFFF9F43;
                bannerUntilMs = now + 3200;
                bossActive = true;
                enemyX = 0.5f;
                enemyY = 0.22f;
                targetPlayerX = 0.5f;
            }
            case "HIT" -> {
                hp = Math.max(10, hp - 24);
                combo = 0;
                defeatFlash = true;
                bannerText = shortLabel.isEmpty() ? "被弾！ HP -" : shortLabel;
                bannerColor = 0xFFFF5252;
                bannerUntilMs = now + 1800;
            }
            case "TRAP_FAIL" -> {
                trapWarn = true;
                combo = 0;
                hp = Math.max(15, hp - 12);
                bannerText = shortLabel.isEmpty() ? "罠発動…！" : shortLabel;
                bannerColor = 0xFFF0C05A;
                bannerUntilMs = now + 2400;
            }
            case "NEAR_MISS" -> {
                combo++;
                score += 250;
                trapWarn = false;
                defeatFlash = false;
                bannerText = shortLabel.isEmpty() ? "回避成功！ +" + 250 : shortLabel;
                bannerColor = 0xFF66E3A6;
                bannerUntilMs = now + 1800;
                targetPlayerX = playerX < 0.5f ? 0.70f : 0.30f;
            }
            case "COMEBACK_WIN" -> {
                combo += 3;
                score += 1500;
                hp = Math.min(maxHp, hp + 20);
                bossActive = false;
                victoryFlash = true;
                defeatFlash = false;
                bannerText = shortLabel.isEmpty() ? "大逆転 VICTORY!!" : shortLabel;
                bannerColor = 0xFF4AD08C;
                bannerUntilMs = now + 3000;
            }
            case "FALSE_ALARM_CORRECTED" -> {
                defeatFlash = false;
                trapWarn = false;
                bannerText = shortLabel.isEmpty() ? "✓ 訂正：セーフ！" : shortLabel;
                bannerColor = 0xFF8AB8FF;
                bannerUntilMs = now + 2400;
            }
            case "DEFEAT" -> {
                hp = 5;
                combo = 0;
                bossActive = false;
                defeatFlash = true;
                bannerText = shortLabel.isEmpty() ? "惜敗… もう一戦！" : shortLabel;
                bannerColor = 0xFFFF6B78;
                bannerUntilMs = now + 2800;
            }
            default -> {
                defeatFlash = false;
                victoryFlash = false;
                trapWarn = false;
                if (shortLabel != null && !shortLabel.isEmpty()) {
                    bannerText = shortLabel;
                    bannerColor = 0xFFE6C37E;
                    bannerUntilMs = now + 2000;
                }
            }
        }
        invalidate();
    }

    @Override protected void onDraw(Canvas c) {
        int w = getWidth(), h = getHeight();
        if (w <= 0 || h <= 0) return;
        long now = SystemClock.elapsedRealtime();
        float dt = Math.min(0.05f, Math.max(0.001f, (now - lastTickMs) / 1000f));
        lastTickMs = now;
        scroll += dt * (bossActive ? 1.5f : 0.7f);
        playerX += (targetPlayerX - playerX) * Math.min(1f, dt * 4.5f);
        enemyY = (enemyY + dt * (bossActive ? 0.06f : 0.20f));
        if (enemyY > 0.90f) enemyY = 0.05f;

        if ("daily".equals(mode)) {
            drawDailyBackdrop(c, w, h, now);
        } else if ("anim_studio".equals(mode)) {
            drawAnimStudioBackdrop(c, w, h);
        } else {
            drawGameArena(c, w, h, now, dt);
        }

        if (now < bannerUntilMs && !bannerText.isEmpty()) {
            p.setShader(null);
            p.setColor(0xE0111626);
            rf.set(w * 0.14f, h * 0.54f, w * 0.86f, h * 0.66f);
            c.drawRoundRect(rf, 24f, 24f, p);
            p.setStyle(Paint.Style.STROKE);
            p.setStrokeWidth(4f);
            p.setColor(bannerColor);
            c.drawRoundRect(rf, 24f, 24f, p);
            p.setStyle(Paint.Style.FILL);
            p.setColor(bannerColor);
            p.setTextAlign(Paint.Align.CENTER);
            p.setTextSize(w * 0.048f);
            p.setFakeBoldText(true);
            c.drawText(bannerText, w * 0.5f, h * 0.615f, p);
            p.setFakeBoldText(false);
        } else if (defeatFlash && now >= bannerUntilMs) {
            defeatFlash = false;
        }
        postInvalidateOnAnimation();
    }

    private void drawDailyBackdrop(Canvas c, int w, int h, long now) {
        p.setShader(new LinearGradient(0, 0, 0, h, 0xFF1A2238, 0xFF282036, Shader.TileMode.CLAMP));
        c.drawRect(0, 0, w, h, p);
        p.setShader(null);
        // Warm veranda window & soft twilight lantern
        p.setColor(0x33E6C37E);
        c.drawCircle(w * 0.78f, h * 0.25f, w * 0.26f, p);
        p.setColor(0x55FFF0C8);
        c.drawCircle(w * 0.78f, h * 0.25f, w * 0.12f, p);
        p.setColor(0xFF1E2842);
        c.drawRect(0, h * 0.72f, w, h, p);
        p.setColor(0x448AB8FF);
        float sway = (float) Math.sin(now / 1800.0) * 18f;
        c.drawCircle(w * 0.22f + sway, h * 0.34f, 22f, p);
        p.setColor(0xFFE6C37E);
        p.setTextAlign(Paint.Align.CENTER);
        p.setTextSize(w * 0.040f);
        p.setFakeBoldText(true);
        c.drawText("縁側ルーム（日常雑談モード）", w * 0.5f, h * 0.32f, p);
        p.setFakeBoldText(false);
    }

    private void drawAnimStudioBackdrop(Canvas c, int w, int h) {
        p.setShader(new LinearGradient(0, 0, 0, h, 0xFF121828, 0xFF1B2338, Shader.TileMode.CLAMP));
        c.drawRect(0, 0, w, h, p);
        p.setShader(null);
        p.setColor(0x1C8AB8FF);
        p.setStrokeWidth(2f);
        for (int x = 0; x < w; x += 60) c.drawLine(x, 0, x, h, p);
        for (int y = 0; y < h; y += 60) c.drawLine(0, y, w, y, p);
        p.setColor(0xFFE6C37E);
        p.setTextAlign(Paint.Align.CENTER);
        p.setTextSize(w * 0.036f);
        p.setFakeBoldText(true);
        c.drawText("アニメーション品質検証スタジオ（実描画）", w * 0.5f, h * 0.36f, p);
        p.setColor(0xFFB5C4E0);
        p.setTextSize(w * 0.028f);
        p.setFakeBoldText(false);
        c.drawText("呼吸・まばたき・足元固定・表情遷移・非同期独立性", w * 0.5f, h * 0.44f, p);
    }

    private void drawGameArena(Canvas c, int w, int h, long now, float dt) {
        int topCol = defeatFlash ? 0xFF3A1620 : (bossActive ? 0xFF281830 : (victoryFlash ? 0xFF132F28 : 0xFF0E1528));
        int botCol = defeatFlash ? 0xFF1D0D14 : 0xFF1A2542;
        p.setShader(new LinearGradient(0, 0, 0, h, topCol, botCol, Shader.TileMode.CLAMP));
        c.drawRect(0, 0, w, h, p);
        p.setShader(null);

        // Moving arena grid
        p.setColor(bossActive ? 0x33FF9F43 : 0x228AB8FF);
        p.setStrokeWidth(2f);
        int gridY = (int) ((scroll * 110f) % 80f);
        for (int y = gridY; y < h; y += 80) c.drawLine(0, y, w, y, p);
        for (int x = 0; x <= w; x += 120) c.drawLine(x, 0, x, h, p);

        // Stars
        p.setColor(0xAAEEF3FF);
        for (int i = 0; i < starX.length; i++) {
            starY[i] = (starY[i] + starSpd[i] * dt * (bossActive ? 2.2f : 1.0f)) % 1.0f;
            c.drawCircle(starX[i] * w, starY[i] * h, 2.5f + (i % 3), p);
        }

        // Trap hazard zone
        if (trapWarn) {
            p.setColor(0x44F0C05A);
            rf.set(w * 0.10f, h * 0.62f, w * 0.90f, h * 0.78f);
            c.drawRoundRect(rf, 16f, 16f, p);
            p.setColor(0xFFF0C05A);
            p.setTextAlign(Paint.Align.CENTER);
            p.setTextSize(w * 0.032f);
            c.drawText("TRAP ZONE", w * 0.5f, h * 0.71f, p);
        }

        // Enemy / Boss sprite
        float ex = enemyX * w;
        float ey = enemyY * h;
        if (bossActive) {
            float bob = (float) Math.sin(now / 350.0) * 14f;
            p.setColor(0x55FF6B78);
            c.drawCircle(ex, ey + bob, w * 0.13f, p);
            p.setColor(0xFFFF6B78);
            rf.set(ex - w * 0.09f, ey + bob - w * 0.07f, ex + w * 0.09f, ey + bob + w * 0.07f);
            c.drawRoundRect(rf, 24f, 24f, p);
            p.setColor(Color.WHITE);
            c.drawCircle(ex - w * 0.035f, ey + bob - w * 0.01f, 10f, p);
            c.drawCircle(ex + w * 0.035f, ey + bob - w * 0.01f, 10f, p);
        } else {
            p.setColor(0xFFFF9F43);
            c.drawCircle(ex, ey, w * 0.042f, p);
            p.setColor(0xFF1A1E2E);
            c.drawCircle(ex - 9f, ey - 4f, 4f, p);
            c.drawCircle(ex + 9f, ey - 4f, 4f, p);
        }

        // Player avatar
        float px = playerX * w;
        float py = h * 0.80f + (float) Math.sin(now / 260.0) * 8f;
        p.setColor(0x444AD08C);
        c.drawCircle(px, py, w * 0.068f, p);
        p.setColor(0xFF4AD08C);
        c.drawCircle(px, py, w * 0.044f, p);
        p.setColor(0xFFEAFBF3);
        c.drawCircle(px, py - 8f, 11f, p);

        // Compact top-right/left Game HUD positioned cleanly below DemoVideoStageActivity evidence banner
        float hudTopY = h * 0.235f;
        p.setColor(0xD80D1220);
        rf.set(24f, hudTopY, w - 24f, hudTopY + 78f);
        c.drawRoundRect(rf, 18f, 18f, p);
        p.setTextAlign(Paint.Align.LEFT);
        p.setColor(0xFFE6C37E);
        p.setFakeBoldText(true);
        p.setTextSize(w * 0.032f);
        c.drawText("ENGAWA QUEST", 48f, hudTopY + 34f, p);
        p.setFakeBoldText(false);
        p.setColor(0xFFEAF0FA);
        p.setTextSize(w * 0.028f);
        c.drawText("SCORE " + score + "   COMBO x" + combo, 48f, hudTopY + 62f, p);

        // HP bar
        float barX = w * 0.56f, barY = hudTopY + 24f, barW = w * 0.36f, barH = 26f;
        p.setColor(0xFF283048);
        rf.set(barX, barY, barX + barW, barY + barH);
        c.drawRoundRect(rf, 12f, 12f, p);
        float hpFrac = Math.max(0f, Math.min(1f, (float) hp / maxHp));
        p.setColor(hpFrac < 0.35f ? 0xFFFF6B78 : 0xFF4AD08C);
        rf.set(barX, barY, barX + barW * hpFrac, barY + barH);
        c.drawRoundRect(rf, 12f, 12f, p);
        p.setColor(Color.WHITE);
        p.setTextAlign(Paint.Align.CENTER);
        p.setTextSize(20f);
        c.drawText("HP " + hp + "/" + maxHp, barX + barW * 0.5f, barY + 20f, p);
    }
}

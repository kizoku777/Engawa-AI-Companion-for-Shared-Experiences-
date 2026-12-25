package dev.muse.plus;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Canvas;
import android.graphics.ColorFilter;
import android.graphics.Paint;
import android.graphics.PixelFormat;
import android.graphics.RectF;
import android.graphics.drawable.Drawable;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.util.LruCache;
import java.io.File;
import java.util.Collections;
import java.util.HashSet;
import java.util.Set;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * 60fps grounded foot-pivot standing-art Drawable rendering user-imported PSD presets.
 * Preserves existing WebpMascot animations completely; MuseOverlay switches cleanly between them.
 */
final class PsdTachieDrawable extends Drawable {
    private static final ExecutorService DECODER = Executors.newSingleThreadExecutor(r -> {
        Thread t = new Thread(r, "PsdTachieDecode");
        t.setDaemon(true);
        return t;
    });

    private final Context appCtx;
    private final PsdTachieMapping mapping;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG | Paint.FILTER_BITMAP_FLAG);
    private final Paint shadowPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final RectF shadowRect = new RectF();
    private final LruCache<String, Bitmap> cache = new LruCache<>(28 * 1024) {
        @Override protected int sizeOf(String key, Bitmap value) {
            return Math.max(1, value.getAllocationByteCount() / 1024);
        }
    };
    private final Set<String> pending = Collections.synchronizedSet(new HashSet<>());
    private final Runnable tick = this::invalidateSelf;

    private PsdLayerPack.Meta meta;
    private String curPresetKey = "";
    private String curMotion = "idle";
    private long presetChangedAt = SystemClock.elapsedRealtime();
    private boolean speaking, blink, breathing = true, saving;
    private float amplitude = 1f;
    private int activeCapMs = 16, idleCapMs = 33, idleStaticCapMs = 50;

    PsdTachieDrawable(Context ctx, PsdTachieMapping mapping) {
        this.appCtx = ctx.getApplicationContext();
        this.mapping = mapping;
        this.shadowPaint.setColor(0x6606080E);
        this.shadowPaint.setStyle(Paint.Style.FILL);
        reload();
    }

    boolean isReady() {
        return meta != null && meta.presetCount > 0;
    }

    void reload() {
        cache.evictAll();
        pending.clear();
        meta = PsdLayerPack.loadMeta(appCtx);
        if (meta != null) {
            // Pre-warm core idle & talk sprites so first frame is instant
            for (String hot : new String[]{mapping.defaultIdle, mapping.defaultTalkOpen, mapping.defaultBlink}) {
                loadAsync(hot);
            }
            curPresetKey = mapping.defaultIdle;
            presetChangedAt = SystemClock.elapsedRealtime();
        }
        invalidateSelf();
    }

    void setRenderCaps(int activeMs, int idleMs, int idleStaticMs) {
        activeCapMs = Math.max(16, activeMs);
        idleCapMs = Math.max(16, idleMs);
        idleStaticCapMs = Math.max(idleCapMs, idleStaticMs);
    }

    void update(String expression, String stage, boolean speaking, String mouth,
                boolean blink, boolean breathing, boolean saving, float amplitude) {
        this.speaking = speaking;
        this.blink = blink;
        this.breathing = breathing;
        this.saving = saving;
        this.amplitude = Math.max(0.25f, Math.min(2.0f, amplitude));

        String nextKey = mapping.resolve(expression, stage, speaking, mouth, blink);
        if (!nextKey.equals(curPresetKey)) {
            curPresetKey = nextKey;
            PsdTachieMapping.PresetSpec spec = mapping.preset(nextKey);
            curMotion = spec != null ? spec.motion : "idle";
            presetChangedAt = SystemClock.elapsedRealtime();
            loadAsync(nextKey);
        }
        invalidateSelf();
    }

    private Bitmap getOrLoad(String key) {
        Bitmap b = cache.get(key);
        if (b != null && !b.isRecycled()) return b;
        loadAsync(key);
        Bitmap fallback = cache.get(mapping.defaultIdle);
        return (fallback != null && !fallback.isRecycled()) ? fallback : null;
    }

    private void loadAsync(String key) {
        if (key == null || key.isEmpty() || cache.get(key) != null || !pending.add(key)) return;
        File file = PsdLayerPack.spriteFile(appCtx, key);
        if (!file.isFile()) {
            pending.remove(key);
            return;
        }
        DECODER.execute(() -> {
            try {
                Bitmap bmp = BitmapFactory.decodeFile(file.getAbsolutePath());
                if (bmp != null) {
                    cache.put(key, bmp);
                    main.post(this::invalidateSelf);
                }
            } finally {
                pending.remove(key);
            }
        });
    }

    @Override public void draw(Canvas canvas) {
        if (meta == null) return;
        Bitmap bmp = getOrLoad(curPresetKey);
        if (bmp == null) return;

        int bw = getBounds().width();
        int bh = getBounds().height();
        if (bw <= 0 || bh <= 0) return;

        long now = SystemClock.elapsedRealtime();
        float lt = Math.max(0f, (now - presetChangedAt) / 1000f);
        float amp = breathing || speaking ? amplitude : 0f;
        float[] m = motionParams(curMotion, lt, amp);
        // m = {dx, dy, rotDeg, sx, sy}

        float baseScale = Math.min((float) bw / meta.width, (float) bh / meta.height) * 0.96f;
        float anchorX = getBounds().left + bw * 0.5f;
        float anchorY = getBounds().top + bh * 0.96f;

        // Subtle grounded contact shadow
        float shRx = bw * 0.25f * (1f - Math.max(0f, -m[1]) / 160f);
        float shRy = Math.max(3f, bh * 0.022f * (1f - Math.max(0f, -m[1]) / 200f));
        shadowRect.set(anchorX + m[0] * 0.35f - shRx, anchorY - shRy * 0.8f,
                anchorX + m[0] * 0.35f + shRx, anchorY + shRy * 1.1f);
        canvas.drawOval(shadowRect, shadowPaint);

        canvas.save();
        canvas.translate(anchorX + m[0] * baseScale, anchorY + m[1] * baseScale);
        canvas.rotate(m[2]);
        canvas.scale(m[3] * baseScale, m[4] * baseScale);
        canvas.drawBitmap(bmp, -meta.pivotX, -meta.pivotY, paint);
        canvas.restore();

        unscheduleSelf(tick);
        boolean active = speaking || blink || lt < 0.9f || !"idle".equals(curMotion);
        int delay = ExpressionPaceGuard.smoothRenderIntervalMs(
                active ? activeCapMs : (breathing ? idleCapMs : idleStaticCapMs),
                active, false, saving);
        scheduleSelf(tick, SystemClock.uptimeMillis() + delay);
    }

    /** Same smooth YMM4-style spring/wave motion curves used in the approved 60fps demo v2. */
    private static float[] motionParams(String kind, float lt, float amp) {
        if (amp <= 0.01f) return new float[]{0f, 0f, 0f, 1f, 1f};
        double sEnv = Math.exp(-lt * 4.5);
        double dx = 0, dy = 0, rot = 0, sx = 1, sy = 1;
        switch (kind) {
            case "idle":
                dy = 2.0 * Math.sin(lt * 2.4);
                rot = 0.3 * Math.sin(lt * 1.4);
                sy = 1.0 + 0.008 * Math.sin(lt * 2.4);
                break;
            case "idle_slow":
                dy = 1.5 * Math.sin(lt * 1.8);
                rot = 0.2 * Math.sin(lt * 1.1);
                sy = 1.0 + 0.006 * Math.sin(lt * 1.8);
                break;
            case "talk":
                dy = -3.5 * Math.abs(Math.sin(lt * 6.5)) - 6.0 * sEnv;
                rot = 0.6 * Math.sin(lt * 3.0);
                sx = 1.0 + 0.012 * sEnv;
                sy = 1.0 - 0.012 * sEnv + 0.01 * Math.abs(Math.sin(lt * 6.5));
                break;
            case "talk_calm":
                dy = -2.0 * Math.abs(Math.sin(lt * 4.2));
                rot = 0.8 * Math.sin(lt * 1.9);
                sy = 1.0 + 0.008 * Math.abs(Math.sin(lt * 4.2));
                break;
            case "gentle_bounce": {
                double b = Math.abs(Math.sin(lt * 4.5));
                dy = -7.0 * b;
                rot = 1.4 * Math.sin(lt * 2.2);
                sx = 1.0 + 0.02 * (1.0 - b) * sEnv;
                sy = 1.0 + 0.02 * b * sEnv;
                break;
            }
            case "jump": {
                double pop = lt < 0.28 ? -34.0 * Math.sin(lt / 0.28 * Math.PI) : -6.0 * sEnv;
                double sq = 1.0 + 0.055 * Math.cos(Math.min(1.0, lt / 0.28) * Math.PI) * sEnv;
                dy = pop; sx = 1.0 / sq; sy = sq;
                break;
            }
            case "shy_sway":
                dx = 7.0 * Math.sin(lt * 3.8);
                dy = -3.0 * Math.abs(Math.sin(lt * 3.8));
                rot = 2.2 * Math.sin(lt * 3.8);
                sy = 1.0 + 0.01 * Math.sin(lt * 3.8);
                break;
            case "hop_happy": {
                double b = Math.abs(Math.sin(lt * 5.8));
                dx = 4.0 * Math.sin(lt * 2.9);
                dy = -18.0 * b;
                rot = 2.0 * Math.sin(lt * 2.9);
                sx = 1.0 - 0.02 * b;
                sy = 1.0 + 0.025 * b;
                break;
            }
            case "lean_in": {
                double sc = 1.0 + 0.045 * (1.0 - Math.exp(-lt * 8.0));
                dy = -10.0 * sEnv;
                rot = -1.6 * Math.exp(-lt * 3.0);
                sx = sc; sy = sc;
                break;
            }
            case "smug_nod":
                dy = lt < 0.9 ? 5.0 * Math.max(0.0, Math.sin(lt * 5.0)) : 0.0;
                rot = -1.8 + 1.2 * Math.sin(lt * 2.2);
                break;
            case "tilt_side":
                dx = -3.0;
                rot = -3.2 * (1.0 - Math.exp(-lt * 10.0));
                break;
            case "angry_shake":
                dx = 6.5 * Math.sin(lt * 46.0) * Math.exp(-lt * 2.0);
                dy = -8.0 * Math.abs(Math.sin(lt * 7.0)) * Math.exp(-lt * 1.5);
                rot = 1.2 * Math.sin(lt * 23.0) * Math.exp(-lt * 2.2);
                sx = 1.03; sy = 0.98;
                break;
            case "question_tilt":
                dy = -5.0 * sEnv;
                rot = 4.2 * (1.0 - Math.exp(-lt * 9.0));
                break;
            case "wobble":
                dx = 5.0 * Math.sin(lt * 8.5);
                dy = 2.0 * Math.sin(lt * 17.0);
                rot = 3.0 * Math.sin(lt * 6.0);
                break;
            case "panic_shiver":
                dx = 4.5 * Math.sin(lt * 52.0);
                dy = -3.0 * Math.abs(Math.sin(lt * 20.0));
                rot = Math.sin(lt * 40.0);
                break;
            case "big_shock": {
                double pop = lt < 0.24 ? -42.0 * Math.sin(lt / 0.24 * Math.PI) : 0.0;
                double sc = 1.0 + 0.06 * Math.exp(-lt * 7.0);
                dx = 8.0 * Math.sin(lt * 55.0) * Math.exp(-lt * 2.8);
                dy = pop;
                rot = 1.8 * Math.sin(lt * 32.0) * Math.exp(-lt * 3.0);
                sx = sc; sy = sc;
                break;
            }
            case "slow_drift":
                dx = 4.0 * Math.sin(lt * 1.5);
                dy = 4.0 * Math.sin(lt * 2.1);
                rot = 1.5 * Math.sin(lt * 1.5);
                sy = 1.0 + 0.009 * Math.sin(lt * 2.1);
                break;
            case "laugh_bounce": {
                double b = Math.abs(Math.sin(lt * 9.5));
                dy = -14.0 * b;
                rot = 2.0 * Math.sin(lt * 4.7);
                sx = 1.0 + 0.025 * (1.0 - b);
                sy = 1.0 - 0.02 * (1.0 - b);
                break;
            }
            default:
                dy = 2.0 * Math.sin(lt * 2.4);
                break;
        }
        return new float[]{
                (float) (dx * amp),
                (float) (dy * amp),
                (float) (rot * amp),
                (float) (1.0 + (sx - 1.0) * amp),
                (float) (1.0 + (sy - 1.0) * amp),
        };
    }

    @Override public void setAlpha(int alpha) { paint.setAlpha(alpha); invalidateSelf(); }
    @Override public void setColorFilter(ColorFilter cf) { paint.setColorFilter(cf); invalidateSelf(); }
    @Override public int getOpacity() { return PixelFormat.TRANSLUCENT; }
}

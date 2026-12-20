package dev.muse.plus;

import android.content.Context;
import android.content.res.AssetManager;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.LinearGradient;
import android.graphics.Matrix;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RadialGradient;
import android.graphics.Shader;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.os.SystemClock;
import android.view.View;
import java.io.IOException;
import java.time.ZonedDateTime;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Painted Japanese veranda (縁側) scene with composition-locked time-of-day crossfades,
 * 4-season living garden accents, deterministic in-app weather/wind layers, and low-allocation
 * lightweight rendering aligned with RuntimeBudget and Issue #5 §2 / §10.2.
 *
 * <p>Keeps the same wooden veranda, garden, pond, eaves, and composition across all times,
 * seasons, and weather states. Zero external API calls and zero location access. Stops all
 * animation timers immediately when hidden, paused, screen-off, or reduced-motion.</p>
 */
final class VerandaScene extends View {
    enum Phase {
        MORNING("veranda/veranda_morning.webp"),
        DAY("veranda/veranda_day.webp"),
        EVENING("veranda/veranda_evening.webp"),
        NIGHT("veranda/veranda_night.webp"),
        RAIN("veranda/veranda_rain.webp");

        final String assetPath;
        Phase(String assetPath) { this.assetPath = assetPath; }
    }

    /** Pure blend descriptor testable on JVM without Android bitmaps. */
    record Blend(Phase primary, Phase secondary, float secondaryAlpha, float daylight, boolean rain) {}

    /** Lightweight draw telemetry snapshot (no allocations during steady-state draws). */
    record RenderStats(int frames, double meanMs, double p95Ms, double maxMs) {}

    // Normalized UV coordinates calibrated directly to the composition-locked 756x1344 master illustration.
    static final float ZABUTON_UV_X = 0.520f;
    static final float FLOOR_UV_Y = 0.838f;
    private static final float TEACUP_UV_X = 0.828f;
    private static final float TEACUP_UV_Y = 0.728f;
    private static final float POND_UV_X = 0.695f;
    private static final float POND_UV_Y = 0.652f;
    private static final float FURIN_UV_X = 0.878f;
    private static final float FURIN_UV_Y = 0.215f;
    private static final float SHOJI_UV_X = 0.055f;
    private static final float SHOJI_UV_Y = 0.460f;
    private static final float EAVES_Y_UV = 0.145f;

    private static final ExecutorService DECODER = Executors.newSingleThreadExecutor(r -> {
        Thread t = new Thread(r, "VerandaSceneDecode");
        t.setDaemon(true);
        return t;
    });
    private static final Map<Phase, Bitmap> CACHE = new LinkedHashMap<>(4, 0.75f, true) {
        @Override protected boolean removeEldestEntry(Map.Entry<Phase, Bitmap> eldest) {
            return size() > 3;
        }
    };
    private static final java.util.Set<Phase> LOADING = java.util.Collections.synchronizedSet(new java.util.HashSet<>());

    /** Releases cached scene bitmaps when the app moves to background under memory pressure. */
    static void trimCache() {
        synchronized (CACHE) { CACHE.clear(); }
    }

    private final Paint bitmapPaint = new Paint(Paint.ANTI_ALIAS_FLAG | Paint.FILTER_BITMAP_FLAG);
    private final Paint fxPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint glowPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint sunPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Path petalPath = new Path();
    private final Path leafPath = new Path();
    private final Path swayPath = new Path();
    private final Matrix drawMatrix = new Matrix();
    private final float[] mappedPoint = new float[2];
    private final Handler mainHandler = new Handler(Looper.getMainLooper());
    private final PowerManager power;
    private final AssetManager assets;

    // Cached shaders to avoid per-frame allocations on software/GPU Canvas
    private Shader cachedNightGlow;
    private float cachedGlowW, cachedGlowH;
    private Shader cachedSunbeam;
    private float cachedSunW, cachedSunH;
    private int cachedSunColor;

    private boolean active;
    private boolean rain;
    private double overrideHour = -1;
    private Boolean overrideRain = null;
    private VerandaEnvironment.Season overrideSeason = null;
    private VerandaEnvironment.Weather overrideWeather = null;
    private float overrideAnimTimeSec = -1f;
    private RuntimeBudget.Tier budgetTier = RuntimeBudget.Tier.FULL;

    // Smooth boundary transition state (few-second crossfade on live phase/weather switch)
    private Phase lastSettledPrimary;
    private Phase transitioningFrom;
    private long transitionStartMs;
    private static final long LIVE_TRANSITION_MS = 3000L;

    private float anchorX;
    private float anchorFloorY;
    private int sourceW = 756;
    private int sourceH = 1344;
    private int projectedW, projectedH, projectedSrcW, projectedSrcH;

    // Fixed ring buffer for render time telemetry (64 frames, zero allocation)
    private final long[] drawNanosRing = new long[64];
    private int drawRingCount;
    private int drawRingCursor;

    VerandaScene(Context c, boolean rain) {
        super(c);
        this.rain = rain;
        this.power = c.getSystemService(PowerManager.class);
        this.assets = c.getAssets();
        setWillNotDraw(false);
    }

    void setRain(boolean value) {
        if (this.rain != value) {
            this.rain = value;
            invalidate();
        }
    }

    void setBudgetTier(RuntimeBudget.Tier tier) {
        if (tier != null) this.budgetTier = tier;
    }

    /** Deterministic time/weather override for previews and automated visual tests. Pass -1 to restore live clock. */
    void setPreviewOverride(double hour, Boolean rainMode) {
        setPreviewOverride(hour, rainMode, null, null, -1f);
    }

    /** Extended deterministic override including season, weather, and animation clock for visual comparisons. */
    void setPreviewOverride(double hour, Boolean rainMode,
                            VerandaEnvironment.Season season,
                            VerandaEnvironment.Weather weather,
                            float animTimeSec) {
        this.overrideHour = hour;
        this.overrideRain = rainMode;
        this.overrideSeason = season;
        this.overrideWeather = weather;
        this.overrideAnimTimeSec = animTimeSec;
        this.transitioningFrom = null;
        if (hour >= 0) {
            boolean effectiveRain = weather == VerandaEnvironment.Weather.RAIN
                    || (weather == null && (rainMode != null ? rainMode : rain));
            Blend b = computeBlend(hour, effectiveRain);
            loadSyncForPreview(b.primary());
            if (b.secondaryAlpha() > 0.01f) loadSyncForPreview(b.secondary());
        }
        invalidate();
    }

    VerandaEnvironment.State currentEnvironment() {
        ZonedDateTime now = ZonedDateTime.now();
        double hour = overrideHour >= 0 ? overrideHour : (now.getHour() + now.getMinute() / 60.0);
        VerandaEnvironment.Season season = overrideSeason != null
                ? overrideSeason : VerandaEnvironment.seasonForMonth(now.getMonthValue());
        VerandaEnvironment.Weather weather;
        if (overrideWeather != null) {
            weather = overrideWeather;
        } else if (overrideRain != null) {
            weather = overrideRain ? VerandaEnvironment.Weather.RAIN : VerandaEnvironment.Weather.BREEZY;
        } else if (rain) {
            weather = VerandaEnvironment.Weather.RAIN;
        } else {
            weather = VerandaEnvironment.autoWeatherFor(now.toLocalDate(), (int) Math.floor(hour));
        }
        return VerandaEnvironment.compute(hour, season, weather);
    }

    void running(boolean on) {
        active = on;
        if (on) invalidate();
    }

    /** Syncs scene immediately after clock, timezone, or resume change without resetting motion abruptly. */
    void syncClock() {
        invalidate();
    }

    RenderStats renderStats() {
        int n = Math.min(drawRingCount, drawNanosRing.length);
        if (n == 0) return new RenderStats(0, 0, 0, 0);
        long[] copy = new long[n];
        System.arraycopy(drawNanosRing, 0, copy, 0, n);
        java.util.Arrays.sort(copy);
        double sum = 0;
        for (long v : copy) sum += v / 1_000_000.0;
        return new RenderStats(n, sum / n, copy[Math.min(n - 1, (int) (n * 0.95))] / 1_000_000.0,
                copy[n - 1] / 1_000_000.0);
    }

    float anchorX() { return anchorX > 0 ? anchorX : getWidth() * ZABUTON_UV_X; }
    float anchorFloorY() { return anchorFloorY > 0 ? anchorFloorY : getHeight() * FLOOR_UV_Y; }

    /** Subtle environmental color harmony for the character so she feels lit by the veranda. */
    int ambientTintColor() {
        VerandaEnvironment.State env = currentEnvironment();
        Blend b = currentBlend(env);
        if (b.rain()) return Color.argb(18, 175, 195, 220);
        if (b.primary() == Phase.NIGHT || (b.secondary() == Phase.NIGHT && b.secondaryAlpha() > 0.55f)) {
            return Color.argb(26, 232, 198, 176); // cozy indoor shoji warmth balanced against moonlit night
        }
        if (b.primary() == Phase.EVENING || (b.secondary() == Phase.EVENING && b.secondaryAlpha() > 0.45f)) {
            return Color.argb(24, 255, 188, 140); // soft sunset peach-gold kiss
        }
        if (env.season() == VerandaEnvironment.Season.AUTUMN && b.daylight() > 0.4f) {
            return Color.argb(16, 252, 212, 176); // warm autumn sunlight tint
        }
        if (env.season() == VerandaEnvironment.Season.WINTER && b.daylight() > 0.4f) {
            return Color.argb(12, 215, 232, 248); // crisp winter daylight tint
        }
        if (b.primary() == Phase.MORNING) {
            return Color.argb(14, 255, 224, 210); // gentle rose-gold morning light
        }
        // Subtle warm shading on bright daylight veranda so white kimono keeps clean figure-ground separation.
        return Color.argb(10, 74, 52, 46);
    }

    /** Pure civil-time -> scene phase blend function (kept compatible with VerandaSceneTest). */
    static Blend computeBlend(double hour, boolean rainMode) {
        double h = ((hour % 24.0) + 24.0) % 24.0;
        if (rainMode) {
            float dayFactor = (h >= 6.0 && h <= 19.0) ? 0.85f : 0.30f;
            return new Blend(Phase.RAIN, Phase.RAIN, 0f, dayFactor, true);
        }
        if (h < 5.0) {
            return new Blend(Phase.NIGHT, Phase.NIGHT, 0f, 0.0f, false);
        } else if (h < 6.5) {
            float f = smoothstep((float) ((h - 5.0) / 1.5));
            return new Blend(Phase.NIGHT, Phase.MORNING, f, f * 0.65f, false);
        } else if (h < 8.5) {
            return new Blend(Phase.MORNING, Phase.MORNING, 0f, 0.80f, false);
        } else if (h < 10.0) {
            float f = smoothstep((float) ((h - 8.5) / 1.5));
            return new Blend(Phase.MORNING, Phase.DAY, f, 0.80f + 0.20f * f, false);
        } else if (h < 16.0) {
            return new Blend(Phase.DAY, Phase.DAY, 0f, 1.0f, false);
        } else if (h < 17.3) {
            float f = smoothstep((float) ((h - 16.0) / 1.3));
            return new Blend(Phase.DAY, Phase.EVENING, f, 1.0f - 0.30f * f, false);
        } else if (h < 18.6) {
            return new Blend(Phase.EVENING, Phase.EVENING, 0f, 0.65f, false);
        } else if (h < 20.0) {
            float f = smoothstep((float) ((h - 18.6) / 1.4));
            return new Blend(Phase.EVENING, Phase.NIGHT, f, 0.65f * (1f - f), false);
        }
        return new Blend(Phase.NIGHT, Phase.NIGHT, 0f, 0.0f, false);
    }

    private static float smoothstep(float x) {
        float t = Math.max(0f, Math.min(1f, x));
        return t * t * (3f - 2f * t);
    }

    private Blend currentBlend(VerandaEnvironment.State env) {
        return computeBlend(env.localHour(), env.isRaining());
    }

    private Bitmap getSceneBitmap(Phase phase) {
        synchronized (CACHE) {
            Bitmap cached = CACHE.get(phase);
            if (cached != null && !cached.isRecycled()) return cached;
        }
        if (LOADING.add(phase)) {
            DECODER.execute(() -> {
                Bitmap decoded = decodePhase(phase);
                LOADING.remove(phase);
                if (decoded != null) {
                    synchronized (CACHE) { CACHE.put(phase, decoded); }
                    mainHandler.post(this::invalidate);
                }
            });
        }
        return null;
    }

    private void loadSyncForPreview(Phase phase) {
        synchronized (CACHE) {
            if (CACHE.containsKey(phase)) return;
        }
        Bitmap decoded = decodePhase(phase);
        if (decoded != null) {
            synchronized (CACHE) { CACHE.put(phase, decoded); }
        }
    }

    private Bitmap decodePhase(Phase phase) {
        try (var input = assets.open(phase.assetPath)) {
            BitmapFactory.Options opts = new BitmapFactory.Options();
            opts.inPreferredConfig = Bitmap.Config.RGB_565; // Opaque background: ~2 MB per full-res illustration
            return BitmapFactory.decodeStream(input, null, opts);
        } catch (IOException | OutOfMemoryError error) {
            return null;
        }
    }

    @Override protected void onSizeChanged(int w, int h, int oldW, int oldH) {
        super.onSizeChanged(w, h, oldW, oldH);
        updateProjectionIfNeeded(w, h);
    }

    private void updateProjectionIfNeeded(int viewW, int viewH) {
        if (viewW <= 0 || viewH <= 0) return;
        if (viewW == projectedW && viewH == projectedH && sourceW == projectedSrcW && sourceH == projectedSrcH) return;
        projectedW = viewW;
        projectedH = viewH;
        projectedSrcW = sourceW;
        projectedSrcH = sourceH;

        float sx = viewW / (float) sourceW;
        float sy = viewH / (float) sourceH;
        float scale = Math.max(sx, sy);
        float drawnW = sourceW * scale;
        float drawnH = sourceH * scale;
        float dx = (viewW - drawnW) * 0.5f;
        float dy;
        float viewRatio = viewW / (float) viewH;
        float srcRatio = sourceW / (float) sourceH;
        if (viewRatio > srcRatio + 0.05f) {
            float targetFloorFrac = viewW > viewH ? 0.85f : 0.86f;
            float desiredDy = viewH * targetFloorFrac - sourceH * FLOOR_UV_Y * scale;
            dy = Math.min(0f, Math.max(viewH - drawnH, desiredDy));
        } else {
            dy = (viewH - drawnH) * 0.5f;
        }
        drawMatrix.reset();
        drawMatrix.postScale(scale, scale);
        drawMatrix.postTranslate(dx, dy);

        mapUv(ZABUTON_UV_X, FLOOR_UV_Y);
        anchorX = mappedPoint[0];
        anchorFloorY = mappedPoint[1];
    }

    private void mapUv(float u, float v) {
        mappedPoint[0] = u * sourceW;
        mappedPoint[1] = v * sourceH;
        drawMatrix.mapPoints(mappedPoint);
    }

    @Override public void onVisibilityAggregated(boolean visible) {
        super.onVisibilityAggregated(visible);
        if (visible && active) invalidate();
    }

    private static float sin(double x) { return (float) Math.sin(x); }
    private static float cos(double x) { return (float) Math.cos(x); }

    @Override protected void onDraw(Canvas c) {
        if (getWidth() <= 0 || getHeight() <= 0) return;
        if (!active && overrideHour < 0) return;
        if (overrideHour < 0 && (!isShown() || (power != null && !power.isInteractive()))) return;

        long drawStart = System.nanoTime();
        VerandaEnvironment.State env = currentEnvironment();
        Blend blend = currentBlend(env);

        // Smooth multi-second transition when live time/weather phase shifts
        long nowMs = SystemClock.elapsedRealtime();
        boolean reducedMotion = Ui.reducedMotion(getContext());
        if (overrideHour < 0) {
            if (lastSettledPrimary != null && lastSettledPrimary != blend.primary() && !reducedMotion) {
                transitioningFrom = lastSettledPrimary;
                transitionStartMs = nowMs;
            }
            lastSettledPrimary = blend.primary();
        }

        Bitmap primary = getSceneBitmap(blend.primary());
        Bitmap secondary = blend.secondaryAlpha() > 0.01f ? getSceneBitmap(blend.secondary()) : null;
        if (primary != null && (primary.getWidth() != sourceW || primary.getHeight() != sourceH)) {
            sourceW = primary.getWidth();
            sourceH = primary.getHeight();
        }
        updateProjectionIfNeeded(getWidth(), getHeight());

        float w = getWidth(), h = getHeight();
        if (primary != null) {
            bitmapPaint.setAlpha(255);
            c.drawBitmap(primary, drawMatrix, bitmapPaint);
            if (secondary != null && blend.secondaryAlpha() > 0.01f) {
                bitmapPaint.setAlpha(Math.round(255 * blend.secondaryAlpha()));
                c.drawBitmap(secondary, drawMatrix, bitmapPaint);
                bitmapPaint.setAlpha(255);
            }
            // Live boundary crossfade from previous phase (~3 seconds)
            if (transitioningFrom != null && transitioningFrom != blend.primary()) {
                float p = (nowMs - transitionStartMs) / (float) LIVE_TRANSITION_MS;
                if (p >= 1f) {
                    transitioningFrom = null;
                } else {
                    Bitmap prevBmp = getSceneBitmap(transitioningFrom);
                    if (prevBmp != null) {
                        bitmapPaint.setAlpha(Math.round(255 * (1f - smoothstep(p))));
                        c.drawBitmap(prevBmp, drawMatrix, bitmapPaint);
                        bitmapPaint.setAlpha(255);
                    }
                }
            }
        } else {
            drawWarmFallbackBackdrop(c, blend);
        }

        // Seasonal atmosphere tint (keeps same veranda architecture & garden composition)
        drawSeasonalTint(c, w, h, env);

        float t = overrideAnimTimeSec >= 0f
                ? overrideAnimTimeSec
                : (overrideHour >= 0 ? 12.5f : (nowMs % 86400000L) / 1000f);
        boolean saving = power != null && power.isPowerSaveMode();
        boolean lightFx = saving || budgetTier == RuntimeBudget.Tier.MODERATE || budgetTier == RuntimeBudget.Tier.SEVERE;

        // Layer 1: Slow drifting sky clouds (daylight & dusk)
        if (env.cloudDensity() > 0.15f && env.daylight() > 0.15f) {
            drawDriftingClouds(c, w, h, t, env, lightFx);
        }

        // Layer 2: Sunbeam shaft (seasonal angle) OR Moon & twinkling stars at night
        if (env.moonStarVisibility() > 0.08f) {
            drawMoonAndStars(c, w, h, t, env.moonStarVisibility(), lightFx);
        } else if (env.sunElevation() > 0.12f && !env.isRaining()) {
            drawSunbeamShaft(c, w, h, env);
        }

        // Layer 3: Wind-swaying garden foliage & grass blades (edge framing, zero overlap with character)
        if (!lightFx) {
            drawWindSwayFoliage(c, w, h, t, env);
        }

        // Layer 4: Delicate teacup steam (more visible in morning, evening, winter, rain)
        drawTeaSteam(c, t, env.steamVisibility());

        // Layer 5: Pond water ripples
        drawPondRipples(c, t, env.hasDrops());

        // Layer 6: Wind-chime (furin) glint & gentle breeze sway
        drawFurinGlint(c, t, env.daylight(), env.isRaining(), env.windStrength());

        // Layer 7: Contextual weather & seasonal particles
        if (env.isRaining()) {
            drawRainAndEavesDrops(c, w, h, t, env.windStrength(), lightFx);
        } else if (env.weather() == VerandaEnvironment.Weather.AFTER_RAIN) {
            drawAfterRainGlisten(c, w, h, t, env.daylight(), lightFx);
        } else if (env.daylight() < 0.25f) {
            drawNightGlowAndFireflies(c, w, h, t, 1f - env.daylight() * 4f, env.season(), lightFx);
        } else {
            drawSeasonalDayParticles(c, w, h, t, env,
                    blend.primary() == Phase.EVENING || blend.secondary() == Phase.EVENING, lightFx);
        }

        // Record draw duration into fixed ring buffer
        long elapsed = System.nanoTime() - drawStart;
        drawNanosRing[drawRingCursor] = elapsed;
        drawRingCursor = (drawRingCursor + 1) % drawNanosRing.length;
        if (drawRingCount < drawNanosRing.length) drawRingCount++;

        if (active && overrideHour < 0) {
            long delay = VerandaEnvironment.frameIntervalMs(budgetTier, saving, reducedMotion);
            if (delay > 0) postInvalidateDelayed(delay);
        }
    }

    private void drawWarmFallbackBackdrop(Canvas c, Blend blend) {
        int top = blend.daylight() < 0.25f ? 0xFF222532 : blend.rain() ? 0xFFC8D3DF : 0xFFECF3F7;
        int bot = blend.daylight() < 0.25f ? 0xFF303442 : 0xFFF4F0E7;
        fxPaint.setShader(new LinearGradient(0, 0, 0, getHeight(), top, bot, Shader.TileMode.CLAMP));
        c.drawRect(0, 0, getWidth(), getHeight(), fxPaint);
        fxPaint.setShader(null);
    }

    private void drawSeasonalTint(Canvas c, float w, float h, VerandaEnvironment.State env) {
        // Single-pass top canopy/sky seasonal wash (avoids multiple full-screen software alpha fills)
        int wash = env.season() == VerandaEnvironment.Season.SPRING ? env.skyWashArgb() : env.foliageTintArgb();
        int baseAlpha = Color.alpha(wash);
        if (baseAlpha <= 0) return;
        int alpha = Math.round(baseAlpha * (env.daylight() > 0.12f ? Math.min(1f, env.daylight() + 0.15f) : 0.35f));
        if (alpha <= 2) return;
        fxPaint.setStyle(Paint.Style.FILL);
        fxPaint.setColor((wash & 0x00FFFFFF) | (alpha << 24));
        c.drawRect(w * 0.14f, 0f, w, h * 0.44f, fxPaint);
    }

    private void drawDriftingClouds(Canvas c, float w, float h, float t,
                                    VerandaEnvironment.State env, boolean lightFx) {
        float unit = w / 412f;
        int count = lightFx ? 2 : 4;
        float speed = (3.5f + env.windStrength() * 7.5f) * unit;
        int baseAlpha = Math.round(36 * env.cloudDensity() * env.daylight());
        if (baseAlpha < 4) return;
        boolean warm = env.localHour() >= 16.0 && env.localHour() < 19.0;
        fxPaint.setStyle(Paint.Style.FILL);
        fxPaint.setColor(Color.argb(baseAlpha, warm ? 255 : 248, warm ? 228 : 252, warm ? 206 : 255));
        float span = w + 160f * unit;
        for (int i = 0; i < count; i++) {
            float cx = ((i * 137f * unit + t * speed * (0.8f + (i % 3) * 0.18f)) % span) - 80f * unit;
            float cy = h * (0.14f + (i % 3) * 0.065f);
            float rw = (44f + (i % 3) * 18f) * unit;
            float rh = rw * 0.34f;
            c.drawOval(cx - rw, cy - rh, cx + rw, cy + rh, fxPaint);
            c.drawOval(cx - rw * 0.5f, cy - rh * 1.25f, cx + rw * 0.65f, cy + rh * 0.6f, fxPaint);
        }
    }

    private void drawSunbeamShaft(Canvas c, float w, float h, VerandaEnvironment.State env) {
        int beamColor = switch (env.season()) {
            case SUMMER -> Color.argb(26, 255, 250, 224);
            case AUTUMN -> Color.argb(28, 255, 214, 152);
            case WINTER -> Color.argb(20, 232, 244, 255);
            default -> Color.argb(22, 255, 240, 220);
        };
        if (cachedSunbeam == null || cachedSunW != w || cachedSunH != h || cachedSunColor != beamColor) {
            cachedSunW = w;
            cachedSunH = h;
            cachedSunColor = beamColor;
            cachedSunbeam = new LinearGradient(
                    w * 0.85f, h * 0.05f, w * 0.25f, h * 0.72f,
                    beamColor, Color.TRANSPARENT, Shader.TileMode.CLAMP);
        }
        sunPaint.setShader(cachedSunbeam);
        sunPaint.setAlpha(Math.round(220 * Math.min(1f, env.sunElevation() * 1.1f)));
        c.drawRect(w * 0.32f, 0f, w, h * 0.46f, sunPaint);
    }

    private void drawMoonAndStars(Canvas c, float w, float h, float t, float vis, boolean lightFx) {
        float unit = w / 412f;
        fxPaint.setStyle(Paint.Style.FILL);
        // Gentle crescent-halo moon visible in the upper right sky opening
        float mx = w * 0.74f;
        float my = h * 0.19f;
        fxPaint.setColor(Color.argb(Math.round(32 * vis), 236, 232, 255));
        c.drawCircle(mx, my, 24f * unit, fxPaint);
        fxPaint.setColor(Color.argb(Math.round(185 * vis), 252, 248, 232));
        c.drawCircle(mx, my, 10.5f * unit, fxPaint);

        // Twinkling stars
        int starCount = lightFx ? 6 : 14;
        for (int i = 0; i < starCount; i++) {
            float sx = w * (0.20f + ((i * 59) % 72) / 100f);
            float sy = h * (0.09f + ((i * 37) % 24) / 100f);
            float twinkle = 0.45f + 0.55f * sin(t * (1.3 + (i % 4) * 0.4) + i * 2.1);
            int alpha = Math.round(160 * vis * twinkle);
            if (alpha < 12) continue;
            fxPaint.setColor(Color.argb(alpha, 242, 244, 255));
            c.drawCircle(sx, sy, (1.1f + (i % 2) * 0.7f) * unit, fxPaint);
        }
    }

    private void drawWindSwayFoliage(Canvas c, float w, float h, float t, VerandaEnvironment.State env) {
        float unit = w / 412f;
        float wind = env.windStrength();
        int bladeColor = switch (env.season()) {
            case SPRING -> Color.argb(48, 126, 178, 114);
            case SUMMER -> Color.argb(56, 62, 134, 72);
            case AUTUMN -> Color.argb(56, 186, 106, 52);
            case WINTER -> Color.argb(34, 124, 140, 152);
        };
        fxPaint.setStyle(Paint.Style.STROKE);
        fxPaint.setStrokeCap(Paint.Cap.ROUND);
        fxPaint.setColor(bladeColor);
        float baseY = anchorFloorY() - 6f * unit;
        // Subtle swaying garden grass tufts along the left/right edges of the veranda opening
        for (int i = 0; i < 6; i++) {
            float bx = (i < 3 ? w * (0.17f + i * 0.032f) : w * (0.81f + (i - 3) * 0.038f));
            float len = (18f + (i % 3) * 7f) * unit;
            float sway = sin(t * (1.6 + wind * 1.4) + i * 1.3) * (4f + wind * 9f) * unit;
            fxPaint.setStrokeWidth((1.8f + (i % 2) * 0.7f) * unit);
            swayPath.reset();
            swayPath.moveTo(bx, baseY);
            swayPath.quadTo(bx + sway * 0.45f, baseY - len * 0.55f, bx + sway, baseY - len);
            c.drawPath(swayPath, fxPaint);
        }
        fxPaint.setStyle(Paint.Style.FILL);
    }

    private void drawTeaSteam(Canvas c, float t, float steamVis) {
        mapUv(TEACUP_UV_X, TEACUP_UV_Y);
        float baseX = mappedPoint[0], baseY = mappedPoint[1];
        float unit = getWidth() / 412f;
        fxPaint.setStyle(Paint.Style.STROKE);
        fxPaint.setStrokeCap(Paint.Cap.ROUND);
        int baseAlpha = Math.round(58 * steamVis);
        for (int i = 0; i < 3; i++) {
            float cycle = (t * 0.26f + i * 0.33f) % 1f;
            float fade = (float) Math.sin(cycle * Math.PI);
            fxPaint.setColor(Color.argb(Math.round(baseAlpha * fade), 255, 250, 244));
            fxPaint.setStrokeWidth((2.4f + cycle * 2.5f) * unit);
            float sx = baseX + (i - 1) * 5.5f * unit + sin(t * 1.4 + i * 2.1 + cycle * 4.0) * 4.5f * unit;
            float sy = baseY - cycle * 40f * unit;
            c.drawLine(sx, sy, sx + sin(t * 1.1 + i) * 3.5f * unit, sy - 11f * unit, fxPaint);
        }
        fxPaint.setStyle(Paint.Style.FILL);
    }

    private void drawPondRipples(Canvas c, float t, boolean rainyOrAfter) {
        mapUv(POND_UV_X, POND_UV_Y);
        float cx = mappedPoint[0], cy = mappedPoint[1];
        float unit = getWidth() / 412f;
        fxPaint.setStyle(Paint.Style.STROKE);
        fxPaint.setStrokeWidth(Math.max(1f, 1.1f * unit));
        int count = rainyOrAfter ? 4 : 2;
        for (int i = 0; i < count; i++) {
            float p = (t * (rainyOrAfter ? 0.55f : 0.28f) + i * (1f / count)) % 1f;
            float alpha = (1f - p) * (rainyOrAfter ? 74f : 42f);
            float rx = (6f + p * (rainyOrAfter ? 26f : 22f)) * unit;
            float ry = rx * 0.30f;
            float ox = ((i * 37) % 44 - 22) * unit;
            float oy = ((i * 23) % 16 - 8) * unit;
            fxPaint.setColor(Color.argb(Math.round(alpha), 255, 250, 244));
            c.drawOval(cx + ox - rx, cy + oy - ry, cx + ox + rx, cy + oy + ry, fxPaint);
        }
        fxPaint.setStyle(Paint.Style.FILL);
    }

    private void drawFurinGlint(Canvas c, float t, float daylight, boolean rainy, float wind) {
        if (rainy) return;
        mapUv(FURIN_UV_X, FURIN_UV_Y);
        float x = mappedPoint[0], y = mappedPoint[1];
        float unit = getWidth() / 412f;
        float sway = sin(t * (1.25 + wind * 0.8)) * (2.5f + wind * 4.5f) * unit;
        float pulse = 0.5f + 0.5f * sin(t * 2.1 + 0.8);
        int alpha = Math.round((daylight > 0.3f ? 58 : 38) * pulse);
        fxPaint.setColor(Color.argb(alpha, 255, 252, 242));
        c.drawCircle(x + sway * 0.4f, y, (4.5f + 2f * pulse) * unit, fxPaint);
    }

    private void drawSeasonalDayParticles(Canvas c, float w, float h, float t,
                                          VerandaEnvironment.State env, boolean warmSunset, boolean lightFx) {
        float unit = w / 412f;
        float daylight = env.daylight();
        float wind = env.windStrength();

        // Soft sunlit komorebi motes
        int moteCount = lightFx ? 5 : 10;
        for (int i = 0; i < moteCount; i++) {
            float px = w * (0.14f + ((i * 73) % 78) / 100f) + sin(t * 0.45 + i * 1.7) * 14f * unit;
            float py = h * (0.10f + ((i * 59) % 58) / 100f) + cos(t * 0.35 + i * 1.3) * 10f * unit;
            float pulse = 0.45f + 0.55f * sin(t * 1.1 + i * 2.3);
            float r = (3.2f + (i % 3) * 2.2f) * unit;
            fxPaint.setColor(Color.argb(Math.round(36 * daylight * pulse),
                    255, warmSunset ? 228 : 246, warmSunset ? 186 : 225));
            c.drawCircle(px, py, r, fxPaint);
        }

        int count = lightFx ? 6 : 12;
        switch (env.season()) {
            case SPRING -> drawDriftingPetals(c, w, h, t, unit, count, wind, warmSunset);
            case SUMMER -> drawSummerLeafMotes(c, w, h, t, unit, count, wind, daylight);
            case AUTUMN -> drawAutumnLeaves(c, w, h, t, unit, count, wind);
            case WINTER -> drawWinterCrispMotes(c, w, h, t, unit, count, wind, daylight);
        }
    }

    private void drawDriftingPetals(Canvas c, float w, float h, float t, float unit,
                                    int count, float wind, boolean warmSunset) {
        for (int i = 0; i < count; i++) {
            float speedY = (14f + (i % 4) * 5.5f) * unit;
            float speedX = (7f + wind * 14f + (i % 3) * 4.0f) * unit;
            float startX = ((i * 113) % 100) / 100f * w;
            float startY = ((i * 89) % 100) / 100f * h;
            float x = (startX + t * speedX + sin(t * 0.9 + i * 1.9) * 22f * unit) % (w + 40f * unit) - 20f * unit;
            float y = (startY + t * speedY) % (h * 0.88f);
            float scale = (0.75f + (i % 3) * 0.30f) * unit;
            float rot = (t * (28f + (i % 4) * 11f) + i * 47f) % 360f;
            float flutter = 0.45f + 0.55f * Math.abs(cos(t * 1.5 + i));
            int alpha = Math.round((135 + (i % 3) * 28) * Math.min(1f, y / (h * 0.12f)) * Math.min(1f, (h * 0.88f - y) / (h * 0.14f)));
            if (alpha <= 8) continue;

            int saved = c.save();
            c.translate(x, y);
            c.rotate(rot);
            c.scale(scale, scale * flutter);
            petalPath.reset();
            petalPath.moveTo(0, -5.5f);
            petalPath.cubicTo(4.5f, -4.5f, 5.2f, 2.2f, 0, 5.5f);
            petalPath.cubicTo(-5.2f, 2.2f, -4.5f, -4.5f, 0, -5.5f);
            petalPath.close();
            fxPaint.setColor(Color.argb(alpha, 255, warmSunset ? 196 : 206, warmSunset ? 204 : 220));
            c.drawPath(petalPath, fxPaint);
            c.restoreToCount(saved);
        }
    }

    private void drawSummerLeafMotes(Canvas c, float w, float h, float t, float unit,
                                     int count, float wind, float daylight) {
        // Fresh green breezy leaf specks + shimmering summer sunlight glints
        for (int i = 0; i < count; i++) {
            float speedX = (10f + wind * 16f + (i % 3) * 4f) * unit;
            float speedY = (8f + (i % 4) * 3.5f) * unit;
            float x = (((i * 97) % 100) / 100f * w + t * speedX) % (w + 30f * unit) - 15f * unit;
            float y = (((i * 67) % 80) / 100f * h + t * speedY + sin(t * 1.3 + i) * 12f * unit) % (h * 0.84f);
            int alpha = Math.round(96 * daylight);
            if (alpha < 10) continue;
            if (i % 3 == 0) {
                int saved = c.save();
                c.translate(x, y);
                c.rotate((t * 32f + i * 53f) % 360f);
                fxPaint.setColor(Color.argb(alpha, 96, 168, 92));
                c.drawOval(-4.5f * unit, -2.2f * unit, 4.5f * unit, 2.2f * unit, fxPaint);
                c.restoreToCount(saved);
            } else {
                fxPaint.setColor(Color.argb(Math.round(alpha * 0.7f), 255, 252, 224));
                c.drawCircle(x, y, (2.2f + (i % 2) * 1.4f) * unit, fxPaint);
            }
        }
    }

    private void drawAutumnLeaves(Canvas c, float w, float h, float t, float unit, int count, float wind) {
        for (int i = 0; i < count; i++) {
            float speedY = (17f + (i % 4) * 6.0f) * unit;
            float speedX = (8f + wind * 15f + (i % 3) * 4.5f) * unit;
            float x = (((i * 107) % 100) / 100f * w + t * speedX + sin(t * 0.85 + i * 2.1) * 26f * unit) % (w + 40f * unit) - 20f * unit;
            float y = (((i * 83) % 100) / 100f * h + t * speedY) % (h * 0.88f);
            float scale = (0.85f + (i % 3) * 0.30f) * unit;
            float rot = (t * (34f + (i % 4) * 10f) + i * 51f) % 360f;
            float flutter = 0.4f + 0.6f * Math.abs(cos(t * 1.3 + i));
            int alpha = Math.round(165 * Math.min(1f, y / (h * 0.12f)) * Math.min(1f, (h * 0.88f - y) / (h * 0.14f)));
            if (alpha <= 10) continue;

            int saved = c.save();
            c.translate(x, y);
            c.rotate(rot);
            c.scale(scale, scale * flutter);
            leafPath.reset();
            leafPath.moveTo(0, -6.5f);
            leafPath.lineTo(5.2f, -1.0f);
            leafPath.lineTo(2.4f, 5.5f);
            leafPath.lineTo(0, 3.8f);
            leafPath.lineTo(-2.4f, 5.5f);
            leafPath.lineTo(-5.2f, -1.0f);
            leafPath.close();
            int r = (i % 2 == 0) ? 214 : 232;
            int g = (i % 2 == 0) ? 94 : 156;
            int b = (i % 2 == 0) ? 58 : 64;
            fxPaint.setColor(Color.argb(alpha, r, g, b));
            c.drawPath(leafPath, fxPaint);
            c.restoreToCount(saved);
        }
    }

    private void drawWinterCrispMotes(Canvas c, float w, float h, float t, float unit,
                                      int count, float wind, float daylight) {
        // Crisp winter air shimmer (delicate frost-light motes — no region-specific heavy snow assumption)
        for (int i = 0; i < count; i++) {
            float x = (((i * 91) % 100) / 100f * w + t * (4f + wind * 7f) * unit + sin(t * 0.7 + i) * 10f * unit) % w;
            float y = (((i * 71) % 85) / 100f * h + t * (6f + (i % 3) * 3f) * unit) % (h * 0.85f);
            float pulse = 0.4f + 0.6f * sin(t * 1.5 + i * 1.7);
            int alpha = Math.round(88 * daylight * pulse);
            if (alpha < 10) continue;
            fxPaint.setColor(Color.argb(alpha, 234, 245, 255));
            c.drawCircle(x, y, (1.8f + (i % 3) * 0.9f) * unit, fxPaint);
        }
    }

    private void drawNightGlowAndFireflies(Canvas c, float w, float h, float t, float nightStrength,
                                           VerandaEnvironment.Season season, boolean lightFx) {
        float unit = w / 412f;
        mapUv(SHOJI_UV_X, SHOJI_UV_Y);
        float glowPulse = 0.88f + 0.12f * sin(t * 0.85);
        float glowRadius = w * 0.62f;
        if (cachedNightGlow == null || cachedGlowW != w || cachedGlowH != h) {
            cachedGlowW = w;
            cachedGlowH = h;
            cachedNightGlow = new RadialGradient(
                    mappedPoint[0], mappedPoint[1], glowRadius,
                    Color.argb(42, 255, 198, 122),
                    Color.TRANSPARENT, Shader.TileMode.CLAMP);
        }
        glowPaint.setShader(cachedNightGlow);
        glowPaint.setAlpha(Math.round(255 * nightStrength * glowPulse));
        c.drawCircle(mappedPoint[0], mappedPoint[1], glowRadius, glowPaint);

        // Serene fireflies in spring/summer/autumn (winter night stays crisp and still with stars)
        if (season == VerandaEnvironment.Season.WINTER) return;
        int count = lightFx ? 4 : (season == VerandaEnvironment.Season.SUMMER ? 10 : 7);
        for (int i = 0; i < count; i++) {
            float fx = w * (0.20f + ((i * 67) % 68) / 100f) + sin(t * 0.55 + i * 2.1) * 18f * unit;
            float fy = h * (0.40f + ((i * 43) % 34) / 100f) + cos(t * 0.48 + i * 1.6) * 14f * unit;
            float blink = (float) Math.pow(0.5 + 0.5 * sin(t * (1.2 + (i % 3) * 0.35) + i * 1.9), 2.2);
            int glowA = Math.round(78 * nightStrength * blink);
            int coreA = Math.round(215 * nightStrength * blink);
            if (coreA < 10) continue;
            fxPaint.setColor(Color.argb(glowA, 224, 248, 160));
            c.drawCircle(fx, fy, 7.5f * unit, fxPaint);
            fxPaint.setColor(Color.argb(coreA, 255, 254, 214));
            c.drawCircle(fx, fy, 2.2f * unit, fxPaint);
        }
    }

    private void drawRainAndEavesDrops(Canvas c, float w, float h, float t, float wind, boolean lightFx) {
        float unit = w / 412f;
        fxPaint.setStyle(Paint.Style.STROKE);
        fxPaint.setStrokeCap(Paint.Cap.ROUND);
        float rainBottom = anchorFloorY() - 18f * unit;
        int count = lightFx ? 20 : 38;
        float slant = (2.0f + wind * 2.8f) * unit;
        for (int i = 0; i < count; i++) {
            float speed = (280f + (i % 4) * 65f) * unit;
            float rx = w * (0.14f + ((i * 79) % 84) / 100f);
            float ry = ((i * 97f * unit) + t * speed) % Math.max(120f, rainBottom);
            float len = (12f + (i % 3) * 5f) * unit;
            fxPaint.setStrokeWidth((0.9f + (i % 2) * 0.35f) * unit);
            fxPaint.setColor(Color.argb(48 + (i % 3) * 14, 232, 242, 252));
            c.drawLine(rx, ry, rx - slant, ry + len, fxPaint);
        }

        // Eaves water droplets (軒下の水滴) dripping gently from the top veranda eaves
        fxPaint.setStyle(Paint.Style.FILL);
        float eavesY = h * EAVES_Y_UV;
        int drops = lightFx ? 3 : 6;
        for (int i = 0; i < drops; i++) {
            float dx = w * (0.22f + i * 0.13f);
            float cycle = (t * (0.42f + (i % 3) * 0.11f) + i * 0.27f) % 1f;
            if (cycle < 0.25f) {
                // Forming droplet bead on the eaves edge
                float r = (1.6f + cycle * 6.5f) * unit;
                fxPaint.setColor(Color.argb(135, 226, 240, 252));
                c.drawCircle(dx, eavesY + r * 0.5f, r, fxPaint);
            } else {
                // Falling droplet
                float fall = (cycle - 0.25f) / 0.75f;
                float dy = eavesY + fall * fall * (rainBottom - eavesY);
                int alpha = Math.round(140 * (1f - fall * 0.75f));
                fxPaint.setColor(Color.argb(alpha, 230, 244, 255));
                c.drawOval(dx - 1.5f * unit, dy - 3.5f * unit, dx + 1.5f * unit, dy + 3.5f * unit, fxPaint);
            }
        }
    }

    private void drawAfterRainGlisten(Canvas c, float w, float h, float t, float daylight, boolean lightFx) {
        float unit = w / 412f;
        // Occasional lingering eaves droplets + soft sunbreak mist motes
        float eavesY = h * EAVES_Y_UV;
        float rainBottom = anchorFloorY() - 22f * unit;
        fxPaint.setStyle(Paint.Style.FILL);
        int drops = lightFx ? 2 : 3;
        for (int i = 0; i < drops; i++) {
            float dx = w * (0.28f + i * 0.24f);
            float cycle = (t * 0.24f + i * 0.37f) % 1f;
            if (cycle > 0.35f) {
                float fall = (cycle - 0.35f) / 0.65f;
                float dy = eavesY + fall * fall * (rainBottom - eavesY);
                fxPaint.setColor(Color.argb(Math.round(115 * (1f - fall)), 238, 249, 255));
                c.drawCircle(dx, dy, 2.0f * unit, fxPaint);
            }
        }
        int glints = lightFx ? 4 : 8;
        for (int i = 0; i < glints; i++) {
            float gx = w * (0.18f + ((i * 67) % 72) / 100f);
            float gy = h * (0.34f + ((i * 41) % 42) / 100f);
            float pulse = 0.4f + 0.6f * sin(t * 1.4 + i * 1.8);
            fxPaint.setColor(Color.argb(Math.round(54 * Math.max(0.3f, daylight) * pulse), 245, 252, 255));
            c.drawCircle(gx, gy, (2.2f + (i % 3) * 1.4f) * unit, fxPaint);
        }
    }
}

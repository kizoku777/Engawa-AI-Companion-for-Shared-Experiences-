package dev.muse.plus;

import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.TextView;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;
import java.io.File;
import java.io.FileOutputStream;
import java.io.OutputStreamWriter;
import java.nio.charset.StandardCharsets;
import org.junit.Test;
import org.junit.runner.RunWith;
import static org.junit.Assert.*;

/**
 * Phase 8 / 9 / 10 Android 15 instrumentation verification, performance benchmark,
 * AFTER screenshot suite, and animation frame capture for comparison videos.
 *
 * <p>Uses 0 paid API calls (mock/device mode only) and keeps production FLAG_SECURE intact.</p>
 */
@RunWith(AndroidJUnit4.class)
public final class UxAfterCaptureAndRegressionDeviceTest {

    private static File outDir(String sub) {
        var ctx = InstrumentationRegistry.getInstrumentation().getTargetContext();
        File dir = new File(ctx.getExternalFilesDir(null), sub);
        if (!dir.exists()) dir.mkdirs();
        return dir;
    }

    private static void snap(View view, File dir, String name) throws Exception {
        int w = view.getWidth();
        int h = view.getHeight();
        assertTrue("View must have non-zero size for " + name + ": " + w + "x" + h, w > 0 && h > 0);
        Bitmap bmp = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888);
        Canvas canvas = new Canvas(bmp);
        view.draw(canvas);
        File file = new File(dir, name);
        try (FileOutputStream fos = new FileOutputStream(file)) {
            bmp.compress(Bitmap.CompressFormat.PNG, 90, fos);
        }
        bmp.recycle();
    }

    private static View findByDesc(View root, String desc) {
        if (desc.contentEquals(root.getContentDescription() == null ? "" : root.getContentDescription())) return root;
        if (root instanceof ViewGroup g) {
            for (int i = 0; i < g.getChildCount(); i++) {
                View v = findByDesc(g.getChildAt(i), desc);
                if (v != null) return v;
            }
        }
        return null;
    }

    private static Button findButton(View root, String label) {
        if (root instanceof Button b && label.equals(b.getText().toString())) return b;
        if (root instanceof ViewGroup g) {
            for (int i = 0; i < g.getChildCount(); i++) {
                Button b = findButton(g.getChildAt(i), label);
                if (b != null) return b;
            }
        }
        return null;
    }

    @Test public void verifyAndCaptureAllAfterScreensOnboardingBubblesAndMetrics() throws Exception {
        var ins = InstrumentationRegistry.getInstrumentation();
        var ctx = ins.getTargetContext();
        Store store = Store.get(ctx);
        File shots = outDir("ux_after");
        File video1 = outDir("ux_video1_env");
        File video3 = outDir("ux_video3_bubbles");
        StringBuilder metrics = new StringBuilder();

        // ---- PART 1: Onboarding 6-step full flow & captures ----
        store.prefs.edit().clear().putString("mode", "mock").commit();
        TimeTheme.setPreviewOverride(TimeTheme.Slot.MORNING);

        MainActivity act = (MainActivity) ins.startActivitySync(
                new Intent(ctx, MainActivity.class)
                        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                        .putExtra("forceOnboarding", true));
        try {
            Thread.sleep(1600);
            for (int step = 0; step < OnboardingState.TOTAL_STEPS; step++) {
                final int s = step;
                ins.runOnMainSync(() -> {
                    OnboardingView ov = act.currentOnboarding();
                    assertNotNull("OnboardingView must be active at step " + s, ov);
                    ov.goToStep(s);
                });
                Thread.sleep(300);
                ins.runOnMainSync(() -> {
                    try { snap(act.getWindow().getDecorView(), shots, "after_08_onboard_step" + (s + 1) + ".png"); }
                    catch (Exception e) { throw new RuntimeException(e); }
                });
            }

            // Finish onboarding safely -> transitions to Veranda with observe=false (fail-closed)
            ins.runOnMainSync(() -> {
                OnboardingState.saveObserveConsent(store.prefs, false, false, false, false);
                OnboardingState.complete(store.prefs);
                act.home();
            });
            Thread.sleep(1500);
            assertFalse("Observe must stay OFF when refused in onboarding", store.flag("observe"));
            assertFalse("Cloud share must stay OFF when refused in onboarding", store.flag("shareContext"));

            // ---- PART 2: All 5 TimeThemes + Rain + 4 Seasons ----
            TimeTheme.Slot[] slots = {
                    TimeTheme.Slot.MORNING, TimeTheme.Slot.DAY_SKY, TimeTheme.Slot.DAY_SAKURA,
                    TimeTheme.Slot.EVENING, TimeTheme.Slot.NIGHT
            };
            double[] hours = {8.0, 13.0, 13.0, 17.75, 22.0};
            String[] themeFiles = {
                    "after_01_morning_veranda.png",
                    "after_02_day_sky_veranda.png",
                    "after_03_day_sakura_veranda.png",
                    "after_04_evening_veranda.png",
                    "after_05_night_veranda.png"
            };
            for (int i = 0; i < slots.length; i++) {
                final int idx = i;
                ins.runOnMainSync(() -> {
                    TimeTheme.setPreviewOverride(slots[idx]);
                    act.home();
                    Veranda v = act.currentVeranda();
                    assertNotNull(v);
                    v.sky.setPreviewOverride(hours[idx], false, VerandaEnvironment.Season.SPRING,
                            VerandaEnvironment.Weather.BREEZY, 12.5f);
                    v.refreshTheme();
                });
                Thread.sleep(500);
                ins.runOnMainSync(() -> {
                    try {
                        snap(act.getWindow().getDecorView(), shots, themeFiles[idx]);
                        if (idx == 1) {
                            Veranda v = act.currentVeranda();
                            View actor = findByDesc(v, "キャラクターに話しかける");
                            int vw = v.getWidth(), vh = v.getHeight();
                            View dock = v.getChildAt(3);
                            int dockH = dock != null ? dock.getHeight() : 0;
                            double bgPct = vh > 0 ? 100.0 * (vh - dockH) / vh : 0;
                            double actorAreaPct = (vw > 0 && vh > 0 && actor != null)
                                    ? 100.0 * (actor.getWidth() * (double) actor.getHeight()) / (vw * (double) vh) : 0;
                            metrics.append("viewport=").append(vw).append("x").append(vh).append("\n");
                            metrics.append("dock_height_px=").append(dockH).append("\n");
                            metrics.append("veranda_visible_height_pct=").append(String.format("%.2f", bgPct)).append("\n");
                            metrics.append("actor_box_px=").append(actor != null ? actor.getWidth() + "x" + actor.getHeight() : "none").append("\n");
                            metrics.append("actor_area_pct=").append(String.format("%.2f", actorAreaPct)).append("\n");

                            // 60-frame benchmark on real Android 15 Canvas
                            Bitmap benchBmp = Bitmap.createBitmap(vw, vh, Bitmap.Config.ARGB_8888);
                            Canvas benchCanvas = new Canvas(benchBmp);
                            long[] nanos = new long[60];
                            for (int k = 0; k < 60; k++) {
                                long t0 = System.nanoTime();
                                v.sky.draw(benchCanvas);
                                nanos[k] = System.nanoTime() - t0;
                            }
                            benchBmp.recycle();
                            java.util.Arrays.sort(nanos);
                            double sum = 0;
                            for (long n : nanos) sum += n / 1_000_000.0;
                            metrics.append("after_scene_draw_mean_ms=").append(String.format("%.3f", sum / 60.0)).append("\n");
                            metrics.append("after_scene_draw_p95_ms=").append(String.format("%.3f", nanos[56] / 1_000_000.0)).append("\n");
                            metrics.append("after_scene_draw_max_ms=").append(String.format("%.3f", nanos[59] / 1_000_000.0)).append("\n");

                            var pm = new android.os.Debug.MemoryInfo();
                            android.os.Debug.getMemoryInfo(pm);
                            metrics.append("after_pss_kb=").append(pm.getTotalPss()).append("\n");
                        }
                    } catch (Exception e) { throw new RuntimeException(e); }
                });
            }

            // Rain + 4 Seasons captures
            ins.runOnMainSync(() -> {
                TimeTheme.setPreviewOverride(TimeTheme.Slot.DAY_SKY);
                act.home();
                act.currentVeranda().sky.setPreviewOverride(14.0, true,
                        VerandaEnvironment.Season.SPRING, VerandaEnvironment.Weather.RAIN, 15.0f);
            });
            Thread.sleep(450);
            ins.runOnMainSync(() -> {
                try { snap(act.getWindow().getDecorView(), shots, "after_06_rain_veranda.png"); }
                catch (Exception e) { throw new RuntimeException(e); }
            });

            VerandaEnvironment.Season[] seasons = VerandaEnvironment.Season.values();
            String[] seasonFiles = {"after_07_season_spring.png", "after_07_season_summer.png",
                    "after_07_season_autumn.png", "after_07_season_winter.png"};
            for (int i = 0; i < seasons.length; i++) {
                final int idx = i;
                ins.runOnMainSync(() -> {
                    TimeTheme.setPreviewOverride(idx == 2 ? TimeTheme.Slot.EVENING : TimeTheme.Slot.DAY_SKY);
                    act.currentVeranda().sky.setPreviewOverride(idx == 2 ? 17.2 : 13.0, false,
                            seasons[idx], VerandaEnvironment.Weather.BREEZY, 12.0f + idx * 3f);
                    act.currentVeranda().refreshTheme();
                });
                Thread.sleep(350);
                ins.runOnMainSync(() -> {
                    try { snap(act.getWindow().getDecorView(), shots, seasonFiles[idx]); }
                    catch (Exception e) { throw new RuntimeException(e); }
                });
            }

            // Video 1 frames: environment progression (Morning -> Day -> Evening -> Night -> Rain)
            double[] v1Hours = {6.5, 8.0, 11.0, 13.5, 16.5, 18.0, 20.5, 22.5, 14.0, 14.0};
            VerandaEnvironment.Weather[] v1Weathers = {
                    VerandaEnvironment.Weather.CLEAR, VerandaEnvironment.Weather.BREEZY,
                    VerandaEnvironment.Weather.BREEZY, VerandaEnvironment.Weather.CLOUDY,
                    VerandaEnvironment.Weather.BREEZY, VerandaEnvironment.Weather.CLEAR,
                    VerandaEnvironment.Weather.CLEAR, VerandaEnvironment.Weather.CLEAR,
                    VerandaEnvironment.Weather.RAIN, VerandaEnvironment.Weather.AFTER_RAIN
            };
            TimeTheme.Slot[] v1Slots = {
                    TimeTheme.Slot.MORNING, TimeTheme.Slot.MORNING,
                    TimeTheme.Slot.DAY_SKY, TimeTheme.Slot.DAY_SAKURA,
                    TimeTheme.Slot.EVENING, TimeTheme.Slot.EVENING,
                    TimeTheme.Slot.NIGHT, TimeTheme.Slot.NIGHT,
                    TimeTheme.Slot.DAY_SKY, TimeTheme.Slot.DAY_SKY
            };
            for (int f = 0; f < v1Hours.length; f++) {
                final int idx = f;
                ins.runOnMainSync(() -> {
                    TimeTheme.setPreviewOverride(v1Slots[idx]);
                    act.home();
                    act.currentVeranda().sky.setPreviewOverride(v1Hours[idx],
                            v1Weathers[idx] == VerandaEnvironment.Weather.RAIN,
                            VerandaEnvironment.Season.SPRING, v1Weathers[idx], 8.0f + idx * 2.5f);
                });
                Thread.sleep(300);
                ins.runOnMainSync(() -> {
                    try { snap(act.getWindow().getDecorView(), video1, String.format("frame_%02d.png", idx)); }
                    catch (Exception e) { throw new RuntimeException(e); }
                });
            }

            // ---- PART 3: Emotion-specific speech bubbles + expand + Composer ----
            ins.runOnMainSync(() -> {
                TimeTheme.setPreviewOverride(TimeTheme.Slot.DAY_SAKURA);
                act.home();
                act.currentVeranda().sky.setPreviewOverride(13.0, false,
                        VerandaEnvironment.Season.SPRING, VerandaEnvironment.Weather.BREEZY, 10.0f);
            });
            Thread.sleep(450);

            SpeechBubbleStyle.Emotion[] bEmotions = {
                    SpeechBubbleStyle.Emotion.JOY,
                    SpeechBubbleStyle.Emotion.SURPRISE,
                    SpeechBubbleStyle.Emotion.TSUKKOMI,
                    SpeechBubbleStyle.Emotion.INSIGHT,
                    SpeechBubbleStyle.Emotion.SAD,
                    SpeechBubbleStyle.Emotion.URGENT
            };
            String[] bLines = {
                    "やったあ！今のコンボ、すごく綺麗でしたわ！",
                    "えっ！？今の伏線、そこだったんですの！？",
                    "ちょっと待って、今の完全に罠でしたわよ〜！",
                    "おお、今の展開は驚きましたね！さっきの伏線がここで繋がるなんて思いませんでした。次の場面も一緒に見守りましょう。あ、もし気になることがあったら遠慮なく話しかけてくださいね。",
                    "切ない場面ですね……少し静かに見守りましょうか。",
                    "画面の観察を一時停止しました。再開はいつでも設定から選べます。"
            };
            String[] bFiles = {
                    "after_09_bubble_joy.png",
                    "after_09_bubble_surprise.png",
                    "after_09_bubble_tsukkomi.png",
                    "after_09_bubble_insight_collapsed.png",
                    "after_09_bubble_sad.png",
                    "after_09_bubble_urgent.png"
            };
            for (int i = 0; i < bEmotions.length; i++) {
                final int idx = i;
                ins.runOnMainSync(() -> {
                    Veranda v = act.currentVeranda();
                    v.showPreviewBubble(bLines[idx], bEmotions[idx]);
                });
                Thread.sleep(320);
                ins.runOnMainSync(() -> {
                    try {
                        snap(act.getWindow().getDecorView(), shots, bFiles[idx]);
                        snap(act.getWindow().getDecorView(), video3, String.format("frame_%02d.png", idx));
                    } catch (Exception e) { throw new RuntimeException(e); }
                });
                if (bEmotions[idx] == SpeechBubbleStyle.Emotion.INSIGHT) {
                    ins.runOnMainSync(() -> act.currentVeranda().bubble.setExpanded(true));
                    Thread.sleep(250);
                    ins.runOnMainSync(() -> {
                        try {
                            snap(act.getWindow().getDecorView(), shots, "after_09_bubble_insight_expanded.png");
                            snap(act.getWindow().getDecorView(), video3, "frame_06_expanded.png");
                        } catch (Exception e) { throw new RuntimeException(e); }
                    });
                }
            }

            // Composer open on Veranda (tap-to-chat)
            ins.runOnMainSync(() -> {
                Veranda v = act.currentVeranda();
                v.compose();
            });
            Thread.sleep(380);
            ins.runOnMainSync(() -> {
                try { snap(act.getWindow().getDecorView(), shots, "after_10_veranda_composer.png"); }
                catch (Exception e) { throw new RuntimeException(e); }
            });
            ins.runOnMainSync(() -> act.currentVeranda().back());
            Thread.sleep(200);

            // ---- PART 4: Night Dark Theme across all 4 other tabs + Day Sky Settings ----
            TimeTheme.setPreviewOverride(TimeTheme.Slot.NIGHT);
            String[] tabs = {"思い出", "人物", "API", "設定"};
            String[] nightFiles = {
                    "after_05c_night_memories.png",
                    "after_05e_night_profile.png",
                    "after_05d_night_api.png",
                    "after_05b_night_settings.png"
            };
            for (int i = 0; i < tabs.length; i++) {
                final String lbl = tabs[i];
                final String fn = nightFiles[i];
                ins.runOnMainSync(() -> {
                    Button b = findButton(act.getWindow().getDecorView(), lbl);
                    assertNotNull("Tab missing: " + lbl, b);
                    b.performClick();
                });
                Thread.sleep(i == 2 ? 800 : 380);
                ins.runOnMainSync(() -> {
                    try { snap(act.getWindow().getDecorView(), shots, fn); }
                    catch (Exception e) { throw new RuntimeException(e); }
                });
            }

            // Day Sky Settings comparison
            ins.runOnMainSync(() -> {
                TimeTheme.setPreviewOverride(TimeTheme.Slot.DAY_SKY);
                act.settings();
            });
            Thread.sleep(380);
            ins.runOnMainSync(() -> {
                try { snap(act.getWindow().getDecorView(), shots, "after_02b_day_sky_settings.png"); }
                catch (Exception e) { throw new RuntimeException(e); }
            });

            // Save metrics
            File mf = new File(shots, "after_metrics.txt");
            try (var w = new OutputStreamWriter(new FileOutputStream(mf), StandardCharsets.UTF_8)) {
                w.write(metrics.toString());
            }
        } finally {
            TimeTheme.setPreviewOverride(null);
            ins.runOnMainSync(act::finish);
        }
    }
}

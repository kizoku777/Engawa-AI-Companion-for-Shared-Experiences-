package dev.muse.plus;

import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.view.View;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;
import dev.engawa.character.NonverbalHumorContract;
import dev.engawa.character.PortableCharacterPack;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStreamWriter;
import java.nio.charset.StandardCharsets;
import org.junit.Test;
import org.junit.runner.RunWith;
import static org.junit.Assert.*;

/**
 * Phase 7 real-render Android 15 verification across all 10 UX evaluation scenarios,
 * including live Stage 4 Portable Mesh Rig rendering and live character swap to original CC0 Hikari.
 */
@RunWith(AndroidJUnit4.class)
public final class CharacterExperienceTenScenariosDeviceTest {

    private static File outDir() {
        var ctx = InstrumentationRegistry.getInstrumentation().getTargetContext();
        File dir = new File(ctx.getExternalFilesDir(null), "ux_scenarios10");
        if (!dir.exists()) dir.mkdirs();
        return dir;
    }

    private static void snap(View view, String name) throws Exception {
        int w = view.getWidth();
        int h = view.getHeight();
        assertTrue("Non-zero viewport required for " + name, w > 0 && h > 0);
        Bitmap bmp = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888);
        Canvas canvas = new Canvas(bmp);
        view.draw(canvas);
        try (FileOutputStream fos = new FileOutputStream(new File(outDir(), name))) {
            bmp.compress(Bitmap.CompressFormat.PNG, 90, fos);
        }
        bmp.recycle();
    }

    @Test public void verifyAllTenScenariosAndPortableCharacterSwapOnAndroid15() throws Exception {
        var ins = InstrumentationRegistry.getInstrumentation();
        var ctx = ins.getTargetContext();
        Store store = Store.get(ctx);
        StringBuilder metrics = new StringBuilder();

        // Scenario 1: First-launch 6-step onboarding (Step 1 + Step 3 live preview + Step 5 privacy)
        store.prefs.edit().clear().putString("mode", "mock").commit();
        TimeTheme.setPreviewOverride(TimeTheme.Slot.MORNING);
        MainActivity act = (MainActivity) ins.startActivitySync(
                new Intent(ctx, MainActivity.class)
                        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                        .putExtra("forceOnboarding", true));
        try {
            Thread.sleep(1400);
            ins.runOnMainSync(() -> {
                try { snap(act.getWindow().getDecorView(), "sc01a_onboarding_welcome.png"); }
                catch (Exception e) { throw new RuntimeException(e); }
            });
            ins.runOnMainSync(() -> act.currentOnboarding().goToStep(OnboardingState.STEP_HOW_TO_SPEND));
            Thread.sleep(300);
            ins.runOnMainSync(() -> {
                try { snap(act.getWindow().getDecorView(), "sc01b_onboarding_preview.png"); }
                catch (Exception e) { throw new RuntimeException(e); }
            });
            ins.runOnMainSync(() -> act.currentOnboarding().goToStep(OnboardingState.STEP_OBSERVE_PREP));
            Thread.sleep(300);
            ins.runOnMainSync(() -> {
                try { snap(act.getWindow().getDecorView(), "sc01c_onboarding_privacy.png"); }
                catch (Exception e) { throw new RuntimeException(e); }
            });

            // Finish onboarding safely (observe OFF) -> Veranda
            ins.runOnMainSync(() -> {
                OnboardingState.saveObserveConsent(store.prefs, false, false, false, false);
                OnboardingState.complete(store.prefs);
                act.home();
            });
            Thread.sleep(1400);

            // Scenario 2: Morning Veranda (若葉と生成り)
            ins.runOnMainSync(() -> {
                TimeTheme.setPreviewOverride(TimeTheme.Slot.MORNING);
                Veranda v = act.currentVeranda();
                v.sky.setPreviewOverride(7.5, false, VerandaEnvironment.Season.SPRING, VerandaEnvironment.Weather.BREEZY, 10f);
                v.refreshTheme();
            });
            Thread.sleep(400);
            ins.runOnMainSync(() -> {
                try { snap(act.getWindow().getDecorView(), "sc02_morning_veranda.png"); }
                catch (Exception e) { throw new RuntimeException(e); }
            });

            // Scenario 3: Game loss -> comeback win
            ins.runOnMainSync(() -> {
                TimeTheme.setPreviewOverride(TimeTheme.Slot.DAY_SKY);
                Veranda v = act.currentVeranda();
                v.sky.setPreviewOverride(13.0, false, VerandaEnvironment.Season.SUMMER, VerandaEnvironment.Weather.CLEAR, 14f);
                v.refreshTheme();
                v.showPreviewBubble("うっ、惜しかった……！ でも次はきっと勝てますわ！", SpeechBubbleStyle.Emotion.SAD);
            });
            Thread.sleep(320);
            ins.runOnMainSync(() -> {
                try { snap(act.getWindow().getDecorView(), "sc03a_game_loss.png"); }
                catch (Exception e) { throw new RuntimeException(e); }
            });
            ins.runOnMainSync(() -> {
                Veranda v = act.currentVeranda();
                v.showPreviewBubble("やりましたわ！！ 見事な逆転勝利ですわね！", SpeechBubbleStyle.Emotion.JOY);
            });
            Thread.sleep(320);
            ins.runOnMainSync(() -> {
                try { snap(act.getWindow().getDecorView(), "sc03b_game_comeback_win.png"); }
                catch (Exception e) { throw new RuntimeException(e); }
            });

            // Scenario 4: Anime tense scene (insight + expandable long bubble)
            ins.runOnMainSync(() -> {
                TimeTheme.setPreviewOverride(TimeTheme.Slot.EVENING);
                Veranda v = act.currentVeranda();
                v.sky.setPreviewOverride(17.5, false, VerandaEnvironment.Season.AUTUMN, VerandaEnvironment.Weather.BREEZY, 18f);
                v.refreshTheme();
                v.showPreviewBubble("ちょっと待ってください……！ 第1話のあの台詞と今の場面、完全に繋がっていますわ。次の展開から目が離せませんね。",
                        SpeechBubbleStyle.Emotion.INSIGHT);
            });
            Thread.sleep(320);
            ins.runOnMainSync(() -> {
                try { snap(act.getWindow().getDecorView(), "sc04_anime_tense_insight.png"); }
                catch (Exception e) { throw new RuntimeException(e); }
            });

            // Scenario 5: Quiet reading company
            ins.runOnMainSync(() -> {
                TimeTheme.setPreviewOverride(TimeTheme.Slot.DAY_SAKURA);
                Veranda v = act.currentVeranda();
                v.sky.setPreviewOverride(14.5, true, VerandaEnvironment.Season.SPRING, VerandaEnvironment.Weather.RAIN, 20f);
                v.refreshTheme();
                v.hideBubble();
            });
            Thread.sleep(350);
            ins.runOnMainSync(() -> {
                try { snap(act.getWindow().getDecorView(), "sc05_reading_rain_quiet.png"); }
                catch (Exception e) { throw new RuntimeException(e); }
            });

            // Scenario 6: Study encouragement
            ins.runOnMainSync(() -> {
                TimeTheme.setPreviewOverride(TimeTheme.Slot.DAY_SKY);
                Veranda v = act.currentVeranda();
                v.sky.setPreviewOverride(11.0, false, VerandaEnvironment.Season.WINTER, VerandaEnvironment.Weather.CLEAR, 22f);
                v.refreshTheme();
                v.showPreviewBubble("よく集中して頑張っていますわね。きりのいい所で少しお茶にしましょうか。",
                        SpeechBubbleStyle.Emotion.RECALL);
            });
            Thread.sleep(320);
            ins.runOnMainSync(() -> {
                try { snap(act.getWindow().getDecorView(), "sc06_study_encouragement.png"); }
                catch (Exception e) { throw new RuntimeException(e); }
            });

            // Scenario 7: Non-verbal humor & silent tsukkomi (Stage 4 Portable Mesh Rig on Itako!)
            ins.runOnMainSync(() -> {
                Veranda v = act.currentVeranda();
                v.mountPortableHost(PortableCharacterPack.builtinItakoPack(), null);
                var plan = NonverbalHumorContract.planFromStage12(
                        new NonverbalHumorContract.Stage12HumorSignal("silent", "tsukkomi", 2, "silent_beat", ""),
                        false, false);
                v.portableHost().applyHumorPlan(plan, android.os.SystemClock.elapsedRealtime());
                for (int k = 0; k < 15; k++) v.portableHost().step(1.0 / 30.0);
                v.showPreviewBubble("……いや、今の完全にフラグでしたわよね？", SpeechBubbleStyle.Emotion.TSUKKOMI);
            });
            Thread.sleep(380);
            ins.runOnMainSync(() -> {
                try {
                    snap(act.getWindow().getDecorView(), "sc07_humor_stage4_mesh_itako.png");
                    // Benchmark real Android 15 Canvas.drawBitmapMesh for Stage 4 Portable Mesh Rig (60 frames)
                    PortableCharacterHost host = act.currentVeranda().portableHost();
                    assertNotNull(host);
                    Bitmap bm = Bitmap.createBitmap(512, 512, Bitmap.Config.ARGB_8888);
                    Canvas bc = new Canvas(bm);
                    host.setBounds(0, 0, 512, 512);
                    long[] nanos = new long[60];
                    for (int k = 0; k < 60; k++) {
                        long t0 = System.nanoTime();
                        host.step(1.0 / 60.0);
                        host.draw(bc);
                        nanos[k] = System.nanoTime() - t0;
                    }
                    bm.recycle();
                    java.util.Arrays.sort(nanos);
                    double sum = 0;
                    for (long n : nanos) sum += n / 1_000_000.0;
                    metrics.append("stage4_mesh_itako_mean_ms=").append(String.format("%.3f", sum / 60.0)).append("\n");
                    metrics.append("stage4_mesh_itako_p95_ms=").append(String.format("%.3f", nanos[56] / 1_000_000.0)).append("\n");
                    metrics.append("stage4_mesh_itako_bitmap_kb=").append(host.estimatedBitmapBytes() / 1024L).append("\n");
                } catch (Exception e) { throw new RuntimeException(e); }
            });

            // Scenario 8: Night rest / sleep (月夜と藤色)
            ins.runOnMainSync(() -> {
                TimeTheme.setPreviewOverride(TimeTheme.Slot.NIGHT);
                Veranda v = act.currentVeranda();
                v.rollbackToLegacyArt();
                v.sky.setPreviewOverride(22.5, false, VerandaEnvironment.Season.WINTER, VerandaEnvironment.Weather.CLEAR, 26f);
                v.refreshTheme();
                v.showPreviewBubble("今日も一日おつかれさまでした。そろそろゆっくり休みましょうね。",
                        SpeechBubbleStyle.Emotion.NORMAL);
            });
            Thread.sleep(380);
            ins.runOnMainSync(() -> {
                try { snap(act.getWindow().getDecorView(), "sc08_night_rest.png"); }
                catch (Exception e) { throw new RuntimeException(e); }
            });

            // Scenario 9: Live Portable Character Pack Swap -> Original CC0 Sample "Hikari" (640x800, ear-free!)
            String hikariJson;
            try (InputStream in = ctx.getAssets().open("sample_packs/hikari_minimal/manifest.json")) {
                hikariJson = new String(in.readAllBytes(), StandardCharsets.UTF_8);
            }
            // Rewrite relative paths to assets/sample_packs/hikari_minimal/...
            String assetPrefixed = hikariJson
                    .replace("\"idle.png\"", "\"sample_packs/hikari_minimal/idle.png\"")
                    .replace("\"happy.png\"", "\"sample_packs/hikari_minimal/happy.png\"")
                    .replace("\"surprise.png\"", "\"sample_packs/hikari_minimal/surprise.png\"")
                    .replace("\"sad.png\"", "\"sample_packs/hikari_minimal/sad.png\"")
                    .replace("\"blink.png\"", "\"sample_packs/hikari_minimal/blink.png\"");
            PortableCharacterPack hikariPack = PortableCharacterPack.fromManifestJson(assetPrefixed, "assets://sample_packs/hikari_minimal");
            ins.runOnMainSync(() -> {
                TimeTheme.setPreviewOverride(TimeTheme.Slot.MORNING);
                Veranda v = act.currentVeranda();
                v.sky.setPreviewOverride(8.5, false, VerandaEnvironment.Season.SPRING, VerandaEnvironment.Weather.BREEZY, 12f);
                v.refreshTheme();
                v.mountPortableHost(hikariPack, null);
                v.portableHost().applyEmbodiedAction("extra/victory_comeback", 0.9, android.os.SystemClock.elapsedRealtime());
                for (int k = 0; k < 12; k++) v.portableHost().step(1.0 / 30.0);
                v.showPreviewBubble("こんにちは！ 交換検証用のオリジナルキャラクター「ひかり」です（640×800・狐耳なし・CC0）。",
                        SpeechBubbleStyle.Emotion.JOY);
            });
            Thread.sleep(400);
            ins.runOnMainSync(() -> {
                try {
                    snap(act.getWindow().getDecorView(), "sc09_portable_swap_hikari.png");
                    PortableCharacterHost host = act.currentVeranda().portableHost();
                    assertEquals("hikari_minimal_cc0", host.activePack().packId);
                    metrics.append("hikari_swap_bitmap_kb=").append(host.estimatedBitmapBytes() / 1024L).append("\n");
                } catch (Exception e) { throw new RuntimeException(e); }
            });

            // Scenario 10: Emergency Stop / Interrupt / Resume (rollback cleanly to legacy Itako + clear bubble!)
            ins.runOnMainSync(() -> {
                Veranda v = act.currentVeranda();
                v.onEmergencyStop();
                v.rollbackToLegacyArt();
                v.showPreviewBubble("観察を一時停止しました。再開はいつでも選べます。", SpeechBubbleStyle.Emotion.URGENT);
            });
            Thread.sleep(350);
            ins.runOnMainSync(() -> {
                try {
                    snap(act.getWindow().getDecorView(), "sc10_stop_interrupt_resume.png");
                    var pm = new android.os.Debug.MemoryInfo();
                    android.os.Debug.getMemoryInfo(pm);
                    metrics.append("scenarios10_pss_kb=").append(pm.getTotalPss()).append("\n");
                } catch (Exception e) { throw new RuntimeException(e); }
            });

            try (var w = new OutputStreamWriter(new FileOutputStream(new File(outDir(), "scenarios10_metrics.txt")), StandardCharsets.UTF_8)) {
                w.write(metrics.toString());
            }
        } finally {
            TimeTheme.setPreviewOverride(null);
            ins.runOnMainSync(act::finish);
        }
    }
}

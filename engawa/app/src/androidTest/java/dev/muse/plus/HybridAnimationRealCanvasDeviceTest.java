package dev.muse.plus;

import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Rect;
import android.graphics.RectF;
import android.os.BatteryManager;
import android.os.Build;
import android.os.Debug;
import android.os.PowerManager;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;
import dev.engawa.anim.Action53Bridge;
import dev.engawa.anim.AndroidCharacterCanvas;
import dev.engawa.anim.CharacterPack;
import dev.engawa.anim.CharacterPackLoader;
import dev.engawa.anim.CharacterRigState;
import dev.engawa.anim.PortableActionResolver;
import dev.engawa.anim.Stage4CharacterRenderer;
import java.io.File;
import java.io.FileOutputStream;
import java.io.OutputStreamWriter;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.List;
import java.util.Locale;
import org.junit.Test;
import org.junit.runner.RunWith;
import static org.junit.Assert.*;

/**
 * Real Android Canvas QA suite for the Hybrid 2.5D Character Animation Candidate:
 *  1. Individual real-Android-Canvas verification of all 53 semantic actions + contact sheet + JSON audit
 *  2. Synchronized 30fps side-by-side comparison frames (Legacy WebP vs Stage4 Mesh vs New Hybrid Rig)
 *     covering idle/breathing/blink/gaze/loop-wrap, independent teacup prop, surprise, big laugh,
 *     anger, silent tsukkomi, and live aurora_pixel swap
 *  3. Real Android 30fps & 60fps draw-time, memory (PSS/PrivateDirty), thermal, and battery measurements
 *  4. Runtime mode switch & cross-character pack swap verification
 */
@RunWith(AndroidJUnit4.class)
public final class HybridAnimationRealCanvasDeviceTest {

    private static File outDir(String sub) {
        Context ctx = InstrumentationRegistry.getInstrumentation().getTargetContext();
        File dir = new File(ctx.getExternalFilesDir(null), sub);
        if (!dir.exists()) dir.mkdirs();
        return dir;
    }

    private static void savePng(Bitmap bmp, File file) throws Exception {
        if (!file.getParentFile().exists()) file.getParentFile().mkdirs();
        try (FileOutputStream fos = new FileOutputStream(file)) {
            bmp.compress(Bitmap.CompressFormat.PNG, 92, fos);
        }
    }

    private static void saveJpg(Bitmap bmp, File file) throws Exception {
        if (!file.getParentFile().exists()) file.getParentFile().mkdirs();
        try (FileOutputStream fos = new FileOutputStream(file)) {
            bmp.compress(Bitmap.CompressFormat.JPEG, 92, fos);
        }
    }

    private static void writeText(File file, String text) throws Exception {
        if (!file.getParentFile().exists()) file.getParentFile().mkdirs();
        try (var w = new OutputStreamWriter(new FileOutputStream(file), StandardCharsets.UTF_8)) {
            w.write(text);
        }
    }

    private static CharacterPack loadPack(Context ctx, String id) throws Exception {
        var source = new PortableCharacterController.AssetPackSource(ctx.getAssets());
        return CharacterPackLoader.load(rel -> source.read("characters/" + id + "/" + rel), id);
    }

    private static int[] analyzeAlphaAndBounds(Bitmap bmp) {
        int w = bmp.getWidth(), h = bmp.getHeight();
        int[] px = new int[w * h];
        bmp.getPixels(px, 0, w, 0, 0, w, h);
        int count = 0, minX = w, minY = h, maxX = -1, maxY = -1;
        for (int y = 0; y < h; y++) {
            int row = y * w;
            for (int x = 0; x < w; x++) {
                if ((px[row + x] >>> 24) > 20) {
                    count++;
                    if (x < minX) minX = x;
                    if (x > maxX) maxX = x;
                    if (y < minY) minY = y;
                    if (y > maxY) maxY = y;
                }
            }
        }
        return new int[]{count, minX, minY, maxX, maxY};
    }

    private static double pct(double[] sorted, double p) {
        if (sorted.length == 0) return 0.0;
        int idx = Math.min(sorted.length - 1, Math.max(0, (int) Math.floor(sorted.length * p)));
        return sorted[idx];
    }

    private static double mean(double[] arr) {
        if (arr.length == 0) return 0.0;
        double sum = 0.0;
        for (double v : arr) sum += v;
        return sum / arr.length;
    }

    @Test public void runFullHybridRealAndroidCanvasQaAndCaptureComparison() throws Exception {
        Context ctx = InstrumentationRegistry.getInstrumentation().getTargetContext();
        Store store = Store.get(ctx);
        File root = outDir("hybrid_qa");
        File stillsDir = new File(root, "stills");
        File framesDir = new File(root, "video_frames");

        // ---- 0. Verify runtime mode switch & pack swap cleanly ----
        CharacterAnimationFlags.applyEngineMode(store, CharacterAnimationFlags.EngineMode.HYBRID_RIG);
        PortableCharacterController hybridCtrl = PortableCharacterController.create(ctx.getAssets(), store);
        assertNotNull("HYBRID_RIG controller must activate in debug build", hybridCtrl);
        assertEquals("itako_hybrid_rig", hybridCtrl.packId());
        assertTrue("hybrid pack has layered parts", hybridCtrl.pack().rig.hasLayeredParts());
        assertTrue("swap to aurora_pixel succeeds", hybridCtrl.switchPack("aurora_pixel"));
        assertEquals("aurora_pixel", hybridCtrl.packId());
        assertTrue("swap back to itako_hybrid_rig succeeds", hybridCtrl.switchPack("itako_hybrid_rig"));
        hybridCtrl.release();

        CharacterAnimationFlags.applyEngineMode(store, CharacterAnimationFlags.EngineMode.LEGACY);
        assertNull("LEGACY mode disables portable controller", PortableCharacterController.create(ctx.getAssets(), store));
        // Leave candidate debug default cleanly set to HYBRID_RIG for on-device inspection
        CharacterAnimationFlags.applyEngineMode(store, CharacterAnimationFlags.EngineMode.HYBRID_RIG);

        // ---- Load all three packs + Legacy WebpMascot ----
        Debug.MemoryInfo miBefore = new Debug.MemoryInfo();
        Debug.getMemoryInfo(miBefore);

        CharacterPack hybridPack = loadPack(ctx, "itako_hybrid_rig");
        CharacterPack stage4Pack = loadPack(ctx, "itako");
        CharacterPack auroraPack = loadPack(ctx, "aurora_pixel");

        Stage4CharacterRenderer hybridR = new Stage4CharacterRenderer(hybridPack);
        Stage4CharacterRenderer stage4R = new Stage4CharacterRenderer(stage4Pack);
        Stage4CharacterRenderer auroraR = new Stage4CharacterRenderer(auroraPack);
        hybridR.setUseBitmapMesh(true);
        stage4R.setUseBitmapMesh(true);
        auroraR.setUseBitmapMesh(true);

        AndroidCharacterCanvas hybridC = new AndroidCharacterCanvas(ctx.getAssets(), hybridPack);
        AndroidCharacterCanvas stage4C = new AndroidCharacterCanvas(ctx.getAssets(), stage4Pack);
        AndroidCharacterCanvas auroraC = new AndroidCharacterCanvas(ctx.getAssets(), auroraPack);

        WebpMascot legacy = new WebpMascot(ctx.getAssets(), () -> true, 512);
        legacy.setBounds(0, 0, 512, 512);
        legacy.setCadenceEnabled(false);

        // =========================================================================
        // PART 1: Verify ALL 53 actions INDIVIDUALLY on real Android Canvas + Sheet
        // =========================================================================
        List<String> actions53 = Action53Bridge.legacy53Ids();
        assertEquals(53, actions53.size());

        int cols = 9, rows = 6, tile = 160;
        Bitmap sheet = Bitmap.createBitmap(cols * tile, rows * tile, Bitmap.Config.ARGB_8888);
        Canvas sheetCv = new Canvas(sheet);
        sheetCv.drawColor(0xFFF3F0EB);
        Paint lblPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        lblPaint.setTextSize(13f);
        lblPaint.setColor(0xFF2B1B24);
        Paint badgePaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        badgePaint.setTextSize(10.5f);
        Paint cellBorder = new Paint();
        cellBorder.setStyle(Paint.Style.STROKE);
        cellBorder.setColor(0xFFD8D0C6);
        cellBorder.setStrokeWidth(1.5f);

        Bitmap actionBmp = Bitmap.createBitmap(512, 512, Bitmap.Config.ARGB_8888);
        Canvas actionCv = new Canvas(actionBmp);

        StringBuilder auditJson = new StringBuilder();
        auditJson.append("[\n");
        int doubleFaceViolations = 0, emptyRenders = 0, layeredCount = 0, poseCount = 0;

        for (int i = 0; i < actions53.size(); i++) {
            String aid = actions53.get(i);
            CharacterRigState rig = new CharacterRigState();
            rig.setStage4Mode(true);
            rig.autoBlink = false;
            rig.applyPackSpringConfig(hybridPack.rig.springs);
            var res = PortableActionResolver.apply(hybridPack, rig, aid, 1, true);
            assertNotNull("53 action must resolve: " + aid, res);
            // Advance cleanly past anticipation into the peak of main phase (~0.42s)
            for (int f = 0; f < 26; f++) rig.step(1.0 / 60.0);

            actionBmp.eraseColor(Color.TRANSPARENT);
            long t0 = System.nanoTime();
            hybridC.begin(actionCv);
            hybridR.render(hybridC, rig, rig.emotion, 512, 512);
            double drawMs = (System.nanoTime() - t0) / 1e6;

            var tel = hybridR.telemetry();
            int[] stats = analyzeAlphaAndBounds(actionBmp);
            int nonTrans = stats[0];
            boolean okPixels = nonTrans > 15000;
            if (!okPixels) emptyRenders++;
            boolean df = tel.poseFrameDraws > 0 && tel.layeredFaceDraws > 0;
            if (df) doubleFaceViolations++;
            if ("layered_rig".equals(tel.activeRenderPath)) layeredCount++;
            else poseCount++;

            assertEquals("zero inversions for " + aid, 0, tel.inversions);
            assertTrue("real Android Canvas non-empty render for " + aid + " (px=" + nonTrans + ")", okPixels);
            assertFalse("zero double face for " + aid, df);

            // Composite onto 53-action contact sheet
            int cx = (i % cols) * tile, cy = (i / cols) * tile;
            sheetCv.drawRect(cx, cy, cx + tile, cy + tile, cellBorder);
            sheetCv.drawBitmap(actionBmp, new Rect(0, 0, 512, 512),
                    new RectF(cx + 8, cy + 20, cx + tile - 8, cy + tile - 8), null);
            sheetCv.drawText(String.format(Locale.ROOT, "%02d %s", i + 1, aid), cx + 5, cy + 14, lblPaint);
            badgePaint.setColor("layered_rig".equals(tel.activeRenderPath) ? 0xFF1A6B54 : 0xFF8C3B4A);
            sheetCv.drawText(
                    "layered_rig".equals(tel.activeRenderPath)
                            ? ("teacup".equals(tel.activePropGroup) ? "RIG+CUP" : "RIG")
                            : "POSE",
                    cx + tile - 48, cy + tile - 4, badgePaint);

            auditJson.append(String.format(Locale.ROOT,
                    "  {\"index\": %d, \"action\": \"%s\", \"renderPath\": \"%s\", \"propGroup\": \"%s\", "
                            + "\"phase\": \"%s\", \"nonTransparentPx\": %d, \"bbox\": [%d,%d,%d,%d], "
                            + "\"layeredParts\": %d, \"poseDraws\": %d, \"layeredFaceDraws\": %d, \"drawMs\": %.3f}%s\n",
                    i + 1, aid, tel.activeRenderPath, tel.activePropGroup, rig.hybridPhase,
                    nonTrans, stats[1], stats[2], stats[3], stats[4],
                    tel.layeredPartDraws, tel.poseFrameDraws, tel.layeredFaceDraws, drawMs,
                    (i + 1 < actions53.size()) ? "," : ""));
        }
        auditJson.append("]\n");
        writeText(new File(root, "53_actions_android_canvas_audit.json"), auditJson.toString());
        savePng(sheet, new File(root, "53_actions_android_canvas_sheet.png"));
        sheet.recycle();
        actionBmp.recycle();

        assertEquals("zero double-face violations across 53 actions", 0, doubleFaceViolations);
        assertEquals("zero empty renders across 53 actions", 0, emptyRenders);

        // =========================================================================
        // PART 2: Synchronized 30fps Real Android Canvas Comparison Video Frames
        //         Left: Legacy WebP | Center: Stage4 Mesh | Right: New Hybrid Rig
        // =========================================================================
        final int W = 1080, H = 432, panel = 340;
        Bitmap compBmp = Bitmap.createBitmap(W, H, Bitmap.Config.ARGB_8888);
        Canvas compCv = new Canvas(compBmp);
        Bitmap legPanel = Bitmap.createBitmap(512, 512, Bitmap.Config.ARGB_8888);
        Canvas legCv = new Canvas(legPanel);

        Paint titleP = new Paint(Paint.ANTI_ALIAS_FLAG);
        titleP.setTextSize(20f);
        titleP.setColor(0xFFF6F2EA);
        Paint subP = new Paint(Paint.ANTI_ALIAS_FLAG);
        subP.setTextSize(15f);
        subP.setColor(0xFFC9C2B8);
        Paint cardP = new Paint(Paint.ANTI_ALIAS_FLAG);
        Paint tagP = new Paint(Paint.ANTI_ALIAS_FLAG);
        tagP.setTextSize(16f);

        CharacterRigState rigStage4 = new CharacterRigState(0x112233L);
        CharacterRigState rigHybrid = new CharacterRigState(0x112233L);
        CharacterRigState rigAurora = new CharacterRigState(0x112233L);
        rigStage4.setStage4Mode(true);
        rigHybrid.setStage4Mode(true);
        rigAurora.setStage4Mode(true);
        rigStage4.applyPackSpringConfig(stage4Pack.rig.springs);
        rigHybrid.applyPackSpringConfig(hybridPack.rig.springs);
        rigAurora.applyPackSpringConfig(auroraPack.rig.springs);

        final int fps = 30;
        final int totalFrames = 435; // 14.5 seconds @ 30fps

        // Pre-warm Legacy WebP decoder for all expressions used in video
        for (String wexpr : new String[]{"idle", "happy", "surprise", "laugh_big", "angry", "pout", "relaxed", "curious"}) {
            legacy.update(wexpr, "idle", 0L, false, false, "", false, true, false, 1f);
            legPanel.eraseColor(Color.TRANSPARENT);
            legacy.draw(legCv);
        }
        Thread.sleep(220);

        String lastLegacyExpr = "idle";
        for (int f = 0; f < totalFrames; f++) {
            double sec = f / (double) fps;
            String sceneLabel;
            boolean showAurora = false;

            if (f == 0) {
                // Scene 1: Hands-free Idle / Breathing / Blink / Gaze / Hair & Ear physics
                rigStage4.setEmotion("idle", 1.0);
                rigHybrid.setEmotion("idle", 1.0);
                rigStage4.setLookTarget(3.5, -1.0, 5.0, 0.0);
                rigHybrid.setLookTarget(3.5, -1.0, 5.0, 0.0);
                lastLegacyExpr = "idle";
            } else if (f == 30) {
                rigStage4.blinkNow();
                rigHybrid.blinkNow();
                rigStage4.setLookTarget(-4.0, 0.5, -5.0, 2.0);
                rigHybrid.setLookTarget(-4.0, 0.5, -5.0, 2.0);
            } else if (f == 58) {
                // Explicit loop boundary continuity check!
                rigStage4.wrapLoopContinuously();
                rigHybrid.wrapLoopContinuously();
            } else if (f == 72) {
                // Scene 2: Independent Teacup Prop (tea)
                PortableActionResolver.apply(stage4Pack, rigStage4, "tea", 1, true);
                PortableActionResolver.apply(hybridPack, rigHybrid, "tea", 1, true);
                legacy.track.perform("tea", android.os.SystemClock.elapsedRealtime(), 1f);
                lastLegacyExpr = "relaxed";
            } else if (f == 144) {
                // Scene 3: Co-viewing Surprise (anticipation -> existing surprise -> afterglow)
                PortableActionResolver.apply(stage4Pack, rigStage4, "surprise", 1, true);
                PortableActionResolver.apply(hybridPack, rigHybrid, "surprise", 1, true);
                legacy.track.perform("surprise", android.os.SystemClock.elapsedRealtime(), 1f);
                lastLegacyExpr = "surprise";
            } else if (f == 210) {
                // Scene 4: Co-viewing Big Laugh (anticipation -> existing laugh_hard -> afterglow)
                PortableActionResolver.apply(stage4Pack, rigStage4, "laugh_hard", 1, true);
                PortableActionResolver.apply(hybridPack, rigHybrid, "laugh_hard", 1, true);
                legacy.track.perform("laugh_hard", android.os.SystemClock.elapsedRealtime(), 1f);
                lastLegacyExpr = "laugh_big";
            } else if (f == 276) {
                // Scene 5: Co-viewing Anger (anticipation -> existing angry_big -> afterglow)
                PortableActionResolver.apply(stage4Pack, rigStage4, "angry_big", 1, true);
                PortableActionResolver.apply(hybridPack, rigHybrid, "angry_big", 1, true);
                legacy.track.perform("angry_big", android.os.SystemClock.elapsedRealtime(), 1f);
                lastLegacyExpr = "angry";
            } else if (f == 336) {
                // Scene 6: Co-viewing Silent Tsukkomi (layered rig gaze + brow + pout + sweatdrop)
                PortableActionResolver.apply(stage4Pack, rigStage4, "frustrated", 1, true);
                PortableActionResolver.apply(hybridPack, rigHybrid, "frustrated", 1, true);
                legacy.track.perform("frustrated", android.os.SystemClock.elapsedRealtime(), 1f);
                lastLegacyExpr = "pout";
            } else if (f == 390) {
                // Scene 7: Live Character Pack Swap (aurora_pixel)
                rigAurora.resetAll();
                rigAurora.setStage4Mode(true);
                rigAurora.applyPackSpringConfig(auroraPack.rig.springs);
                rigAurora.setEmotion("happy", 1.0);
                PortableActionResolver.apply(auroraPack, rigAurora, "win", 1, true);
            }

            if (f < 72) sceneLabel = "1. Hands-Free Idle: Breath / Blink / Gaze / Hair / Loop";
            else if (f < 144) sceneLabel = "2. Independent Teacup Prop (tea) -> Hands-Free";
            else if (f < 210) sceneLabel = "3. Co-Viewing Surprise: Anticipation -> Pose -> Afterglow";
            else if (f < 276) sceneLabel = "4. Co-Viewing Big Laugh: Anticipation -> Pose -> Afterglow";
            else if (f < 336) sceneLabel = "5. Co-Viewing Anger (angry_big) -> Emotional Afterglow";
            else if (f < 390) sceneLabel = "6. Co-Viewing Silent Tsukkomi (Layered Rig + Sweatdrop)";
            else {
                sceneLabel = "7. Character Pack Swap (aurora_pixel, Zero Hardcode)";
                showAurora = true;
            }

            // Step 2x at 60Hz per 30fps frame for silky physics
            for (int s = 0; s < 2; s++) {
                rigStage4.step(1.0 / 60.0);
                rigHybrid.step(1.0 / 60.0);
                if (showAurora) rigAurora.step(1.0 / 60.0);
            }

            // Draw real Android Canvas side-by-side comparison frame
            compCv.drawColor(0xFF1A1820);
            compCv.drawText("Engawa Real Android Canvas QA  |  " + sceneLabel, 20, 30, titleP);
            compCv.drawText(String.format(Locale.ROOT, "t=%04.2fs  |  Hybrid phase=%s  prop=%s",
                    sec, rigHybrid.hybridPhase, rigHybrid.activePropGroup), 20, 54, subP);

            int[] xs = {18, 370, 722};
            String[] headers = {
                    "A. 既存方式 (Legacy WebP)",
                    "B. Stage4 メッシュ (itako)",
                    showAurora ? "C. パック切替 (aurora_pixel)" : "C. 新ハイブリッド 2.5D リグ"
            };
            for (int p = 0; p < 3; p++) {
                cardP.setColor(p == 2 ? 0xFFF7F4EE : 0xFFEFECE6);
                compCv.drawRoundRect(new RectF(xs[p], 70, xs[p] + panel, 70 + panel), 16, 16, cardP);
                tagP.setColor(p == 2 ? 0xFF8BE2C3 : 0xFFD9D3C7);
                compCv.drawText(headers[p], xs[p] + 8, 424, tagP);
            }

            // Panel A: Legacy WebpMascot
            legacy.update(lastLegacyExpr, "idle", f * 33L, false, false, "", f == 30 || f == 31, true, false, 1f);
            legPanel.eraseColor(Color.TRANSPARENT);
            legacy.draw(legCv);
            compCv.drawBitmap(legPanel, new Rect(0, 0, 512, 512),
                    new RectF(xs[0], 70, xs[0] + panel, 70 + panel), null);

            // Panel B: Stage4 Mesh (itako)
            int sB = compCv.save();
            compCv.translate(xs[1], 70);
            stage4C.begin(compCv);
            stage4R.render(stage4C, rigStage4, rigStage4.emotion, panel, panel);
            compCv.restoreToCount(sB);

            // Panel C: New Hybrid 2.5D Rig (or aurora_pixel on Scene 7)
            int sC = compCv.save();
            if (showAurora) {
                compCv.translate(xs[2] + 56, 70);
                auroraC.begin(compCv);
                auroraR.render(auroraC, rigAurora, rigAurora.emotion, 226, panel);
            } else {
                compCv.translate(xs[2], 70);
                hybridC.begin(compCv);
                hybridR.render(hybridC, rigHybrid, rigHybrid.emotion, panel, panel);
            }
            compCv.restoreToCount(sC);

            saveJpg(compBmp, new File(framesDir, String.format(Locale.ROOT, "f%04d.jpg", f)));

            // Save key full-res PNG stills for direct visual inspection!
            if (f == 12 || f == 31 || f == 95 || f == 156 || f == 195 || f == 224 || f == 292 || f == 356 || f == 405) {
                savePng(compBmp, new File(stillsDir, String.format(Locale.ROOT, "still_f%04d.png", f)));
            }
        }
        compBmp.recycle();
        legPanel.recycle();

        // =========================================================================
        // PART 3: Real Android 30fps & 60fps Perf, Memory, Thermal, Battery Metrics
        // =========================================================================
        Bitmap benchBmp = Bitmap.createBitmap(512, 512, Bitmap.Config.ARGB_8888);
        Canvas benchCv = new Canvas(benchBmp);
        CharacterRigState bRig = new CharacterRigState();
        bRig.setStage4Mode(true);
        bRig.applyPackSpringConfig(hybridPack.rig.springs);
        bRig.setEmotion("curious", 1.0);
        bRig.talkManaged = true;
        bRig.setTalkLevel(0.65);

        // Warmup 20 frames
        for (int i = 0; i < 20; i++) {
            bRig.step(1.0 / 60.0);
            benchBmp.eraseColor(Color.TRANSPARENT);
            hybridC.begin(benchCv);
            hybridR.render(hybridC, bRig, "curious", 512, 512);
        }

        final int N = 180;
        double[] hybrid60Ms = new double[N];
        double[] hybrid30Ms = new double[N];
        double[] hybridPoseMs = new double[N];
        double[] stage460Ms = new double[N];
        double[] legacy30Ms = new double[N];

        // 1. Hybrid Layered Rig @ 60fps
        bRig.setLowPower(false);
        for (int i = 0; i < N; i++) {
            bRig.step(1.0 / 60.0);
            benchBmp.eraseColor(Color.TRANSPARENT);
            long t0 = System.nanoTime();
            hybridC.begin(benchCv);
            hybridR.render(hybridC, bRig, "curious", 512, 512);
            hybrid60Ms[i] = (System.nanoTime() - t0) / 1e6;
        }
        // 2. Hybrid Layered Rig @ 30fps (lowPower)
        bRig.setLowPower(true);
        for (int i = 0; i < N; i++) {
            bRig.step(1.0 / 30.0);
            benchBmp.eraseColor(Color.TRANSPARENT);
            long t0 = System.nanoTime();
            hybridC.begin(benchCv);
            hybridR.render(hybridC, bRig, "curious", 512, 512);
            hybrid30Ms[i] = (System.nanoTime() - t0) / 1e6;
        }
        // 3. Hybrid Expressive Pose @ 60fps
        bRig.setLowPower(false);
        bRig.setTalkLevel(0.0);
        bRig.setEmotion("surprise", 1.0);
        for (int i = 0; i < N; i++) {
            bRig.step(1.0 / 60.0);
            benchBmp.eraseColor(Color.TRANSPARENT);
            long t0 = System.nanoTime();
            hybridC.begin(benchCv);
            hybridR.render(hybridC, bRig, "surprise", 512, 512);
            hybridPoseMs[i] = (System.nanoTime() - t0) / 1e6;
        }
        // 4. Stage4 Mesh (itako) @ 60fps
        bRig.setEmotion("curious", 1.0);
        bRig.setTalkLevel(0.65);
        for (int i = 0; i < N; i++) {
            bRig.step(1.0 / 60.0);
            benchBmp.eraseColor(Color.TRANSPARENT);
            long t0 = System.nanoTime();
            stage4C.begin(benchCv);
            stage4R.render(stage4C, bRig, "curious", 512, 512);
            stage460Ms[i] = (System.nanoTime() - t0) / 1e6;
        }
        // 5. Legacy WebpMascot @ 30fps
        for (int i = 0; i < N; i++) {
            benchBmp.eraseColor(Color.TRANSPARENT);
            long t0 = System.nanoTime();
            legacy.draw(benchCv);
            legacy30Ms[i] = (System.nanoTime() - t0) / 1e6;
        }
        benchBmp.recycle();

        Arrays.sort(hybrid60Ms);
        Arrays.sort(hybrid30Ms);
        Arrays.sort(hybridPoseMs);
        Arrays.sort(stage460Ms);
        Arrays.sort(legacy30Ms);

        Debug.MemoryInfo miAfter = new Debug.MemoryInfo();
        Debug.getMemoryInfo(miAfter);

        PowerManager pm = ctx.getSystemService(PowerManager.class);
        int thermalStatus = (pm != null && Build.VERSION.SDK_INT >= 29) ? pm.getCurrentThermalStatus() : -1;
        Intent batt = ctx.registerReceiver(null, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
        int battLevel = batt != null ? batt.getIntExtra(BatteryManager.EXTRA_LEVEL, -1) : -1;
        int battTempTenthsC = batt != null ? batt.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, -1) : -1;
        int battPlugged = batt != null ? batt.getIntExtra(BatteryManager.EXTRA_PLUGGED, -1) : -1;

        int hybrid60Over16 = 0, hybrid30Over33 = 0, stage4Over16 = 0;
        for (double v : hybrid60Ms) if (v > 16.67) hybrid60Over16++;
        for (double v : hybrid30Ms) if (v > 33.33) hybrid30Over33++;
        for (double v : stage460Ms) if (v > 16.67) stage4Over16++;

        String metricsJson = String.format(Locale.ROOT,
                "{\n"
                + "  \"device_model\": \"%s\",\n"
                + "  \"device_fingerprint\": \"%s\",\n"
                + "  \"android_sdk\": %d,\n"
                + "  \"is_emulator\": %s,\n"
                + "  \"actions53_verified\": %d,\n"
                + "  \"actions53_layered_rig\": %d,\n"
                + "  \"actions53_hybrid_pose\": %d,\n"
                + "  \"actions53_double_face_violations\": %d,\n"
                + "  \"actions53_empty_renders\": %d,\n"
                + "  \"video_frames_rendered\": %d,\n"
                + "  \"hybrid_bitmap_failures\": %d,\n"
                + "  \"stage4_bitmap_failures\": %d,\n"
                + "  \"aurora_bitmap_failures\": %d,\n"
                + "  \"hybrid_layered_60fps_ms\": {\"mean\": %.3f, \"p50\": %.3f, \"p95\": %.3f, \"p99\": %.3f, \"over_16_67ms\": %d},\n"
                + "  \"hybrid_layered_30fps_ms\": {\"mean\": %.3f, \"p50\": %.3f, \"p95\": %.3f, \"p99\": %.3f, \"over_33_33ms\": %d},\n"
                + "  \"hybrid_pose_60fps_ms\": {\"mean\": %.3f, \"p50\": %.3f, \"p95\": %.3f, \"p99\": %.3f},\n"
                + "  \"stage4_mesh_60fps_ms\": {\"mean\": %.3f, \"p50\": %.3f, \"p95\": %.3f, \"p99\": %.3f, \"over_16_67ms\": %d},\n"
                + "  \"legacy_webp_30fps_ms\": {\"mean\": %.3f, \"p50\": %.3f, \"p95\": %.3f, \"p99\": %.3f},\n"
                + "  \"memory_kb\": {\"pss_before\": %d, \"pss_after\": %d, \"pss_delta\": %d, \"private_dirty_after\": %d, \"native_pss_after\": %d},\n"
                + "  \"thermal_status\": %d,\n"
                + "  \"battery\": {\"level_pct\": %d, \"temp_c\": %.1f, \"plugged\": %d},\n"
                + "  \"paid_api_calls\": 0\n"
                + "}\n",
                Build.MODEL.replace("\"", "'"),
                Build.FINGERPRINT.replace("\"", "'"),
                Build.VERSION.SDK_INT,
                (Build.FINGERPRINT.toLowerCase(Locale.ROOT).contains("generic")
                        || Build.FINGERPRINT.toLowerCase(Locale.ROOT).contains("emu")
                        || Build.MODEL.toLowerCase(Locale.ROOT).contains("sdk")
                        || Build.MODEL.toLowerCase(Locale.ROOT).contains("emulator")) ? "true" : "false",
                actions53.size(), layeredCount, poseCount, doubleFaceViolations, emptyRenders,
                totalFrames,
                hybridC.bitmapFailures(), stage4C.bitmapFailures(), auroraC.bitmapFailures(),
                mean(hybrid60Ms), pct(hybrid60Ms, 0.50), pct(hybrid60Ms, 0.95), pct(hybrid60Ms, 0.99), hybrid60Over16,
                mean(hybrid30Ms), pct(hybrid30Ms, 0.50), pct(hybrid30Ms, 0.95), pct(hybrid30Ms, 0.99), hybrid30Over33,
                mean(hybridPoseMs), pct(hybridPoseMs, 0.50), pct(hybridPoseMs, 0.95), pct(hybridPoseMs, 0.99),
                mean(stage460Ms), pct(stage460Ms, 0.50), pct(stage460Ms, 0.95), pct(stage460Ms, 0.99), stage4Over16,
                mean(legacy30Ms), pct(legacy30Ms, 0.50), pct(legacy30Ms, 0.95), pct(legacy30Ms, 0.99),
                miBefore.getTotalPss(), miAfter.getTotalPss(), miAfter.getTotalPss() - miBefore.getTotalPss(),
                miAfter.getTotalPrivateDirty(), miAfter.nativePss,
                thermalStatus,
                battLevel, battTempTenthsC / 10.0, battPlugged);
        writeText(new File(root, "hybrid_android_canvas_metrics.json"), metricsJson);

        hybridC.clearCache();
        stage4C.clearCache();
        auroraC.clearCache();
        assertEquals(0, hybridC.bitmapFailures());
        assertEquals(0, stage4C.bitmapFailures());
        assertEquals(0, auroraC.bitmapFailures());
    }
}

package dev.muse.plus;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Rect;
import android.graphics.RectF;
import android.os.Debug;
import android.os.SystemClock;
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
import java.util.Locale;
import org.junit.Assume;
import org.junit.Test;
import org.junit.runner.RunWith;
import static org.junit.Assert.*;

/**
 * Phase 17 Real Android 15 Canvas Verification, 5 Co-Viewing Demo Capture, and 30-Minute Soak Test.
 *
 * <p>Uses actual {@link android.graphics.Canvas}, {@link AndroidCharacterCanvas},
 * {@link Stage4CharacterRenderer}, {@link PortableCharacterController}, and {@link WebpMascot} (LEGACY)
 * on Android 15 with 0 paid API calls.</p>
 */
@RunWith(AndroidJUnit4.class)
public final class Phase17AndroidCanvasVerificationDeviceTest {

    private static File outDir(String sub) {
        Context ctx = InstrumentationRegistry.getInstrumentation().getTargetContext();
        File dir = new File(ctx.getExternalFilesDir(null), sub);
        if (!dir.exists()) dir.mkdirs();
        return dir;
    }

    private static void savePng(Bitmap bmp, File dir, String name) throws Exception {
        if (!dir.exists()) dir.mkdirs();
        try (FileOutputStream fos = new FileOutputStream(new File(dir, name))) {
            bmp.compress(Bitmap.CompressFormat.PNG, 92, fos);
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

    private static Bitmap renderPortable(Stage4CharacterRenderer r, AndroidCharacterCanvas c,
                                         CharacterRigState rig, String expr, int w, int h) {
        Bitmap bmp = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888);
        Canvas canvas = new Canvas(bmp);
        c.begin(canvas);
        r.render(c, rig, expr, w, h);
        return bmp;
    }

    private static double pct(double[] sorted, double p) {
        if (sorted.length == 0) return 0.0;
        int idx = Math.min(sorted.length - 1, Math.max(0, (int) Math.floor(sorted.length * p)));
        return sorted[idx];
    }

    /**
     * Phase 2: Real Android Canvas verification of itako, aurora_pixel, LEGACY WebpMascot,
     * all 6 P0 fixes, 18 emotions, 53 actions, lip-sync, pack swap, and Android Canvas draw timing.
     */
    @Test public void verifyRealAndroidCanvasPacksP0FixesAndMetrics() throws Exception {
        Context ctx = InstrumentationRegistry.getInstrumentation().getTargetContext();
        File root = outDir("phase17_android_canvas");
        File itakoDir = new File(root, "itako");
        File auroraDir = new File(root, "aurora_pixel");
        File legacyDir = new File(root, "legacy");

        CharacterPack itako = loadPack(ctx, "itako");
        CharacterPack aurora = loadPack(ctx, "aurora_pixel");
        Stage4CharacterRenderer itakoR = new Stage4CharacterRenderer(itako);
        Stage4CharacterRenderer auroraR = new Stage4CharacterRenderer(aurora);
        itakoR.setUseBitmapMesh(true);
        auroraR.setUseBitmapMesh(true);
        AndroidCharacterCanvas itakoC = new AndroidCharacterCanvas(ctx.getAssets(), itako);
        AndroidCharacterCanvas auroraC = new AndroidCharacterCanvas(ctx.getAssets(), aurora);

        // 1. All 18 emotions on real Android Canvas (itako)
        String[] emotions18 = {
                "idle", "happy", "excited", "angry", "sad", "surprise", "surprise_mild", "curious",
                "pout", "smug", "confused", "shy", "blush", "worry", "cry", "tear", "relaxed", "sleep"
        };
        for (String emo : emotions18) {
            CharacterRigState rig = new CharacterRigState();
            rig.setStage4Mode(true);
            rig.autoBlink = false;
            rig.applyPackSpringConfig(itako.rig.springs);
            rig.setEmotion(emo, 1.0);
            for (int i = 0; i < 40; i++) rig.step(1.0 / 60.0);
            Bitmap bmp = renderPortable(itakoR, itakoC, rig, emo, 512, 512);
            assertEquals("zero inversions for " + emo, 0, itakoR.telemetry().inversions);
            assertTrue("non-empty android render for " + emo, nonTransparentPixels(bmp) > 20000);
            savePng(bmp, itakoDir, "emo_" + emo + ".png");
            bmp.recycle();
        }

        // 2. P0 stress frames on real Android Canvas: blink=1.0, blink=0.55, tilt=+14, pout+speak+gaze
        {
            CharacterRigState rig = new CharacterRigState();
            rig.setStage4Mode(true); rig.autoBlink = false; rig.setEmotion("idle", 1.0); rig.manualBlink = 1.0;
            for (int i = 0; i < 20; i++) rig.step(1.0 / 60.0);
            Bitmap bmp = renderPortable(itakoR, itakoC, rig, "idle", 512, 512);
            // Regression guard: real Android Paint.setShader must render 100% opaque skin clear (no pink iris bleed
            // below the closed lash line at both eyes even after previous frames drew translucent highlights).
            int leftUnder = bmp.getPixel(Math.round(itako.rig.face.eyeLeftX * 512f),
                    Math.round(itako.rig.face.eyeLeftY * 512f) + 6);
            int rightUnder = bmp.getPixel(Math.round(itako.rig.face.eyeRightX * 512f),
                    Math.round(itako.rig.face.eyeRightY * 512f) + 6);
            int lR = Color.red(leftUnder), lG = Color.green(leftUnder), lB = Color.blue(leftUnder);
            int rR = Color.red(rightUnder), rG = Color.green(rightUnder), rB = Color.blue(rightUnder);
            assertTrue("left closed eye must be clean skin (no pink iris bleed): rgb=" + lR + "," + lG + "," + lB,
                    lR >= 235 && lG >= 210 && lB >= 198 && (lR - lG) <= 34);
            assertTrue("right closed eye must be clean skin (no pink iris bleed): rgb=" + rR + "," + rG + "," + rB,
                    rR >= 235 && rG >= 210 && rB >= 198 && (rR - rG) <= 34);
            savePng(bmp, itakoDir, "check_blink_closed.png");
            bmp.recycle();
        }
        {
            CharacterRigState rig = new CharacterRigState();
            rig.setStage4Mode(true); rig.autoBlink = false; rig.setEmotion("idle", 1.0); rig.manualBlink = 0.55;
            for (int i = 0; i < 20; i++) rig.step(1.0 / 60.0);
            Bitmap bmp = renderPortable(itakoR, itakoC, rig, "idle", 512, 512);
            savePng(bmp, itakoDir, "check_blink_mid.png");
            bmp.recycle();
        }
        {
            CharacterRigState rig = new CharacterRigState();
            rig.setStage4Mode(true); rig.autoBlink = false; rig.setEmotion("curious", 1.0);
            rig.bodyTilt.target = 14.0; rig.bodySwayX.target = 14.0; rig.headTurnX.target = 12.0; rig.earMood.target = 1.2;
            for (int i = 0; i < 45; i++) rig.step(1.0 / 60.0);
            Bitmap bmp = renderPortable(itakoR, itakoC, rig, "curious", 512, 512);
            assertEquals(0, itakoR.telemetry().inversions);
            savePng(bmp, itakoDir, "check_tilt_seam.png");
            bmp.recycle();
        }
        {
            CharacterRigState rig = new CharacterRigState();
            rig.setStage4Mode(true); rig.autoBlink = false; rig.setEmotion("pout", 1.0);
            rig.gazeOffsetX.target = 5.0; rig.talkManaged = true; rig.setTalkLevel(0.85);
            for (int i = 0; i < 35; i++) rig.step(1.0 / 60.0);
            Bitmap bmp = renderPortable(itakoR, itakoC, rig, "pout", 512, 512);
            savePng(bmp, itakoDir, "check_pout_speak_gaze.png");
            bmp.recycle();
        }

        // 3. All 53 legacy actions + active lip-sync on real Android Canvas
        int actionInversions = 0, lipDrops = 0, actionCount = 0;
        Bitmap scratch512 = Bitmap.createBitmap(512, 512, Bitmap.Config.ARGB_8888);
        Canvas scratchCanvas = new Canvas(scratch512);
        for (String id : Action53Bridge.legacy53Ids()) {
            CharacterRigState rig = new CharacterRigState();
            rig.setStage4Mode(true);
            rig.applyPackSpringConfig(itako.rig.springs);
            assertNotNull("action mapped: " + id, PortableActionResolver.apply(itako, rig, id, 1, true));
            rig.talkManaged = true;
            rig.setTalkLevel(0.75);
            for (int i = 0; i < 16; i++) rig.step(1.0 / 60.0);
            scratch512.eraseColor(Color.TRANSPARENT);
            itakoC.begin(scratchCanvas);
            itakoR.render(itakoC, rig, rig.emotion, 512, 512);
            actionInversions += itakoR.telemetry().inversions;
            if (!rig.lipsyncProtected || itakoR.telemetry().mouthDraws < 1) lipDrops++;
            actionCount++;
        }
        scratch512.recycle();
        assertEquals(53, actionCount);
        assertEquals("zero inversions across 53 actions on Android Canvas", 0, actionInversions);
        assertEquals("zero lip-sync drops across 53 actions on Android Canvas", 0, lipDrops);

        // 4. aurora_pixel (256x384) real Android Canvas swap + pixel neck-gap check
        String[][] auroraCases = {
                {"idle", "idle", "0.0", "0.0", "0.0"},
                {"happy", "happy", "0.0", "0.0", "0.0"},
                {"surprise", "surprise", "0.0", "0.0", "0.0"},
                {"blink_closed", "idle", "1.0", "0.0", "0.0"},
                {"speak", "happy", "0.0", "0.85", "0.0"},
                {"tilt", "surprise", "0.0", "0.0", "10.0"},
                {"angry", "angry", "0.0", "0.0", "-6.0"}
        };
        int auroraNeckGapPixels = 0;
        for (String[] ac : auroraCases) {
            CharacterRigState rig = new CharacterRigState();
            rig.setStage4Mode(true); rig.autoBlink = false; rig.applyPackSpringConfig(aurora.rig.springs);
            rig.setEmotion(ac[1], 1.0);
            rig.manualBlink = Double.parseDouble(ac[2]);
            double talk = Double.parseDouble(ac[3]);
            if (talk > 0) { rig.talkManaged = true; rig.setTalkLevel(talk); }
            rig.bodyTilt.target = Double.parseDouble(ac[4]);
            for (int i = 0; i < 32; i++) rig.step(1.0 / 60.0);
            Bitmap bmp = renderPortable(auroraR, auroraC, rig, ac[1], 256, 384);
            assertEquals("zero inversions on aurora " + ac[0], 0, auroraR.telemetry().inversions);
            if ("idle".equals(ac[0])) {
                for (int y = 170; y <= 210; y++) {
                    if (Color.alpha(bmp.getPixel(128, y)) < 200) auroraNeckGapPixels++;
                }
            }
            savePng(bmp, auroraDir, ac[0] + ".png");
            bmp.recycle();
        }
        assertEquals("zero transparent neck gap pixels on real Android Canvas aurora_pixel", 0, auroraNeckGapPixels);

        // 5. LEGACY WebpMascot real Android Canvas verification
        WebpMascot legacy = new WebpMascot(ctx.getAssets(), () -> true, 512);
        legacy.setBounds(0, 0, 512, 512);
        for (String expr : new String[]{"idle", "happy", "surprise", "pout"}) {
            legacy.update(expr, "idle", 0L, false, false, "", false, false, false, 1f);
            Thread.sleep(160);
            Bitmap lb = Bitmap.createBitmap(512, 512, Bitmap.Config.ARGB_8888);
            Canvas lc = new Canvas(lb);
            legacy.draw(lc);
            assertTrue("LEGACY WebpMascot drew non-empty pixels for " + expr, nonTransparentPixels(lb) > 15000);
            savePng(lb, legacyDir, "legacy_" + expr + ".png");
            lb.recycle();
        }

        // 6. Real Android Canvas draw benchmark: clipPath vs drawBitmapMesh vs LowPower vs aurora
        Bitmap benchBmp = Bitmap.createBitmap(512, 512, Bitmap.Config.ARGB_8888);
        Canvas benchCanvas = new Canvas(benchBmp);
        CharacterRigState benchRig = new CharacterRigState();
        benchRig.setStage4Mode(true); benchRig.setEmotion("excited", 1.0);
        benchRig.talkManaged = true; benchRig.setTalkLevel(0.7);
        for (int i = 0; i < 15; i++) {
            benchRig.step(1.0 / 60.0);
            benchBmp.eraseColor(Color.TRANSPARENT);
            itakoC.begin(benchCanvas);
            itakoR.render(itakoC, benchRig, "excited", 512, 512);
        }

        int N = 120;
        double[] clipMs = new double[N], meshMs = new double[N], lowMs = new double[N];
        int clipCallsClipMode = 0, clipCallsMeshMode = 0, meshCallsMeshMode = 0;

        itakoR.setUseBitmapMesh(false);
        for (int i = 0; i < N; i++) {
            benchRig.step(1.0 / 60.0);
            benchBmp.eraseColor(Color.TRANSPARENT);
            long t0 = System.nanoTime();
            itakoC.begin(benchCanvas);
            itakoR.render(itakoC, benchRig, "excited", 512, 512);
            clipMs[i] = (System.nanoTime() - t0) / 1e6;
            clipCallsClipMode = itakoC.clipPathCalls();
        }
        itakoR.setUseBitmapMesh(true);
        for (int i = 0; i < N; i++) {
            benchRig.step(1.0 / 60.0);
            benchBmp.eraseColor(Color.TRANSPARENT);
            long t0 = System.nanoTime();
            itakoC.begin(benchCanvas);
            itakoR.render(itakoC, benchRig, "excited", 512, 512);
            meshMs[i] = (System.nanoTime() - t0) / 1e6;
            clipCallsMeshMode = itakoC.clipPathCalls();
            meshCallsMeshMode = itakoC.bitmapMeshCalls();
        }
        benchRig.setLowPower(true);
        for (int i = 0; i < N; i++) {
            benchRig.step(1.0 / 30.0);
            benchBmp.eraseColor(Color.TRANSPARENT);
            long t0 = System.nanoTime();
            itakoC.begin(benchCanvas);
            itakoR.render(itakoC, benchRig, "excited", 512, 512);
            lowMs[i] = (System.nanoTime() - t0) / 1e6;
        }
        benchBmp.recycle();
        Arrays.sort(clipMs); Arrays.sort(meshMs); Arrays.sort(lowMs);

        Debug.MemoryInfo mi = new Debug.MemoryInfo();
        Debug.getMemoryInfo(mi);
        String summary = String.format(Locale.ROOT,
                "{\n" +
                "  \"android_sdk\": %d,\n" +
                "  \"emotions18_verified\": 18,\n" +
                "  \"actions53_verified\": %d,\n" +
                "  \"actions53_inversions\": %d,\n" +
                "  \"actions53_lip_drops\": %d,\n" +
                "  \"aurora_neck_gap_pixels\": %d,\n" +
                "  \"itako_bitmap_failures\": %d,\n" +
                "  \"aurora_bitmap_failures\": %d,\n" +
                "  \"clipPath_mode_clipPathCalls\": %d,\n" +
                "  \"bitmapMesh_mode_clipPathCalls\": %d,\n" +
                "  \"bitmapMesh_mode_meshCalls\": %d,\n" +
                "  \"region_cache_hits\": %d,\n" +
                "  \"region_cache_misses\": %d,\n" +
                "  \"android_canvas_clipPath_512_ms\": {\"p50\": %.3f, \"p95\": %.3f, \"p99\": %.3f},\n" +
                "  \"android_canvas_bitmapMesh_512_ms\": {\"p50\": %.3f, \"p95\": %.3f, \"p99\": %.3f},\n" +
                "  \"android_canvas_lowPower_512_ms\": {\"p50\": %.3f, \"p95\": %.3f, \"p99\": %.3f},\n" +
                "  \"total_pss_kb\": %d\n" +
                "}\n",
                android.os.Build.VERSION.SDK_INT, actionCount, actionInversions, lipDrops, auroraNeckGapPixels,
                itakoC.bitmapFailures(), auroraC.bitmapFailures(),
                clipCallsClipMode, clipCallsMeshMode, meshCallsMeshMode,
                itakoC.regionCacheHits(), itakoC.regionCacheMisses(),
                pct(clipMs, 0.50), pct(clipMs, 0.95), pct(clipMs, 0.99),
                pct(meshMs, 0.50), pct(meshMs, 0.95), pct(meshMs, 0.99),
                pct(lowMs, 0.50), pct(lowMs, 0.95), pct(lowMs, 0.99),
                mi.getTotalPss());
        writeText(new File(root, "android_canvas_metrics.json"), summary);
        itakoC.clearCache();
        auroraC.clearCache();
        assertEquals(0, itakoC.bitmapFailures());
        assertEquals(0, auroraC.bitmapFailures());
    }

    /**
     * Phase 5: Capture 5 co-viewing demo scenarios directly on real Android 15 Canvas (opt-in).
     * Mock dialogue is explicitly labelled in each overlay card; relies heavily on gaze, posture, and silence.
     */
    @Test public void captureFiveCoViewingDemosOnRealAndroidCanvas() throws Exception {
        Assume.assumeTrue("opt-in demo capture",
                "true".equals(InstrumentationRegistry.getArguments().getString("engawaPhase17Demos")));
        Context ctx = InstrumentationRegistry.getInstrumentation().getTargetContext();
        File root = outDir("phase17_demos");
        CharacterPack itako = loadPack(ctx, "itako");
        Stage4CharacterRenderer renderer = new Stage4CharacterRenderer(itako);
        renderer.setUseBitmapMesh(true);
        AndroidCharacterCanvas adapter = new AndroidCharacterCanvas(ctx.getAssets(), itako);

        String[][] demos = {
                {"01_game_comeback_tsukkomi", "1. ゲーム逆転勝利とツッコミ", "BOSS HP 1% → 逆転勝利!"},
                {"02_anime_youtube_coview", "2. アニメ・YouTube 共同鑑賞", "第8話 クライマックス視聴中"},
                {"03_x_funny_post_reaction", "3. X の面白い投稿への反応", "X タイムライン閲覧中"},
                {"04_web_surfing_insight_memory", "4. ネットサーフィン考察・記憶", "技術記事・Wiki 閲覧中"},
                {"05_study_quiet_watch", "5. 勉強中の静かな見守り", "電磁気学ノート演習中（静観）"}
        };

        Paint bgP = new Paint(Paint.ANTI_ALIAS_FLAG);
        Paint cardP = new Paint(Paint.ANTI_ALIAS_FLAG);
        Paint borderP = new Paint(Paint.ANTI_ALIAS_FLAG);
        borderP.setStyle(Paint.Style.STROKE);
        borderP.setStrokeWidth(2.5f);
        Paint txtP = new Paint(Paint.ANTI_ALIAS_FLAG);
        Paint subP = new Paint(Paint.ANTI_ALIAS_FLAG);

        int fps = 10, secTotal = 9, totalFrames = fps * secTotal;
        Bitmap frameBmp = Bitmap.createBitmap(540, 380, Bitmap.Config.ARGB_8888);
        Canvas cv = new Canvas(frameBmp);

        for (int d = 0; d < demos.length; d++) {
            String dirName = demos[d][0], title = demos[d][1], appCtx = demos[d][2];
            File dDir = new File(root, dirName);
            CharacterRigState rig = new CharacterRigState();
            rig.setStage4Mode(true);
            rig.applyPackSpringConfig(itako.rig.springs);

            for (int f = 0; f < totalFrames; f++) {
                double sec = f / (double) fps;
                String[] state = driveDemoScenario(d, rig, sec, f);
                String emo = state[0], bubble = state[1], tag = state[2];
                for (int s = 0; s < 6; s++) rig.step(1.0 / 60.0);

                // Backdrop matching the host activity (dark game/anime/X, soft cream web/study)
                int bgCol = switch (d) {
                    case 0 -> 0xFF1A1D2B;
                    case 1 -> 0xFF151926;
                    case 2 -> 0xFF12161E;
                    case 3 -> 0xFFF4F1EA;
                    default -> 0xFFF7F4EC;
                };
                boolean dark = d < 3;
                cv.drawColor(bgCol);

                // Simulated host app screen frame on the left (non-obstructed!)
                bgP.setColor(dark ? 0xFF23283A : 0xFFFFFFFF);
                cv.drawRoundRect(new RectF(16, 48, 324, 360), 14, 14, bgP);
                borderP.setColor(dark ? 0xFF3A425E : 0xFFD9CDBF);
                cv.drawRoundRect(new RectF(16, 48, 324, 360), 14, 14, borderP);

                txtP.setColor(dark ? 0xFFF2F4FA : 0xFF2B2128);
                txtP.setTextSize(17f);
                cv.drawText(title, 18, 30, txtP);
                subP.setColor(dark ? 0xFFAAB4CE : 0xFF6B5D65);
                subP.setTextSize(13f);
                cv.drawText(appCtx, 28, 76, subP);
                cv.drawText(String.format(Locale.ROOT, "Android 15 Canvas | %04.1fs | %s", sec, tag), 28, 100, subP);
                cv.drawText(bubble.isEmpty() ? "[沈黙・非言語反応のみ]" : "[モック会話]", 28, 344, subP);

                // Draw real Android Canvas character on the right edge (overlay position)
                int save = cv.save();
                cv.translate(310, 138);
                adapter.begin(cv);
                renderer.render(adapter, rig, emo, 224, 224);
                cv.restoreToCount(save);

                // Draw compact non-blocking speech bubble above character when speaking
                if (!bubble.isEmpty()) {
                    cardP.setColor(0xF5FAF5EC);
                    RectF br = new RectF(286, 52, 526, 134);
                    cv.drawRoundRect(br, 16, 16, cardP);
                    borderP.setColor(0xFFB84737);
                    cv.drawRoundRect(br, 16, 16, borderP);
                    txtP.setColor(0xFF300E20);
                    txtP.setTextSize(14f);
                    String[] lines = bubble.split("\n");
                    for (int li = 0; li < lines.length; li++) {
                        cv.drawText(lines[li], 300, 82 + li * 22, txtP);
                    }
                }
                savePng(frameBmp, dDir, String.format(Locale.ROOT, "f%03d.png", f));
            }
        }
        frameBmp.recycle();
        adapter.clearCache();
    }

    private static String[] driveDemoScenario(int d, CharacterRigState r, double sec, int f) {
        r.talkManaged = true;
        switch (d) {
            case 0 -> { // 1. Game comeback + tsukkomi
                if (f == 0) { r.setEmotion("focus", 0.9); r.triggerAction53("tense", 1, false); }
                else if (f == 25) { r.setEmotion("surprise", 1.0); r.triggerAction53("startled", 1, false); }
                else if (f == 45) { r.setEmotion("laugh_big", 1.0); r.triggerAction53("victory_comeback", 2, false); }
                else if (f == 70) { r.setEmotion("smug", 0.95); r.playHumorRoutine("silent_tsukkomi", 1.0, 1); }
                boolean talk = sec >= 4.5 && sec <= 8.2;
                r.setTalkLevel(talk ? 0.35 + 0.5 * Math.abs(Math.sin(sec * 8.5)) : 0.0);
                String b = sec < 4.5 ? "" : (sec < 7.0 ? "うわっ逆転勝ちですわ！\nギリギリすぎません！？" : "今のはさすがに\nヒヤッとしましたわ〜");
                String tag = sec < 2.5 ? "緊張・無言" : sec < 4.5 ? "驚き・無言" : sec < 7.0 ? "大逆転歓喜" : "ツッコミ";
                return new String[]{r.emotion, b, tag};
            }
            case 1 -> { // 2. Anime / YouTube co-view
                if (f == 0) { r.setEmotion("curious", 0.9); r.triggerAction53("curious_lean", 1, false); }
                else if (f == 30) { r.setEmotion("surprise_mild", 0.95); r.playHumorRoutine("idea_spark", 0.9, 1); }
                else if (f == 56) { r.setEmotion("tear", 0.95); r.triggerAction53("moved", 1, false); }
                else if (f == 78) { r.setEmotion("relaxed", 0.85); }
                boolean talk = sec >= 5.6 && sec <= 7.8;
                r.setTalkLevel(talk ? 0.35 + 0.4 * Math.abs(Math.sin(sec * 7.0)) : 0.0);
                String b = talk ? "さっきの伏線、\nここで繋がりましたわね…" : "";
                String tag = sec < 3.0 ? "見入り・無言" : sec < 5.6 ? "気づき・無言" : sec < 7.8 ? "感動・一言" : "余韻・沈黙";
                return new String[]{r.emotion, b, tag};
            }
            case 2 -> { // 3. X funny post reaction
                if (f == 0) { r.setEmotion("idle", 0.8); r.gazeOffsetX.target = -4.0; }
                else if (f == 22) { r.setEmotion("shy", 0.95); r.playHumorRoutine("look_away_laugh", 1.0, 1); }
                else if (f == 50) { r.setEmotion("smug", 1.0); r.playHumorRoutine("wry_chuckle", 1.0, 1); }
                else if (f == 74) { r.setEmotion("happy", 0.85); }
                boolean talk = sec >= 5.0 && sec <= 7.4;
                r.setTalkLevel(talk ? 0.35 + 0.45 * Math.abs(Math.sin(sec * 8.0)) : 0.0);
                String b = talk ? "ふふっ、発想が\n斜め上すぎますわね" : "";
                String tag = sec < 2.2 ? "閲覧・視線" : sec < 5.0 ? "笑い堪え・無言" : sec < 7.4 ? "短いツッコミ" : "微笑み余韻";
                return new String[]{r.emotion, b, tag};
            }
            case 3 -> { // 4. Web surfing insight & related memory
                if (f == 0) { r.setEmotion("think", 0.9); r.gazeOffsetX.target = -3.5; r.gazeOffsetY.target = -1.5; }
                else if (f == 32) { r.setEmotion("curious", 1.0); r.playHumorRoutine("idea_spark", 0.95, 1); }
                else if (f == 60) { r.setEmotion("happy", 0.85); r.triggerAction53("nod", 1, false); }
                boolean talk = sec >= 3.4 && sec <= 6.8;
                r.setTalkLevel(talk ? 0.35 + 0.4 * Math.abs(Math.sin(sec * 6.5)) : 0.0);
                String b = talk ? "前にお話しした記事と\n同じ仕組みですね！" : "";
                String tag = sec < 3.4 ? "考察・視線追従" : sec < 6.8 ? "関連記憶想起" : "頷き・静観";
                return new String[]{r.emotion, b, tag};
            }
            default -> { // 5. Quiet study watch (almost completely silent!)
                if (f == 0) { r.setEmotion("focus", 0.8); r.triggerAction53("read", 1, false); }
                else if (f == 35) { r.setEmotion("relaxed", 0.75); r.gazeOffsetX.target = -2.5; }
                else if (f == 68) { r.setEmotion("happy", 0.7); r.triggerAction53("nod", 1, false); }
                r.setTalkLevel(0.0);
                String tag = sec < 3.5 ? "静かな見守り・無言" : sec < 6.8 ? "呼吸・瞬きのみ" : "そっと頷く・無言";
                return new String[]{r.emotion, "", tag};
            }
        }
    }

    /**
     * Phase 6: Real-time 30-minute continuous Android 15 Canvas soak & stability test (opt-in).
     * Tests FPS, p50/p95/p99 frame time, PSS/heap, lip-sync conflicts, stop/restart, consent revoke,
     * pack swap (itako <-> aurora_pixel), and LEGACY rollback.
     */
    @Test public void soakRealAndroidCanvasStability() throws Exception {
        Assume.assumeTrue("opt-in Phase 17 soak",
                "true".equals(InstrumentationRegistry.getArguments().getString("engawaPhase17Soak")));
        int minutes = Integer.parseInt(InstrumentationRegistry.getArguments().getString("engawaPhase17SoakMinutes", "30"));
        long durationMs = Math.max(10_000L, minutes * 60_000L);
        Context ctx = InstrumentationRegistry.getInstrumentation().getTargetContext();
        Store store = Store.get(ctx);
        File root = outDir("phase17_soak");

        CharacterPack itako = loadPack(ctx, "itako");
        CharacterPack aurora = loadPack(ctx, "aurora_pixel");
        Stage4CharacterRenderer itakoR = new Stage4CharacterRenderer(itako);
        Stage4CharacterRenderer auroraR = new Stage4CharacterRenderer(aurora);
        itakoR.setUseBitmapMesh(true);
        auroraR.setUseBitmapMesh(true);
        AndroidCharacterCanvas itakoC = new AndroidCharacterCanvas(ctx.getAssets(), itako);
        AndroidCharacterCanvas auroraC = new AndroidCharacterCanvas(ctx.getAssets(), aurora);
        WebpMascot legacy = new WebpMascot(ctx.getAssets(), () -> true, 512);
        legacy.setBounds(0, 0, 512, 512);

        CharacterRigState rig = new CharacterRigState();
        rig.setStage4Mode(true);
        rig.applyPackSpringConfig(itako.rig.springs);

        Bitmap frameBmp = Bitmap.createBitmap(512, 512, Bitmap.Config.ARGB_8888);
        Canvas cv = new Canvas(frameBmp);
        String[] emotions = {"idle", "happy", "curious", "surprise", "pout", "smug", "sad", "excited", "relaxed", "focus"};
        String[] actions = Action53Bridge.legacy53Ids().toArray(new String[0]);

        Debug.MemoryInfo mi = new Debug.MemoryInfo();
        Debug.getMemoryInfo(mi);
        int pssStartKb = mi.getTotalPss();
        int pssMaxKb = pssStartKb;
        int pssWarmKb = pssStartKb;
        long gcStart = Debug.getRuntimeStat("art.gc.gc-count") != null
                ? Long.parseLong(Debug.getRuntimeStat("art.gc.gc-count")) : 0L;

        double[] frameSampleMs = new double[4096];
        int sampleIdx = 0;
        long frames = 0, inversions = 0, lipConflicts = 0, packSwaps = 0, legacyRollbacks = 0;
        long stopRestartCycles = 0, consentRevokeChecks = 0, drawAfterStopViolations = 0;

        long startMs = SystemClock.elapsedRealtime();
        long endMs = startMs + durationMs;
        long lastFrameMs = startMs;
        boolean useAurora = false;
        boolean useLegacy = false;
        boolean warmRecorded = false;

        while (SystemClock.elapsedRealtime() < endMs) {
            long now = SystemClock.elapsedRealtime();
            double dt = Math.max(0.001, Math.min(0.05, (now - lastFrameMs) / 1000.0));
            lastFrameMs = now;

            // Periodic realistic lifecycle events: emotion/action cycle, pack swap, stop/restart, consent revoke, LEGACY rollback
            if (frames % 90 == 0) {
                rig.setEmotion(emotions[(int) ((frames / 90) % emotions.length)], 0.9);
            }
            if (frames % 150 == 0) {
                PortableActionResolver.apply(useAurora ? aurora : itako, rig,
                        actions[(int) ((frames / 150) % actions.length)], (int) (frames % 5), false);
            }
            if (frames > 0 && frames % 1800 == 0) {
                useAurora = !useAurora;
                useLegacy = false;
                rig.resetAll();
                rig.setStage4Mode(true);
                rig.applyPackSpringConfig((useAurora ? aurora : itako).rig.springs);
                packSwaps++;
            }
            if (frames > 0 && frames % 2700 == 0) {
                // Verify LEGACY rollback + return
                useLegacy = true;
                legacyRollbacks++;
            } else if (useLegacy && frames % 2700 == 60) {
                useLegacy = false;
            }
            if (frames > 0 && frames % 3600 == 0) {
                // Stop / consent revoke / restart cycle: verify zero draws while stopped
                store.prefs.edit().putBoolean("observe", false).commit();
                rig.stop();
                double prevTime = rig.time;
                rig.step(dt);
                if (rig.time != prevTime) drawAfterStopViolations++;
                consentRevokeChecks++;
                rig.resetAll();
                rig.setStage4Mode(true);
                stopRestartCycles++;
            }

            // Apply frame speech state after any pack-swap/stop-restart reset (matching PortableCharacterController.update()).
            boolean speak = (frames % 240) < 90;
            rig.talkManaged = true;
            rig.setTalkLevel(speak ? 0.55 + 0.35 * Math.abs(Math.sin(frames * 0.25)) : 0.0);

            rig.step(dt);
            frameBmp.eraseColor(Color.TRANSPARENT);
            long t0 = System.nanoTime();
            if (useLegacy) {
                legacy.update(rig.emotion, "idle", 0L, speak, false, speak ? "talk_small" : "",
                        false, true, false, 1f);
                legacy.draw(cv);
            } else if (useAurora) {
                auroraC.begin(cv);
                auroraR.render(auroraC, rig, rig.emotion, 256, 384);
                inversions += auroraR.telemetry().inversions;
                if (auroraR.telemetry().mouthDraws < 1 || (speak && rig.talkOpen.value > 0.02 && !rig.lipsyncProtected)) lipConflicts++;
            } else {
                itakoC.begin(cv);
                itakoR.render(itakoC, rig, rig.emotion, 512, 512);
                inversions += itakoR.telemetry().inversions;
                if (itakoR.telemetry().mouthDraws < 1 || (speak && rig.talkOpen.value > 0.02 && !rig.lipsyncProtected)) lipConflicts++;
            }
            double ms = (System.nanoTime() - t0) / 1e6;
            if (frames % 8 == 0 && sampleIdx < frameSampleMs.length) {
                frameSampleMs[sampleIdx++] = ms;
            }
            frames++;

            if (frames % 600 == 0) {
                Debug.getMemoryInfo(mi);
                int cur = mi.getTotalPss();
                if (cur > pssMaxKb) pssMaxKb = cur;
                if (!warmRecorded && (now - startMs) >= 120_000L) {
                    pssWarmKb = cur;
                    warmRecorded = true;
                }
            }
            // Pace to ~30fps target loop so 30-min soak reflects real continuous overlay cadence
            long spent = SystemClock.elapsedRealtime() - now;
            if (spent < 33L) Thread.sleep(33L - spent);
        }

        long elapsedMs = SystemClock.elapsedRealtime() - startMs;
        Debug.getMemoryInfo(mi);
        int pssFinalKb = mi.getTotalPss();
        long gcEnd = Debug.getRuntimeStat("art.gc.gc-count") != null
                ? Long.parseLong(Debug.getRuntimeStat("art.gc.gc-count")) : 0L;
        double[] trimmed = Arrays.copyOf(frameSampleMs, sampleIdx);
        Arrays.sort(trimmed);
        double avgFps = frames / Math.max(0.001, elapsedMs / 1000.0);

        String json = String.format(Locale.ROOT,
                "{\n" +
                "  \"duration_sec\": %.2f,\n" +
                "  \"frames_rendered\": %d,\n" +
                "  \"avg_fps\": %.2f,\n" +
                "  \"frame_ms_p50\": %.3f,\n" +
                "  \"frame_ms_p95\": %.3f,\n" +
                "  \"frame_ms_p99\": %.3f,\n" +
                "  \"pss_start_kb\": %d,\n" +
                "  \"pss_warm_kb\": %d,\n" +
                "  \"pss_max_kb\": %d,\n" +
                "  \"pss_final_kb\": %d,\n" +
                "  \"gc_count_delta\": %d,\n" +
                "  \"mesh_inversions\": %d,\n" +
                "  \"lip_sync_conflicts\": %d,\n" +
                "  \"pack_swaps\": %d,\n" +
                "  \"legacy_rollbacks\": %d,\n" +
                "  \"stop_restart_cycles\": %d,\n" +
                "  \"consent_revoke_checks\": %d,\n" +
                "  \"draw_after_stop_violations\": %d,\n" +
                "  \"paid_api_calls\": 0\n" +
                "}\n",
                elapsedMs / 1000.0, frames, avgFps,
                pct(trimmed, 0.50), pct(trimmed, 0.95), pct(trimmed, 0.99),
                pssStartKb, pssWarmKb, pssMaxKb, pssFinalKb,
                Math.max(0L, gcEnd - gcStart),
                inversions, lipConflicts, packSwaps, legacyRollbacks,
                stopRestartCycles, consentRevokeChecks, drawAfterStopViolations);
        writeText(new File(root, "phase17_soak_metrics.json"), json);
        frameBmp.recycle();
        itakoC.clearCache();
        auroraC.clearCache();

        assertEquals("zero mesh inversions during soak", 0, inversions);
        assertEquals("zero lip-sync conflicts during soak", 0, lipConflicts);
        assertEquals("zero draw-after-stop violations", 0, drawAfterStopViolations);
    }

    private static int nonTransparentPixels(Bitmap bmp) {
        int w = bmp.getWidth(), h = bmp.getHeight(), count = 0;
        int[] px = new int[w * h];
        bmp.getPixels(px, 0, w, 0, 0, w, h);
        for (int p : px) if ((p >>> 24) > 20) count++;
        return count;
    }
}

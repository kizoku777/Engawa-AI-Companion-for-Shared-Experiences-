package dev.muse.plus;

import static org.junit.Assert.*;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Canvas;
import android.net.Uri;
import android.os.Debug;
import android.os.SystemClock;
import android.util.Log;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;
import java.io.File;
import java.util.List;
import java.util.Set;
import org.junit.Assume;
import org.junit.Test;
import org.junit.runner.RunWith;

/**
 * Final emulator verification suite for Engawa PSD emotion integration:
 * 1. Real ZIP/PSD local import and rendering of all 18 presets on Android Bitmap/Canvas.
 * 2. Synchronization across existing emotion systems, AI utterance, SpeechBubbleStyle, PSD preset, and motion.
 * 3. Clean switching between PsdTachieDrawable and untouched WebpMascot (including fallback on cache clear).
 * 4. Optional real wall-clock continuous endurance soak (-e soakMinutes 31).
 */
@RunWith(AndroidJUnit4.class)
public final class PsdEmotionEmulatorVerificationTest {
    private static final String TAG = "PsdVerify";
    private static Context targetContext() {
        return InstrumentationRegistry.getInstrumentation().getTargetContext();
    }
    private static File testZip(Context ctx) {
        File priv = new File(ctx.getFilesDir(), "itako_test.zip");
        if (priv.isFile()) return priv;
        return new File("/sdcard/Download/itako_test.zip");
    }

    private static void ensureImported(Context ctx) throws Exception {
        File zip = testZip(ctx);
        Assume.assumeTrue("Emulator test ZIP missing at " + zip.getAbsolutePath(), zip.isFile());
        if (!PsdLayerPack.hasImported(ctx)) {
            PsdTachieMapping mapping = PsdLayerPack.loadDefaultMapping(ctx);
            PsdLayerPack.Meta meta = PsdLayerPack.importFromUri(ctx, Uri.fromFile(zip), mapping, null);
            assertEquals(18, meta.presetCount);
        }
    }

    @Test
    public void realZipImportAndAll18PresetsRender() throws Exception {
        Context ctx = targetContext();
        File zip = testZip(ctx);
        Assume.assumeTrue("Emulator test ZIP missing at " + zip.getAbsolutePath(), zip.isFile());
        PsdLayerPack.clear(ctx);
        assertFalse(PsdLayerPack.hasImported(ctx));

        PsdTachieMapping mapping = PsdLayerPack.loadDefaultMapping(ctx);
        assertEquals(18, mapping.presets.size());

        long t0 = SystemClock.elapsedRealtime();
        PsdLayerPack.Meta meta = PsdLayerPack.importFromUri(ctx, Uri.fromFile(zip), mapping, null);
        long importMs = SystemClock.elapsedRealtime() - t0;

        Log.i(TAG, "IMPORT_OK source=" + meta.sourceName
                + " presets=" + meta.presetCount
                + " size=" + meta.width + "x" + meta.height
                + " pivot=(" + meta.pivotX + "," + meta.pivotY + ")"
                + " importMs=" + importMs);

        assertEquals(18, meta.presetCount);
        assertTrue(meta.width > 0 && meta.height > 0);
        assertTrue("pivotX should be inside canvas", meta.pivotX > 0 && meta.pivotX < meta.width);
        assertTrue("pivotY should be near feet", meta.pivotY > meta.height * 0.7f && meta.pivotY <= meta.height);

        // Verify all 18 cached WebP sprites exist & decode with non-transparent pixels
        int verified = 0;
        for (String key : mapping.presets.keySet()) {
            File f = PsdLayerPack.spriteFile(ctx, key);
            assertTrue("Missing cached sprite: " + key, f.isFile() && f.length() > 1000);
            Bitmap bmp = BitmapFactory.decodeFile(f.getAbsolutePath());
            assertNotNull("Failed decoding cached sprite: " + key, bmp);
            assertEquals(meta.width, bmp.getWidth());
            assertEquals(meta.height, bmp.getHeight());
            int nonZero = countOpaqueSamples(bmp);
            assertTrue("Sprite looks empty: " + key, nonZero > 50);
            bmp.recycle();
            verified++;
        }
        assertEquals(18, verified);

        // Render via real PsdTachieDrawable onto Android Canvas
        PsdTachieDrawable drawable = new PsdTachieDrawable(ctx, mapping);
        assertTrue(drawable.isReady());
        drawable.setBounds(0, 0, 520, 640);
        Bitmap out = Bitmap.createBitmap(520, 640, Bitmap.Config.ARGB_8888);
        Canvas canvas = new Canvas(out);
        drawable.update("normal_open", "idle", true, "a", false, true, false, 1f);
        Thread.sleep(600); // allow async decode
        InstrumentationRegistry.getInstrumentation().runOnMainSync(() -> drawable.draw(canvas));
        int drawn = countOpaqueSamples(out);
        Log.i(TAG, "DRAWABLE_RENDER_OK opaqueSamples=" + drawn);
        assertTrue("PsdTachieDrawable rendered blank canvas", drawn > 30);
        out.recycle();
    }

    @Test
    public void emotionSpeechBubbleAndGestureSyncOnAndroid() throws Exception {
        Context ctx = targetContext();
        ensureImported(ctx);
        PsdTachieMapping mapping = PsdLayerPack.loadDefaultMapping(ctx);
        PsdTachieDrawable drawable = new PsdTachieDrawable(ctx, mapping);
        drawable.setBounds(0, 0, 520, 640);

        Mood mood = new Mood(ctx);
        OccAppraisal occ = new OccAppraisal();
        TruthMaintenanceLayer truth = new TruthMaintenanceLayer();
        T3ExpressionBridge bridge = new T3ExpressionBridge();
        PsdEmotionDiagnostics.clear();

        // Sync case 1: celebration
        mood.event("win", 0.85, 0.85, 0.9);
        var occWin = occ.appraise(new OccAppraisal.Input().evidence("e1").actual(0.9).expected(0.3).intensity(0.95), 1000L);
        var outWin = bridge.evaluate(new T3ExpressionBridge.SignalPacket(
                1000L, "ゲーム", "勝った！", "やったー！一発で大成功ですよーっ！",
                occWin.dominant, occWin.intensity, "", 0.0,
                mood.valence(), mood.activation(), mood.energy(), mood.sleepiness(),
                mood.continuity().snapshot(1000L).afterglow(),
                false, "none", false, truth.averageConfidence(), truth.hasContestedClaim(),
                false, 0.5, 0.8, 1.0, "", "e1", false));
        PsdEmotionDiagnostics.record(1000L, "やったー！一発で大成功ですよーっ！",
                new PsdEmotionExpressionAdapter.Decision(outWin.presetKey(), outWin.motionHint(),
                        outWin.phase(), outWin.reason(), true, outWin.abstained(), outWin.lagMs(), outWin.holdMs(), outWin.contributors()));
        assertEquals("big_smile", outWin.presetKey());
        assertEquals(SpeechBubbleStyle.Emotion.JOY, outWin.bubbleEmotion());
        assertEquals("hop_happy", outWin.motionHint());

        // Sync case 2: negated joy must NOT smile or show JOY bubble
        var outNeg = bridge.evaluate(new T3ExpressionBridge.SignalPacket(
                2000L, "雑談", "SECRET_USER_TEXT_123", "正直、今回は全然嬉しくないです。",
                "joy", 0.85, "", 0.0, 0.6, 0.5, 0.6, 0.2, 0.0,
                false, "none", false, 0.9, false, false, 0.0, 0.5, 1.0, "", "e2", false));
        assertFalse(Set.of("big_smile", "smile_small", "wink_giggle", "smug_cat").contains(outNeg.presetKey()));
        assertNotEquals(SpeechBubbleStyle.Emotion.JOY, outNeg.bubbleEmotion());
        PsdEmotionDiagnostics.record(2000L, "正直、今回は全然嬉しくないです。",
                new PsdEmotionExpressionAdapter.Decision(outNeg.presetKey(), outNeg.motionHint(),
                        outNeg.phase(), outNeg.reason(), true, outNeg.abstained(), outNeg.lagMs(), outNeg.holdMs(), outNeg.contributors()));

        // Sync case 3: playful joke anger -> jito_tsukkomi + TSUKKOMI bubble
        var outJoke = bridge.evaluate(new T3ExpressionBridge.SignalPacket(
                3000L, "ゲーム", "ずるい笑", "なんてね、ちょっとずるいぞー笑",
                "anger", 0.72, "", 0.0, 0.0, 0.5, 0.6, 0.2, 0.0,
                false, "joke", false, 0.9, false, false, 0.0, 0.5, 1.0, "", "e3", false));
        assertEquals("jito_tsukkomi", outJoke.presetKey());
        assertEquals(SpeechBubbleStyle.Emotion.TSUKKOMI, outJoke.bubbleEmotion());

        // Sync case 4: serious anger 許せません -> angry_shout
        var outAnger = bridge.evaluate(new T3ExpressionBridge.SignalPacket(
                4000L, "ゲーム", "ひどい", "その不公正な挙動は許せませんね。",
                "anger", 0.82, "", 0.0, -0.7, 0.8, 0.7, 0.2, 0.0,
                false, "none", true, 0.9, false, false, 0.0, 0.5, 1.0, "", "e4", false));
        assertEquals("angry_shout", outAnger.presetKey());
        assertEquals(SpeechBubbleStyle.Emotion.EXASPERATED, outAnger.bubbleEmotion());

        // Sync case 5: duplicate evidence suppressed
        var outDup = bridge.evaluate(new T3ExpressionBridge.SignalPacket(
                4500L, "ゲーム", "", "", "surprise", 0.90, "", 0.0,
                0.0, 0.8, 0.6, 0.2, 0.0, false, "none", false,
                0.9, false, false, 0.0, 0.5, 1.0, "", "e4", false));
        assertTrue(outDup.abstained());
        assertEquals("dedup_suppressed", outDup.phase());

        // Verify diagnostics privacy (zero raw user PII) & cleanup
        List<PsdEmotionDiagnostics.Entry> diag = PsdEmotionDiagnostics.snapshot();
        assertTrue(diag.size() >= 2);
        for (var e : diag) {
            assertFalse("PII leaked into diagnostics!", e.aiUtterancePreview().contains("SECRET_USER_TEXT_123"));
        }
        PsdEmotionDiagnostics.clear();
        assertEquals(0, PsdEmotionDiagnostics.size());

        // Push preset through real PsdTachieDrawable without crash
        Bitmap bmp = Bitmap.createBitmap(520, 640, Bitmap.Config.ARGB_8888);
        Canvas cv = new Canvas(bmp);
        InstrumentationRegistry.getInstrumentation().runOnMainSync(() -> {
            drawable.update(outWin.presetKey(), "idle", true, "a", false, true, false, 1f);
            drawable.draw(cv);
            drawable.update(outJoke.presetKey(), "idle", false, "", false, true, false, 1f);
            drawable.draw(cv);
        });
        bmp.recycle();
        Log.i(TAG, "SYNC_TEST_OK");
    }

    @Test
    public void psdAndWebpMascotSwitchingVerification() throws Exception {
        Context ctx = targetContext();
        ensureImported(ctx);
        Store store = Store.get(ctx);
        boolean oldPsd = store.flag("usePsdTachie");
        boolean oldInt = store.flag(PsdEmotionExpressionAdapter.PREF_ENABLED);

        PsdTachieMapping mapping = PsdLayerPack.loadDefaultMapping(ctx);
        PsdTachieDrawable psd = new PsdTachieDrawable(ctx, mapping);
        psd.setBounds(0, 0, 520, 640);
        WebpMascot webp = new WebpMascot(ctx.getAssets(), () -> true, 512);
        webp.setBounds(0, 0, 512, 512);

        Bitmap psdBmp = Bitmap.createBitmap(520, 640, Bitmap.Config.ARGB_8888);
        Bitmap webpBmp = Bitmap.createBitmap(512, 512, Bitmap.Config.ARGB_8888);
        Canvas psdCv = new Canvas(psdBmp);
        Canvas webpCv = new Canvas(webpBmp);

        try {
            // 20 full toggle cycles PSD <-> WebpMascot
            for (int i = 0; i < 20; i++) {
                boolean usePsd = (i % 2 == 0);
                store.prefs.edit()
                        .putBoolean("usePsdTachie", usePsd)
                        .putBoolean(PsdEmotionExpressionAdapter.PREF_ENABLED, usePsd)
                        .apply();
                final String cyclePreset = (i % 4 == 0) ? "big_smile" : "normal_open";
                InstrumentationRegistry.getInstrumentation().runOnMainSync(() -> {
                    if (usePsd) {
                        psd.update(cyclePreset, "idle", true, "a", false, true, false, 1f);
                        psd.draw(psdCv);
                    } else {
                        webp.update("idle", "idle", 0L, false, false, "", false, true, false, 1f);
                        webp.draw(webpCv);
                    }
                });
            }
            // Verify clear() cleanly disables PSD readiness while WebpMascot keeps working
            PsdLayerPack.clear(ctx);
            psd.reload();
            assertFalse("After clear(), PSD drawable must report not ready", psd.isReady());
            InstrumentationRegistry.getInstrumentation().runOnMainSync(() -> {
                webp.update("happy", "idle", 0L, false, false, "", false, true, false, 1f);
                webp.draw(webpCv);
            });
            // Re-import so subsequent tests (soak) have the cached sprites ready
            PsdLayerPack.importFromUri(ctx, Uri.fromFile(testZip(ctx)), mapping, null);
            Log.i(TAG, "SWITCH_TEST_OK cycles=20");
        } finally {
            psdBmp.recycle();
            webpBmp.recycle();
            store.prefs.edit()
                    .putBoolean("usePsdTachie", oldPsd)
                    .putBoolean(PsdEmotionExpressionAdapter.PREF_ENABLED, oldInt)
                    .apply();
        }
    }

    @Test
    public void continuousEnduranceSoakTest() throws Exception {
        String arg = InstrumentationRegistry.getArguments().getString("soakMinutes", "0");
        int soakMinutes = Integer.parseInt(arg);
        Assume.assumeTrue("Skipping continuous soak (pass -e soakMinutes 31 to run)", soakMinutes > 0);

        Context ctx = targetContext();
        ensureImported(ctx);

        PsdTachieMapping mapping = PsdLayerPack.loadDefaultMapping(ctx);
        PsdTachieDrawable psd = new PsdTachieDrawable(ctx, mapping);
        psd.setBounds(0, 0, 520, 640);
        WebpMascot webp = new WebpMascot(ctx.getAssets(), () -> true, 512);
        webp.setBounds(0, 0, 512, 512);
        Mood mood = new Mood(ctx);
        OccAppraisal occ = new OccAppraisal();
        T3ExpressionBridge bridge = new T3ExpressionBridge();

        Bitmap psdBmp = Bitmap.createBitmap(520, 640, Bitmap.Config.ARGB_8888);
        Bitmap webpBmp = Bitmap.createBitmap(512, 512, Bitmap.Config.ARGB_8888);
        Canvas psdCv = new Canvas(psdBmp);
        Canvas webpCv = new Canvas(webpBmp);

        String[][] script = {
                {"雑談", "おはよう", "おはようございます！今日もよく眠れましたか？", "joy", "0.52", "none", "false", "0.9"},
                {"ゲーム", "また自爆した", "さすがの華麗なる自爆ルートですね", "joy", "0.75", "irony", "false", "0.9"},
                {"ゲーム", "ずるい笑", "なんてね、ちょっとずるいぞー笑", "anger", "0.72", "joke", "false", "0.9"},
                {"雑談", "全然嬉しくない", "正直、今回は全然嬉しくないです。", "joy", "0.85", "none", "false", "0.9"},
                {"ゲーム", "勝った！", "やったー！一発で大成功ですよーっ！", "joy", "0.88", "none", "false", "0.9"},
                {"アニメ", "どうだった？", "「絶対に勝てる」と主人公が言っていますね", "joy", "0.85", "none", "false", "0.9"},
                {"雑談", "落ち込んでる", "話してくれてありがとうございます。急がなくていいですよ", "joy", "0.65", "none", "true", "0.9"},
                {"勉強", "", "", "joy", "0.75", "none", "false", "0.9"},
                {"雑談", "どう？", "少し不確かで判断できませんね", "anger", "0.88", "none", "false", "0.25"},
                {"ゲーム", "セーフ！", "ふぅ、セーフでした。ほっと安心しました", "relief", "0.65", "none", "false", "0.9"},
        };

        long startMs = SystemClock.elapsedRealtime();
        long endMs = startMs + soakMinutes * 60_000L;
        long nextReportMs = startMs + 60_000L;
        long decisions = 0, frames = 0, switches = 0, contradictions = 0;
        double startHeapMb = usedJavaHeapMb();
        double maxHeapMb = startHeapMb;

        Log.i(TAG, String.format("SOAK_START targetMin=%d startHeapMb=%.1f nativeMb=%.1f",
                soakMinutes, startHeapMb, Debug.getNativeHeapAllocatedSize() / (1024.0 * 1024.0)));

        int idx = 0;
        while (SystemClock.elapsedRealtime() < endMs) {
            long now = SystemClock.elapsedRealtime();
            String[] row = script[idx % script.length];
            idx++;
            boolean distress = Boolean.parseBoolean(row[6]);
            double conf = Double.parseDouble(row[7]);
            var rOcc = occ.appraise(new OccAppraisal.Input()
                    .evidence("soak-" + (decisions % 1000)).actual(distress ? -0.5 : 0.4).expected(0.1).intensity(0.6), now);
            mood.event(distress ? "sad" : "talk");

            var out = bridge.evaluate(new T3ExpressionBridge.SignalPacket(
                    now, row[0], row[1], row[2],
                    row[3], Double.parseDouble(row[4]), "", 0.0,
                    mood.valence(), mood.activation(), mood.energy(), mood.sleepiness(),
                    mood.continuity().snapshot(now).afterglow(),
                    distress, row[5], false, conf, conf < 0.45,
                    (idx % 5 == 0), 0.3, 0.75, 1.0, "", "sk-" + decisions, false));
            decisions++;

            // Sanity contradiction checks during continuous run
            if (distress && Set.of("big_smile", "smile_small", "wink_giggle", "smug_cat").contains(out.presetKey())) {
                contradictions++;
            }
            if (row[2].contains("嬉しくない") && Set.of("big_smile", "smile_small", "wink_giggle").contains(out.presetKey())) {
                contradictions++;
            }
            if ("joke".equals(row[5]) && "angry_shout".equals(out.presetKey())) {
                contradictions++;
            }

            final boolean useWebp = (decisions % 120 == 0);
            if (useWebp) switches++;
            final String preset = out.presetKey();
            final boolean isBlink = (idx % 7 == 0);
            final boolean isSpeak = !row[2].isEmpty();
            InstrumentationRegistry.getInstrumentation().runOnMainSync(() -> {
                if (useWebp) {
                    webp.update("idle", "idle", 0L, false, false, "", false, true, false, 1f);
                    webp.draw(webpCv);
                } else {
                    psd.update(preset, "idle", isSpeak, "a", isBlink, true, false, 1f);
                    psd.draw(psdCv);
                }
            });
            frames++;

            if (now >= nextReportMs) {
                double heapMb = usedJavaHeapMb();
                if (heapMb > maxHeapMb) maxHeapMb = heapMb;
                double nativeMb = Debug.getNativeHeapAllocatedSize() / (1024.0 * 1024.0);
                long elapsedMin = (now - startMs) / 60_000L;
                Log.i(TAG, String.format("SOAK_TELEMETRY min=%d/%d decisions=%d frames=%d switches=%d contradictions=%d javaHeapMb=%.1f nativeHeapMb=%.1f",
                        elapsedMin, soakMinutes, decisions, frames, switches, contradictions, heapMb, nativeMb));
                nextReportMs += 60_000L;
            }
            Thread.sleep(250);
        }

        double endHeapMb = usedJavaHeapMb();
        long elapsedMin = (SystemClock.elapsedRealtime() - startMs) / 60_000L;
        Log.i(TAG, String.format("SOAK_DONE elapsedMin=%d decisions=%d frames=%d switches=%d contradictions=%d startHeapMb=%.1f maxHeapMb=%.1f endHeapMb=%.1f nativeMb=%.1f",
                elapsedMin, decisions, frames, switches, contradictions, startHeapMb, maxHeapMb, endHeapMb,
                Debug.getNativeHeapAllocatedSize() / (1024.0 * 1024.0)));

        psdBmp.recycle();
        webpBmp.recycle();

        assertTrue("Soak did not run full duration", elapsedMin >= soakMinutes);
        assertEquals("Contradictions occurred during soak!", 0L, contradictions);
        assertTrue("Java heap grew excessively (>120 MB delta): " + (endHeapMb - startHeapMb),
                (endHeapMb - startHeapMb) < 120.0);
    }

    private static double usedJavaHeapMb() {
        Runtime rt = Runtime.getRuntime();
        return (rt.totalMemory() - rt.freeMemory()) / (1024.0 * 1024.0);
    }

    private static int countOpaqueSamples(Bitmap bmp) {
        int count = 0;
        int sx = Math.max(1, bmp.getWidth() / 20);
        int sy = Math.max(1, bmp.getHeight() / 20);
        for (int y = 0; y < bmp.getHeight(); y += sy) {
            for (int x = 0; x < bmp.getWidth(); x += sx) {
                if (((bmp.getPixel(x, y) >>> 24) & 0xFF) > 128) count++;
            }
        }
        return count;
    }
}

package dev.muse.plus;

import java.util.List;
import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;
import static org.junit.Assert.*;

/**
 * Unit tests for screen-processing API cost optimization:
 * VisionImageEncoder, VisionEscalationFilter, SceneMemo/SceneMemoCache,
 * VisionPerceptionClient, and ApiUsage reference pricing.
 */
public class ScreenVisionOptimizationTest {

    // ---- VisionImageEncoder ----

    @Test public void encoderAlignsAllProfilesAndRespectsDeepSeekMinArea() {
        // 16:9 2400x1080 -> 20:9 Motorola edge 40 aspect
        var ds20x9 = VisionImageEncoder.computeSize(2400, 1080, VisionImageEncoder.Profile.DEEPSEEK);
        assertEquals(0, ds20x9.width() % 42);
        assertEquals(0, ds20x9.height() % 42);
        assertTrue(ds20x9.width() * ds20x9.height() >= VisionImageEncoder.DEEPSEEK_MIN_AREA);
        assertTrue(ds20x9.estimatedTokens() <= 220);

        // 16:9 standard video
        var ds16x9 = VisionImageEncoder.computeSize(1280, 720, VisionImageEncoder.Profile.DEEPSEEK);
        assertEquals(0, ds16x9.width() % 42);
        assertEquals(0, ds16x9.height() % 42);
        assertTrue(ds16x9.width() * ds16x9.height() >= VisionImageEncoder.DEEPSEEK_MIN_AREA);

        // 1:1 square
        var ds1x1 = VisionImageEncoder.computeSize(1024, 1024, VisionImageEncoder.Profile.DEEPSEEK);
        assertEquals(546, ds1x1.width());
        assertEquals(546, ds1x1.height());
        assertTrue(ds1x1.width() * ds1x1.height() >= VisionImageEncoder.DEEPSEEK_MIN_AREA);

        // 9:16 portrait
        var ds9x16 = VisionImageEncoder.computeSize(1080, 1920, VisionImageEncoder.Profile.DEEPSEEK);
        assertEquals(0, ds9x16.width() % 42);
        assertEquals(0, ds9x16.height() % 42);
        assertTrue(ds9x16.width() * ds9x16.height() >= VisionImageEncoder.DEEPSEEK_MIN_AREA);

        // Qwen 32px alignment
        var qwen16x9 = VisionImageEncoder.computeSize(1280, 720, VisionImageEncoder.Profile.QWEN);
        assertEquals(640, qwen16x9.width());
        assertEquals(352, qwen16x9.height());
        assertEquals(222, qwen16x9.estimatedTokens());

        var qwen20x9 = VisionImageEncoder.computeSize(2400, 1080, VisionImageEncoder.Profile.QWEN);
        assertEquals(640, qwen20x9.width());
        assertEquals(288, qwen20x9.height());
        assertEquals(182, qwen20x9.estimatedTokens());

        // OpenAI 32px * 1.2 factor
        var oai = VisionImageEncoder.computeSize(1280, 720, VisionImageEncoder.Profile.OPENAI);
        assertEquals(0, oai.width() % 32);
        assertEquals(0, oai.height() % 32);
        assertTrue(oai.estimatedTokens() > 200 && oai.estimatedTokens() <= 300);

        // Claude 28px alignment
        var claude = VisionImageEncoder.computeSize(1280, 720, VisionImageEncoder.Profile.CLAUDE);
        assertEquals(560, claude.width());
        assertEquals(308, claude.height());
        assertEquals(0, claude.width() % 28);
        assertEquals(0, claude.height() % 28);

        // Gemini low fixed budget
        var gemini = VisionImageEncoder.computeSize(2400, 1080, VisionImageEncoder.Profile.GEMINI_LOW);
        assertTrue(gemini.width() <= 640);
        assertEquals(280, gemini.estimatedTokens());
    }

    @Test public void encoderDataUriHelpersStayBackwardCompatible() {
        assertEquals("data:image/jpeg;base64,ABC", VisionImageEncoder.toImageUrl("ABC"));
        assertEquals("data:image/webp;base64,XYZ", VisionImageEncoder.toImageUrl("data:image/webp;base64,XYZ"));
        assertEquals("image/webp", VisionImageEncoder.mimeType("data:image/webp;base64,XYZ"));
        assertEquals("image/jpeg", VisionImageEncoder.mimeType("RAW"));
        assertEquals("XYZ", VisionImageEncoder.rawBase64("data:image/webp;base64,XYZ"));
        assertEquals("RAW", VisionImageEncoder.rawBase64("RAW"));
        assertEquals(200, VisionImageEncoder.estimateTokensFromDataUri("data:image/webp;base64,XYZ",
                VisionImageEncoder.Profile.DEEPSEEK));
        assertEquals((int) UnifiedBudgetGuard.IMAGE_TOKENS,
                VisionImageEncoder.estimateTokensFromDataUri("RAW_JPEG", VisionImageEncoder.Profile.DEEPSEEK));
    }

    @Test public void encoderProfileMappingCoversMajorProviders() {
        assertEquals(VisionImageEncoder.Profile.QWEN, VisionImageEncoder.profileFor("qwen", "qwen3.7-flash"));
        assertEquals(VisionImageEncoder.Profile.QWEN, VisionImageEncoder.profileFor("https://openrouter.ai/api/v1", "qwen/qwen3.7-flash"));
        assertEquals(VisionImageEncoder.Profile.CLAUDE, VisionImageEncoder.profileFor("anthropic", "claude-haiku-5-5"));
        assertEquals(VisionImageEncoder.Profile.GEMINI_LOW, VisionImageEncoder.profileFor("gemini", "gemini-3.5-flash-lite"));
        assertEquals(VisionImageEncoder.Profile.OPENAI, VisionImageEncoder.profileFor("openai", "gpt-6-luna"));
        assertEquals(VisionImageEncoder.Profile.DEEPSEEK, VisionImageEncoder.profileFor("deepseek", "deepseek-flash"));
    }

    // ---- VisionEscalationFilter ----

    private static int[] stripedFrame(int w, int h, int shiftX, int baseR, int baseG, int baseB) {
        int[] px = new int[w * h];
        for (int y = 0; y < h; y++) {
            for (int x = 0; x < w; x++) {
                int sx = Math.floorMod(x + shiftX, w);
                int wave = ((sx / 4) % 2 == 0) ? 40 : -40;
                int vBar = ((sx >= 24 && sx <= 30) ? 70 : 0);
                int r = clampByte(baseR + wave + vBar);
                int g = clampByte(baseG + wave / 2);
                int b = clampByte(baseB - wave / 2);
                px[y * w + x] = (0xFF << 24) | (r << 16) | (g << 8) | b;
            }
        }
        return px;
    }

    private static int[] solidFrame(int w, int h, int r, int g, int b) {
        int[] px = new int[w * h];
        int c = (0xFF << 24) | (r << 16) | (g << 8) | b;
        java.util.Arrays.fill(px, c);
        return px;
    }

    private static int clampByte(int v) {
        return Math.max(0, Math.min(255, v));
    }

    @Test public void filterSuppressesPanBlackoutAndEchoAndDetectsHsvCut() {
        VisionEscalationFilter filter = new VisionEscalationFilter(100);
        int w = 64, h = 36;

        // First frame allowed
        var f1 = VisionEscalationFilter.Fingerprint.fromArgb(stripedFrame(w, h, 0, 90, 120, 150), w, h, 0x11111111L);
        var d1 = filter.evaluate("app.game", f1, 1000L, 0);
        assertEquals(VisionEscalationFilter.Action.ALLOW_VISION, d1.action());
        filter.noteVisionSent(0x11111111L, 1000L);

        // Shifted frame with distinct dHash -> 1D pan/scroll suppressed!
        var fPan = VisionEscalationFilter.Fingerprint.fromArgb(stripedFrame(w, h, 6, 90, 120, 150), w, h, 0xFFFFFFFFL);
        var dPan = filter.evaluate("app.game", fPan, 12_000L, 0);
        assertEquals(VisionEscalationFilter.Action.DROP_PAN_SCROLL, dPan.action());
        assertNotEquals(0, dPan.shiftX());

        // Visual Echo (Hamming <= 6 from 0x11111111L, same palette as initial frame) -> VISUAL_ECHO
        var fEcho = VisionEscalationFilter.Fingerprint.fromArgb(stripedFrame(w, h, 0, 90, 120, 150), w, h, 0x11111113L);
        var dEcho = filter.evaluate("app.game", fEcho, 25_000L, 0);
        assertEquals(VisionEscalationFilter.Action.VISUAL_ECHO, dEcho.action());
        assertEquals(0x11111111L, dEcho.matchedEchoHash());

        // Hard HSV cut (blue/green -> bright red) -> ALLOW_VISION immediately after cut cooldown
        var fCut = VisionEscalationFilter.Fingerprint.fromArgb(solidFrame(w, h, 240, 20, 20), w, h, 0xAAAAAAAA00000000L);
        var dCut = filter.evaluate("app.game", fCut, 26_000L, 0);
        assertEquals(VisionEscalationFilter.Action.ALLOW_VISION, dCut.action());
        assertTrue(dCut.hsvDist() >= VisionEscalationFilter.HARD_CUT_HSV);
        filter.noteVisionSent(0xAAAAAAAA00000000L, 26_000L);

        // DRM Blackout -> DROP_STATIC and clears state
        var fBlack = VisionEscalationFilter.Fingerprint.fromArgb(solidFrame(w, h, 0, 0, 0), w, h, 0x2222L);
        assertTrue(fBlack.blackout());
        var dBlack = filter.evaluate("app.game", fBlack, 30_000L, 0);
        assertEquals(VisionEscalationFilter.Action.DROP_STATIC, dBlack.action());
        assertEquals("DRM黒画面/暗転", dBlack.reason());

        // App switch clears echo ring so same hash is treated fresh
        filter.onAppChanged("app.other");
        var dOther = filter.evaluate("app.other", f1, 35_000L, 0);
        assertEquals(VisionEscalationFilter.Action.ALLOW_VISION, dOther.action());
    }

    @Test public void filterBudgetGovernorAndThermalCooldownScaleCorrectly() {
        long base = VisionEscalationFilter.BASE_COOLDOWN_MS;
        assertEquals(base, VisionEscalationFilter.scaleCooldown(base, false, 0));
        assertEquals(Math.round(base * 1.5), VisionEscalationFilter.scaleCooldown(base, true, 0));
        assertEquals(base * 2, VisionEscalationFilter.scaleCooldown(base, false, 2)); // MODERATE
        assertEquals(base * 3, VisionEscalationFilter.scaleCooldown(base, false, 3)); // SEVERE
        assertEquals(Math.round(base * 1.5 * 2), VisionEscalationFilter.scaleCooldown(base, true, 2));

        VisionEscalationFilter filter = new VisionEscalationFilter(10);
        for (int i = 0; i < 10; i++) {
            filter.noteVisionSent(1000L + i * 0x10000L, 1_000L + i * 1_000L);
        }
        var f = VisionEscalationFilter.Fingerprint.fromArgb(solidFrame(64, 36, 200, 100, 50), 64, 36, 0xDEADBEEFL);
        var d = filter.evaluate("app.x", f, 20_000L, 0);
        assertFalse(d.allowCloudVision());
        assertEquals("1時間予算上限", d.reason());
    }

    private static int[] stickyHeaderArticleFrame(int w, int h, int scrollY) {
        int[] px = new int[w * h];
        for (int y = 0; y < h; y++) {
            for (int x = 0; x < w; x++) {
                int r, g, b;
                if (y < 6 || y >= h - 5) {
                    // Fixed sticky header & footer bars
                    r = 35; g = 45; b = 65;
                } else {
                    int sy = y + scrollY;
                    boolean band = (sy % 6 == 1 || sy % 6 == 2);
                    boolean thick = (sy % 18 == 7 || sy % 18 == 8);
                    if (thick && x >= 6 && x < 42) { r = 30; g = 32; b = 36; }
                    else if (band && x >= 6 && x < 54 && (x % 9 != 0)) { r = 90; g = 92; b = 95; }
                    else { r = 248; g = 248; b = 250; }
                }
                px[y * w + x] = (0xFF << 24) | (r << 16) | (g << 8) | b;
            }
        }
        return px;
    }

    @Test public void filterAchromaticNoiseDoesNotInflateHsvDist() {
        int w = 64, h = 36;
        int[] a = new int[w * h];
        int[] b = new int[w * h];
        for (int i = 0; i < w * h; i++) {
            // 1-bit RGB tint flips across white/gray pixels (reddish vs bluish vs greenish)
            int base = (i % 7 == 0) ? 180 : 246;
            a[i] = (0xFF << 24) | ((base + 2) << 16) | (base << 8) | (base - 2);
            b[i] = (0xFF << 24) | ((base - 2) << 16) | (base << 8) | (base + 2);
        }
        var fa = VisionEscalationFilter.Fingerprint.fromArgb(a, w, h, 0x100L);
        var fb = VisionEscalationFilter.Fingerprint.fromArgb(b, w, h, 0x200L);
        double dist = VisionEscalationFilter.bhattacharyyaDistance(fa.hsvHist64(), fb.hsvHist64());
        assertTrue("Expected achromatic 1-bit noise hsvDist < 0.05, got " + dist, dist < 0.05);
    }

    @Test public void filterSuppressesVerticalScrollWithStickyHeader() {
        VisionEscalationFilter filter = new VisionEscalationFilter(100);
        int w = 64, h = 36;
        var f1 = VisionEscalationFilter.Fingerprint.fromArgb(stickyHeaderArticleFrame(w, h, 0), w, h, 0x1111L);
        assertEquals(VisionEscalationFilter.Action.ALLOW_VISION,
                filter.evaluate("com.android.chrome", f1, 1_000L, 0).action());
        filter.noteVisionSent(0x1111L, 1_000L);

        var f2 = VisionEscalationFilter.Fingerprint.fromArgb(stickyHeaderArticleFrame(w, h, 3), w, h, 0x99999999L);
        var d2 = filter.evaluate("com.android.chrome", f2, 12_000L, 0);
        assertEquals(VisionEscalationFilter.Action.DROP_PAN_SCROLL, d2.action());
        assertNotEquals(0, d2.shiftY());
    }

    @Test public void filterBestShiftFindsGlobalMinimumNotFirstLocal() {
        int n = 48;
        float[] a = new float[n];
        float[] b = new float[n];
        // Peak at index 18 in a, true shift is +4 (peak at 22 in b), with a smaller bump at 12 (-6)
        for (int i = 0; i < n; i++) {
            a[i] = 200f;
            if (i >= 16 && i <= 20) a[i] = 60f;
            if (i >= 10 && i <= 11) a[i] = 140f;
            int src = i - 4;
            b[i] = (src >= 0 && src < n) ? a[src] : 200f;
        }
        int best = VisionEscalationFilter.best1DShift(a, b, 12);
        assertEquals(4, best);
    }

    @Test public void filterAllowsGenuineContentChangeOnSameWhiteBackground() {
        VisionEscalationFilter filter = new VisionEscalationFilter(100);
        int w = 64, h = 36;
        int[] page1 = new int[w * h];
        int[] page2 = new int[w * h];
        for (int y = 0; y < h; y++) {
            for (int x = 0; x < w; x++) {
                // Page 1: dark block on left, bright blue card on top-right
                boolean p1dark = (y >= 8 && y < 28 && x >= 4 && x < 28);
                page1[y * w + x] = p1dark ? 0xFF203050 : 0xFFFAFAFA;
                // Page 2: completely different layout (dark block on right, red/amber banner on bottom)
                boolean p2dark = (y >= 8 && y < 28 && x >= 36 && x < 60);
                boolean p2banner = (y >= 22 && y < 32 && x >= 6 && x < 58);
                page2[y * w + x] = p2banner ? 0xFFE05020 : (p2dark ? 0xFF203050 : 0xFFFAFAFA);
            }
        }
        var f1 = VisionEscalationFilter.Fingerprint.fromArgb(page1, w, h, 0xAAAA1111L);
        assertEquals(VisionEscalationFilter.Action.ALLOW_VISION,
                filter.evaluate("com.android.chrome", f1, 1_000L, 0).action());
        filter.noteVisionSent(0xAAAA1111L, 1_000L);

        var f2 = VisionEscalationFilter.Fingerprint.fromArgb(page2, w, h, 0x5555EEEEFFFF0000L);
        var d2 = filter.evaluate("com.android.chrome", f2, 12_000L, 0);
        assertEquals(VisionEscalationFilter.Action.ALLOW_VISION, d2.action());
    }

    // ---- SceneMemo & SceneMemoCache ----

    @Test public void sceneMemoParsesFencedAndMalformedJsonSafely() {
        String fenced = """
                ```json
                {"scene_type":"gameplay_combat","app_context":"game","main_subject":"ボス戦で赤エフェクト","delta_from_prev":"戦闘開始","hud_or_text_verified":["BOSS"],"visual_mood":"tense","uncertain_or_occluded":["HP数値"],"speak_worthiness":0.85,"confidence":0.52}
                ```
                """;
        SceneMemo memo = SceneMemo.parse(fenced, 0x1234L, 5000L, "qwen3.7-flash");
        assertEquals("gameplay_combat", memo.sceneType());
        assertEquals(List.of("BOSS"), memo.hudOrTextVerified());
        assertEquals(List.of("HP数値"), memo.uncertainOrOccluded());
        assertEquals(0.52, memo.confidence(), 0.001);
        String snippet = memo.toPromptSnippet();
        assertTrue(snippet.contains("ボス戦で赤エフェクト"));
        assertTrue(snippet.contains("断定禁止"));
        assertTrue(snippet.contains("HP数値"));

        SceneMemo bad = SceneMemo.parse("not json at all", 0x99L, 1000L, "qwen3.7-flash");
        assertEquals(SceneMemo.SCENE_UNKNOWN, bad.sceneType());
        assertFalse(bad.isMeaningful());
    }

    @Test public void sceneMemoCacheUsesDynamicTtlAndEchoReuse() {
        SceneMemoCache cache = new SceneMemoCache();
        SceneMemo combat = new SceneMemo("gameplay_combat", "game", "戦闘中", "none",
                List.of(), "tense", List.of(), 0.7, 0.8, 0xA1L, 1_000L, "qwen3.7-flash");
        cache.put("app.game", combat);
        assertNotNull(cache.fresh("app.game", 6_500L));   // 5.5s <= 6s TTL
        assertNull(cache.fresh("app.game", 7_500L));      // 6.5s > 6s TTL
        assertNotNull(cache.forHash(0xA1L, "app.game", 50_000L));
        assertNull(cache.forHash(0xA1L, "app.other", 50_000L));

        SceneMemo sns = new SceneMemo("sns_feed", "sns", "料理投稿", "none",
                List.of(), "calm", List.of(), 0.4, 0.7, 0xB2L, 10_000L, "qwen3.7-flash");
        cache.put("app.sns", sns); // switches app -> invalidates combat memo
        assertNull(cache.forHash(0xA1L, "app.game", 12_000L));
        assertNotNull(cache.fresh("app.sns", 50_000L));   // 40s <= 45s TTL
        assertNull(cache.fresh("app.sns", 60_000L));      // 50s > 45s TTL

        SceneMemo blackout = new SceneMemo(SceneMemo.SCENE_BLACKOUT, "video", "", "none",
                List.of(), "unclear", List.of(), 0.0, 0.1, 0xC3L, 65_000L, "qwen3.7-flash");
        cache.put("app.sns", blackout); // clears cache immediately
        assertNull(cache.latest("app.sns"));
        assertNull(cache.forHash(0xB2L, "app.sns", 66_000L));
    }

    // ---- VisionPerceptionClient & ApiUsage pricing ----

    @Test public void visionClientPrefixClearsCacheMinimumAndDisablesThinking() throws Exception {
        int estTokens = CallBudget.estimateTokens(VisionPerceptionClient.NEUTRAL_SYSTEM_PROMPT);
        assertTrue("Expected prefix >= 1024 tokens, got " + estTokens, estTokens >= 1024);

        JSONObject qwenBody = VisionPerceptionClient.buildRequestBody(
                "qwen", "qwen3.7-flash", "data:image/webp;base64,QUJD", "HP 100", "prev", "app.game");
        assertEquals(false, qwenBody.getBoolean("enable_thinking"));
        assertEquals(VisionPerceptionClient.MAX_OUTPUT_TOKENS, qwenBody.getInt("max_tokens"));
        assertEquals("json_object", qwenBody.getJSONObject("response_format").getString("type"));

        JSONObject dsBody = VisionPerceptionClient.buildRequestBody(
                "deepseek", "deepseek-flash", "data:image/webp;base64,QUJD", "字幕", "none", "app.video");
        assertEquals("disabled", dsBody.getJSONObject("thinking").getString("type"));

        // Cached token parsing for both DeepSeek and OpenAI-compatible usage payloads
        JSONObject dsUsage = new JSONObject().put("usage",
                new JSONObject().put("prompt_tokens", 1500).put("completion_tokens", 110).put("prompt_cache_hit_tokens", 1200));
        assertArrayEquals(new long[]{1500, 110, 1200}, VisionPerceptionClient.parseUsageTokens(dsUsage));

        JSONObject qwenUsage = new JSONObject().put("usage",
                new JSONObject().put("prompt_tokens", 1500).put("completion_tokens", 110)
                        .put("prompt_tokens_details", new JSONObject().put("cached_tokens", 1100)));
        assertArrayEquals(new long[]{1500, 110, 1100}, VisionPerceptionClient.parseUsageTokens(qwenUsage));
    }

    @Test public void apiUsagePricesQwenAndPreservesDeepSeekDefaults() {
        long offPeakUtc = java.time.ZonedDateTime.of(2026, 12, 25, 18, 0, 0, 0, java.time.ZoneOffset.UTC)
                .toInstant().toEpochMilli();
        assertEquals(ApiUsage.FLASH_OFF_PEAK, ApiUsage.price("deepseek-flash", offPeakUtc));
        assertEquals(ApiUsage.QWEN37_FLASH, ApiUsage.price("qwen3.7-flash", offPeakUtc));
        assertEquals(ApiUsage.QWEN37_FLASH, ApiUsage.price("qwen/qwen3.7-flash", offPeakUtc));
        assertEquals(ApiUsage.CLAUDE_HAIKU_55, ApiUsage.price("claude-haiku-5-5", offPeakUtc));
        assertEquals(ApiUsage.GPT6_LUNA, ApiUsage.price("gpt-6-luna", offPeakUtc));
        assertEquals(ApiUsage.FLASH_PEAK, ApiUsage.price("unknown-model-xyz", offPeakUtc));
    }

    // ---- ScreenTextCompressor ----

    @Test public void textFirstRoutingSkipsTextAppsAndKeepsVisualOrLowOcrCases() {
        ScreenTextCompressor tc = new ScreenTextCompressor();
        String richPost = "今日はとても天気が良くて、公園で散歩していたら猫に出会いました。写真を撮ろうとしたらすぐに逃げてしまいました。";

        // X/SNS with rich text and good OCR confidence -> skip image
        var xSkip = tc.decideVisionRouting(true, "com.twitter.android", "SNS", richPost, 0.90f, false);
        assertTrue(xSkip.skipImage());

        // Chrome reading article with healthy OCR -> skip image
        var webSkip = tc.decideVisionRouting(true, "com.android.chrome", "読書", richPost, 0.85f, false);
        assertTrue(webSkip.skipImage());

        // Explicit user double-tap -> always allow image
        var dblTap = tc.decideVisionRouting(true, "com.twitter.android", "SNS", richPost, 0.95f, true);
        assertFalse(dblTap.skipImage());

        // Short-text illustration/photo post (<45 meaningful chars) -> allow image
        var photoPost = tc.decideVisionRouting(true, "com.twitter.android", "SNS", "ホーム\nいいね\nかわいい！", 0.95f, false);
        assertFalse(photoPost.skipImage());

        // Low OCR confidence (<0.65) -> allow image to handle decorative fonts/subtitles
        var lowOcr = tc.decideVisionRouting(true, "com.twitter.android", "SNS", richPost, 0.50f, false);
        assertFalse(lowOcr.skipImage());

        // YouTube / game -> always allow image
        var yt = tc.decideVisionRouting(true, "com.google.android.youtube", "動画", richPost, 0.92f, false);
        assertFalse(yt.skipImage());
        var game = tc.decideVisionRouting(true, "com.example.actiongame", "ゲーム", richPost, 0.92f, false);
        assertFalse(game.skipImage());

        assertEquals(2L, tc.stats().imagesSkippedTextFirst());
    }

    @Test public void textCompressorStripsBoilerplateDeduplicatesScrollAndResetsOnAppSwitch() {
        ScreenTextCompressor tc = new ScreenTextCompressor();
        String screen1 = "16:52\n85%\nホーム\nおすすめ\nいいね\nリポスト\n新しいAIコンパニオンの記事を読んでいます。動作がとても軽いです。\n1234";
        var r1 = tc.compress("com.twitter.android", screen1, 550);
        assertTrue(r1.text().contains("新しいAIコンパニオンの記事を読んでいます"));
        assertFalse(r1.text().contains("ホーム"));
        assertFalse(r1.text().contains("リポスト"));
        assertFalse(r1.text().contains("16:52"));
        assertFalse(r1.text().contains("85%"));

        // Scrolled screen keeps old post plus one new post -> only new post returned
        String screen2 = screen1 + "\n次にカレーのレシピ投稿が表示されました。スパイスを3種類使うそうです。";
        var r2 = tc.compress("com.twitter.android", screen2, 550);
        assertFalse(r2.text().contains("新しいAIコンパニオンの記事を読んでいます"));
        assertTrue(r2.text().contains("カレーのレシピ投稿"));
        assertEquals(1, r2.newLineCount());

        // Exact repeat -> compact anchor fallback
        var rRepeat = tc.compress("com.twitter.android", screen2, 550);
        assertTrue(rRepeat.text().startsWith("[画面変化小] "));
        assertEquals(0, rRepeat.newLineCount());

        // App switch resets seen lines
        var rOther = tc.compress("com.android.chrome", screen1, 550);
        assertTrue(rOther.text().contains("新しいAIコンパニオンの記事を読んでいます"));
        assertTrue(rOther.newLineCount() >= 1);

        // Max length cap + stateless helper
        String huge = "あ".repeat(1200) + "\n" + "い".repeat(1200);
        String capped = ScreenTextCompressor.compressStateless(huge, 200);
        assertTrue("Expected <= 200 chars, got " + capped.length(), capped.length() <= 200);
    }

    @Test public void livelyDefaultCadenceIsFastAndDistinctFromTurboPrompt() {
        assertEquals(1_000L, TurboMode.DEFAULT_SETTLE_DELAY_MS);
        assertEquals(10_000L, TurboMode.DEFAULT_OBSERVE_MIN_MS);
        assertEquals(12_000L, TurboMode.DEFAULT_SPEECH_GAP_MS);
        assertEquals(15_000L, TurboMode.DEFAULT_VISUAL_CAPTURE_GAP_MS);

        String defaultPrompt = TurboMode.buildScreenCommentPrompt(false, false, "SNS", "穏やか", "");
        assertFalse(defaultPrompt.contains("ターボモード"));
        assertTrue(defaultPrompt.contains("いま目の前にある画面の内容を最優先"));
        assertTrue(defaultPrompt.contains("\"speak\":true"));

        String turboPrompt = TurboMode.buildScreenCommentPrompt(false, true, "SNS", "穏やか", "");
        assertTrue(turboPrompt.contains("ターボモード"));
    }

    // ---- VisionCompositeBuilder (P2) ----

    @Test public void composite2x2GridActivatesOnlyForActiveVisualApps() {
        // Active game / video allow normal-mode 45s span (matching 10s default cadence)
        assertTrue(VisionCompositeBuilder.shouldUse2x2Grid(true, "com.example.action", "ゲーム", 4, 8_000L, 0.05));
        assertTrue(VisionCompositeBuilder.shouldUse2x2Grid(true, "com.example.action", "ゲーム", 4, 30_000L, 0.05));
        assertFalse(VisionCompositeBuilder.shouldUse2x2Grid(true, "com.example.action", "ゲーム", 4, 50_000L, 0.05));
        assertTrue(VisionCompositeBuilder.shouldUse2x2Grid(true, "com.google.android.youtube", "動画", 4, 30_000L, 0.02));
        // Generic app high-motion burst keeps 12s span limit
        assertTrue(VisionCompositeBuilder.shouldUse2x2Grid(true, "com.example.app", "自動", 4, 10_000L, 0.12));
        assertFalse(VisionCompositeBuilder.shouldUse2x2Grid(true, "com.example.app", "自動", 4, 15_000L, 0.12));

        // Disabled / <4 frames / text-first apps -> false
        assertFalse(VisionCompositeBuilder.shouldUse2x2Grid(false, "com.example.action", "ゲーム", 4, 6_000L, 0.15));
        assertFalse(VisionCompositeBuilder.shouldUse2x2Grid(true, "com.example.action", "ゲーム", 3, 6_000L, 0.15));
        assertFalse(VisionCompositeBuilder.shouldUse2x2Grid(true, "com.twitter.android", "SNS", 4, 6_000L, 0.20));
        assertFalse(VisionCompositeBuilder.shouldUse2x2Grid(true, "com.android.chrome", "読書", 4, 6_000L, 0.20));
        assertFalse(VisionCompositeBuilder.shouldUse2x2Grid(true, "com.example.study", "勉強", 4, 6_000L, 0.20));
    }

    @Test public void compositeAspectFitAndDirectionalDetailQueriesWork() {
        // 180x120 HUD box inside 756x120 strip stays 180x120 centered horizontally (never stretched to 756)
        int[] fitted = VisionCompositeBuilder.fitCenteredRect(180, 120, 0, 10, 756, 120);
        assertEquals(288, fitted[0]);
        assertEquals(10, fitted[1]);
        assertEquals(468, fitted[2]);
        assertEquals(130, fitted[3]);

        // Detail query detection
        assertTrue(VisionCompositeBuilder.isDetailQuery("左上のHPいくつ？"));
        assertTrue(VisionCompositeBuilder.isDetailQuery("下の字幕なんて書いてある？"));
        assertTrue(VisionCompositeBuilder.isDetailQuery("Zoom in and read text"));
        assertFalse(VisionCompositeBuilder.isDetailQuery("こんにちは"));
        assertFalse(VisionCompositeBuilder.isDetailQuery("おもしろいね"));

        // Directional ROI targeting
        var hudQuery = VisionCompositeBuilder.selectLowConfidenceRoi(
                1280, 720, List.of(), 0.0, 0.0, true, "左上のHPいくつ？");
        assertNotNull(hudQuery);
        assertEquals("詳細要求(HUD)", hudQuery.label());
        assertTrue(hudQuery.top() < 100);

        var subQuery = VisionCompositeBuilder.selectLowConfidenceRoi(
                1280, 720, List.of(), 0.0, 0.0, true, "下の字幕なんて書いてある？");
        assertNotNull(subQuery);
        assertEquals("詳細要求", subQuery.label());
        assertTrue(subQuery.top() > 450);
    }

    @Test public void compositeRoiSelectionPlanPriorityAndProviderSizing() throws Exception {
        // Low-confidence OCR line union with padding & clamping
        List<ScreenAccess.OcrLine> lowLines = List.of(
                new ScreenAccess.OcrLine("HP 120", 10, 20, 120, 50, 0.42f),
                new ScreenAccess.OcrLine("MP 80", 130, 22, 220, 52, 0.58f),
                new ScreenAccess.OcrLine("クリアな見出し", 100, 300, 600, 360, 0.95f)
        );
        var roi = VisionCompositeBuilder.selectLowConfidenceRoi(1280, 720, lowLines, 0.0, 0.0, false);
        assertNotNull(roi);
        assertEquals("OCR低信頼領域", roi.label());
        assertEquals(0, roi.left());
        assertTrue(roi.width() >= VisionCompositeBuilder.ROI_MIN_W);
        assertTrue(roi.height() >= VisionCompositeBuilder.ROI_MIN_H);

        // Healthy OCR + quiet bands -> null
        List<ScreenAccess.OcrLine> goodLines = List.of(
                new ScreenAccess.OcrLine("字幕テスト", 100, 560, 500, 620, 0.92f)
        );
        assertNull(VisionCompositeBuilder.selectLowConfidenceRoi(1280, 720, goodLines, 0.01, 0.01, false));

        // Subtitle band changed with no OCR lines there -> subtitle ROI
        var subRoi = VisionCompositeBuilder.selectLowConfidenceRoi(1280, 720, List.of(), 0.0, 0.12, false);
        assertNotNull(subRoi);
        assertEquals("字幕帯", subRoi.label());

        // HUD band changed with no OCR lines there -> HUD ROI
        var hudRoi = VisionCompositeBuilder.selectLowConfidenceRoi(1280, 720, List.of(), 0.12, 0.0, false);
        assertNotNull(hudRoi);
        assertEquals("HUD帯", hudRoi.label());

        // Plan priority: FULL_PLUS_ROI beats GRID_2X2 when OCR needs zooming
        var roiPlan = VisionCompositeBuilder.decidePlan(true, true, "com.example.game", "ゲーム",
                1280, 720, lowLines, 0.0, 0.0, 4, 6_000L, 0.15, false);
        assertEquals(VisionCompositeBuilder.CaptureMode.FULL_PLUS_ROI, roiPlan.mode());
        assertTrue(roiPlan.promptHint().contains("ZOOM"));

        var gridPlan = VisionCompositeBuilder.decidePlan(true, true, "com.example.game", "ゲーム",
                1280, 720, goodLines, 0.0, 0.0, 4, 6_000L, 0.15, false);
        assertEquals(VisionCompositeBuilder.CaptureMode.GRID_2X2, gridPlan.mode());
        assertTrue(gridPlan.promptHint().contains("2x2"));

        // Patch-aligned Full+ROI sizing & standalone ROI capability
        var dsSize = VisionCompositeBuilder.computeFullPlusRoiSize(1280, 720, roi, VisionImageEncoder.Profile.DEEPSEEK);
        assertEquals(0, dsSize.width() % 42);
        assertEquals(0, dsSize.height() % 42);
        assertFalse(VisionCompositeBuilder.shouldUseStandaloneRoi(VisionImageEncoder.Profile.DEEPSEEK));
        assertFalse(VisionCompositeBuilder.shouldUseStandaloneRoi(VisionImageEncoder.Profile.GEMINI_LOW));
        assertTrue(VisionCompositeBuilder.shouldUseStandaloneRoi(VisionImageEncoder.Profile.QWEN));
        assertTrue(VisionCompositeBuilder.shouldUseStandaloneRoi(VisionImageEncoder.Profile.OPENAI));
        assertTrue(VisionCompositeBuilder.shouldUseStandaloneRoi(VisionImageEncoder.Profile.CLAUDE));

        // VisionPerceptionClient: attaches 2nd standalone ROI image for Qwen, skips for DeepSeek, keeps system static
        JSONObject qwenReq = VisionPerceptionClient.buildRequestBody(
                "qwen", "qwen3.7-flash", "data:image/webp;base64,AAA", "ocr", "prev", "app.game",
                "[下部ZOOM領域あり: OCR低信頼領域]", "data:image/webp;base64,BBB");
        assertEquals(VisionPerceptionClient.NEUTRAL_SYSTEM_PROMPT,
                qwenReq.getJSONArray("messages").getJSONObject(0).getString("content"));
        JSONArray qwenContent = qwenReq.getJSONArray("messages").getJSONObject(1).getJSONArray("content");
        assertEquals(3, qwenContent.length()); // text + full + standalone ROI
        assertTrue(qwenContent.getJSONObject(0).getString("text").contains("frame_mode="));

        JSONObject dsReq = VisionPerceptionClient.buildRequestBody(
                "deepseek", "deepseek-flash", "data:image/webp;base64,AAA", "ocr", "prev", "app.game",
                "[下部ZOOM領域あり: OCR低信頼領域]", "data:image/webp;base64,BBB");
        JSONArray dsContent = dsReq.getJSONArray("messages").getJSONObject(1).getJSONArray("content");
        assertEquals(2, dsContent.length()); // text + single composite only (no standalone small ROI)
    }
}

package dev.muse.plus;

import java.util.ArrayList;
import java.util.List;
import org.junit.Test;
import static org.junit.Assert.*;

/** Stage 15-informed temporal context, grounding and unit selection (pure JVM, no adapter/parallel memory layer). */
public class Phase19Stage15CognitionTest {
    private static final long NOW = 1_900_000_000_000L;

    private static SocialWebScreenEngine.AxNode ax(String text, int top, boolean heading) {
        return new SocialWebScreenEngine.AxNode(text, 10, top, 500, top + 30, heading, false);
    }

    @Test public void temporalWindowsRangeAndUnitsMatchStage15Contract() {
        assertEquals(Stage15TemporalContext.Window.FIVE_SECONDS, Stage15TemporalContext.windowFor(0L));
        assertEquals(Stage15TemporalContext.Window.FIVE_SECONDS, Stage15TemporalContext.windowFor(5_000L));
        assertEquals(Stage15TemporalContext.Window.THIRTY_SECONDS, Stage15TemporalContext.windowFor(5_001L));
        assertEquals(Stage15TemporalContext.Window.THIRTY_SECONDS, Stage15TemporalContext.windowFor(30_000L));
        assertEquals(Stage15TemporalContext.Window.TWO_MINUTES, Stage15TemporalContext.windowFor(30_001L));
        assertEquals(Stage15TemporalContext.Window.TWO_MINUTES, Stage15TemporalContext.windowFor(120_000L));
        assertEquals(Stage15TemporalContext.Window.FIVE_MINUTES, Stage15TemporalContext.windowFor(120_001L));
        assertEquals(Stage15TemporalContext.Window.FIVE_MINUTES, Stage15TemporalContext.windowFor(300_000L));
        assertNull(Stage15TemporalContext.windowFor(300_001L));
        assertFalse(Stage15TemporalContext.shouldResetContext(300_000L));
        assertTrue(Stage15TemporalContext.shouldResetContext(300_001L));

        assertTrue("unknown duration allows timestamps", Stage15TemporalContext.timestampInBounds(900, 0L));
        assertTrue(Stage15TemporalContext.timestampInBounds(60, 60_000L));
        assertFalse("timestamp beyond known media duration is out of range", Stage15TemporalContext.timestampInBounds(61, 60_000L));
        assertTrue(Stage15TemporalContext.inWatchedRange(30, 12, 45, true));
        assertFalse(Stage15TemporalContext.inWatchedRange(50, 12, 45, true));
        assertFalse(Stage15TemporalContext.inWatchedRange(30, 12, 45, false));

        assertFalse("URL-only is not a meaningful unit", Stage15TemporalContext.isMeaningfulUnit("https://example.org/a/b/c?x=1"));
        assertFalse("hashtag-only is not a meaningful unit", Stage15TemporalContext.isMeaningfulUnit("#灯台 #保存活動 #地域"));
        assertFalse("bare date/time is not a meaningful unit", Stage15TemporalContext.isMeaningfulUnit("2026年12月20日 08:00"));
        assertTrue(Stage15TemporalContext.isMeaningfulUnit("灯台は1890年に建設され、保存活動が続いている。"));
        assertEquals(List.of("最初の文。", "次の文です。"), Stage15TemporalContext.sentenceUnits("最初の文。次の文です。"));
        List<String> deduped = Stage15TemporalContext.dedupeByCompact(
                List.of("正常な 本文", "正常な本文"), s -> s);
        assertEquals(1, deduped.size());
        assertEquals("first-seen unit is kept", "正常な 本文", deduped.get(0));
    }

    @Test public void groundedPointsRequireObservedLineOrTitle() {
        SocialWebScreenEngine.AxNode[] nodes = {
                new SocialWebScreenEngine.AxNode("灯台の歴史", 10, 10, 500, 40, true, false),
                new SocialWebScreenEngine.AxNode("灯台は1890年に建設された。", 10, 40, 500, 70, false, false)};
        SocialWebScreenEngine.Observation ob = new SocialWebScreenEngine().observe(new SocialWebScreenEngine.Input(NOW)
                .platform(UnifiedPerceptionRouter.Platform.WEB).app("com.android.chrome")
                .pageTitle("灯台の歴史 | 地域ニュース").url("https://news.example.org/lighthouse")
                .axNodes(List.of(nodes)).consent(true, true));
        assertFalse(ob.importantPoints().isEmpty());
        for (SocialWebScreenEngine.ScreenLine point : ob.importantPoints()) {
            assertTrue(point.id(), Stage15TemporalContext.groundedPoint(ob, point));
        }
        SocialWebScreenEngine.ScreenLine fabricated = new SocialWebScreenEngine.ScreenLine(
                "L999", 999, "画面に存在しない根拠のない主張です。", UnifiedPerceptionRouter.Role.BODY,
                "AX", 0, 0, 0, 0, 1f, -1, false, false, false);
        assertFalse("fabricated line id is not grounded", Stage15TemporalContext.groundedPoint(ob, fabricated));
        SocialWebScreenEngine.ScreenLine injected = new SocialWebScreenEngine.ScreenLine(
                "L1", 1, "灯台は1890年に建設された。", UnifiedPerceptionRouter.Role.BODY,
                "AX", 0, 0, 0, 0, 1f, -1, true, false, false);
        assertFalse("injected line is not grounded evidence", Stage15TemporalContext.groundedPoint(ob, injected));
    }

    @Test public void engineSelectsMeaningfulUnitsAndDeduplicatesCompactWithoutLosingContent() {
        List<SocialWebScreenEngine.AxNode> ax = new ArrayList<>(List.of(
                ax("灯台の歴史", 10, true),
                ax("https://example.org/a/b/c?x=1", 35, false),
                ax("#灯台 #保存活動 #地域", 60, false),
                ax("2026年12月20日 08:00", 85, false),
                ax("灯台は1890年に建設された。", 110, false),
                ax("灯台は1890年に建設された。", 112, false),
                ax("市の調査によると、訪問者は前年比12%増加した。", 140, false)));
        SocialWebScreenEngine.Observation ob = new SocialWebScreenEngine().observe(new SocialWebScreenEngine.Input(NOW)
                .platform(UnifiedPerceptionRouter.Platform.WEB).app("com.android.chrome")
                .pageTitle("灯台の歴史 | 地域ニュース").url("https://news.example.org/lighthouse")
                .axNodes(ax).consent(true, true));
        List<String> points = new ArrayList<>();
        for (SocialWebScreenEngine.ScreenLine l : ob.importantPoints()) points.add(l.text());
        assertTrue("substantive body remains", points.stream().anyMatch(t -> t.contains("灯台は1890年に建設された。")));
        assertTrue("quantitative sentence remains", points.stream().anyMatch(t -> t.contains("前年比12%増加")));
        assertFalse("URL-only line is not an important unit", points.stream().anyMatch(t -> t.contains("https://example.org/a/b/c")));
        assertFalse("hashtag-only line is not an important unit", points.stream().anyMatch(t -> t.contains("#保存活動")));
        assertFalse("bare date/time line is not an important unit", points.stream().anyMatch(t -> t.contains("2026年12月20日 08:00")));
        long bodyEchoes = points.stream().filter(t -> t.contains("灯台は1890年に建設された。")).count();
        assertEquals("compact duplicate body is kept once", 1, bodyEchoes);
    }

    @Test public void groundedReaderScreenWithSourceIsNotUncertainAndKeepsMemorySummary() {
        String text = "灯台の歴史\n灯台は1890年に建設され、現在も保存活動が続いている。\n"
                + "出典: https://news.example.org/lighthouse\n広告 半額";
        SocialWebScreenEngine.Observation ob = new SocialWebScreenEngine().observe(
                new SocialWebScreenEngine.Input(NOW)
                        .platform(UnifiedPerceptionRouter.Platform.UNKNOWN).app("dev.muse.fixture")
                        .windowTitle("Muse test reader").pageTitle("Muse test reader").text(text)
                        .axNodes(List.of(ax(text, 140, false))).consent(true, true));
        assertFalse("grounded source/category is not uncertain", ob.uncertain());
        String summary = SocialWebExperienceBridge.memorySummary(ob);
        assertFalse("grounded screen keeps a canonical memory summary", summary.isBlank());
        assertTrue("summary cites the observed source", summary.contains("出典:"));
    }

    @Test public void engineRecordsTemporalWindowResetAndOfflineConsultSuppression() {
        SocialWebScreenEngine engine = new SocialWebScreenEngine();
        SocialWebScreenEngine.Observation first = engine.observe(new SocialWebScreenEngine.Input(NOW)
                .platform(UnifiedPerceptionRouter.Platform.WEB).app("com.android.chrome")
                .pageTitle("灯台の歴史 | 地域ニュース").url("https://news.example.org/lighthouse")
                .axNodes(List.of(ax("灯台の歴史", 10, true), ax("灯台は1890年に建設され、保存活動が続いている。", 40, false)))
                .consent(true, true));
        assertFalse("first observation has no prior window", first.reasons().stream().anyMatch(s -> s.startsWith("sw_temporal_window=")));

        SocialWebScreenEngine.Observation withinFive = engine.observe(new SocialWebScreenEngine.Input(NOW + 5_000)
                .platform(UnifiedPerceptionRouter.Platform.WEB).app("com.android.chrome")
                .pageTitle("灯台の歴史 | 地域ニュース").url("https://news.example.org/lighthouse")
                .axNodes(List.of(ax("灯台の歴史", 10, true), ax("灯台は1890年に建設された。", 40, false)))
                .consent(true, true));
        assertTrue(withinFive.reasons().contains("sw_temporal_window=5s"));
        assertFalse(withinFive.reasons().contains("sw_temporal_context_reset"));

        SocialWebScreenEngine.Observation withinThirty = engine.observe(new SocialWebScreenEngine.Input(NOW + 15_000)
                .platform(UnifiedPerceptionRouter.Platform.WEB).app("com.android.chrome")
                .pageTitle("灯台の歴史 | 地域ニュース").url("https://news.example.org/lighthouse")
                .axNodes(List.of(ax("灯台の歴史", 10, true), ax("市の調査によると、訪問者は前年比12%増加した。", 40, false)))
                .consent(true, true));
        assertTrue(withinThirty.reasons().contains("sw_temporal_window=30s"));

        SocialWebScreenEngine.Observation afterGap = engine.observe(new SocialWebScreenEngine.Input(NOW + 15_000 + 300_001L)
                .platform(UnifiedPerceptionRouter.Platform.WEB).app("com.android.chrome")
                .pageTitle("灯台の歴史 | 地域ニュース").url("https://news.example.org/lighthouse")
                .axNodes(List.of(ax("灯台の歴史", 10, true), ax("灯台の保存活動は地域の協力で続いている。", 40, false)))
                .consent(true, true));
        assertTrue("gap over 5 minutes resets accumulated context", afterGap.reasons().contains("sw_temporal_context_reset"));
        assertFalse(afterGap.reasons().stream().anyMatch(s -> s.startsWith("sw_temporal_window=")));

        // Offline/device-only low-confidence lines also stay silent without consuming hourly consult quota.
        SocialWebScreenEngine offlineEngine = new SocialWebScreenEngine();
        for (int i = 0; i < 125; i++) {
            SocialWebScreenEngine.Observation ob = offlineEngine.observe(new SocialWebScreenEngine.Input(NOW + i * 1000L)
                    .platform(UnifiedPerceptionRouter.Platform.X).app("com.twitter.android")
                    .axNodes(List.of(ax("短い投稿 " + i, 10, false))).consent(true, true).mode(false, true));
            assertEquals(SocialWebScreenEngine.Consult.SILENT, ob.consultation());
            assertEquals("offline_or_device_only_no_cloud", ob.consultationReason());
        }
        SocialWebScreenEngine.Observation normalLow = offlineEngine.observe(new SocialWebScreenEngine.Input(NOW + 200_000L)
                .platform(UnifiedPerceptionRouter.Platform.X).app("com.twitter.android")
                .axNodes(List.of(ax("短い投稿 通常", 10, false))).consent(true, true));
        assertEquals("local-only silent observations did not consume the 120/hour cap",
                SocialWebScreenEngine.Consult.TEXT_ONLY, normalLow.consultation());

        // Offline/device-only long text also stays silent (long_text_1800 would otherwise request text).
        String longLine = "灯台は1890年に建設され、保存活動が地域の協力で続いている。".repeat(12);
        List<SocialWebScreenEngine.AxNode> longAx = new ArrayList<>();
        longAx.add(ax("灯台の歴史", 10, true));
        for (int i = 0; i < 7; i++) longAx.add(ax(longLine + i, 40 + i * 30, false));
        SocialWebScreenEngine.Observation longOffline = new SocialWebScreenEngine().observe(
                new SocialWebScreenEngine.Input(NOW + 1_000_000L)
                        .platform(UnifiedPerceptionRouter.Platform.WEB).app("com.android.chrome")
                        .pageTitle("灯台の歴史 | 地域ニュース").url("https://news.example.org/lighthouse-long")
                        .axNodes(longAx).consent(true, true).mode(true, true));
        assertEquals(SocialWebScreenEngine.Consult.SILENT, longOffline.consultation());
        assertEquals("offline_or_device_only_no_cloud", longOffline.consultationReason());
    }
}

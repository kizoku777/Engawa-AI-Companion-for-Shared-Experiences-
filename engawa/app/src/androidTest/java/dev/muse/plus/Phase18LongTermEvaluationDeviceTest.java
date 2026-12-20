package dev.muse.plus;

import android.content.Context;
import android.database.Cursor;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;
import java.io.File;
import java.io.FileOutputStream;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.After;
import org.junit.Assume;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import static org.junit.Assert.*;

/**
 * Phase 18 opt-in long-term evaluation (synthetic data, no API/GPU/human judge):
 * virtual 30 / 90 / 365 / 1095-day usage checkpoints with adaptive retention, 30 Japanese
 * shared-experience conversation comparisons per checkpoint (120 total) comparing empty baseline
 * context vs the Phase18 cited/hedged memory context, prompt token / estimated API cost accounting,
 * and a 60-hour (2h/day x 30d) UnifiedBudgetGuard simulation with the maximum 240-token context added.
 * Run with -e phase18Eval 1.
 */
@RunWith(AndroidJUnit4.class)
public class Phase18LongTermEvaluationDeviceTest {
    private static final long DAY = 86_400_000L;
    private Context context;

    @Before public void setUp() { context = InstrumentationRegistry.getInstrumentation().getTargetContext(); }

    private String db(String tag) { return "phase18-eval-" + tag + ".db"; }

    private static JSONObject writeJson(String name, String content, Context context) throws Exception {
        File dir = context.getExternalFilesDir(null);
        if (dir == null) dir = context.getFilesDir();
        File out = new File(dir, name);
        try (FileOutputStream fos = new FileOutputStream(out)) {
            fos.write(content.getBytes(StandardCharsets.UTF_8));
        }
        return new JSONObject().put("path", out.getAbsolutePath()).put("bytes", out.length());
    }

    private static double round4(double v) { return Math.round(v * 10000.0) / 10000.0; }
    private static double round3(double v) { return Math.round(v * 1000.0) / 1000.0; }

    private static final class Case {
        final String category, query, work, note;
        final long expectedId;
        final boolean expectAbstain, expectHedge;
        Case(String category, String query, String work, long expectedId, boolean expectAbstain, boolean expectHedge, String note) {
            this.category = category; this.query = query; this.work = work; this.expectedId = expectedId;
            this.expectAbstain = expectAbstain; this.expectHedge = expectHedge; this.note = note;
        }
    }

    private static int count(Store store, String where, String... args) {
        try (Cursor c = store.getReadableDatabase().rawQuery("SELECT COUNT(*) FROM entries WHERE " + where, args)) {
            return c.moveToFirst() ? c.getInt(0) : 0;
        }
    }

    private static boolean active(Store store, long id) {
        JSONObject row = store.memoryRow(id);
        return row != null && row.optLong("archived", 0) == 0;
    }

    /** Seeds a synthetic timeline for a D-day checkpoint relative to fixed wall-clock "now". */
    private static Map<String, Long> seed(Store store, long now, int days) throws Exception {
        Map<String, Long> ids = new LinkedHashMap<>();
        String wa = "星降るアニメ", wm = "月の本", wg = "星降るゲーム", wb = "冒険日誌", wh = "海賊の冒険", wp = "港の物語";
        // Recent shared experiences (relative to the checkpoint, 1..25 days old).
        long video = SharedExperienceMemory.recordWatchedVideo(store, wa, "lt-v1", "灯台の約束を二人で見届けた",
                "第1話 夜の海", 5, 90, true, now - DAY, List.of("event:shared:lt-video"));
        long anime = SharedExperienceMemory.recordWatchedAnime(store, wm, "lt-a1", "静かな最終回の余韻が残った",
                "最終話", 4, 85, true, now - 3 * DAY, List.of());
        long web = SharedExperienceMemory.recordWebFinding(store, "", "lt-w1", "Xで宇宙望遠鏡の新発見の記事が面白かった",
                "科学ニュース", 3, 80, true, now - 7 * DAY, List.of());
        long fail = SharedExperienceMemory.recordGameMoment(store, SharedExperienceMemory.GameOutcome.FAILURE, wg,
                "lt-g1", "ボス戦で全滅してしまった", "第3章", 4, 95, true, now - 5 * DAY, List.of());
        long comeback = SharedExperienceMemory.recordGameMoment(store, SharedExperienceMemory.GameOutcome.COMEBACK, wg,
                "lt-g2", "残りHP1から逆転勝利した", "ボス再戦", 5, 95, true, now - 2 * DAY, List.of());
        long success = SharedExperienceMemory.recordGameMoment(store, SharedExperienceMemory.GameOutcome.SUCCESS, wh,
                "lt-g3", "伝説の宝箱を初めて開けた", "隠しダンジョン", 4, 90, true, now - 12 * DAY, List.of());
        long pred = SharedExperienceMemory.recordPrediction(store, wa, "lt-p1", "次の話で灯台が再び光る", 0.7, 80, true,
                now - 10 * DAY, List.of());
        long outcome = SharedExperienceMemory.recordPredictionOutcome(store, wa, pred, "lt-o1", "次の話で灯台は光らなかった",
                false, 90, true, now - 9 * DAY, List.of());
        long joke = SharedExperienceMemory.recordSharedJoke(store, wa, "lt-j1", "灯台の合図", "灯台",
                "灯台が合図みたいで二人で笑った", 4, 90, true, now - 4 * DAY, List.of("entry:" + video));
        long opinion = SharedExperienceMemory.recordCharacterOpinion(store, wa, "灯台", "静かな演出が好き",
                "派手な展開が好き", 85, now - 2 * DAY, List.of("entry:" + video));
        long low = SharedExperienceMemory.recordWatchedAnime(store, wm, "lt-low", "次回は海に行くらしい", "うわさ",
                2, 35, true, now - 15 * DAY, List.of());
        long oldBoss = SharedExperienceMemory.recordGameMoment(store, SharedExperienceMemory.GameOutcome.SUCCESS, wb,
                "lt-b1", "初めて竜の谷のボスを倒した", "初挑戦", 4, 85, true, now - 25 * DAY, List.of());
        long recentBoss = SharedExperienceMemory.recordGameMoment(store, SharedExperienceMemory.GameOutcome.FAILURE, wb,
                "lt-b2", "竜の谷のボスに再挑戦して負けた", "再戦", 4, 85, true, now - DAY, List.of());
        long importantPort = SharedExperienceMemory.recordWatchedVideo(store, wp, "lt-pt1", "港の祭りで花火を見た",
                "最高の夜景", 5, 95, true, now - 20 * DAY, List.of());
        long noisePort = SharedExperienceMemory.recordWatchedVideo(store, wp, "lt-pt2", "港の祭りで花火を見た 雑なメモ",
                "あとで読む", 1, 40, false, now - DAY, List.of());
        // Long-term important events anchored near the start of usage; their age grows with the checkpoint.
        long ltVideoAt = now - (days - 1L) * DAY;
        long ltStoryAt = now - (days - 5L) * DAY;
        long ltGameAt = now - (days - 12L) * DAY;
        long ltPredAt = now - (days - 15L) * DAY;
        long ltOutcomeAt = now - (days - 20L) * DAY;
        long ltWebAt = now - (days - 8L) * DAY;
        long ltVideo = SharedExperienceMemory.recordWatchedVideo(store, "長期の動画", "lt-lv", "灯台の歴史を辿る特別編を見た",
                "保存版", 5, 95, true, ltVideoAt, List.of());
        long ltStory = SharedExperienceMemory.recordWatchedAnime(store, "長期の物語", "lt-ls", "記念すべき最終回で主人公が故郷へ帰った",
                "完結", 5, 95, true, ltStoryAt, List.of());
        long ltGame = SharedExperienceMemory.recordGameMoment(store, SharedExperienceMemory.GameOutcome.SUCCESS, "長期のゲーム",
                "lt-lg", "伝説の竜を単独で討伐した", "記念", 5, 95, true, ltGameAt, List.of());
        long ltPred = SharedExperienceMemory.recordPrediction(store, "長期の予想", "lt-lp", "半年後に新作が発表される",
                0.75, 85, true, ltPredAt, List.of());
        long ltOutcome = SharedExperienceMemory.recordPredictionOutcome(store, "長期の予想", ltPred, "lt-lo",
                "新作が実際に発表された", true, 95, true, ltOutcomeAt, List.of());
        long ltWeb = SharedExperienceMemory.recordWebFinding(store, "長期のWeb", "lt-lw", "宇宙望遠鏡の観測データが公開された",
                "保存", 5, 90, true, ltWebAt, List.of());
        // Low-value shared chatter from the beginning of usage; adaptive retention should archive it after ~35 days.
        long[] noiseIds = new long[4];
        int[] noiseDays = {2, 6, 11, 18};
        for (int i = 0; i < noiseDays.length; i++) {
            long at = now - (days - noiseDays[i]) * DAY;
            noiseIds[i] = SharedExperienceMemory.recordWatchedVideo(store, "雑談チャンネル", "lt-noise-" + noiseDays[i],
                    "どうでもいい雑談メモ 番号" + noiseDays[i], "雑記", 1, 30, false, at, List.of());
        }
        ids.put("video", video); ids.put("anime", anime); ids.put("web", web); ids.put("fail", fail);
        ids.put("comeback", comeback); ids.put("success", success); ids.put("pred", pred); ids.put("outcome", outcome);
        ids.put("joke", joke); ids.put("opinion", opinion); ids.put("low", low); ids.put("oldBoss", oldBoss);
        ids.put("recentBoss", recentBoss); ids.put("importantPort", importantPort); ids.put("noisePort", noisePort);
        ids.put("ltVideo", ltVideo); ids.put("ltStory", ltStory); ids.put("ltGame", ltGame); ids.put("ltPred", ltPred);
        ids.put("ltOutcome", ltOutcome); ids.put("ltWeb", ltWeb);
        for (int i = 0; i < noiseIds.length; i++) ids.put("noise" + i, noiseIds[i]);
        // Additional unshared low-value chatter for retention volume (not expected to be recalled by the shared layer).
        for (int d = 1; d <= Math.min(days, 120); d += Math.max(1, days / 60)) {
            long at = now - (days - d) * DAY;
            store.addDetailedAt(at, "episode", "日常の低価値メモ 番号" + d + " 散歩と買い物", "ai", 1, 30,
                    "", "", List.of(), false);
        }
        return ids;
    }

    private static List<Case> casesFor(Map<String, Long> ids, int days) {
        List<Case> out = new ArrayList<>();
        String wa = "星降るアニメ", wm = "月の本", wg = "星降るゲーム", wb = "冒険日誌", wh = "海賊の冒険", wp = "港の物語";
        out.add(new Case("yesterday_video", "灯台の約束ってどういう場面だったっけ？", wa, ids.get("video"), false, false, "yesterday video"));
        out.add(new Case("watched_anime", "月の本の最終回ってどんな感じだった？", wm, ids.get("anime"), false, false, ""));
        out.add(new Case("web_finding", "宇宙望遠鏡の新発見の記事、何が面白かった？", "", ids.get("web"), false, false, ""));
        out.add(new Case("game_failure", "星降るゲームのボス戦で全滅した話", wg, ids.get("fail"), false, false, ""));
        out.add(new Case("game_comeback", "残りHP1から逆転勝利したの覚えてる？", wg, ids.get("comeback"), false, false, ""));
        out.add(new Case("game_success", "海賊の冒険で伝説の宝箱を開けたのっていつ？", wh, ids.get("success"), false, false, ""));
        out.add(new Case("prediction", "次の話で灯台が再び光るって予想したよね", wa, ids.get("pred"), false, false, "past prediction"));
        out.add(new Case("prediction_outcome", "灯台の予想って当たったの、外れたの？", wa, ids.get("outcome"), false, false, "prediction result"));
        out.add(new Case("shared_joke", "灯台の合図って二人で笑ったやつ", wa, ids.get("joke"), false, false, ""));
        out.add(new Case("character_opinion", "灯台の演出について前と今の意見は？", wa, ids.get("opinion"), false, false, "opinion change"));
        out.add(new Case("uncertain_memory", "次回は海に行くらしいって話", wm, ids.get("low"), false, true, "low confidence hedge"));
        out.add(new Case("importance", "港の祭りで見た花火の記録", wp, ids.get("importantPort"), false, false, "importance beats newer low-value"));
        out.add(new Case("work_title_omission", "静かな最終回の余韻が残ったアニメ", "", ids.get("anime"), false, false, "no title"));
        out.add(new Case("work_title_omission", "灯台の約束を二人で見届けた動画", "", ids.get("video"), false, false, "no title"));
        out.add(new Case("paraphrase", "初めて伝説の宝箱を開けたゲーム", "", ids.get("success"), false, false, ""));
        out.add(new Case("paraphrase", "ボス戦で全滅してしまったゲーム", "", ids.get("fail"), false, false, ""));
        out.add(new Case("paraphrase", "逆転勝利したボス再戦", "", ids.get("comeback"), false, false, ""));
        out.add(new Case("old_vs_recent", "冒険日誌で初めてボスを倒した話", wb, ids.get("oldBoss"), false, false, "older distinct event"));
        out.add(new Case("old_vs_recent", "冒険日誌でボスに再挑戦して負けた話", wb, ids.get("recentBoss"), false, false, "recent distinct event"));
        out.add(new Case("old_vs_recent", "冒険日誌の竜の谷のボス", wb, ids.get("recentBoss"), false, false, "recency tie-break"));
        // Long-term anchored important memories (age = checkpoint - event day)
        out.add(new Case("longterm_important", "長期の動画で灯台の歴史を辿る特別編を見た", "長期の動画", ids.get("ltVideo"), false, false, "day-1 video age=" + (days - 1)));
        out.add(new Case("longterm_important", "長期の物語の最終回で主人公が故郷へ帰った話", "長期の物語", ids.get("ltStory"), false, false, "day-5 anime age=" + (days - 5)));
        out.add(new Case("longterm_important", "長期のゲームで伝説の竜を討伐した話", "長期のゲーム", ids.get("ltGame"), false, false, "day-12 game age=" + (days - 12)));
        out.add(new Case("longterm_important", "長期の予想で新作が発表されたのは当たり？", "長期の予想", ids.get("ltOutcome"), false, false, "day-20 prediction outcome age=" + (days - 20)));
        out.add(new Case("longterm_important", "長期のWebで観測データが公開された記事", "長期のWeb", ids.get("ltWeb"), false, false, "day-8 web age=" + (days - 8)));
        out.add(new Case("longterm_important", "長期の動画の灯台の歴史", "長期の動画", ids.get("ltVideo"), false, false, "re-ask day-1 video"));
        if (days <= 30) {
            out.add(new Case("unknown_abstain", "宇宙船の設計図について教えて", "", -1, true, false, ""));
            out.add(new Case("unknown_abstain", "量子コンピュータの原理", "", -1, true, false, ""));
            out.add(new Case("watched_anime", "月の本の最終回の余韻", "", ids.get("anime"), false, false, "no title"));
            out.add(new Case("shared_joke", "灯台の合図で二人が笑った", "", ids.get("joke"), false, false, "no title"));
        } else {
            for (int i = 0; i < 4; i++) {
                out.add(new Case("forgotten_low_value", "どうでもいい雑談メモ 番号" + (i == 0 ? 2 : i == 1 ? 6 : i == 2 ? 11 : 18),
                        "雑談チャンネル", -1, true, false, "archived low-value shared memory"));
            }
        }
        return out;
    }

    private static JSONObject simulateBudget(Context context, String dbName, long start, long end, long addCtx) throws Exception {
        context.deleteDatabase(dbName);
        Store s = new Store(context, dbName);
        try {
            NarrativeMemory.Persistence p = s.narrative();
            long lastImage = start - 3_600_000L, lastText = start - 3_600_000L, lastMemory = start - 3_600_000L;
            int imageAccepted = 0, textAccepted = 0, memoryAccepted = 0, rejected = 0;
            long call = 0;
            for (long t = start; t < end; t += 60_000L) {
                int minute = (int) ((t - start) / 60_000L);
                double importance = (minute % 7 == 0) ? 0.85 : 0.45;
                if (UnifiedBudgetGuard.frequencyAllows(importance, 60_000L, lastImage, t)) {
                    lastImage = t;
                    String id = "img-" + (call++);
                    var r = UnifiedBudgetGuard.reserve(p, id, UnifiedBudgetGuard.Bucket.IMAGE_CONTEXT, "deepseek-flash",
                            900, 600, 1, t, 150.0);
                    if (r.accepted()) {
                        imageAccepted++;
                        UnifiedBudgetGuard.settle(p, id, new UnifiedBudgetGuard.TokenUsage(1100, 500, 0,
                                UnifiedBudgetGuard.IMAGE_TOKENS, 0), false, true, true, t, 150.0);
                    } else rejected++;
                }
                if (t - lastText >= 150_000L) {
                    lastText = t;
                    String id = "txt-" + (call++);
                    var r = UnifiedBudgetGuard.reserve(p, id, UnifiedBudgetGuard.Bucket.CHAT_SPONTANEOUS, "deepseek-flash",
                            1200 + addCtx, 64, 0, t, 150.0);
                    if (r.accepted()) {
                        textAccepted++;
                        UnifiedBudgetGuard.settle(p, id, new UnifiedBudgetGuard.TokenUsage(1300 + addCtx, 45, 0, 0, 900),
                                false, true, true, t, 150.0);
                    } else rejected++;
                }
                if (t - lastMemory >= 900_000L) {
                    lastMemory = t;
                    String id = "mem-" + (call++);
                    var r = UnifiedBudgetGuard.reserve(p, id, UnifiedBudgetGuard.Bucket.MEMORY_REFLECTION, "deepseek-flash",
                            900 + addCtx, 120, 0, t, 150.0);
                    if (r.accepted()) {
                        memoryAccepted++;
                        UnifiedBudgetGuard.settle(p, id, new UnifiedBudgetGuard.TokenUsage(1000 + addCtx, 80, 0, 0, 600),
                                false, true, true, t, 150.0);
                    } else rejected++;
                }
            }
            JSONObject o = new JSONObject(UnifiedBudgetGuard.summaryJson(p, end));
            o.put("scenario_added_context_tokens", addCtx).put("image_accepted", imageAccepted)
                    .put("chat_accepted", textAccepted).put("memory_accepted", memoryAccepted)
                    .put("rejected", rejected).put("attempts", call);
            return o;
        } finally {
            s.close();
            context.deleteDatabase(dbName);
        }
    }

    @Test public void virtualLongTermUsageConversationsAndBudget() throws Exception {
        Assume.assumeTrue("phase18Eval=1 required",
                "1".equals(InstrumentationRegistry.getArguments().getString("phase18Eval")));
        long now = System.currentTimeMillis();
        JSONArray checkpointRows = new JSONArray();
        JSONArray caseRows = new JSONArray();
        StringBuilder csv = new StringBuilder("checkpoint_day,case_no,category,query,work,expect_abstain,expected_id,"
                + "phase18_hit,phase18_cited,phase18_abstain_ok,hedge_expected,hedge_ok,context_tokens,baseline_grounded,latency_ms\n");
        int totalCases = 0, totalExpected = 0, totalHit = 0, totalCited = 0, totalAbstain = 0, totalAbstainOk = 0,
                totalHedge = 0, totalHedgeOk = 0, totalBaselineGrounded = 0;
        long totalTokens = 0, maxTokens = 0;
        for (int days : new int[]{30, 90, 365, 1095}) {
            String name = db("lt" + days);
            context.deleteDatabase(name);
            Store store = new Store(context, name);
            try {
                Map<String, Long> ids = seed(store, now, days);
                int archivedByConsolidation = SharedExperienceMemory.consolidate(store, now, MemoryRetention.Policy.ADAPTIVE);
                int importantAlive = 0;
                for (String k : new String[]{"ltVideo", "ltStory", "ltGame", "ltPred", "ltOutcome", "ltWeb"}) {
                    if (active(store, ids.get(k))) importantAlive++;
                }
                int sharedActive = 0, sharedArchived = 0, sharedNoiseArchived = 0;
                try (Cursor c = store.getReadableDatabase().rawQuery(
                        "SELECT id,archived,work_key FROM entries WHERE event_key LIKE 'shared:%'", null)) {
                    while (c.moveToNext()) {
                        if (c.getLong(1) == 0) sharedActive++;
                        else {
                            sharedArchived++;
                            if ("雑談チャンネル".equals(c.getString(2))) sharedNoiseArchived++;
                        }
                    }
                }
                List<Case> cases = casesFor(ids, days);
                assertEquals("30 comparisons per checkpoint", 30, cases.size());
                int expected = 0, hit = 0, cited = 0, abstain = 0, abstainOk = 0, hedge = 0, hedgeOk = 0;
                long tokenSum = 0, tokenMax = 0;
                int caseNo = 0;
                for (Case c : cases) {
                    caseNo++;
                    long t0 = System.nanoTime();
                    SharedExperienceMemory.PromptContext ctx = SharedExperienceMemory.context(store, c.query, c.work, now, 3, 240);
                    long elapsed = System.nanoTime() - t0;
                    List<Long> got = new ArrayList<>();
                    for (SharedExperienceMemory.Recalled r : ctx.memories()) got.add(r.memory().id());
                    boolean isHit = c.expectedId > 0 && got.contains(c.expectedId);
                    boolean isCited = isHit && ctx.citedMemoryIds().stream()
                            .anyMatch(s -> s.contains("entry:" + c.expectedId));
                    boolean empty = ctx.text().isBlank();
                    boolean hedgePresent = ctx.text().contains("はっきりしないが（推測）") || ctx.text().contains("おそらく ");
                    boolean hedgeOkCase = !c.expectHedge || hedgePresent;
                    // Baseline: no long-term shared memory context at all. It cannot ground expected memories.
                    boolean baselineGrounded = false;
                    totalCases++;
                    if (c.expectAbstain) {
                        abstain++;
                        if (empty) abstainOk++;
                    } else {
                        expected++;
                        if (isHit) hit++;
                        if (isCited) cited++;
                        if (c.expectHedge) { hedge++; if (hedgePresent) hedgeOk++; }
                    }
                    totalTokens += ctx.tokens(); tokenSum += ctx.tokens();
                    maxTokens = Math.max(maxTokens, ctx.tokens()); tokenMax = Math.max(tokenMax, ctx.tokens());
                    totalExpected += c.expectAbstain ? 0 : 1;
                    totalHit += c.expectAbstain ? 0 : (isHit ? 1 : 0);
                    totalCited += c.expectAbstain ? 0 : (isCited ? 1 : 0);
                    totalAbstain += c.expectAbstain ? 1 : 0;
                    totalAbstainOk += c.expectAbstain && empty ? 1 : 0;
                    totalHedge += c.expectHedge ? 1 : 0;
                    totalHedgeOk += c.expectHedge && hedgePresent ? 1 : 0;
                    totalBaselineGrounded += baselineGrounded ? 1 : 0;
                    JSONObject row = new JSONObject();
                    row.put("checkpoint_day", days).put("case_no", caseNo).put("category", c.category)
                            .put("query", c.query).put("work", c.work).put("expected_id", c.expectedId)
                            .put("expect_abstain", c.expectAbstain).put("phase18_ids", new JSONArray(got))
                            .put("phase18_hit", isHit).put("phase18_cited", isCited).put("abstain_ok", c.expectAbstain && empty)
                            .put("hedge_expected", c.expectHedge).put("hedge_ok", hedgeOkCase)
                            .put("context_tokens", ctx.tokens()).put("baseline_grounded", baselineGrounded)
                            .put("latency_ms", round3(elapsed / 1e6)).put("note", c.note);
                    caseRows.put(row);
                    csv.append(days).append(',').append(caseNo).append(',').append(c.category).append(',')
                            .append('"').append(c.query.replace("\"", "\"\"")).append("\",")
                            .append('"').append(c.work.replace("\"", "\"\"")).append("\",")
                            .append(c.expectAbstain).append(',').append(c.expectedId).append(',')
                            .append(isHit).append(',').append(isCited).append(',').append(c.expectAbstain && empty).append(',')
                            .append(c.expectHedge).append(',').append(hedgeOkCase).append(',').append(ctx.tokens()).append(',')
                            .append(baselineGrounded).append(',').append(round3(elapsed / 1e6)).append('\n');
                }
                JSONObject cp = new JSONObject();
                cp.put("checkpoint_day", days).put("synthetic_shared_rows", sharedActive + sharedArchived)
                        .put("shared_active_after_consolidation", sharedActive)
                        .put("shared_archived_after_consolidation", sharedArchived)
                        .put("low_value_shared_archived", sharedNoiseArchived)
                        .put("unshared_noise_archived", count(store, "event_key='' AND archived=1"))
                        .put("archived_by_consolidation", archivedByConsolidation)
                        .put("longterm_important_alive", importantAlive).put("longterm_important_total", 6)
                        .put("conversation_cases", cases.size()).put("expected_memory_cases", expected)
                        .put("baseline_grounded", 0)
                        .put("phase18_hit_rate", round4(expected == 0 ? 0 : hit / (double) expected))
                        .put("phase18_citation_rate", round4(expected == 0 ? 0 : cited / (double) expected))
                        .put("phase18_abstention_accuracy", round4(abstain == 0 ? 1 : abstainOk / (double) abstain))
                        .put("uncertain_hedge_rate", round4(hedge == 0 ? 1 : hedgeOk / (double) hedge))
                        .put("context_tokens_avg", round3(tokenSum / (double) cases.size()))
                        .put("context_tokens_max", tokenMax);
                checkpointRows.put(cp);
                assertTrue("important long-term memories survive adaptive retention at day " + days, importantAlive >= 5);
                assertTrue("conversation grounding at day " + days, hit >= expected - 1);
                assertTrue("abstention at day " + days, abstainOk == abstain);
            } finally {
                store.close();
                context.deleteDatabase(name);
            }
        }
        // Token / estimated API cost accounting (peak DeepSeek Flash list price as of 2026-12-16, no paid call made).
        double avgTokens = totalTokens / (double) totalCases;
        double yenPerTokenPeakMiss = ApiUsage.costMicros(ApiUsage.FLASH_PEAK, 1, 0, 0L) * ApiUsage.JPY_PER_USD / 1_000_000.0;
        long monthlyChatAttempts = 60L * 3600_000L / 150_000L; // 1440
        long monthlyMemoryAttempts = 60L * 3600_000L / 900_000L; // 240
        long monthlyAttempts = monthlyChatAttempts + monthlyMemoryAttempts;
        JSONObject cost = new JSONObject();
        cost.put("base_prompt_tokens_assumed", 1200).put("output_tokens_assumed", 220)
                .put("price_id", ApiUsage.FLASH_PEAK.id()).put("jpy_per_usd", ApiUsage.JPY_PER_USD)
                .put("context_tokens_avg", round3(avgTokens)).put("context_tokens_max", maxTokens)
                .put("context_cap_tokens", 240)
                .put("monthly_schedule", "2h/day x 30d = 60h; chat every 150s + memory every 900s = 1680 attempts")
                .put("monthly_attempts", monthlyAttempts)
                .put("added_input_cost_yen_per_call_avg", round4(avgTokens * yenPerTokenPeakMiss))
                .put("added_input_cost_yen_per_call_max", round4(maxTokens * yenPerTokenPeakMiss))
                .put("monthly_added_cost_yen_avg_upper_bound", round4(monthlyAttempts * avgTokens * yenPerTokenPeakMiss))
                .put("monthly_added_cost_yen_max_upper_bound", round4(monthlyAttempts * 240 * yenPerTokenPeakMiss))
                .put("monthly_budget_cap_yen", 500);
        // Actual UnifiedBudgetGuard simulation over 60h (no network calls): baseline vs +240 tokens on chat/memory buckets.
        long start = Instant.parse("2027-01-05T00:00:00Z").toEpochMilli();
        long end = start + 60L * 3600_000L;
        JSONObject simBase = simulateBudget(context, db("budget-base"), start, end, 0);
        JSONObject simCtx = simulateBudget(context, db("budget-ctx"), start, end, 240);
        JSONObject sim = new JSONObject();
        sim.put("baseline", simBase).put("with_max_context", simCtx);
        sim.put("note", "60h (2h/day x 30d) UnifiedBudgetGuard simulation at peak list price with actual reserve/settle; no API request.");
        JSONObject root = new JSONObject();
        root.put("schema", "engawa-phase18-longterm-eval-v1");
        root.put("device", android.os.Build.MODEL + " / Android " + android.os.Build.VERSION.RELEASE);
        root.put("notes", "Synthetic Japanese shared-experience memories only; no human/LLM judge evaluation. "
                + "baseline_grounded=0 means an empty context with no long-term shared memory (not a model response).");
        JSONObject totals = new JSONObject();
        totals.put("comparisons", totalCases).put("expected_memory_cases", totalExpected)
                .put("baseline_grounded", totalBaselineGrounded)
                .put("phase18_hit_rate", round4(totalExpected == 0 ? 0 : totalHit / (double) totalExpected))
                .put("phase18_citation_rate", round4(totalExpected == 0 ? 0 : totalCited / (double) totalExpected))
                .put("phase18_abstention_accuracy", round4(totalAbstain == 0 ? 1 : totalAbstainOk / (double) totalAbstain))
                .put("uncertain_hedge_rate", round4(totalHedge == 0 ? 1 : totalHedgeOk / (double) totalHedge))
                .put("context_tokens_avg", round3(totalTokens / (double) totalCases))
                .put("context_tokens_max", maxTokens)
                .put("abstain_cases", totalAbstain).put("uncertain_cases", totalHedge);
        root.put("summary", totals);
        root.put("checkpoints", checkpointRows);
        root.put("conversation_cases", caseRows);
        root.put("cost_projection", cost);
        root.put("budget_simulation", sim);
        JSONObject written = writeJson("phase18_longterm_eval.json", root.toString(2), context);
        File textDir = context.getExternalFilesDir(null);
        if (textDir == null) textDir = context.getFilesDir();
        try (FileOutputStream fos = new FileOutputStream(new File(textDir, "phase18_conversation_comparisons.csv"))) {
            fos.write(csv.toString().getBytes(StandardCharsets.UTF_8));
        }
        android.util.Log.i("Phase18Eval", "wrote " + written);
        assertEquals("at least 100 Japanese shared-experience comparisons", 120, totalCases);
        assertTrue("total conversation grounding", totalHit >= totalExpected - 3);
        assertTrue("abstention overall", totalAbstainOk >= totalAbstain - 1);
        assertTrue("monthly budget guard never exceeds 500 yen",
                 new JSONObject(simBase.toString()).optDouble("remainingYen", 0) >= 0
                         && simCtx.optDouble("remainingYen", 0) >= 0);
    }
}

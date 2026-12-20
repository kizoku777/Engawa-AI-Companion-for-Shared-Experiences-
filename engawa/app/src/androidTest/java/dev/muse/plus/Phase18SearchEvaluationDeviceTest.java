package dev.muse.plus;

import android.content.Context;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;
import java.io.File;
import java.io.FileOutputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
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
 * Phase 18 opt-in device evaluation of the durable search index on independent natural Japanese
 * questions (synthetic data only, no API/GPU). Covers natural questions, orthographic variants,
 * work-title omission/paraphrase, old-vs-recent/importance selection, the documented kanji-kana
 * limitation and unknown-question abstention. Run with -e phase18Eval 1.
 */
@RunWith(AndroidJUnit4.class)
public class Phase18SearchEvaluationDeviceTest {
    private static final String DB = "phase18-natural-search-eval.db";
    private static final int NOISE = 6000;
    private Context context;

    @Before public void setUp() { context = InstrumentationRegistry.getInstrumentation().getTargetContext(); }

    @After public void tearDown() {
        try { context.deleteDatabase(DB); } catch (RuntimeException ignored) {}
    }

    private record EvalCase(String category, String query, String work, long expectedId,
                            boolean expectAbstain, boolean hedgeExpected, String note) {}

    private static void insertNoise(SQLiteDatabase db, int n, long now) {
        final String[] suffix = {"朝の支度と昼の予定", "週末の写真と軽い雑記", "読書メモと料理メモ",
                "音楽を聴いた記録", "買い物の予定メモ", "散歩で見た景色", "夜の片付けメモ"};
        db.beginTransaction();
        try {
            for (int start = 0; start < n; start += 100) {
                int end = Math.min(n, start + 100);
                StringBuilder sql = new StringBuilder("INSERT INTO entries(kind,body,source,weight,updated,confidence,"
                        + "disabled,work_key,event_key,source_ids,pinned,archived,retrieval_count,last_retrieved_at,"
                        + "deletion_generation) VALUES ");
                for (int i = start; i < end; i++) {
                    if (i > start) sql.append(',');
                    String body = "日常の記録 番号" + i + " " + suffix[i % suffix.length] + " メモ" + (i % 97);
                    sql.append("('episode','").append(body).append("','").append(i % 4 == 0 ? "ai" : "user")
                            .append("',").append(1 + i % 3).append(',').append(now - (long) i * 30_000L).append(',')
                            .append(70 + i % 25).append(",0,'','','[]',0,0,0,0,0)");
                }
                db.execSQL(sql.toString());
            }
            db.setTransactionSuccessful();
        } finally { db.endTransaction(); }
    }

    private static double percentile(long[] sortedNanos, double p) {
        if (sortedNanos.length == 0) return 0;
        int idx = (int) Math.ceil(p * sortedNanos.length) - 1;
        return sortedNanos[Math.max(0, Math.min(sortedNanos.length - 1, idx))] / 1_000_000.0;
    }

    private static double round2(double v) { return Math.round(v * 100) / 100.0; }
    private static double round4(double v) { return Math.round(v * 10000) / 10000.0; }

    /** Legacy Store.related emulation: newest 500 memory rows only, MemoryRank.score ordering. */
    private static List<Long> legacyTop10(Store store, String query, long now) {
        List<long[]> ids = new ArrayList<>();
        List<Integer> scores = new ArrayList<>();
        try (Cursor c = store.getReadableDatabase().rawQuery("SELECT id,kind,body,source,weight,updated,confidence "
                + "FROM entries WHERE kind NOT IN ('chat','log','feedback') AND disabled=0 ORDER BY id DESC LIMIT 500", null)) {
            while (c.moveToNext()) {
                int score = MemoryRank.score(c.getString(1), c.getString(2), c.getString(3), c.getInt(4),
                        c.getLong(5), c.getInt(6), false, query, now);
                if (score > 0) { ids.add(new long[]{c.getLong(0), score}); }
            }
        }
        ids.sort((a, b) -> Long.compare(b[1], a[1]));
        List<Long> out = new ArrayList<>();
        for (int i = 0; i < Math.min(10, ids.size()); i++) out.add(ids.get(i)[0]);
        return out;
    }

    @Test public void naturalJapaneseQuestionsCategoriesAndAbstention() throws Exception {
        Assume.assumeTrue("phase18Eval=1 required",
                "1".equals(InstrumentationRegistry.getArguments().getString("phase18Eval")));
        context.deleteDatabase(DB);
        Store store = new Store(context, DB);
        try {
            long now = System.currentTimeMillis();
            String wa = "星降るアニメ", wm = "月の本", wg = "星降るゲーム", wb = "冒険日誌", wh = "海賊の冒険",
                    wp = "港の物語", wu = "科学ニュース", wc = "暮らしの動画";
            long video = SharedExperienceMemory.recordWatchedVideo(store, wa, "nat-v1",
                    "灯台の約束を二人で見届けた", "第1話 夜の海", 5, 90, true, now - DAY, List.of("event:shared:nat-video"));
            long anime = SharedExperienceMemory.recordWatchedAnime(store, wm, "nat-a1",
                    "静かな最終回の余韻が残った", "最終話", 4, 85, true, now - 3 * DAY, List.of());
            long web = SharedExperienceMemory.recordWebFinding(store, "",
                    "nat-w1", "Xで宇宙望遠鏡の新発見の記事が面白かった", "科学ニュース", 3, 80, true, now - 7 * DAY, List.of());
            long fail = SharedExperienceMemory.recordGameMoment(store, SharedExperienceMemory.GameOutcome.FAILURE,
                    wg, "nat-g1", "ボス戦で全滅してしまった", "第3章", 4, 95, true, now - 5 * DAY, List.of());
            long comeback = SharedExperienceMemory.recordGameMoment(store, SharedExperienceMemory.GameOutcome.COMEBACK,
                    wg, "nat-g2", "残りHP1から逆転勝利した", "ボス再戦", 5, 95, true, now - 2 * DAY, List.of());
            long success = SharedExperienceMemory.recordGameMoment(store, SharedExperienceMemory.GameOutcome.SUCCESS,
                    wh, "nat-g3", "伝説の宝箱を初めて開けた", "隠しダンジョン", 4, 90, true, now - 12 * DAY, List.of());
            long pred = SharedExperienceMemory.recordPrediction(store, wa, "nat-p1",
                    "次の話で灯台が再び光る", 0.7, 80, true, now - 10 * DAY, List.of());
            long outcome = SharedExperienceMemory.recordPredictionOutcome(store, wa, pred, "nat-o1",
                    "次の話で灯台は光らなかった", false, 90, true, now - 9 * DAY, List.of());
            long joke = SharedExperienceMemory.recordSharedJoke(store, wa, "nat-j1", "灯台の合図", "灯台",
                    "灯台が合図みたいで二人で笑った", 4, 90, true, now - 4 * DAY, List.of("entry:" + video));
            long opinion = SharedExperienceMemory.recordCharacterOpinion(store, wa, "灯台", "静かな演出が好き",
                    "派手な展開が好き", 85, now - 2 * DAY, List.of("entry:" + video));
            long low = SharedExperienceMemory.recordWatchedAnime(store, wm, "nat-low", "次回は海に行くらしい",
                    "うわさ", 2, 35, true, now - 15 * DAY, List.of());
            long oldBoss = SharedExperienceMemory.recordGameMoment(store, SharedExperienceMemory.GameOutcome.SUCCESS,
                    wb, "nat-b1", "初めて竜の谷のボスを倒した", "初挑戦", 4, 85, true, now - 25 * DAY, List.of());
            long recentBoss = SharedExperienceMemory.recordGameMoment(store, SharedExperienceMemory.GameOutcome.FAILURE,
                    wb, "nat-b2", "竜の谷のボスに再挑戦して負けた", "再戦", 4, 85, true, now - DAY, List.of());
            long nhk = SharedExperienceMemory.recordWebFinding(store, wu, "nat-n1",
                    "ＮＨＫの科学番組でＡＩの特集を見た", "録画", 3, 85, true, now - 6 * DAY, List.of());
            long coffee = SharedExperienceMemory.recordWatchedVideo(store, wc, "nat-c1",
                    "コーヒーの淹れ方を試した", "朝", 2, 80, true, now - 8 * DAY, List.of());
            long importantPort = SharedExperienceMemory.recordWatchedVideo(store, wp, "nat-p-imp",
                    "港の祭りで花火を見た", "最高の夜景", 5, 95, true, now - 20 * DAY, List.of());
            long noisePort = SharedExperienceMemory.recordWatchedVideo(store, wp, "nat-p-low",
                    "港の祭りで花火を見た 雑なメモ", "あとで読む", 1, 40, false, now - DAY, List.of());
            assertTrue(video > 0 && anime > 0 && web > 0 && fail > 0 && comeback > 0 && success > 0 && pred > 0
                    && outcome > 0 && joke > 0 && opinion > 0 && low > 0 && oldBoss > 0 && recentBoss > 0
                    && nhk > 0 && coffee > 0 && importantPort > 0 && noisePort > 0);

            insertNoise(store.getWritableDatabase(), NOISE, now);
            MemorySearchIndex index = new MemorySearchIndex();
            long tIndex = System.nanoTime();
            try { index.rebuild(store.getWritableDatabase()); }
            finally { index.close(); }
            long indexMs = (System.nanoTime() - tIndex) / 1_000_000L;

            List<EvalCase> cases = new ArrayList<>();
            // Natural Japanese questions (direct)
            cases.add(new EvalCase("direct_natural", "灯台の約束ってどういう場面だったっけ？", wa, video, false, false, "yesterday video"));
            cases.add(new EvalCase("direct_natural", "月の本の最終回ってどんな感じだった？", wm, anime, false, false, ""));
            cases.add(new EvalCase("direct_natural", "宇宙望遠鏡の新発見の記事、何が面白かった？", "", web, false, false, ""));
            cases.add(new EvalCase("direct_natural", "星降るゲームのボス戦で全滅した話", wg, fail, false, false, ""));
            cases.add(new EvalCase("direct_natural", "残りHP1から逆転勝利したの覚えてる？", wg, comeback, false, false, ""));
            cases.add(new EvalCase("direct_natural", "海賊の冒険で伝説の宝箱を開けたのっていつ？", wh, success, false, false, ""));
            cases.add(new EvalCase("direct_natural", "次の話で灯台が再び光るって予想したよね", wa, pred, false, false, "past prediction"));
            cases.add(new EvalCase("direct_natural", "灯台の予想って当たったの、外れたの？", wa, outcome, false, false, "prediction result"));
            cases.add(new EvalCase("direct_natural", "灯台の合図って二人で笑ったやつ", wa, joke, false, false, "shared joke"));
            cases.add(new EvalCase("direct_natural", "灯台の演出について前と今の意見は？", wa, opinion, false, false, "opinion change"));
            cases.add(new EvalCase("direct_natural", "次回は海に行くらしいって話", wm, low, false, true, "low confidence hedge"));
            cases.add(new EvalCase("direct_natural", "港の祭りで見た花火の記録", wp, importantPort, false, false, "importance selection"));
            // Work-title omission / paraphrase (no work filter)
            cases.add(new EvalCase("work_title_omission_paraphrase", "静かな最終回の余韻が残ったアニメ", "", anime, false, false, "title omitted"));
            cases.add(new EvalCase("work_title_omission_paraphrase", "灯台の約束を二人で見届けた動画", "", video, false, false, "title omitted"));
            cases.add(new EvalCase("work_title_omission_paraphrase", "初めて伝説の宝箱を開けたゲーム", "", success, false, false, "paraphrase"));
            cases.add(new EvalCase("work_title_omission_paraphrase", "ボス戦で全滅してしまったゲーム", "", fail, false, false, "paraphrase"));
            cases.add(new EvalCase("work_title_omission_paraphrase", "逆転勝利したボス再戦", "", comeback, false, false, "paraphrase"));
            cases.add(new EvalCase("work_title_omission_paraphrase", "灯台の予想は外れて光らなかった", "", outcome, false, false, "title omitted"));
            cases.add(new EvalCase("work_title_omission_paraphrase", "灯台の合図で二人が笑った思い出", "", joke, false, false, "title omitted"));
            cases.add(new EvalCase("work_title_omission_paraphrase", "月の本で次回は海に行くといううわさ", "", low, false, true, "title mentioned, no filter"));
            // Orthographic variants (NFKC width / punctuation / spaces / katakana-hiragana folding)
            cases.add(new EvalCase("orthographic_variants", "ＮＨＫの科学番組でＡＩの特集を見た", "", nhk, false, false, "full-width query"));
            cases.add(new EvalCase("orthographic_variants", "NHKの科学番組でAI特集", "", nhk, false, false, "half-width query vs full-width memory"));
            cases.add(new EvalCase("orthographic_variants", "こーひーの淹れ方を試した", "", coffee, false, false, "hiragana query vs katakana memory"));
            cases.add(new EvalCase("orthographic_variants", "コーヒーの淹れ方を 試した！？", "", coffee, false, false, "extra spaces/punctuation"));
            cases.add(new EvalCase("orthographic_variants", "灯台の約束！？を二人で見届けた", "", video, false, false, "punctuation"));
            cases.add(new EvalCase("orthographic_variants", "灯台　の　約束", wa, video, false, false, "full-width spaces"));
            cases.add(new EvalCase("orthographic_variants", "星降るアニメの灯台の約束", "", video, false, false, "title mixed into query"));
            cases.add(new EvalCase("orthographic_variants", "月の本の最終回", "", anime, false, false, "title mentioned"));
            cases.add(new EvalCase("orthographic_variants", "宇宙望遠鏡", "", web, false, false, "short partial query"));
            cases.add(new EvalCase("orthographic_variants", "宝箱", "", success, false, false, "single word"));
            // Old vs recent and importance tie-breaking
            cases.add(new EvalCase("old_vs_recent", "冒険日誌で初めてボスを倒した話", wb, oldBoss, false, false, "older distinct event"));
            cases.add(new EvalCase("old_vs_recent", "冒険日誌でボスに再挑戦して負けた話", wb, recentBoss, false, false, "recent distinct event"));
            cases.add(new EvalCase("old_vs_recent", "冒険日誌の竜の谷のボス", wb, recentBoss, false, false, "shared terms, recency tie-break"));
            cases.add(new EvalCase("old_vs_recent", "港の祭りで見た花火の記録", wp, importantPort, false, false, "importance/confidence beats newer low-value memo"));
            // Unknown questions must abstain
            cases.add(new EvalCase("unknown_abstain", "宇宙船の設計図について教えて", "", -1, true, false, ""));
            cases.add(new EvalCase("unknown_abstain", "宇宙船の設計図", "", -1, true, false, ""));
            cases.add(new EvalCase("unknown_abstain", "明日の天気を教えて", "", -1, true, false, ""));
            cases.add(new EvalCase("unknown_abstain", "昨日のあの話って何だったっけ？", "", -1, true, false, "generic question words"));
            cases.add(new EvalCase("unknown_abstain", "新しいゲームのアップデート内容を教えて", "", -1, true, false, ""));
            cases.add(new EvalCase("unknown_abstain", "量子コンピュータの原理", "", -1, true, false, ""));
            // Documented limitation: kanji <-> kana readings are not guessed (abstain instead of fabricating)
            cases.add(new EvalCase("kanji_kana_limitation", "トウダイ", wa, -1, true, false, "no reading dictionary; expected abstain"));

            Map<String, int[]> counts = new LinkedHashMap<>();
            Map<String, int[]> totals = new LinkedHashMap<>();
            JSONArray rows = new JSONArray();
            List<Long> latencies = new ArrayList<>();
            int expectedCases = 0, generalHits = 0, generalTop1 = 0, productHits = 0, productTop1 = 0,
                    baselineHits = 0, abstainCases = 0, generalAbstains = 0, productAbstains = 0,
                    generalFalse = 0, productFalse = 0, hedgeCases = 0, hedgeOk = 0;
            for (int i = 0; i < cases.size(); i++) {
                EvalCase c = cases.get(i);
                String cleaned = SharedExperienceMemory.stripKnownTitles(store, c.query(), c.work());
                SqliteMemorySearch.Filter filter = new SqliteMemorySearch.Filter(c.work(), "", 0L, Long.MAX_VALUE, 0, "");
                long t0 = System.nanoTime();
                List<SqliteMemorySearch.Hit> hits = store.searchMemories(cleaned, filter, 10, true);
                List<SharedExperienceMemory.Recalled> recalled = SharedExperienceMemory.recall(store, c.query(), c.work(), now, 10);
                long elapsed = System.nanoTime() - t0;
                latencies.add(elapsed);
                List<Long> generalIds = new ArrayList<>();
                for (SqliteMemorySearch.Hit h : hits) generalIds.add(h.doc().id);
                List<Long> productIds = new ArrayList<>();
                String productText = "";
                for (SharedExperienceMemory.Recalled r : recalled) {
                    productIds.add(r.memory().id());
                    productText += r.rendered() + "\n";
                }
                List<Long> baselineIds = legacyTop10(store, cleaned, now);
                boolean generalAbstain = generalIds.isEmpty();
                boolean productAbstain = productIds.isEmpty();
                boolean gHit = generalIds.contains(c.expectedId());
                boolean gTop = !generalIds.isEmpty() && generalIds.get(0) == c.expectedId();
                boolean pHit = productIds.contains(c.expectedId());
                boolean pTop = !productIds.isEmpty() && productIds.get(0) == c.expectedId();
                boolean bHit = baselineIds.contains(c.expectedId());
                boolean hedgePresent = productText.contains("はっきりしないが（推測）") || productText.contains("おそらく ");
                JSONObject row = new JSONObject();
                row.put("id", i + 1).put("category", c.category()).put("query", c.query()).put("work_filter", c.work())
                        .put("expected_id", c.expectedId()).put("expect_abstain", c.expectAbstain())
                        .put("general_ids", new JSONArray(generalIds)).put("product_ids", new JSONArray(productIds))
                        .put("baseline_rows500_ids", new JSONArray(baselineIds))
                        .put("general_hit", c.expectAbstain() ? generalAbstain : gHit)
                        .put("product_hit", c.expectAbstain() ? productAbstain : pHit)
                        .put("product_top1", c.expectAbstain() ? productAbstain : pTop)
                        .put("hedge_present", hedgePresent).put("latency_ms", round3(elapsed / 1e6))
                        .put("note", c.note());
                rows.put(row);
                int[] cat = counts.computeIfAbsent(c.category(), k -> new int[8]);
                int[] tot = totals.computeIfAbsent(c.category(), k -> new int[8]);
                tot[0]++;
                cat[0]++;
                if (c.expectAbstain()) {
                    abstainCases++;
                    if (generalAbstain) { generalAbstains++; cat[1]++; }
                    if (productAbstain) { productAbstains++; cat[2]++; }
                    if (!generalAbstain) generalFalse++;
                    if (!productAbstain) productFalse++;
                } else {
                    expectedCases++;
                    if (gHit) { generalHits++; cat[3]++; tot[3]++; }
                    if (gTop) { generalTop1++; cat[4]++; tot[4]++; }
                    if (pHit) { productHits++; cat[5]++; tot[5]++; }
                    if (pTop) { productTop1++; cat[6]++; tot[6]++; }
                    if (bHit) baselineHits++;
                    if (c.hedgeExpected()) { hedgeCases++; if (hedgePresent) { hedgeOk++; cat[7]++; } }
                }
            }
            long[] latSorted = latencies.stream().mapToLong(Long::longValue).sorted().toArray();
            JSONObject metrics = new JSONObject();
            for (var e : counts.entrySet()) {
                int[] c = e.getValue();
                int[] t = totals.get(e.getKey());
                JSONObject o = new JSONObject();
                o.put("cases", t[0]);
                if (t[0] - c[0] > 0) {
                    o.put("hit_latency_ms", round3(percentile(latSorted, 0.5)));
                }
                o.put("general_abstain_correct", c[1]).put("product_abstain_correct", c[2])
                        .put("general_hits", c[3]).put("general_top1", c[4])
                        .put("product_hits", c[5]).put("product_top1", c[6])
                        .put("hedge_ok", c[7]);
                metrics.put(e.getKey(), o);
            }
            JSONObject summary = new JSONObject();
            summary.put("cases", cases.size()).put("expected_memory_cases", expectedCases)
                    .put("abstain_cases", abstainCases)
                    .put("baseline_rows500_recall_at_10", round4(expectedCases == 0 ? 0 : baselineHits / (double) expectedCases))
                    .put("general_hit_rate_at_10", round4(expectedCases == 0 ? 0 : generalHits / (double) expectedCases))
                    .put("general_top1_rate", round4(expectedCases == 0 ? 0 : generalTop1 / (double) expectedCases))
                    .put("product_hit_rate_at_10", round4(expectedCases == 0 ? 0 : productHits / (double) expectedCases))
                    .put("product_top1_rate", round4(expectedCases == 0 ? 0 : productTop1 / (double) expectedCases))
                    .put("general_abstention_accuracy", round4(abstainCases == 0 ? 0 : generalAbstains / (double) abstainCases))
                    .put("product_abstention_accuracy", round4(abstainCases == 0 ? 0 : productAbstains / (double) abstainCases))
                    .put("general_false_grounding", generalFalse).put("product_false_grounding", productFalse)
                    .put("hedge_recall", round4(hedgeCases == 0 ? 0 : hedgeOk / (double) hedgeCases))
                    .put("latency_p50_ms", round3(percentile(latSorted, 0.50)))
                    .put("latency_p95_ms", round3(percentile(latSorted, 0.95)))
                    .put("latency_p99_ms", round3(percentile(latSorted, 0.99)));
            JSONObject root = new JSONObject();
            root.put("schema", "engawa-phase18-natural-search-eval-v1");
            root.put("device", android.os.Build.MODEL + " / Android " + android.os.Build.VERSION.RELEASE);
            root.put("synthetic_memories", NOISE + 17).put("noise_rows", NOISE)
                    .put("index_rebuild_ms", indexMs).put("min_coverage", SqliteMemorySearch.MIN_COVERAGE);
            root.put("notes", "Synthetic Japanese shared experiences + noise; no API/GPU/human/LLM judge. "
                    + "baseline_rows500 = legacy newest-500 candidate window (curated rows fall outside after 6000 noise rows).");
            root.put("summary", summary);
            root.put("categories", metrics);
            root.put("rows", rows);
            File out = write("phase18_natural_search_eval.json", root.toString(2));
            android.util.Log.i("Phase18Eval", "wrote " + out.getAbsolutePath());
            assertTrue("expected memory cases retrieved by durable index", generalHits >= expectedCases * 0.8);
            assertTrue("unknown questions mostly abstain", generalFalse <= 1);
            assertTrue("baseline legacy window loses curated memories", baselineHits <= expectedCases / 4);
        } finally {
            store.close();
        }
    }

    private static File write(String name, String content) throws Exception {
        Context context = InstrumentationRegistry.getInstrumentation().getTargetContext();
        File dir = context.getExternalFilesDir(null);
        if (dir == null) dir = context.getFilesDir();
        File out = new File(dir, name);
        try (FileOutputStream fos = new FileOutputStream(out)) {
            fos.write(content.getBytes(StandardCharsets.UTF_8));
        }
        return out;
    }

    private static final long DAY = 86_400_000L;
    private static double round3(double v) { return Math.round(v * 1000) / 1000.0; }
}

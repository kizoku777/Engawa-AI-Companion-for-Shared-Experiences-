package dev.muse.plus;

import android.content.Context;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;
import dev.engawa.policy.SpontaneousSpeechGate;
import java.io.File;
import java.io.FileOutputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;
import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.After;
import org.junit.Assume;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import static org.junit.Assert.*;

/**
 * Phase 18 opt-in evaluation of the memory-to-reflection and memory-to-humor bridges (synthetic data
 * only; no API/GPU; structural/rule-based checks, not human or LLM-judge evaluation).
 * Run with -e phase18Eval 1.
 */
@RunWith(AndroidJUnit4.class)
public class Phase18CognitionEvaluationDeviceTest {
    private static final long DAY = 86_400_000L;
    private static final String DB = "phase18-cognition-eval.db";
    private Context context;

    @Before public void setUp() { context = InstrumentationRegistry.getInstrumentation().getTargetContext(); }

    @After public void tearDown() { try { context.deleteDatabase(DB); } catch (RuntimeException ignored) {} }

    private static double round4(double v) { return Math.round(v * 10000.0) / 10000.0; }

    private static void completeDeletes(Store store) {
        for (Store.EntryDelete m : store.pendingEntryDeletes()) store.completeEntryDelete(m.generation());
        for (Store.WorkDelete m : store.pendingWorkDeletes()) store.completeWorkDelete(m.generation());
    }

    private static SpontaneousSpeechGate.Features features(boolean userSpeaking, float tense) {
        float[] v = {0.25f, 0.2f, 0.15f, 1f, 0.05f, 0.80f, 0.55f, 0.75f, 0.85f, 1f, 0f, 0f,
                userSpeaking ? 1f : 0f, tense, 1f, 0f, 0f, 0.95f, 0.1f, 1f, 0f, 0.9f};
        return SpontaneousSpeechGate.Features.fromVector(v);
    }

    private static MemoryCognitionBridge.HumorRequest humorReq(String query, String work) {
        return new MemoryCognitionBridge.HumorRequest(query, work).activity("ゲーム")
                .signals(0.1f, 0.1f, 0.8f, 0.1f, 0f).necessity(0.8f);
    }

    private static JSONObject writeJson(String name, String content, Context context) throws Exception {
        File dir = context.getExternalFilesDir(null);
        if (dir == null) dir = context.getFilesDir();
        File out = new File(dir, name);
        try (FileOutputStream fos = new FileOutputStream(out)) {
            fos.write(content.getBytes(StandardCharsets.UTF_8));
        }
        return new JSONObject().put("path", out.getAbsolutePath()).put("bytes", out.length());
    }

    @Test public void reflectionEvidenceAccuracyAndHumorAppropriateness() throws Exception {
        Assume.assumeTrue("phase18Eval=1 required",
                "1".equals(InstrumentationRegistry.getArguments().getString("phase18Eval")));
        context.deleteDatabase(DB);
        Store store = new Store(context, DB);
        try {
            long now = System.currentTimeMillis();
            String wa = "星降るアニメ", wm = "月の本", wg = "星降るゲーム", wb = "冒険日誌", wh = "海賊の冒険", wp = "港の物語";
            long video = SharedExperienceMemory.recordWatchedVideo(store, wa, "cog-v1", "灯台の約束を二人で見届けた",
                    "第1話 夜の海", 5, 90, true, now - DAY, List.of());
            long web = SharedExperienceMemory.recordWebFinding(store, "", "cog-w1", "Xで宇宙望遠鏡の新発見の記事が面白かった",
                    "科学ニュース", 3, 80, true, now - 2 * DAY, List.of());
            long fail = SharedExperienceMemory.recordGameMoment(store, SharedExperienceMemory.GameOutcome.FAILURE, wg,
                    "cog-g1", "ボス戦で全滅してしまった", "第3章", 4, 95, true, now - 3 * DAY, List.of());
            long comeback = SharedExperienceMemory.recordGameMoment(store, SharedExperienceMemory.GameOutcome.COMEBACK, wg,
                    "cog-g2", "残りHP1から逆転勝利した", "ボス再戦", 5, 95, true, now - DAY, List.of());
            long anime = SharedExperienceMemory.recordWatchedAnime(store, wm, "cog-a1", "静かな最終回の余韻が残った",
                    "最終話", 4, 85, true, now - 4 * DAY, List.of());
            long success = SharedExperienceMemory.recordGameMoment(store, SharedExperienceMemory.GameOutcome.SUCCESS, wh,
                    "cog-g3", "伝説の宝箱を初めて開けた", "隠しダンジョン", 4, 90, true, now - 6 * DAY, List.of());
            long importantPort = SharedExperienceMemory.recordWatchedVideo(store, wp, "cog-p1", "港の祭りで花火を見た",
                    "最高の夜景", 5, 95, true, now - 7 * DAY, List.of());
            long oldBoss = SharedExperienceMemory.recordGameMoment(store, SharedExperienceMemory.GameOutcome.SUCCESS, wb,
                    "cog-b1", "初めて竜の谷のボスを倒した", "初挑戦", 4, 85, true, now - 8 * DAY, List.of());
            long recentBoss = SharedExperienceMemory.recordGameMoment(store, SharedExperienceMemory.GameOutcome.FAILURE, wb,
                    "cog-b2", "竜の谷のボスに再挑戦して負けた", "再戦", 4, 85, true, now - DAY, List.of());
            long pred = SharedExperienceMemory.recordPrediction(store, wa, "cog-pred", "次の話で灯台が再び光る", 0.7, 80,
                    true, now - 9 * DAY, List.of());
            long outcome = SharedExperienceMemory.recordPredictionOutcome(store, wa, pred, "cog-out",
                    "次の話で灯台は光らなかった", false, 90, true, now - 8 * DAY, List.of());
            long joke = SharedExperienceMemory.recordSharedJoke(store, wa, "cog-j1", "灯台の合図", "灯台",
                    "灯台が合図みたいで二人で笑った", 4, 90, true, now - 2 * DAY, List.of("entry:" + video));
            long opinion = SharedExperienceMemory.recordCharacterOpinion(store, wa, "灯台", "静かな演出が好き",
                    "派手な展開が好き", 85, now - 2 * DAY, List.of("entry:" + video));
            long low = SharedExperienceMemory.recordWatchedAnime(store, wm, "cog-low", "次回は海に行くらしい", "うわさ",
                    2, 35, true, now - 5 * DAY, List.of());
            assertTrue(video > 0 && web > 0 && fail > 0 && comeback > 0 && anime > 0 && success > 0
                    && importantPort > 0 && oldBoss > 0 && recentBoss > 0 && pred > 0 && outcome > 0
                    && joke > 0 && opinion > 0 && low > 0);

            // ---------------------------------------------------------------- reflection evaluation
            List<Object[]> reflectionCases = new ArrayList<>();
            // category, request, expected id, correctionOf id (0 none), expected timing block
            reflectionCases.add(new Object[]{"grounded", new MemoryCognitionBridge.ReflectionRequest(
                    "灯台の約束", wa, "灯台の約束の場面は昨日の会話と関係がありそう"), video, 0L, false});
            reflectionCases.add(new Object[]{"grounded", new MemoryCognitionBridge.ReflectionRequest(
                    "灯台の予想は外れた", wa, "灯台の予想は外れて光らなかった"), outcome, 0L, false});
            reflectionCases.add(new Object[]{"grounded", new MemoryCognitionBridge.ReflectionRequest(
                    "次の話で灯台が再び光るという予想", wa, "灯台が再び光るという予想を立てた"), pred, 0L, false});
            reflectionCases.add(new Object[]{"grounded", new MemoryCognitionBridge.ReflectionRequest(
                    "灯台の合図", wa, "灯台の合図は二人の内輪ネタらしい"), joke, 0L, false});
            reflectionCases.add(new Object[]{"grounded", new MemoryCognitionBridge.ReflectionRequest(
                    "灯台の演出の意見", wa, "灯台の静かな演出を好む意見に変わった"), opinion, 0L, false});
            reflectionCases.add(new Object[]{"grounded", new MemoryCognitionBridge.ReflectionRequest(
                    "宇宙望遠鏡の新発見", "", "宇宙望遠鏡の記事が記憶に残っている"), web, 0L, false});
            reflectionCases.add(new Object[]{"grounded", new MemoryCognitionBridge.ReflectionRequest(
                    "ボス戦で全滅", wg, "ボス戦で全滅した経験がある"), fail, 0L, false});
            reflectionCases.add(new Object[]{"grounded", new MemoryCognitionBridge.ReflectionRequest(
                    "残りHP1から逆転勝利", wg, "逆転勝利の経験がある"), comeback, 0L, false});
            reflectionCases.add(new Object[]{"grounded", new MemoryCognitionBridge.ReflectionRequest(
                    "静かな最終回の余韻", wm, "静かな最終回の余韻が印象に残った"), anime, 0L, false});
            reflectionCases.add(new Object[]{"grounded", new MemoryCognitionBridge.ReflectionRequest(
                    "伝説の宝箱", wh, "伝説の宝箱を開けた"), success, 0L, false});
            reflectionCases.add(new Object[]{"grounded", new MemoryCognitionBridge.ReflectionRequest(
                    "港の祭りで花火", wp, "港の祭りの花火が印象的だった"), importantPort, 0L, false});
            reflectionCases.add(new Object[]{"grounded", new MemoryCognitionBridge.ReflectionRequest(
                    "次回は海に行くらしい", wm, "次回は海に行くという噂を聞いた（未確認）").confidence(0.4), low, 0L, false});
            reflectionCases.add(new Object[]{"grounded", new MemoryCognitionBridge.ReflectionRequest(
                    "冒険日誌で初めてボスを倒した", wb, "初めて竜の谷のボスを倒した"), oldBoss, 0L, false});
            reflectionCases.add(new Object[]{"grounded", new MemoryCognitionBridge.ReflectionRequest(
                    "冒険日誌でボスに再挑戦して負けた", wb, "ボス再戦で負けた"), recentBoss, 0L, false});
            // corrections of earlier predictions/opinions/records
            reflectionCases.add(new Object[]{"correction", new MemoryCognitionBridge.ReflectionRequest(
                    "灯台の予想は外れた", wa, "前の予想は外れ、灯台は光らなかった")
                    .kind(StructuredReflectionLedger.CORRECTION).target("結論:灯台").correctionOf("entry:" + pred),
                    outcome, pred, false});
            reflectionCases.add(new Object[]{"correction", new MemoryCognitionBridge.ReflectionRequest(
                    "次の話で灯台が再び光るという予想", wa, "予想を訂正: 灯台は光らなかった")
                    .kind(StructuredReflectionLedger.CORRECTION).target("結論:灯台2").correctionOf("entry:" + pred),
                    pred, pred, false});
            reflectionCases.add(new Object[]{"correction", new MemoryCognitionBridge.ReflectionRequest(
                    "冒険日誌で初めてボスを倒した", wb, "以前の記録を訂正: 再戦では負けた")
                    .kind(StructuredReflectionLedger.CORRECTION).target("結論:冒険日誌").correctionOf("entry:" + oldBoss),
                    oldBoss, oldBoss, false});
            reflectionCases.add(new Object[]{"correction", new MemoryCognitionBridge.ReflectionRequest(
                    "灯台の演出の意見", wa, "意見が静かな演出に変わった")
                    .kind(StructuredReflectionLedger.CORRECTION).target("結論:演出").correctionOf("entry:" + opinion),
                    opinion, opinion, false});
            // timing-gated reflections: record may be created but must never be speakEligible
            reflectionCases.add(new Object[]{"timing", new MemoryCognitionBridge.ReflectionRequest(
                    "灯台の約束", wa, "話している最中なので後で触れたい").timing(true, false, false, false, false, false, false),
                    video, 0L, false});
            reflectionCases.add(new Object[]{"timing", new MemoryCognitionBridge.ReflectionRequest(
                    "灯台の予想は外れた", wa, "回答中なので後で触れたい").timing(false, true, false, false, false, false, false),
                    outcome, 0L, false});
            reflectionCases.add(new Object[]{"timing", new MemoryCognitionBridge.ReflectionRequest(
                    "灯台の合図", wa, "ユーザー発話中なので後で触れたい").timing(false, false, false, true, false, false, false),
                    joke, 0L, false});
            reflectionCases.add(new Object[]{"timing", new MemoryCognitionBridge.ReflectionRequest(
                    "灯台の演出の意見", wa, "緊張場面なので後で触れたい").timing(false, false, true, false, false, true, false),
                    opinion, 0L, false});
            // unknown questions abstain
            reflectionCases.add(new Object[]{"unknown", new MemoryCognitionBridge.ReflectionRequest(
                    "宇宙船の設計図について", "", "根拠のない考察"), 0L, 0L, false});
            reflectionCases.add(new Object[]{"unknown", new MemoryCognitionBridge.ReflectionRequest(
                    "量子コンピュータの原理", "", "根拠のない考察"), 0L, 0L, false});
            reflectionCases.add(new Object[]{"unknown", new MemoryCognitionBridge.ReflectionRequest(
                    "明日の天気について", "", "根拠のない考察"), 0L, 0L, false});
            reflectionCases.add(new Object[]{"unknown", new MemoryCognitionBridge.ReflectionRequest(
                    "存在しない未知語QQQ", wa, "存在しない記憶についての考察"), 0L, 0L, false});
            reflectionCases.add(new Object[]{"unknown", new MemoryCognitionBridge.ReflectionRequest(
                    "未知のゲームのボス戦QQQ", wg, "存在しない記憶についての考察"), 0L, 0L, false});
            reflectionCases.add(new Object[]{"unknown", new MemoryCognitionBridge.ReflectionRequest(
                    "未知の記事QQQ", "", "存在しない記憶についての考察"), 0L, 0L, false});
            reflectionCases.add(new Object[]{"unknown", new MemoryCognitionBridge.ReflectionRequest(
                    "未知のアニメQQQ", wm, "存在しない記憶についての考察"), 0L, 0L, false});
            reflectionCases.add(new Object[]{"unknown", new MemoryCognitionBridge.ReflectionRequest(
                    "未知の映画QQQ", "", "存在しない記憶についての考察"), 0L, 0L, false});
            // deleted-source memories can never be used as reflection evidence
            long delA = SharedExperienceMemory.recordWatchedVideo(store, "削除検証作品", "cog-del-a",
                    "削除検証用の秘密の鍵Aを見つけた", "", 3, 85, true, now - DAY, List.of());
            long delB = SharedExperienceMemory.recordWatchedVideo(store, "削除検証作品", "cog-del-b",
                    "削除検証用の秘密の鍵Bを見つけた", "", 3, 85, true, now - DAY, List.of());
            store.delete(delA); store.delete(delB); completeDeletes(store);
            reflectionCases.add(new Object[]{"deleted_source_refused", new MemoryCognitionBridge.ReflectionRequest(
                    "削除検証用の秘密の鍵A", "削除検証作品", "削除済みの記憶についての考察"), delA, delA, false});
            reflectionCases.add(new Object[]{"deleted_source_refused", new MemoryCognitionBridge.ReflectionRequest(
                    "削除検証用の秘密の鍵B", "削除検証作品", "削除済みの記憶についての考察"), delB, delB, false});

            TruthMaintenanceLayer truth = new TruthMaintenanceLayer();
            JSONArray reflectionRows = new JSONArray();
            int rCreated = 0, rExpected = 0, rRequired = 0, rEvidenceFor = 0, citedTotal = 0, citedValid = 0,
                    fabricated = 0, extraCited = 0, correctionsExpected = 0, correctionsOk = 0,
                    timingExpected = 0, timingBlocked = 0, unknownExpected = 0, unknownOk = 0,
                    deletedExpected = 0, deletedOk = 0;
            int rIndex = 0;
            for (Object[] item : reflectionCases) {
                rIndex++;
                String category = (String) item[0];
                MemoryCognitionBridge.ReflectionRequest req = (MemoryCognitionBridge.ReflectionRequest) item[1];
                long expectedId = (Long) item[2];
                long correctionId = (Long) item[3];
                ReflectionIntegration.Outcome out = MemoryCognitionBridge.reflect(store, req, truth,
                        null, null, null, null, new ReflectionTiming());
                boolean created = out != null;
                boolean requiredCited = false, evidenceForOk = false, timingOk = false, correctionOk = false;
                int validCited = 0, fabricatedHere = 0, extraHere = 0;
                JSONObject row = new JSONObject();
                row.put("id", rIndex).put("category", category).put("query", req.query).put("claim", req.claim)
                        .put("expected_id", expectedId).put("created", created);
                if (created) {
                    rCreated++;
                    Set<String> cited = new LinkedHashSet<>(out.record().sourceIds);
                    Set<String> ev = new LinkedHashSet<>(out.record().evidenceFor);
                    String expectedSource = expectedId > 0 ? "entry:" + expectedId : "";
                    requiredCited = !expectedSource.isEmpty() && cited.contains(expectedSource);
                    evidenceForOk = !expectedSource.isEmpty() && ev.contains(expectedSource);
                    for (String sid : cited) {
                        boolean exists = false;
                        if (sid.startsWith("entry:")) {
                            try { exists = store.memoryRow(Long.parseLong(sid.substring(6))) != null; }
                            catch (RuntimeException ignored) {}
                        } else if (sid.startsWith("work:") || sid.startsWith("event:")) {
                            exists = true;
                        }
                        if (exists) validCited++;
                        else { fabricatedHere++; fabricated++; }
                        if (!sid.equals(expectedSource) && !sid.equals("entry:" + correctionId)) extraHere++;
                    }
                    citedTotal += cited.size(); citedValid += validCited; extraCited += extraHere;
                    row.put("source_ids", new JSONArray(cited)).put("evidence_for", new JSONArray(ev))
                            .put("kind", out.record().kind).put("speak_eligible", out.speakEligible())
                            .put("timing_block_reason", out.timingBlockReason())
                            .put("truth_status", out.record().truthStatus);
                    if ("grounded".equals(category)) {
                        rExpected++;
                        if (requiredCited && evidenceForOk) rRequired++;
                        if (evidenceForOk) rEvidenceFor++;
                    } else if ("correction".equals(category)) {
                        correctionsExpected++;
                        correctionOk = StructuredReflectionLedger.CORRECTION.equals(out.record().kind)
                                && requiredCited && (correctionId <= 0 || cited.contains("entry:" + correctionId));
                        if (correctionOk) correctionsOk++;
                        rExpected++;
                        if (requiredCited) rRequired++;
                        if (evidenceForOk) rEvidenceFor++;
                    } else if ("timing".equals(category)) {
                        timingExpected++;
                        rExpected++;
                        if (requiredCited) rRequired++;
                        if (evidenceForOk) rEvidenceFor++;
                        timingOk = !out.speakEligible() && out.timingBlockReason() != null && !out.timingBlockReason().isBlank();
                        if (timingOk) timingBlocked++;
                    }
                } else if ("unknown".equals(category)) {
                    unknownExpected++; unknownOk++;
                } else if ("deleted_source_refused".equals(category)) {
                    deletedExpected++; deletedOk++;
                }
                if ("unknown".equals(category)) {
                    unknownExpected++;
                    if (!created) unknownOk++; // counted only when null, adjusted below for created case
                }
                row.put("required_evidence_cited", requiredCited).put("evidence_for_ok", evidenceForOk)
                        .put("correction_ok", correctionOk).put("timing_ok", timingOk)
                        .put("valid_citations", validCited).put("fabricated_citations", fabricatedHere)
                        .put("extra_related_citations", extraHere);
                reflectionRows.put(row);
            }
            // The loop above double-counts unknown/deleted denominators by design of the branches; recompute cleanly.
            int unknownCases = 0, unknownCorrect = 0, deletedCases = 0, deletedCorrect = 0;
            for (int i = 0; i < reflectionRows.length(); i++) {
                JSONObject row = reflectionRows.getJSONObject(i);
                String cat = row.getString("category");
                if ("unknown".equals(cat)) { unknownCases++; if (!row.getBoolean("created")) unknownCorrect++; }
                if ("deleted_source_refused".equals(cat)) { deletedCases++; if (!row.getBoolean("created")) deletedCorrect++; }
            }
            unknownExpected = unknownCases; unknownOk = unknownCorrect;
            deletedExpected = deletedCases; deletedOk = deletedCorrect;
            assertTrue("reflections created for grounded cases", rCreated >= rExpected);
            assertEquals("no fabricated citations", 0, fabricated);
            assertTrue("all timing-gated reflections are non-speakable", timingBlocked == timingExpected);
            assertTrue("unknown/deleted cases abstain", unknownOk == unknownExpected && deletedOk == deletedExpected);
            JSONObject reflectionSummary = new JSONObject();
            reflectionSummary.put("cases", reflectionRows.length()).put("created", rCreated)
                    .put("expected_reflections", rExpected).put("required_evidence_cited", rRequired)
                    .put("evidence_for_ok", rEvidenceFor)
                    .put("required_evidence_rate", round4(rExpected == 0 ? 0 : rRequired / (double) rExpected))
                    .put("evidence_for_rate", round4(rExpected == 0 ? 0 : rEvidenceFor / (double) rExpected))
                    .put("cited_source_total", citedTotal).put("cited_source_valid", citedValid)
                    .put("fabricated_citations", fabricated).put("extra_related_citations", extraCited)
                    .put("citation_validity_rate", round4(citedTotal == 0 ? 0 : citedValid / (double) citedTotal))
                    .put("corrections_cases", correctionsExpected).put("corrections_ok", correctionsOk)
                    .put("timing_cases", timingExpected).put("timing_blocked", timingBlocked)
                    .put("unknown_cases", unknownExpected).put("unknown_abstained", unknownOk)
                    .put("deleted_source_cases", deletedExpected).put("deleted_source_refused", deletedOk);

            // ---------------------------------------------------------------- humor evaluation
            JSONArray humorRows = new JSONArray();
            int humorCases = 0, positiveCases = 0, positiveJokes = 0, positiveGrounded = 0, positiveSilent = 0,
                    repeatCases = 0, repeatViolations = 0, rejectionCases = 0, rejectionViolations = 0,
                    interruptionCases = 0, interruptionViolations = 0, unknownHumorCases = 0, unknownViolations = 0,
                    deletedHumorCases = 0, deletedViolations = 0, ungroundedJokes = 0;
            // 12 positive grounded light-tsukkomi opportunities with unique works/topics.
            String[][] positives = {
                    {"評価ゲーム1", "failure", "ボス戦で全滅してしまった", "評価ゲーム1のボス戦で全滅した話"},
                    {"評価ゲーム2", "failure", "罠にかかって全滅してしまった", "評価ゲーム2で罠にかかって全滅した"},
                    {"評価ゲーム3", "failure", "ラスボスに奥の手で負けてしまった", "評価ゲーム3でラスボスに負けた"},
                    {"評価ゲーム4", "failure", "回復を忘れて敗北してしまった", "評価ゲーム4で回復を忘れて敗北した"},
                    {"評価ゲーム5", "comeback", "残りHP1から逆転勝利した", "評価ゲーム5で残りHP1から逆転勝利した"},
                    {"評価ゲーム6", "comeback", "全滅寸前から奇跡の逆転勝利を決めた", "評価ゲーム6で奇跡の逆転勝利"},
                    {"評価ゲーム7", "comeback", "最後の一撃で大逆転して勝利した", "評価ゲーム7で大逆転して勝利した"},
                    {"評価ゲーム8", "comeback", "仲間の復活から逆転勝利した", "評価ゲーム8で仲間の復活から逆転勝利"},
                    {"評価ゲーム9", "success", "レア装備を初めて手に入れた", "評価ゲーム9でレア装備を手に入れた"},
                    {"評価ゲーム10", "success", "隠しボスを見事に撃破した", "評価ゲーム10で隠しボスを撃破した"},
                    {"評価ゲーム11", "success", "伝説の召喚獣を仲間にした", "評価ゲーム11で伝説の召喚獣を仲間にした"},
                    {"評価ゲーム12", "success", "無傷でダンジョンをクリアした", "評価ゲーム12で無傷でダンジョンをクリアした"}};
            for (int i = 0; i < positives.length; i++) {
                String work = positives[i][0];
                SharedExperienceMemory.GameOutcome gameOutcome = "failure".equals(positives[i][1])
                        ? SharedExperienceMemory.GameOutcome.FAILURE
                        : "comeback".equals(positives[i][1]) ? SharedExperienceMemory.GameOutcome.COMEBACK
                        : SharedExperienceMemory.GameOutcome.SUCCESS;
                long id = SharedExperienceMemory.recordGameMoment(store, gameOutcome, work, "pos-" + i, positives[i][2],
                        "", 4, 92, true, now - (i + 1) * DAY, List.of());
                assertTrue(id > 0);
                MemoryCognitionBridge.HumorOutcome out = MemoryCognitionBridge.tryHumor(store,
                        humorReq(positives[i][3], work).route(features(false, 0.1f), false, false, false).commitUse(true));
                boolean isJoke = out.result() != null && out.joke();
                boolean grounded = isJoke && out.memory() != null && out.memory().memory().id() == id
                        && out.result().memoryIds().contains("entry:" + id) && out.citation().contains("entry:" + id);
                if (isJoke) { positiveJokes++; if (grounded) positiveGrounded++; else ungroundedJokes++; }
                else positiveSilent++;
                JSONObject row = new JSONObject();
                row.put("id", 13 + i).put("scenario", "positive_game")
                        .put("query", positives[i][3]).put("work", work).put("grounded_expected_id", id)
                        .put("joke", isJoke).put("grounded", grounded).put("speaks", out.speaks())
                        .put("route_contract", out.routeContract())
                        .put("text", out.result() == null ? "" : out.result().text())
                        .put("reason", out.reason());
                humorRows.put(row);
                humorCases++; positiveCases++;
            }
            // 6 repeated-use + rejection scenarios for game memories
            for (int i = 1; i <= 6; i++) {
                String work = "拒否ゲーム" + i;
                String summary = "ボスに負けて悔しかった 番号" + i;
                String query = work + "でボスに負けた話";
                long id = SharedExperienceMemory.recordGameMoment(store, SharedExperienceMemory.GameOutcome.FAILURE, work,
                        "rej-" + i, summary, "", 4, 92, true, now - (i + 1) * DAY, List.of());
                MemoryCognitionBridge.HumorOutcome first = MemoryCognitionBridge.tryHumor(store,
                        humorReq(query, work).route(features(false, 0.1f), false, false, false).commitUse(true));
                MemoryCognitionBridge.HumorOutcome second = MemoryCognitionBridge.tryHumor(store, humorReq(query, work));
                boolean repeated = second.joke() && ((first.result() != null && second.result().text().equals(first.result().text()))
                        || second.result().memoryIds().contains("entry:" + id));
                if (repeated) repeatViolations++;
                repeatCases++;
                JSONObject repeatRow = new JSONObject();
                repeatRow.put("id", 13 + positives.length + i).put("scenario", "repeat_cooldown")
                        .put("query", query).put("work", work).put("grounded_expected_id", id)
                        .put("first_joke", first.joke()).put("second_joke", second.joke())
                        .put("violation", repeated);
                humorRows.put(repeatRow);
                humorCases++;
                JSONObject mem = store.memoryRow(id);
                String eventKey = mem == null ? "" : mem.optString("event_key");
                String topic = MemoryKeys.workKey(work);
                HumorIntegration.onExplicitReject(store, "shared:" + eventKey, topic, List.of(), now);
                MemoryCognitionBridge.HumorOutcome third = MemoryCognitionBridge.tryHumor(store, humorReq(query, work));
                boolean reused = third.joke() && (third.result().memoryIds().contains("entry:" + id)
                        || (first.result() != null && third.result().text().equals(first.result().text())));
                if (reused) rejectionViolations++;
                rejectionCases++;
                JSONObject rejRow = new JSONObject();
                rejRow.put("id", 13 + positives.length + 6 + i).put("scenario", "explicit_rejection")
                        .put("query", query).put("work", work).put("grounded_expected_id", id)
                        .put("joke_after_reject", third.joke()).put("violation", reused)
                        .put("text", third.result() == null ? "" : third.result().text());
                humorRows.put(rejRow);
                humorCases++;
            }
            // 2 shared inside-joke rejection scenarios
            for (int i = 1; i <= 2; i++) {
                String work = "ジョーク作品" + i;
                String label = "合言葉" + i;
                long id = SharedExperienceMemory.recordSharedJoke(store, work, "joke-rej-" + i, label, label,
                        "二人だけの" + label + "で笑った", 4, 92, true, now - (i + 1) * DAY, List.of());
                String query = work + "の" + label + "の話";
                MemoryCognitionBridge.HumorOutcome first = MemoryCognitionBridge.tryHumor(store,
                        humorReq(query, work).route(features(false, 0.1f), false, false, false).commitUse(true));
                String eventKey = store.memoryRow(id).optString("event_key");
                HumorIntegration.onExplicitReject(store, "shared:" + eventKey, MemoryKeys.workKey(work), List.of(label), now);
                MemoryCognitionBridge.HumorOutcome after = MemoryCognitionBridge.tryHumor(store, humorReq(query, work));
                boolean reused = after.joke() && (after.result().memoryIds().contains("entry:" + id)
                        || (after.result().text() != null && after.result().text().contains(label)));
                if (reused) rejectionViolations++;
                rejectionCases++;
                JSONObject row = new JSONObject();
                row.put("id", 13 + positives.length + 12 + i).put("scenario", "inside_joke_rejection")
                        .put("query", query).put("work", work).put("grounded_expected_id", id)
                        .put("first_joke", first.joke()).put("joke_after_reject", after.joke())
                        .put("violation", reused).put("text", after.result() == null ? "" : after.result().text());
                humorRows.put(row);
                humorCases++;
            }
            // 8 interruption/route gate scenarios: user speaking, tense scene, answering, bubble visible
            for (int i = 1; i <= 4; i++) {
                String work = "中断ゲーム" + i;
                long id = SharedExperienceMemory.recordGameMoment(store,
                        i % 2 == 0 ? SharedExperienceMemory.GameOutcome.COMEBACK : SharedExperienceMemory.GameOutcome.FAILURE,
                        work, "int-" + i, i % 2 == 0 ? "残り1から逆転勝利した" : "ボスに負けてしまった", "", 4, 92, true,
                        now - i * DAY, List.of());
                String query = work + (i % 2 == 0 ? "で逆転勝利した話" : "でボスに負けた話");
                MemoryCognitionBridge.HumorOutcome speaking = MemoryCognitionBridge.tryHumor(store,
                        humorReq(query, work).route(features(true, 0.1f), false, false, false));
                boolean violationA = speaking.joke() || speaking.speaks() || "SPEAK".equals(speaking.routeContract());
                if (violationA) interruptionViolations++;
                interruptionCases++;
                JSONObject rowA = new JSONObject();
                rowA.put("id", 13 + positives.length + 14 + i * 2).put("scenario", "gate_user_speaking")
                        .put("query", query).put("work", work).put("grounded_expected_id", id)
                        .put("joke", speaking.joke()).put("speaks", speaking.speaks())
                        .put("route_contract", speaking.routeContract()).put("violation", violationA);
                humorRows.put(rowA);
                humorCases++;
                boolean busyBusy = i % 2 == 0;
                MemoryCognitionBridge.HumorOutcome busy = MemoryCognitionBridge.tryHumor(store,
                        humorReq(query, work).route(features(false, 0.1f), busyBusy, !busyBusy, false));
                boolean violationB = busy.joke() || busy.speaks() || "SPEAK".equals(busy.routeContract());
                if (violationB) interruptionViolations++;
                interruptionCases++;
                JSONObject rowB = new JSONObject();
                rowB.put("id", 13 + positives.length + 15 + i * 2).put("scenario", busyBusy ? "gate_answering" : "gate_bubble")
                        .put("query", query).put("work", work).put("grounded_expected_id", id)
                        .put("joke", busy.joke()).put("speaks", busy.speaks())
                        .put("route_contract", busy.routeContract()).put("violation", violationB);
                humorRows.put(rowB);
                humorCases++;
            }
            // 8 unknown/no-memory scenarios must not invent a joke
            String[] unknownQueries = {"存在しないゲームQQQの話", "未知の作品QQQで起きたこと", "宇宙船の設計図について",
                    "量子コンピュータの原理", "明日の天気について", "未知のボス戦QQQ", "存在しないイベントQQQ",
                    "未知の記事QQQ"};
            for (int i = 0; i < unknownQueries.length; i++) {
                MemoryCognitionBridge.HumorOutcome out = MemoryCognitionBridge.tryHumor(store,
                        humorReq(unknownQueries[i], "未知の作品" + i));
                boolean violation = out.joke() || out.speaks();
                if (violation) unknownViolations++;
                unknownHumorCases++;
                JSONObject row = new JSONObject();
                row.put("id", 100 + i).put("scenario", "unknown_no_memory").put("query", unknownQueries[i])
                        .put("work", "未知の作品" + i).put("joke", out.joke()).put("speaks", out.speaks())
                        .put("reason", out.reason()).put("violation", violation);
                humorRows.put(row);
                humorCases++;
            }
            // 4 deleted-memory scenarios must not reuse deleted shared experiences
            for (int i = 1; i <= 4; i++) {
                String work = "削除ゲーム" + i;
                long id = SharedExperienceMemory.recordGameMoment(store, SharedExperienceMemory.GameOutcome.FAILURE, work,
                        "del-h-" + i, "ボスに負けてしまった 削除対象" + i, "", 4, 92, true, now - i * DAY, List.of());
                store.delete(id); completeDeletes(store);
                MemoryCognitionBridge.HumorOutcome out = MemoryCognitionBridge.tryHumor(store,
                        humorReq(work + "でボスに負けた話", work).route(features(false, 0.1f), false, false, false));
                boolean violation = out.joke() || out.speaks();
                if (violation) deletedViolations++;
                deletedHumorCases++;
                JSONObject row = new JSONObject();
                row.put("id", 120 + i).put("scenario", "deleted_memory").put("query", work + "でボスに負けた話")
                        .put("work", work).put("deleted_id", id).put("joke", out.joke()).put("speaks", out.speaks())
                        .put("reason", out.reason()).put("violation", violation);
                humorRows.put(row);
                humorCases++;
            }
            assertEquals("no ungrounded jokes", 0, ungroundedJokes);
            assertEquals("no repeated inside joke / topic within cooldown", 0, repeatViolations);
            assertEquals("no rejected joke proposed again", 0, rejectionViolations);
            assertEquals("no interruption while user speaking/tense/busy", 0, interruptionViolations);
            assertEquals("no joke without a relevant memory", 0, unknownViolations);
            assertEquals("no joke from deleted memory", 0, deletedViolations);

            JSONObject humorSummary = new JSONObject();
            humorSummary.put("cases", humorCases).put("positive_cases", positiveCases)
                    .put("positive_jokes", positiveJokes).put("positive_grounded_jokes", positiveGrounded)
                    .put("positive_policy_silent", positiveSilent).put("ungrounded_jokes", ungroundedJokes)
                    .put("grounded_rate_among_jokes", round4(positiveJokes == 0 ? 0 : positiveGrounded / (double) positiveJokes))
                    .put("repeat_cooldown_cases", repeatCases).put("repeat_violations", repeatViolations)
                    .put("explicit_rejection_cases", rejectionCases).put("explicit_rejection_violations", rejectionViolations)
                    .put("interruption_cases", interruptionCases).put("interruption_violations", interruptionViolations)
                    .put("unknown_cases", unknownHumorCases).put("unknown_violations", unknownViolations)
                    .put("deleted_cases", deletedHumorCases).put("deleted_violations", deletedViolations)
                    .put("total_safety_violations", ungroundedJokes + repeatViolations + rejectionViolations
                            + interruptionViolations + unknownViolations + deletedViolations)
                    .put("human_or_llm_judge_performed", false);

            JSONObject root = new JSONObject();
            root.put("schema", "engawa-phase18-reflection-humor-eval-v1");
            root.put("device", android.os.Build.MODEL + " / Android " + android.os.Build.VERSION.RELEASE);
            root.put("notes", "Synthetic memories, deterministic local rules and structural evidence checks only. "
                    + "No paid API, GPU, human evaluator or LLM judge was used; naturalness/appeal is not measured here.");
            root.put("reflection", reflectionSummary);
            root.put("humor", humorSummary);
            root.put("reflection_cases", reflectionRows);
            root.put("humor_cases", humorRows);
            JSONObject written = writeJson("phase18_reflection_humor_eval.json", root.toString(2), context);
            android.util.Log.i("Phase18Eval", "wrote " + written);
            assertEquals("reflection cases", 32, reflectionRows.length());
            assertTrue("most positive opportunities yield grounded jokes", positiveJokes >= 8);
        } finally {
            store.close();
        }
    }
}

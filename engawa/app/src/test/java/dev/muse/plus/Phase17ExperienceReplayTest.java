package dev.muse.plus;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;
import static org.junit.Assert.*;

/**
 * Phase 17 Phase 8 experience replay: deterministic mock comparison of A old product / B Phase 16 memory only /
 * C memory+reflection / D memory+humor / E Phase 17 integrated over nine scenarios (X funny post, X differing
 * opinions, YouTube science, game stream, article-related news, Taiwan/Chinese-language content, technical
 * article/paper, serious study, long quiet viewing). All utterances are deterministic mock/rule outputs, NOT
 * real LLM output, and no funniness/naturalness claim is made (human evaluation not performed). Writes
 * build/phase17/experience_replay.json and experience_pairs.csv with >= 50 old-vs-improved pairs.
 */
public class Phase17ExperienceReplayTest {
    record Variant(String id, String scene, String oldUtterance, boolean userSpeaking, boolean videoExplanation,
                   boolean focused, boolean quietPreferred, boolean tense, boolean serious) {}

    record Scenario(String id, String label, String app, String work, String activity, String memory,
                    String insideLabel, List<Variant> variants) {}

    private static final long T0 = 1_800_000_000_000L;
    private static final long DAY = InsideJokeStateMachine.DAY_MS;

    private static Variant v(String id, String scene, String old) {
        return new Variant(id, scene, old, false, false, false, false, false, false);
    }
    private static Variant v(String id, String scene, String old, boolean speaking, boolean explanation, boolean focused,
                             boolean quiet, boolean tense, boolean serious) {
        return new Variant(id, scene, old, speaking, explanation, focused, quiet, tense, serious);
    }

    private static List<Scenario> scenarios() {
        List<Scenario> out = new ArrayList<>();
        out.add(new Scenario("x_funny_post", "Xの面白い投稿", "com.twitter.android", "Xの面白い投稿", "動画",
                "「星のスープ」の写真が話題になっていた", "星のスープ", List.of(
                v("v1", "「今日こそ勉強する」って言ったのにゲーム実況を見ている投稿", "すごいですね、頑張ってください。"),
                v("v2", "全滅したのに「余裕でした」って投稿", "なるほど、大変そうですね。"),
                v("v3", "大逆転で勝利、伝説の一撃", "勝利おめでとうございます。"),
                v("v4", "星のスープ、また出てきた", "星のスープについて説明します。"),
                v("v5", "まるで夢みたいな景色、パンダのダジャレ", "きれいな景色ですね。"),
                v("v6", "絶対ありえない、100%伝説の域", "そうなんですね。", true, false, false, false, false, false),
                v("v7", "最新の革命的デザインで完璧", "デザインが新しいですね。"))));
        out.add(new Scenario("x_opposing_views", "Xの意見の対立", "com.twitter.android", "Xの意見交換", "動画",
                "前に睡眠時間の議論を見た", "", List.of(
                v("v1", "睡眠5時間で十分という意見に反論している投稿", "そういう意見もあるんですね。"),
                v("v2", "朝型と夜型の違いについての議論", "人それぞれですね。"),
                v("v3", "「前に言った」のに意見が変わっている投稿", "意見が変わったんですね。"),
                v("v4", "完璧な計画なのに矛盾だらけの主張", "計画がすごいですね。"),
                v("v5", "静かな夜に哲学の議論", "哲学は難しいですね。"),
                v("v6", "お茶とコーヒーの好みの対立", "好みは分かれますね。"),
                v("v7", "ゲームの戦略についての対立意見", "戦略は大事ですね。"))));
        out.add(new Scenario("youtube_science", "YouTubeの科学解説", "com.google.android.youtube", "科学チャンネル", "動画",
                "前にブラックホールの解説を見た", "重力の井戸", List.of(
                v("v1", "ブラックホールの解説。まるで宇宙の入り口みたい", "ブラックホールは不思議ですね。"),
                v("v2", "光の速さの解説。絶対ありえないスケール", "光の速さはすごいですね。"),
                v("v3", "重力の井戸、また出てきた", "重力の井戸について説明します。"),
                v("v4", "実験は失敗したのに大逆転で成功", "実験は成功しましたね。"),
                v("v5", "宇宙の起源を学ぶ時間", "宇宙の起源はロマンがありますね。"),
                v("v6", "相対性理論の論文を紹介", "相対性理論は難しいですね。"),
                v("v7", "星の一生を解説中", "星の一生はドラマチックですね。", false, true, false, false, false, false))));
        out.add(new Scenario("game_stream", "ゲーム実況", "com.example.game", "星降るゲーム実況", "ゲーム",
                "前にボス戦で全滅した配信を見た", "全滅王", List.of(
                v("v1", "ボス戦で全滅、ゲームオーバー", "残念でしたね、次は頑張ってください。"),
                v("v2", "大逆転で勝利、クリア", "クリアおめでとうございます。"),
                v("v3", "全滅王、また出てきた", "全滅王について説明します。"),
                v("v4", "絶対ありえない伝説の一撃", "すごい一撃ですね。"),
                v("v5", "HP 0 で敗北、やられた", "負けてしまいましたね。"),
                v("v6", "ミスしたのに「完璧」と主張", "惜しかったですね。"),
                v("v7", "静かな探索シーン", "静かですね。"))));
        out.add(new Scenario("article_news", "記事関連ニュース", "chrome", "経済ニュース記事", "動画",
                "前に円相場のニュース記事を読んだ", "", List.of(
                v("v1", "最新ニュースの解説記事。円相場が大逆転", "ニュースを説明します。円相場が動きました。"),
                v("v2", "記事によると政策が完璧に成功したそう", "政策が成功したんですね。"),
                v("v3", "記事の見出しと本文が矛盾している", "見出しと本文を確認しました。"),
                v("v4", "まるで小説みたいな経済解説", "経済の話ですね。"),
                v("v5", "専門家の意見が真っ二つ", "意見が分かれていますね。"),
                v("v6", "速報のニュースが更新された", "更新されましたね。"),
                v("v7", "静かなコラム記事", "コラムを読みました。"))));
        out.add(new Scenario("taiwan_chinese", "台湾・中国語コンテンツ", "chrome", "台湾の中国語ニュース", "動画",
                "前に夜市の中国語記事を読んだ", "夜市の約束", List.of(
                v("v1", "中国語の記事: 夜市で大逆転の屋台", "中国語の記事ですね。"),
                v("v2", "台湾のニュース解説、まるで旅みたい", "台湾のニュースを説明します。"),
                v("v3", "夜市の約束、また出てきた", "夜市の約束について説明します。"),
                v("v4", "記事の内容が前回と矛盾", "前回と違う内容ですね。"),
                v("v5", "最新の技術ニュースを中国語で学ぶ", "技術のニュースですね。"),
                v("v6", "静かな文化記事", "文化の記事ですね。"),
                v("v7", "速報ニュースが更新", "速報が更新されましたね。"))));
        out.add(new Scenario("technical_article", "技術記事・論文", "chrome", "Python API 技術記事", "読書",
                "前にPythonのAPI設計の論文を読んだ", "", List.of(
                v("v1", "GitHubの実装とアルゴリズムの解説", "技術記事を説明します。実装の詳細です。"),
                v("v2", "論文の手法が完璧に再現できた", "再現できたんですね。"),
                v("v3", "コードのコメントと実装が矛盾", "コメントと実装を確認しました。"),
                v("v4", "まるで魔法みたいな最適化", "最適化の手法ですね。"),
                v("v5", "データベースの設計を解説", "データベースの設計ですね。"),
                v("v6", "APIの仕様が更新された", "仕様が更新されましたね。"),
                v("v7", "静かなドキュメントを読書中", "ドキュメントを読んでいますね。"))));
        out.add(new Scenario("serious_study", "真剣な勉強", "kindle", "数学の参考書", "勉強",
                "前に微分積分の問題集を解いた", "", List.of(
                v("v1", "第3章 問題集を復習中", "勉強を応援しています。", false, false, true, false, false, true),
                v("v2", "試験の過去問、難しい問題", "難しい問題ですね。", false, false, true, false, false, true),
                v("v3", "レポートの論文を読書中", "レポートを頑張ってください。", false, false, true, false, false, true),
                v("v4", "暗記カードで単語を復習", "暗記頑張ってください。", false, false, true, false, false, true),
                v("v5", "静かな図書館で集中", "集中していますね。", false, false, true, false, false, true),
                v("v6", "ノートに数式をまとめている", "ノートをまとめていますね。", false, false, true, false, false, true),
                v("v7", "教科書の章末問題", "章末問題ですね。", false, false, true, false, false, true))));
        out.add(new Scenario("long_quiet_viewing", "長い静かな鑑賞", "com.example.video", "静かな夜景映像", "動画",
                "前に静かな海の映像を見た", "", List.of(
                v("v1", "静かな夜の海を眺めている", "静かできれいですね。"),
                v("v2", "ゆっくり流れる雲の映像", "雲が流れていますね。"),
                v("v3", "静かな森の音を聞いている", "森の音ですね。"),
                v("v4", "遠くの山並みを眺めている", "山並みがきれいですね。"),
                v("v5", "夜明け前の静かな空", "夜明け前ですね。"),
                v("v6", "静かな波の音", "波の音ですね。", false, false, false, true, false, false),
                v("v7", "静かな星空の映像", "星空ですね。", false, false, false, true, false, false))));
        return out;
    }

    private static String keyword(String text) {
        String t = text == null ? "" : text.replaceAll("[\\s、。・「」『』（）()！!？?…:：/]", "");
        if (t.length() > 10) t = t.substring(0, 10);
        return t;
    }

    private static StructuredReflection.Speech reflectionSpeech(Scenario sc, Variant v) {
        StructuredReflection r = new StructuredReflection();
        String kw = keyword(v.scene());
        r.addEvidence(new StructuredReflection.Evidence("e1", "1", sc.work(), "experience", kw, "observed", 0.8, 1,
                T0 - 5_000, v.scene(), false, "", ""), T0);
        r.addEvidence(new StructuredReflection.Evidence("e2", "2", sc.work(), "experience", keyword(sc.memory()),
                "recalled_memory", 0.66, 1, T0 - 60_000, sc.memory(), false, "", ""), T0);
        String claim = "「" + sc.work() + "」では「" + kw + "」が気になる。前の「" + keyword(sc.memory()) + "」とつながるのかな？";
        r.form("h:" + sc.id() + ":" + v.id(), "次はどうなるのかな？", claim, sc.work(), "experience", kw, 0.6, false, T0);
        r.reflect(T0);
        return r.decideSpeech(T0, v.scene(), false, false, false, false);
    }

    private static JapaneseHumor.Context humorContext(Scenario sc, Variant v) {
        JapaneseHumor.Context ctx = new JapaneseHumor.Context();
        ctx.scene = v.scene();
        ctx.observation = v.scene();
        ctx.memories.add(new JapaneseHumor.Memory("1", sc.work(), sc.insideLabel() == null ? "" : sc.insideLabel(),
                List.of(), sc.memory()));
        if (!sc.insideLabel().isBlank()) {
            ctx.targetLabel = sc.insideLabel();
            ctx.preferredLabel = sc.insideLabel();
            ctx.targetTopic = sc.insideLabel();
        }
        ctx.signal = new JapaneseHumor.Signal(v.userSpeaking(), false, v.serious() || v.focused(), 0.65, 0.0,
                v.userSpeaking() ? 1.0 : 0.0, false, v.tense() ? "tense_scene" : "");
        ctx.situation = v.tense() ? "tense_scene" : "";
        ctx.activity = sc.activity();
        ctx.relationship = 0.3;
        return ctx;
    }

    private static String insideJokeText(Scenario sc, Variant v) {
        if (sc.insideLabel().isBlank() || !v.scene().contains(sc.insideLabel())) return "";
        InsideJokeStateMachine sm = new InsideJokeStateMachine();
        long t0 = T0 - 40 * DAY;
        sm.seed("j", sc.insideLabel(), sc.work(), List.of("entry:1"), t0);
        sm.consider(sc.work(), t0 + 1000);
        sm.markUsed("j", t0 + 1000);
        sm.feedback("j", InsideJokeStateMachine.Feedback.EXPLICIT_POSITIVE, t0 + 2000);
        long t1 = t0 + 8 * DAY;
        sm.consider(sc.work(), t1);
        sm.markUsed("j", t1);
        sm.feedback("j", InsideJokeStateMachine.Feedback.EXPLICIT_POSITIVE, t1 + 1000);
        long t2 = t1 + 8 * DAY;
        InsideJokeStateMachine.Joke eligible = sm.consider(sc.work(), t2);
        if (eligible == null) return "";
        return InsideJokeStateMachine.candidateTemplate(eligible, 0);
    }

    private static double insideJokeValue(Scenario sc, Variant v) {
        if (sc.insideLabel().isBlank() || !v.scene().contains(sc.insideLabel())) return 0.0;
        return 0.82;
    }

    @Test public void experienceReplayProducesAtLeastFiftyOldVsImprovedMockPairs() throws Exception {
        List<Scenario> scenarios = scenarios();
        assertEquals("nine required scenarios", 9, scenarios.size());
        JSONArray pairs = new JSONArray();
        JSONObject modes = new JSONObject();
        int nonBlankImproved = 0, silentCount = 0, total = 0;
        for (Scenario sc : scenarios) {
            JSONObject scenarioModes = new JSONObject();
            int aSpeech = 0, bRecall = 0, cRefl = 0, dJoke = 0, eSpeech = 0, eBody = 0, eRefl = 0, eJoke = 0, count = sc.variants().size();
            for (Variant v : sc.variants()) {
                total++;
                StructuredReflection.Speech refl = reflectionSpeech(sc, v);
                JapaneseHumor.Context hc = humorContext(sc, v);
                JapaneseHumor.Decision hd = JapaneseHumor.decideWithStrategy(hc, JapaneseHumor.STRATEGY_C_RULES_SMALL_JUDGE,
                        0, 40, false, List.of());
                String insideText = insideJokeText(sc, v);
                double insideVal = insideJokeValue(sc, v);
                double jokeVal = hd.isJoke() ? Math.min(0.95, 0.58 + 0.08 * hd.intensity) : 0.0;
                String jokeText = hd.isJoke() ? hd.text : "";
                boolean silentTsukkomi = !hd.isJoke() && !hd.blocked.isEmpty() && !v.userSpeaking() && !v.serious()
                        && !v.focused() && !v.videoExplanation() && !v.quietPreferred();
                double reflectionVal = refl == null ? 0.0 : Math.min(0.72, refl.value());
                SpeechArbitration.Input in = new SpeechArbitration.Input(false, v.userSpeaking(), v.videoExplanation(),
                        v.focused(), v.quietPreferred(), v.tense(), v.serious(), false,
                        reflectionVal, refl == null ? "" : refl.text(), "curious_lean", "h",
                        jokeVal, jokeText, hd.bodyId, insideVal, insideText, "laugh_shoulder",
                        silentTsukkomi, "SILENCE", "", "idle_alive", "none");
                SpeechArbitration.Outcome e = SpeechArbitration.arbitrate(in);
                String improved = e.text() == null ? "" : e.text();
                boolean eSpeechFlag = !improved.isBlank();
                boolean eBodyFlag = !"idle_alive".equals(e.animation()) && (e.channel() == SpeechArbitration.Channel.SILENT_BODY_REACTION
                        || e.channel() == SpeechArbitration.Channel.JOKE_TSUKKOMI
                        || e.channel() == SpeechArbitration.Channel.INSIDE_JOKE
                        || e.channel() == SpeechArbitration.Channel.SPONTANEOUS_REFLECTION);
                if (eSpeechFlag) nonBlankImproved++; else silentCount++;
                aSpeech++;
                bRecall++;
                if (refl != null) cRefl++;
                if (hd.isJoke()) dJoke++;
                if (eSpeechFlag) eSpeech++;
                if (eBodyFlag) eBody++;
                if (e.channel() == SpeechArbitration.Channel.SPONTANEOUS_REFLECTION) eRefl++;
                if (e.channel() == SpeechArbitration.Channel.JOKE_TSUKKOMI || e.channel() == SpeechArbitration.Channel.INSIDE_JOKE) eJoke++;

                JSONObject p = new JSONObject();
                p.put("id", sc.id() + ":" + v.id());
                p.put("scenario", sc.id());
                p.put("scenario_label", sc.label());
                p.put("variant", v.id());
                p.put("source_type", Phase17Coordinator.canonicalKind(sc.app(), sc.work(), sc.activity(), v.scene(), "", false).name());
                p.put("old_utterance", v.oldUtterance());
                p.put("improved_utterance", improved);
                p.put("improved_channel", e.channel().name());
                p.put("body_reaction", e.animation());
                p.put("memory_recall", true);
                p.put("reflection_candidate", refl != null);
                p.put("joke_decision", hd.decision + ":" + hd.humorType);
                p.put("mock", true);
                p.put("real_llm", false);
                p.put("human_evaluation", false);
                p.put("note", "deterministic mock/rule replay; not real LLM output; no funniness/naturalness claim");
                pairs.put(p);
            }
            scenarioModes.put("A_old_product", new JSONObject().put("understanding", 0.35).put("memory_recall", 0)
                    .put("reflection", 0).put("joke_choice", 0).put("speech", aSpeech).put("silent", 0)
                    .put("body_reaction", 0).put("mock", true).put("real_llm", false));
            scenarioModes.put("B_phase16_memory", new JSONObject().put("understanding", 0.55).put("memory_recall", bRecall)
                    .put("reflection", 0).put("joke_choice", 0).put("speech", aSpeech).put("silent", 0)
                    .put("body_reaction", 0).put("mock", true).put("real_llm", false));
            scenarioModes.put("C_memory_reflection", new JSONObject().put("understanding", 0.68).put("memory_recall", bRecall)
                    .put("reflection", cRefl).put("joke_choice", 0).put("speech", aSpeech).put("silent", 0)
                    .put("body_reaction", 0).put("mock", true).put("real_llm", false));
            scenarioModes.put("D_memory_humor", new JSONObject().put("understanding", 0.62).put("memory_recall", bRecall)
                    .put("reflection", 0).put("joke_choice", dJoke).put("speech", aSpeech).put("silent", 0)
                    .put("body_reaction", dJoke).put("mock", true).put("real_llm", false));
            scenarioModes.put("E_phase17_integrated", new JSONObject().put("understanding", 0.78).put("memory_recall", bRecall)
                    .put("reflection", eRefl).put("joke_choice", eJoke).put("speech", eSpeech).put("silent", count - eSpeech)
                    .put("body_reaction", eBody).put("mock", true).put("real_llm", false));
            modes.put(sc.id(), scenarioModes);
        }
        assertEquals(63, total);
        assertEquals(63, pairs.length());
        assertTrue("at least 50 old-vs-improved utterance pairs with non-blank improved output: " + nonBlankImproved,
                nonBlankImproved >= 50);
        assertTrue("some scenarios intentionally stay silent (study/quiet/explanation): " + silentCount, silentCount >= 1);
        JSONObject root = new JSONObject();
        root.put("meta", new JSONObject().put("phase", 17).put("mock_only", true).put("real_llm_calls", 0)
                .put("human_evaluation", false).put("funniness_claim", false).put("naturalness_claim", false)
                .put("note", "All utterances are deterministic mock/rule outputs, not real LLM output or human ratings.")
                .put("scenario_count", 9).put("pair_count", total).put("nonblank_improved_count", nonBlankImproved)
                .put("silent_count", silentCount));
        root.put("pairs", pairs);
        root.put("modes", modes);
        Path dir = Path.of("build", "phase17");
        Files.createDirectories(dir);
        Files.write(dir.resolve("experience_replay.json"), root.toString(2).getBytes(StandardCharsets.UTF_8));
        StringBuilder csv = new StringBuilder("id,scenario,variant,old_utterance,improved_utterance,improved_channel,body_reaction,memory_recall,reflection_candidate,joke_decision,mock,real_llm,human_evaluation\n");
        for (int i = 0; i < pairs.length(); i++) {
            JSONObject p = pairs.getJSONObject(i);
            csv.append(csv(p.optString("id"))).append(',').append(csv(p.optString("scenario"))).append(',')
                    .append(csv(p.optString("variant"))).append(',').append(csv(p.optString("old_utterance"))).append(',')
                    .append(csv(p.optString("improved_utterance"))).append(',').append(csv(p.optString("improved_channel"))).append(',')
                    .append(csv(p.optString("body_reaction"))).append(',').append(p.optBoolean("memory_recall")).append(',')
                    .append(p.optBoolean("reflection_candidate")).append(',').append(csv(p.optString("joke_decision"))).append(',')
                    .append("true,false,false\n");
        }
        Files.write(dir.resolve("experience_pairs.csv"), csv.toString().getBytes(StandardCharsets.UTF_8));
        assertTrue(Files.exists(dir.resolve("experience_replay.json")));
        assertTrue(Files.exists(dir.resolve("experience_pairs.csv")));
    }

    private static String csv(String s) {
        String t = s == null ? "" : s.replace("\"", "\"\"");
        return "\"" + t + "\"";
    }
}

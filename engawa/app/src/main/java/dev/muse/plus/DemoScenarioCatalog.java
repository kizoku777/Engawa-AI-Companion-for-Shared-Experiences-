package dev.muse.plus;

import java.util.ArrayList;
import java.util.List;
import org.json.JSONArray;
import org.json.JSONObject;

/**
 * Deterministic catalog of all 9 Android demo video scenarios (A–I):
 * - A: Solo game commentary (180s)
 * - B: Duo game commentary with real Qwen3-8B T4 GPU replay utterances (300s)
 * - C: User interruption & lookahead cancellation (180s)
 * - D: Sudden game twists & immediate reactions (120s)
 * - E: Daily cozy chat (180s)
 * - F: Old (Method A naive) vs New (Method E T3ExpressionBridge) live split (120s)
 * - G: Animation solo idle breathing, blinking & smooth transitions (60s)
 * - H: Animation duo independent opposite emotions & non-verbal reactions (60s)
 * - I: Animation duo brisk banter, lookahead discard & expression sync (120s)
 */
final class DemoScenarioCatalog {
    static final class Beat {
        final int atSec;
        final String speaker;      // "A" | "B" | "USER" | "SILENCE" | "EVENT"
        final String text;
        final String gameEvent;    // "" or DemoMiniGameView event
        final String gameBanner;
        final String occDom;
        final double occInt;
        final String humor;
        final boolean distress;
        final boolean serious;
        final double conf;
        final boolean contested;
        final boolean topicChanged;
        final boolean interruptLookahead;
        final String prefetchTextA; // optional lookahead candidate queued before event
        final String prefetchTextB;
        final double gpuSec;       // >0 when replayed from A4-E1 Qwen3-8B T4

        Beat(int atSec, String speaker, String text, String gameEvent, String gameBanner,
             String occDom, double occInt, String humor, boolean distress, boolean serious,
             double conf, boolean contested, boolean topicChanged, boolean interruptLookahead,
             String prefetchTextA, String prefetchTextB, double gpuSec) {
            this.atSec = atSec; this.speaker = speaker; this.text = text;
            this.gameEvent = gameEvent; this.gameBanner = gameBanner;
            this.occDom = occDom; this.occInt = occInt;
            this.humor = humor; this.distress = distress; this.serious = serious;
            this.conf = conf; this.contested = contested; this.topicChanged = topicChanged;
            this.interruptLookahead = interruptLookahead;
            this.prefetchTextA = prefetchTextA; this.prefetchTextB = prefetchTextB;
            this.gpuSec = gpuSec;
        }
    }

    static final class Scenario {
        final String id;
        final String title;
        final String mode;           // "game" | "daily" | "comparison" | "anim_studio"
        final boolean duo;
        final boolean showGuides;
        final int durationSec;
        final String evidenceLevel;  // explicit honest label shown on screen
        final List<Beat> beats;

        Scenario(String id, String title, String mode, boolean duo, boolean showGuides,
                 int durationSec, String evidenceLevel, List<Beat> beats) {
            this.id = id; this.title = title; this.mode = mode;
            this.duo = duo; this.showGuides = showGuides;
            this.durationSec = durationSec; this.evidenceLevel = evidenceLevel;
            this.beats = beats;
        }
    }

    private DemoScenarioCatalog() {}

    static Scenario get(String id, String gpuReplayJson) {
        String key = id == null ? "A" : id.trim().toUpperCase(java.util.Locale.ROOT);
        return switch (key) {
            case "B" -> buildB(gpuReplayJson);
            case "C" -> buildC();
            case "D" -> buildD();
            case "E" -> buildE();
            case "F" -> buildF();
            case "G" -> buildG();
            case "H" -> buildH();
            case "I" -> buildI();
            default -> buildA();
        };
    }

    private static Beat b(int s, String sp, String t, String ev, String ban, String occ, double oi) {
        return new Beat(s, sp, t, ev, ban, occ, oi, "none", false, false, 0.9, false, false, false, "", "", 0.0);
    }

    private static Beat bFull(int s, String sp, String t, String ev, String ban, String occ, double oi,
                              String humor, boolean distress, boolean serious, double conf, boolean contested,
                              boolean tc, boolean intr, String pfA, String pfB, double gpuSec) {
        return new Beat(s, sp, t, ev, ban, occ, oi, humor, distress, serious, conf, contested, tc, intr, pfA, pfB, gpuSec);
    }

    // A. Solo game commentary (180s)
    private static Scenario buildA() {
        List<Beat> ls = new ArrayList<>();
        String[] lines = {
                "さあ、ENGAWA QUEST 始めましょう！",
                "あっ、今の回避はすごくいい感じですね！",
                "えっ！？横から敵が来ましたよ！",
                "ふぅ、ギリギリセーフでした。ほっと安心しました。",
                "あっ！この敵のパターン、さっきと同じですよ！",
                "さすがの華麗なる自爆ルートですね…",
                "やったー！一発で大成功ですよーっ！",
                "今のコンボ、もう3連勝ですか、安定していますね。",
                "……ちょっと不確かで判断できませんね。",
                "あ、訂正です！セーフでした、よかった〜！",
                "ふふん、計算どおりにうまくいきましたね！",
                "きゃああっ！？そこは危ないですってば！",
        };
        String[] evs = {"","NEAR_MISS","AMBUSH","FALSE_ALARM_CORRECTED","NEAR_MISS","TRAP_FAIL","COMEBACK_WIN","NEAR_MISS","HIT","FALSE_ALARM_CORRECTED","COMEBACK_WIN","BOSS_SPAWN"};
        String[] occs = {"joy","joy","surprise","relief","admiration","joy","joy","joy","anger","relief","pride","fear"};
        double[] ints = {0.52,0.58,0.82,0.65,0.70,0.72,0.88,0.75,0.85,0.68,0.68,0.90};
        String[] hum = {"none","none","none","none","none","irony","none","none","none","none","none","none"};
        for (int s = 2, i = 0; s < 178; s += 7, i++) {
            int k = i % lines.length;
            double conf = (k == 8) ? 0.30 : 0.90;
            ls.add(bFull(s, "A", lines[k], evs[k], "", occs[k], ints[k], hum[k], false, false, conf, k == 8, k == 3 || k == 9, false, "", "", 0.0));
        }
        return new Scenario("A", "A. 1人ゲーム実況（3分）", "game", false, false, 180,
                "模擬台本（Android実機制御・実PSD 18表情描画）", ls);
    }

    // B. Duo game commentary with real Qwen3-8B T4 GPU replay utterances (300s)
    private static Scenario buildB(String gpuReplayJson) {
        List<Beat> ls = new ArrayList<>();
        // Load real GPU-generated lines from A4-E1 e1_teacher.jsonl if present
        List<String[]> gpuLines = new ArrayList<>();
        if (gpuReplayJson != null && !gpuReplayJson.isEmpty()) {
            try {
                JSONObject root = new JSONObject(gpuReplayJson);
                JSONArray arr = root.optJSONArray("utterances");
                if (arr != null) {
                    for (int i = 0; i < arr.length(); i++) {
                        JSONObject u = arr.getJSONObject(i);
                        gpuLines.add(new String[]{
                                u.optString("speaker", "A"),
                                u.optString("text", ""),
                                u.optString("emotion_raw", "neutral"),
                                String.valueOf(u.optDouble("gpu_seconds", 0.0))
                        });
                    }
                }
            } catch (Exception ignored) {}
        }

        // First half: showcase real Qwen3-8B T4 GPU replay utterances on Android live game/duo stage
        int t = 2;
        String[] evSeq = {"AMBUSH","NEAR_MISS","TRAP_FAIL","BOSS_SPAWN","HIT","COMEBACK_WIN","FALSE_ALARM_CORRECTED"};
        int gi = 0;
        for (String[] g : gpuLines) {
            if (t >= 160) break;
            double gs = 0.0;
            try { gs = Double.parseDouble(g[3]); } catch (Exception ignored) {}
            String occ = switch (g[2]) {
                case "amused", "happy", "joy", "excited" -> "joy";
                case "surprised", "surprise" -> "surprise";
                case "angry", "annoyed" -> "anger";
                case "worried", "fear", "scared" -> "fear";
                default -> "admiration";
            };
            ls.add(bFull(t, g[0], g[1], evSeq[gi % evSeq.length], gi == 0 ? "GPUリプレイ開始" : "",
                    occ, 0.68, "none", false, false, 0.90, false, false, false,
                    "（先読み待機中）", "（先読み待機中）", gs));
            t += 7;
            gi++;
        }

        // Second half: lively VOICEROID-style duo banter reacting differently to identical game events
        String[][] banter = {
                {"A", "えっ、ここで敵が出るの！？", "AMBUSH", "surprise", "0.84", "none"},
                {"B", "だからさっき言ったじゃないですか", "", "anger", "0.72", "tsukkomi"},
                {"A", "うぅ……冷や汗かきました…", "HIT", "fear", "0.74", "none"},
                {"B", "ほら、次は慎重に行きましょう", "", "relief", "0.58", "none"},
                {"A", "あっ、ボスの動き分かりましたよ！", "BOSS_SPAWN", "admiration", "0.76", "none"},
                {"B", "ふふん、わたしに任せてください", "", "pride", "0.66", "none"},
                {"A", "やったー！大逆転ですよーっ！", "COMEBACK_WIN", "joy", "0.88", "none"},
                {"B", "やれやれ、ギリギリすぎますよ笑", "", "anger", "0.62", "joke"},
        };
        int bi = 0;
        while (t < 296) {
            String[] r = banter[bi % banter.length];
            ls.add(bFull(t, r[0], r[1], r[2], "", r[3], Double.parseDouble(r[4]), r[5],
                    false, false, 0.90, false, r[2].equals("COMEBACK_WIN"), false, "", "", 0.0));
            t += 6;
            bi++;
        }
        return new Scenario("B", "B. 2人ゲーム実況・掛け合い（5分）", "game", true, false, 300,
                "GPU生成リプレイ(Qwen3-8B T4)＋模擬台本（Android実2人制御）", ls);
    }

    // C. User interruption & lookahead cancellation (180s)
    private static Scenario buildC() {
        List<Beat> ls = new ArrayList<>();
        int t = 3;
        int cycle = 0;
        while (t < 174) {
            if (cycle % 2 == 0) {
                ls.add(bFull(t, "A", "いい流れです、このまま突っ込みましょう！", "NEAR_MISS", "先読み3件生成",
                        "joy", 0.72, "none", false, false, 0.9, false, false, false,
                        "やったー大勝利だ！（破棄予定）", "この調子で余裕！（破棄予定）", 0.0));
                ls.add(bFull(t + 6, "USER", "待って！今は左の罠を先に確認して！", "TRAP_FAIL", "割込み→先読み破棄！",
                        "surprise", 0.70, "none", false, false, 0.9, false, true, true, "", "", 0.0));
                ls.add(bFull(t + 9, "B", "了解です！左の罠を確認しますね。", "", "破棄完了・即応答",
                        "relief", 0.55, "none", false, false, 0.9, false, false, false, "", "", 0.0));
                ls.add(bFull(t + 15, "A", "あっ、ほんとだ！止めてくれて助かりました！", "FALSE_ALARM_CORRECTED", "",
                        "gratitude", 0.68, "none", false, false, 0.9, false, false, false, "", "", 0.0));
            } else {
                ls.add(bFull(t, "A", "次の部屋、宝がありそうですよ！", "", "先読み2件生成",
                        "hope", 0.65, "none", false, false, 0.9, false, false, false,
                        "わーいお宝！（破棄予定）", "最高だー！（破棄予定）", 0.0));
                ls.add(bFull(t + 6, "USER", "実は今日ちょっと落ち込んでて…", "", "割込み→共感へ切替",
                        "distress", 0.75, "none", true, true, 0.9, false, true, true, "", "", 0.0));
                ls.add(bFull(t + 9, "B", "話してくれてありがとうございます。無理しないでくださいね。", "", "笑顔を即時禁止",
                        "distress", 0.72, "none", true, true, 0.9, false, false, false, "", "", 0.0));
                ls.add(bFull(t + 15, "A", "急がなくていいですよ、ゆっくり聞きますからね。", "", "",
                        "distress", 0.68, "none", true, true, 0.9, false, false, false, "", "", 0.0));
            }
            t += 22;
            cycle++;
        }
        return new Scenario("C", "C. ユーザー割込み・先読み破棄（3分）", "game", true, false, 180,
                "模擬API・台本（実LookaheadQueue破棄＋Android実行）", ls);
    }

    // D. Sudden game twists & rapid reactions (120s)
    private static Scenario buildD() {
        List<Beat> ls = new ArrayList<>();
        Object[][] seq = {
                {2, "A", "順調に進んでいますね〜", "NEAR_MISS", "joy", 0.55, "none", false, 0.9, false},
                {8, "B", "えっ！？急に床が抜けました！", "AMBUSH", "surprise", 0.88, "none", false, 0.9, false},
                {12, "A", "きゃああっ！？そこは危ないですってば！", "HIT", "fear", 0.92, "none", false, 0.9, false},
                {18, "B", "ふぅ、セーフでした。ほっと安心しました。", "FALSE_ALARM_CORRECTED", "relief", 0.68, "none", true, 0.9, false},
                {26, "A", "……ボスが出ました！でかすぎです！", "BOSS_SPAWN", "surprise", 0.90, "none", true, 0.9, false},
                {32, "B", "ちょっと状況がはっきり確認できませんね。", "", "anger", 0.85, "none", false, 0.25, true},
                {38, "A", "あ、味方の援護でした！訂正です！", "FALSE_ALARM_CORRECTED", "relief", 0.72, "none", true, 0.92, false},
                {45, "B", "やったー！一発で大逆転ですよーっ！", "COMEBACK_WIN", "joy", 0.90, "none", true, 0.92, false},
                {52, "A", "あはははっ！今のは最高に笑いました！", "", "joy", 0.88, "joke", false, 0.9, false},
        };
        for (int rep = 0; rep < 2; rep++) {
            int off = rep * 58;
            for (Object[] r : seq) {
                int s = off + (int) r[0];
                if (s >= 117) continue;
                ls.add(bFull(s, (String) r[1], (String) r[2], (String) r[3], "", (String) r[4],
                        (double) r[5], (String) r[6], false, false, (double) r[8], (boolean) r[9],
                        (boolean) r[7], false, "", "", 0.0));
            }
        }
        return new Scenario("D", "D. 急展開への即応（2分）", "game", true, false, 120,
                "模擬台本（Android実2人制御・即応/棄権/ソフトランディング）", ls);
    }

    // E. Daily cozy chat (180s)
    private static Scenario buildE() {
        List<Beat> ls = new ArrayList<>();
        String[][] chat = {
                {"A", "おはようございます、今日もいい天気ですね〜", "joy", "0.52", "none", "false"},
                {"B", "そうですね、ゆっくりお茶でも飲みましょうか", "relief", "0.48", "none", "false"},
                {"USER", "最近ちょっと疲れちゃって", "distress", "0.60", "none", "true"},
                {"A", "お疲れさまです。無理しすぎないでくださいね", "distress", "0.62", "none", "true"},
                {"B", "嬉しくないわけじゃないんですが、休むのも大事ですよ", "joy", "0.50", "none", "false"},
                {"A", "そういえば友達はすごく怒っていたみたいですよ", "anger", "0.80", "none", "false"},
                {"B", "「絶対に勝てる」と主人公が言っていた作品、覚えてますか？", "joy", "0.78", "none", "false"},
                {"A", "そ、そんなに褒められると照れちゃいます〜", "gratitude", "0.66", "none", "false"},
                {"B", "正直、今日は全然嬉しくないです。", "joy", "0.82", "none", "false"},
                {"A", "ふぁ〜…今日はゆっくりお話しできて安心しました", "relief", "0.55", "none", "false"},
        };
        int t = 3, i = 0;
        while (t < 175) {
            String[] r = chat[i % chat.length];
            ls.add(bFull(t, r[0], r[1], "", "", r[2], Double.parseDouble(r[3]), r[4],
                    Boolean.parseBoolean(r[5]), false, 0.9, false, false, false, "", "", 0.0));
            t += 8;
            i++;
        }
        return new Scenario("E", "E. 日常的な雑談（3分）", "daily", true, false, 180,
                "模擬台本（否定・引用・第三者・共感保護・Android実行）", ls);
    }

    // F. Old (Method A naive) vs New (Method E T3ExpressionBridge) live split (120s)
    private static Scenario buildF() {
        List<Beat> ls = new ArrayList<>();
        String[][] cases = {
                {"正直、今回は全然嬉しくないです。", "joy", "0.82", "none", "false", "0.9"},
                {"友達はすごく怒っていたみたいです。", "anger", "0.85", "none", "false", "0.9"},
                {"さすがの華麗なる自爆ルートですね。", "joy", "0.76", "irony", "false", "0.9"},
                {"なんてね、ちょっとずるいぞー笑", "anger", "0.74", "joke", "false", "0.9"},
                {"話してくれてありがとうございます。無理しないでね。", "joy", "0.72", "none", "true", "0.9"},
                {"少し不確かで判断できませんね。", "anger", "0.88", "none", "false", "0.25"},
                {"「絶対に勝てる」と主人公が言ってます。", "joy", "0.85", "none", "false", "0.9"},
                {"その不公正な挙動は許せませんね。", "anger", "0.82", "none", "false", "0.9"},
        };
        int t = 2, i = 0;
        while (t < 116) {
            String[] r = cases[i % cases.length];
            ls.add(bFull(t, "A", r[0], "", "旧(A) vs 新(E)", r[1], Double.parseDouble(r[2]), r[3],
                    Boolean.parseBoolean(r[4]), false, Double.parseDouble(r[5]), Double.parseDouble(r[5]) < 0.45,
                    false, false, "", "", 0.0));
            t += 7;
            i++;
        }
        return new Scenario("F", "F. 旧方式(A) vs 新方式(E) 比較（2分）", "comparison", true, true, 120,
                "同一入力での旧A単純マッピング vs 新E統合アダプター実描画比較", ls);
    }

    // G. Animation solo idle, breathing, blinking & smooth transitions (60s)
    private static Scenario buildG() {
        List<Beat> ls = new ArrayList<>();
        ls.add(b(1, "SILENCE", "", "", "待機：呼吸・まばたき確認", "neutral", 0.15));
        ls.add(b(12, "A", "おはよう、いい感じに動いていますね〜", "", "微笑み遷移", "joy", 0.50));
        ls.add(b(20, "A", "ん？ここはどうなっているんでしょう？", "", "疑問遷移", "admiration", 0.45));
        ls.add(b(28, "A", "えっ！？今の動きびっくりしました！", "AMBUSH", "驚き遷移", "surprise", 0.80));
        ls.add(b(36, "A", "ふぅ、落ち着いて安心しました。", "FALSE_ALARM_CORRECTED", "ソフトランディング", "relief", 0.62));
        ls.add(b(44, "A", "そ、そんなに褒められると照れちゃいます〜", "", "照れ遷移", "gratitude", 0.65));
        ls.add(b(52, "SILENCE", "", "", "平常復帰・足元確認", "neutral", 0.15));
        return new Scenario("G", "G. 1人待機・感情変化（60秒）", "anim_studio", false, true, 60,
                "Android実描画（無編集・足元ガイド表示・Helium既存動作）", ls);
    }

    // H. Animation duo independent opposite emotions & non-verbal reactions (60s)
    private static Scenario buildH() {
        List<Beat> ls = new ArrayList<>();
        ls.add(b(1, "SILENCE", "", "", "非同期呼吸・まばたき確認", "neutral", 0.15));
        ls.add(b(8, "A", "えっ、ここで敵が出るの！？", "AMBUSH", "A驚き / B待機", "surprise", 0.86));
        ls.add(b(14, "B", "だからさっき言ったじゃないですか", "", "Bジト目ツッコミ", "anger", 0.72));
        ls.add(b(22, "A", "うぅ……冷や汗かきました…", "HIT", "A焦り", "fear", 0.75));
        ls.add(b(28, "B", "ほら、次は慎重に行きましょう", "", "B安心微笑み", "relief", 0.58));
        ls.add(b(38, "A", "やったー！大成功ですよーっ！", "COMEBACK_WIN", "A大笑顔 / B控えめ", "joy", 0.90));
        ls.add(b(46, "B", "やれやれ、次も油断しないでね笑", "", "Bからかい", "anger", 0.60));
        ls.add(b(53, "SILENCE", "", "", "非同期待機復帰", "neutral", 0.15));
        return new Scenario("H", "H. 2人の異なる感情・非言語反応（60秒）", "anim_studio", true, true, 60,
                "Android実描画（A/B独立T3ExpressionBridge＋非同期呼吸/瞬き）", ls);
    }

    // I. Animation duo brisk banter & stale lookahead discard (120s)
    private static Scenario buildI() {
        List<Beat> ls = new ArrayList<>();
        int t = 2, i = 0;
        String[][] seq = {
                {"A", "あっ！さっきの台詞、ここにつながってますよ！", "admiration", "0.72", "none", "false"},
                {"B", "なるほど、いい気づきですね", "relief", "0.52", "none", "false"},
                {"A", "このまま余裕で勝ちますよ！", "joy", "0.80", "none", "true"},
                {"USER", "待って！左から敵が来てる！", "surprise", "0.85", "none", "false"},
                {"B", "先読み破棄！左を警戒します！", "fear", "0.76", "none", "false"},
                {"A", "きゃああっ！？危なかったー！", "surprise", "0.88", "none", "false"},
                {"B", "ふぅ、ギリギリセーフでしたね", "relief", "0.66", "none", "false"},
                {"A", "あはははっ！今のは最高に笑いました！", "joy", "0.88", "joke", "false"},
        };
        while (t < 116) {
            String[] r = seq[i % seq.length];
            boolean intr = "USER".equals(r[0]);
            boolean pf = Boolean.parseBoolean(r[5]);
            ls.add(bFull(t, r[0], r[1], intr ? "AMBUSH" : "", intr ? "先読み破棄→誤表情防止" : "",
                    r[2], Double.parseDouble(r[3]), r[4], false, false, 0.9, false, intr, intr,
                    pf ? "やったー（破棄予定）" : "", pf ? "余裕余裕！（破棄予定）" : "", 0.0));
            t += 5;
            i++;
        }
        return new Scenario("I", "I. 2人連続掛け合い・表情同期（120秒）", "anim_studio", true, true, 120,
                "Android実描画（実LookaheadQueue破棄・誤表情リーク防止確認）", ls);
    }
}

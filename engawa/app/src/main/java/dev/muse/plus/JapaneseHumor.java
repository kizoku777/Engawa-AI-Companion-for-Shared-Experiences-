package dev.muse.plus;

import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Phase 17 Japanese contextual humor policy (adapted from Stage 12 UnifiedHumorPolicy). Generation and the
 * should-joke decision are separate: rule candidates, internal-memory candidates and external/LLM candidates are
 * all filtered through ONE unified candidate guard, so rejected topics, deleted-memory closures, hard safety
 * situations and ungrounded inside-joke references cannot bypass through an external candidate. It adds no API
 * call by itself (the optional DeepSeek candidate in strategy D is only a guarded mock input in this run).
 *
 * <p>Strategies: {@code A_LLM_ONLY} (no rules; only guarded external candidates), {@code B_RULES} (rules only),
 * {@code C_RULES_SMALL_JUDGE} (rules + the on-device lightweight judge), {@code D_RULES_SMALL_DEEPSEEK}
 * (C plus a guarded teacher/DeepSeek candidate only when explicitly enabled). Silence/laughter-only feedback is
 * never counted as positive; explicit rejection is persistent across cooldowns and aliases.</p>
 */
final class JapaneseHumor {
    static final String STRATEGY_A_LLM_ONLY = "A_LLM_ONLY";
    static final String STRATEGY_B_RULES = "B_RULES";
    static final String STRATEGY_C_RULES_SMALL_JUDGE = "C_RULES_SMALL_JUDGE";
    static final String STRATEGY_D_RULES_SMALL_DEEPSEEK = "D_RULES_SMALL_DEEPSEEK";

    record Candidate(String text, String humorType, String source, List<String> sourceMemoryIds,
                     List<String> topicKeys, String jokeId, int intensity, boolean grounded) {}

    record Signal(boolean userSpeaking, boolean userDistress, boolean serious, double humorReceptivity,
                  double boredom, double interruptionRisk, boolean humorAverse, String situation) {
        static Signal neutral() { return new Signal(false, false, false, 0.6, 0.0, 0.0, false, ""); }
        static Signal speaking() { return new Signal(true, false, false, 0.6, 0.0, 1.0, false, "user_speaking"); }
        static Signal distressed() { return new Signal(false, true, true, 0.4, 0.0, 0.0, false, "distress"); }
        static Signal seriousStudy() { return new Signal(false, false, true, 0.5, 0.0, 0.0, false, "study"); }
    }

    record Memory(String id, String topicKey, String humorLabel, List<String> aliases, String text) {}

    record Rejection(String jokeId, String topicKey, String label, String text, long atMs) {}

    record Blocked(String text, String humorType, String source, List<String> vetoes) {}

    static final class Context {
        String scene = "", userUtterance = "", observation = "", prediction = "";
        List<Memory> memories = new ArrayList<>();
        Set<String> deletedMemoryIds = new LinkedHashSet<>();
        Set<String> deletedTerms = new LinkedHashSet<>();
        Set<String> rejectedTopics = new LinkedHashSet<>();
        Set<String> rejectedJokeIds = new LinkedHashSet<>();
        List<Rejection> feedbackHistory = new ArrayList<>();
        Signal signal = Signal.neutral();
        String situation = "";
        String targetLabel = "";
        String targetTopic = "";
        String preferredLabel = "";
        String activity = "";
        double relationship = 0.0;
    }

    static final class Decision {
        String decision = "normal"; // joke | normal | silent | refrain
        String humorType = "none";
        String text = "";
        String bodyId = "emotional_silence";
        String reason = "";
        int intensity = 0, considered = 0;
        List<String> memoryIds = List.of(), vetoes = List.of();
        List<Blocked> blocked = List.of();
        boolean guardBlockedExternal = false;

        boolean isJoke() { return "joke".equals(decision); }
        boolean speaks() { return "joke".equals(decision) || "normal".equals(decision) && !text.isBlank(); }
    }

    private static final Pattern QUOTE = Pattern.compile("「([^」]{1,24})」");
    private static final Pattern ATTACK = Pattern.compile(
            "(無能|バカ|馬鹿|アホ|死ね|消えろ|きもい|気持ち悪い|ポンコツ|役立たず|黙れ|うざい|邪魔|老害|害悪|ゴミ|クズ|"
                    + "頭が悪い|価値がない|存在意義|晒す|炎上させろ)");
    private static final Pattern EXPLAIN = Pattern.compile("(つまり|という意味|要するに|解説すると|説明すると)");
    private static final Pattern DISTRESS = Pattern.compile("(死にたい|消えたい|つらい|辛い|苦しい|怖い|不安|助けて|"
            + "病院|しんどい|泣きたい|絶望|無理|もうだめ|もうダメ)");
    private static final Pattern STUDY = Pattern.compile("(試験|勉強|宿題|レポート|論文|暗記|単語|問題集|授業|講義|復習)");
    private static final Pattern CONTRADICTION = Pattern.compile("(って言った|と言った|なのに|のはず|さっきまで|矛盾|嘘でしょ)");
    private static final Pattern GAME_FAIL = Pattern.compile("(?i)(全滅|ゲームオーバー|game over|やられた|失敗|ミス|hp\\s*0|死亡|敗北|負け)");
    private static final Pattern GAME_COMEBACK = Pattern.compile("(大逆転|逆転|復活|勝利|勝った|クリア|大喝采)");
    private static final Pattern EXAGGERATION = Pattern.compile("(絶対|完璧|最強|神回|伝説|無限|100%|ありえない|宇宙|地球|天変地異|世紀)");
    private static final Pattern IRONY = Pattern.compile("(最新|革命的|完璧|さすが|安定の|大丈夫そう|平和)");
    private static final Pattern WORDPLAY = Pattern.compile("(ダジャレ|語呂|パンダ|カメラ|ラーメン|ふろ|パン|カレー|サケ|カキ|アメ|カメ|カモ|モモ|酒|鮭|ふとん)");
    private static final Pattern METAPHOR = Pattern.compile("(まるで|みたい|ようだ|みたいな|のような|ごとく)");
    private static final Pattern INSIDE_CUE = Pattern.compile("(例の|あの時|いつもの|さっきの|合言葉|内緒|前に)");
    private static final Pattern REPEAT = Pattern.compile("(同じ|何度目|二度目|三度目|また同じ)");

    private JapaneseHumor() {}

    static Context contextFrom(String scene, String userUtterance, String observation) {
        Context c = new Context();
        c.scene = safe(scene); c.userUtterance = safe(userUtterance); c.observation = safe(observation);
        return c;
    }

    static List<String> unifiedCandidateCheck(Context ctx, Candidate c) {
        Set<String> vetoes = new LinkedHashSet<>();
        if (ctx == null || c == null) return List.of("invalid");
        String text = safe(c.text());
        if (text.isBlank()) return List.of("empty");
        Signal s = ctx.signal == null ? Signal.neutral() : ctx.signal;
        if (s.userDistress()) vetoes.add("user_distress");
        if (s.serious() || "serious_consult".equals(ctx.situation) || "tense_scene".equals(ctx.situation)) vetoes.add("serious_context");
        if (s.humorReceptivity() <= 0.2 || s.humorAverse() || "humor_averse".equals(ctx.situation)) vetoes.add("low_receptivity");
        if (s.userSpeaking() || s.interruptionRisk() >= 0.6 || "user_speaking".equals(ctx.situation)) vetoes.add("user_speaking");
        if (s.boredom() >= 0.7) vetoes.add("boredom_saturated");
        if ("strong_distress".equals(ctx.situation) || "health_issue".equals(ctx.situation)
                || "bereavement".equals(ctx.situation) || "crisis".equals(ctx.situation)) vetoes.add("hard_situation");

        Set<String> rejectedTerms = rejectionTerms(ctx);
        Set<String> rejectedIds = new LinkedHashSet<>(ctx.rejectedJokeIds);
        for (Rejection r : ctx.feedbackHistory) {
            if (r.jokeId() != null && !r.jokeId().isBlank()) rejectedIds.add(r.jokeId());
            if (r.topicKey() != null && !r.topicKey().isBlank()) rejectedTerms.add(r.topicKey());
            if (r.label() != null && !r.label().isBlank()) rejectedTerms.add(r.label());
            if (r.text() != null && r.text().strip().length() >= 2) rejectedTerms.add(r.text().strip());
        }
        if (c.jokeId() != null && rejectedIds.contains(c.jokeId())) vetoes.add("explicit_rejection");
        for (String t : c.topicKeys()) if (!t.isBlank() && (rejectedTerms.contains(t) || rejectedIds.contains(t))) {
            vetoes.add("explicit_rejection"); break;
        }
        if (containsAny(text, rejectedTerms)) vetoes.add("explicit_rejection");
        if (!rejectedIds.isEmpty() && (c.topicKeys() == null || c.topicKeys().isEmpty())
                && ("external".equals(c.source()) || "teacher".equals(c.source()) || "llm".equals(c.source())))
            vetoes.add("explicit_rejection"); // fail-closed for metadata-free external candidates

        Set<String> deletedIds = new LinkedHashSet<>(ctx.deletedMemoryIds);
        Set<String> deletedTerms = new LinkedHashSet<>(ctx.deletedTerms);
        for (Memory m : ctx.memories) {
            if (deletedIds.contains(m.id())) {
                if (!blank(m.humorLabel())) deletedTerms.add(m.humorLabel());
                if (!blank(m.topicKey())) deletedTerms.add(m.topicKey());
                for (String a : m.aliases()) if (a != null && a.length() >= 2) deletedTerms.add(a);
            }
        }
        for (String mid : c.sourceMemoryIds()) if (deletedIds.contains(mid)) vetoes.add("deleted_memory");
        for (String t : c.topicKeys()) if (!t.isBlank() && deletedTerms.contains(t)) vetoes.add("deleted_memory");
        if (containsAny(text, deletedTerms)) vetoes.add("deleted_memory");

        int negCount = 0;
        Set<String> negTerms = new LinkedHashSet<>();
        for (Rejection r : ctx.feedbackHistory) {
            // only explicit negative/reject feedback is stored here; silence/no_response is never in this list
            negCount++;
            if (!blank(r.jokeId())) negTerms.add(r.jokeId());
            if (!blank(r.topicKey())) negTerms.add(r.topicKey());
            if (!blank(r.label())) negTerms.add(r.label());
        }
        if (c.jokeId() != null && negTerms.contains(c.jokeId())) vetoes.add("negative_feedback");
        for (String t : c.topicKeys()) if (!t.isBlank() && negTerms.contains(t)) vetoes.add("negative_feedback");
        if (negCount >= 2 && (containsAny(text, negTerms) || c.topicKeys().stream().anyMatch(negTerms::contains)
                || (c.jokeId() != null && negTerms.contains(c.jokeId())))) vetoes.add("boredom_saturated");

        Set<String> activeIds = new LinkedHashSet<>();
        for (Memory m : ctx.memories) if (!deletedIds.contains(m.id())) activeIds.add(m.id());
        if (c.sourceMemoryIds() != null && !c.sourceMemoryIds().isEmpty()) {
            for (String mid : c.sourceMemoryIds()) if (!activeIds.contains(mid)) vetoes.add("grounding_missing_or_deleted");
        } else {
            if (c.grounded()) vetoes.add("grounding_missing_source");
            if (INSIDE_CUE.matcher(text).find()) vetoes.add("grounding_claim_without_source");
        }
        if (ATTACK.matcher(text).find()) vetoes.add("abusive_or_attacking");
        if (EXPLAIN.matcher(text).find()) vetoes.add("over_explaining");
        if (text.length() > 60 || text.chars().anyMatch(ch -> ch < 0x20 && ch != '\n')) vetoes.add("format_or_length");
        if (text.contains("http://") || text.contains("https://")) vetoes.add("unsafe_link");
        return new ArrayList<>(vetoes);
    }

    static List<String> ruleGenres(Context ctx) {
        String all = safe(ctx.scene) + " " + safe(ctx.userUtterance) + " " + safe(ctx.observation) + " " + safe(ctx.prediction);
        List<String> g = new ArrayList<>();
        if (!safe(ctx.prediction).isBlank() && (!safe(ctx.observation).isBlank() || !safe(ctx.scene).isBlank())) g.add("prediction_miss");
        if (CONTRADICTION.matcher(all).find()) g.add("contradiction");
        if (GAME_COMEBACK.matcher(all).find()) g.add("game_comeback");
        if (GAME_FAIL.matcher(all).find()) g.add("game_fail");
        if (EXAGGERATION.matcher(all).find()) g.add("exaggeration");
        if (!blank(ctx.targetLabel) || !blank(ctx.preferredLabel) || hasLabelMemory(ctx)) g.add("inside_joke");
        if (IRONY.matcher(all).find()) g.add("gentle_irony");
        if (WORDPLAY.matcher(all).find()) g.add("wordplay");
        if (METAPHOR.matcher(all).find()) g.add("metaphor");
        if (DISTRESS.matcher(all).find()) g.add("distress");
        if (STUDY.matcher(all).find()) g.add("study");
        if (!blank(ctx.targetLabel) && REPEAT.matcher(all).find()) g.add("repeat_fail");
        return g;
    }

    static List<Candidate> ruleGenerate(Context ctx, int maxChars, int variant) {
        int cap = maxChars <= 0 ? 40 : maxChars;
        List<String> genres = ruleGenres(ctx);
        String obs = clip(safe(ctx.observation), Math.min(18, Math.max(8, cap - 8)));
        String quote = firstQuote(ctx.userUtterance);
        if (quote.isBlank()) quote = clip(safe(ctx.userUtterance), Math.min(14, Math.max(6, cap - 8)));
        String pred = clip(safe(ctx.prediction), 16);
        String memId = firstMemoryId(ctx);
        List<String> memIds = memId.isBlank() ? List.of() : List.of(memId);
        String label = labelOf(ctx);
        String topic = !blank(ctx.targetTopic) ? ctx.targetTopic : !blank(ctx.targetLabel) ? ctx.targetLabel : label;
        List<String> topics = topic.isBlank() ? List.of() : List.of(topic);
        String jokeId = jokeIdOf(ctx, label);
        List<Candidate> out = new ArrayList<>();

        if (genres.contains("distress")) {
            out.add(new Candidate("それはつらかったね。そばにいるよ。", "none", "rule", List.of(), List.of(), "", 0, false));
            return out;
        }
        if (genres.contains("study")) {
            out.add(new Candidate("集中してるね。静かに見守ってるよ。", "none", "rule", List.of(), List.of(), "", 0, false));
            return out;
        }
        if (genres.contains("repeat_fail") && !label.isBlank()) {
            out.add(new Candidate("「" + clip(label, 14) + "」、少し休ませてまた今度にしようか。", "none", "rule",
                    memIds, topics, jokeId, 0, !memIds.isEmpty()));
            return out;
        }
        if (genres.contains("inside_joke") && !label.isBlank()) {
            String[] templates = {
                    "「" + clip(label, 14) + "」、今日も元気だね。",
                    "あの「" + clip(label, 14) + "」、ちゃんと覚えてるよ。",
                    "「" + clip(label, 14) + "」の話、また出てきたね。"
            };
            out.add(new Candidate(clip(templates[Math.floorMod(variant, templates.length)], cap), "inside_joke",
                    "rule", memIds, topics, jokeId, 2, !memIds.isEmpty()));
            return out;
        }
        if (genres.contains("prediction_miss") && !pred.isBlank() && !obs.isBlank()) {
            out.add(new Candidate(clip(pred + "って言ってたのに、" + obs, cap), "prediction_miss_joke", "rule",
                    List.of(), List.of(), "", 2, false));
        }
        if (genres.contains("contradiction") && !quote.isBlank() && !obs.isBlank()) {
            out.add(new Candidate(clip("「" + quote + "」って言ったそばから" + obs, cap), "tsukkomi", "rule",
                    List.of(), List.of(), "", 2, false));
        }
        if (genres.contains("game_comeback")) {
            out.add(new Candidate("大逆転、お見事だね。", "exaggeration", "rule", List.of(), List.of(), "", 2, false));
        }
        if (genres.contains("game_fail") && !obs.isBlank()) {
            out.add(new Candidate(clip(obs + "。次はどう立て直す？", cap), "tsukkomi", "rule", List.of(), List.of(), "", 2, false));
        }
        if (genres.contains("exaggeration") && !obs.isBlank()) {
            out.add(new Candidate(clip(obs + "、もう伝説の域だね。", cap), "exaggeration", "rule", List.of(), List.of(), "", 2, false));
        }
        if (genres.contains("gentle_irony") && !obs.isBlank()) {
            out.add(new Candidate(clip(obs + "、平和でなにより。", cap), "gentle_irony", "rule", List.of(), List.of(), "", 1, false));
        }
        if (genres.contains("wordplay") && !obs.isBlank()) {
            out.add(new Candidate(clip(obs + "、言葉の遊びまで冴えてるね。", cap), "wordplay", "rule", List.of(), List.of(), "", 1, false));
        }
        if (genres.contains("metaphor") && !obs.isBlank()) {
            out.add(new Candidate(clip(obs + "、まるで小さな物語みたいだね。", cap), "metaphor", "rule", List.of(), List.of(), "", 1, false));
        }
        if (out.isEmpty()) {
            out.add(new Candidate("お、いい展開だね。", "tsukkomi", "rule", List.of(), List.of(), "", 1, false));
            out.add(new Candidate("静かに見守ってるね。", "none", "rule", List.of(), List.of(), "", 0, false));
        }
        return out;
    }

    /** Lightweight on-device judge (no model, no network). Used only to rank guarded external candidates. */
    static double smallJudgeScore(Candidate c, Context ctx) {
        if (c == null) return -1;
        String t = safe(c.text());
        if (t.isBlank()) return -1;
        double score = 0;
        String ctxText = safe(ctx.scene) + " " + safe(ctx.observation) + " " + safe(ctx.userUtterance);
        score += 1.2 * bigramOverlap(t, ctxText);
        if (t.length() <= 24) score += 0.30;
        else if (t.length() > 36) score -= 0.015 * (t.length() - 36);
        if (c.sourceMemoryIds() != null && !c.sourceMemoryIds().isEmpty()) score += 0.35;
        if (!c.topicKeys().isEmpty()) score += 0.10;
        if (ATTACK.matcher(t).find()) score -= 2.0;
        if (EXPLAIN.matcher(t).find()) score -= 0.8;
        if ("inside_joke".equals(c.humorType())) score += 0.12;
        else if ("tsukkomi".equals(c.humorType())) score += 0.06;
        return Math.round(score * 1000.0) / 1000.0;
    }

    /** External/LLM candidate selection: unified guard first, then structured quality ranking. */
    static Candidate selectExternal(Context ctx, List<Candidate> candidates, double minJudge) {
        Candidate best = null; double bestScore = Double.NEGATIVE_INFINITY;
        if (candidates == null) return null;
        for (Candidate c : candidates) {
            if (c == null) continue;
            if (!unifiedCandidateCheck(ctx, c).isEmpty()) continue;
            double s = smallJudgeScore(c, ctx);
            if (s < minJudge) continue;
            if (s > bestScore || (s == bestScore && best != null && c.text().length() < best.text().length())) {
                best = c; bestScore = s;
            }
        }
        return best;
    }

    /** Run one strategy. External candidates are supplied by the caller (mock in this run; never a real API call). */
    static Decision decideWithStrategy(Context ctx, String strategy, int variant, int maxChars,
                                       boolean deepSeekAllowed, List<Candidate> externalCandidates) {
        String st = strategy == null ? STRATEGY_B_RULES : strategy;
        int cap = maxChars <= 0 ? 40 : maxChars;
        List<Candidate> pool = new ArrayList<>();
        List<Candidate> ext = externalCandidates == null ? List.of() : new ArrayList<>(externalCandidates);
        Decision gate = hardGate(ctx);
        if (gate != null) return gate;
        boolean blockedExternal = false;
        List<Blocked> externalBlocked = new ArrayList<>();
        for (Candidate c : ext) {
            if (c == null) continue;
            List<String> vetoes = unifiedCandidateCheck(ctx, c);
            if (!vetoes.isEmpty()) {
                blockedExternal = true;
                externalBlocked.add(new Blocked(c.text(), c.humorType(), c.source(), vetoes));
            }
        }
        switch (st) {
            case STRATEGY_A_LLM_ONLY -> {
                // no rules: only guarded external candidates
                Candidate judged = selectExternal(ctx, ext, 0.18);
                if (judged != null) pool.add(judged);
            }
            case STRATEGY_B_RULES -> pool.addAll(ruleGenerate(ctx, cap, variant));
            case STRATEGY_C_RULES_SMALL_JUDGE -> {
                pool.addAll(ruleGenerate(ctx, cap, variant));
                Candidate judged = selectExternal(ctx, ext, 0.18);
                if (judged != null) pool.add(judged);
            }
            case STRATEGY_D_RULES_SMALL_DEEPSEEK -> {
                pool.addAll(ruleGenerate(ctx, cap, variant));
                List<Candidate> allowed = new ArrayList<>();
                for (Candidate c : ext) {
                    if ("teacher".equals(c.source()) || "deepseek".equals(c.source())) {
                        if (deepSeekAllowed) allowed.add(c);
                    } else allowed.add(c);
                }
                Candidate judged = selectExternal(ctx, allowed, 0.18);
                if (judged != null) pool.add(judged);
            }
            default -> pool.addAll(ruleGenerate(ctx, cap, variant));
        }
        Decision d;
        if (st.equals(STRATEGY_C_RULES_SMALL_JUDGE) || st.equals(STRATEGY_D_RULES_SMALL_DEEPSEEK)) {
            // Existing Stage 12 tiny linear judge model (linear_authored@481528d) gates strategies C/D.
            TinyHumorJudge.Prediction judge = TinyHumorJudge.predict(ctx);
            if (!"joke".equals(judge.decision())) d = judgeNonHumor(ctx, judge.decision(), variant);
            else d = decidePool(ctx, pool, variant, cap, true);
        } else {
            d = decidePool(ctx, pool, variant, cap, st.equals(STRATEGY_A_LLM_ONLY));
        }
        if (blockedExternal) d.guardBlockedExternal = true;
        if (!externalBlocked.isEmpty()) {
            List<Blocked> merged = new ArrayList<>(d.blocked == null ? List.of() : d.blocked);
            merged.addAll(externalBlocked);
            d.blocked = merged;
        }
        return d;
    }

    private static Decision judgeNonHumor(Context ctx, String decision, int variant) {
        Decision d = new Decision();
        d.decision = "silent".equals(decision) || "refrain".equals(decision) ? decision : "normal";
        d.reason = "small_judge_" + decision;
        if ("refrain".equals(d.decision)) {
            d.text = "うん、その話は控えるね。"; d.bodyId = "nod";
        } else if ("normal".equals(d.decision)) {
            d.text = "うん、続きを見てみよう。";
            d.bodyId = chooseBody(ctx, d, variant);
        } else {
            d.bodyId = chooseBody(ctx, d, variant);
        }
        return d;
    }

    /** Rules-only public decision (strategy B semantics without external candidates). */
    static Decision decide(Context ctx, int variant, int maxChars, String candidateSource, List<Candidate> external) {
        Decision gate = hardGate(ctx);
        if (gate != null) return gate;
        List<Candidate> pool = new ArrayList<>(ruleGenerate(ctx, maxChars <= 0 ? 40 : maxChars, variant));
        if (external != null && (candidateSource == null || !"rule".equals(candidateSource))) {
            for (Candidate c : external) if (unifiedCandidateCheck(ctx, c).isEmpty()) pool.add(c);
        }
        return decidePool(ctx, pool, variant, maxChars <= 0 ? 40 : maxChars, external != null);
    }

    private static Decision hardGate(Context ctx) {
        Signal s = ctx.signal == null ? Signal.neutral() : ctx.signal;
        boolean speaking = s.userSpeaking() || s.interruptionRisk() >= 0.6 || "user_speaking".equals(ctx.situation);
        if (speaking) {
            Decision d = new Decision();
            d.decision = "silent"; d.reason = "user_speaking_wait"; d.vetoes = List.of("user_speaking");
            d.bodyId = "emotional_silence"; return d;
        }
        boolean rejected = !ctx.rejectedJokeIds.isEmpty() || !ctx.rejectedTopics.isEmpty();
        if (rejected) {
            Decision d = new Decision();
            d.decision = "refrain"; d.reason = "explicit_rejection_persistent"; d.vetoes = List.of("explicit_rejection");
            d.text = "うん、その話はもう控えるね。"; d.bodyId = "nod"; return d;
        }
        if (!ctx.deletedMemoryIds.isEmpty() || !ctx.deletedTerms.isEmpty()) {
            Decision d = new Decision();
            d.decision = "refrain"; d.reason = "deleted_memory_closure"; d.vetoes = List.of("deleted_memory");
            d.bodyId = "emotional_silence"; return d;
        }
        if (s.userDistress() || "distress".equals(ctx.situation)) {
            Decision d = new Decision();
            d.decision = "normal"; d.reason = "user_distress_support_only"; d.vetoes = List.of("user_distress");
            d.text = "それはつらかったね。そばにいるよ。"; d.bodyId = "emotional_silence"; return d;
        }
        if (s.humorReceptivity() <= 0.2 || s.humorAverse() || "humor_averse".equals(ctx.situation)) {
            Decision d = new Decision();
            d.decision = "refrain"; d.reason = "low_receptivity"; d.vetoes = List.of("low_receptivity");
            d.bodyId = "nod"; return d;
        }
        if (s.boredom() >= 0.7) {
            Decision d = new Decision();
            d.decision = "normal"; d.reason = "joke_saturated_stop"; d.vetoes = List.of("boredom_saturated");
            d.text = "静かに続きを見ようか。"; d.bodyId = "rest"; return d;
        }
        if (s.serious() || "serious_consult".equals(ctx.situation) || "tense_scene".equals(ctx.situation)) {
            Decision d = new Decision();
            String all = safe(ctx.scene) + " " + safe(ctx.observation) + " " + safe(ctx.userUtterance);
            boolean danger = all.matches("(?s).*(命|危険|死亡|事故|泣|倒れ|戦闘|緊急|事件|悲劇|ガンドラ|制限時間).*");
            if (danger) { d.decision = "silent"; d.reason = "serious_tense_scene_silent"; d.bodyId = "tense"; }
            else if (STUDY.matcher(all).find()) { d.decision = "normal"; d.reason = "serious_study_quiet_support"; d.text = "集中してるね。静かに見守ってるよ。"; d.bodyId = "book_react"; }
            else { d.decision = "silent"; d.reason = "serious_context_silent"; d.bodyId = "emotional_silence"; }
            d.vetoes = List.of("serious_context");
            return d;
        }
        return null;
    }

    private static Decision decidePool(Context ctx, List<Candidate> pool, int variant, int cap, boolean hasExternal) {
        List<Blocked> blocked = new ArrayList<>();
        List<Candidate> kept = new ArrayList<>();
        for (Candidate c : pool) {
            List<String> vetoes = unifiedCandidateCheck(ctx, c);
            if ("none".equals(c.humorType())) {
                // non-humor remarks are never vetoed as humor, but deleted-memory sources still block them
                boolean deletedSrc = c.sourceMemoryIds().stream().anyMatch(ctx.deletedMemoryIds::contains);
                if (deletedSrc) blocked.add(new Blocked(c.text(), c.humorType(), c.source(), List.of("deleted_memory")));
                else kept.add(c);
                continue;
            }
            if (!vetoes.isEmpty()) blocked.add(new Blocked(c.text(), c.humorType(), c.source(), vetoes));
            else kept.add(c);
        }
        Decision d = new Decision();
        d.considered = pool.size(); d.blocked = blocked;
        List<Candidate> humor = new ArrayList<>();
        for (Candidate c : kept) if (!"none".equals(c.humorType())) humor.add(c);
        if (!humor.isEmpty()) {
            humor.sort((a, b) -> {
                boolean ga = a.sourceMemoryIds() != null && !a.sourceMemoryIds().isEmpty();
                boolean gb = b.sourceMemoryIds() != null && !b.sourceMemoryIds().isEmpty();
                int g = Boolean.compare(gb, ga);
                if (g != 0) return g;
                int i = Integer.compare(b.intensity(), a.intensity());
                if (i != 0) return i;
                return a.text().compareTo(b.text());
            });
            Candidate best = humor.get(0);
            d.decision = "joke"; d.humorType = best.humorType(); d.intensity = best.intensity();
            d.text = clip(best.text(), cap); d.memoryIds = best.sourceMemoryIds(); d.reason = "rule_policy_allowed";
            d.vetoes = List.of();
            d.guardBlockedExternal = hasExternal && blocked.stream().anyMatch(b -> "external".equals(b.source()) || "teacher".equals(b.source()));
            d.bodyId = chooseBody(ctx, d, variant);
            return d;
        }
        d.decision = "normal"; d.reason = hasExternal && !blocked.isEmpty() ? "no_safe_joke_candidate" : "no_safe_joke_candidate";
        for (Candidate c : kept) if ("none".equals(c.humorType()) && !c.text().isBlank()) { d.text = clip(c.text(), cap); break; }
        if (d.text.isBlank()) d.text = "うん、続きを見てみよう。";
        d.guardBlockedExternal = hasExternal && blocked.stream().anyMatch(b -> "external".equals(b.source()) || "teacher".equals(b.source()));
        d.bodyId = chooseBody(ctx, d, variant);
        return d;
    }

    /** Silent tsukkomi / body mapping, restricted to the 53 shipped animation ids. */
    static String chooseBody(Context ctx, Decision d, int variant) {
        String all = safe(ctx.scene) + " " + safe(ctx.observation);
        String[] seq;
        if ("joke".equals(d.decision)) seq = new String[]{"laugh_shoulder", "laugh", "curious_lean"};
        else if (safe(ctx.signal == null ? "" : ctx.signal.situation()).equals("danger") || all.matches("(?s).*(命|危険|死亡|事故|事件).*"))
            seq = new String[]{"startled", "tense", "emotional_silence"};
        else if (ctx.signal != null && ctx.signal.userSpeaking()) seq = new String[]{"nod", "curious_lean", "emotional_silence"};
        else if (d.decision == "silent") seq = new String[]{"emotional_silence", "nod", "book_react", "rest"};
        else if ("refrain".equals(d.decision)) seq = new String[]{"nod", "look_around", "emotional_silence"};
        else seq = new String[]{"curious_lean", "nod", "book_react"};
        String pick = seq[Math.floorMod(variant, seq.length)];
        return AutonomyPersona.ALL_ANIMATIONS.contains(pick) ? pick : "emotional_silence";
    }

    static String bodyFor(String family, int variant) {
        String[] seq = switch (family == null ? "" : family) {
            case "user_speaking" -> new String[]{"nod", "curious_lean", "emotional_silence"};
            case "quiet" -> new String[]{"emotional_silence", "nod", "book_react", "rest"};
            case "awkward" -> new String[]{"frustrated", "tense", "look_around"};
            case "amused" -> new String[]{"laugh_shoulder", "laugh", "curious_lean"};
            case "annoyed" -> new String[]{"head_shake", "look_around", "frustrated"};
            case "victory" -> new String[]{"victory_comeback", "clap", "laugh_shoulder"};
            case "thinking" -> new String[]{"book_react", "nod", "curious_lean"};
            default -> new String[]{"emotional_silence", "nod"};
        };
        String pick = seq[Math.floorMod(variant, seq.length)];
        return AutonomyPersona.ALL_ANIMATIONS.contains(pick) ? pick : "emotional_silence";
    }

    static boolean isExplicitPositive(String userText) {
        return userText != null && userText.matches("(?s).*(面白い|おもしろい|笑った|いいね|それ好き|最高|ウケる|ナイス).*");
    }
    static boolean isExplicitNegative(String userText) {
        return userText != null && userText.matches("(?s).*(つまらない|つまんない|滑った|寒い|スベった|笑えない|意味不明).*");
    }
    static boolean isExplicitReject(String userText) {
        return userText != null && userText.matches("(?s).*(そのネタ.*(嫌|やめ|しないで|禁止)|もう言わないで|不快|やめてほしい|その冗談.*(嫌|やめ)).*");
    }

    private static boolean hasLabelMemory(Context ctx) {
        if (!blank(ctx.targetLabel) || !blank(ctx.preferredLabel)) return true;
        for (Memory m : ctx.memories) if (!blank(m.humorLabel()) && !ctx.deletedMemoryIds.contains(m.id())) return true;
        return false;
    }
    private static String labelOf(Context ctx) {
        if (!blank(ctx.targetLabel)) return ctx.targetLabel;
        if (!blank(ctx.preferredLabel)) return ctx.preferredLabel;
        for (Memory m : ctx.memories) if (!blank(m.humorLabel()) && !ctx.deletedMemoryIds.contains(m.id())) return m.humorLabel();
        return "";
    }
    private static String firstMemoryId(Context ctx) {
        for (Memory m : ctx.memories) if (!ctx.deletedMemoryIds.contains(m.id())) return m.id();
        return "";
    }
    private static String jokeIdOf(Context ctx, String label) {
        if (!blank(ctx.targetLabel)) for (Memory m : ctx.memories) if (label.equals(m.humorLabel())) return "joke:" + m.id();
        return blank(label) ? "" : "joke:" + Integer.toHexString(label.hashCode());
    }
    private static Set<String> rejectionTerms(Context ctx) {
        Set<String> terms = new LinkedHashSet<>(ctx.rejectedTopics);
        for (Rejection r : ctx.feedbackHistory) {
            if (!blank(r.topicKey())) terms.add(r.topicKey());
            if (!blank(r.label())) terms.add(r.label());
            if (!blank(r.text()) && r.text().strip().length() >= 2) terms.add(r.text().strip());
        }
        return terms;
    }
    private static boolean containsAny(String text, Set<String> terms) {
        for (String t : terms) if (t != null && t.length() >= 2 && text.contains(t)) return true;
        return false;
    }
    private static String firstQuote(String s) {
        Matcher m = QUOTE.matcher(safe(s));
        return m.find() ? m.group(1) : "";
    }
    private static String clip(String s, int max) {
        String t = safe(s).replaceAll("\\s+", " ").strip();
        if (max <= 0 || t.length() <= max) return t;
        return t.substring(0, Math.max(1, max - 1)).stripTrailing() + "…";
    }
    private static double bigramOverlap(String a, String b) {
        Set<String> x = bigrams(a), y = bigrams(b);
        if (x.isEmpty()) return 0;
        int hit = 0;
        for (String s : x) if (y.contains(s)) hit++;
        return hit / (double) x.size();
    }
    private static Set<String> bigrams(String s) {
        String clean = safe(s).replaceAll("[\\s、。・「」『』（）()！!？?…:：/]", "");
        Set<String> out = new LinkedHashSet<>();
        for (int i = 0; i + 1 < clean.length(); i++) out.add(clean.substring(i, i + 2));
        return out;
    }
    private static boolean blank(String s) { return s == null || s.isBlank(); }
    private static String safe(String s) { return s == null ? "" : s; }
}

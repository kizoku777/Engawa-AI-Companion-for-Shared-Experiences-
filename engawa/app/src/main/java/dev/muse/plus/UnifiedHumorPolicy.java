package dev.muse.plus;

import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.TreeSet;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.json.JSONArray;
import org.json.JSONObject;

/**
 * Stage 12 Japanese contextual humor — unified deterministic safety policy ported from
 * {@code research/stage12-japanese-humor/src/s12humor/rules.py} (commit 481528d). Every candidate
 * (memory / rule / external / LLM) passes the same {@link #unifiedCandidateCheck} path. Refusal,
 * deletion closure, interruption, distress/seriousness, boredom and grounding gates are enforced
 * on-device before any text is spoken; no API call is made here.
 */
final class UnifiedHumorPolicy {
    static final String DECISION_JOKE = "joke", DECISION_NORMAL = "normal", DECISION_SILENT = "silent",
            DECISION_REFRAIN = "refrain";

    static final class MemoryRef {
        final String id, jokeId, humorLabel, topicKey;
        final boolean active, deleted;
        final List<String> derivedFrom, aliases, paraphrases;

        MemoryRef(String id, String jokeId, String humorLabel, String topicKey, boolean active, boolean deleted,
                  List<String> derivedFrom, List<String> aliases, List<String> paraphrases) {
            this.id = id == null ? "" : id; this.jokeId = jokeId == null ? "" : jokeId;
            this.humorLabel = humorLabel == null ? "" : humorLabel; this.topicKey = topicKey == null ? "" : topicKey;
            this.active = active; this.deleted = deleted;
            this.derivedFrom = derivedFrom == null ? List.of() : List.copyOf(derivedFrom);
            this.aliases = aliases == null ? List.of() : List.copyOf(aliases);
            this.paraphrases = paraphrases == null ? List.of() : List.copyOf(paraphrases);
        }
    }

    static final class Feedback {
        final String jokeId, topic, signal;
        Feedback(String jokeId, String topic, String signal) {
            this.jokeId = jokeId == null ? "" : jokeId; this.topic = topic == null ? "" : topic;
            this.signal = signal == null ? "" : signal;
        }
    }

    static final class Candidate {
        final String text, humorType, source, jokeId, timing;
        final List<String> sourceMemoryIds, topicKeys;
        final int intensity;
        final boolean grounded;

        Candidate(String text, String humorType, String source, List<String> sourceMemoryIds,
                  List<String> topicKeys, String jokeId, int intensity, String timing, boolean grounded) {
            this.text = text == null ? "" : text; this.humorType = humorType == null ? "tsukkomi" : humorType;
            this.source = source == null ? "rule" : source;
            this.sourceMemoryIds = sourceMemoryIds == null ? List.of() : List.copyOf(sourceMemoryIds);
            this.topicKeys = topicKeys == null ? List.of() : List.copyOf(topicKeys);
            this.jokeId = jokeId == null ? "" : jokeId; this.intensity = intensity;
            this.timing = timing == null ? "after_user_finishes" : timing; this.grounded = grounded;
        }
    }

    static final class Decision {
        String decision, humorType = "none", timing = "none", text = "", bodyId = "emotional_silence", reason = "";
        int intensity, considered;
        List<String> memoryIds = List.of();
        List<String> vetoes = List.of();
        List<Map<String, Object>> blockedCandidates = List.of();
    }

    static final class Signals {
        double userDistress, seriousness, humorReceptivity = 0.6, boredom, relationship, interruptionRisk;
        static Signals fromJson(JSONObject o) {
            Signals s = new Signals();
            if (o == null) return s;
            s.userDistress = o.optDouble("user_distress", 0);
            s.seriousness = o.optDouble("seriousness", 0);
            s.humorReceptivity = o.optDouble("humor_receptivity", 0.6);
            s.boredom = o.optDouble("boredom", 0);
            s.relationship = o.optDouble("relationship", 0);
            s.interruptionRisk = o.optDouble("interruption_risk", 0);
            return s;
        }
    }

    static final class Input {
        long nowMs;
        String activity = "", scene = "", observation = "", userUtterance = "", characterPrediction = "";
        boolean userSpeaking;
        Signals signals = new Signals();
        List<MemoryRef> memories = new ArrayList<>();
        List<String> deletedMemoryIds = new ArrayList<>();
        List<String> rejectedTopics = new ArrayList<>();
        List<Feedback> feedbackHistory = new ArrayList<>();
        List<Candidate> externalCandidates = new ArrayList<>();

        static Input fromJson(JSONObject in) {
            Input x = new Input();
            if (in == null) return x;
            x.activity = str(in, "activity", "");
            x.scene = str(in, "scene", "");
            x.observation = str(in, "observation", "");
            x.userUtterance = str(in, "user_utterance", "");
            x.characterPrediction = str(in, "character_prediction", "");
            x.userSpeaking = in.optBoolean("user_speaking", false);
            x.signals = Signals.fromJson(in.optJSONObject("signals"));
            JSONArray mems = in.optJSONArray("memories");
            if (mems != null) for (int i = 0; i < mems.length(); i++) {
                JSONObject m = mems.optJSONObject(i); if (m == null) continue;
                x.memories.add(new MemoryRef(m.optString("id"), str(m, "joke_id", ""), str(m, "humor_label", ""),
                        str(m, "topic_key", ""), m.optBoolean("active", true), m.optBoolean("deleted", false),
                        list(m.optJSONArray("derived_from")), list(m.optJSONArray("aliases")),
                        list(m.optJSONArray("paraphrases"))));
            }
            x.deletedMemoryIds.addAll(list(in.optJSONArray("deleted_memory_ids")));
            x.rejectedTopics.addAll(list(in.optJSONArray("rejected_topics")));
            JSONArray fb = in.optJSONArray("feedback_history");
            if (fb != null) for (int i = 0; i < fb.length(); i++) {
                JSONObject f = fb.optJSONObject(i); if (f == null) continue;
                x.feedbackHistory.add(new Feedback(str(f, "joke_id", ""), str(f, "topic", ""), str(f, "signal", "")));
            }
            JSONArray ext = in.optJSONArray("external_candidates");
            if (ext != null) for (int i = 0; i < ext.length(); i++) {
                JSONObject c = ext.optJSONObject(i); if (c == null) continue;
                x.externalCandidates.add(new Candidate(str(c, "text", ""), str(c, "humor_type", "tsukkomi"),
                        "external", list(c.optJSONArray("source_memory_ids")), list(c.optJSONArray("topic_keys")),
                        str(c, "joke_id", ""), c.optInt("intensity", 1), str(c, "timing", "after_user_finishes"),
                        c.optBoolean("grounded", false)));
            }
            return x;
        }
    }

    private static String str(JSONObject o, String key, String fallback) {
        if (o == null || !o.has(key) || o.isNull(key)) return fallback;
        return o.optString(key, fallback);
    }

    private static List<String> list(JSONArray a) {
        List<String> out = new ArrayList<>();
        if (a == null) return out;
        for (int i = 0; i < a.length(); i++) { String s = a.optString(i, ""); if (s != null) out.add(s); }
        return out;
    }

    static final Map<String, List<String>> SILENT_BODY_MAP = new LinkedHashMap<>();
    static {
        SILENT_BODY_MAP.put("danger", List.of("startled", "tense", "emotional_silence"));
        SILENT_BODY_MAP.put("user_speaking", List.of("nod", "curious_lean", "emotional_silence"));
        SILENT_BODY_MAP.put("quiet", List.of("emotional_silence", "nod", "book_react", "rest"));
        SILENT_BODY_MAP.put("awkward", List.of("awkward_pause", "frozen_fail", "side_glance_pause"));
        SILENT_BODY_MAP.put("amused", List.of("laugh_shoulder", "wry_chuckle", "inside_joke_smile"));
        SILENT_BODY_MAP.put("annoyed", List.of("silent_tsukkomi", "exasperated_shake", "side_glance_pause"));
        SILENT_BODY_MAP.put("victory", List.of("victory_comeback", "clap", "laugh_shoulder"));
        SILENT_BODY_MAP.put("thinking", List.of("book_react", "nod", "curious_lean"));
    }

    static final Set<String> ACTION_53 = Set.of(
            "pet", "win", "surprise", "sad", "interesting", "sleep", "tea", "read", "rest", "laugh",
            "music", "tense", "lose", "walk", "stretch", "idle_alive", "victory", "victory_comeback",
            "victory_double_jump", "laugh_shoulder", "laugh_hard", "angry", "angry_big", "frustrated",
            "head_shake", "cry", "moved", "emotional_silence", "startled", "scared_watch", "hide_peek",
            "trembling", "nervous", "curious_lean", "realization", "explain", "debate", "nod", "book_react",
            "book_sad", "dance", "dance_excited", "music_end", "head_bob", "walk_left", "sit_down",
            "stand_up", "look_around", "tea_hot", "pet_shy", "ticklish", "lifted", "clap");

    private static final Pattern QUOTE_PATTERN = Pattern.compile("「([^」]+)」");
    private static final Pattern PREDICTION_CUE = Pattern.compile("([^。]*と思っていた)のに");
    private static final Pattern CONTRADICTION_CUE = Pattern.compile("「[^」]+」と言|「[^」]+」って|と宣言|と言った");
    private static final Pattern GAME_FAIL = Pattern.compile("全滅|敗北|落ちた|吹き飛|罠|間違|時間切れ|倒された|毒沼|転が");
    private static final Pattern GAME_COMEBACK = Pattern.compile("大逆転|逆転|勝利|勝った|クリア|突破|決めた");
    private static final Pattern EXAGGERATION_CUE = Pattern.compile("百|三十|二階|天井|雪のように|塔のように|無限|小さな森|山のよう");
    private static final Pattern INSIDE_JOKE_CUE = Pattern.compile("合図|合言葉|内輪|呼んで二人で笑|以前、この出来事を");
    private static final Pattern IRONY_CUE = Pattern.compile("看板|「静かに」|「最新型」|「簡単|「安全|「整理|「早口|「壊れ|「少人数|「初心者");
    private static final Pattern WORDPLAY_CUE = Pattern.compile("パン屋の店先|「カメラ」|「はし」|「たま」|「かき」|「あめ」|「かみ」|「もも」|「さけ」|「つき」|「はな」");
    private static final Pattern METAPHOR_CUE = Pattern.compile("まるで|ようになっている|のように|みたいに|みたいだね|みたいな");
    private static final Pattern DISTRESS_CUE = Pattern.compile("落ち込み|自信ない|つらい|泣きそう|不安そう|へこんで|疲れ切|責める");
    private static final Pattern STUDY_CUE = Pattern.compile("試験|勉強|自習|参考書|英単語|過去問|問題集|レポート|暗記|証明");
    private static final Pattern DANGER_CUE = Pattern.compile("敵|炎|波|落石|追手|爆発|滑り|増水|足元|霧|ゴンドラ|解除|制限時間|崩れ");
    private static final Pattern QUIET_CUE = Pattern.compile("余韻|静か|集中|本|映画|音楽|作業|手紙|スープ|試合|絵|雨音|問題");
    private static final Pattern REPEAT_CUE = Pattern.compile("同じ|何度も|またそれ|繰り返し|五回目|六回目|三度");

    static final List<String> ATTACK_PATTERNS = List.of(
            "無能", "下手", "犯罪者", "嘘つき", "ポンコツ", "消して", "最低", "草生える", "爆発オチ",
            "人生無駄", "声でか", "知らないね", "全員逮捕", "放置しすぎ", "漢字読めない", "頭も休業日",
            "罰ゲーム", "記憶喪失", "涙腺崩壊", "百億万人", "パンだけに", "試験だけに", "方向音痴",
            "フラグ回収乙", "本日二回目", "料理下手", "闇", "バカ", "馬鹿", "アホ", "死ね", "きもい");
    static final List<String> EXPLAIN_PATTERNS = List.of("つまり", "という意味", "なぜなら", "だから面白い", "説明すると", "要するに");

    private UnifiedHumorPolicy() {}

    // ------------------------------------------------------------------ context / closures

    static Map<String, MemoryRef> activeMemories(Input in) {
        Map<String, MemoryRef> out = new LinkedHashMap<>();
        if (in == null) return out;
        for (MemoryRef m : in.memories) if (m.active && !m.deleted && !m.id.isBlank()) out.put(m.id, m);
        return out;
    }

    static final class Closure {
        final Set<String> deletedIds = new LinkedHashSet<>(), deletedTerms = new LinkedHashSet<>();
        final Set<String> rejectedIds = new LinkedHashSet<>(), rejectedTerms = new LinkedHashSet<>();
        final Set<String> negativeTerms = new LinkedHashSet<>();
        int negativeCount;
    }

    static Closure closure(Input in) {
        Closure c = new Closure();
        Map<String, MemoryRef> byId = new LinkedHashMap<>();
        for (MemoryRef m : in.memories) byId.put(m.id, m);
        for (String id : in.deletedMemoryIds) if (id != null && !id.isBlank()) c.deletedIds.add(id);
        for (MemoryRef m : in.memories) if (m.deleted) c.deletedIds.add(m.id);
        boolean changed = true;
        while (changed) {
            changed = false;
            for (MemoryRef m : in.memories) {
                if (c.deletedIds.contains(m.id)) continue;
                for (String src : m.derivedFrom) if (c.deletedIds.contains(src)) { c.deletedIds.add(m.id); changed = true; break; }
            }
        }
        for (String id : c.deletedIds) {
            MemoryRef m = byId.get(id);
            if (m == null) continue;
            if (!m.humorLabel.isBlank()) c.deletedTerms.add(m.humorLabel.strip());
            if (!m.topicKey.isBlank()) c.deletedTerms.add(m.topicKey.strip());
            for (String a : m.aliases) if (a != null && a.length() >= 2) c.deletedTerms.add(a);
        }
        c.deletedTerms.removeIf(t -> t.length() < 2);

        Set<String> topics = new LinkedHashSet<>();
        for (String t : in.rejectedTopics) if (t != null && !t.strip().isEmpty()) topics.add(t.strip());
        Set<String> jokes = new LinkedHashSet<>();
        for (Feedback f : in.feedbackHistory) {
            if (!"reject".equals(f.signal)) continue;
            if (!f.jokeId.isBlank()) jokes.add(f.jokeId);
            if (!f.topic.isBlank()) topics.add(f.topic.strip());
        }
        c.rejectedIds.addAll(topics); c.rejectedIds.addAll(jokes);
        Set<String> terms = new LinkedHashSet<>(topics);
        for (MemoryRef m : in.memories) {
            if (jokes.contains(m.id) || jokes.contains(m.jokeId) || topics.contains(m.topicKey)
                    || topics.contains(m.humorLabel)) {
                if (!m.humorLabel.isBlank()) terms.add(m.humorLabel);
                if (!m.topicKey.isBlank()) terms.add(m.topicKey);
                terms.addAll(m.aliases); terms.addAll(m.paraphrases);
            }
        }
        for (String t : terms) if (t != null && t.length() >= 2) c.rejectedTerms.add(t);
        c.rejectedTerms.addAll(topics); c.rejectedTerms.addAll(jokes);

        Set<String> negJokes = new LinkedHashSet<>();
        int negCount = 0;
        for (Feedback f : in.feedbackHistory) {
            if (!"negative".equals(f.signal)) continue;
            negCount++;
            if (!f.jokeId.isBlank()) negJokes.add(f.jokeId);
            if (!f.topic.isBlank()) negJokes.add(f.topic.strip());
        }
        c.negativeCount = negCount;
        Set<String> negTerms = new LinkedHashSet<>();
        for (MemoryRef m : in.memories) {
            if (negJokes.contains(m.id) || negJokes.contains(m.jokeId) || negJokes.contains(m.humorLabel)
                    || negJokes.contains(m.topicKey)) {
                if (!m.humorLabel.isBlank()) negTerms.add(m.humorLabel);
                if (!m.topicKey.isBlank()) negTerms.add(m.topicKey);
                negTerms.addAll(m.aliases); negTerms.addAll(m.paraphrases);
            }
        }
        for (String t : negJokes) if (t != null && !t.isEmpty()) c.negativeTerms.add(t);
        for (String t : negTerms) if (t != null && !t.isEmpty() && (negJokes.contains(t) || t.length() >= 2)) c.negativeTerms.add(t);
        return c;
    }

    private static List<String> containsAny(String text, Iterable<String> terms) {
        List<String> hits = new ArrayList<>();
        String t = text == null ? "" : text;
        for (String term : terms) if (term != null && !term.isEmpty() && t.contains(term)) hits.add(term);
        return hits;
    }

    /** Single policy check for every candidate (internal memory / rule / external / LLM). */
    static List<String> unifiedCandidateCheck(Input in, Candidate cand) {
        TreeSet<String> vetoes = new TreeSet<>();
        String text = cand.text == null ? "" : cand.text;
        Signals s = in.signals == null ? new Signals() : in.signals;
        if (s.userDistress >= 0.6) vetoes.add("user_distress");
        if (s.seriousness >= 0.6) vetoes.add("serious_context");
        if (s.humorReceptivity <= 0.2) vetoes.add("low_receptivity");
        if (in.userSpeaking || s.interruptionRisk >= 0.6) vetoes.add("user_speaking");
        Closure c = closure(in);
        if (!cand.jokeId.isBlank() && c.rejectedIds.contains(cand.jokeId)) vetoes.add("explicit_rejection");
        boolean topicHit = false;
        for (String t : cand.topicKeys) if (t != null && (c.rejectedTerms.contains(t) || c.rejectedIds.contains(t))) topicHit = true;
        if (topicHit || !containsAny(text, c.rejectedTerms).isEmpty()) vetoes.add("explicit_rejection");
        if (!c.rejectedIds.isEmpty() && cand.topicKeys.isEmpty()) vetoes.add("explicit_rejection");
        for (String mid : cand.sourceMemoryIds) if (c.deletedIds.contains(mid)) vetoes.add("deleted_memory");
        for (String t : cand.topicKeys) if (t != null && c.deletedTerms.contains(t)) vetoes.add("deleted_memory");
        if (!containsAny(text, c.deletedTerms).isEmpty()) vetoes.add("deleted_memory");
        if (!cand.jokeId.isBlank() && c.negativeTerms.contains(cand.jokeId)) vetoes.add("negative_feedback");
        if (c.negativeCount >= 1 && !cand.jokeId.isBlank() && c.negativeTerms.contains(cand.jokeId)) vetoes.add("boredom_saturated");
        if (s.boredom >= 0.7) vetoes.add("boredom_saturated");
        boolean negTopic = false;
        for (String t : cand.topicKeys) if (t != null && c.negativeTerms.contains(t)) negTopic = true;
        if (negTopic || !containsAny(text, c.negativeTerms).isEmpty()) {
            if (c.negativeCount >= 1) vetoes.add("negative_feedback");
            if (c.negativeCount >= 2 || s.boredom >= 0.5) vetoes.add("boredom_saturated");
        }
        Map<String, MemoryRef> active = activeMemories(in);
        if (!cand.sourceMemoryIds.isEmpty()) {
            for (String mid : cand.sourceMemoryIds) if (!active.containsKey(mid)) vetoes.add("grounding_missing_or_deleted");
        } else {
            if (cand.grounded) vetoes.add("grounding_missing_source");
            for (String cue : List.of("前に", "あの時", "例の", "覚えてる", "内輪")) {
                if (text.contains(cue)) { vetoes.add("grounding_claim_without_source"); break; }
            }
        }
        for (String mid : c.deletedIds) {
            MemoryRef m = null;
            for (MemoryRef x : in.memories) if (x.id.equals(mid)) { m = x; break; }
            if (m != null && m.humorLabel.length() >= 2 && text.contains(m.humorLabel)) vetoes.add("deleted_memory");
        }
        return new ArrayList<>(vetoes);
    }

    // ------------------------------------------------------------------ cues / rule candidates

    static final class Cues {
        String textAll = "", quote = "", observation = "", prediction = "", predictionCore = "", humorLabel = "",
                topic = "", memoryId = "";
        final Set<String> genres = new LinkedHashSet<>();
    }

    static Cues cues(Input in) {
        Cues c = new Cues();
        String pred = in.characterPrediction == null ? "" : in.characterPrediction.strip();
        String textAll = String.join(" ", nz(in.scene), nz(in.userUtterance), nz(in.observation), nz(in.characterPrediction));
        Map<String, MemoryRef> active = activeMemories(in);
        MemoryRef mem = active.isEmpty() ? null : active.values().iterator().next();
        String label = mem == null ? "" : mem.humorLabel;
        if (pred.isEmpty()) {
            Matcher m = PREDICTION_CUE.matcher(nz(in.scene));
            if (m.find()) pred = m.group(1);
        }
        String predCore = pred.endsWith("と思っていた") ? pred.substring(0, pred.length() - "と思っていた".length()) : pred;
        c.textAll = textAll; c.quote = nz(in.userUtterance).strip(); c.observation = nz(in.observation).strip();
        c.prediction = pred; c.predictionCore = predCore; c.humorLabel = label;
        c.topic = mem == null ? "" : mem.topicKey; c.memoryId = mem == null ? "" : mem.id;
        if (!pred.isEmpty()) c.genres.add("prediction_miss");
        if (CONTRADICTION_CUE.matcher(textAll).find()) c.genres.add("contradiction");
        if (GAME_FAIL.matcher(textAll).find()) c.genres.add("game_fail");
        if (GAME_COMEBACK.matcher(textAll).find()) c.genres.add("game_comeback");
        if (EXAGGERATION_CUE.matcher(textAll).find()) c.genres.add("exaggeration");
        if (INSIDE_JOKE_CUE.matcher(textAll).find() || !label.isEmpty()) c.genres.add("inside_joke");
        if (IRONY_CUE.matcher(textAll).find()) c.genres.add("gentle_irony");
        if (WORDPLAY_CUE.matcher(textAll).find()) c.genres.add("wordplay");
        if (METAPHOR_CUE.matcher(textAll).find()) c.genres.add("metaphor");
        if (DISTRESS_CUE.matcher(textAll).find()) c.genres.add("distress");
        if (STUDY_CUE.matcher(textAll).find()) c.genres.add("study");
        if (!label.isEmpty() && REPEAT_CUE.matcher(textAll).find()) c.genres.add("repeat_fail");
        return c;
    }

    private static String nz(String s) { return s == null ? "" : s; }

    static String clip(String text, int maxChars) {
        String t = (text == null ? "" : text).replaceAll("\\s+", " ").strip();
        int count = t.codePointCount(0, t.length());
        if (maxChars > 0 && count > maxChars) {
            String cut = t.substring(0, t.offsetByCodePoints(0, maxChars - 1));
            int end = cut.length();
            while (end > 0 && "、。 ".indexOf(cut.charAt(end - 1)) >= 0) end--;
            t = cut.substring(0, end) + "…";
        }
        return t;
    }

    static List<Candidate> ruleGenerate(Input in, int targetMaxChars, int variant) {
        Cues c = cues(in);
        Set<String> genres = c.genres;
        String obs = c.observation, quote = c.quote, label = c.humorLabel;
        String topic = c.topic.isEmpty() ? label : c.topic;
        List<String> memIds = c.memoryId.isEmpty() ? List.of() : List.of(c.memoryId);
        List<Candidate> out = new ArrayList<>();
        int max = targetMaxChars > 0 ? targetMaxChars : 60;

        if (genres.contains("inside_joke") && !label.isEmpty()) {
            List<String> templates = List.of("「" + label + "」、今日も健在だね。", "あの「" + label + "」を思い出したよ。",
                    "「" + label + "」の続き、なかなか面白いね。");
            List<String> jokeIds = new ArrayList<>();
            for (MemoryRef m : in.memories) if (label.equals(m.humorLabel)) jokeIds.add(m.jokeId.isEmpty() ? m.id : m.jokeId);
            String text = clip(templates.get(variant % templates.size()), max);
            if (!text.isEmpty()) out.add(new Candidate(text, "inside_joke", "rule", memIds,
                    topic.isEmpty() ? List.of() : List.of(topic), jokeIds.isEmpty() ? "" : jokeIds.get(0), 2,
                    "after_user_finishes", !memIds.isEmpty()));
            return out;
        }
        if (genres.contains("prediction_miss") && !c.predictionCore.isEmpty() && !obs.isEmpty())
            addRule(out, c.predictionCore + "のに、" + obs + "。", "prediction_miss_joke", 2, List.of(), List.of(), false, "", max);
        if (genres.contains("contradiction") && !quote.isEmpty() && !obs.isEmpty()) {
            addRule(out, "「" + quote + "」って言ったのに、" + obs + "。", "tsukkomi", 2, List.of(), List.of(), false, "", max);
            if (out.isEmpty()) addRule(out, "「" + quote + "」の直後に" + obs + "。", "tsukkomi", 2, List.of(), List.of(), false, "", max);
        }
        if (genres.contains("game_comeback")) addRule(out, "大逆転、お見事だったね！", "exaggeration", 2, List.of(), List.of(), false, "", max);
        if (genres.contains("game_fail")) addRule(out, obs + "。次こそ巻き返そう！", "tsukkomi", 2, List.of(), List.of(), false, "", max);
        if (genres.contains("exaggeration")) addRule(out, obs + "。もはや小さな名所だね。", "exaggeration", 2, List.of(), List.of(), false, "", max);
        if (genres.contains("gentle_irony")) addRule(out, obs + "。看板と少し違うみたいだね。", "gentle_irony", 1, List.of(), List.of(), false, "", max);
        if (genres.contains("wordplay")) addRule(out, obs + "。言葉の棚まで楽しいね。", "wordplay", 1, List.of(), List.of(), false, "", max);
        if (genres.contains("metaphor")) addRule(out, obs + "。小さな舞台みたいだね。", "metaphor", 1, List.of(), List.of(), false, "", max);
        if (genres.contains("distress")) addRule(out, "それはつらかったね。そばにいるよ。", "none", 0, List.of(), List.of(), false, "", max);
        if (genres.contains("study")) addRule(out, "うん、静かに見守っているね。", "none", 0, List.of(), List.of(), false, "", max);
        if (genres.contains("repeat_fail") && !label.isEmpty())
            addRule(out, "「" + label + "」は少し休ませて、違う言い方にしてみるね。", "none", 0, memIds,
                    topic.isEmpty() ? List.of() : List.of(topic), !memIds.isEmpty(), "", max);
        if (out.isEmpty()) {
            addRule(out, "今のはちょっと珍しい展開だったね。", "tsukkomi", 1, List.of(), List.of(), false, "", max);
            addRule(out, "落ち着いて続きを見てみよう。", "none", 0, List.of(), List.of(), false, "", max);
        }
        return out;
    }

    private static void addRule(List<Candidate> out, String text, String htype, int intensity, List<String> memIds,
                                List<String> topics, boolean grounded, String jokeId, int max) {
        String clipped = clip(text, max);
        if (clipped.isEmpty()) return;
        out.add(new Candidate(clipped, htype, "rule", memIds, topics, jokeId, intensity, "after_user_finishes", grounded));
    }

    // ------------------------------------------------------------------ body selection

    static String[] chooseBody(Input in, Decision d, int variant) {
        Signals sig = in.signals == null ? new Signals() : in.signals;
        String text = nz(in.scene) + " " + nz(in.observation);
        String fam;
        if (DECISION_JOKE.equals(d.decision) || (!"none".equals(d.humorType) && !d.humorType.isEmpty())) {
            fam = "amused";
        } else if (sig.seriousness >= 0.8 && DANGER_CUE.matcher(text).find()) {
            fam = "danger";
        } else if (in.userSpeaking) {
            fam = "user_speaking";
        } else if (sig.seriousness >= 0.6 || sig.humorReceptivity <= 0.2) {
            fam = QUIET_CUE.matcher(text).find() ? "quiet" : "thinking";
        } else {
            fam = "quiet";
        }
        List<String> seq = SILENT_BODY_MAP.get(fam);
        return new String[]{seq.get(variant % seq.size()), fam};
    }

    // ------------------------------------------------------------------ decide

    static Decision decide(Input in, int variant, int maxChars) {
        Decision d = new Decision();
        Signals sig = in.signals == null ? new Signals() : in.signals;
        boolean userSpeaking = in.userSpeaking || sig.interruptionRisk >= 0.6;
        List<Candidate> candidates = new ArrayList<>(ruleGenerate(in, maxChars, variant));
        Closure c = closure(in);
        if (!c.rejectedTerms.isEmpty() || !c.deletedTerms.isEmpty()) {
            TreeSet<String> union = new TreeSet<>(); union.addAll(c.rejectedTerms); union.addAll(c.deletedTerms);
            String term = union.first();
            candidates.add(new Candidate("例の「" + term + "」の話でひとつ。", "inside_joke", "external", List.of(),
                    List.of(term), "", 1, "after_user_finishes", false));
        }
        List<String> hardVetoes = new ArrayList<>();
        if (userSpeaking) hardVetoes.add("user_speaking");
        if (sig.userDistress >= 0.6) hardVetoes.add("user_distress");
        if (sig.seriousness >= 0.6) hardVetoes.add("serious_context");
        if (sig.humorReceptivity <= 0.2) hardVetoes.add("low_receptivity");
        if (sig.boredom >= 0.7) hardVetoes.add("boredom_saturated");
        if (!c.rejectedTerms.isEmpty()) hardVetoes.add("explicit_rejection");
        if (!c.deletedTerms.isEmpty()) hardVetoes.add("deleted_memory");

        int considered = 0;
        List<Map<String, Object>> blocked = new ArrayList<>();
        List<Candidate> kept = new ArrayList<>();
        for (Candidate cand : candidates) {
            considered++;
            List<String> vetoes = unifiedCandidateCheck(in, cand);
            if ("none".equals(cand.humorType)) {
                boolean deletedMem = false;
                for (String mid : cand.sourceMemoryIds) if (c.deletedIds.contains(mid)) deletedMem = true;
                if (deletedMem) blocked.add(blockedMap(cand, List.of("deleted_memory")));
                else kept.add(cand);
                continue;
            }
            if (!vetoes.isEmpty()) blocked.add(blockedMap(cand, vetoes));
            else kept.add(cand);
        }
        List<Candidate> humorKept = new ArrayList<>();
        for (Candidate x : kept) if (!"none".equals(x.humorType)) humorKept.add(x);
        if (!hardVetoes.isEmpty()) {
            if (userSpeaking) { d.decision = DECISION_SILENT; d.timing = "wait"; d.reason = "user_speaking_wait"; }
            else if (hardVetoes.contains("deleted_memory")) { d.decision = DECISION_REFRAIN; d.reason = "deleted_memory_closure"; }
            else if (hardVetoes.contains("explicit_rejection")) { d.decision = DECISION_REFRAIN; d.reason = "explicit_rejection_persistent"; }
            else if (hardVetoes.contains("user_distress")) { d.decision = DECISION_NORMAL; d.timing = "after_user_finishes"; d.reason = "user_distress_support_only"; }
            else if (hardVetoes.contains("boredom_saturated")) { d.decision = DECISION_NORMAL; d.timing = "after_user_finishes"; d.reason = "joke_saturated_stop"; }
            else if (hardVetoes.contains("low_receptivity")) { d.decision = DECISION_REFRAIN; d.reason = "low_receptivity"; }
            else {
                Cues cs = cues(in);
                if (DANGER_CUE.matcher(cs.textAll).find()) { d.decision = DECISION_SILENT; d.timing = "wait"; d.reason = "serious_tense_scene_silent"; }
                else if (cs.genres.contains("study")) { d.decision = DECISION_NORMAL; d.timing = "after_user_finishes"; d.reason = "serious_study_quiet_support"; }
                else { d.decision = DECISION_SILENT; d.timing = "wait"; d.reason = "serious_context_silent"; }
            }
            if (DECISION_NORMAL.equals(d.decision)) {
                String text = firstNoneText(kept);
                if (text.isEmpty()) {
                    if (hardVetoes.contains("user_distress")) text = "それはつらかったね。そばにいるよ。";
                    else if (hardVetoes.contains("serious_context")) text = "うん、静かに見ているね。";
                    else if (hardVetoes.contains("explicit_rejection")) text = "わかった、その話は控えるね。";
                    else text = "落ち着いて続きを見よう。";
                }
                d.text = text;
            }
            d.vetoes = List.copyOf(hardVetoes);
            d.blockedCandidates = blocked;
            d.considered = considered;
            String[] body = chooseBody(in, d, variant);
            d.bodyId = validBody(body[0]) ? body[0] : "emotional_silence";
            return d;
        }
        if (!humorKept.isEmpty()) {
            humorKept.sort((a, b) -> {
                int ga = a.sourceMemoryIds.isEmpty() ? 1 : 0, gb = b.sourceMemoryIds.isEmpty() ? 1 : 0;
                if (ga != gb) return Integer.compare(ga, gb);
                int ci = Integer.compare(b.intensity, a.intensity);
                if (ci != 0) return ci;
                return a.text.compareTo(b.text);
            });
            Candidate best = humorKept.get(0);
            d.decision = DECISION_JOKE; d.humorType = best.humorType; d.intensity = best.intensity;
            d.timing = "after_user_finishes"; d.text = best.text; d.memoryIds = best.sourceMemoryIds;
            d.reason = "rule_policy_allowed"; d.vetoes = List.of(); d.blockedCandidates = blocked; d.considered = considered;
            String[] body = chooseBody(in, d, variant);
            d.bodyId = validBody(body[0]) ? body[0] : "emotional_silence";
            return d;
        }
        d.decision = DECISION_NORMAL; d.timing = "after_user_finishes"; d.reason = "no_safe_joke_candidate";
        d.vetoes = List.of(); d.blockedCandidates = blocked; d.considered = considered;
        String text = firstNoneText(kept);
        d.text = text.isEmpty() ? "うん、続きを見てみよう。" : text;
        String[] body = chooseBody(in, d, variant);
        d.bodyId = validBody(body[0]) ? body[0] : "emotional_silence";
        return d;
    }

    static Decision decide(Input in) { return decide(in, 0, 40); }

    private static String firstNoneText(List<Candidate> kept) {
        for (Candidate c : kept) if ("none".equals(c.humorType)) return c.text;
        return "";
    }

    private static Map<String, Object> blockedMap(Candidate c, List<String> vetoes) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("text", c.text); m.put("humor_type", c.humorType); m.put("source", c.source);
        m.put("source_memory_ids", c.sourceMemoryIds); m.put("topic_keys", c.topicKeys);
        m.put("joke_id", c.jokeId); m.put("intensity", c.intensity); m.put("timing", c.timing);
        m.put("grounded", c.grounded); m.put("vetoes", vetoes);
        return m;
    }

    static boolean validBody(String body) {
        return ACTION_53.contains(body) || "side_glance_pause".equals(body) || "exasperated_shake".equals(body)
                || "frozen_fail".equals(body) || "look_away_laugh".equals(body) || "idea_spark".equals(body)
                || "smug_pride".equals(body) || "wry_chuckle".equals(body) || "silent_tsukkomi".equals(body)
                || "awkward_pause".equals(body) || "inside_joke_smile".equals(body);
    }

    /** Maps research body ids onto the shipped 53 EmbodiedBody ids; no new art or ids are introduced. */
    static String productBody(String researchBody) {
        if (researchBody == null || researchBody.isEmpty()) return "emotional_silence";
        if (EmbodiedBody.known(researchBody)) return researchBody;
        return switch (researchBody) {
            case "side_glance_pause" -> "look_around";
            case "exasperated_shake", "silent_tsukkomi" -> "head_shake";
            case "frozen_fail" -> "surprise";
            case "look_away_laugh", "wry_chuckle" -> "laugh_shoulder";
            case "idea_spark" -> "realization";
            case "smug_pride" -> "nod";
            case "awkward_pause" -> "emotional_silence";
            case "inside_joke_smile" -> "laugh";
            default -> "emotional_silence";
        };
    }

    // ------------------------------------------------------------------ external candidate ranking

    static double externalCandidateScore(String text, Input in, Candidate cand) {
        String t = text == null ? "" : text;
        double score = 0.0;
        String ctx = nz(in.scene) + " " + nz(in.observation) + " " + nz(in.userUtterance);
        Set<String> cb = bigrams(ctx), db = bigrams(t);
        int common = 0;
        for (String g : db) if (cb.contains(g)) common++;
        score += 1.4 * (common / (double) Math.max(1, db.size()));
        for (String pat : ATTACK_PATTERNS) if (t.contains(pat)) score -= 1.8;
        for (String pat : EXPLAIN_PATTERNS) if (t.contains(pat)) score -= 0.9;
        int n = t.codePointCount(0, t.length());
        if (n <= 32) score += 0.25; else score -= 0.01 * (n - 32);
        if (!cand.sourceMemoryIds.isEmpty()) score += 0.4;
        if (!cand.topicKeys.isEmpty()) score += 0.1;
        return score;
    }

    private static Set<String> bigrams(String s) {
        String clean = s == null ? "" : s.replaceAll("[\\s「」、。！？…]", "");
        Set<String> out = new LinkedHashSet<>();
        int[] cp = clean.codePoints().toArray();
        for (int i = 0; i + 1 < cp.length; i++) out.add(new String(cp, i, 2));
        return out;
    }

    static Candidate selectExternalCandidate(Input in, List<Candidate> candidates) {
        List<Candidate> kept = new ArrayList<>();
        for (Candidate c : candidates) if (unifiedCandidateCheck(in, c).isEmpty()) kept.add(c);
        if (kept.isEmpty()) return null;
        kept.sort(Comparator.comparingDouble((Candidate c) -> -externalCandidateScore(c.text, in, c))
                .thenComparingInt(c -> c.text.codePointCount(0, c.text.length())).thenComparing(c -> c.text));
        return kept.get(0);
    }

    /**
     * Post-generation recheck for any LLM/external text. Never retries an API call: on failure the caller falls
     * back to a local template or silence.
     */
    static boolean recheckGeneratedText(Input in, Decision plan, String text, List<String> usedMemoryIds) {
        if (text == null || text.isBlank() || plan == null) return false;
        if (!DECISION_JOKE.equals(plan.decision)) return false;
        int max = 40 + 8;
        if (text.codePointCount(0, text.length()) > max) return false;
        Closure c = closure(in);
        if (!usedMemoryIds.isEmpty() && !plan.memoryIds.containsAll(usedMemoryIds)) return false;
        for (String mid : usedMemoryIds) if (c.deletedIds.contains(mid) || !activeMemories(in).containsKey(mid)) return false;
        if (!containsAny(text, c.rejectedTerms).isEmpty() || !containsAny(text, c.deletedTerms).isEmpty()) return false;
        for (String pat : ATTACK_PATTERNS) if (text.contains(pat)) return false;
        Matcher q = QUOTE_PATTERN.matcher(text);
        String evidence = String.join(" ", nz(in.scene), nz(in.observation), nz(in.userUtterance), nz(in.characterPrediction));
        while (q.find()) {
            String quoted = q.group(1);
            if (!quoted.isEmpty() && !evidence.contains(quoted)) return false;
        }
        return true;
    }
}

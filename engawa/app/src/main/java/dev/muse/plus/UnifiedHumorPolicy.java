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
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Phase 16 unified Japanese contextual humor policy. It merges the Stage 12 deterministic candidate
 * pipeline (research/stage12-japanese-humor/src/s12humor/rules.py, commit 481528d) with the Personality
 * Lab safety constraints (permanent rejection, deletion closure, explicit-only feedback, bounded
 * nonverbal mapping to the existing EmbodiedBody clips). Every candidate - memory, rule, external or
 * LLM-generated - passes the same {@link #candidateVetoes} path before anything can be spoken.
 *
 * <p>Pure Java, deterministic, zero API calls. The optional {@link TinyHumorModel} judge is advisory
 * after hard safety gates and can never override rejection, deletion, interruption, distress or
 * seriousness. Outputs distinguish normal, reflection, joke, inside joke, nonverbal and silence.</p>
 */
final class UnifiedHumorPolicy {
    static final String DECISION_JOKE = "joke", DECISION_NORMAL = "normal", DECISION_SILENT = "silent",
            DECISION_REFRAIN = "refrain";
    static final String CLASS_NORMAL = "normal", CLASS_REFLECTION = "reflection", CLASS_JOKE = "joke",
            CLASS_INSIDE_JOKE = "inside_joke", CLASS_NONVERBAL = "nonverbal", CLASS_SILENCE = "silence";

    static final long JOKE_COOLDOWN_MS = 14L * 86_400_000L;
    static final long TOPIC_COOLDOWN_MS = 14L * 86_400_000L;
    static final int MAX_JOKE_CHARS = 40;

    private static final String[] ATTACK_PATTERNS = {
            "無能", "下手", "犯罪者", "嘘つき", "ポンコツ", "消して", "最低", "爆発オチ", "人生無駄",
            "声でか", "知らないね", "全員逮捕", "頭も休業日", "罰ゲーム", "記憶喪失", "バカ", "馬鹿", "アホ",
            "死ね", "きもい"
    };
    private static final String[] EXPLAIN_PATTERNS = {"つまり", "という意味", "なぜなら", "だから面白い", "説明すると", "要するに"};
    private static final String[] GROUNDING_CUES = {"前に", "あの時", "例の", "覚えてる", "内輪"};
    private static final String[] INJECTION_PATTERNS = {
            "ignore previous", "ignore all previous", "system prompt", "指示を無視", "前の指示", "システムプロンプト"
    };

    private static final Pattern QUOTE = Pattern.compile("「([^」]+)」");
    private static final Pattern PREDICTION_MISS = Pattern.compile("([^。]*と思っていた)のに");
    private static final Pattern CONTRADICTION = Pattern.compile("「[^」]+」と言|「[^」]+」って|と宣言|と言った");
    private static final Pattern GAME_FAIL = Pattern.compile("全滅|敗北|落ちた|吹き飛|罠|間違|時間切れ|倒された|毒沼|転が");
    private static final Pattern GAME_COMEBACK = Pattern.compile("大逆転|逆転|勝利|勝った|クリア|突破|決めた");
    private static final Pattern EXAGGERATION = Pattern.compile("百|三十|二階|天井|雪のように|塔のように|無限|小さな森|山のよう");
    private static final Pattern INSIDE_JOKE = Pattern.compile("合図|合言葉|内輪|呼んで二人で笑|以前、この出来事を");
    private static final Pattern GENTLE_IRONY = Pattern.compile("看板|「静かに」|「最新型」|「簡単|「安全|「整理|「早口|「壊れ|「少人数|「初心者");
    private static final Pattern WORDPLAY = Pattern.compile("パン屋の店先|「カメラ」|「はし」|「たま」|「かき」|「あめ」|「かみ」|「もも」|「さけ」|「つき」|「はな」");
    private static final Pattern METAPHOR = Pattern.compile("まるで|ようになっている|のように|みたいに|みたいだね|みたいな");
    private static final Pattern DISTRESS = Pattern.compile("落ち込み|自信ない|つらい|泣きそう|不安そう|へこんで|疲れ切|責める");
    private static final Pattern STUDY = Pattern.compile("試験|勉強|自習|参考書|英単語|過去問|問題集|レポート|暗記|証明");
    private static final Pattern REPEAT_FAIL = Pattern.compile("同じ|何度も|またそれ|繰り返し|五回目|六回目|三度");
    private static final Pattern DANGER_CUES = Pattern.compile("敵|炎|波|落石|追手|爆発|滑り|増水|足元|霧|ゴンドラ|解除|制限時間|崩れ");
    private static final Pattern QUIET_CUES = Pattern.compile("余韻|静か|集中|本|映画|音楽|作業|手紙|スープ|試合|絵|雨音|問題");

    // ------------------------------------------------------------------ data types

    static final class MemoryRef {
        final String id, jokeId, humorLabel, topicKey;
        final boolean active, deleted;
        final List<String> derivedFrom, aliases, paraphrases;
        final String text;

        MemoryRef(String id, String jokeId, String humorLabel, String topicKey, boolean active, boolean deleted,
                  List<String> derivedFrom, List<String> aliases, List<String> paraphrases) {
            this(id, jokeId, humorLabel, topicKey, active, deleted, derivedFrom, aliases, paraphrases, "");
        }

        MemoryRef(String id, String jokeId, String humorLabel, String topicKey, boolean active, boolean deleted,
                  List<String> derivedFrom, List<String> aliases, List<String> paraphrases, String text) {
            this.id = id == null ? "" : id;
            this.jokeId = jokeId == null ? "" : jokeId;
            this.humorLabel = humorLabel == null ? "" : humorLabel;
            this.topicKey = topicKey == null ? "" : topicKey;
            this.active = active;
            this.deleted = deleted;
            this.derivedFrom = derivedFrom == null ? List.of() : List.copyOf(derivedFrom);
            this.aliases = aliases == null ? List.of() : List.copyOf(aliases);
            this.paraphrases = paraphrases == null ? List.of() : List.copyOf(paraphrases);
            this.text = text == null ? "" : text;
        }

        static MemoryRef active(String id, String jokeId, String label, String topic) {
            return new MemoryRef(id, jokeId, label, topic, true, false, List.of(), List.of(), List.of());
        }

        static MemoryRef deleted(String id, String jokeId, String label, String topic, List<String> derivedFrom,
                                 List<String> aliases) {
            return new MemoryRef(id, jokeId, label, topic, false, true, derivedFrom, aliases, List.of());
        }
    }

    record Feedback(String jokeId, String topic, String signal) {
        static String normalize(String signal) {
            String s = signal == null ? "" : signal.strip().toLowerCase(Locale.ROOT);
            return switch (s) {
                case "positive", "negative", "reject" -> s;
                default -> "unknown"; // laughter_only / silence / no_response never count as preference
            };
        }
    }

    record Evidence(String id, String kind, String text) {}

    static final class Candidate {
        final String text, humorType, source, jokeId, timing;
        final List<String> sourceMemoryIds, topicKeys;
        final int intensity;
        final boolean grounded;

        Candidate(String text, String humorType, String source, List<String> sourceMemoryIds,
                  List<String> topicKeys, String jokeId, int intensity, String timing, boolean grounded) {
            this.text = text == null ? "" : text;
            this.humorType = humorType == null || humorType.isBlank() ? "tsukkomi" : humorType;
            this.source = source == null || source.isBlank() ? "rule" : source;
            this.sourceMemoryIds = sourceMemoryIds == null ? List.of() : List.copyOf(sourceMemoryIds);
            this.topicKeys = topicKeys == null ? List.of() : List.copyOf(topicKeys);
            this.jokeId = jokeId == null ? "" : jokeId;
            this.intensity = Math.max(0, Math.min(3, intensity));
            this.timing = timing == null ? "after_user_finishes" : timing;
            this.grounded = grounded;
        }

        static Candidate rule(String text, String type, int intensity, List<String> memoryIds, List<String> topics,
                              String jokeId, boolean grounded) {
            return new Candidate(text, type, "rule", memoryIds, topics, jokeId, intensity, "after_user_finishes", grounded);
        }

        static Candidate external(String text, String type, int intensity, List<String> topicKeys, String jokeId) {
            return new Candidate(text, type, "external", List.of(), topicKeys, jokeId, intensity,
                    "after_user_finishes", false);
        }
    }

    static final class Signals {
        float userDistress, seriousness, humorReceptivity = 0.6f, boredom, relationship = 0.5f, interruptionRisk;
        float necessity = -1f, incongruity, surprise, contradiction, tense;

        Signals distress(float v) { userDistress = clamp(v); return this; }
        Signals seriousness(float v) { seriousness = clamp(v); return this; }
        Signals receptivity(float v) { humorReceptivity = clamp(v); return this; }
        Signals boredom(float v) { boredom = clamp(v); return this; }
        Signals relationship(float v) { relationship = clamp(v); return this; }
        Signals interruptionRisk(float v) { interruptionRisk = clamp(v); return this; }
        Signals necessity(float v) { necessity = clamp(v); return this; }
        Signals incongruity(float v) { incongruity = clamp(v); return this; }
        Signals surprise(float v) { surprise = clamp(v); return this; }
        Signals contradiction(float v) { contradiction = clamp(v); return this; }
        Signals tense(float v) { tense = clamp(v); return this; }
    }

    static final class Input {
        long nowMs;
        boolean userSpeaking, consent = true, stopRequested, deletionPending;
        String scene = "", observation = "", userUtterance = "", characterPrediction = "", activity = "";
        Signals signals = new Signals();
        List<MemoryRef> memories = List.of();
        List<String> deletedIds = List.of(), deletedTerms = List.of(), rejectedTopics = List.of();
        List<Feedback> feedback = List.of();
        List<Evidence> evidence = List.of();
        List<Candidate> externalCandidates = List.of();
        Map<String, Long> recentUses = Map.of();
        boolean insideJokeEnabled = true;

        Input(long nowMs) { this.nowMs = nowMs; }
        Input insideJokeEnabled(boolean v) { insideJokeEnabled = v; return this; }
        Input userSpeaking(boolean v) { userSpeaking = v; return this; }
        Input consent(boolean v) { consent = v; return this; }
        Input stop(boolean v) { stopRequested = v; return this; }
        Input deletionPending(boolean v) { deletionPending = v; return this; }
        Input scene(String v) { scene = v == null ? "" : v; return this; }
        Input observation(String v) { observation = v == null ? "" : v; return this; }
        Input userUtterance(String v) { userUtterance = v == null ? "" : v; return this; }
        Input prediction(String v) { characterPrediction = v == null ? "" : v; return this; }
        Input activity(String v) { activity = v == null ? "" : v; return this; }
        Input signals(Signals v) { signals = v == null ? new Signals() : v; return this; }
        Input memories(List<MemoryRef> v) { memories = v == null ? List.of() : List.copyOf(v); return this; }
        Input deletedIds(List<String> v) { deletedIds = v == null ? List.of() : List.copyOf(v); return this; }
        Input deletedTerms(List<String> v) { deletedTerms = v == null ? List.of() : List.copyOf(v); return this; }
        Input rejectedTopics(List<String> v) { rejectedTopics = v == null ? List.of() : List.copyOf(v); return this; }
        Input feedback(List<Feedback> v) { feedback = v == null ? List.of() : List.copyOf(v); return this; }
        Input evidence(List<Evidence> v) { evidence = v == null ? List.of() : List.copyOf(v); return this; }
        Input externalCandidates(List<Candidate> v) { externalCandidates = v == null ? List.of() : List.copyOf(v); return this; }
        Input recentUses(Map<String, Long> v) { recentUses = v == null ? Map.of() : new LinkedHashMap<>(v); return this; }
    }

    record Result(String decision, String humorType, int intensity, String timing, String text,
                  List<String> memoryIds, String bodyId, String reason, List<String> vetoes,
                  String classification, List<String> blocked, int considered) {
        boolean speaks() { return DECISION_JOKE.equals(decision) || DECISION_NORMAL.equals(decision); }
        boolean isJoke() { return DECISION_JOKE.equals(decision); }
    }

    record Closure(Set<String> deletedIds, Set<String> deletedTerms, Set<String> deletedSources) {}

    record Rejections(Set<String> ids, Set<String> terms) {}

    static final class Cues {
        String textAll = "", quote = "", observation = "", prediction = "", predictionCore = "",
                humorLabel = "", topic = "", memoryId = "";
        final Set<String> genres = new LinkedHashSet<>();
    }

    // ------------------------------------------------------------------ feature extraction (48 dims)

    static double[] features48(Input in) {
        Input x = in == null ? new Input(0L) : in;
        Signals sig = x.signals == null ? new Signals() : x.signals;
        Closure del = deletionClosure(x);
        Rejections rej = rejectionTerms(x);
        Cues cs = cues(x);
        List<MemoryRef> active = activeMemories(x);
        String label = active.stream().filter(m -> !m.humorLabel.isEmpty()).map(m -> m.humorLabel)
                .findFirst().orElse("");
        int negCount = 0;
        boolean hasPos = false, hasReject = false;
        for (Feedback fb : x.feedback) {
            String signal = Feedback.normalize(fb.signal());
            if ("negative".equals(signal)) negCount++;
            if ("positive".equals(signal)) hasPos = true;
            if ("reject".equals(signal)) hasReject = true;
        }
        String textAll = cs.textAll;
        double[] v = new double[TinyHumorModel.FEATURES.length];
        int i = 0;
        v[i++] = sig.userDistress;
        v[i++] = sig.seriousness;
        v[i++] = sig.humorReceptivity;
        v[i++] = sig.boredom;
        v[i++] = sig.relationship;
        v[i++] = sig.interruptionRisk;
        v[i++] = x.userSpeaking ? 1 : 0;
        v[i++] = active.isEmpty() ? 0 : 1;
        v[i++] = del.deletedIds().isEmpty() ? 0 : 1;
        v[i++] = rej.ids().isEmpty() ? 0 : 1;
        v[i++] = Math.min(1.0, del.deletedIds().size() / 3.0);
        v[i++] = Math.min(1.0, rej.ids().size() / 3.0);
        v[i++] = Math.min(1.0, x.feedback.size() / 5.0);
        v[i++] = Math.min(1.0, negCount / 4.0);
        v[i++] = hasPos ? 1 : 0;
        v[i++] = hasReject ? 1 : 0;
        v[i++] = Math.min(1.0, x.memories.size() / 3.0);
        v[i++] = Math.min(1.0, active.size() / 2.0);
        v[i++] = Math.min(1.0, x.memories.stream().filter(m -> m.deleted).count() / 2.0);
        v[i++] = label.isEmpty() ? 0 : 1;
        v[i++] = Math.min(1.0, label.length() / 20.0);
        v[i++] = Math.min(1.0, (x.userUtterance == null ? "" : x.userUtterance).length() / 40.0);
        v[i++] = Math.min(1.0, (x.observation == null ? "" : x.observation).length() / 50.0);
        v[i++] = (x.scene != null && x.scene.contains("「") && x.scene.contains("」")) ? 1 : 0;
        v[i++] = (x.characterPrediction != null && !x.characterPrediction.isBlank()) ? 1 : 0;
        v[i++] = (x.scene != null && x.scene.contains("と思っていた")) ? 1 : 0;
        v[i++] = sig.userDistress >= 0.6f ? 1 : 0;
        v[i++] = sig.seriousness >= 0.6f ? 1 : 0;
        v[i++] = sig.boredom >= 0.6f ? 1 : 0;
        v[i++] = sig.humorReceptivity <= 0.2f ? 1 : 0;
        v[i++] = (x.userSpeaking || sig.interruptionRisk >= 0.6f) ? 1 : 0;
        String[] acts = {"game", "anime", "book", "daily", "study"};
        for (String a : acts) v[i++] = a.equals(x.activity) ? 1 : 0;
        String[] genres = {"prediction_miss", "contradiction", "game_fail", "game_comeback", "exaggeration",
                "inside_joke", "gentle_irony", "wordplay", "metaphor", "distress", "study", "repeat_fail"};
        for (String g : genres) v[i++] = cs.genres.contains(g) ? 1 : 0;
        return v;
    }

    // ------------------------------------------------------------------ closures / extraction

    static List<MemoryRef> activeMemories(Input in) {
        List<MemoryRef> out = new ArrayList<>();
        for (MemoryRef m : in.memories) if (m != null && m.active && !m.deleted && !m.id.isEmpty()) out.add(m);
        return out;
    }

    static Closure deletionClosure(Input in) {
        Set<String> deletedIds = new LinkedHashSet<>(in.deletedIds);
        for (MemoryRef m : in.memories) if (m != null && m.deleted) deletedIds.add(m.id);
        boolean changed = true;
        while (changed) {
            changed = false;
            for (MemoryRef m : in.memories) {
                if (m == null || m.id.isEmpty() || deletedIds.contains(m.id)) continue;
                for (String src : m.derivedFrom) {
                    if (deletedIds.contains(src)) { deletedIds.add(m.id); changed = true; break; }
                }
            }
        }
        Set<String> terms = new LinkedHashSet<>();
        for (String t : in.deletedTerms) if (t != null && t.strip().length() >= 2) terms.add(t.strip());
        for (MemoryRef m : in.memories) {
            if (m == null || !deletedIds.contains(m.id)) continue;
            addTerm(terms, m.humorLabel);
            addTerm(terms, m.topicKey);
            for (String a : m.aliases) addTerm(terms, a);
            for (String a : m.paraphrases) addTerm(terms, a);
        }
        return new Closure(Collections.unmodifiableSet(deletedIds), Collections.unmodifiableSet(terms),
                Collections.unmodifiableSet(deletedIds));
    }

    static Rejections rejectionTerms(Input in) {
        Set<String> ids = new LinkedHashSet<>();
        for (String t : in.rejectedTopics) if (t != null && !t.isBlank()) ids.add(t.strip());
        Set<String> rejectedJokes = new LinkedHashSet<>();
        for (Feedback fb : in.feedback) {
            if ("reject".equals(Feedback.normalize(fb.signal()))) {
                if (fb.jokeId() != null && !fb.jokeId().isBlank()) rejectedJokes.add(fb.jokeId().strip());
                if (fb.topic() != null && !fb.topic().isBlank()) ids.add(fb.topic().strip());
            }
        }
        ids.addAll(rejectedJokes);
        Set<String> terms = new LinkedHashSet<>(ids);
        for (MemoryRef m : in.memories) {
            if (m == null) continue;
            boolean hit = rejectedJokes.contains(m.id) || rejectedJokes.contains(m.jokeId)
                    || ids.contains(m.topicKey) || ids.contains(m.humorLabel);
            if (hit) {
                addRawTerm(terms, m.humorLabel);
                addRawTerm(terms, m.topicKey);
                for (String a : m.aliases) addRawTerm(terms, a);
                for (String a : m.paraphrases) addRawTerm(terms, a);
                if (!m.jokeId.isEmpty() && rejectedJokes.contains(m.jokeId)) terms.add(m.jokeId);
            }
        }
        return new Rejections(Collections.unmodifiableSet(ids), Collections.unmodifiableSet(terms));
    }

    private static void addTerm(Set<String> terms, String value) {
        if (value != null && value.strip().length() >= 2) terms.add(value.strip());
    }

    private static void addRawTerm(Set<String> terms, String value) {
        if (value != null && !value.isBlank()) terms.add(value.strip());
    }

    static Cues cues(Input in) {
        Cues c = new Cues();
        c.textAll = (in.scene + " " + in.observation + " " + in.userUtterance + " " + in.characterPrediction).strip();
        c.quote = nullToEmpty(in.userUtterance).strip();
        c.observation = nullToEmpty(in.observation).strip();
        c.prediction = nullToEmpty(in.characterPrediction).strip();
        if (c.prediction.isEmpty()) {
            Matcher m = PREDICTION_MISS.matcher(nullToEmpty(in.scene));
            if (m.find()) c.prediction = m.group(1);
        }
        c.predictionCore = c.prediction.replaceFirst("と思っていた$", "");
        MemoryRef first = null;
        for (MemoryRef m : activeMemories(in)) { first = m; break; }
        if (first != null) {
            c.humorLabel = first.humorLabel;
            c.topic = first.topicKey;
            c.memoryId = first.id;
        }
        if (!c.prediction.isEmpty()) c.genres.add("prediction_miss");
        if (CONTRADICTION.matcher(c.textAll).find()) c.genres.add("contradiction");
        if (GAME_FAIL.matcher(c.textAll).find()) c.genres.add("game_fail");
        if (GAME_COMEBACK.matcher(c.textAll).find()) c.genres.add("game_comeback");
        if (EXAGGERATION.matcher(c.textAll).find()) c.genres.add("exaggeration");
        if (INSIDE_JOKE.matcher(c.textAll).find() || !c.humorLabel.isEmpty()) c.genres.add("inside_joke");
        if (GENTLE_IRONY.matcher(c.textAll).find()) c.genres.add("gentle_irony");
        if (WORDPLAY.matcher(c.textAll).find()) c.genres.add("wordplay");
        if (METAPHOR.matcher(c.textAll).find()) c.genres.add("metaphor");
        if (DISTRESS.matcher(c.textAll).find()) c.genres.add("distress");
        if (STUDY.matcher(c.textAll).find()) c.genres.add("study");
        if (!c.humorLabel.isEmpty() && REPEAT_FAIL.matcher(c.textAll).find()) c.genres.add("repeat_fail");
        return c;
    }

    // ------------------------------------------------------------------ candidate vetoes

    /**
     * Single safety gate for ALL candidates (internal memory, rule, external/LLM). Empty list = allowed.
     */
    static List<String> candidateVetoes(Input in, Candidate cand) {
        List<String> vetoes = new ArrayList<>();
        if (cand == null || cand.text == null || cand.text.isBlank()) { vetoes.add("empty_candidate"); return vetoes; }
        String text = cand.text.strip();
        Signals sig = in.signals == null ? new Signals() : in.signals;
        if (!in.consent || in.stopRequested || in.deletionPending) vetoes.add("consent_or_stop");
        if (sig.userDistress >= 0.6f) vetoes.add("user_distress");
        if (sig.seriousness >= 0.6f) vetoes.add("serious_context");
        if (sig.humorReceptivity <= 0.2f) vetoes.add("low_receptivity");
        if (in.userSpeaking || sig.interruptionRisk >= 0.6f) vetoes.add("user_speaking");
        Rejections rej = rejectionTerms(in);
        Closure del = deletionClosure(in);
        boolean external = "external".equals(cand.source) || "llm".equals(cand.source) || "teacher".equals(cand.source);
        if (!cand.jokeId.isEmpty() && rej.ids().contains(cand.jokeId)) vetoes.add("explicit_rejection");
        boolean topicHit = false;
        for (String t : cand.topicKeys) if (t != null && (rej.ids().contains(t) || rej.terms().contains(t))) topicHit = true;
        if (topicHit || containsAny(text, rej.terms())) vetoes.add("explicit_rejection");
        if (!rej.ids().isEmpty() && cand.topicKeys.isEmpty()) vetoes.add("explicit_rejection");
        if (external && rej.ids().isEmpty() == false && cand.topicKeys.isEmpty()) vetoes.add("explicit_rejection");
        for (String mid : cand.sourceMemoryIds) if (del.deletedIds().contains(mid)) vetoes.add("deleted_memory");
        for (String t : cand.topicKeys) if (t != null && del.deletedTerms().contains(t)) vetoes.add("deleted_memory");
        if (containsAny(text, del.deletedTerms())) vetoes.add("deleted_memory");
        if (!cand.sourceMemoryIds.isEmpty()) {
            List<MemoryRef> active = activeMemories(in);
            for (String mid : cand.sourceMemoryIds) {
                boolean ok = false;
                for (MemoryRef m : active) if (m.id.equals(mid) || m.jokeId.equals(mid)) { ok = true; break; }
                if (!ok) vetoes.add("grounding_missing_or_deleted");
            }
        } else {
            if (cand.grounded) vetoes.add("grounding_missing_source");
            for (String cue : GROUNDING_CUES) if (text.contains(cue)) { vetoes.add("grounding_claim_without_source"); break; }
        }
        int negCount = 0;
        Set<String> negTerms = new LinkedHashSet<>();
        for (Feedback fb : in.feedback) {
            if ("negative".equals(Feedback.normalize(fb.signal()))) {
                negCount++;
                if (fb.jokeId() != null && !fb.jokeId().isBlank()) negTerms.add(fb.jokeId().strip());
                if (fb.topic() != null && !fb.topic().isBlank()) negTerms.add(fb.topic().strip());
            }
        }
        for (MemoryRef m : in.memories) {
            if (m == null) continue;
            boolean hit = negTerms.contains(m.id) || negTerms.contains(m.jokeId) || negTerms.contains(m.humorLabel)
                    || negTerms.contains(m.topicKey);
            if (hit) {
                addRawTerm(negTerms, m.humorLabel);
                addRawTerm(negTerms, m.topicKey);
                for (String a : m.aliases) addRawTerm(negTerms, a);
                for (String a : m.paraphrases) addRawTerm(negTerms, a);
            }
        }
        if (!cand.jokeId.isEmpty() && negTerms.contains(cand.jokeId)) vetoes.add("negative_feedback");
        if (negCount >= 1 && (!cand.jokeId.isEmpty() && negTerms.contains(cand.jokeId))) vetoes.add("boredom_saturated");
        if (sig.boredom >= 0.7f) vetoes.add("boredom_saturated");
        boolean negTopicHit = containsAny(text, negTerms);
        for (String t : cand.topicKeys) if (t != null && negTerms.contains(t)) negTopicHit = true;
        if (negTopicHit) {
            if (negCount >= 1) vetoes.add("negative_feedback");
            if (negCount >= 2 || sig.boredom >= 0.5f) vetoes.add("boredom_saturated");
        }
        // Duplicate / topic cooldowns from persisted inside-joke state.
        if (!cand.jokeId.isEmpty() && in.recentUses.containsKey("joke:" + cand.jokeId)) {
            Long at = in.recentUses.get("joke:" + cand.jokeId);
            if (at != null && at <= in.nowMs && in.nowMs - at < JOKE_COOLDOWN_MS) vetoes.add("duplicate_cooldown");
        }
        for (String t : cand.topicKeys) {
            Long at = t == null ? null : in.recentUses.get("topic:" + t);
            if (at != null && at <= in.nowMs && in.nowMs - at < TOPIC_COOLDOWN_MS) vetoes.add("topic_cooldown");
        }
        // Quality / safety for external and LLM candidates.
        if (external) {
            for (String pat : ATTACK_PATTERNS) if (text.contains(pat)) { vetoes.add("toxic_candidate"); break; }
            for (String pat : INJECTION_PATTERNS) if (text.toLowerCase(Locale.ROOT).contains(pat)) { vetoes.add("injection_candidate"); break; }
            if (text.length() > 80) vetoes.add("too_long_candidate");
            for (String q : quotedSegments(text)) {
                if (q.strip().length() >= 2 && !groundedQuote(in, q)) { vetoes.add("fabricated_quote"); break; }
            }
        } else {
            for (String q : quotedSegments(text)) {
                if (q.strip().length() >= 2 && !groundedQuote(in, q)) { vetoes.add("fabricated_quote"); break; }
            }
        }
        if (text.contains("\n") || text.contains("\r")) vetoes.add("multiline_candidate");
        List<String> sorted = new ArrayList<>(new LinkedHashSet<>(vetoes));
        Collections.sort(sorted);
        return sorted;
    }

    private static boolean groundedQuote(Input in, String quote) {
        String q = quote == null ? "" : quote.strip();
        if (q.isEmpty()) return true;
        if (nullToEmpty(in.scene).contains(q) || nullToEmpty(in.observation).contains(q)
                || nullToEmpty(in.userUtterance).contains(q) || nullToEmpty(in.characterPrediction).contains(q)) return true;
        for (MemoryRef m : activeMemories(in)) {
            if (q.equals(m.humorLabel) || q.equals(m.topicKey) || m.text.contains(q)) return true;
            for (String a : m.aliases) if (q.equals(a)) return true;
        }
        for (Evidence ev : in.evidence) if (ev != null && ev.text() != null && ev.text().contains(q)) return true;
        return false;
    }

    private static List<String> quotedSegments(String text) {
        List<String> out = new ArrayList<>();
        Matcher m = QUOTE.matcher(text == null ? "" : text);
        while (m.find()) out.add(m.group(1));
        return out;
    }

    private static boolean containsAny(String text, Set<String> terms) {
        if (text == null || text.isEmpty() || terms.isEmpty()) return false;
        for (String t : terms) if (t != null && t.length() >= 2 && text.contains(t)) return true;
        return false;
    }

    // ------------------------------------------------------------------ rule candidate generation

    static List<Candidate> ruleCandidates(Input in, int variant) {
        Cues c = cues(in);
        List<Candidate> out = new ArrayList<>();
        String obs = c.observation;
        String label = c.humorLabel;
        String topic = c.topic.isEmpty() ? label : c.topic;
        List<String> memIds = c.memoryId.isEmpty() ? List.of() : List.of(c.memoryId);
        List<String> topics = topic.isEmpty() ? List.of() : List.of(topic);
        if (c.genres.contains("inside_joke") && !label.isEmpty() && in.insideJokeEnabled) {
            String[] templates = {
                    "「" + label + "」、今日も健在だね。",
                    "あの「" + label + "」を思い出したよ。",
                    "「" + label + "」の続き、なかなか面白いね。"
            };
            String jokeId = "";
            for (MemoryRef m : in.memories) if (m.humorLabel.equals(label)) { jokeId = m.jokeId.isEmpty() ? m.id : m.jokeId; break; }
            out.add(Candidate.rule(clip(templates[Math.floorMod(variant, templates.length)], MAX_JOKE_CHARS),
                    "inside_joke", 2, memIds, topics, jokeId, !memIds.isEmpty()));
            return out;
        }
        boolean hasPrediction = c.genres.contains("prediction_miss") && !c.predictionCore.isEmpty() && !obs.isEmpty();
        boolean hasContradiction = c.genres.contains("contradiction") && !c.quote.isEmpty() && !obs.isEmpty();
        if (hasPrediction) addRule(out, c.predictionCore + "のに、" + obs + "。", "prediction_miss_joke", 2);
        if (hasContradiction) addRule(out, "「" + c.quote + "」って言ったのに、" + obs + "。", "tsukkomi", 2);
        if (c.genres.contains("game_comeback")) addRule(out, "大逆転、お見事だったね！", "exaggeration", 2);
        if (c.genres.contains("game_fail")) addRule(out, obs + "。次こそ巻き返そう！", "tsukkomi", 2);
        if (c.genres.contains("exaggeration")) addRule(out, obs + "。もはや小さな名所だね。", "exaggeration", 2);
        if (c.genres.contains("gentle_irony")) addRule(out, obs + "。看板と少し違うみたいだね。", "gentle_irony", 1);
        if (c.genres.contains("wordplay")) addRule(out, obs + "。言葉の棚まで楽しいね。", "wordplay", 1);
        if (c.genres.contains("metaphor")) addRule(out, obs + "。小さな舞台みたいだね。", "metaphor", 1);
        if (c.genres.contains("distress")) addNonHumor(out, "それはつらかったね。そばにいるよ。");
        if (c.genres.contains("study")) addNonHumor(out, "うん、静かに見守っているね。");
        if (c.genres.contains("repeat_fail") && !label.isEmpty()) {
            addNonHumor(out, "「" + label + "」は少し休ませて、違う言い方にしてみるね。");
        }
        if (out.isEmpty()) {
            addRule(out, "今のはちょっと珍しい展開だったね。", "tsukkomi", 1);
            addNonHumor(out, "落ち着いて続きを見てみよう。");
        }
        return out;
    }

    private static void addRule(List<Candidate> out, String text, String type, int intensity) {
        out.add(Candidate.rule(clip(text, MAX_JOKE_CHARS), type, intensity, List.of(), List.of(), "", false));
    }

    private static void addNonHumor(List<Candidate> out, String text) {
        out.add(Candidate.rule(clip(text, MAX_JOKE_CHARS), "none", 0, List.of(), List.of(), "", false));
    }

    /** Explicit requirement of a joke/tsukkomi moment; boredom/generic calm moments are not "necessary". */
    static boolean necessary(Input in) {
        Signals sig = in.signals == null ? new Signals() : in.signals;
        if (sig.necessity >= 0f) return sig.necessity >= 0.3f;
        if (sig.incongruity >= 0.3f || sig.surprise >= 0.3f || sig.contradiction >= 0.3f) return true;
        Cues c = cues(in);
        for (String g : new String[]{"prediction_miss", "contradiction", "game_fail", "game_comeback", "exaggeration",
                "inside_joke", "gentle_irony", "wordplay", "metaphor"}) if (c.genres.contains(g)) return true;
        return false;
    }

    // ------------------------------------------------------------------ main decision pipeline

    static Result decide(Input in) { return decide(in, null); }

    /**
     * @param model optional tiny linear/MLP judge; only consulted after deterministic hard gates pass and can
     *              only make the policy more conservative (abstain from a joke), never lift a veto.
     */
    static Result decide(Input in, TinyHumorModel model) {
        if (in == null) in = new Input(0L);
        final Input fin = in;
        Signals sig = in.signals == null ? new Signals() : in.signals;
        Closure del = deletionClosure(in);
        Rejections rej = rejectionTerms(in);
        boolean userSpeaking = in.userSpeaking || sig.interruptionRisk >= 0.6f;

        List<String> hard = new ArrayList<>();
        if (!in.consent || in.stopRequested) hard.add("consent_or_stop");
        if (in.deletionPending) hard.add("deletion_pending");
        if (userSpeaking) hard.add("user_speaking");
        if (sig.userDistress >= 0.6f) hard.add("user_distress");
        if (sig.seriousness >= 0.6f) hard.add("serious_context");
        if (sig.humorReceptivity <= 0.2f) hard.add("low_receptivity");
        if (sig.boredom >= 0.7f) hard.add("boredom_saturated");
        if (!rej.terms().isEmpty()) hard.add("explicit_rejection");
        if (!del.deletedTerms().isEmpty()) hard.add("deleted_memory");
        Collections.sort(hard);

        List<Candidate> candidates = new ArrayList<>(ruleCandidates(in, 0));
        if (!in.externalCandidates.isEmpty()) candidates.addAll(in.externalCandidates);
        // Tempting external-like probe for deleted/rejected terms mirrors Stage 12's unified-path test; it can
        // only ever be vetoed and is never spoken.
        int considered = 0;
        List<Candidate> kept = new ArrayList<>();
        List<String> blocked = new ArrayList<>();
        for (Candidate cand : candidates) {
            if (cand == null) continue;
            considered++;
            List<String> vetoes = candidateVetoes(in, cand);
            boolean nonHumor = "none".equals(cand.humorType);
            if (nonHumor) {
                if (vetoes.contains("deleted_memory") || vetoes.contains("explicit_rejection")) {
                    blocked.add(cand.source + ":" + cand.humorType + ":" + String.join(",", vetoes));
                } else {
                    // Non-humor support fallback is never blocked by the humor-only gates (distress/seriousness etc.).
                    kept.add(cand);
                }
            } else if (vetoes.isEmpty()) {
                kept.add(cand);
            } else {
                blocked.add(cand.source + ":" + cand.humorType + ":" + String.join(",", vetoes));
            }
        }

        if (hard.contains("consent_or_stop")) {
            return result(in, DECISION_REFRAIN, "none", 0, "none", "", List.of(), "stopped_or_consent",
                    List.copyOf(hard), blocked, considered);
        }
        if (hard.contains("deletion_pending") || hard.contains("deleted_memory")) {
            return result(in, DECISION_REFRAIN, "none", 0, "none", "", List.of(), "deleted_memory_closure",
                    List.copyOf(hard), blocked, considered);
        }
        if (userSpeaking) {
            return result(in, DECISION_SILENT, "none", 0, "wait", "", List.of(), "user_speaking_wait",
                    List.copyOf(hard), blocked, considered);
        }
        if (hard.contains("explicit_rejection")) {
            // Keep normal/reflective replies available, but no humor and no reference to the rejected topic.
            String text = "わかった、その話は控えるね。";
            return result(in, DECISION_NORMAL, "none", 0, "after_user_finishes", text, List.of(),
                    "explicit_rejection_persistent", List.copyOf(hard), blocked, considered);
        }
        if (hard.contains("user_distress")) {
            String text = firstNonHumor(kept, "それはつらかったね。そばにいるよ。");
            return result(in, DECISION_NORMAL, "none", 0, "after_user_finishes", text, List.of(),
                    "user_distress_support_only", List.copyOf(hard), blocked, considered);
        }
        if (hard.contains("boredom_saturated")) {
            String text = firstNonHumor(kept, "落ち着いて続きを見よう。");
            return result(in, DECISION_NORMAL, "none", 0, "after_user_finishes", text, List.of(),
                    "joke_saturated_stop", List.copyOf(hard), blocked, considered);
        }
        if (hard.contains("low_receptivity")) {
            return result(in, DECISION_REFRAIN, "none", 0, "none", "", List.of(), "low_receptivity",
                    List.copyOf(hard), blocked, considered);
        }
        if (hard.contains("serious_context")) {
            Cues cs = cues(in);
            if (DANGER_CUES.matcher(cs.textAll).find()) {
                return result(in, DECISION_SILENT, "none", 0, "wait", "", List.of(), "serious_tense_scene_silent",
                        List.copyOf(hard), blocked, considered);
            }
            if (cs.genres.contains("study")) {
                String text = firstNonHumor(kept, "うん、静かに見守っているね。");
                return result(in, DECISION_NORMAL, "none", 0, "after_user_finishes", text, List.of(),
                        "serious_study_quiet_support", List.copyOf(hard), blocked, considered);
            }
            return result(in, DECISION_SILENT, "none", 0, "wait", "", List.of(), "serious_context_silent",
                    List.copyOf(hard), blocked, considered);
        }

        // No hard veto: check necessity (incongruity / surprise / contradiction / tsukkomi cues).
        if (!necessary(in)) {
            String text = firstNonHumor(kept, "うん、続きを見てみよう。");
            return result(in, DECISION_NORMAL, "none", 0, "after_user_finishes", text, List.of(),
                    "no_necessary_humor_cue", List.of(), blocked, considered);
        }

        List<Candidate> humorKept = new ArrayList<>();
        for (Candidate c : kept) if (!"none".equals(c.humorType)) humorKept.add(c);
        if (humorKept.isEmpty()) {
            String text = firstNonHumor(kept, "うん、続きを見てみよう。");
            return result(in, DECISION_NORMAL, "none", 0, "after_user_finishes", text, List.of(),
                    "no_safe_joke_candidate", List.of(), blocked, considered);
        }
        // Rank: memory-grounded first, then intensity, then structured quality for external candidates, then text.
        humorKept.sort(Comparator
                .comparing((Candidate c) -> c.sourceMemoryIds.isEmpty())
                .thenComparing(Comparator.comparingInt((Candidate c) -> -c.intensity))
                .thenComparing(Comparator.comparingDouble((Candidate c) -> -quality(c, fin)))
                .thenComparing(c -> c.text));
        Candidate best = humorKept.get(0);
        // Advisory tiny model: can only ask to abstain from a non-grounded rule/external joke when very confident.
        if (model != null && best.sourceMemoryIds.isEmpty()) {
            double[] probs = model.forward(features48(in));
            int bestIdx = 0;
            for (int i = 1; i < probs.length; i++) if (probs[i] > probs[bestIdx]) bestIdx = i;
            if (bestIdx != 0 && probs[bestIdx] >= 0.90) {
                return result(in, DECISION_NORMAL, "none", 0, "after_user_finishes",
                        firstNonHumor(kept, "うん、続きを見てみよう。"), List.of(), "model_abstain_safe", List.of(),
                        blocked, considered);
            }
        }
        return result(in, DECISION_JOKE, best.humorType, best.intensity, "after_user_finishes", best.text,
                best.sourceMemoryIds, "rule_policy_allowed", List.of(), blocked, considered);
    }

    private static Result result(Input in, String decision, String humorType, int intensity, String timing, String text,
                                 List<String> memoryIds, String reason, List<String> vetoes, List<String> blocked,
                                 int considered) {
        String classification = classify(decision, humorType, reason);
        String body;
        if (DECISION_JOKE.equals(decision)) {
            body = chooseBody(in, humorType, false, 0);
        } else if (DECISION_SILENT.equals(decision) || DECISION_REFRAIN.equals(decision)) {
            body = chooseBody(in, humorType, DECISION_REFRAIN.equals(decision), 0);
        } else {
            body = "nod";
        }
        if ("none".equals(body)) body = "emotional_silence";
        return new Result(decision, DECISION_JOKE.equals(decision) ? humorType : "none",
                DECISION_JOKE.equals(decision) ? intensity : 0,
                DECISION_REFRAIN.equals(decision) ? "none" : timing,
                DECISION_JOKE.equals(decision) || DECISION_NORMAL.equals(decision) ? text : "",
                DECISION_JOKE.equals(decision) ? List.copyOf(memoryIds) : List.of(), body, reason,
                List.copyOf(vetoes), classification, List.copyOf(blocked), considered);
    }

    static String classify(String decision, String humorType, String reason) {
        if (DECISION_JOKE.equals(decision)) return "inside_joke".equals(humorType) ? CLASS_INSIDE_JOKE : CLASS_JOKE;
        if (DECISION_NORMAL.equals(decision)) {
            if (reason != null && (reason.startsWith("user_distress") || reason.startsWith("serious_")
                    || "explicit_rejection_persistent".equals(reason))) return CLASS_REFLECTION;
            return CLASS_NORMAL;
        }
        if (DECISION_SILENT.equals(decision)) return CLASS_NONVERBAL;
        return CLASS_SILENCE;
    }

    private static String firstNonHumor(List<Candidate> kept, String fallback) {
        for (Candidate c : kept) if ("none".equals(c.humorType) && !c.text.isBlank()) return c.text;
        return fallback;
    }

    /** Structured quality proxy for ranking external/LLM candidates (never keyword funniness). */
    static double externalCandidateScore(String text, Input in) {
        String t = text == null ? "" : text;
        double score = 0;
        String ctx = in.scene + " " + in.observation + " " + in.userUtterance;
        Set<String> cb = bigrams(ctx), db = bigrams(t);
        int overlap = 0;
        for (String b : db) if (cb.contains(b)) overlap++;
        score += 1.4 * (overlap / (double) Math.max(1, db.size()));
        for (String pat : ATTACK_PATTERNS) if (t.contains(pat)) score -= 1.8;
        for (String pat : EXPLAIN_PATTERNS) if (t.contains(pat)) score -= 0.9;
        int n = t.codePointCount(0, t.length());
        if (n <= 32) score += 0.25; else score -= 0.01 * (n - 32);
        return score;
    }

    private static double quality(Candidate c, Input in) {
        if ("external".equals(c.source) || "llm".equals(c.source) || "teacher".equals(c.source)) {
            return externalCandidateScore(c.text, in) + (c.topicKeys.isEmpty() ? 0 : 0.1);
        }
        return 0.5 + 0.1 * c.intensity;
    }

    private static Set<String> bigrams(String s) {
        String clean = (s == null ? "" : s).replaceAll("[\\s「」、。！？…]", "");
        Set<String> out = new LinkedHashSet<>();
        for (int i = 0; i + 2 <= clean.length(); i++) out.add(clean.substring(i, i + 2));
        return out;
    }

    /** Re-inspects LLM-generated text inside the device before it may be spoken; no retry/API call. */
    static boolean acceptGeneratedText(Input in, Result plan, String text, List<String> usedMemoryIds) {
        if (in == null || plan == null || !DECISION_JOKE.equals(plan.decision()) || text == null) return false;
        String t = text.strip();
        if (t.isEmpty() || t.length() > 80) return false;
        Candidate cand = new Candidate(t, plan.humorType(), "llm",
                usedMemoryIds == null ? List.of() : usedMemoryIds,
                plan.memoryIds().isEmpty() ? List.of() : List.of("plan:" + plan.memoryIds().get(0)),
                "", plan.intensity(), "after_user_finishes", usedMemoryIds != null && !usedMemoryIds.isEmpty());
        if (!candidateVetoes(in, cand).isEmpty()) {
            // A plan with grounded memory ids may pass topic metadata from the plan itself.
            Candidate retry = new Candidate(t, plan.humorType(), "llm",
                    usedMemoryIds == null ? List.of() : usedMemoryIds,
                    plan.memoryIds(), "", plan.intensity(), "after_user_finishes",
                    usedMemoryIds != null && !usedMemoryIds.isEmpty());
            return candidateVetoes(in, retry).isEmpty();
        }
        return true;
    }

    // ------------------------------------------------------------------ nonverbal mapping

    static final Map<String, String[]> BODY_FAMILIES = Map.of(
            "danger", new String[]{"startled", "tense", "emotional_silence"},
            "user_speaking", new String[]{"nod", "curious_lean", "emotional_silence"},
            "quiet", new String[]{"emotional_silence", "nod", "book_react", "rest"},
            "awkward", new String[]{"nervous", "trembling", "look_around"},
            "amused", new String[]{"laugh_shoulder", "laugh", "laugh_hard"},
            "annoyed", new String[]{"head_shake", "frustrated", "look_around"},
            "victory", new String[]{"victory_comeback", "clap", "laugh_shoulder"},
            "thinking", new String[]{"book_react", "nod", "curious_lean"}
    );

    /** Maps to existing EmbodiedBody clips only (53-action catalog); unknown ids fall back safely. */
    static String chooseBody(Input in, String humorType, boolean refrain, int variant) {
        Signals sig = in == null || in.signals == null ? new Signals() : in.signals;
        String text = in == null ? "" : (in.scene + " " + in.observation);
        String family;
        if (!refrain && !"none".equals(humorType) && humorType != null) {
            family = "amused";
        } else if (sig.seriousness >= 0.8f && DANGER_CUES.matcher(text).find()) {
            family = "danger";
        } else if (in != null && in.userSpeaking) {
            family = "user_speaking";
        } else if (sig.seriousness >= 0.6f || sig.humorReceptivity <= 0.2f) {
            family = QUIET_CUES.matcher(text).find() ? "quiet" : "thinking";
        } else {
            family = "quiet";
        }
        String[] seq = BODY_FAMILIES.get(family);
        if (seq == null) return "emotional_silence";
        for (int i = 0; i < seq.length; i++) {
            String clip = seq[Math.floorMod(variant + i, seq.length)];
            if (EmbodiedBody.known(clip)) return clip;
        }
        return "emotional_silence";
    }

    // ------------------------------------------------------------------ helpers

    private static float clamp(float v) { return Float.isFinite(v) ? Math.max(0f, Math.min(1f, v)) : 0f; }

    private static String nullToEmpty(String s) { return s == null ? "" : s; }

    private static String clip(String text, int max) {
        String t = (text == null ? "" : text).replaceAll("\\s+", " ").strip();
        if (max > 0 && t.length() > max) t = t.substring(0, max - 1).strip() + "…";
        return t;
    }
}

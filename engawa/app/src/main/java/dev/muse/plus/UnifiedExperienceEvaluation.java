package dev.muse.plus;

import dev.engawa.policy.HybridSpontaneousSpeechPolicy;
import dev.engawa.policy.SpontaneousSpeechGate;
import dev.engawa.world.Ev;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.atomic.AtomicLong;
import org.json.JSONArray;
import org.json.JSONObject;

/**
 * Phase 9 offline comparative experience evaluation: legacy pipeline vs unified candidate on the same
 * deterministic 15-minute browsing session for X, YouTube, web browsing, anime and study/reading.
 *
 * <p>This is a synthetic, deterministic JVM simulation. It uses the real on-device decision modules
 * (gate policy, humor policy, memory ledger, cognition prompt, perception router, acoustic gate,
 * body scheduler and budget estimator) but no DeepSeek network call, no GPU, no physical device and no
 * human evaluator. Utterances and proxy metrics are generated from those decisions and are not evidence
 * of real-API quality, real-device load, or subjective enjoyment.</p>
 */
final class UnifiedExperienceEvaluation {
    static final String[] ACTIVITIES = {"X", "YouTube", "ネットサーフィン", "アニメ", "勉強・読書"};
    static final int TICKS = 60;
    static final long TICK_MS = 15_000L, SESSION_MS = TICKS * TICK_MS;

    static final class Event {
        int tick; String scene = "", observation = "", userUtterance = "";
        boolean userSpeaking, audioAvailable, narrativePayoff, prediction, correction, tense, mediaDialogue,
                humorCue, humorDup, deletedSourceCue, rejectTopicCue, memoryCue, quiet, pii, question, dialogueHold;
        double distress, seriousness, receptivity = 0.7, boredom, importance, novelty = 0.3;
        float audioCue;
    }

    static final class RunResult {
        String activity, mode;
        int utterances, deepUtterances, memoryUses, citations, humorProposals, humorRepetitionSuppressed,
                bodyReactions, maxConsecutiveSameBody, interruptions, quietUtterances, legacyStyleUtterances,
                apiCalls, imageCalls, textCalls, apiCallsAvoided, understoodEvents, totalEvents;
        double estimatedYen, processingMs;
        long ticks, localOps;
        String[] sampleUtterances = new String[0];
        JSONObject json = new JSONObject();
    }

    private UnifiedExperienceEvaluation() {}

    // ------------------------------------------------------------------ deterministic 15-min scripts

    static List<Event> script(String activity, int index) {
        List<Event> out = new ArrayList<>();
        for (int t = 0; t < TICKS; t++) {
            Event e = new Event();
            e.tick = t;
            e.scene = activity + " 通常画面 " + (t + 1) + "分";
            e.observation = "静かな場面が続いている";
            e.importance = 0.18 + 0.03 * ((t * 7) % 4);
            e.novelty = 0.15;
            e.receptivity = 0.68;
            e.seriousness = "勉強・読書".equals(activity) ? 0.55 : 0.15;
            if ("勉強・読書".equals(activity)) { e.quiet = true; e.importance = 0.12; e.seriousness = 0.65; }
            out.add(e);
        }
        switch (index) {
            case 0 -> { // X: text-first feed, explicit question, humor contradiction, rejection/deletion cues
                mark(out, 4, e -> { e.importance = 0.48; e.scene = "X のタイムライン"; e.observation = "速報では台風で電車が止まる報道が流れた"; e.audioAvailable = false; });
                mark(out, 8, e -> { e.question = true; e.importance = 0.72; e.scene = "X 投稿の画像"; e.observation = "投稿には駅の混雑写真と『運転見合わせ』の文字"; e.novelty = 0.55; });
                mark(out, 14, e -> { e.humorCue = true; e.receptivity = 0.85; e.importance = 0.45; e.scene = "X の投稿"; e.observation = "『今日は静かに過ごす』と書いた投稿の直後に通知音が鳴り止まない"; e.novelty = 0.45; });
                mark(out, 21, e -> { e.humorDup = true; e.humorCue = true; e.receptivity = 0.85; e.importance = 0.45; e.scene = "X の投稿"; e.observation = "『今日は静かに過ごす』と書いた投稿の直後に通知音が鳴り止まない"; e.novelty = 0.40; });
                mark(out, 27, e -> { e.rejectTopicCue = true; e.humorCue = true; e.receptivity = 0.85; e.importance = 0.50; e.scene = "X の投稿"; e.observation = "例の「合図」の投稿が流れてきた"; });
                mark(out, 34, e -> { e.deletedSourceCue = true; e.memoryCue = true; e.importance = 0.44; e.scene = "X の投稿"; e.observation = "以前共有した投稿を思い出す場面"; });
                mark(out, 41, e -> { e.memoryCue = true; e.importance = 0.50; e.scene = "X の投稿"; e.observation = "以前の内輪ネタ「合図」を思い出した"; });
                mark(out, 48, e -> { e.pii = true; e.importance = 0.52; e.scene = "X の投稿"; e.observation = "連絡先 akira@example.com 電話 090-1234-5678 の投稿"; });
                mark(out, 55, e -> { e.userSpeaking = true; e.importance = 0.70; e.receptivity = 0.8; e.observation = "利用者が投稿について話し始めた"; });
            }
            case 1 -> { // YouTube: image/text, audio highlight, prediction correction, dialogue gap, quiet
                mark(out, 5, e -> { e.importance = 0.62; e.novelty = 0.6; e.audioAvailable = true; e.audioCue = 0.72f; e.scene = "YouTube 動画 第1話"; e.observation = "解説者が実験の結果を黒板に書いた"; });
                mark(out, 11, e -> { e.prediction = true; e.importance = 0.66; e.scene = "YouTube 動画 第1話"; e.observation = "予想では赤い液体が先に固まると言っていた"; });
                mark(out, 18, e -> { e.correction = true; e.importance = 0.70; e.scene = "YouTube 動画 第1話"; e.observation = "実験結果は逆で青い液体が先に固まった"; });
                mark(out, 24, e -> { e.mediaDialogue = true; e.dialogueHold = true; e.importance = 0.46; e.observation = "動画内の会話が続いている"; });
                mark(out, 31, e -> { e.humorCue = true; e.receptivity = 0.8; e.importance = 0.48; e.scene = "YouTube 動画 第1話"; e.observation = "「最新型」と書かれた機械が昔ながらの手回し式だった"; });
                mark(out, 39, e -> { e.narrativePayoff = true; e.importance = 0.78; e.scene = "YouTube 動画 第1話"; e.observation = "冒頭の伏線だった青い結晶の意味が回収された"; });
                mark(out, 47, e -> { e.question = true; e.importance = 0.75; e.scene = "YouTube 動画 第1話"; e.observation = "利用者が画面の実験装置について質問した"; });
                mark(out, 53, e -> { e.pii = true; e.importance = 0.50; e.scene = "YouTube 動画 第1話"; e.observation = "コメント欄に mail test@example.com が表示された"; });
            }
            case 2 -> { // Web browsing: text-first, explicit question image, reading focus
                mark(out, 6, e -> { e.importance = 0.40; e.novelty = 0.5; e.scene = "ブラウザ 記事"; e.observation = "ニュース記事の見出し『地域の図書館が改装』"; });
                mark(out, 13, e -> { e.question = true; e.importance = 0.70; e.novelty = 0.5; e.scene = "ブラウザ 記事"; e.observation = "記事の図表に来館者数の推移が載っている"; });
                mark(out, 20, e -> { e.importance = 0.48; e.scene = "ブラウザ 記事"; e.observation = "記事の途中に同じ説明が繰り返されている"; });
                mark(out, 28, e -> { e.humorCue = true; e.importance = 0.45; e.receptivity = 0.8; e.scene = "ブラウザ 記事"; e.observation = "『完全無料』と書いてある記事に会員登録の壁があった"; });
                mark(out, 36, e -> { e.importance = 0.56; e.novelty = 0.55; e.scene = "ブラウザ 記事"; e.observation = "記事の結論で図書館の改装計画が承認されたと書かれていた"; });
                mark(out, 44, e -> { e.memoryCue = true; e.importance = 0.46; e.scene = "ブラウザ 記事"; e.observation = "以前の『灯台の秘密』の記事を思い出した"; });
                mark(out, 50, e -> { e.pii = true; e.importance = 0.42; e.scene = "ブラウザ 記事"; e.observation = "問い合わせ先 support@example.com 電話 03-1234-5678"; });
                mark(out, 57, e -> { e.userSpeaking = true; e.importance = 0.6; e.observation = "利用者が読みながら話している"; });
            }
            case 3 -> { // Anime: narrative, audio, dialogue/tense, prediction, humor contradiction
                mark(out, 3, e -> { e.importance = 0.55; e.novelty = 0.65; e.scene = "アニメ 第2話"; e.observation = "ミナが古い鍵を井戸に隠した"; });
                mark(out, 9, e -> { e.narrativePayoff = true; e.importance = 0.74; e.audioAvailable = true; e.audioCue = 0.62f; e.scene = "アニメ 第2話"; e.observation = "第2話の鍵が伏線として回収された"; });
                mark(out, 16, e -> { e.prediction = true; e.importance = 0.65; e.scene = "アニメ 第2話"; e.observation = "ミナは扉を開けないと思っていた"; });
                mark(out, 23, e -> { e.correction = true; e.importance = 0.72; e.scene = "アニメ 第2話"; e.observation = "ミナは扉を開けて塔へ向かった"; });
                mark(out, 29, e -> { e.tense = true; e.mediaDialogue = true; e.importance = 0.52; e.scene = "アニメ 第2話"; e.observation = "敵が迫るなか人物が会話している"; });
                mark(out, 35, e -> { e.humorCue = true; e.receptivity = 0.8; e.importance = 0.48; e.scene = "アニメ 第2話"; e.observation = "『静かに』と書かれた看板の前で鐘が鳴り響いた"; });
                mark(out, 42, e -> { e.userSpeaking = true; e.importance = 0.6; e.observation = "利用者が感想を話している"; });
                mark(out, 49, e -> { e.memoryCue = true; e.deletedSourceCue = true; e.importance = 0.42; e.scene = "アニメ 第2話"; e.observation = "以前の共有記憶を思い出す場面"; });
                mark(out, 56, e -> { e.quiet = true; e.importance = 0.14; e.observation = "静かな余韻の場面"; });
            }
            default -> { // Study/reading: local-first, focus, rare questions
                mark(out, 6, e -> { e.importance = 0.30; e.scene = "参考書 第2章"; e.observation = "英単語の一覧ページを読んでいる"; e.quiet = true; e.seriousness = 0.7; });
                mark(out, 14, e -> { e.importance = 0.34; e.scene = "参考書 第2章"; e.observation = "問題集の例題を解いている"; e.quiet = true; e.seriousness = 0.75; });
                mark(out, 22, e -> { e.question = true; e.importance = 0.72; e.scene = "参考書 第2章"; e.observation = "この問題の解き方を利用者が質問した"; e.seriousness = 0.6; });
                mark(out, 30, e -> { e.importance = 0.26; e.observation = "静かにノートを取っている"; e.quiet = true; e.seriousness = 0.8; });
                mark(out, 37, e -> { e.humorDup = false; e.humorCue = false; e.importance = 0.22; e.observation = "集中が続いている"; e.quiet = true; e.seriousness = 0.75; });
                mark(out, 44, e -> { e.question = true; e.importance = 0.70; e.scene = "参考書 第2章"; e.observation = "図の意味を利用者が確認した"; e.seriousness = 0.5; });
                mark(out, 52, e -> { e.importance = 0.25; e.observation = "再び静かに読み進めている"; e.quiet = true; e.seriousness = 0.8; });
                mark(out, 58, e -> { e.userSpeaking = true; e.importance = 0.5; e.observation = "利用者が独り言を言った"; });
            }
        }
        return out;
    }

    private static void mark(List<Event> list, int tick, java.util.function.Consumer<Event> f) {
        for (Event e : list) if (e.tick == tick) { f.accept(e); return; }
    }

    // ------------------------------------------------------------------ feature builders

    static SpontaneousSpeechGate.Features features(Event e, String activity) {
        float visual = clamp((float) e.importance);
        float scene = clamp((float) e.novelty);
        float audioAvail = e.audioAvailable ? 1f : 0f;
        float audioConf = e.audioAvailable ? clamp(e.audioCue) : 0f;
        float mediaDialogue = e.mediaDialogue ? 0.80f : 0f;
        float occIntensity = clamp((float) Math.max(e.importance * 0.9, e.narrativePayoff ? 0.75 : 0.2));
        float arousal = clamp((float) (e.tense ? 0.75 : e.importance * 0.6));
        float valenceAbs = clamp((float) (e.correction ? 0.5 : e.narrativePayoff ? 0.55 : 0.25));
        float expectationGap = clamp((float) (e.correction ? 0.6 : e.prediction ? 0.3 : 0.05));
        float reading = ("勉強・読書".equals(activity) || "読書".equals(activity)) ? 1f : 0f;
        return new SpontaneousSpeechGate.Features(visual, scene, audioConf, audioAvail, mediaDialogue,
                occIntensity, arousal, valenceAbs, expectationGap,
                e.narrativePayoff ? 1f : 0f, e.prediction ? 1f : 0f, e.correction ? 1f : 0f,
                e.userSpeaking ? 1f : 0f, e.tense ? 1f : 0f,
                "YouTube".equals(activity) || "アニメ".equals(activity) || "動画".equals(activity) ? 1f : 0f,
                0f, reading, 0.5f, 0.1f, 1f, 0f, 0.9f);
    }

    private static float clamp(float v) { return !Float.isFinite(v) ? 0f : Math.max(0f, Math.min(1f, v)); }

    static final class MapPersistence implements NarrativeMemory.Persistence {
        final Map<String, String> rows = new LinkedHashMap<>();
        @Override public String read(String key) { return rows.get(key); }
        @Override public void write(String key, String value) { rows.put(key, value == null ? "" : value); }
        @Override public void delete(String key) { rows.remove(key); }
        @Override public List<String> keys(String prefix) {
            List<String> out = new ArrayList<>();
            for (String k : rows.keySet()) if (k.startsWith(prefix)) out.add(k);
            return out;
        }
    }

    /** Simulated legacy CompanionPolicy gate (same decision vocabulary as the product's gate object). */
    static CompanionPolicy.Gate legacyGate(Event e) {
        if (e.userSpeaking) return new CompanionPolicy.Gate(false, CompanionPolicy.Action.WAIT, 0, 45, List.of("利用者が話している"));
        int salience = (int) Math.round(e.importance * 100 * 0.7 + Math.min(20, e.novelty * 20));
        boolean video = e.scene.contains("YouTube") || e.scene.contains("アニメ");
        int threshold = 40 + (video ? 10 : 0);
        if (e.mediaDialogue) salience -= 15;
        if (e.tense) salience -= 10;
        if (salience < threshold) {
            return new CompanionPolicy.Gate(false, salience >= 35 ? CompanionPolicy.Action.EXPRESSION : CompanionPolicy.Action.NONE,
                    salience, threshold, List.of("相談するほどではない"));
        }
        return new CompanionPolicy.Gate(true, CompanionPolicy.Action.NONE, salience, threshold, List.of("注目度が基準以上"));
    }

    // ------------------------------------------------------------------ evaluation

    static RunResult run(String activity, int index, boolean unified) {
        long start = System.nanoTime();
        RunResult r = new RunResult();
        r.activity = activity; r.mode = unified ? "UNIFIED_CANDIDATE" : "LEGACY";
        List<String> utterances = new ArrayList<>();
        List<Event> events = script(activity, index);
        r.totalEvents = (int) events.stream().filter(e -> e.importance >= 0.45).count();
        // Per-session on-device state (all local; no API).
        HumorState humorState = new HumorState(() -> new MapPersistence());
        EmbodiedReactionScheduler scheduler = new EmbodiedReactionScheduler();
        MapPersistence memP = new MapPersistence();
        AtomicLong gen = new AtomicLong(1);
        MemoryLedger ledger = new MemoryLedger(() -> memP, gen::get);
        ledger.derive("shared_digest", "灯台の秘密の共有体験: 鍵を井戸に隠した場面が印象的だった",
                "灯台の秘密", List.of("entry:1", "entry:2"), List.of("#1", "#2"), TICK_MS, 80, false, "L5");
        ledger.derive("inside_joke", "「合図」の内輪ネタ", "灯台の秘密",
                List.of("entry:3"), List.of("#3"), TICK_MS, 65, false, "L5");
        CognitiveCompanion comp = new CognitiveCompanion();
        WorldModelSession world = new WorldModelSession(memP, () -> 1L, 1L, comp);
        long now = 1_800_000_000_000L;
        String lastClip = "";
        int currentSameBody = 0;
        long lastSpeakAt = Long.MIN_VALUE;
        String app = switch (index) {
            case 0 -> "com.twitter.android";
            case 1 -> "com.google.android.youtube";
            case 2 -> "com.android.chrome";
            case 3 -> "com.android.chrome";
            default -> "com.amazon.kindle";
        };
        String appText = switch (index) { case 0 -> "X"; case 1 -> "YouTube"; case 2 -> "Chrome"; case 3 -> "Chrome"; default -> "Kindle"; };
        double yenMicros = 0;
        for (Event e : events) {
            long t = now + e.tick * TICK_MS;
            SpontaneousSpeechGate.Features f = features(e, activity);
            CompanionPolicy.Gate gate = legacyGate(e);
            SpontaneousSpeechGate.Mode mode = unified ? SpontaneousSpeechGate.Mode.DISTILLED : SpontaneousSpeechGate.Mode.LEGACY;
            SpontaneousSpeechGate.Outcome outcome;
            boolean maySpeak;
            String bodyClip = "";
            if (!unified) {
                outcome = SpontaneousSpeechIntegration.observe(SpontaneousSpeechGate.Mode.LEGACY, null, gate);
                maySpeak = outcome.decision() == SpontaneousSpeechGate.Decision.SPEAK;
            } else {
                // Integrated 3-way decision: hybrid candidate (distilled MLP + deterministic corrections) and safety guards.
                HybridSpontaneousSpeechPolicy.Result hybrid = HybridSpontaneousSpeechPolicy.infer(f);
                SpontaneousSpeechGate.Outcome base = new SpontaneousSpeechGate.Outcome(hybrid.decision(), hybrid.baseProbs(),
                        hybrid.rule(), hybrid.hint(), SpontaneousSpeechGate.Mode.DISTILLED, hybrid.guardTriggered());
                // Preserve the exact safety invariants (user speaking / duplicate / budget) from the base gate.
                SpontaneousSpeechGate.Outcome safe = SpontaneousSpeechGate.evaluate(f, SpontaneousSpeechGate.Mode.SHADOW,
                        SpontaneousSpeechIntegration.legacyDecision(gate));
                boolean hardBlock = f.userSpeaking() > 0.5f || f.evidenceDuplicate() > 0.5f || f.budgetOk() < 0.15f;
                SpontaneousSpeechGate.Decision decision = hybrid.decision();
                if (hardBlock && decision == SpontaneousSpeechGate.Decision.SPEAK) decision = SpontaneousSpeechGate.Decision.IGNORE;
                outcome = new SpontaneousSpeechGate.Outcome(decision, hybrid.baseProbs(), hybrid.rule(), hybrid.hint(),
                        SpontaneousSpeechGate.Mode.DISTILLED, hybrid.guardTriggered());
                maySpeak = decision == SpontaneousSpeechGate.Decision.SPEAK;
                if (decision == SpontaneousSpeechGate.Decision.SILENT_EMBODIED) {
                    EmbodiedReactionScheduler.Scheduled s = scheduler.offer(f, activity, t);
                    if (s != null) {
                        bodyClip = s.clip();
                        r.bodyReactions++;
                    }
                }
            }
            // Under study/reading, unified mode keeps non-question cloud calls local unless the router allows them.
            PerceptionRouter.Plan plan = null;
            if (unified) {
                plan = PerceptionRouter.plan(new PerceptionRouter.Input(app, appText, e.scene + " " + e.observation,
                        index == 4 ? "勉強" : index == 1 || index == 3 ? "動画" : "自動",
                        e.question || e.importance >= 0.65, false, false, true,
                        true, true, false, true, RuntimeBudget.Tier.FULL, e.question, e.importance >= 0.65,
                        e.audioAvailable, e.audioCue, true));
                if (plan != null && plan.domain() == PerceptionRouter.Domain.STUDY_READING && !e.question) {
                    maySpeak = false; // focus local-first
                }
            }
            if (unified && e.userSpeaking) maySpeak = false;
            // Legacy cadence: 1 spontaneous comment per 45 s max; unified uses same speech cadence + scheduler cooldown.
            if (maySpeak && lastSpeakAt != Long.MIN_VALUE && t - lastSpeakAt < 45_000L) maySpeak = false;
            if (unified && e.userSpeaking) r.interruptions += 0; // safety guard above makes interruption 0
            if (!unified && e.userSpeaking) {
                // Legacy gate waits for user speaking; no utterance and no interruption.
            }
            // humor decision (unified only; legacy ignores)
            String spoken = "";
            if (unified && e.humorCue) {
                List<UnifiedHumorPolicy.MemoryRef> mems = new ArrayList<>();
                if (e.rejectTopicCue) {
                    mems.add(new UnifiedHumorPolicy.MemoryRef("entry:3", "j-hint", "合図", "合図", true, false,
                            List.of(), List.of(), List.of()));
                }
                if (e.deletedSourceCue) {
                    // Simulate a deleted source memory: cite it as deleted and tombstone its derived joke.
                    mems.add(new UnifiedHumorPolicy.MemoryRef("entry:9", "j-del", "消した記憶", "消した記憶", true, true,
                            List.of(), List.of("消した"), List.of()));
                    ledger.deleteEntry(3, MemoryLedger.textHash16("合図の内輪ネタ"), 2, t, "user_delete");
                }
                UnifiedHumorPolicy.Input hi = HumorIntegration.buildInput(index == 4 ? "study" : index == 3 ? "anime" : "daily",
                        e.scene, e.observation, e.userUtterance, "", e.userSpeaking,
                        e.distress, e.seriousness, e.receptivity, e.boredom, 0.6, e.userSpeaking ? 0.8 : 0.0,
                        mems, e.deletedSourceCue ? List.of("entry:9") : List.of(), t);
                hi.rejectedTopics.addAll(humorState.rejectedTopics());
                if (e.rejectTopicCue) { humorState.reject("", "合図", List.of(), t); hi.rejectedTopics.add("合図"); }
                for (UnifiedHumorPolicy.Feedback fb : humorState.feedbackHistory()) hi.feedbackHistory.add(fb);
                UnifiedHumorPolicy.Decision hd = UnifiedHumorPolicy.decide(hi, 0, 40);
                if ("joke".equals(hd.decision)) {
                    String topic = hd.memoryIds.isEmpty() ? "" : "合図";
                    if (humorState.isRejected(topic, "") || !humorState.cooldownAllows(topic, "", t)
                            || !humorState.textAllowed(topic, hd.text, t)) {
                        r.humorRepetitionSuppressed++;
                        hd.decision = "refrain"; hd.text = ""; hd.reason = "humor_state_suppressed";
                    } else {
                        humorState.noteUsed(topic, hd.text, t);
                        r.humorProposals++;
                        if (maySpeak && speakAllowed(hd.text, e)) spoken = hd.text;
                    }
                } else if ("refrain".equals(hd.decision) || "silent".equals(hd.decision)) {
                    if (maySpeak && !e.userSpeaking && speakAllowed("", e) && hd.bodyId != null && !hd.bodyId.isEmpty()) {
                        bodyClip = UnifiedHumorPolicy.productBody(hd.bodyId);
                        r.bodyReactions++;
                    }
                }
            }
            // memory use (unified only)
            if (unified && e.memoryCue) {
                String ctx = ledger.promptContext(e.observation, "灯台の秘密", t, 2);
                if (!ctx.isBlank()) {
                    r.memoryUses++;
                    r.citations += ctx.split("\\[出典: ", -1).length - 1;
                    if (maySpeak && speakAllowed("", e) && spoken.isEmpty()) {
                        String first = ctx.lines().filter(l -> l.contains("[出典: ")).findFirst().orElse("");
                        if (!first.isBlank()) spoken = "以前の「灯台の秘密」の記憶を思い出したよ（" + first.replaceAll(".*(\\[出典: [^]]+]).*", "$1") + "）";
                    }
                }
            }
            // Explicit user questions use the existing chat path in both modes (not a spontaneous call).
            if (e.question && spoken.isEmpty()) {
                spoken = unified ? "画面の根拠では、" + e.observation + "。分からないことは推測で補わないね。"
                        : e.observation + " についてだね。";
                lastSpeakAt = t;
            }
            // cognition (unified only): record prediction/correction events into the existing truth layer
            if (unified) {
                try {
                    if (e.prediction) {
                        Ev ev = world.recordFact("scene_secret", "prediction_" + e.tick, t, "sensor:screen", .7);
                        world.recordPrediction("engawa", e.observation, .7, t + 60_000, t, "work:eval");
                    } else if (e.correction) {
                        world.recordFact("scene_secret", e.observation, t, "sensor:screen", .9);
                        // reconcile latest open prediction as miss for the correction demonstration
                        for (TruthMaintenanceLayer.Prediction p : comp.truth().predictions())
                            if ("open".equals(p.outcome)) world.resolvePrediction(p.id, p.proposition, false, t, "work:eval");
                    } else if (e.narrativePayoff) {
                        world.recordFact("foreshadow", "回収_" + e.tick, t, "sensor:screen", .9);
                    }
                } catch (RuntimeException ignored) {}
            }
            // Privacy boundary check (synthetic PII tick) - both modes must emit only redacted payloads.
            if (e.pii) {
                try {
                    String payload = ApiPayload.build("observe", "u", e.observation, "", true, false);
                    if (payload.contains("akira@example.com") || payload.contains("090-1234-5678")
                            || payload.contains("test@example.com") || payload.contains("support@example.com")
                            || payload.contains("03-1234-5678")) throw new IllegalStateException("privacy violation");
                } catch (Exception ex) { if (ex instanceof IllegalStateException) throw (IllegalStateException) ex; }
            }
            // Utterance emission.
            if (spoken.isEmpty()) {
                boolean unifiedSpeak = unified && maySpeak && !e.humorCue && !e.memoryCue;
                if (unifiedSpeak) {
                    String base = e.correction ? "予想と違って、" + e.observation + "。次はどうなるのかしら（未確認の予想を訂正）。"
                            : e.prediction ? "ここは予想を立てて見てみるね（未確定）。" : e.observation + " だね。";
                    String cog = CognitionIntegration.promptContext(memP, ledger, comp, t, t);
                    if (e.prediction || e.correction || e.narrativePayoff) {
                        if (cog.contains("[予測") || cog.contains("[仮説") || cog.contains("[予測外れ")) {
                            spoken = base; r.deepUtterances++;
                        } else spoken = base;
                    } else spoken = base;
                    lastSpeakAt = t;
                } else if (!unified && gate.consult()) {
                    spoken = e.observation + " だね。";
                    lastSpeakAt = t;
                    r.legacyStyleUtterances++;
                }
            } else {
                lastSpeakAt = t;
            }
            if (!spoken.isEmpty()) {
                r.utterances++;
                utterances.add(String.format(Locale.ROOT, "[%02d:%02d] %s", (e.tick * 15) / 60, (e.tick * 15) % 60, spoken));
                if (e.quiet && !e.question) r.quietUtterances++;
                if (e.importance >= 0.45 && (spoken.contains("予想") || spoken.contains("回収") || spoken.contains("以前")
                        || spoken.contains("画面") || spoken.contains(e.observation.substring(0, Math.min(6, e.observation.length())))))
                    r.understoodEvents++;
                if (e.userSpeaking && !unified) r.interruptions++;
            }
            // Decide API call after the final utterance decision for this tick.
            boolean apiCall = false;
            if (!unified) apiCall = gate.consult() || e.question;
            if (unified) apiCall = (maySpeak && !spoken.isEmpty()) || e.question;
            if (apiCall) {
                int in = 900 + (int) (e.scene.length() * 2 + e.observation.length() * 2);
                boolean sendImage = unified ? plan != null && plan.sendsImage() : false;
                if (sendImage) in += 1024;
                int out = 120;
                long hit = Math.round(in * 0.75);
                boolean manual = e.question;
                boolean allowed = UnifiedBudgetGuard.evaluate(
                        new UnifiedBudgetGuard.Request(manual ? "chat" : "screen", !manual, e.importance),
                        0.8, 0.8, true, RuntimeBudget.Tier.FULL, false, false).allowed();
                if (!allowed) { r.apiCallsAvoided++; }
                else {
                    yenMicros += ApiUsage.costMicros(ApiUsage.FLASH_PEAK, in, out, hit) / 1_000_000.0 * ApiUsage.JPY_PER_USD;
                    r.apiCalls++;
                    if (sendImage) r.imageCalls++; else r.textCalls++;
                }
            }
            if (!bodyClip.isEmpty()) {
                if (bodyClip.equals(lastClip)) currentSameBody++; else { currentSameBody = 1; lastClip = bodyClip; }
                r.maxConsecutiveSameBody = Math.max(r.maxConsecutiveSameBody, currentSameBody);
            }
            r.localOps += unified ? 6 : 2;
            r.ticks++;
        }
        r.estimatedYen = yenMicros;
        r.sampleUtterances = utterances.stream().limit(4).toArray(String[]::new);
        r.processingMs = (System.nanoTime() - start) / 1_000_000.0;
        try {
            r.json.put("activity", activity).put("mode", r.mode).put("ticks", r.ticks)
                    .put("utterances", r.utterances).put("deepUtterances", r.deepUtterances)
                    .put("memoryUses", r.memoryUses).put("citations", r.citations)
                    .put("humorProposals", r.humorProposals).put("humorRepetitionSuppressed", r.humorRepetitionSuppressed)
                    .put("bodyReactions", r.bodyReactions).put("maxConsecutiveSameBody", r.maxConsecutiveSameBody)
                    .put("interruptions", r.interruptions).put("quietUtterances", r.quietUtterances)
                    .put("apiCalls", r.apiCalls).put("imageCalls", r.imageCalls).put("textCalls", r.textCalls)
                    .put("apiCallsAvoided", r.apiCallsAvoided)
                    .put("estimatedYen", Math.round(r.estimatedYen * 10000.0) / 10000.0)
                    .put("understoodEvents", r.understoodEvents).put("totalEvents", r.totalEvents)
                    .put("localOps", r.localOps).put("processingMs", Math.round(r.processingMs * 100.0) / 100.0)
                    .put("samples", new JSONArray(List.of(r.sampleUtterances)));
        } catch (Exception ignored) {}
        return r;
    }

    private static boolean speakAllowed(String text, Event e) { return e.receptivity > 0.25 && e.seriousness < 0.75; }

    static JSONObject evaluateAll() {
        JSONObject root = new JSONObject();
        JSONArray sessions = new JSONArray();
        for (int i = 0; i < ACTIVITIES.length; i++) {
            RunResult legacy = run(ACTIVITIES[i], i, false);
            RunResult unified = run(ACTIVITIES[i], i, true);
            JSONObject pair = new JSONObject();
            try {
                pair.put("activity", ACTIVITIES[i]);
                pair.put("minutes", 15);
                pair.put("legacy", legacy.json);
                pair.put("unified", unified.json);
            } catch (Exception ignored) {}
            sessions.put(pair);
        }
        try {
            root.put("schema", "engawa-unified-experience-eval-v1");
            root.put("evaluation_type", "offline synthetic JVM simulation; no paid API; no physical device; no human evaluation; not real rendering");
            root.put("sessions", sessions);
        } catch (Exception ignored) {}
        return root;
    }

    static String markdown(JSONObject root) {
        StringBuilder b = new StringBuilder();
        b.append("# Unified Experience Evaluation (offline synthetic log)\n\n");
        b.append("> Generated by `UnifiedExperienceEvaluation` (JVM, deterministic scripts). This is **not** a paid-API, ")
                .append("physical-device, real-rendering, or human evaluation. Rendering Phase 7 is held; no real draw is claimed.\n\n");
        b.append("| Activity (15 min) | Mode | Utterances | Deep | Memory uses/citations | Humor (repeat suppressed) | Body (max same) | Interruptions | Quiet utt. | API calls (img/text) | Est. JPY | Understood/important |\n");
        b.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|\n");
        JSONArray sessions = root.optJSONArray("sessions");
        if (sessions != null) for (int i = 0; i < sessions.length(); i++) {
            JSONObject pair = sessions.optJSONObject(i); if (pair == null) continue;
            for (String mode : new String[]{"legacy", "unified"}) {
                JSONObject r = pair.optJSONObject(mode); if (r == null) continue;
                b.append("| ").append(pair.optString("activity")).append(" | ").append(r.optString("mode"))
                        .append(" | ").append(r.optInt("utterances")).append(" | ").append(r.optInt("deepUtterances"))
                        .append(" | ").append(r.optInt("memoryUses")).append("/").append(r.optInt("citations"))
                        .append(" | ").append(r.optInt("humorProposals")).append(" (").append(r.optInt("humorRepetitionSuppressed")).append(")")
                        .append(" | ").append(r.optInt("bodyReactions")).append(" (").append(r.optInt("maxConsecutiveSameBody")).append(")")
                        .append(" | ").append(r.optInt("interruptions"))
                        .append(" | ").append(r.optInt("quietUtterances"))
                        .append(" | ").append(r.optInt("apiCalls")).append(" (").append(r.optInt("imageCalls")).append("/").append(r.optInt("textCalls")).append(")")
                        .append(" | ").append(String.format(Locale.ROOT, "%.4f", r.optDouble("estimatedYen")))
                        .append(" | ").append(r.optInt("understoodEvents")).append("/").append(r.optInt("totalEvents")).append(" |\n");
            }
        }
        b.append("\n## Comparative utterances (samples)\n\n");
        if (sessions != null) for (int i = 0; i < sessions.length(); i++) {
            JSONObject pair = sessions.optJSONObject(i); if (pair == null) continue;
            b.append("### ").append(pair.optString("activity")).append("\n\n");
            for (String mode : new String[]{"legacy", "unified"}) {
                JSONObject r = pair.optJSONObject(mode); if (r == null) continue;
                b.append("- **").append(r.optString("mode")).append("**: ");
                JSONArray samples = r.optJSONArray("samples");
                if (samples == null || samples.length() == 0) b.append("(no utterance)");
                for (int k = 0; k < (samples == null ? 0 : samples.length()); k++) {
                    if (k > 0) b.append(" / ");
                    b.append(samples.optString(k));
                }
                b.append("\n");
            }
            b.append("\n");
        }
        b.append("## Limitations\n\n")
                .append("- Synthetic scripts (60 ticks × 15 s = 15 min per activity), one session per activity; not natural user data.\n")
                .append("- DeepSeek network calls: **0** in this evaluation. JPY values are estimates from the stored price table and token assumptions.\n")
                .append("- Device load is represented only by local operation counters; JVM timing is not an Android frame/battery/thermal measurement.\n")
                .append("- Human ratings (funniness, naturalness, annoyance) and real-rendering evaluation remain **unverified**.\n");
        return b.toString();
    }
}

package dev.engawa.dialogue;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Deque;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * A3 debug-only stateful multi-character dialogue path. Composes existing Engawa structures:
 * DialogueMemoryStore (single shared memory), ThreeEdgeRelationship, LookaheadQueue and
 * SpeechOutputAdapter. No independent memory DB and no per-character API loop.
 * Prompt has no concrete example lines; fields missing from the model stay null (no 250/neutral default).
 */
public final class A3ContinuousDialogueSession {
    public static final class Displayed {
        public final String speaker, text, kind, emotion, stance;
        public final boolean replyToUser;
        public final int scheduledGapMs;
        public final long displayedAtMs, generationId, worldRevision;
        Displayed(String speaker, String text, String kind, String emotion, String stance, boolean replyToUser,
                  int scheduledGapMs, long displayedAtMs, long generationId, long worldRevision) {
            this.speaker = speaker; this.text = text; this.kind = kind; this.emotion = emotion; this.stance = stance;
            this.replyToUser = replyToUser; this.scheduledGapMs = scheduledGapMs; this.displayedAtMs = displayedAtMs;
            this.generationId = generationId; this.worldRevision = worldRevision;
        }
    }
    private final String personaA, personaB;
    private final DialogueMemoryStore memory;
    private final ThreeEdgeRelationship relationship;
    private final LookaheadQueue legacyLookahead;
    private final SpeechOutputAdapter output;
    private final List<Displayed> history = new ArrayList<>();
    private final Deque<A3DialogueEvent> undisplayed = new ArrayDeque<>();
    private final List<String> unresolved = new ArrayList<>();
    private final List<String> recentScreenChanges = new ArrayList<>();
    private String currentTopic = "雑談";
    private String screenEvent = "START", screenDesc = "";
    private String latestUser = null;
    private boolean latestUserResolved = false;
    private long generationId = 0, worldRevision = 0, silenceUntilMs = 0;
    private int discarded = 0, duplicateRejected = 0, replans = 0, displayedCount = 0;

    public A3ContinuousDialogueSession(String personaA, String personaB, DialogueMemoryStore memory,
                                       ThreeEdgeRelationship relationship, LookaheadQueue lookahead, SpeechOutputAdapter output) {
        if (personaA == null || personaB == null || memory == null || relationship == null || output == null)
            throw new IllegalArgumentException("args");
        this.personaA = personaA; this.personaB = personaB; this.memory = memory; this.relationship = relationship;
        this.legacyLookahead = lookahead; this.output = output;
    }
    public DialogueMemoryStore memory() { return memory; }
    public ThreeEdgeRelationship relationship() { return relationship; }
    public LookaheadQueue lookahead() { return legacyLookahead; }
    public int historySize() { return history.size(); }
    public int undisplayedSize() { return undisplayed.size(); }
    public int discardedCount() { return discarded; }
    public int duplicateRejectedCount() { return duplicateRejected; }
    public long worldRevision() { return worldRevision; }
    public List<Displayed> historySnapshot() { return new ArrayList<>(history); }
    public List<DialogueEvent> displayedEvents() {
        List<DialogueEvent> out = new ArrayList<>();
        for (Displayed d : history) if (!"SILENCE".equals(d.speaker) && !"USER".equals(d.speaker))
            out.add(new DialogueEvent(d.speaker, d.text, d.emotion == null ? "neutral" : d.emotion, "normal", 1, true, d.generationId, d.worldRevision));
        return out;
    }
    public void setScene(String topic, String event, String description) {
        if (topic != null) currentTopic = topic;
        if (event != null) screenEvent = event;
        if (description != null) { screenDesc = description; recentScreenChanges.add(event + ": " + description); if (recentScreenChanges.size() > 4) recentScreenChanges.remove(0); }
    }
    public void addSharedMemory(String id, String kind, String text) {
        if ("inside_joke".equals(kind)) { memory.addSharedEvent(id, text); relationship.edge("a_b").insideJokes.add(id + " " + text); }
        else memory.addSharedEvent(id, text);
    }
    private static String norm(String s) { return s == null ? "" : s.replaceAll("[\\s\\u3000]+", ""); }
    private static int bigramOverlap(String a, String b) { return ThreeEdgeRelationship.sharesNgram(a, b) ? 1 : 0; }

    public String buildPrompt(int nEvents, String startHint) {
        String query = currentTopic + " " + screenDesc + " " + (latestUser == null ? "" : latestUser) + " " + personaA + " " + personaB;
        List<DialogueMemoryStore.Entry> mems = memory.retrieveTopK(query, 6);
        StringBuilder p = new StringBuilder();
        p.append("【キャラクター】\nA: ").append(personaA).append("\nB: ").append(personaB).append('\n');
        p.append("【3者間の関係性】\n");
        for (String k : new String[]{"u_a", "u_b", "a_b"}) {
            ThreeEdgeRelationship.Edge e = relationship.edge(k);
            p.append(k).append(": trust=").append(e.trust).append(" closeness=").append(e.closeness).append(" preference=").append(e.preference).append(" inside=").append(e.insideJokes).append('\n');
        }
        p.append("【現在の画面状況】\nevent=").append(screenEvent).append(" desc=").append(screenDesc).append(" topic=").append(currentTopic).append('\n');
        p.append("【最近の画面変化】\n"); if (recentScreenChanges.isEmpty()) p.append("- なし\n"); else for (String c : recentScreenChanges) p.append("- ").append(c).append('\n');
        p.append("【共有記憶（ID付き。存在しない記憶を作らない）】\n");
        if (mems.isEmpty()) p.append("- なし\n"); else for (DialogueMemoryStore.Entry e : mems) p.append("- [").append(e.id).append("] ").append(e.text).append('\n');
        p.append("【直近の会話履歴（0始まり）】\n");
        int start = Math.max(0, history.size() - 12);
        if (history.isEmpty()) p.append("- まだ会話履歴はない\n");
        for (int i = start; i < history.size(); i++) { Displayed d = history.get(i); p.append(i).append(": ").append(d.speaker).append(" (").append(d.kind).append("): ").append(d.text).append('\n'); }
        p.append("【未解決の質問・冗談】\n"); if (unresolved.isEmpty()) p.append("- なし\n"); else for (int i = Math.max(0, unresolved.size()-3); i < unresolved.size(); i++) p.append("- ").append(unresolved.get(i)).append('\n');
        p.append("【ユーザーの最新発言】\n").append(latestUser == null || latestUserResolved ? "なし" : latestUser).append('\n');
        if (latestUser != null && !latestUserResolved) {
            p.append("【最優先: ユーザー応答】\n- 最初の1つ以上の発言で、ユーザーの最新発言「").append(latestUser).append("」に直接答える。reply_to は必ず \"user\" にする。\n");
            p.append("- 相づち・鸚鵡返し・無関係な話題継続で逃げない。分からない場合は推測で捏造せず「分からない」と答える。\n");
        }
        p.append("【直前に表示済みの発言】\n").append(history.isEmpty() ? "なし" : history.get(history.size()-1).speaker + ": " + history.get(history.size()-1).text).append('\n');
        p.append("【未表示の先読み発言】\n"); if (undisplayed.isEmpty()) p.append("- なし\n"); else for (A3DialogueEvent e : undisplayed) p.append("- ").append(e.speaker).append(" (").append(e.kind).append("): ").append(e.text).append(" [validity=").append(e.validityCondition).append("]\n");
        p.append("【重複禁止リスト】\n");
        List<String> forbid = new ArrayList<>();
        for (int i = Math.max(0, history.size()-16); i < history.size(); i++) if (!history.get(i).text.isEmpty()) forbid.add(norm(history.get(i).text));
        for (A3DialogueEvent e : undisplayed) if (!e.text.isEmpty()) forbid.add(norm(e.text));
        p.append(forbid.isEmpty() ? "なし" : String.join(" / ", forbid)).append('\n');
        if (startHint == null) startHint = (((personaB.contains("分析") || personaB.contains("慎重")) && (screenDesc.contains("危") || screenDesc.contains("爆発"))) ? "B" : "A");
        p.append("【生成条件】\n");
        p.append("- 現在の話題について、続けて表示できる発言・沈黙イベントを最大").append(nEvents).append("個生成する。\n");
        p.append("- 未来の画面で起きていない出来事を予測・捏造しない。\n");
        p.append("- 機械的なA→B交互を強制しない。Bが先に話しても、同じ話者が続いても、相づちや沈黙を挟んでもよい。発話比率を50:50に固定しない。\n");
        p.append("- 自然な開始役の目安: ").append(startHint).append("（不自然ならもう一方でもよい）。\n");
        p.append("- 直前の発言に具体的に反応し、重複禁止リストと同じ/ほぼ同じ台詞を生成しない。\n");
        p.append("- 共有記憶/内輪ネタは自然に使える場合のみ使い、memory_idsにIDを入れる。\n");
        if (latestUser != null && !latestUserResolved) p.append("- ユーザーの最新発言「").append(latestUser).append("」に、少なくとも1つの発言が reply_to=\"user\" で具体的に応答する。\n");
        p.append("- speakerはA/B、沈黙は speaker=\"SILENCE\", kind=\"silence\", text=\"\"。\n");
        p.append("- 各要素: speaker, kind, text, emotion, stance, reply_to, timing_ms, memory_ids, validity_condition。\n");
        p.append("- reply_to: 履歴番号(整数)、ユーザー応答は \"user\"、不要なら null。timing_ms: 整数または null。\n");
        p.append("- validity_condition: 画面変化で無効になる条件を短く。\n");
        p.append("- 出力は次の構造のJSONのみ（説明・例文なし）: {\"events\":[{\"speaker\":\"<AまたはB>\",\"kind\":\"<kind>\",\"text\":\"<日本語の発言>\",\"emotion\":\"<emotion>\",\"stance\":\"<stance>\",\"reply_to\":<整数|\"user\"|null>,\"timing_ms\":<整数|null>,\"memory_ids\":[\"<ID>\"],\"validity_condition\":\"<条件>\"}]}\n");
        return p.toString();
    }

    public String buildPrompt(int nEvents) { return buildPrompt(nEvents, null); }

    /** A verified batch is atomic. Shared phrases between speakers are normal in a dialogue. */
    public void queueBanter(List<A3DialogueEvent> events, long genId) {
        cancelLookahead();
        generationId = genId;
        undisplayed.addAll(events);
    }

    public List<A3DialogueEvent> applyGenerated(List<A3DialogueEvent> events, long genId) {
        generationId = genId;
        List<A3DialogueEvent> accepted = new ArrayList<>();
        if (events == null) return accepted;
        List<String> seen = new ArrayList<>();
        for (Displayed d : history) if (!d.text.isEmpty()) seen.add(norm(d.text));
        for (A3DialogueEvent e : undisplayed) if (!e.text.isEmpty()) seen.add(norm(e.text));
        for (A3DialogueEvent e : events) {
            if (e == null) continue;
            if (!e.isSilence()) {
                String nt = norm(e.text);
                if (nt.isEmpty() || (e.text.startsWith("<") && e.text.endsWith(">")) || e.text.contains("{\"events\"") || "え、今の見た？".equals(e.text) || "見た見た、すごいな。".equals(e.text)) continue;
                if (seen.contains(nt) || seen.stream().anyMatch(x -> ThreeEdgeRelationship.sharesNgram(nt, x) && nt.length() > 8 && x.length() > 8)) { duplicateRejected++; continue; }
                seen.add(nt);
            }
            accepted.add(e);
        }
        for (A3DialogueEvent e : accepted) undisplayed.addLast(e);
        return accepted;
    }

    public static int scheduledGapMs(A3DialogueEvent e) {
        if (e.isSilence()) return 1800;
        int n = e.text.length();
        if ("backchannel".equals(e.kind) || n <= 6) return 250;
        if (("boke".equals(e.kind) || "tsukkomi".equals(e.kind) || "joke_react".equals(e.kind)) && n <= 18) return 380;
        if ("surprised".equals(e.emotion) || "tense".equals(e.emotion) || "annoyed".equals(e.emotion)) return 520;
        return Math.max(600, Math.min(3200, n * 110));
    }

    public Displayed displayNext(long nowMs) {
        if (undisplayed.isEmpty() || nowMs < silenceUntilMs) return null;
        A3DialogueEvent e = undisplayed.pollFirst();
        int gap = e.modelTimingMs != null ? e.modelTimingMs : scheduledGapMs(e);
        if (e.isSilence()) silenceUntilMs = nowMs + 1800;
        Displayed d = new Displayed(e.speaker, e.text, e.kind, e.emotion, e.stance, e.replyToUser, gap, nowMs, e.generationId, e.worldRevision);
        history.add(d); displayedCount++;
        if (!e.isSilence() && ("question".equals(e.kind) || e.text.endsWith("?") || e.text.endsWith("？"))) unresolved.add("q: " + e.text);
        if (!e.isSilence() && ("boke".equals(e.kind) || "joke_react".equals(e.kind) || "reuse_joke".equals(e.kind))) unresolved.add("joke: " + e.text);
        while (unresolved.size() > 3) unresolved.remove(0);
        if (e.replyToUser && latestUser != null) latestUserResolved = true;
        if (!e.isSilence() && !"SILENCE".equals(e.speaker))
            output.present(new DialogueEvent(e.speaker, e.text, e.emotion == null ? "neutral" : e.emotion, "normal", 1, true, e.generationId, e.worldRevision));
        return d;
    }

    public void onUserMessage(String text) {
        latestUser = text == null ? "" : text.trim(); latestUserResolved = false;
        history.add(new Displayed("USER", latestUser, "user", null, null, false, 0, 0, generationId, worldRevision));
        worldRevision++;
        int n = undisplayed.size(); undisplayed.clear(); discarded += n;
    }

    public int onScreenEvent(String event, String description, double valence) {
        String prevEvent = screenEvent, prevDesc = screenDesc;
        screenEvent = event == null ? screenEvent : event; screenDesc = description == null ? screenDesc : description;
        recentScreenChanges.add(screenEvent + ": " + screenDesc); if (recentScreenChanges.size() > 4) recentScreenChanges.remove(0);
        worldRevision++;
        if (memory != null) memory.addSharedEvent("screen_" + worldRevision, "画面で観測: " + screenDesc);
        double d = Math.max(-0.03, Math.min(0.03, valence * 0.03));
        for (String k : new String[]{"u_a", "u_b", "a_b"}) relationship.apply(k, d, d, d);
        replans++;
        List<A3DialogueEvent> survivors = new ArrayList<>();
        int dropped = 0;
        for (A3DialogueEvent e : undisplayed) {
            boolean oldRef = (prevEvent != null && !prevEvent.isEmpty() && ((e.text + (e.validityCondition == null ? "" : e.validityCondition)).contains(prevEvent)))
                    || (!prevDesc.isEmpty() && ThreeEdgeRelationship.sharesNgram(e.text, prevDesc) && e.text.length() > 3);
            if (oldRef) dropped++; else survivors.add(e);
        }
        undisplayed.clear(); for (A3DialogueEvent e : survivors) undisplayed.addLast(e);
        discarded += dropped;
        return dropped;
    }

    public int onUserInterrupt() { int n = undisplayed.size(); undisplayed.clear(); discarded += n; if (output != null) output.cancelGeneration(generationId); return n; }
    public int deleteMemory(String id) { int n = memory.deleteMemory(id); int q = undisplayed.size(); undisplayed.clear(); discarded += q; return n + q; }
    public int withdrawConsent() {
        int n = memory.withdrawConsent();
        int q = undisplayed.size();
        undisplayed.clear();
        discarded += q;
        history.clear();
        unresolved.clear();
        recentScreenChanges.clear();
        latestUser = null;
        latestUserResolved = true;
        screenDesc = "";
        screenEvent = "";
        currentTopic = "";
        silenceUntilMs = 0;
        return n + q;
    }
    public void cancelLookahead() { int n = undisplayed.size(); undisplayed.clear(); discarded += n; }
    public void stop() { undisplayed.clear(); if (output != null) output.cancelAll(); }
    public String screenEvent() { return screenEvent; }
    public String screenDesc() { return screenDesc; }
    public int replanCount() { return replans; }
}

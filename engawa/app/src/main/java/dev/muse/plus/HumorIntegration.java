package dev.muse.plus;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Phase 4 product glue for the unified humor stack. Only active when
 * {@link UnifiedFeatureFlags#HUMOR} is explicitly enabled (default OFF).
 *
 * <p>Design constraints:</p>
 * <ul>
 *   <li>No dedicated humor API call: the plan is attached as a short hint inside the existing DeepSeek
 *       prompt/context path, or played as a device-only silent body reaction.</li>
 *   <li>All candidates (rule / memory / external / LLM) still pass the single
 *       {@link UnifiedHumorPolicy} safety gate; persistent rejection, cooldown and repetition state are
 *       applied on top and can only make the decision more conservative.</li>
 *   <li>Deleted memories are excluded before decision and their derived inside-joke records are removed by
 *       {@link MemoryLedger}; deleted/rejected topics are never reused.</li>
 * </ul>
 */
final class HumorIntegration {
    private HumorIntegration() {}

    static HumorState state(Store store) {
        HumorState s = new HumorState(store::narrative);
        s.load();
        return s;
    }

    static UnifiedHumorPolicy.Input buildInput(String activity, String scene, String observation,
                                               String userUtterance, String characterPrediction, boolean userSpeaking,
                                               double distress, double seriousness, double receptivity, double boredom,
                                               double relationship, double interruptionRisk,
                                               List<UnifiedHumorPolicy.MemoryRef> memories,
                                               List<String> deletedMemoryIds, long now) {
        UnifiedHumorPolicy.Input in = new UnifiedHumorPolicy.Input();
        in.nowMs = now;
        in.activity = activity == null ? "" : activity;
        in.scene = scene == null ? "" : scene;
        in.observation = observation == null ? "" : observation;
        in.userUtterance = userUtterance == null ? "" : userUtterance;
        in.characterPrediction = characterPrediction == null ? "" : characterPrediction;
        in.userSpeaking = userSpeaking;
        in.signals.userDistress = clamp01(distress);
        in.signals.seriousness = clamp01(seriousness);
        in.signals.humorReceptivity = clamp01(receptivity);
        in.signals.boredom = clamp01(boredom);
        in.signals.relationship = clamp01(relationship);
        in.signals.interruptionRisk = clamp01(interruptionRisk);
        if (memories != null) in.memories.addAll(memories);
        if (deletedMemoryIds != null) in.deletedMemoryIds.addAll(deletedMemoryIds);
        return in;
    }

    private static double clamp01(double v) { return !Double.isFinite(v) ? 0 : Math.max(0, Math.min(1, v)); }

    static void applyState(UnifiedHumorPolicy.Input in, HumorState st) {
        for (String t : st.rejectedTopics()) if (!in.rejectedTopics.contains(t)) in.rejectedTopics.add(t);
        for (UnifiedHumorPolicy.Feedback f : st.feedbackHistory()) in.feedbackHistory.add(f);
    }

    /** Memory references derived from the unified ledger (only live, cited inside-joke records). */
    static List<UnifiedHumorPolicy.MemoryRef> insideJokeRefs(Store store, long now) {
        List<UnifiedHumorPolicy.MemoryRef> out = new ArrayList<>();
        try {
            for (MemoryLedger.Derived d : store.ledger().derivedAll()) {
                if (!"inside_joke".equals(d.kind)) continue;
                String label = extractJokeLabel(d.text);
                out.add(new UnifiedHumorPolicy.MemoryRef(d.id, d.id, label, d.workKey, true, false,
                        d.sourceIds, List.of(), List.of()));
            }
        } catch (RuntimeException ignored) {}
        return out;
    }

    static String extractJokeLabel(String text) {
        if (text == null) return "";
        int a = text.indexOf('「');
        int b = a >= 0 ? text.indexOf('」', a + 1) : -1;
        if (a >= 0 && b > a + 1) return text.substring(a + 1, b);
        return text.strip().length() <= 16 ? text.strip() : text.strip().substring(0, 16);
    }

    static UnifiedHumorPolicy.Decision decide(Store store, UnifiedHumorPolicy.Input in, long now, boolean commitUse) {
        HumorState st = state(store);
        // Merge persistent state without overwriting caller-supplied scenario data.
        List<UnifiedHumorPolicy.Feedback> extraFb = new ArrayList<>();
        for (String key : rejectedJokeKeys(st)) extraFb.add(new UnifiedHumorPolicy.Feedback(key, "", "reject"));
        in.feedbackHistory.addAll(extraFb);
        for (String t : st.rejectedTopics()) if (!in.rejectedTopics.contains(t)) in.rejectedTopics.add(t);
        for (UnifiedHumorPolicy.Feedback f : st.feedbackHistory()) {
            boolean dup = false;
            for (UnifiedHumorPolicy.Feedback x : in.feedbackHistory)
                if (x.signal.equals(f.signal) && x.jokeId.equals(f.jokeId) && x.topic.equals(f.topic)) { dup = true; break; }
            if (!dup) in.feedbackHistory.add(f);
        }
        UnifiedHumorPolicy.Decision plan = UnifiedHumorPolicy.decide(in, 0, 40);
        if (!UnifiedHumorPolicy.DECISION_JOKE.equals(plan.decision)) return plan;
        String topic = "";
        for (UnifiedHumorPolicy.MemoryRef m : in.memories) if (plan.memoryIds.contains(m.id)) { topic = m.topicKey.isEmpty() ? m.humorLabel : m.topicKey; break; }
        String jokeId = "";
        for (UnifiedHumorPolicy.MemoryRef m : in.memories) if (plan.memoryIds.contains(m.id)) { jokeId = m.jokeId.isEmpty() ? m.id : m.jokeId; break; }
        if (st.isRejected(topic, jokeId)) return downgrade(plan, "humor_state_rejected", "explicit_rejection");
        if (!st.cooldownAllows(topic, jokeId, now)) return downgrade(plan, "humor_state_cooldown_or_saturation", "boredom_saturated");
        if (!st.textAllowed(topic, plan.text, now)) return downgrade(plan, "humor_state_repeat_suppressed", "boredom_saturated");
        if (commitUse) {
            st.noteUsed(topic, plan.text, now);
            if (!plan.memoryIds.isEmpty()) {
                try {
                    String work = "";
                    for (UnifiedHumorPolicy.MemoryRef m : in.memories) if (plan.memoryIds.contains(m.id)) { work = m.topicKey; break; }
                    store.ledger().derive("inside_joke", plan.text, work, plan.memoryIds,
                            plan.memoryIds.stream().map(id -> "#" + id.replace("entry:", "")).toList(),
                            now, 60, false, "L5");
                } catch (RuntimeException ignored) {}
            }
        }
        return plan;
    }

    private static List<String> rejectedJokeKeys(HumorState st) {
        List<String> out = new ArrayList<>();
        for (UnifiedHumorPolicy.Feedback f : st.feedbackHistory())
            if ("reject".equals(f.signal) && f.jokeId != null && !f.jokeId.isBlank()) out.add(f.jokeId);
        return out;
    }

    private static UnifiedHumorPolicy.Decision downgrade(UnifiedHumorPolicy.Decision plan, String reason, String veto) {
        UnifiedHumorPolicy.Decision d = new UnifiedHumorPolicy.Decision();
        d.decision = UnifiedHumorPolicy.DECISION_REFRAIN;
        d.humorType = "none"; d.intensity = 0; d.timing = "none"; d.text = ""; d.memoryIds = List.of();
        d.bodyId = "emotional_silence"; d.reason = reason;
        List<String> v = new ArrayList<>(plan.vetoes); v.add(veto); d.vetoes = List.copyOf(v);
        d.blockedCandidates = plan.blockedCandidates; d.considered = plan.considered;
        return d;
    }

    static boolean recordFeedback(Store store, String jokeId, String topic, String signal, long now) {
        return state(store).feedback(jokeId, topic, signal, now);
    }

    static void rejectTopic(Store store, String jokeId, String topic, List<String> aliases, long now) {
        state(store).reject(jokeId, topic, aliases, now);
    }

    /** Namespace for partially persisted state; persisted inside joke callbacks retain their sources. */
    static int persistInsideJoke(Store store, String workKey, String text, List<String> sourceIds, long now) {
        try {
            MemoryLedger.Derived d = store.ledger().derive("inside_joke", text, workKey, sourceIds,
                    sourceIds.stream().map(id -> "#" + id.replace("entry:", "")).toList(), now, 65, false, "L5");
            return d == null ? 0 : 1;
        } catch (RuntimeException failed) { return 0; }
    }

    /**
     * Short hint appended to an existing DeepSeek prompt/context (no extra API call). Returns empty when the
     * flag is off or when no humor is permitted. The model may only phrase the already-decided plan; any
     * generated text must be rechecked with {@link UnifiedHumorPolicy#recheckGeneratedText}.
     */
    static String contextHint(Store store, String activity, String scene, String observation, String userUtterance,
                              boolean userSpeaking, double distress, double seriousness, long now) {
        if (!UnifiedFeatureFlags.enabled(store, UnifiedFeatureFlags.HUMOR)) return "";
        try {
            List<UnifiedHumorPolicy.MemoryRef> refs = insideJokeRefs(store, now);
            UnifiedHumorPolicy.Input in = buildInput(activity, scene, observation, userUtterance, "", userSpeaking,
                    distress, seriousness, 0.65, 0.0, 0.6, userSpeaking ? 0.8 : 0.0, refs, List.of(), now);
            UnifiedHumorPolicy.Decision plan = decide(store, in, now, false);
            return renderPromptHint(plan);
        } catch (RuntimeException failed) { return ""; }
    }

    static String renderPromptHint(UnifiedHumorPolicy.Decision plan) {
        if (plan == null) return "";
        if ("silent".equals(plan.decision)) {
            return "\n[ユーモア方針] 今回は無言の身体反応のみ（body=" + UnifiedHumorPolicy.productBody(plan.bodyId)
                    + "）。冗談の文章は生成しない。";
        }
        if ("joke".equals(plan.decision)) {
            return "\n[ユーモア方針] 短い日本語の一言（40字以内、説明しすぎない）。型=" + plan.humorType
                    + "、根拠の記憶ID=" + plan.memoryIds + "。入力にない記憶・引用・固有名詞を作らない。"
                    + "拒否・削除済みの話題には触れない。決められた枠に合わなければ無言にする。";
        }
        if ("refrain".equals(plan.decision) || "none".equals(plan.humorType)) {
            return "\n[ユーモア方針] 今回は冗談を控える（必要な時だけ穏やかに共感する）。説明臭い冗談・相手を傷つける表現は禁止。";
        }
        return "";
    }

    /** Device-only silent body reaction for a SILENT/REFRAIN humor decision. No API, no memory write. */
    static boolean deliverSilentBody(EmbodiedBody engine, UnifiedHumorPolicy.Decision d, long atMs, String activity,
                                     int side, boolean userSpeaking, boolean speaking, int thermal, boolean powerSave) {
        if (engine == null || d == null) return false;
        if (!"silent".equals(d.decision) && !"refrain".equals(d.decision)) return false;
        String clip = UnifiedHumorPolicy.productBody(d.bodyId);
        if (!EmbodiedBody.known(clip)) return false;
        String evidence = "humor:" + MemoryLedger.textHash16(d.reason + "|" + clip) + ":" + Math.max(0, atMs / 4000L);
        try {
            engine.event(new EmbodiedBody.Event(atMs, evidence, "flash", activity == null || activity.isBlank() ? "鑑賞" : activity,
                    clip, "silent".equals(d.decision) ? "interest" : "", side, 0, thermal, userSpeaking, speaking,
                    powerSave, false));
            return true;
        } catch (RuntimeException ignored) { return false; }
    }

    /** JSON summary without raw user/memory text (diagnostics only). */
    static String summaryJson(UnifiedHumorPolicy.Decision d) {
        if (d == null) return "{\"decision\":\"none\"}";
        return "{\"decision\":\"" + d.decision + "\",\"type\":\"" + d.humorType + "\",\"intensity\":" + d.intensity
                + ",\"timing\":\"" + d.timing + "\",\"memoryIds\":" + d.memoryIds.size()
                + ",\"vetoes\":" + d.vetoes.size() + ",\"reason\":\"" + d.reason.replace("\"", "") + "\"}";
    }
}

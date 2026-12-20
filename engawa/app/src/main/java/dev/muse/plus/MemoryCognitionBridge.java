package dev.muse.plus;

import dev.engawa.policy.SpontaneousSpeechGate;
import java.util.ArrayList;
import java.util.List;

/**
 * Phase 18 bridge from canonical shared-experience memory (schema v6) into the existing Phase 16
 * reflection and humor pipelines. It retrieves only a small relevant set, never dumps all long-term
 * memory into a prompt and never calls a paid API.
 *
 * <ul>
 *   <li>{@link #reflect}: builds a grounded {@link ReflectionIntegration.Input} whose evidence/source ids
 *       are the actually retrieved entry ids, so every stored reflection cites live memories and deletion
 *       removes it through the v6 derived/tombstone closure.</li>
 *   <li>{@link #tryHumor}: converts retrieved experiences into grounded humor candidates, reuses
 *       {@link UnifiedHumorPolicy} / {@link HumorIntegration} (rejections, cooldown, inside-joke state) and
 *       optionally gates output through {@link SpontaneousEmbodiedRouter} so user speaking/tense/busy scenes
 *       never produce an interruption.</li>
 * </ul>
 */
final class MemoryCognitionBridge {
    private MemoryCognitionBridge() {}

    // ------------------------------------------------------------------ reflection

    static final class ReflectionRequest {
        final String query, workTitle, claim;
        String kind = StructuredReflectionLedger.INFERENCE;
        String targetKey = "";
        String correctionOf = "";
        double confidence = -1.0;
        double prior = 0.5;
        boolean observed, confirmed, markSpoken;
        boolean speaking, answering, bubbleVisible, userSpeaking, mediaDialogue, tense, conservePower;
        final List<String> questions = new ArrayList<>();
        final List<String> comparisons = new ArrayList<>();
        final List<String> alternatives = new ArrayList<>();

        ReflectionRequest(String query, String workTitle, String claim) {
            this.query = query == null ? "" : query;
            this.workTitle = workTitle == null ? "" : workTitle;
            this.claim = claim == null ? "" : claim.strip();
        }

        ReflectionRequest kind(String v) { if (v != null && !v.isBlank()) kind = v.strip().toLowerCase(java.util.Locale.ROOT); return this; }
        ReflectionRequest target(String v) { targetKey = v == null ? "" : v.strip(); return this; }
        ReflectionRequest correctionOf(String v) { correctionOf = v == null ? "" : v.strip(); return this; }
        ReflectionRequest confidence(double v) { confidence = v; return this; }
        ReflectionRequest prior(double v) { prior = v; return this; }
        ReflectionRequest observed(boolean v) { observed = v; return this; }
        ReflectionRequest confirmed(boolean v) { confirmed = v; return this; }
        ReflectionRequest markSpoken(boolean v) { markSpoken = v; return this; }
        ReflectionRequest question(String q) { if (q != null && !q.isBlank()) questions.add(q.strip()); return this; }
        ReflectionRequest comparison(String c) { if (c != null && !c.isBlank()) comparisons.add(c.strip()); return this; }
        ReflectionRequest alternative(String a) { if (a != null && !a.isBlank()) alternatives.add(a.strip()); return this; }
        ReflectionRequest timing(boolean speaking, boolean answering, boolean bubbleVisible, boolean userSpeaking,
                                 boolean mediaDialogue, boolean tense, boolean conservePower) {
            this.speaking = speaking; this.answering = answering; this.bubbleVisible = bubbleVisible;
            this.userSpeaking = userSpeaking; this.mediaDialogue = mediaDialogue; this.tense = tense;
            this.conservePower = conservePower; return this;
        }
    }

    /**
     * Returns null when no relevant live shared experience supports the reflection (abstention instead of
     * fabrication). Otherwise returns the outcome from {@link ReflectionIntegration#reflect} with source ids
     * and evidence for entries actually retrieved.
     */
    static ReflectionIntegration.Outcome reflect(Store store, ReflectionRequest req, TruthMaintenanceLayer truth,
                                                 NarrativeUnderstanding narrative, WorldModelSession world,
                                                 OccAppraisal occ, AdaptiveProfile profile, ReflectionTiming timing) {
        if (store == null || req == null) return null;
        if (store.hasPendingDeletions()) return null;
        long now = System.currentTimeMillis();
        List<SharedExperienceMemory.Recalled> recalled = SharedExperienceMemory.recall(store, req.query,
                req.workTitle, now, 3);
        if (recalled.isEmpty()) return null;
        List<String> sourceIds = new ArrayList<>();
        List<String> evidence = new ArrayList<>();
        for (SharedExperienceMemory.Recalled r : recalled) {
            String sid = r.memory().entrySourceId();
            if (!sourceIds.contains(sid)) sourceIds.add(sid);
            if (!evidence.contains(sid)) evidence.add(sid);
        }
        if (!req.correctionOf.isEmpty() && !sourceIds.contains(req.correctionOf)) {
            // cited correction source must still be live; if not, fail closed
            if (UnifiedMemoryLedger.isSourceDeleted(store.narrative(), req.correctionOf)) return null;
            sourceIds.add(req.correctionOf);
        }
        SharedExperienceMemory.Recalled top = recalled.get(0);
        String claim = req.claim;
        String kind = req.kind;
        if (claim.isBlank()) {
            claim = "以前の共有体験「" + clip(top.memory().body(), 48) + "」に関係がありそう";
            kind = StructuredReflectionLedger.HYPOTHESIS;
        }
        NarrativeMemory.Persistence p = store.narrative();
        WorldModelSession worldModel = world;
        if (worldModel == null) {
            try { worldModel = new WorldModelSession(p, store::clearEpoch, store.clearEpoch()); } catch (RuntimeException ignored) {}
        }
        ReflectionIntegration.Input in = new ReflectionIntegration.Input(now, claim)
                .kind(kind).work(req.workTitle).target(req.targetKey.isBlank() ? MemoryKeys.workKey(req.workTitle) : req.targetKey)
                .prior(req.prior).confidence(req.confidence >= 0 ? req.confidence : top.memory().confidence() / 100.0)
                .observed(req.observed).confirmed(req.confirmed).markSpoken(req.markSpoken);
        for (String s : evidence) in.forEvidence(s);
        if (!req.correctionOf.isEmpty()) in.correctionOf(req.correctionOf);
        for (String s : sourceIds) in.sources(s);
        for (String q : req.questions) in.question(q);
        for (String c : req.comparisons) in.comparison(c);
        for (String a : req.alternatives) in.alternative(a);
        in.timing(req.speaking, req.answering, req.bubbleVisible, req.userSpeaking, req.mediaDialogue,
                req.tense, req.conservePower);
        OccAppraisal appraisal = occ == null ? new OccAppraisal() : occ;
        AdaptiveProfile adapt = profile == null ? store.adaptation() : profile;
        ReflectionTiming gate = timing == null ? new ReflectionTiming() : timing;
        return ReflectionIntegration.reflect(p, in, truth, narrative, worldModel, appraisal, adapt, gate);
    }

    // ------------------------------------------------------------------ humor

    static final class HumorRequest {
        final String query, workTitle;
        String activity = "";
        boolean userSpeaking, tense, speaking, answering, bubbleVisible, commitUse;
        float distress = 0.1f, seriousness = 0.1f, receptivity = 0.6f, boredom = 0.1f;
        float interruptionRisk = 0.0f, necessity = -1.0f;
        SpontaneousSpeechGate.Features gateFeatures;

        HumorRequest(String query, String workTitle) {
            this.query = query == null ? "" : query;
            this.workTitle = workTitle == null ? "" : workTitle;
        }

        HumorRequest activity(String v) { activity = v == null ? "" : v; return this; }
        HumorRequest flags(boolean userSpeaking, boolean tense) { this.userSpeaking = userSpeaking; this.tense = tense; return this; }
        HumorRequest signals(float distress, float seriousness, float receptivity, float boredom, float interruptionRisk) {
            this.distress = distress; this.seriousness = seriousness; this.receptivity = receptivity;
            this.boredom = boredom; this.interruptionRisk = interruptionRisk; return this;
        }
        HumorRequest necessity(float v) { necessity = v; return this; }
        HumorRequest commitUse(boolean v) { commitUse = v; return this; }
        HumorRequest route(SpontaneousSpeechGate.Features features, boolean speaking, boolean answering, boolean bubbleVisible) {
            gateFeatures = features; this.speaking = speaking; this.answering = answering;
            this.bubbleVisible = bubbleVisible; return this;
        }
    }

    record HumorOutcome(UnifiedHumorPolicy.Result result, SharedExperienceMemory.Recalled memory,
                        String citation, String routeContract, String reason, boolean recordedUse) {
        boolean speaks() { return result != null && result.speaks() && "SPEAK".equals(routeContract); }
        boolean joke() { return result != null && result.isJoke(); }
    }

    /**
     * Builds a humor decision grounded in the top relevant shared experience. Route gating runs before
     * humor when gate features are supplied; no interruption occurs while user speaking/tense/busy.
     */
    static HumorOutcome tryHumor(Store store, HumorRequest req, SpontaneousEmbodiedRouter router) {
        if (store == null || req == null) return new HumorOutcome(null, null, "", "IGNORE", "no_request", false);
        long now = System.currentTimeMillis();
        String routeContract = "NOT_EVALUATED";
        String routeReason = "";
        if (req.gateFeatures != null && router != null) {
            SpontaneousEmbodiedRouter.Input routeInput = SpontaneousEmbodiedRouter.Input
                    .of(now, req.gateFeatures, null, req.activity)
                    .busy(req.speaking, req.answering, req.bubbleVisible);
            SpontaneousEmbodiedRouter.Output routed = router.route(routeInput, SpontaneousEmbodiedRouter.Mode.UNIFIED);
            routeContract = routed.contract().name();
            routeReason = routed.reason();
            if (routed.contract() != SpontaneousEmbodiedRouter.Contract.SPEAK) {
                return new HumorOutcome(null, null, "", routeContract, routeReason, false);
            }
        }
        if (store.hasPendingDeletions()) return new HumorOutcome(null, null, "", "IGNORE", "deletion_pending", false);
        List<SharedExperienceMemory.Recalled> recalled = SharedExperienceMemory.recall(store, req.query,
                req.workTitle, now, 3);
        if (recalled.isEmpty()) return new HumorOutcome(null, null, "", routeContract, "no_relevant_memory", false);
        SharedExperienceMemory.Recalled top = recalled.get(0);
        String topicKey = MemoryKeys.workKey(req.workTitle);
        if (topicKey.isEmpty()) topicKey = top.memory().workKey();
        List<UnifiedHumorPolicy.MemoryRef> refs = new ArrayList<>();
        String topLabel = "";
        for (SharedExperienceMemory.Recalled r : recalled) {
            SharedExperienceMemory.Stored s = r.memory();
            String id = s.entrySourceId();
            String jokeId = "shared:" + s.eventKey();
            String label = s.kind() == SharedExperienceMemory.Kind.SHARED_JOKE ? jokeLabel(s.body()) : "";
            if (s == top.memory()) topLabel = label;
            refs.add(new UnifiedHumorPolicy.MemoryRef(id, jokeId, label,
                    s.kind() == SharedExperienceMemory.Kind.SHARED_JOKE ? topicKey : topicKey,
                    true, false, List.of(), List.of(), List.of(), s.body()));
        }
        List<UnifiedHumorPolicy.Candidate> candidates = new ArrayList<>();
        for (SharedExperienceMemory.Recalled r : recalled) {
            SharedExperienceMemory.Stored s = r.memory();
            String text = null;
            if (s.kind() == SharedExperienceMemory.Kind.GAME_FAILURE || s.kind() == SharedExperienceMemory.Kind.GAME_SUCCESS
                    || s.kind() == SharedExperienceMemory.Kind.GAME_COMEBACK) {
                String core = clip(s.body(), 36);
                if (s.kind() == SharedExperienceMemory.Kind.GAME_FAILURE) text = core + "。次はきっと巻き返せるよ。";
                else if (s.kind() == SharedExperienceMemory.Kind.GAME_COMEBACK) text = core + "。見事な逆転だったね！";
                else text = core + "。いい場面だったね！";
            }
            if (text != null) {
                candidates.add(new UnifiedHumorPolicy.Candidate(text, "tsukkomi", "rule",
                        List.of(s.entrySourceId()), List.of(topicKey), "shared:" + s.eventKey(), 1,
                        "after_user_finishes", true));
            }
        }
        float necessity = req.necessity >= 0 ? req.necessity
                : (top.memory().kind() == SharedExperienceMemory.Kind.GAME_FAILURE
                || top.memory().kind() == SharedExperienceMemory.Kind.GAME_COMEBACK
                || top.memory().kind() == SharedExperienceMemory.Kind.SHARED_JOKE ? 0.7f : 0.4f);
        boolean speakingNow = req.userSpeaking || (req.gateFeatures != null && req.gateFeatures.userSpeaking() > 0.5f);
        boolean tenseNow = req.tense || (req.gateFeatures != null && req.gateFeatures.tenseScene() > 0.55f);
        UnifiedHumorPolicy.Input in = new UnifiedHumorPolicy.Input(now)
                .activity(req.activity).scene(req.query + " " + clip(top.memory().body(), 100))
                .observation(clip(top.memory().body(), 120)).userUtterance(req.query)
                .userSpeaking(speakingNow)
                .signals(new UnifiedHumorPolicy.Signals()
                        .distress(req.distress).seriousness(req.seriousness)
                        .receptivity(req.receptivity).boredom(req.boredom)
                        .interruptionRisk(req.interruptionRisk)
                        .tense(tenseNow ? 0.9f : 0.1f)
                        .necessity(necessity))
                .memories(refs).externalCandidates(candidates);
        UnifiedHumorPolicy.Result result = HumorIntegration.decide(store, in);
        SharedExperienceMemory.Recalled cited = null;
        String citation = "";
        if (result.isJoke()) {
            for (UnifiedHumorPolicy.MemoryRef m : refs) {
                if (result.memoryIds().contains(m.id)) {
                    for (SharedExperienceMemory.Recalled r : recalled) if (r.memory().entrySourceId().equals(m.id)) cited = r;
                    break;
                }
            }
            if (cited != null) citation = cited.citation();
        }
        boolean routeWasGated = req.gateFeatures != null && router != null;
        if (result.isJoke() && routeWasGated && !"SPEAK".equals(routeContract)) {
            return new HumorOutcome(result, cited, citation, routeContract, routeReason, false);
        }
        if (result.isJoke() && !routeWasGated) {
            // Direct policy call without gate features still honest: report logical speak contract only.
            routeContract = "SPEAK";
        }
        boolean recorded = false;
        if (req.commitUse && result.isJoke()) {
            try {
                HumorIntegration.recordUse(store, in, result, topLabel, topicKey,
                        cited == null ? "" : cited.memory().entrySourceId(), req.workTitle);
                recorded = true;
            } catch (RuntimeException ignored) {}
        }
        return new HumorOutcome(result, cited, citation, routeContract, result.reason(), recorded);
    }

    static HumorOutcome tryHumor(Store store, HumorRequest req) {
        return tryHumor(store, req, new SpontaneousEmbodiedRouter());
    }

    /** Runtime humor input builder for AutonomyHost (canonical SharedExperienceMemory + HumorIntegration). */
    record RuntimeHumor(UnifiedHumorPolicy.Input input, UnifiedHumorPolicy.Result result,
                        String topLabel, String topTopic, String topSourceId, String jokeId) {
        boolean joke() { return result != null && result.isJoke(); }
    }

    static RuntimeHumor runtimeHumor(Store store, String query, String workTitle, String activity,
                                     String observation, boolean userSpeaking, float distress, float seriousness,
                                     float tense, float receptivity, long now) {
        if (store == null || store.hasPendingDeletions()) return null;
        String q = query == null ? "" : query;
        String work = workTitle == null ? "" : workTitle;
        List<SharedExperienceMemory.Recalled> recalled = SharedExperienceMemory.recall(store, q, work, now, 3);
        if (recalled.isEmpty()) return null;
        SharedExperienceMemory.Recalled top = recalled.get(0);
        String topicKey = MemoryKeys.workKey(work);
        if (topicKey.isEmpty()) topicKey = top.memory().workKey();
        List<UnifiedHumorPolicy.MemoryRef> refs = new ArrayList<>();
        String topLabel = "";
        for (SharedExperienceMemory.Recalled r : recalled) {
            SharedExperienceMemory.Stored s = r.memory();
            String id = s.entrySourceId();
            String jokeId = "shared:" + s.eventKey();
            String label = s.kind() == SharedExperienceMemory.Kind.SHARED_JOKE ? jokeLabel(s.body()) : "";
            if (s == top.memory()) topLabel = label;
            refs.add(new UnifiedHumorPolicy.MemoryRef(id, jokeId, label, topicKey, true, false,
                    List.of(), List.of(), List.of(), s.body()));
        }
        List<UnifiedHumorPolicy.Candidate> candidates = new ArrayList<>();
        for (SharedExperienceMemory.Recalled r : recalled) {
            SharedExperienceMemory.Stored s = r.memory();
            String text = null;
            if (s.kind() == SharedExperienceMemory.Kind.GAME_FAILURE || s.kind() == SharedExperienceMemory.Kind.GAME_SUCCESS
                    || s.kind() == SharedExperienceMemory.Kind.GAME_COMEBACK) {
                String core = clip(s.body(), 36);
                if (s.kind() == SharedExperienceMemory.Kind.GAME_FAILURE) text = core + "。次はきっと巻き返せるよ。";
                else if (s.kind() == SharedExperienceMemory.Kind.GAME_COMEBACK) text = core + "。見事な逆転だったね！";
                else text = core + "。いい場面だったね！";
            }
            if (text != null) {
                candidates.add(new UnifiedHumorPolicy.Candidate(text, "tsukkomi", "rule",
                        List.of(s.entrySourceId()), List.of(topicKey), "shared:" + s.eventKey(), 1,
                        "after_user_finishes", true));
            }
        }
        boolean gameTop = top.memory().kind() == SharedExperienceMemory.Kind.GAME_FAILURE
                || top.memory().kind() == SharedExperienceMemory.Kind.GAME_COMEBACK
                || top.memory().kind() == SharedExperienceMemory.Kind.SHARED_JOKE;
        UnifiedHumorPolicy.Input in = new UnifiedHumorPolicy.Input(now)
                .activity(activity == null ? "" : activity)
                .scene(work + " " + clip(observation == null ? "" : observation, 100))
                .observation(clip(observation == null ? "" : observation, 120))
                .userUtterance(q)
                .userSpeaking(userSpeaking)
                .signals(new UnifiedHumorPolicy.Signals().distress(distress).seriousness(seriousness)
                        .receptivity(receptivity).boredom(0.1f).interruptionRisk(0f)
                        .tense(tense).necessity(gameTop ? 0.7f : 0.4f))
                .memories(refs).externalCandidates(candidates);
        UnifiedHumorPolicy.Result result = null;
        try { result = HumorIntegration.decide(store, in); } catch (RuntimeException ignored) {}
        String jokeId = "";
        if (result != null) {
            for (UnifiedHumorPolicy.MemoryRef m : refs) {
                if (!m.id.isEmpty() && result.memoryIds().contains(m.id)) {
                    jokeId = m.jokeId.isEmpty() ? m.id : m.jokeId;
                    break;
                }
            }
            if (jokeId.isEmpty()) {
                jokeId = "rule:" + result.humorType() + ":" + Integer.toHexString(result.text().hashCode());
            }
        }
        return new RuntimeHumor(in, result, topLabel, topicKey, top.memory().entrySourceId(), jokeId);
    }

    private static String jokeLabel(String body) {
        if (body == null) return "";
        String b = body.strip();
        if (b.startsWith("[")) {
            int close = b.indexOf("] ");
            if (close > 0) b = b.substring(close + 2);
        }
        int idx = b.indexOf(": ");
        if (idx <= 0) return "";
        String label = b.substring(0, idx).strip();
        if (label.length() > 40) label = label.substring(0, 40);
        return label;
    }

    private static String clip(String s, int max) {
        if (s == null) return "";
        String t = s.strip().replaceAll("\\s+", " ");
        return t.length() <= max ? t : t.substring(0, Math.max(0, max - 1)) + "…";
    }
}

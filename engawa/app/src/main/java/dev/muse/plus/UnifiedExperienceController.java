package dev.muse.plus;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/**
 * Phase 16 single entry orchestrator proving one activation -> input -> decision -> output -> next step ->
 * user-visible result -> fallback -> deletion-eligibility path across the existing modules.
 *
 * <p>Output contract is always SPEAK | SILENT_EMBODIED | IGNORE. Sub-classification distinguishes normal,
 * reflection, joke, inside_joke, nonverbal and silence. Local policies (humor / reflection) are answered
 * without an extra paid API call; when no local text exists the escalation plan decides whether a single
 * DeepSeek request is allowed. Any error or missing input falls back to IGNORE (silence).</p>
 */
final class UnifiedExperienceController {
    private final UnifiedPerceptionRouter perception;
    private final SpontaneousEmbodiedRouter embodied;

    UnifiedExperienceController() {
        this(new UnifiedPerceptionRouter(), new SpontaneousEmbodiedRouter());
    }

    UnifiedExperienceController(UnifiedPerceptionRouter perception, SpontaneousEmbodiedRouter embodied) {
        this.perception = perception == null ? new UnifiedPerceptionRouter() : perception;
        this.embodied = embodied == null ? new SpontaneousEmbodiedRouter() : embodied;
    }

    static final class StepInput {
        long nowMs;
        UnifiedPerceptionRouter.Input perception;
        SpontaneousEmbodiedRouter.Input embodied;
        SpontaneousEmbodiedRouter.Mode embodiedMode = SpontaneousEmbodiedRouter.Mode.UNIFIED;
        UnifiedHumorPolicy.Input humor;
        UnifiedHumorPolicy.Result humorResult;
        UnifiedEscalationRouter.Input escalation;
        ReflectionIntegration.Outcome reflectionOutcome;
        boolean reflectionFirst;
        boolean perceptionEnabled = true, humorEnabled = true, escalationEnabled = true;
        String workKey = "";

        StepInput(long nowMs) { this.nowMs = nowMs; }
        StepInput perception(UnifiedPerceptionRouter.Input v) { perception = v; return this; }
        StepInput embodied(SpontaneousEmbodiedRouter.Input v) { embodied = v; return this; }
        StepInput embodiedMode(SpontaneousEmbodiedRouter.Mode v) { embodiedMode = v == null ? SpontaneousEmbodiedRouter.Mode.LEGACY : v; return this; }
        StepInput humor(UnifiedHumorPolicy.Input v) { humor = v; return this; }
        /** Optional precomputed result from HumorIntegration.decide (stateful rejections/cooldowns merged). */
        StepInput humorResult(UnifiedHumorPolicy.Result v) { humorResult = v; return this; }
        StepInput escalation(UnifiedEscalationRouter.Input v) { escalation = v; return this; }
        StepInput reflection(ReflectionIntegration.Outcome v) { reflectionOutcome = v; return this; }
        StepInput reflectionFirst(boolean v) { reflectionFirst = v; return this; }
        StepInput flags(boolean perceptionOn, boolean humorOn, boolean escalationOn) {
            perceptionEnabled = perceptionOn; humorEnabled = humorOn; escalationEnabled = escalationOn; return this;
        }
        StepInput workKey(String v) { workKey = v == null ? "" : v; return this; }
    }

    record Decision(long nowMs, SpontaneousEmbodiedRouter.Contract output, String classification,
                    String actionType, String text, String bodyClip, String evidenceKey, boolean apiCall,
                    UnifiedHumorPolicy.Result humor, UnifiedEscalationRouter.Plan escalation,
                    ReflectionIntegration.Outcome reflection, UnifiedPerceptionRouter.Plan perception,
                    String reason, String activationCondition, String fallback, String deletionEligibility,
                    List<String> trace) {
        boolean speaks() { return output == SpontaneousEmbodiedRouter.Contract.SPEAK; }
        boolean embodiedOnly() { return output == SpontaneousEmbodiedRouter.Contract.SILENT_EMBODIED; }
        boolean ignored() { return output == SpontaneousEmbodiedRouter.Contract.IGNORE; }
    }

    Decision step(StepInput in) {
        if (in == null) return fallbackDecision(System.currentTimeMillis(), "null_input", List.of("activation:null_input"));
        List<String> trace = new ArrayList<>();
        trace.add("activation:unifiedExperience=true");
        try {
            UnifiedPerceptionRouter.Plan p = null;
            SocialWebScreenEngine.Observation sw = null;
            if (in.perceptionEnabled && in.perception != null) {
                p = perception.plan(in.perception);
                trace.add("perception:platform=" + p.platform() + ":contract=" + p.contract()
                        + ":lines=" + p.lines().size() + ":dup=" + p.duplicateSuppressed());
                if (p.socialWebActive() && p.socialWeb() != null) {
                    sw = p.socialWeb();
                    trace.add("screen_understanding:category=" + sw.category() + ":attribution="
                            + (sw.attribution().isEmpty() ? "missing" : sw.attributionType())
                            + ":consultation=" + sw.consultation() + ":missing=" + sw.missingFields().size()
                            + ":duplicate=" + sw.duplicateSuppressed());
                }
            } else {
                trace.add("perception:skipped");
            }
            SpontaneousEmbodiedRouter.Output em = in.embodied == null
                    ? new SpontaneousEmbodiedRouter.Output(SpontaneousEmbodiedRouter.Contract.IGNORE,
                    dev.engawa.policy.SpontaneousSpeechGate.Decision.IGNORE, dev.engawa.policy.SpontaneousSpeechGate.Decision.IGNORE,
                    dev.engawa.policy.SpontaneousSpeechGate.Decision.IGNORE, "no_embodied_input", "unknown",
                    dev.engawa.policy.SpontaneousSpeechGate.EmbodiedHint.NONE, "", "", in.nowMs, false, List.of())
                    : embodied.route(in.embodied, in.embodiedMode);
            trace.add("embodied:mode=" + in.embodiedMode + ":contract=" + em.contract() + ":reason=" + em.reason());

            // Repeated identical screen content should not create a second reaction/utterance. For Phase 19 screen
            // understanding (explicit opt-in), a revisit/duplicate suppresses silent body reactions as well.
            if (p != null && p.duplicateSuppressed() && (em.contract() == SpontaneousEmbodiedRouter.Contract.SPEAK
                    || (p.socialWebActive() && em.contract() == SpontaneousEmbodiedRouter.Contract.SILENT_EMBODIED))) {
                trace.add("duplicate_screen_suppressed");
                return new Decision(in.nowMs, SpontaneousEmbodiedRouter.Contract.IGNORE, "silence", "duplicate_suppressed",
                        "", "", "", false, null, null, null, p, "duplicate_screen",
                        "unifiedExperience=true && phase16Perception=true", "legacy path or silence", "none",
                        List.copyOf(trace));
            }

            ReflectionIntegration.Outcome refl = in.reflectionOutcome;
            if (refl != null) trace.add("reflection:eligible=" + refl.speakEligible() + ":blocked=" + refl.timingBlockReason());

            if (em.contract() == SpontaneousEmbodiedRouter.Contract.IGNORE) {
                return new Decision(in.nowMs, SpontaneousEmbodiedRouter.Contract.IGNORE, "silence", "ignore",
                        "", "", "", false, null, null, refl, p, em.reason(),
                        "unifiedExperience=true && phase16EmbodiedRouter=true", "legacy gate / silence",
                        "none_generated", List.copyOf(trace));
            }
            if (em.contract() == SpontaneousEmbodiedRouter.Contract.SILENT_EMBODIED) {
                String clip = em.clip();
                trace.add("output:SILENT_EMBODIED:classification=nonverbal:clip=" + clip);
                return new Decision(in.nowMs, SpontaneousEmbodiedRouter.Contract.SILENT_EMBODIED, "nonverbal",
                        "embodied_" + em.activityKey(), "", clip, em.evidenceKey(), false, null, null, refl, p,
                        em.reason(), "unifiedExperience=true && phase16EmbodiedRouter=true",
                        "legacy EmbodiedBody / idle presence", "none_generated", List.copyOf(trace));
            }

            // SPEAK path: reflection (when opted) or unified humor policy decides local text; if neither yields
            // text the escalation router decides whether one API request is allowed.
            ReflectionIntegration.Outcome chosenReflection = null;
            String classification = "";
            String text = "";
            String actionType = "speak";
            UnifiedHumorPolicy.Result hr = null;
            if (refl != null && refl.speakEligible() && in.reflectionFirst) {
                chosenReflection = refl;
                classification = "reflection";
                text = refl.promptLine() == null ? "" : refl.promptLine();
                actionType = "reflection";
                trace.add("reflection_selected:classification=reflection");
            } else if (in.humorEnabled && (in.humorResult != null || in.humor != null)) {
                hr = in.humorResult != null ? in.humorResult : UnifiedHumorPolicy.decide(in.humor);
                trace.add("humor:decision=" + hr.decision() + ":classification=" + hr.classification()
                        + ":reason=" + hr.reason() + ":vetoes=" + hr.vetoes().size());
                if (hr.speaks() && hr.text() != null && !hr.text().isBlank()) {
                    classification = hr.classification();
                    text = hr.text();
                    actionType = "joke".equals(hr.decision()) ? ("inside_joke".equals(classification) ? "inside_joke" : "joke")
                            : classification;
                } else if ("reflection".equals(hr.classification()) || "normal".equals(hr.classification())) {
                    // A non-humor safe fallback with no text still uses the calibrated text-only API escalation.
                    classification = hr.classification();
                    actionType = "normal";
                } else {
                    // Stop/consent withdrawal/deletion pending are absolute: never convert them into a silent body.
                    if (hr.vetoes().contains("consent_or_stop") || hr.vetoes().contains("deletion_pending")
                            || hr.reason().contains("stopped_or_consent")
                            || hr.reason().contains("deleted_memory_closure")) {
                        trace.add("output:IGNORE:hard_stop_or_deletion:reason=" + hr.reason());
                        return new Decision(in.nowMs, SpontaneousEmbodiedRouter.Contract.IGNORE, "silence",
                                "stopped_or_deleted", "", "", "", false, hr, null, refl, p, hr.reason(),
                                "unifiedExperience=true && phase16Humor=true", "stop/deletion silence",
                                "none_generated", List.copyOf(trace));
                    }
                    // Policy asked for silence/refrain: honor it without any API call.
                    String clip = safeBody(hr.bodyId());
                    if (!clip.isEmpty() && hr.bodyId() != null && !hr.bodyId().isBlank()
                            && !"nod".equals(clip)) {
                        trace.add("output:SILENT_EMBODIED:classification=nonverbal:clip=" + clip);
                        return new Decision(in.nowMs, SpontaneousEmbodiedRouter.Contract.SILENT_EMBODIED, "nonverbal",
                                "humor_body_" + hr.decision(), "", clip, "", false, hr, null, refl, p,
                                hr.reason(), "unifiedExperience=true && phase16Humor=true",
                                "silence / legacy gate", "none_generated", List.copyOf(trace));
                    }
                    trace.add("output:IGNORE:classification=silence:reason=" + hr.reason());
                    return new Decision(in.nowMs, SpontaneousEmbodiedRouter.Contract.IGNORE, "silence", "humor_withhold",
                            "", "", "", false, hr, null, refl, p, hr.reason(),
                            "unifiedExperience=true && phase16Humor=true", "silence", "none_generated",
                            List.copyOf(trace));
                }
            } else if (refl != null && refl.speakEligible()) {
                chosenReflection = refl;
                classification = "reflection";
                text = refl.promptLine() == null ? "" : refl.promptLine();
                actionType = "reflection";
                trace.add("reflection_selected:classification=reflection");
            } else if (sw != null && !SocialWebExperienceBridge.localReaction(sw).isBlank()) {
                // Phase 19: deterministic local grounded utterance derived only from observed lines. It is still
                // gated by the existing SpontaneousSpeechGate/EmbodiedBody/CompanionPolicy path above.
                classification = "screen_understanding";
                text = SocialWebExperienceBridge.localReaction(sw);
                actionType = "screen_understanding";
                trace.add("screen_understanding_selected:chars=" + text.length());
            }

            UnifiedEscalationRouter.Plan esc = null;
            if (in.escalationEnabled && in.escalation != null) {
                esc = UnifiedEscalationRouter.plan(in.escalation);
                trace.add("escalation:level=" + esc.level() + ":call=" + esc.shouldCallApi()
                        + ":reason=" + esc.reason());
            }
            // Phase 19 consultation policy can only restrict the existing escalation: device-only or silent
            // screen understanding never triggers a paid API call even when the generic escalation router would.
            boolean swBlocksApi = sw != null && (sw.consultation() == SocialWebScreenEngine.Consult.DEVICE_ONLY
                    || sw.consultation() == SocialWebScreenEngine.Consult.SILENT);
            if (swBlocksApi && esc != null && esc.shouldCallApi()) {
                trace.add("escalation_blocked_by_screen_consultation:" + sw.consultation());
            }
            // Local text (screen understanding / joke / inside joke / reflection / policy normal) needs no API call.
            boolean localText = !text.isBlank();
            boolean apiCall = !localText && esc != null && esc.shouldCallApi() && !swBlocksApi;
            if (!localText && !apiCall) {
                // No local text and API is not allowed -> silent; never invent an utterance.
                trace.add("output:IGNORE:no_local_text_and_no_api");
                SpontaneousEmbodiedRouter.Contract out = hr != null && hr.bodyId() != null && !hr.bodyId().isBlank()
                        && !"nod".equals(hr.bodyId())
                        ? SpontaneousEmbodiedRouter.Contract.SILENT_EMBODIED : SpontaneousEmbodiedRouter.Contract.IGNORE;
                return new Decision(in.nowMs, out, out == SpontaneousEmbodiedRouter.Contract.SILENT_EMBODIED ? "nonverbal" : "silence",
                        "escalation_blocked", "", out == SpontaneousEmbodiedRouter.Contract.SILENT_EMBODIED ? hr.bodyId() : "",
                        "", false, hr, esc, refl, p, esc == null ? "no_escalation_input" : esc.reason(),
                        "unifiedExperience=true", "local-only / silence", "none_generated", List.copyOf(trace));
            }
            if (classification.isEmpty()) classification = "normal";
            if (localText) actionType = "inside_joke".equals(classification) || "joke".equals(classification)
                    || "screen_understanding".equals(classification)
                    ? classification : ("reflection".equals(classification) ? "reflection" : "normal");
            trace.add("output:SPEAK:classification=" + classification + ":apiCall=" + apiCall);
            List<String> sources = new ArrayList<>();
            if (hr != null) sources.addAll(hr.memoryIds());
            if (chosenReflection != null && chosenReflection.record() != null) sources.addAll(chosenReflection.record().sourceIds);
            String deletion = sources.isEmpty() ? "none_generated" : "derived:sources=" + String.join(",", sources);
            String reason = hr != null && hr.speaks() ? hr.reason()
                    : chosenReflection != null ? "reflection_eligible"
                    : esc != null ? esc.reason() : "speak";
            return new Decision(in.nowMs, SpontaneousEmbodiedRouter.Contract.SPEAK, classification, actionType,
                    text, "", "", apiCall, hr, esc, chosenReflection, p, reason,
                    "unifiedExperience=true && phase16EmbodiedRouter=true", "legacy SpontaneousSpeechGate + CompanionPolicy",
                    deletion, List.copyOf(trace));
        } catch (RuntimeException failure) {
            trace.add("exception:" + failure.getClass().getSimpleName());
            return fallbackDecision(in.nowMs, "exception_fail_closed", trace);
        }
    }

    private Decision fallbackDecision(long now, String reason, List<String> trace) {
        List<String> t = new ArrayList<>(trace);
        t.add("fallback:silence");
        return new Decision(now, SpontaneousEmbodiedRouter.Contract.IGNORE, "silence", "fail_closed",
                "", "", "", false, null, null, null, null, reason,
                "fallback_on_error", "legacy path or silence", "none_generated", List.copyOf(t));
    }

    private static String safeBody(String clip) {
        return clip != null && !clip.isBlank() && EmbodiedBody.known(clip) ? clip : "";
    }

    void confirmDisplayed(Decision d) {
        if (d == null || d.output() != SpontaneousEmbodiedRouter.Contract.SILENT_EMBODIED) return;
        // Rebuild minimal output only for the evidence gate; BodyEvidenceGate lives inside embodied router.
        SpontaneousEmbodiedRouter.Output out = new SpontaneousEmbodiedRouter.Output(d.output(),
                dev.engawa.policy.SpontaneousSpeechGate.Decision.SILENT_EMBODIED,
                dev.engawa.policy.SpontaneousSpeechGate.Decision.IGNORE,
                dev.engawa.policy.SpontaneousSpeechGate.Decision.IGNORE, d.reason(), "unknown",
                dev.engawa.policy.SpontaneousSpeechGate.EmbodiedHint.NONE, d.bodyClip(), d.evidenceKey(),
                d.nowMs(), false, List.of());
        embodied.confirmDisplayed(out);
    }

    void reset() {
        perception.reset();
        embodied.reset();
    }

    UnifiedPerceptionRouter perception() { return perception; }
    SpontaneousEmbodiedRouter embodied() { return embodied; }

    static String describe(Decision d) {
        if (d == null) return "{}";
        return String.format(Locale.ROOT,
                "{\"output\":\"%s\",\"classification\":\"%s\",\"action\":\"%s\",\"apiCall\":%s,"
                        + "\"hasText\":%s,\"bodyClip\":\"%s\",\"reason\":\"%s\"}",
                d.output(), d.classification(), d.actionType(), d.apiCall(), d.text() != null && !d.text().isBlank(),
                d.bodyClip(), d.reason());
    }
}

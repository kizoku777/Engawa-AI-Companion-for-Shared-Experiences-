package dev.muse.plus;

import dev.engawa.policy.HybridSpontaneousSpeechPolicy;
import dev.engawa.policy.SpontaneousSpeechGate;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/**
 * Phase 16 unified spontaneous/embodied output router. It composes the existing modules rather than
 * replacing them:
 * <ul>
 *   <li>{@link SpontaneousSpeechGate} / {@link HybridSpontaneousSpeechPolicy} decide whether speaking is allowed,</li>
 *   <li>{@link EmbodiedReactionScheduler} converts SILENT_EMBODIED into one existing clip (cooldowns, rotation),</li>
 *   <li>{@link BodyEvidenceGate} suppresses duplicate evidence,</li>
 *   <li>embodiment delivery stays in {@link SpontaneousEmbodiedBridge} / {@link EmbodiedBody} (53 actions).</li>
 * </ul>
 * Single output contract: {@code SPEAK | SILENT_EMBODIED | IGNORE}. Modes:
 * LEGACY (default; output is the untouched legacy decision), SHADOW (diagnostic comparison counters only,
 * zero side effects and legacy output), UNIFIED (debug opt-in only; unified contract with hard guards).
 */
final class SpontaneousEmbodiedRouter {
    enum Mode { LEGACY, SHADOW, UNIFIED }
    enum Contract { SPEAK, SILENT_EMBODIED, IGNORE }

    static final String PREF_MODE = "phase16EmbodiedRouterMode";

    record Input(long nowMs, SpontaneousSpeechGate.Features features,
                 SpontaneousSpeechGate.Decision legacyDecision, String activity, boolean consent,
                 boolean stopRequested, boolean deletionPending, boolean speaking, boolean answering,
                 boolean bubbleVisible) {
        static Input of(long nowMs, SpontaneousSpeechGate.Features features, CompanionPolicy.Gate legacyGate,
                        String activity) {
            SpontaneousSpeechGate.Decision legacy = legacyGate == null
                    ? SpontaneousSpeechGate.Decision.IGNORE
                    : SpontaneousSpeechIntegration.legacyDecision(legacyGate);
            return new Input(nowMs, features, legacy, activity == null ? "" : activity,
                    true, false, false, false, false, false);
        }

        Input consent(boolean v) { return new Input(nowMs, features, legacyDecision, activity, v, stopRequested,
                deletionPending, speaking, answering, bubbleVisible); }
        Input stop(boolean v) { return new Input(nowMs, features, legacyDecision, activity, consent, v,
                deletionPending, speaking, answering, bubbleVisible); }
        Input deletionPending(boolean v) { return new Input(nowMs, features, legacyDecision, activity, consent,
                stopRequested, v, speaking, answering, bubbleVisible); }
        Input busy(boolean speaking, boolean answering, boolean bubbleVisible) {
            return new Input(nowMs, features, legacyDecision, activity, consent, stopRequested, deletionPending,
                    speaking, answering, bubbleVisible);
        }
    }

    record Output(Contract contract, SpontaneousSpeechGate.Decision decision,
                  SpontaneousSpeechGate.Decision legacyDecision, SpontaneousSpeechGate.Decision shadowDecision,
                  String reason, String activityKey, SpontaneousSpeechGate.EmbodiedHint hint, String clip,
                  String evidenceKey, long nowMs, boolean shadowCompared, List<String> guards) {
        boolean speaks() { return contract == Contract.SPEAK; }
        boolean embodied() { return contract == Contract.SILENT_EMBODIED; }
        boolean ignored() { return contract == Contract.IGNORE; }
    }

    private final EmbodiedReactionScheduler scheduler;
    private final BodyEvidenceGate evidenceGate;
    private long shadowCalls, shadowAgree, shadowAvoidedApi, shadowOverFire, shadowMissedOpportunity,
            shadowInterruptions, shadowTenseSpeaks, shadowDuplicateSuppressed, unifiedCalls;

    SpontaneousEmbodiedRouter() {
        this(new EmbodiedReactionScheduler(), new BodyEvidenceGate());
    }

    SpontaneousEmbodiedRouter(EmbodiedReactionScheduler scheduler, BodyEvidenceGate evidenceGate) {
        this.scheduler = scheduler == null ? new EmbodiedReactionScheduler() : scheduler;
        this.evidenceGate = evidenceGate == null ? new BodyEvidenceGate() : evidenceGate;
    }

    static Mode resolveMode(String raw, boolean debugBuild) {
        if (!debugBuild || raw == null) return Mode.LEGACY;
        String s = raw.strip().toLowerCase(Locale.ROOT);
        if ("shadow".equals(s)) return Mode.SHADOW;
        if ("unified".equals(s)) return Mode.UNIFIED;
        return Mode.LEGACY;
    }

    static Mode mode(Store store) {
        if (store == null || !BuildConfig.DEBUG || !Phase16Flags.enabled(store, Phase16Flags.EMBODIED_ROUTER)) {
            return Mode.LEGACY;
        }
        String raw = null;
        try { raw = store.prefs.getString(PREF_MODE, "legacy"); } catch (RuntimeException ignored) {}
        return resolveMode(raw, BuildConfig.DEBUG);
    }

    static Contract contractOf(SpontaneousSpeechGate.Decision d) {
        if (d == null) return Contract.IGNORE;
        return switch (d) {
            case SPEAK -> Contract.SPEAK;
            case SILENT_EMBODIED -> Contract.SILENT_EMBODIED;
            case IGNORE -> Contract.IGNORE;
        };
    }

    static SpontaneousSpeechGate.Decision decisionOf(Contract c) {
        if (c == null) return SpontaneousSpeechGate.Decision.IGNORE;
        return switch (c) {
            case SPEAK -> SpontaneousSpeechGate.Decision.SPEAK;
            case SILENT_EMBODIED -> SpontaneousSpeechGate.Decision.SILENT_EMBODIED;
            case IGNORE -> SpontaneousSpeechGate.Decision.IGNORE;
        };
    }

    /** Hard guards common to every unified decision. Never lets the hybrid override safety. */
    private static List<String> guards(Input in) {
        List<String> g = new ArrayList<>();
        if (in == null) { g.add("null_input"); return g; }
        if (!in.consent()) g.add("consent_withdrawn");
        if (in.stopRequested()) g.add("stop_requested");
        if (in.deletionPending()) g.add("deletion_pending");
        if (in.speaking() || in.answering() || in.bubbleVisible()) g.add("busy");
        return g;
    }

    private record Candidate(Contract contract, String reason, SpontaneousSpeechGate.EmbodiedHint hint,
                             SpontaneousSpeechGate.Decision shadowDecision, List<String> guards) {}

    /** Pure unified candidate (no scheduler/evidence mutation). */
    private Candidate candidate(Input in) {
        List<String> guards = guards(in);
        SpontaneousSpeechGate.Features f = in.features();
        if (!guards.isEmpty()) {
            String reason = guards.get(0);
            if (guards.contains("consent_withdrawn") || guards.contains("stop_requested")
                    || guards.contains("deletion_pending")) reason = "stopped_or_consent";
            return new Candidate(Contract.IGNORE, reason, SpontaneousSpeechGate.EmbodiedHint.NONE,
                    SpontaneousSpeechGate.Decision.IGNORE, guards);
        }
        if (f == null) {
            return new Candidate(Contract.IGNORE, "null_features", SpontaneousSpeechGate.EmbodiedHint.NONE,
                    SpontaneousSpeechGate.Decision.IGNORE, guards);
        }
        if (f.userSpeaking() > 0.5f) guards.add("user_speaking");
        if (f.budgetOk() < 0.15f) guards.add("budget_or_quiet");
        if (f.tenseScene() > 0.55f) guards.add("tense_scene");
        if (f.evidenceDuplicate() > 0.5f) {
            guards.add("duplicate_evidence");
            return new Candidate(Contract.IGNORE, "guard_duplicate_evidence", SpontaneousSpeechGate.EmbodiedHint.NONE,
                    SpontaneousSpeechGate.Decision.IGNORE, guards);
        }
        HybridSpontaneousSpeechPolicy.Result h = HybridSpontaneousSpeechPolicy.infer(f);
        SpontaneousSpeechGate.Decision d = h.decision();
        String reason = h.rule();
        // Hard interruption guard: never speak while the user is speaking, whatever the base model said.
        if (f.userSpeaking() > 0.5f && d == SpontaneousSpeechGate.Decision.SPEAK) {
            guards.add("user_speaking");
            d = f.embodiedReady() > 0.5f ? SpontaneousSpeechGate.Decision.SILENT_EMBODIED
                    : SpontaneousSpeechGate.Decision.IGNORE;
            reason = "guard_user_speaking";
        }
        // Budget/quiet guard.
        if (f.budgetOk() < 0.15f && d == SpontaneousSpeechGate.Decision.SPEAK) {
            guards.add("budget_or_quiet");
            d = f.embodiedReady() > 0.5f ? SpontaneousSpeechGate.Decision.SILENT_EMBODIED
                    : SpontaneousSpeechGate.Decision.IGNORE;
            reason = "guard_budget_or_quiet";
        }
        // Tense scenes: only explicit narrative payoff/prediction/correction may speak, and even then never
        // above the hybrid's own 0.45 narrative tension gate.
        boolean narrative = f.foreshadowPayoff() > 0.5f || f.predictionEvent() > 0.5f || f.truthCorrection() > 0.5f;
        if (f.tenseScene() > 0.55f && d == SpontaneousSpeechGate.Decision.SPEAK && !narrative) {
            guards.add("tense_scene");
            d = f.embodiedReady() > 0.5f ? SpontaneousSpeechGate.Decision.SILENT_EMBODIED
                    : SpontaneousSpeechGate.Decision.IGNORE;
            reason = "guard_tense_scene";
        }
        // SPEAK never comes from a guarded signal.
        if (f.userSpeaking() > 0.5f || f.budgetOk() < 0.15f || f.evidenceDuplicate() > 0.5f) {
            if (d == SpontaneousSpeechGate.Decision.SPEAK) {
                d = SpontaneousSpeechGate.Decision.IGNORE;
                reason = "guard_speak_blocked";
            }
        }
        SpontaneousSpeechGate.EmbodiedHint hint = d == SpontaneousSpeechGate.Decision.SILENT_EMBODIED
                ? HybridSpontaneousSpeechPolicy.selectHint(f) : SpontaneousSpeechGate.EmbodiedHint.NONE;
        return new Candidate(contractOf(d), reason, hint, h.baseDecision(), guards);
    }

    /**
     * Main entry. LEGACY returns the untouched legacy decision. SHADOW compares and returns legacy with no
     * side effects. UNIFIED may schedule at most one known Existing Body clip and records an opaque evidence
     * id in {@link BodyEvidenceGate} (caller must call {@link #confirmDisplayed(Output)} after actual display).
     */
    synchronized Output route(Input in, Mode requested) {
        Mode mode = requested == null ? Mode.LEGACY : requested;
        if (in == null) {
            return new Output(Contract.IGNORE, SpontaneousSpeechGate.Decision.IGNORE,
                    SpontaneousSpeechGate.Decision.IGNORE, SpontaneousSpeechGate.Decision.IGNORE,
                    "null_input", "unknown", SpontaneousSpeechGate.EmbodiedHint.NONE, "", "", 0L, false, List.of());
        }
        SpontaneousSpeechGate.Decision legacy = in.legacyDecision() == null
                ? SpontaneousSpeechGate.Decision.IGNORE : in.legacyDecision();
        String actKey = EmbodiedReactionScheduler.activityKey(in.activity());
        if (mode == Mode.LEGACY) {
            return new Output(contractOf(legacy), legacy, legacy, legacy, "legacy_mode", actKey,
                    legacy == SpontaneousSpeechGate.Decision.SILENT_EMBODIED
                            ? SpontaneousSpeechGate.EmbodiedHint.COOLDOWN_PRESENCE
                            : SpontaneousSpeechGate.EmbodiedHint.NONE,
                    "", "", in.nowMs(), false, List.of());
        }
        Candidate c = candidate(in);
        if (mode == Mode.SHADOW) {
            SpontaneousSpeechGate.Decision shadow = decisionOf(c.contract());
            shadowCalls++;
            if (shadow == legacy) shadowAgree++;
            if (legacy == SpontaneousSpeechGate.Decision.SPEAK && shadow != SpontaneousSpeechGate.Decision.SPEAK) {
                shadowAvoidedApi++;
                shadowOverFire++;
            }
            if (legacy != SpontaneousSpeechGate.Decision.SPEAK && shadow == SpontaneousSpeechGate.Decision.SPEAK) {
                shadowMissedOpportunity++;
            }
            if (legacy == SpontaneousSpeechGate.Decision.SPEAK && in.features() != null
                    && in.features().userSpeaking() > 0.5f) shadowInterruptions++;
            if (shadow == SpontaneousSpeechGate.Decision.SPEAK && in.features() != null
                    && in.features().tenseScene() > 0.55f) shadowTenseSpeaks++;
            if (c.guards().contains("duplicate_evidence")) shadowDuplicateSuppressed++;
            return new Output(contractOf(legacy), legacy, legacy, shadow, "shadow:" + c.reason(), actKey,
                    legacy == SpontaneousSpeechGate.Decision.SILENT_EMBODIED
                            ? SpontaneousSpeechGate.EmbodiedHint.COOLDOWN_PRESENCE
                            : SpontaneousSpeechGate.EmbodiedHint.NONE,
                    "", "", in.nowMs(), true, c.guards());
        }
        // UNIFIED (caller only selects this in debug builds via Phase16Flags.EMBODIED_ROUTER).
        unifiedCalls++;
        if (c.contract() == Contract.SPEAK) {
            return new Output(Contract.SPEAK, SpontaneousSpeechGate.Decision.SPEAK, legacy,
                    c.shadowDecision(), c.reason(), actKey, SpontaneousSpeechGate.EmbodiedHint.NONE, "", "",
                    in.nowMs(), false, c.guards());
        }
        if (c.contract() == Contract.SILENT_EMBODIED) {
            SpontaneousSpeechGate.EmbodiedHint hint = c.hint() == null
                    ? SpontaneousSpeechGate.EmbodiedHint.NONE : c.hint();
            String evidenceKey = SpontaneousEmbodiedBridge.evidenceId(hint, in.nowMs());
            if (evidenceGate.contains(in.nowMs(), evidenceKey)) {
                return new Output(Contract.IGNORE, SpontaneousSpeechGate.Decision.IGNORE, legacy,
                        c.shadowDecision(), "duplicate_evidence_gate", actKey, hint, "", evidenceKey,
                        in.nowMs(), false, c.guards());
            }
            EmbodiedReactionScheduler.Scheduled scheduled = scheduler.offer(in.features(), in.activity(), in.nowMs());
            if (scheduled == null || scheduled.clip() == null || scheduled.clip().isEmpty()
                    || !EmbodiedBody.known(scheduled.clip())) {
                return new Output(Contract.IGNORE, SpontaneousSpeechGate.Decision.IGNORE, legacy,
                        c.shadowDecision(), "embodied_cooldown_or_unmapped", actKey, hint, "", evidenceKey,
                        in.nowMs(), false, c.guards());
            }
            evidenceGate.markAttempt(in.nowMs(), evidenceKey);
            return new Output(Contract.SILENT_EMBODIED, SpontaneousSpeechGate.Decision.SILENT_EMBODIED, legacy,
                    c.shadowDecision(), c.reason(), actKey, scheduled.hint(), scheduled.clip(), evidenceKey,
                    in.nowMs(), false, c.guards());
        }
        return new Output(Contract.IGNORE, SpontaneousSpeechGate.Decision.IGNORE, legacy, c.shadowDecision(),
                c.reason(), actKey, SpontaneousSpeechGate.EmbodiedHint.NONE, "", "", in.nowMs(), false, c.guards());
    }

    /** Call once after the display actually accepted the SILENT_EMBODIED clip. */
    synchronized void confirmDisplayed(Output out) {
        if (out != null && out.contract() == Contract.SILENT_EMBODIED && out.evidenceKey() != null
                && !out.evidenceKey().isEmpty()) {
            evidenceGate.commit(out.nowMs(), out.evidenceKey());
        }
    }

    synchronized void reset() {
        scheduler.reset();
        evidenceGate.reset();
    }

    synchronized void resetCounters() {
        shadowCalls = shadowAgree = shadowAvoidedApi = shadowOverFire = shadowMissedOpportunity = 0;
        shadowInterruptions = shadowTenseSpeaks = shadowDuplicateSuppressed = unifiedCalls = 0;
    }

    synchronized String summary() {
        return String.format(Locale.ROOT,
                "{\"shadowCalls\":%d,\"shadowAgree\":%d,\"shadowAvoidedApi\":%d,\"shadowOverFire\":%d,"
                        + "\"shadowMissedOpportunity\":%d,\"shadowInterruptions\":%d,\"shadowTenseSpeaks\":%d,"
                        + "\"shadowDuplicateSuppressed\":%d,\"unifiedCalls\":%d}",
                shadowCalls, shadowAgree, shadowAvoidedApi, shadowOverFire, shadowMissedOpportunity,
                shadowInterruptions, shadowTenseSpeaks, shadowDuplicateSuppressed, unifiedCalls);
    }

    synchronized long shadowCalls() { return shadowCalls; }
    synchronized long shadowAgree() { return shadowAgree; }
    synchronized long shadowAvoidedApi() { return shadowAvoidedApi; }
    synchronized long shadowOverFire() { return shadowOverFire; }
    synchronized long shadowMissedOpportunity() { return shadowMissedOpportunity; }
    synchronized long shadowInterruptions() { return shadowInterruptions; }
    synchronized long shadowTenseSpeaks() { return shadowTenseSpeaks; }
    synchronized long shadowDuplicateSuppressed() { return shadowDuplicateSuppressed; }
    synchronized long unifiedCalls() { return unifiedCalls; }
}

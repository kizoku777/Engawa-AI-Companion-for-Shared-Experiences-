package dev.muse.plus;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;

/**
 * Phase 16 structured reflection integration (opt-in via {@link Phase16Flags#REFLECTION} at the Store
 * call sites). It connects the existing Phase 11-13 modules instead of creating parallel ones:
 * <ul>
 *   <li>{@link TruthMaintenanceLayer}: derived claims and counter-evidence / corrections go through the
 *       shared justification layer (evidence ids, retraction).</li>
 *   <li>{@link NarrativeUnderstanding}: open mysteries become explicit related questions.</li>
 *   <li>{@link WorldModelSession}: confirmed facts and predictions are forwarded to the shared event log.</li>
 *   <li>{@link OccAppraisal}: bounded emotion reading (dominant/intensity/valence/arousal, clamped).</li>
 *   <li>{@link AdaptiveProfile}: explicit frequency/detail/focus preferences adjust timing and are recorded as
 *       bounded preference metadata.</li>
 *   <li>{@link ReflectionTiming}: speaking/display is gated by busy/user/media/tense/power/cooldown/rate.</li>
 *   <li>{@link UnifiedMemoryLedger}: every stored reflection cites live source ids and is deleted with them.</li>
 * </ul>
 * Local structured only: this class never calls DeepSeek or any network API.
 */
final class ReflectionIntegration {
    private ReflectionIntegration() {}

    static final class Input {
        long nowMs;
        String kind = "", claim = "", workKey = "", targetKey = "";
        double prior = 0.5, confidence = -1.0;
        boolean observed, userConfirmed;
        final List<String> evidenceFor = new ArrayList<>();
        final List<String> evidenceAgainst = new ArrayList<>();
        final List<String> sourceIds = new ArrayList<>();
        final List<String> comparisons = new ArrayList<>();
        final List<String> questions = new ArrayList<>();
        final List<String> alternatives = new ArrayList<>();
        String prediction = "", correctionOf = "";
        long predictionTargetMs;
        OccAppraisal.Input occInput;
        OccAppraisal.Reading reading;
        boolean speaking, answering, bubbleVisible, userSpeaking, mediaDialogue, tense, conservePower;
        boolean markSpoken;
        double familiarity = -1, sharedTopics = -1, humorReceptivity = -1, closeness = -1, comfortWithSilence = -1;
        double stance = 0;

        Input(long nowMs, String claim) {
            this.nowMs = nowMs;
            this.claim = claim == null ? "" : claim.strip();
        }

        Input kind(String v) { kind = v == null ? "" : v.strip().toLowerCase(Locale.ROOT); return this; }
        Input work(String v) { workKey = v == null ? "" : v.strip(); return this; }
        Input target(String v) { targetKey = v == null ? "" : v.strip(); return this; }
        Input prior(double v) { prior = v; return this; }
        Input confidence(double v) { confidence = v; return this; }
        Input observed(boolean v) { observed = v; return this; }
        Input confirmed(boolean v) { userConfirmed = v; return this; }
        Input forEvidence(String... ids) { for (String id : ids) if (id != null && !id.isBlank()) evidenceFor.add(id.strip()); return this; }
        Input againstEvidence(String... ids) { for (String id : ids) if (id != null && !id.isBlank()) evidenceAgainst.add(id.strip()); return this; }
        Input sources(String... ids) { for (String id : ids) if (id != null && !id.isBlank()) sourceIds.add(UnifiedMemoryLedger.canonicalSource(id)); return this; }
        Input comparison(String c) { if (c != null && !c.isBlank()) comparisons.add(c.strip()); return this; }
        Input question(String q) { if (q != null && !q.isBlank()) questions.add(q.strip()); return this; }
        Input alternative(String a) { if (a != null && !a.isBlank()) alternatives.add(a.strip()); return this; }
        Input prediction(String p, long targetMs) { prediction = p == null ? "" : p.strip(); predictionTargetMs = targetMs; return this; }
        Input correctionOf(String id) { correctionOf = id == null ? "" : id.strip(); return this; }
        Input occ(OccAppraisal.Input v) { occInput = v; return this; }
        Input reading(OccAppraisal.Reading v) { reading = v; return this; }
        Input timing(boolean speaking, boolean answering, boolean bubbleVisible, boolean userSpeaking,
                     boolean mediaDialogue, boolean tense, boolean conservePower) {
            this.speaking = speaking; this.answering = answering; this.bubbleVisible = bubbleVisible;
            this.userSpeaking = userSpeaking; this.mediaDialogue = mediaDialogue; this.tense = tense;
            this.conservePower = conservePower; return this;
        }
        Input markSpoken(boolean v) { markSpoken = v; return this; }
        Input relationship(double familiarity, double sharedTopics, double humorReceptivity, double closeness,
                           double comfortWithSilence) {
            this.familiarity = familiarity; this.sharedTopics = sharedTopics; this.humorReceptivity = humorReceptivity;
            this.closeness = closeness; this.comfortWithSilence = comfortWithSilence; return this;
        }
        Input stance(double v) { stance = v; return this; }
    }

    record Outcome(StructuredReflectionLedger.ReflectionRecord record, boolean speakEligible,
                   String timingBlockReason, UnifiedMemoryLedger.Derived derived, String promptLine) {}

    /** Separates observed fact from inference/hypothesis; only observed+confirmed evidence may be a fact. */
    static String classifyKind(Input in) {
        String requested = in.kind == null ? "" : in.kind;
        if (StructuredReflectionLedger.QUESTION.equals(requested) || StructuredReflectionLedger.COMPARISON.equals(requested)
                || StructuredReflectionLedger.OPINION.equals(requested) || StructuredReflectionLedger.PREDICTION.equals(requested)
                || StructuredReflectionLedger.CORRECTION.equals(requested)) return requested;
        boolean hasFor = !in.evidenceFor.isEmpty(), hasAgainst = !in.evidenceAgainst.isEmpty();
        if (in.observed && in.userConfirmed && hasFor && !hasAgainst) return StructuredReflectionLedger.FACT;
        if (hasFor && !hasAgainst) return StructuredReflectionLedger.INFERENCE;
        return StructuredReflectionLedger.HYPOTHESIS;
    }

    static Outcome reflect(NarrativeMemory.Persistence p, Input in, TruthMaintenanceLayer truth,
                           NarrativeUnderstanding narrative, WorldModelSession world, OccAppraisal occ,
                           AdaptiveProfile profile, ReflectionTiming timing) {
        if (p == null || in == null || in.claim.isBlank() || in.sourceIds.isEmpty()) return null;
        // Never create a derived reflection from deleted/rejected sources or deleted claim text.
        for (String s : in.sourceIds) if (UnifiedMemoryLedger.isSourceDeleted(p, s)) return null;
        if (UnifiedMemoryLedger.isTextDeleted(p, in.claim)) return null;
        long now = in.nowMs > 0 ? in.nowMs : System.currentTimeMillis();

        StructuredReflectionLedger.ReflectionRecord r = new StructuredReflectionLedger.ReflectionRecord();
        r.kind = classifyKind(in);
        r.claim = in.claim;
        r.workKey = in.workKey == null ? "" : in.workKey;
        r.targetKey = (in.targetKey == null || in.targetKey.isBlank()) ? r.workKey : in.targetKey;
        r.prior = clamp01(in.prior);
        r.confidence = in.confidence >= 0 ? clamp01(in.confidence) : computeConfidence(in, r.kind);
        r.evidenceFor.addAll(in.evidenceFor);
        r.evidenceAgainst.addAll(in.evidenceAgainst);
        r.sourceIds.addAll(in.sourceIds);
        r.comparisons.addAll(in.comparisons);
        r.relatedQuestions.addAll(in.questions);
        r.alternatives.addAll(in.alternatives);
        r.prediction = in.prediction;
        r.predictionOutcome = in.prediction.isEmpty() ? "" : "open";
        r.correctionOf = in.correctionOf;
        r.stance = clampSigned(in.stance);
        r.status = statusOf(r);
        r.createdAt = now;
        r.availableAt = now;
        r.id = "refl_" + sha256(r.kind + "|" + r.claim + "|" + r.workKey).substring(0, 16);

        // 1) NarrativeUnderstanding: explicit open questions become part of the reflection, not new facts.
        if (narrative != null) {
            try {
                for (NarrativeUnderstanding.Thread t : narrative.openMysteries(now)) {
                    if (t == null || t.question == null || t.question.isBlank()) continue;
                    String q = t.question.strip();
                    if (r.relatedQuestions.size() >= 5) break;
                    if (!r.relatedQuestions.contains(q)) r.relatedQuestions.add(q);
                }
            } catch (RuntimeException ignored) {}
        }

        // 2) OccAppraisal: bounded emotion reading only; never edits truth or confidence.
        OccAppraisal.Reading reading = in.reading;
        if (reading == null && occ != null) {
            try {
                reading = in.occInput != null ? occ.appraise(in.occInput, now) : occ.peek(now);
            } catch (RuntimeException ignored) {}
        }
        if (reading != null) {
            r.emotionDominant = reading.dominant == null || reading.dominant.isBlank() ? "neutral" : reading.dominant;
            r.emotionIntensity = clamp01(reading.intensity);
            r.emotionValence = clampSigned(reading.valence);
            r.emotionArousal = clamp01(reading.arousal);
        }

        // 3) AdaptiveProfile: explicit user pacing/detail preferences (no synthetic preferences invented).
        PersonalAdaptationPort port = null;
        if (profile != null) {
            try {
                String freq = profile.resolvedValue(AdaptiveProfile.DOMAIN_FREQ);
                if (freq != null) {
                    r.preferenceDomain = AdaptiveProfile.DOMAIN_FREQ;
                    r.preferenceLabel = AdaptiveProfile.labelOf(AdaptiveProfile.DOMAIN_FREQ);
                    r.preferenceValue = AdaptiveProfile.valueLabel(AdaptiveProfile.DOMAIN_FREQ, freq);
                }
                String focus = profile.resolvedValue(AdaptiveProfile.DOMAIN_FOCUS);
                double scale = "quiet".equals(focus) ? 1.5 : "brief".equals(focus) ? 1.25 : 1.0;
                double focusValue = "quiet".equals(focus) ? 0.85 : 0.3;
                port = new PersonalAdaptationPort() {
                    @Override public double timingScale() { return scale; }
                    @Override public boolean allowDuringFocus(String intent, double f) {
                        return !("observation".equals(intent) && focusValue >= 0.72 && scale > 1.4);
                    }
                };
            } catch (RuntimeException ignored) {}
        }
        if (in.familiarity >= 0) r.familiarity = clamp01(in.familiarity);
        if (in.sharedTopics >= 0) r.sharedTopics = clamp01(in.sharedTopics);
        if (in.humorReceptivity >= 0) r.humorReceptivity = clamp01(in.humorReceptivity);
        if (in.closeness >= 0) r.closeness = clamp01(in.closeness);
        if (in.comfortWithSilence >= 0) r.comfortWithSilence = clamp01(in.comfortWithSilence);

        // 4) TruthMaintenanceLayer: shared justification layer using evidence ids; corrections retract old id.
        if (truth != null) {
            try {
                if (!r.correctionOf.isEmpty()) truth.retract(r.correctionOf);
                if (!r.evidenceFor.isEmpty()) {
                    truth.derive(r.id, r.targetKey, r.claim, r.evidenceFor, r.confidence, "reflection", r.workKey);
                }
                if (!r.evidenceAgainst.isEmpty()) {
                    truth.derive(r.id + ".counter", r.targetKey, "¬" + r.claim, r.evidenceAgainst,
                            1.0 - r.confidence, "reflection", r.workKey);
                }
                TruthMaintenanceLayer.State state = truth.truthOf(r.targetKey);
                if (state == null || (state.value == null && TruthMaintenanceLayer.UNRESOLVED.equals(state.status))) {
                    state = truth.holdsAt(r.targetKey, now, now);
                }
                if (state != null) r.truthStatus = (state.contested ? "contested" : state.status) + ":" + fmt(state.confidence);
                if (state != null && state.contested && !StructuredReflectionLedger.FACT.equals(r.kind)) {
                    r.status = "contested";
                    r.confidence = Math.min(r.confidence, 0.49);
                }
            } catch (RuntimeException ignored) {}
        }

        // 5) WorldModelSession: only confirmed facts and explicit predictions are forwarded to the shared log.
        if (world != null) {
            try {
                if (StructuredReflectionLedger.FACT.equals(r.kind) && r.evidenceAgainst.isEmpty()) {
                    var ev = world.recordFact(r.targetKey, r.claim, now, "reflection", r.confidence);
                    if (ev != null && ev.eventId != null) r.worldRecordId = ev.eventId;
                } else if (StructuredReflectionLedger.PREDICTION.equals(r.kind) && !r.prediction.isEmpty()) {
                    long target = in.predictionTargetMs > now ? in.predictionTargetMs : now + 3_600_000L;
                    String id = world.recordPrediction("reflection", r.prediction, r.confidence, target, now, r.workKey);
                    if (id != null) r.worldPredictionId = id;
                }
            } catch (RuntimeException ignored) {}
        }

        // 6) Persist structured record + derived memory entry with citations.
        StructuredReflectionLedger.ReflectionRecord saved = StructuredReflectionLedger.upsert(p, r);
        UnifiedMemoryLedger.Derived derived = UnifiedMemoryLedger.putDerived(p, "reflection", r.claim, r.sourceIds,
                r.workKey, now, importanceFor(r), StructuredReflectionLedger.FACT.equals(r.kind));

        // 7) ReflectionTiming: structured record can exist while speaking/display stays blocked.
        ReflectionTiming gate = timing == null ? new ReflectionTiming() : timing;
        String blocked = "";
        try {
            blocked = gate.blockReason(now, r.targetKey, in.speaking, in.answering, in.bubbleVisible,
                    in.userSpeaking, in.mediaDialogue, in.tense, in.conservePower, port);
        } catch (RuntimeException ignored) {
            blocked = "timing_error";
        }
        boolean eligible = blocked == null || blocked.isEmpty();
        if (eligible && in.markSpoken) gate.spoken(now, r.targetKey);
        String line = line(saved);
        return new Outcome(saved, eligible, blocked == null ? "" : blocked, derived, line);
    }

    private static double computeConfidence(Input in, String kind) {
        double c = clamp01(in.prior) + 0.12 * Math.min(4, in.evidenceFor.size())
                - 0.18 * Math.min(4, in.evidenceAgainst.size());
        if (StructuredReflectionLedger.FACT.equals(kind)) c = Math.max(0.90, c);
        if (!in.evidenceFor.isEmpty() && !in.evidenceAgainst.isEmpty()) c = Math.min(0.49, c);
        if (in.evidenceFor.isEmpty()) c = Math.min(0.35, c);
        return Math.round(clamp01(c) * 10000.0) / 10000.0;
    }

    private static String statusOf(StructuredReflectionLedger.ReflectionRecord r) {
        if (StructuredReflectionLedger.FACT.equals(r.kind)) return "confirmed";
        if (StructuredReflectionLedger.PREDICTION.equals(r.kind)) return "open";
        if (!r.evidenceFor.isEmpty() && !r.evidenceAgainst.isEmpty()) return "contested";
        if (!r.evidenceFor.isEmpty()) return "supported";
        if (!r.evidenceAgainst.isEmpty()) return "doubted";
        return "open";
    }

    private static int importanceFor(StructuredReflectionLedger.ReflectionRecord r) {
        int base = switch (r.kind) {
            case StructuredReflectionLedger.FACT -> 80;
            case StructuredReflectionLedger.INFERENCE -> 60;
            case StructuredReflectionLedger.CORRECTION, StructuredReflectionLedger.PREDICTION -> 70;
            case StructuredReflectionLedger.OPINION -> 45;
            default -> 50;
        };
        return Math.max(0, Math.min(100, base + (int) Math.round(r.confidence * 15)));
    }

    /** Formats one live reflection line with explicit evidence sides and citations. */
    static String line(StructuredReflectionLedger.ReflectionRecord r) {
        if (r == null) return "";
        StringBuilder b = new StringBuilder();
        b.append('[').append(r.kind).append("] ").append(Rules.redact(r.claim))
                .append(" (確信度 ").append(fmt(r.confidence)).append(", ").append(r.status);
        if (!r.truthStatus.isEmpty()) b.append(", 真偽=").append(r.truthStatus);
        b.append(", 支持=").append(r.evidenceFor).append(", 反証=").append(r.evidenceAgainst);
        if (r.emotionIntensity > 0.08 && !"neutral".equals(r.emotionDominant)) {
            b.append(", 感情=").append(r.emotionDominant).append(' ').append(fmt(r.emotionIntensity));
        }
        if (!r.preferenceDomain.isEmpty()) b.append(", 好み=").append(r.preferenceLabel).append(':').append(r.preferenceValue);
        b.append(", 出典=").append(r.sourceIds).append(')');
        return b.toString();
    }

    /**
     * Local structured context for prompts (opt-in): live reflections with citations, plus open questions.
     * Paused/erased profile or deleted sources automatically disappear.
     */
    static String promptContext(NarrativeMemory.Persistence p, long now, int limit) {
        if (p == null) return "";
        List<StructuredReflectionLedger.ReflectionRecord> live = StructuredReflectionLedger.live(p, now);
        if (live.isEmpty()) return "";
        StringBuilder b = new StringBuilder();
        int shown = 0;
        for (int i = live.size() - 1; i >= 0 && shown < Math.max(1, limit); i--) {
            if (b.length() > 0) b.append('\n');
            b.append(line(live.get(i)));
            shown++;
        }
        return b.toString();
    }

    static String summaryJson(NarrativeMemory.Persistence p, long now) {
        return "{\"live\":" + StructuredReflectionLedger.live(p, now).size() + ","
                + StructuredReflectionLedger.summaryJson(p).replaceFirst("^\\{", "") ;
    }

    private static double clamp01(double v) { return Double.isFinite(v) ? Math.max(0, Math.min(1, v)) : 0; }
    private static double clampSigned(double v) { return Double.isFinite(v) ? Math.max(-1, Math.min(1, v)) : 0; }
    private static String fmt(double v) { return String.format(Locale.ROOT, "%.2f", v); }

    private static String sha256(String s) {
        try {
            MessageDigest md = MessageDigest.getInstance("SHA-256");
            byte[] out = md.digest((s == null ? "" : s).getBytes(StandardCharsets.UTF_8));
            StringBuilder b = new StringBuilder(out.length * 2);
            for (byte v : out) b.append(String.format(Locale.ROOT, "%02x", v & 0xff));
            return b.toString();
        } catch (Exception impossible) { throw new IllegalStateException(impossible); }
    }
}

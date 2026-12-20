package dev.muse.plus;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.regex.Pattern;

/**
 * Phase 17 structured reflection core. Hypotheses are derived only from timestamped evidence that was available
 * at the decision time; future evidence is rejected. Confidence is recomputed from the evidence set (log-odds,
 * bounded) so repeated {@link #reflect(long)} calls at the same time are idempotent and never inflate confidence.
 * Co-occurrence stays an association unless the evidence explicitly states a cause and effect. Speech value is a
 * separate decision and refuses plot recaps, generic impressions, unsupported claims and future leakage.
 */
final class StructuredReflection {
    record Evidence(String evidenceId, String memoryId, String subject, String attribute, String value, String source,
                    double confidence, double polarity, long atMs, String text, boolean explicitCausal,
                    String cause, String effect) {}

    static final class Hypothesis {
        final String id, question, claim, subject, attribute, value;
        final double prior;
        final boolean prediction;
        final long createdMs;
        double confidence;
        String status = "open"; // open | supported | refuted | corrected
        final List<String> evidenceIds = new ArrayList<>(), counterIds = new ArrayList<>();
        long updatedMs;
        int revisions, corrections;

        Hypothesis(String id, String question, String claim, String subject, String attribute, String value,
                   double prior, boolean prediction, long createdMs) {
            this.id = id; this.question = question == null ? "" : question; this.claim = claim == null ? "" : claim;
            this.subject = subject == null ? "" : subject; this.attribute = attribute == null ? "" : attribute;
            this.value = value == null ? "" : value; this.prior = clamp(prior);
            this.prediction = prediction; this.createdMs = createdMs; this.updatedMs = createdMs;
            this.confidence = this.prior;
        }
    }

    record Speech(String hypothesisId, String text, double value, String reason, List<String> evidenceIds) {}

    private final Map<String, Evidence> evidence = new LinkedHashMap<>();
    private final Map<String, Hypothesis> hypotheses = new LinkedHashMap<>();
    private int rejectedFuture, reflectedCount;
    private long lastReflectMs = Long.MIN_VALUE;
    private static final Pattern GENERIC = Pattern.compile(
            "^(面白い|おもしろい|すごい|凄い|感動した|興味深い|なるほど|いい感じ|最高|楽しい|興味がある|気になる)[。！!…\\s]*$");
    private static final Pattern FUTURE_ASSERT = Pattern.compile(
            "(次回|この後|今後|未来|明日|来週)(は|に)?[^。？?]{0,20}(する|なる|起きる|判明する|終わる)(だろう|はず|に違いない|。|$)");
    private static final Pattern QUESTION = Pattern.compile("(？|\\?|かな|だろうか|なのかな|だろう|では|かも|気になる|知りたい)");

    int acceptedEvidence() { return evidence.size(); }
    int rejectedFuture() { return rejectedFuture; }
    int reflectedCount() { return reflectedCount; }
    long lastReflectMs() { return lastReflectMs; }
    Evidence evidence(String id) { return evidence.get(id); }
    List<Evidence> evidenceList() { return List.copyOf(evidence.values()); }
    Hypothesis hypothesis(String id) { return hypotheses.get(id); }
    List<Hypothesis> hypotheses() { return List.copyOf(hypotheses.values()); }
    void clear() { evidence.clear(); hypotheses.clear(); rejectedFuture = 0; reflectedCount = 0; lastReflectMs = Long.MIN_VALUE; }

    /** Accepts evidence only when its time is not in the future relative to {@code nowMs}. */
    boolean addEvidence(Evidence e, long nowMs) {
        if (e == null || blank(e.evidenceId) || blank(e.subject) || blank(e.attribute)) return false;
        if (e.atMs > nowMs) { rejectedFuture++; return false; }
        evidence.put(e.evidenceId, e);
        return true;
    }

    /** Deletion / retraction: removes the evidence and recomputes every hypothesis from what remains. */
    boolean forgetEvidence(String evidenceId) {
        if (evidenceId == null || evidence.remove(evidenceId) == null) return false;
        for (Hypothesis h : hypotheses.values()) {
            h.evidenceIds.remove(evidenceId);
            h.counterIds.remove(evidenceId);
        }
        for (Hypothesis h : hypotheses.values()) recompute(h);
        return true;
    }

    void forgetMemory(String memoryId) {
        if (blank(memoryId)) return;
        List<String> ids = new ArrayList<>();
        for (Evidence e : evidence.values()) if (memoryId.equals(e.memoryId)) ids.add(e.evidenceId);
        for (String id : ids) forgetEvidence(id);
    }

    Hypothesis form(String id, String question, String claim, String subject, String attribute, String value,
                    double prior, boolean prediction, long nowMs) {
        if (blank(id) || blank(claim)) return null;
        Hypothesis h = new Hypothesis(id, question, claim, subject, attribute, value, prior, prediction, nowMs);
        hypotheses.put(id, h);
        linkEvidence(h);
        recompute(h);
        return h;
    }

    private void linkEvidence(Hypothesis h) {
        h.evidenceIds.clear(); h.counterIds.clear();
        for (Evidence e : evidence.values()) {
            if (blank(e.subject) || !e.subject.equals(h.subject)) continue;
            if (!blank(h.attribute) && !h.attribute.equals(e.attribute)) continue;
            if (!matchesValue(h.value, e.value) && e.polarity == 0) continue;
            if (e.polarity >= 0) h.evidenceIds.add(e.evidenceId); else h.counterIds.add(e.evidenceId);
        }
    }

    private static boolean matchesValue(String a, String b) {
        if (blank(a) || blank(b)) return true;
        return a.equalsIgnoreCase(b) || a.contains(b) || b.contains(a);
    }

    /**
     * Recomputes confidence as prior + logit of weighted support/counter evidence. Current status can move to
     * corrected when a previously supported claim drops below 0.5 after counter-evidence. Calling again with no
     * new evidence leaves confidence and revision count unchanged.
     */
    void reflect(long nowMs) {
        reflectedCount++;
        lastReflectMs = nowMs;
        for (Hypothesis h : hypotheses.values()) recompute(h);
    }

    private void recompute(Hypothesis h) {
        double p = clamp(h.prior);
        double logit = Math.log(p / (1.0 - p));
        double support = 0, counter = 0;
        for (String id : h.evidenceIds) {
            Evidence e = evidence.get(id);
            if (e == null) continue;
            double w = 1.25 * clamp(e.confidence) * (e.source != null && e.source.contains("observed") ? 1.0 : 0.75);
            support += w;
            logit += w;
        }
        for (String id : h.counterIds) {
            Evidence e = evidence.get(id);
            if (e == null) continue;
            double w = 1.25 * clamp(e.confidence);
            counter += w;
            logit -= w;
        }
        double next = 1.0 / (1.0 + Math.exp(-Math.max(-4.0, Math.min(4.0, logit))));
        next = clamp(next);
        String oldStatus = h.status;
        String newStatus;
        if (h.evidenceIds.isEmpty() && h.counterIds.isEmpty()) newStatus = "open";
        else if (next >= 0.62 && support > counter) newStatus = h.corrections > 0 ? "corrected" : "supported";
        else if (next <= 0.38 && counter > support) newStatus = "refuted";
        else if ("supported".equals(oldStatus) && next < 0.5) newStatus = "corrected";
        else newStatus = "open";
        if ("corrected".equals(newStatus) && !"corrected".equals(oldStatus)) h.corrections++;
        if (Math.abs(next - h.confidence) > 1e-9) {
            if (!newStatus.equals(oldStatus)) h.revisions++;
            h.confidence = next;
            h.updatedMs = lastReflectMs;
        }
        h.status = newStatus;
    }

    /** Marks a hypothesis explicitly corrected (e.g. a strong counter observation arrived). */
    void markCorrected(String hypothesisId, long nowMs) {
        Hypothesis h = hypotheses.get(hypothesisId);
        if (h == null) return;
        h.corrections++;
        h.status = "corrected";
        h.updatedMs = nowMs;
        h.revisions++;
    }

    /** Compares two evidence values for the same subject+attribute; returns contradiction descriptions. */
    List<String> contradictions() {
        List<String> out = new ArrayList<>();
        List<Evidence> all = evidenceList();
        for (int i = 0; i < all.size(); i++) {
            for (int j = i + 1; j < all.size(); j++) {
                Evidence a = all.get(i), b = all.get(j);
                if (!a.subject.equals(b.subject) || !a.attribute.equals(b.attribute)) continue;
                if (!blank(a.value) && !blank(b.value) && !matchesValue(a.value, b.value) && a.polarity * b.polarity < 0)
                    out.add(a.subject + "/" + a.attribute + ": " + a.value + " ↔ " + b.value);
            }
        }
        return out;
    }

    /** Shared subject+attribute+value across at least two evidences (commonality). */
    List<String> commonalities() {
        Map<String, Integer> counts = new LinkedHashMap<>();
        Map<String, String> sample = new LinkedHashMap<>();
        for (Evidence e : evidence.values()) {
            if (blank(e.value)) continue;
            String key = e.subject + "|" + e.attribute + "|" + e.value.toLowerCase(Locale.ROOT);
            counts.merge(key, 1, Integer::sum);
            sample.putIfAbsent(key, e.subject + "/" + e.attribute + " = " + e.value);
        }
        List<String> out = new ArrayList<>();
        for (var en : counts.entrySet()) if (en.getValue() >= 2) out.add(sample.get(en.getKey()) + " ×" + en.getValue());
        return out;
    }

    /**
     * Independent speech-value decision. Returns null when nothing should be said (blocked context, recap,
     * generic impression, unsupported or future-leaking claim, or value below threshold).
     */
    Speech decideSpeech(long nowMs, String sceneText, boolean userSpeaking, boolean mediaExplanation,
                        boolean focused, boolean serious) {
        if (userSpeaking) return null;
        double bestValue = 0;
        Hypothesis best = null;
        String bestReason = "below_threshold";
        for (Hypothesis h : hypotheses.values()) {
            String reason = speechRejectReason(h, sceneText, nowMs, mediaExplanation, focused, serious);
            if (!reason.isEmpty()) continue;
            double value = speechValue(h, sceneText);
            if (value > bestValue) { bestValue = value; best = h; }
        }
        if (best == null || bestValue < 0.55) return null;
        List<String> ids = new ArrayList<>(best.evidenceIds);
        ids.addAll(best.counterIds);
        String text = best.claim.strip();
        if (!QUESTION.matcher(text).find() && !blank(best.question)) text = text + " " + best.question.strip();
        return new Speech(best.id, text, round(bestValue), "grounded_reflection", ids);
    }

    private String speechRejectReason(Hypothesis h, String sceneText, long nowMs, boolean mediaExplanation,
                                      boolean focused, boolean serious) {
        if (mediaExplanation || focused || serious) return "context_suppressed";
        if (h.evidenceIds.isEmpty() && h.counterIds.isEmpty()) return "no_evidence";
        for (String id : h.evidenceIds) {
            Evidence e = evidence.get(id);
            if (e == null) return "stale_evidence";
            if (e.atMs > nowMs) return "future_evidence";
        }
        for (String id : h.counterIds) {
            Evidence e = evidence.get(id);
            if (e == null) return "stale_evidence";
            if (e.atMs > nowMs) return "future_evidence";
        }
        String claim = h.claim == null ? "" : h.claim.strip();
        if (claim.length() < 6 || claim.length() > 140) return "length";
        if (GENERIC.matcher(claim).matches()) return "generic_impression";
        if (FUTURE_ASSERT.matcher(claim).find()) return "future_leak";
        // Plot recap: claim mostly repeats the current scene without any inference/question marker.
        if (!QUESTION.matcher(claim).find() && !blank(sceneText) && overlap(claim, sceneText) >= 0.80)
            return "plot_recap";
        if (claim.contains("見た") && claim.contains("気がする") && !QUESTION.matcher(claim).find()) return "fabricated_observation";
        if (h.confidence < 0.2) return "uncertain";
        return "";
    }

    private static double speechValue(Hypothesis h, String sceneText) {
        String claim = h.claim == null ? "" : h.claim.strip();
        double specificity = Math.min(1.0, (h.subject.length() + h.value.length()) / 14.0);
        double recap = overlap(claim, sceneText == null ? "" : sceneText);
        double grounding = Math.min(1.0, (h.evidenceIds.size() + 0.5 * h.counterIds.size()) / 2.0);
        double curiosity = QUESTION.matcher(claim).find() || !blank(h.question) || "open".equals(h.status) || "corrected".equals(h.status) ? 1.0 : 0.45;
        double uncertaintyFit = h.confidence >= 0.25 && h.confidence <= 0.93 ? 1.0 : 0.6;
        return clampPub(0.34 * specificity + 0.26 * (1.0 - recap) + 0.20 * grounding + 0.12 * curiosity + 0.08 * uncertaintyFit);
    }

    private static double overlap(String a, String b) {
        Set<String> x = bigrams(a), y = bigrams(b);
        if (x.isEmpty()) return 0;
        int hit = 0;
        for (String s : x) if (y.contains(s)) hit++;
        return hit / (double) x.size();
    }

    private static Set<String> bigrams(String s) {
        String clean = s == null ? "" : s.replaceAll("[\\s、。・「」『』（）()！!？?…:：/]", "");
        Set<String> out = new LinkedHashSet<>();
        for (int i = 0; i + 1 < clean.length(); i++) out.add(clean.substring(i, i + 2));
        return out;
    }

    /** Helper used by the coordinator: picks a supported insight to persist without future leakage. */
    List<Hypothesis> noteworthy(long nowMs) {
        List<Hypothesis> out = new ArrayList<>();
        for (Hypothesis h : hypotheses.values()) {
            boolean grounded = !h.evidenceIds.isEmpty();
            boolean live = true;
            for (String id : h.evidenceIds) {
                Evidence e = evidence.get(id);
                if (e == null || e.atMs > nowMs) { live = false; break; }
            }
            if (grounded && live && h.confidence >= 0.5 && !"refuted".equals(h.status)) out.add(h);
        }
        out.sort(Comparator.comparingDouble((Hypothesis h) -> -h.confidence).thenComparing(h -> h.id));
        return out;
    }

    private static boolean blank(String s) { return s == null || s.isBlank(); }
    private static double clamp(double v) { return !Double.isFinite(v) ? 0.5 : Math.max(0.02, Math.min(0.98, v)); }
    private static double clampPub(double v) { return !Double.isFinite(v) ? 0.0 : Math.max(0.0, Math.min(1.0, v)); }
    private static double round(double v) { return Math.round(v * 1000.0) / 1000.0; }
}

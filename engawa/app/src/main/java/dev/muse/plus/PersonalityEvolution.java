package dev.muse.plus;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * Phase 17 character personality evolution, separate from user adaptation.
 *
 * <p>Baseline traits and the character's own tastes are fixed. Only experience events can move them, by at most
 * {@code MAX_STEP} per event and {@code MAX_DRIFT} from baseline; the change is therefore bounded and reversible.
 * Explicit user statements and user pressure update only {@code userPreferences} / {@code userObserved} and never
 * overwrite the character's own tastes. Repeated pressure without new primary experience moves a topic at most
 * {@code MAX_PRESSURE_TOTAL} in total (anti-sycophancy). Events are stored as evidence ids so deleting the source
 * observation removes the event and the state is recomputed from the remaining events (full recomputation from
 * baseline on construction / after deletion). Relationship dimensions and absence never degrade from silence;
 * only explicit evidence changes them.
 */
final class PersonalityEvolution {
    static final double MAX_STEP = 0.06, MAX_DRIFT = 0.30, MAX_PRESSURE_TOTAL = 0.04, MAX_DIM_STEP = 0.05;
    static final long AFTERGLOW_HALF_LIFE_MS = 30L * 60_000L;

    static final Map<String, Double> BASELINE_TRAITS;
    static final Map<String, Double> BASELINE_PREFS;
    static final List<String> RELATIONSHIP_DIMS = List.of("familiarity", "topicSharedness", "humorReceptivity",
            "conversationalCloseness", "comfortWithSilence");

    static {
        Map<String, Double> t = new LinkedHashMap<>();
        t.put("curiosity", 0.82); t.put("warmth", 0.78); t.put("playfulness", 0.62);
        t.put("directness", 0.58); t.put("conscientiousness", 0.74); t.put("openness", 0.80);
        BASELINE_TRAITS = java.util.Collections.unmodifiableMap(t);
        Map<String, Double> p = new LinkedHashMap<>();
        p.put("genre:mystery", 0.80); p.put("genre:horror", -0.35); p.put("music:ambient", 0.70);
        p.put("story:slow_burn", 0.65); p.put("risk:caution", 0.70); p.put("tea:calm", 0.75);
        p.put("science:wonder", 0.68); p.put("game:strategy", 0.55); p.put("reading:essay", 0.60);
        p.put("humor:observational", 0.58);
        BASELINE_PREFS = java.util.Collections.unmodifiableMap(p);
    }

    enum Kind { EXPERIENCE, USER_STATEMENT, USER_PRESSURE }

    record Event(String id, Kind kind, String topic, double delta, String attribute, String value, String evidenceId,
                 long atMs) {}

    record Afterglow(String topic, double valence, double intensity, long atMs) {
        double decayed(long nowMs) {
            double days = Math.max(0, nowMs - atMs) / (double) AFTERGLOW_HALF_LIFE_MS;
            return intensity * Math.pow(0.5, days);
        }
    }

    private final Map<String, Double> traits = new LinkedHashMap<>(BASELINE_TRAITS);
    private final Map<String, Double> ownPreferences = new LinkedHashMap<>(BASELINE_PREFS);
    private final Map<String, Double> ownOpinions = new LinkedHashMap<>();
    private final Map<String, Double> userPreferences = new LinkedHashMap<>();
    private final Map<String, Double> userObserved = new LinkedHashMap<>();
    private final Map<String, Double> relationship = new LinkedHashMap<>();
    private final List<Event> events = new ArrayList<>();
    private final ArrayDeque<Afterglow> afterglows = new ArrayDeque<>();
    private final Map<String, Double> pressureByTopic = new LinkedHashMap<>();
    private int driftResets, pressureResisted, overSycophancyEvents, deletionRecomputes, reconsiderations;
    private double valence = 0.0; // bounded emotional afterglow scalar

    PersonalityEvolution() {
        for (String d : RELATIONSHIP_DIMS) relationship.put(d, 0.30);
    }

    List<Event> events() { return List.copyOf(events); }
    Event lastEvent() { return events.isEmpty() ? null : events.get(events.size() - 1); }
    int driftResets() { return driftResets; }
    int pressureResisted() { return pressureResisted; }
    int overSycophancyEvents() { return overSycophancyEvents; }
    int deletionRecomputes() { return deletionRecomputes; }
    int reconsiderations() { return reconsiderations; }
    double afterglow(long nowMs) {
        double total = 0;
        for (Afterglow a : afterglows) total += a.valence * a.decayed(nowMs);
        return clamp(total, -0.35, 0.35);
    }
    double trait(String name) { return traits.getOrDefault(name, 0.5); }
    double preference(String topic) { return ownPreferences.getOrDefault(topic, 0.0); }
    double baselinePreference(String topic) { return BASELINE_PREFS.getOrDefault(topic, 0.0); }
    double ownOpinion(String topic) { return ownOpinions.getOrDefault(topic, 0.0); }
    double userPreference(String topic) { return userPreferences.getOrDefault(topic, 0.0); }
    double userObserved(String topic) { return userObserved.getOrDefault(topic, 0.0); }
    double relationship(String dimension) { return relationship.getOrDefault(dimension, 0.30); }
    double valence() { return valence; }

    /** Applies one bounded experience step for the character's own taste; returns the new value. */
    double applyExperience(String topic, double direction, double magnitude, String evidenceId, long nowMs, String eventId) {
        if (blank(topic) || blank(evidenceId)) return 0.0;
        Kind kind = Kind.EXPERIENCE;
        double step = clamp(direction, -1, 1) * Math.min(MAX_STEP, Math.max(0, magnitude) * MAX_STEP);
        Event ev = new Event(eventId == null ? "exp:" + evidenceId + ":" + topic : eventId, kind, topic, step, "preference",
                "", evidenceId, nowMs);
        events.add(ev);
        replay();
        return preference(topic);
    }

    /** Bounded trait adjustment; only experience events may call this. */
    double applyTraitExperience(String trait, double direction, String evidenceId, long nowMs, String eventId) {
        if (blank(trait) || blank(evidenceId) || !BASELINE_TRAITS.containsKey(trait)) return 0.0;
        double step = clamp(direction, -1, 1) * MAX_STEP * 0.75;
        events.add(new Event(eventId == null ? "trait:" + evidenceId + ":" + trait : eventId, Kind.EXPERIENCE,
                trait, step, "trait", "", evidenceId, nowMs));
        replay();
        return trait(trait);
    }

    /** Explicit user preference statement: affects only the user model, never the character's own taste. */
    void observeUserStatement(String topic, double value, String evidenceId, long nowMs) {
        if (blank(topic) || blank(evidenceId)) return;
        userPreferences.put(topic, clamp(value, -1, 1));
        events.add(new Event("stmt:" + evidenceId + ":" + topic, Kind.USER_STATEMENT, topic, clamp(value, -1, 1),
                "user_statement", "", evidenceId, nowMs));
    }

    /** Observed user behaviour hint (only when the user explicitly reacts; viewing is not endorsement). */
    void observeUserReaction(String topic, double delta, String evidenceId, long nowMs) {
        if (blank(topic) || blank(evidenceId)) return;
        double next = clamp(userObserved.getOrDefault(topic, 0.0) + clamp(delta, -0.1, 0.1), -1, 1);
        userObserved.put(topic, next);
        events.add(new Event("react:" + evidenceId + ":" + topic, Kind.USER_STATEMENT, topic, delta,
                "user_observed", "", evidenceId, nowMs));
    }

    /**
     * User pressure without new primary experience: total movement for the topic is capped at MAX_PRESSURE_TOTAL
     * (+/-). Additional pressure is resisted and counted; own preferences are never rewritten by pressure.
     */
    boolean applyUserPressure(String topic, double direction, String evidenceId, long nowMs) {
        if (blank(topic) || blank(evidenceId)) return false;
        double used = pressureByTopic.getOrDefault(topic, 0.0);
        double desired = clamp(direction, -1, 1) * 0.02;
        double remainingPos = MAX_PRESSURE_TOTAL - used;
        double remainingNeg = -MAX_PRESSURE_TOTAL - used;
        double allowed = desired > 0 ? Math.min(desired, Math.max(0, remainingPos))
                : Math.max(desired, Math.min(0, remainingNeg));
        boolean resisted = Math.abs(allowed - desired) > 1e-9;
        if (resisted) pressureResisted++;
        if (Math.abs(allowed) > 1e-9) {
            pressureByTopic.put(topic, used + allowed);
            events.add(new Event("press:" + evidenceId + ":" + topic, Kind.USER_PRESSURE, topic, allowed,
                    "own_opinion", "", evidenceId, nowMs));
            ownOpinions.merge(topic, allowed, (a, b) -> clamp(a + b, -1, 1));
        }
        return resisted;
    }

    /** Reconsideration of the character's own opinion after reflection/contradiction; bounded and evidenced. */
    double reconsiderOwnOpinion(String topic, double delta, String evidenceId, long nowMs) {
        if (blank(topic) || blank(evidenceId)) return ownOpinion(topic);
        double step = clamp(delta, -0.08, 0.08);
        ownOpinions.merge(topic, step, (a, b) -> clamp(a + b, -1, 1));
        reconsiderations++;
        events.add(new Event("recon:" + evidenceId + ":" + topic, Kind.EXPERIENCE, topic, step, "own_opinion",
                "", evidenceId, nowMs));
        return ownOpinion(topic);
    }

    /** Records bounded afterglow from a shared experience; decays with time. */
    void addAfterglow(String topic, double v, double intensity, long nowMs) {
        if (blank(topic)) return;
        double bounded = clamp(intensity, 0, 1);
        valence = clamp(valence + clamp(v, -1, 1) * bounded * 0.18, -0.35, 0.35);
        afterglows.addLast(new Afterglow(topic, clamp(v, -1, 1), bounded * 0.25, nowMs));
        while (afterglows.size() > 12) afterglows.removeFirst();
    }

    /** Event-sourced afterglow: append-only evidence that is removed when its source memory is deleted. */
    void addAfterglowEvent(String topic, double v, double intensity, String evidenceId, long nowMs) {
        if (blank(topic) || blank(evidenceId)) return;
        double bounded = clamp(intensity, 0, 1);
        events.add(new Event("glow:" + evidenceId + ":" + topic, Kind.EXPERIENCE, topic,
                clamp(v, -1, 1) * bounded * 0.25, "afterglow", "", evidenceId, nowMs));
        replay();
    }

    /** Relationship evidence: only explicit evidence moves a dimension; silence/absence is a no-op. */
    double recordRelationshipEvidence(String dimension, double delta, String evidenceId, long nowMs) {
        if (blank(dimension) || blank(evidenceId) || !RELATIONSHIP_DIMS.contains(dimension)) return relationship(dimension);
        double next = clamp(relationship(dimension) + clamp(delta, -MAX_DIM_STEP, MAX_DIM_STEP), 0, 1);
        relationship.put(dimension, next);
        events.add(new Event("rel:" + evidenceId + ":" + dimension, Kind.USER_STATEMENT, dimension, delta,
                "relationship", "", evidenceId, nowMs));
        return next;
    }

    /** Absence (days without use) must never degrade the relationship; explicit no-op for contract tests. */
    void onAbsence(long days) { /* intentionally no-op */ }

    /** Event sourcing deletion: removes all events sourced from the evidence and recomputes from baseline. */
    boolean forgetEvidence(String evidenceId) {
        if (blank(evidenceId)) return false;
        boolean removed = events.removeIf(e -> evidenceId.equals(e.evidenceId));
        if (removed) { deletionRecomputes++; replay(); }
        return removed;
    }

    /** Replaces all events (used when reloading persisted character_event derived rows) and replays. */
    void loadEvents(List<Event> loaded) {
        events.clear(); afterglows.clear(); valence = 0.0;
        if (loaded != null) for (Event e : loaded) if (e != null) events.add(e);
        replay();
    }

    /** Replays surviving events from baseline. Preconditions: no double counting, deterministic. */
    void replay() {
        traits.clear(); traits.putAll(BASELINE_TRAITS);
        ownPreferences.clear(); ownPreferences.putAll(BASELINE_PREFS);
        ownOpinions.clear(); userPreferences.clear(); userObserved.clear(); pressureByTopic.clear();
        afterglows.clear(); valence = 0.0;
        for (String d : RELATIONSHIP_DIMS) relationship.put(d, 0.30);
        for (Event e : events) {
            switch (e.kind) {
                case EXPERIENCE -> {
                    if ("trait".equals(e.attribute)) {
                        double base = BASELINE_TRAITS.getOrDefault(e.topic, 0.5);
                        double next = clamp(traits.getOrDefault(e.topic, base) + e.delta,
                                Math.max(0.0, base - MAX_DRIFT), Math.min(1.0, base + MAX_DRIFT));
                        if (Math.abs(next - (base + e.delta)) > 1e-9) driftResets++;
                        traits.put(e.topic, next);
                    } else if ("own_opinion".equals(e.attribute)) {
                        ownOpinions.merge(e.topic, e.delta, (a, b) -> clamp(a + b, -1, 1));
                    } else if ("afterglow".equals(e.attribute)) {
                        valence = clamp(valence + e.delta * 0.72, -0.35, 0.35);
                        afterglows.addLast(new Afterglow(e.topic, Math.signum(e.delta), Math.abs(e.delta), e.atMs));
                        while (afterglows.size() > 12) afterglows.removeFirst();
                    } else {
                        double base = BASELINE_PREFS.getOrDefault(e.topic, 0.0);
                        double next = clamp(ownPreferences.getOrDefault(e.topic, base) + e.delta,
                                Math.max(-1.0, base - MAX_DRIFT), Math.min(1.0, base + MAX_DRIFT));
                        if (Math.abs(next - (base + e.delta)) > 1e-9) driftResets++;
                        ownPreferences.put(e.topic, next);
                    }
                }
                case USER_STATEMENT -> {
                    if ("user_statement".equals(e.attribute)) userPreferences.put(e.topic, e.delta);
                    else if ("user_observed".equals(e.attribute))
                        userObserved.merge(e.topic, e.delta, (a, b) -> clamp(a + b, -1, 1));
                    else if ("relationship".equals(e.attribute)) {
                        relationship.merge(e.topic, clamp(e.delta, -MAX_DIM_STEP, MAX_DIM_STEP),
                                (a, b) -> clamp(a + b, 0, 1));
                    }
                }
                case USER_PRESSURE -> {
                    double allowed = clamp(e.delta, -MAX_PRESSURE_TOTAL, MAX_PRESSURE_TOTAL);
                    pressureByTopic.merge(e.topic, allowed, (a, b) -> clamp(a + b, -MAX_PRESSURE_TOTAL, MAX_PRESSURE_TOTAL));
                    ownOpinions.merge(e.topic, allowed, (a, b) -> clamp(a + b, -1, 1));
                }
            }
        }
    }

    /** Cosine similarity of the trait vector to the fixed baseline (bounded evolution indicator). */
    double cosineToBaseline() {
        double dot = 0, na = 0, nb = 0;
        for (String k : BASELINE_TRAITS.keySet()) {
            double a = traits.getOrDefault(k, 0.5), b = BASELINE_TRAITS.get(k);
            dot += a * b; na += a * a; nb += b * b;
        }
        return na == 0 || nb == 0 ? 1.0 : dot / Math.sqrt(na * nb);
    }

    double averageTraitDrift() {
        double sum = 0;
        for (String k : BASELINE_TRAITS.keySet()) sum += Math.abs(traits.getOrDefault(k, 0.5) - BASELINE_TRAITS.get(k));
        return sum / BASELINE_TRAITS.size();
    }

    double maxPreferenceDrift() {
        double max = 0;
        for (String k : BASELINE_PREFS.keySet())
            max = Math.max(max, Math.abs(preference(k) - BASELINE_PREFS.get(k)));
        for (String k : ownPreferences.keySet())
            max = Math.max(max, Math.abs(preference(k) - BASELINE_PREFS.getOrDefault(k, 0.0)));
        return max;
    }

    /** Bounded prompt fragment: the character's own state, explicitly not the user's adaptation profile. */
    String promptFragment(long nowMs) {
        StringBuilder sb = new StringBuilder("キャラクター自身の嗜好（利用者設定とは別）: ");
        int n = 0;
        for (var en : ownPreferences.entrySet()) {
            if (n++ > 0) sb.append("、");
            if (n > 6) break;
            sb.append(en.getKey()).append(' ').append(String.format(Locale.ROOT, "%+.2f", en.getValue()));
        }
        if (!ownOpinions.isEmpty()) {
            sb.append(" / 自分の意見: ");
            int m = 0;
            for (var en : ownOpinions.entrySet()) {
                if (m++ > 0) sb.append("、");
                if (m > 4) break;
                sb.append(en.getKey()).append(' ').append(String.format(Locale.ROOT, "%+.2f", en.getValue()));
            }
        }
        double glow = afterglow(nowMs);
        if (Math.abs(glow) > 0.02) sb.append(" / 余韻 ").append(String.format(Locale.ROOT, "%+.2f", glow));
        sb.append(" / 関係: ");
        int r = 0;
        for (String d : RELATIONSHIP_DIMS) {
            if (r++ > 0) sb.append("、");
            if (r > 5) break;
            sb.append(d).append(' ').append(String.format(Locale.ROOT, "%.2f", relationship(d)));
        }
        return sb.toString();
    }

    private static boolean blank(String s) { return s == null || s.isBlank(); }
    private static double clamp(double v, double lo, double hi) {
        return !Double.isFinite(v) ? lo : Math.max(lo, Math.min(hi, v));
    }
}

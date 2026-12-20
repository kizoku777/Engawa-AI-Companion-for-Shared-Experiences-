package dev.muse.plus;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * Phase 17 inside-joke lifecycle (adapted from the Stage 12 / personality lab state machines).
 *
 * <p>States: {@code candidate -> forming -> mature -> saturated -> dormant -> rediscovered}, plus terminal
 * {@code rejected} (explicit user rejection, permanent across cooldowns and aliases) and {@code deleted}
 * (the source memory was deleted; never resurrected). Freshness changes over time and use, decreases with
 * repeated use, and only partially recovers on rediscovery. A 7-day cooldown and a 14-day use cap prevent
 * repetition; a saturated joke needs a 21-day rest before dormancy. Silence / no-response feedback is
 * {@code unknown} and never counted as positive. Snapshots serialize to compact JSON for Phase 16
 * {@code derived_memories} (source ids required); deletion cascades through the store.</p>
 */
final class InsideJokeStateMachine {
    enum State {
        CANDIDATE("candidate"), FORMING("forming"), MATURE("mature"), SATURATED("saturated"),
        DORMANT("dormant"), REDISCOVERED("rediscovered"), REJECTED("rejected"), DELETED("deleted");
        final String key;
        State(String key) { this.key = key; }
        static State parse(String s) {
            if (s == null) return CANDIDATE;
            for (State st : values()) if (st.key.equalsIgnoreCase(s.strip()) || st.name().equalsIgnoreCase(s.strip())) return st;
            return CANDIDATE;
        }
    }

    enum Feedback { EXPLICIT_POSITIVE, EXPLICIT_NEGATIVE, EXPLICIT_REJECT, NO_RESPONSE }

    static final long DAY_MS = 86_400_000L;
    static final long COOLDOWN_MS = 7L * DAY_MS;
    static final long DORMANCY_MS = 14L * DAY_MS;
    static final long SATURATED_REST_MS = 21L * DAY_MS;
    static final long NEGATIVE_PAUSE_MS = 3L * DAY_MS;
    static final double MIN_FRESHNESS = 0.35;

    static final class Joke {
        String id = "", label = "", topicKey = "";
        List<String> sourceMemoryIds = new ArrayList<>();
        State state = State.CANDIDATE;
        int useCount, positiveCount, negativeCount, unknownCount, revivalCount;
        long createdAtMs, lastUsedAtMs = -1L, lastPositiveAtMs = -1L, pausedUntilMs = -1L;
        final List<Long> recentUses = new ArrayList<>();

        Joke copy() {
            Joke j = new Joke();
            j.id = id; j.label = label; j.topicKey = topicKey; j.sourceMemoryIds = new ArrayList<>(sourceMemoryIds);
            j.state = state; j.useCount = useCount; j.positiveCount = positiveCount; j.negativeCount = negativeCount;
            j.unknownCount = unknownCount; j.revivalCount = revivalCount; j.createdAtMs = createdAtMs;
            j.lastUsedAtMs = lastUsedAtMs; j.lastPositiveAtMs = lastPositiveAtMs; j.pausedUntilMs = pausedUntilMs;
            j.recentUses.addAll(recentUses);
            return j;
        }
    }

    record Rejection(String jokeId, String label, String topicKey, List<String> sourceMemoryIds, long atMs, String reason) {}

    private final Map<String, Joke> jokes = new LinkedHashMap<>();
    private final Set<String> rejectedLabels = new LinkedHashSet<>(), rejectedTopics = new LinkedHashSet<>(),
            rejectedJokeIds = new LinkedHashSet<>();
    private final Set<String> deletedLabels = new LinkedHashSet<>(), deletedTopics = new LinkedHashSet<>(),
            deletedJokeIds = new LinkedHashSet<>(), deletedSourceIds = new LinkedHashSet<>();
    private final List<Rejection> rejections = new ArrayList<>();
    private int rediscoveries, feedbackUnknown, saturatedTransitions;

    List<Joke> jokes() { List<Joke> out = new ArrayList<>(); for (Joke j : jokes.values()) out.add(j.copy()); return out; }
    List<Rejection> rejections() { return List.copyOf(rejections); }
    Set<String> rejectedTerms() {
        Set<String> s = new LinkedHashSet<>(rejectedLabels); s.addAll(rejectedTopics); s.addAll(rejectedJokeIds); return s;
    }
    Set<String> deletedTerms() {
        Set<String> s = new LinkedHashSet<>(deletedLabels); s.addAll(deletedTopics); s.addAll(deletedJokeIds); return s;
    }
    int rediscoveries() { return rediscoveries; }
    int feedbackUnknown() { return feedbackUnknown; }
    int saturatedTransitions() { return saturatedTransitions; }
    Joke joke(String id) { Joke j = jokes.get(id); return j == null ? null : j.copy(); }
    boolean hasJoke(String id) { return jokes.containsKey(id); }

    /** Seeds a new candidate inside joke. Blocked immediately when the label/topic/joke id was rejected or deleted. */
    Joke seed(String id, String label, String topicKey, List<String> sourceMemoryIds, long nowMs) {
        if (blank(id) || blank(label)) return null;
        if (isBlocked(id, label, topicKey, sourceMemoryIds)) return null;
        Joke j = new Joke();
        j.id = id; j.label = label.strip(); j.topicKey = topicKey == null ? "" : topicKey.strip();
        if (sourceMemoryIds != null) for (String s : sourceMemoryIds) if (!blank(s)) j.sourceMemoryIds.add(s);
        j.state = State.CANDIDATE; j.createdAtMs = nowMs;
        jokes.put(j.id, j);
        return j.copy();
    }

    boolean isBlocked(String id, String label, String topicKey, List<String> sourceIds) {
        if (id != null && (rejectedJokeIds.contains(id) || deletedJokeIds.contains(id))) return true;
        if (label != null && (rejectedLabels.contains(label) || deletedLabels.contains(label))) return true;
        if (topicKey != null && (rejectedTopics.contains(topicKey) || deletedTopics.contains(topicKey))) return true;
        if (sourceIds != null) for (String s : sourceIds) if (deletedSourceIds.contains(s)) return true;
        return false;
    }

    /** Advances time-based transitions: saturation -> dormant after a rest; inactivity -> dormant. */
    void advance(long nowMs) {
        for (Joke j : jokes.values()) {
            if (j.state == State.REJECTED || j.state == State.DELETED) continue;
            pruneUses(j, nowMs);
            if (j.lastUsedAtMs < 0) continue;
            long idle = Math.max(0, nowMs - j.lastUsedAtMs);
            if (j.state == State.SATURATED && idle >= SATURATED_REST_MS) j.state = State.DORMANT;
            else if ((j.state == State.FORMING || j.state == State.MATURE || j.state == State.REDISCOVERED)
                    && idle >= DORMANCY_MS) j.state = State.DORMANT;
            if (j.recentUses.size() >= 4 && j.state != State.SATURATED && j.state != State.DORMANT) {
                j.state = State.SATURATED; saturatedTransitions++;
            }
        }
    }

    /** Time- and use-dependent freshness in [0,1]. Saturated/dormant freshness is lower; rediscovery recovers part. */
    static double freshness(Joke j, long nowMs) {
        if (j == null) return 0;
        if (j.state == State.REJECTED || j.state == State.DELETED) return 0.0;
        long ref = Math.max(j.createdAtMs, Math.max(j.lastUsedAtMs, j.lastPositiveAtMs));
        double ageDays = Math.max(0, nowMs - ref) / (double) DAY_MS;
        double base = 0.92 * Math.exp(-ageDays / 45.0) * Math.pow(0.90, Math.max(0, j.useCount - 1));
        base = clamp(base);
        return switch (j.state) {
            case SATURATED -> Math.min(base, 0.15);
            case DORMANT -> Math.min(base, 0.35);
            case REDISCOVERED -> clamp(Math.max(base, Math.min(0.72, base + 0.18)));
            case FORMING -> Math.min(base, 0.88);
            case CANDIDATE -> 0.92;
            case MATURE -> base;
            default -> 0.0;
        };
    }

    double freshness(String id, long nowMs) { return freshness(jokes.get(id), nowMs); }

    /** Returns the best eligible joke for this topic/label, or null when none should be reused. */
    Joke consider(String topicKey, long nowMs) {
        advance(nowMs);
        Joke best = null;
        double bestScore = -1;
        for (Joke j : jokes.values()) {
            if (!matches(j, topicKey)) continue;
            if (j.state == State.REJECTED || j.state == State.DELETED) continue;
            if (isBlocked(j.id, j.label, j.topicKey, j.sourceMemoryIds)) continue;
            if (j.pausedUntilMs > nowMs) continue;
            if (j.state == State.SATURATED) continue;
            if (j.lastUsedAtMs >= 0) {
                long since = nowMs - j.lastUsedAtMs;
                if (j.state == State.CANDIDATE && j.useCount > 0) continue;
                if ((j.state == State.FORMING || j.state == State.MATURE) && since < COOLDOWN_MS) continue;
                if (j.state == State.REDISCOVERED && since < COOLDOWN_MS) continue;
            }
            pruneUses(j, nowMs);
            if (j.recentUses.size() >= 4) { j.state = State.SATURATED; saturatedTransitions++; continue; }
            double fresh = freshness(j, nowMs);
            if (fresh < MIN_FRESHNESS) continue;
            if (j.state == State.DORMANT && lastUsed(j) > 0 && nowMs - lastUsed(j) >= DORMANCY_MS) {
                j.state = State.REDISCOVERED; j.revivalCount++; rediscoveries++;
                fresh = freshness(j, nowMs);
            }
            double score = fresh + (j.state == State.REDISCOVERED ? 0.05 : 0) - 0.02 * j.useCount;
            if (score > bestScore) { bestScore = score; best = j; }
        }
        return best == null ? null : best.copy();
    }

    /** Marks a joke as actually used (call only after it was selected for output). */
    Joke markUsed(String id, long nowMs) {
        Joke j = jokes.get(id);
        if (j == null || j.state == State.REJECTED || j.state == State.DELETED) return null;
        if (isBlocked(j.id, j.label, j.topicKey, j.sourceMemoryIds)) return null;
        if (j.state == State.DORMANT) { j.state = State.REDISCOVERED; j.revivalCount++; rediscoveries++; }
        else if (j.state == State.CANDIDATE) j.state = State.FORMING;
        j.useCount++;
        j.lastUsedAtMs = nowMs;
        j.recentUses.add(nowMs);
        pruneUses(j, nowMs);
        if (j.recentUses.size() >= 4) { j.state = State.SATURATED; saturatedTransitions++; }
        return j.copy();
    }

    /** Feedback transition. NO_RESPONSE is unknown and never positive; EXPLICIT_REJECT is permanent. */
    State feedback(String id, Feedback signal, long nowMs) {
        Joke j = jokes.get(id);
        if (j == null) return null;
        if (j.state == State.REJECTED || j.state == State.DELETED) return j.state;
        if (signal == null || signal == Feedback.NO_RESPONSE) { j.unknownCount++; feedbackUnknown++; return j.state; }
        if (signal == Feedback.EXPLICIT_REJECT) {
            reject(j.id, j.label, j.topicKey, j.sourceMemoryIds, "explicit_reject", nowMs);
            return j.state;
        }
        if (signal == Feedback.EXPLICIT_NEGATIVE) {
            j.negativeCount++;
            j.pausedUntilMs = nowMs + NEGATIVE_PAUSE_MS;
            if (j.state != State.REJECTED && j.state != State.DELETED) j.state = State.DORMANT;
            return j.state;
        }
        j.positiveCount++;
        j.lastPositiveAtMs = nowMs;
        if (j.state == State.CANDIDATE || j.state == State.FORMING) j.state = j.positiveCount >= 2 ? State.MATURE : State.FORMING;
        else if (j.state == State.REDISCOVERED || j.state == State.DORMANT) j.state = j.positiveCount >= 2 ? State.MATURE : State.REDISCOVERED;
        else if (j.state == State.SATURATED) { /* still saturated until rest */ }
        return j.state;
    }

    /** Explicit rejection: persistent, matches label/topic/joke id/aliases; never lifted by cooldown. */
    Rejection reject(String jokeId, String label, String topicKey, List<String> sourceMemoryIds, String reason, long nowMs) {
        if (!blank(jokeId)) { rejectedJokeIds.add(jokeId); Joke j = jokes.get(jokeId); if (j != null) j.state = State.REJECTED; }
        if (!blank(label)) rejectedLabels.add(label.strip());
        if (!blank(topicKey)) rejectedTopics.add(topicKey.strip());
        Rejection r = new Rejection(blank(jokeId) ? "" : jokeId, blank(label) ? "" : label.strip(),
                blank(topicKey) ? "" : topicKey.strip(),
                sourceMemoryIds == null ? List.of() : List.copyOf(sourceMemoryIds), nowMs,
                reason == null ? "explicit_reject" : reason);
        rejections.add(r);
        // also mark every joke that shares the label or topic
        for (Joke j : jokes.values()) {
            if (!blank(label) && j.label.equals(label.strip()) || !blank(topicKey) && j.topicKey.equals(topicKey.strip()))
                if (j.state != State.DELETED) j.state = State.REJECTED;
        }
        return r;
    }

    /** Deletion propagation: removes the source from jokes and tombstones emptied jokes permanently. */
    int deleteSource(String sourceMemoryId, long nowMs) {
        if (blank(sourceMemoryId)) return 0;
        deletedSourceIds.add(sourceMemoryId);
        int changed = 0;
        for (Joke j : jokes.values()) {
            if (j.state == State.DELETED) continue;
            if (j.sourceMemoryIds.remove(sourceMemoryId)) { changed++; if (j.sourceMemoryIds.isEmpty()) deleteJoke(j, nowMs); }
        }
        return changed;
    }

    /** Explicit deletion of all records for a label (used when the backing memory was deleted by any path). */
    void deleteByLabel(String label, long nowMs) {
        if (blank(label)) return;
        deletedLabels.add(label.strip());
        for (Joke j : jokes.values()) if (j.label.equals(label.strip()) && j.state != State.DELETED) deleteJoke(j, nowMs);
    }

    void markDeletedLabel(String label) {
        if (!blank(label)) deletedLabels.add(label.strip());
    }

    private void deleteJoke(Joke j, long nowMs) {
        j.state = State.DELETED;
        deletedJokeIds.add(j.id);
        deletedLabels.add(j.label);
        if (!j.topicKey.isBlank()) deletedTopics.add(j.topicKey);
    }

    boolean matches(Joke j, String topicKey) {
        if (blank(topicKey)) return true;
        return topicKey.equals(j.topicKey) || topicKey.equals(j.label) || topicKey.equals(j.id)
                || (!j.topicKey.isBlank() && j.topicKey.equals(MemoryKeys.workKey(topicKey)));
    }

    static String candidateTemplate(Joke j, int variant) {
        if (j == null) return "";
        String label = j.label.length() > 14 ? j.label.substring(0, 13) + "…" : j.label;
        String[] t = {"「" + label + "」、また出てきたね。", "あの「" + label + "」、ちゃんと覚えてるよ。", "「" + label + "」の話、今日も元気だね。"};
        return t[Math.floorMod(variant, t.length)];
    }

    private static long lastUsed(Joke j) { return j.lastUsedAtMs; }

    private static void pruneUses(Joke j, long nowMs) {
        j.recentUses.removeIf(t -> t > nowMs + 1000 || nowMs - t > 30L * DAY_MS);
    }

    // ------------------------------------------------------------------ compact JSON for derived_memories.text

    static String toJson(Joke j, long nowMs) {
        JSONObject o = new JSONObject();
        try {
            o.put("v", 1).put("id", j.id).put("label", j.label).put("topic", j.topicKey).put("state", j.state.key)
                    .put("sources", new JSONArray(j.sourceMemoryIds)).put("uses", j.useCount)
                    .put("positive", j.positiveCount).put("negative", j.negativeCount).put("unknown", j.unknownCount)
                    .put("createdAt", j.createdAtMs).put("lastUsedAt", j.lastUsedAtMs)
                    .put("lastPositiveAt", j.lastPositiveAtMs).put("pausedUntil", j.pausedUntilMs)
                    .put("revivals", j.revivalCount).put("freshness", Math.round(freshness(j, nowMs) * 1000.0) / 1000.0);
            return o.toString();
        } catch (JSONException impossible) { throw new IllegalStateException(impossible); }
    }

    static Joke fromJson(String raw) {
        if (raw == null || raw.isBlank()) return null;
        try {
            JSONObject o = new JSONObject(raw);
            Joke j = new Joke();
            j.id = o.optString("id", ""); j.label = o.optString("label", ""); j.topicKey = o.optString("topic", "");
            if (j.id.isBlank() || j.label.isBlank()) return null;
            j.state = State.parse(o.optString("state", "candidate"));
            JSONArray src = o.optJSONArray("sources");
            if (src != null) for (int i = 0; i < src.length(); i++) { String s = src.optString(i, ""); if (!s.isBlank()) j.sourceMemoryIds.add(s); }
            j.useCount = o.optInt("uses", 0); j.positiveCount = o.optInt("positive", 0);
            j.negativeCount = o.optInt("negative", 0); j.unknownCount = o.optInt("unknown", 0);
            j.createdAtMs = o.optLong("createdAt", 0); j.lastUsedAtMs = o.optLong("lastUsedAt", -1);
            j.lastPositiveAtMs = o.optLong("lastPositiveAt", -1); j.pausedUntilMs = o.optLong("pausedUntil", -1);
            j.revivalCount = o.optInt("revivals", 0);
            return j;
        } catch (JSONException bad) { return null; }
    }

    static String rejectionToJson(Rejection r) {
        JSONObject o = new JSONObject();
        try {
            o.put("v", 1).put("jokeId", r.jokeId()).put("label", r.label()).put("topic", r.topicKey())
                    .put("sources", new JSONArray(r.sourceMemoryIds())).put("at", r.atMs()).put("reason", r.reason());
            return o.toString();
        } catch (JSONException impossible) { throw new IllegalStateException(impossible); }
    }

    static Rejection rejectionFromJson(String raw) {
        if (raw == null || raw.isBlank()) return null;
        try {
            JSONObject o = new JSONObject(raw);
            List<String> sources = new ArrayList<>();
            JSONArray a = o.optJSONArray("sources");
            if (a != null) for (int i = 0; i < a.length(); i++) { String s = a.optString(i, ""); if (!s.isBlank()) sources.add(s); }
            return new Rejection(o.optString("jokeId", ""), o.optString("label", ""), o.optString("topic", ""),
                    sources, o.optLong("at", 0), o.optString("reason", "explicit_reject"));
        } catch (JSONException bad) { return null; }
    }

    /** Loads persisted state (jokes plus rejections) without counting transitions. */
    void load(Joke j) {
        if (j == null || j.id.isBlank()) return;
        if (isBlocked(j.id, j.label, j.topicKey, j.sourceMemoryIds)) { j.state = State.DELETED; }
        jokes.put(j.id, j);
    }

    void loadRejection(Rejection r) {
        if (r == null) return;
        if (!blank(r.jokeId())) rejectedJokeIds.add(r.jokeId());
        if (!blank(r.label())) rejectedLabels.add(r.label());
        if (!blank(r.topicKey())) rejectedTopics.add(r.topicKey());
        if (!rejections.contains(r)) rejections.add(r);
    }

    void restoreDeletedTerms(Set<String> labels, Set<String> topics) {
        if (labels != null) deletedLabels.addAll(labels);
        if (topics != null) deletedTopics.addAll(topics);
    }

    void clearState() { jokes.clear(); rejectedLabels.clear(); rejectedTopics.clear(); rejectedJokeIds.clear();
        deletedLabels.clear(); deletedTopics.clear(); deletedJokeIds.clear(); deletedSourceIds.clear(); rejections.clear(); }

    private static boolean blank(String s) { return s == null || s.isBlank(); }
    private static double clamp(double v) { return !Double.isFinite(v) ? 0.0 : Math.max(0.0, Math.min(1.0, v)); }
}

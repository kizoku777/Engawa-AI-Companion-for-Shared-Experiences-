package dev.muse.plus;

import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import org.json.JSONArray;
import org.json.JSONObject;

/**
 * Phase 16 persistent humor state (no new DB): rejected topics (no expiry), inside-joke growth state
 * machine (candidate -&gt; forming -&gt; mature -&gt; saturated -&gt; dormant -&gt; rediscovered -&gt;
 * rejected/deleted), explicit-only feedback, source memory ids and recent-use timestamps for duplicate /
 * topic cooldowns. Laughter-only / silence are recorded as unknown and never counted as preference.
 */
final class HumorStateStore {
    static final String KEY = "phase16:humor:state";
    static final int MAX_JOKES = 128;
    static final int MAX_FEEDBACK = 128;
    static final long DAY_MS = 86_400_000L;
    static final String STATE_CANDIDATE = "candidate", STATE_FORMING = "forming", STATE_MATURE = "mature",
            STATE_SATURATED = "saturated", STATE_DORMANT = "dormant", STATE_REDISCOVERED = "rediscovered",
            STATE_REJECTED = "rejected", STATE_DELETED = "deleted";

    private HumorStateStore() {}

    static final class Joke {
        String id = "", topic = "", label = "", sourceMemoryId = "", workKey = "", state = STATE_CANDIDATE;
        int useCount, positiveCount, negativeCount, rejectCount, unknownCount;
        long firstSeenAt, firstUsedAt, lastUsedAt;
        double feedbackEma = 0.5;
        final List<Long> recentUses = new ArrayList<>();
        boolean rejected, deleted;

        JSONObject toJson() {
            try {
                JSONArray uses = new JSONArray();
                for (long t : recentUses) uses.put(t);
                return new JSONObject().put("id", id).put("topic", topic).put("label", label)
                        .put("source_memory_id", sourceMemoryId).put("work_key", workKey).put("state", state)
                        .put("use_count", useCount).put("positive", positiveCount).put("negative", negativeCount)
                        .put("reject", rejectCount).put("unknown", unknownCount)
                        .put("first_seen_at", firstSeenAt).put("first_used_at", firstUsedAt)
                        .put("last_used_at", lastUsedAt).put("feedback_ema", feedbackEma)
                        .put("recent_uses", uses).put("rejected", rejected).put("deleted", deleted);
            } catch (org.json.JSONException impossible) { throw new IllegalStateException(impossible); }
        }

        static Joke fromJson(JSONObject o) {
            Joke j = new Joke();
            if (o == null) return j;
            j.id = o.optString("id", "");
            j.topic = o.optString("topic", "");
            j.label = o.optString("label", "");
            j.sourceMemoryId = o.optString("source_memory_id", "");
            j.workKey = o.optString("work_key", "");
            j.state = o.optString("state", STATE_CANDIDATE);
            j.useCount = o.optInt("use_count", 0);
            j.positiveCount = o.optInt("positive", 0);
            j.negativeCount = o.optInt("negative", 0);
            j.rejectCount = o.optInt("reject", 0);
            j.unknownCount = o.optInt("unknown", 0);
            j.firstSeenAt = o.optLong("first_seen_at", 0L);
            j.firstUsedAt = o.optLong("first_used_at", 0L);
            j.lastUsedAt = o.optLong("last_used_at", 0L);
            j.feedbackEma = o.optDouble("feedback_ema", 0.5);
            JSONArray uses = o.optJSONArray("recent_uses");
            if (uses != null) for (int i = 0; i < uses.length(); i++) j.recentUses.add(uses.optLong(i));
            j.rejected = o.optBoolean("rejected", false);
            j.deleted = o.optBoolean("deleted", false);
            return j;
        }
    }

    record FeedbackEntry(String jokeId, String topic, String signal, long at) {}

    static final class Data {
        final LinkedHashMap<String, Joke> jokes = new LinkedHashMap<>();
        final LinkedHashSet<String> rejectedTopics = new LinkedHashSet<>();
        final LinkedHashSet<String> deletedSources = new LinkedHashSet<>();
        final List<FeedbackEntry> feedback = new ArrayList<>();
        final Map<String, String> rejectAliases = new LinkedHashMap<>();
    }

    static Data load(NarrativeMemory.Persistence p) {
        Data d = new Data();
        if (p == null) return d;
        String raw = null;
        try { raw = p.read(KEY); } catch (RuntimeException ignored) {}
        if (raw == null || raw.isBlank()) return d;
        try {
            JSONObject o = new JSONObject(raw);
            JSONArray js = o.optJSONArray("jokes");
            if (js != null) for (int i = 0; i < js.length(); i++) {
                Joke j = Joke.fromJson(js.optJSONObject(i));
                if (!j.id.isEmpty()) d.jokes.put(j.id, j);
            }
            JSONArray rt = o.optJSONArray("rejected_topics");
            if (rt != null) for (int i = 0; i < rt.length(); i++) {
                String t = rt.optString(i, "").strip();
                if (!t.isEmpty()) d.rejectedTopics.add(t);
            }
            JSONArray ds = o.optJSONArray("deleted_sources");
            if (ds != null) for (int i = 0; i < ds.length(); i++) {
                String s = ds.optString(i, "").strip();
                if (!s.isEmpty()) d.deletedSources.add(s);
            }
            JSONObject ra = o.optJSONObject("reject_aliases");
            if (ra != null) {
                var it = ra.keys();
                while (it.hasNext()) {
                    String k = it.next();
                    String v = ra.optString(k, "");
                    if (!k.isBlank() && !v.isBlank()) d.rejectAliases.put(k, v);
                }
            }
            JSONArray fbs = o.optJSONArray("feedback");
            if (fbs != null) for (int i = 0; i < fbs.length(); i++) {
                JSONObject f = fbs.optJSONObject(i);
                if (f == null) continue;
                d.feedback.add(new FeedbackEntry(f.optString("joke_id", ""), f.optString("topic", ""),
                        f.optString("signal", ""), f.optLong("at", 0L)));
            }
        } catch (Exception corrupt) {
            return new Data();
        }
        return d;
    }

    static void save(NarrativeMemory.Persistence p, Data d) {
        if (p == null || d == null) return;
        try {
            JSONObject o = new JSONObject();
            o.put("v", 1);
            JSONArray js = new JSONArray();
            for (Joke j : d.jokes.values()) js.put(j.toJson());
            o.put("jokes", js);
            o.put("rejected_topics", new JSONArray(d.rejectedTopics));
            o.put("deleted_sources", new JSONArray(d.deletedSources));
            JSONObject ra = new JSONObject();
            for (var e : d.rejectAliases.entrySet()) ra.put(e.getKey(), e.getValue());
            o.put("reject_aliases", ra);
            JSONArray fb = new JSONArray();
            for (FeedbackEntry f : d.feedback) {
                fb.put(new JSONObject().put("joke_id", f.jokeId()).put("topic", f.topic())
                        .put("signal", f.signal()).put("at", f.at()));
            }
            o.put("feedback", fb);
            p.write(KEY, o.toString());
        } catch (Exception ignored) {}
    }

    static Joke recordUse(NarrativeMemory.Persistence p, String jokeId, String topic, String label,
                          String sourceMemoryId, String workKey, long now) {
        if (p == null || jokeId == null || jokeId.isBlank()) return null;
        Data d = load(p);
        Joke j = d.jokes.get(jokeId);
        if (j == null) {
            j = new Joke();
            j.id = jokeId.strip();
            j.firstSeenAt = now;
            d.jokes.put(j.id, j);
        }
        if (j.rejected || j.deleted) return j;
        if (j.topic.isBlank()) j.topic = topic == null ? "" : topic.strip();
        if (j.label.isBlank()) j.label = label == null ? "" : label.strip();
        if (j.sourceMemoryId.isBlank()) j.sourceMemoryId = sourceMemoryId == null ? "" : sourceMemoryId.strip();
        if (j.workKey.isBlank()) j.workKey = workKey == null ? "" : workKey.strip();
        if (j.firstUsedAt == 0L) j.firstUsedAt = now;
        j.lastUsedAt = now;
        j.useCount++;
        j.recentUses.add(now);
        long monthAgo = now - 30L * DAY_MS;
        j.recentUses.removeIf(t -> t < monthAgo);
        transition(j, now);
        trim(d);
        save(p, d);
        return j;
    }

    /** Re-evaluates idle/saturation transitions for a stored joke (e.g. after a long pause). */
    static void refresh(NarrativeMemory.Persistence p, String jokeId, long now) {
        if (p == null || jokeId == null) return;
        Data d = load(p);
        Joke j = d.jokes.get(jokeId);
        if (j == null) return;
        transition(j, now);
        save(p, d);
    }

    static void transition(Joke j, long now) {
        if (j.deleted) { j.state = STATE_DELETED; return; }
        if (j.rejected) { j.state = STATE_REJECTED; return; }
        if (STATE_CANDIDATE.equals(j.state) && j.useCount >= 1) j.state = STATE_FORMING;
        int recent = 0;
        for (long t : j.recentUses) if (now - t <= 30L * DAY_MS) recent++;
        if (j.lastUsedAt > 0 && now - j.lastUsedAt >= 21L * DAY_MS
                && (STATE_MATURE.equals(j.state) || STATE_SATURATED.equals(j.state) || STATE_FORMING.equals(j.state))) {
            j.state = STATE_DORMANT;
            return; // idle jokes rest as dormant until explicit feedback or reuse revives them
        }
        if (j.positiveCount >= 2 && j.useCount >= 3 && j.firstUsedAt > 0 && now - j.firstUsedAt >= 30L * DAY_MS
                && (STATE_FORMING.equals(j.state) || STATE_CANDIDATE.equals(j.state) || STATE_DORMANT.equals(j.state))) {
            j.state = STATE_MATURE;
        }
        if (recent >= 4 && (STATE_FORMING.equals(j.state) || STATE_MATURE.equals(j.state)
                || STATE_REDISCOVERED.equals(j.state))) {
            j.state = STATE_SATURATED;
        }
    }

    /** Only positive/negative/reject change state; anything else is counted as unknown and ignored. */
    static boolean onFeedback(NarrativeMemory.Persistence p, String jokeId, String topic, String signal, long now) {
        if (p == null || jokeId == null || jokeId.isBlank()) return false;
        String s = UnifiedHumorPolicy.Feedback.normalize(signal);
        Data d = load(p);
        Joke j = d.jokes.get(jokeId);
        if (j == null) {
            j = new Joke();
            j.id = jokeId.strip();
            j.topic = topic == null ? "" : topic.strip();
            j.firstSeenAt = now;
            d.jokes.put(j.id, j);
        }
        if (j.deleted) { save(p, d); return false; }
        if ("unknown".equals(s)) {
            j.unknownCount++;
        } else if ("positive".equals(s)) {
            j.positiveCount++;
            j.feedbackEma = Math.round((0.7 * j.feedbackEma + 0.3) * 10000.0) / 10000.0;
            if (STATE_CANDIDATE.equals(j.state)) j.state = STATE_FORMING;
            if (STATE_DORMANT.equals(j.state)) j.state = STATE_REDISCOVERED;
        } else if ("negative".equals(s)) {
            j.negativeCount++;
            j.feedbackEma = Math.round((0.7 * j.feedbackEma) * 10000.0) / 10000.0;
            if (STATE_CANDIDATE.equals(j.state)) j.state = STATE_FORMING;
        } else if ("reject".equals(s)) {
            j.rejectCount++;
            j.rejected = true;
            j.state = STATE_REJECTED;
            String tp = (topic == null || topic.isBlank()) ? j.topic : topic.strip();
            if (!tp.isBlank()) d.rejectedTopics.add(tp);
            recordFeedback(d, j.id, tp, "reject", now);
            save(p, d);
            return true;
        }
        recordFeedback(d, j.id, topic == null ? j.topic : topic.strip(), s, now);
        transition(j, now);
        trim(d);
        save(p, d);
        return !"unknown".equals(s);
    }

    private static void recordFeedback(Data d, String jokeId, String topic, String signal, long now) {
        d.feedback.add(new FeedbackEntry(jokeId == null ? "" : jokeId, topic == null ? "" : topic, signal, now));
        while (d.feedback.size() > MAX_FEEDBACK) d.feedback.remove(0);
    }

    /** Explicit rejection is permanent (no expiry) and applies across aliases. */
    static void onExplicitReject(NarrativeMemory.Persistence p, String jokeId, String topic, List<String> aliases, long now) {
        if (p == null) return;
        Data d = load(p);
        String tp = topic == null ? "" : topic.strip();
        if (!tp.isEmpty()) {
            d.rejectedTopics.add(tp);
            StringBuilder aliasList = new StringBuilder();
            for (String a : aliases == null ? List.<String>of() : aliases) {
                if (a == null || a.strip().length() < 2) continue;
                if (aliasList.length() > 0) aliasList.append('\u0001');
                aliasList.append(a.strip());
            }
            if (aliasList.length() > 0) d.rejectAliases.put(tp, aliasList.toString());
        }
        if (jokeId != null && !jokeId.isBlank()) {
            Joke j = d.jokes.computeIfAbsent(jokeId.strip(), k -> {
                Joke n = new Joke(); n.id = k; n.firstSeenAt = now; return n;
            });
            j.rejectCount++;
            j.rejected = true;
            j.state = STATE_REJECTED;
            if (!tp.isEmpty()) j.topic = tp;
            recordFeedback(d, j.id, tp, "reject", now);
        }
        save(p, d);
    }

    /** Memory deletion: inside jokes sourced from the memory are deleted and never proposed again. */
    static int onMemoryDeleted(NarrativeMemory.Persistence p, String sourceId, String text, long now) {
        if (p == null || sourceId == null || sourceId.isBlank()) return 0;
        Data d = load(p);
        String src = UnifiedMemoryLedger.canonicalSource(sourceId);
        d.deletedSources.add(src);
        int removed = 0;
        String needle = text == null ? "" : text.strip();
        if (needle.length() > 40) needle = needle.substring(0, 40);
        for (Joke j : d.jokes.values()) {
            boolean hit = src.equals(UnifiedMemoryLedger.canonicalSource(j.sourceMemoryId));
            if (!hit && !needle.isEmpty() && needle.length() >= 4) {
                if ((!j.label.isEmpty() && (needle.contains(j.label) || j.label.contains(needle)))
                        || (!j.topic.isEmpty() && needle.contains(j.topic))) hit = true;
            }
            if (hit && !j.deleted) {
                j.deleted = true;
                j.state = STATE_DELETED;
                removed++;
            }
        }
        // Also keep the rejected-like topic out of future candidate templates by tombstoning aliases too.
        save(p, d);
        return removed;
    }

    static int onWorkDeleted(NarrativeMemory.Persistence p, String workKey, String title, long now) {
        if (p == null) return 0;
        Data d = load(p);
        String wk = workKey == null ? "" : workKey.strip();
        String tt = title == null ? "" : title.strip();
        int removed = 0;
        for (Joke j : d.jokes.values()) {
            if (j.deleted) continue;
            if ((!wk.isEmpty() && wk.equals(j.workKey)) || (!tt.isEmpty() && tt.equals(j.workKey))
                    || (!tt.isEmpty() && !j.label.isEmpty() && (tt.contains(j.label) || j.label.contains(tt)))) {
                j.deleted = true;
                j.state = STATE_DELETED;
                removed++;
            }
        }
        save(p, d);
        return removed;
    }

    private static void trim(Data d) {
        while (d.jokes.size() > MAX_JOKES) {
            String drop = null;
            for (Joke j : d.jokes.values()) if (!j.rejected && !j.deleted) { drop = j.id; break; }
            if (drop == null) drop = d.jokes.keySet().iterator().next();
            d.jokes.remove(drop);
        }
        while (d.feedback.size() > MAX_FEEDBACK) d.feedback.remove(0);
    }

    static Map<String, Long> recentUses(NarrativeMemory.Persistence p) {
        Data d = load(p);
        Map<String, Long> out = new LinkedHashMap<>();
        for (Joke j : d.jokes.values()) {
            if (j.rejected || j.deleted) continue;
            if (j.lastUsedAt > 0) out.put("joke:" + j.id, j.lastUsedAt);
            if (!j.topic.isEmpty() && j.lastUsedAt > 0) out.put("topic:" + j.topic, j.lastUsedAt);
        }
        return out;
    }

    static List<UnifiedHumorPolicy.Feedback> feedbackForPolicy(NarrativeMemory.Persistence p) {
        Data d = load(p);
        List<UnifiedHumorPolicy.Feedback> out = new ArrayList<>();
        for (FeedbackEntry f : d.feedback) {
            if ("positive".equals(f.signal()) || "negative".equals(f.signal()) || "reject".equals(f.signal())) {
                out.add(new UnifiedHumorPolicy.Feedback(f.jokeId(), f.topic(), f.signal()));
            }
        }
        for (String t : d.rejectedTopics) out.add(new UnifiedHumorPolicy.Feedback("", t, "reject"));
        return out;
    }

    static List<String> rejectedTopics(NarrativeMemory.Persistence p) {
        Data d = load(p);
        Set<String> out = new LinkedHashSet<>(d.rejectedTopics);
        for (String aliases : d.rejectAliases.values()) {
            for (String a : aliases.split("\u0001")) if (a.strip().length() >= 2) out.add(a.strip());
        }
        return new ArrayList<>(out);
    }

    static Map<String, Joke> jokes(NarrativeMemory.Persistence p) {
        return Collections.unmodifiableMap(new LinkedHashMap<>(load(p).jokes));
    }

    /** Short labels/topics of deleted or permanently rejected jokes for closure checks (never raw memory text). */
    static List<String> deletedTerms(NarrativeMemory.Persistence p) {
        Data d = load(p);
        Set<String> out = new LinkedHashSet<>(d.rejectedTopics);
        for (String aliases : d.rejectAliases.values()) {
            for (String a : aliases.split("\u0001")) if (a.strip().length() >= 2) out.add(a.strip());
        }
        for (Joke j : d.jokes.values()) {
            if (j.deleted) {
                if (j.label.strip().length() >= 2) out.add(j.label.strip());
                if (j.topic.strip().length() >= 2) out.add(j.topic.strip());
            }
            if (j.rejected) {
                if (j.label.strip().length() >= 2) out.add(j.label.strip());
                if (j.topic.strip().length() >= 2) out.add(j.topic.strip());
            }
        }
        return new ArrayList<>(out);
    }

    static String stateOf(NarrativeMemory.Persistence p, String jokeId) {
        Joke j = load(p).jokes.get(jokeId);
        return j == null ? "" : j.state;
    }

    static String summaryJson(NarrativeMemory.Persistence p) {
        Data d = load(p);
        return "{\"jokes\":" + d.jokes.size() + ",\"rejectedTopics\":" + d.rejectedTopics.size()
                + ",\"deletedSources\":" + d.deletedSources.size()
                + ",\"feedback\":" + d.feedback.size() + "}";
    }
}

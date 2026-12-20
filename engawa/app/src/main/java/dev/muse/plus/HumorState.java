package dev.muse.plus;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.function.Supplier;
import org.json.JSONArray;
import org.json.JSONObject;

/**
 * Persistent humor state for the unified integration (opt-in): explicit rejections (never expire),
 * explicit feedback only (laughter-only / silence are unknown and never recorded as positive),
 * per-topic cooldown / usage cap / freshness and identical-text repetition suppression. Stored in the
 * existing narrative table as a small JSON row; no raw deleted text is retained after deletion hooks.
 */
final class HumorState {
    static final String KEY = "unified:humor:state";
    static final long DAY_MS = 86_400_000L;
    static final int TOPIC_COOLDOWN_DAYS = 14;
    static final int USAGE_CAP_30D = 4;
    static final double FRESHNESS_FLOOR = 0.35;

    static final class Use {
        long lastUsedAt, firstUsedAt;
        int useCount;
        final List<Long> recentUses = new ArrayList<>();
        String lastTextHash = "";
        int lastVariant;
    }

    static final class Fb {
        String jokeId = "", topic = "", signal = "";
        long at;
    }

    private final Supplier<NarrativeMemory.Persistence> persistence;
    private final Map<String, Long> rejected = new LinkedHashMap<>();
    private final List<Fb> feedback = new ArrayList<>();
    private final Map<String, Use> uses = new LinkedHashMap<>();
    private final Map<String, String> lastHashByTopic = new LinkedHashMap<>();
    private boolean loaded;

    HumorState(Supplier<NarrativeMemory.Persistence> persistence) { this.persistence = persistence; }

    synchronized void load() {
        if (loaded) return;
        loaded = true;
        try {
            NarrativeMemory.Persistence p = persistence.get();
            String raw = p == null ? null : p.read(KEY);
            if (raw == null || raw.isBlank()) return;
            JSONObject root = new JSONObject(raw);
            JSONObject rej = root.optJSONObject("rejected");
            if (rej != null) { var it = rej.keys(); while (it.hasNext()) { String k = it.next(); rejected.put(k, rej.optLong(k, 0)); } }
            JSONArray fb = root.optJSONArray("feedback");
            if (fb != null) for (int i = 0; i < fb.length(); i++) {
                JSONObject o = fb.optJSONObject(i); if (o == null) continue;
                Fb f = new Fb(); f.jokeId = o.optString("joke_id", ""); f.topic = o.optString("topic", "");
                f.signal = o.optString("signal", ""); f.at = o.optLong("at", 0); feedback.add(f);
            }
            JSONObject us = root.optJSONObject("uses");
            if (us != null) {
                var it = us.keys();
                while (it.hasNext()) {
                    String k = it.next(); JSONObject o = us.optJSONObject(k); if (o == null) continue;
                    Use u = new Use(); u.lastUsedAt = o.optLong("last_used_at", 0); u.firstUsedAt = o.optLong("first_used_at", 0);
                    u.useCount = o.optInt("use_count", 0); u.lastTextHash = o.optString("last_text_hash", "");
                    u.lastVariant = o.optInt("last_variant", 0);
                    JSONArray ra = o.optJSONArray("recent_uses");
                    if (ra != null) for (int i = 0; i < ra.length(); i++) u.recentUses.add(ra.optLong(i, 0));
                    uses.put(k, u);
                }
            }
        } catch (Exception corrupt) {
            rejected.clear(); feedback.clear(); uses.clear();
        }
    }

    synchronized void save() {
        try {
            NarrativeMemory.Persistence p = persistence.get();
            if (p == null) return;
            JSONObject root = new JSONObject().put("version", 1);
            JSONObject rej = new JSONObject();
            for (var e : rejected.entrySet()) rej.put(e.getKey(), e.getValue());
            root.put("rejected", rej);
            JSONArray fb = new JSONArray();
            int skip = Math.max(0, feedback.size() - 200);
            for (int i = 0; i < feedback.size(); i++) {
                if (i < skip) continue;
                Fb f = feedback.get(i);
                fb.put(new JSONObject().put("joke_id", f.jokeId).put("topic", f.topic).put("signal", f.signal).put("at", f.at));
            }
            root.put("feedback", fb);
            JSONObject us = new JSONObject();
            for (var e : uses.entrySet()) {
                Use u = e.getValue();
                JSONArray ra = new JSONArray(); for (long t : u.recentUses) ra.put(t);
                us.put(e.getKey(), new JSONObject().put("last_used_at", u.lastUsedAt).put("first_used_at", u.firstUsedAt)
                        .put("use_count", u.useCount).put("last_text_hash", u.lastTextHash).put("last_variant", u.lastVariant)
                        .put("recent_uses", ra));
            }
            root.put("uses", us);
            p.write(KEY, root.toString());
        } catch (Exception ignored) {}
    }

    synchronized void reject(String jokeId, String topic, List<String> aliases, long now) {
        load();
        if (jokeId != null && !jokeId.isBlank()) rejected.put("joke:" + jokeId, now);
        if (topic != null && !topic.isBlank()) rejected.put("topic:" + topic.strip(), now);
        if (aliases != null) for (String a : aliases) if (a != null && !a.isBlank()) rejected.put("alias:" + a.strip(), now);
        save();
    }

    /** Only explicit positive / negative / reject are accepted; laughter_only/silence/unknown are ignored. */
    synchronized boolean feedback(String jokeId, String topic, String signal, long now) {
        load();
        if (!"positive".equals(signal) && !"negative".equals(signal) && !"reject".equals(signal)) return false;
        Fb f = new Fb(); f.jokeId = jokeId == null ? "" : jokeId; f.topic = topic == null ? "" : topic.strip();
        f.signal = signal; f.at = now; feedback.add(f);
        if ("reject".equals(signal)) reject(jokeId, topic, List.of(), now);
        if ("negative".equals(signal) && !f.topic.isBlank()) {
            int negatives = 0;
            for (Fb x : feedback) if ("negative".equals(x.signal) && f.topic.equals(x.topic)) negatives++;
            if (negatives >= 2) rejected.put("topic:" + f.topic, now);
        }
        save();
        return true;
    }

    synchronized boolean isRejected(String topic, String jokeId) {
        load();
        if (jokeId != null && !jokeId.isBlank() && rejected.containsKey("joke:" + jokeId)) return true;
        return topic != null && rejected.containsKey("topic:" + topic.strip());
    }

    synchronized List<String> rejectedTopics() {
        load();
        List<String> out = new ArrayList<>();
        for (String k : rejected.keySet()) {
            if (k.startsWith("topic:")) out.add(k.substring("topic:".length()));
            else if (k.startsWith("alias:")) out.add(k.substring("alias:".length()));
        }
        return out;
    }

    synchronized List<UnifiedHumorPolicy.Feedback> feedbackHistory() {
        load();
        List<UnifiedHumorPolicy.Feedback> out = new ArrayList<>();
        for (Fb f : feedback) out.add(new UnifiedHumorPolicy.Feedback(
                f.jokeId.startsWith("joke:") ? f.jokeId.substring(5) : f.jokeId, f.topic, f.signal));
        return out;
    }

    static double freshness(Use u, long now) {
        if (u == null || u.lastUsedAt <= 0) return 0.92;
        double idle = Math.max(0, now - u.lastUsedAt) / (double) DAY_MS;
        int recent = 0;
        for (long t : u.recentUses) if (now - t <= 30 * DAY_MS) recent++;
        double repeatPenalty = Math.min(0.85, 0.16 * Math.max(0, u.useCount - 1) + 0.16 * recent);
        double staleness = 0.15 * Math.exp(-idle / 21.0);
        return Math.max(0.0, Math.min(1.0, Math.max(0.08, 0.95 - repeatPenalty - staleness)));
    }

    synchronized boolean cooldownAllows(String topic, String jokeId, long now) {
        load();
        if (isRejected(topic, jokeId)) return false;
        String key = topic == null ? "" : topic.strip();
        if (key.isEmpty()) return true;
        Use u = uses.get(key);
        if (u == null) return true;
        if (u.lastUsedAt > 0 && now - u.lastUsedAt < TOPIC_COOLDOWN_DAYS * DAY_MS) return false;
        int recent = 0;
        for (long t : u.recentUses) if (now - t <= 30 * DAY_MS) recent++;
        if (recent >= USAGE_CAP_30D) return false;
        return freshness(u, now) >= FRESHNESS_FLOOR;
    }

    synchronized boolean textAllowed(String topic, String text, long now) {
        load();
        String h = MemoryLedger.textHash16(text == null ? "" : text);
        for (Use u : uses.values()) if (h.equals(u.lastTextHash) && u.lastUsedAt > 0
                && now - u.lastUsedAt < TOPIC_COOLDOWN_DAYS * DAY_MS) return false;
        return true;
    }

    synchronized void noteUsed(String topic, String text, long now) {
        load();
        String key = topic == null || topic.isBlank() ? "_general" : topic.strip();
        Use u = uses.computeIfAbsent(key, k -> new Use());
        if (u.firstUsedAt == 0) u.firstUsedAt = now;
        u.useCount++;
        u.lastUsedAt = now;
        u.lastTextHash = MemoryLedger.textHash16(text == null ? "" : text);
        u.lastVariant++;
        u.recentUses.add(now);
        u.recentUses.removeIf(t -> now - t > 60 * DAY_MS);
        while (u.recentUses.size() > 64) u.recentUses.remove(0);
        save();
    }

    /** Deletion hook: removes recent text/topic entries that contain deleted text (no resurrection/reuse). */
    synchronized int forgetText(String deletedText) {
        load();
        if (deletedText == null || deletedText.isBlank()) return 0;
        int removed = 0;
        String needle = deletedText.strip();
        for (var it = rejected.entrySet().iterator(); it.hasNext(); ) {
            String k = it.next().getKey();
            if (k.startsWith("topic:") || k.startsWith("alias:")) {
                String term = k.substring(k.indexOf(':') + 1);
                if (!term.isBlank() && (needle.contains(term) || term.contains(needle))) { it.remove(); removed++; }
            }
        }
        for (var it = uses.entrySet().iterator(); it.hasNext(); ) {
            var e = it.next();
            if (e.getKey().length() >= 2 && needle.contains(e.getKey())) { it.remove(); removed++; }
        }
        for (var it = feedback.iterator(); it.hasNext(); ) {
            Fb f = it.next();
            boolean hit = (!f.topic.isBlank() && (f.topic.contains(needle) || needle.contains(f.topic)))
                    || (!f.jokeId.isBlank() && (f.jokeId.contains(needle) || needle.contains(f.jokeId)));
            if (hit) { it.remove(); removed++; }
        }
        for (var it = rejected.entrySet().iterator(); it.hasNext(); ) {
            String k = it.next().getKey();
            if (k.startsWith("joke:")) {
                String term = k.substring("joke:".length());
                if (!term.isBlank() && (needle.contains(term) || term.contains(needle) || needle.length() >= 2)) { it.remove(); removed++; }
            }
        }
        if (removed > 0) save();
        return removed;
    }

    static void forgetStoredText(NarrativeMemory.Persistence p, String deletedText) {
        if (p == null || deletedText == null || deletedText.isBlank()) return;
        try {
            if (p.read(KEY) == null) return;
            HumorState s = new HumorState(() -> p);
            s.forgetText(deletedText);
        } catch (RuntimeException ignored) {}
    }

    synchronized int rejectedCount() { load(); return rejected.size(); }
    synchronized int feedbackCount() { load(); return feedback.size(); }
}

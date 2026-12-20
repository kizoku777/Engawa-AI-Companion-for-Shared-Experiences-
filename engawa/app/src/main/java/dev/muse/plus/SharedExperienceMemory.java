package dev.muse.plus;

import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import org.json.JSONObject;

/**
 * Phase 18 structured shared-experience memory built on the canonical schema v6 tables.
 *
 * <p>Every record is an {@code entries} row with a stable {@code work_key}, an event key whose prefix
 * encodes the experience category ({@code shared:<code>:<eventId>}), optional live {@code source_ids},
 * importance/confidence and the real occurrence time. Predictions, prediction results, jokes and character
 * opinions additionally write source-linked {@code derived_memories} rows so deletion cascades and
 * provenance checks are exercised on the same tables as the rest of memory. Nothing is sent to an API or
 * model here; uncertain memories are rendered with explicit hedges and low-confidence statements are never
 * promoted to asserted facts.</p>
 */
final class SharedExperienceMemory {
    static final String EVENT_PREFIX = "shared:";
    static final int MAX_BODY_CHARS = 600;
    static final int MAX_CONTEXT_ITEM_CHARS = 160;

    enum Kind {
        WATCHED_VIDEO("video", "動画"),
        WATCHED_ANIME("anime", "アニメ"),
        WEB_FINDING("web", "Web"),
        GAME_SUCCESS("game_success", "ゲーム成功"),
        GAME_FAILURE("game_failure", "ゲーム失敗"),
        GAME_COMEBACK("game_comeback", "ゲーム逆転勝利"),
        PREDICTION("prediction", "予想"),
        PREDICTION_OUTCOME("prediction_outcome", "予想結果"),
        SHARED_JOKE("joke", "冗談"),
        CHARACTER_OPINION("opinion", "意見"),
        // Phase 17 observation categories: same canonical class, event-key prefixes and v6 tables (no parallel memory).
        CONVERSATION("conversation", "会話"),
        READING("reading", "読書・勉強"),
        GAME_STREAM("game_stream", "ゲーム実況");

        final String code, label;
        Kind(String code, String label) { this.code = code; this.label = label; }
        String eventPrefix() { return EVENT_PREFIX + code + ":"; }
    }

    enum GameOutcome { SUCCESS, FAILURE, COMEBACK }

    record Stored(long id, Kind kind, String workKey, String eventKey, String body, String detail,
                  String source, int weight, int confidence, int pinned, int archived,
                  List<String> sourceIds, long updatedAt) {
        String entrySourceId() { return "entry:" + id; }
        boolean uncertain() { return confidence < 55; }
    }

    record Recalled(Stored memory, double score, String uncertaintyPhrase, String citation) {
        String rendered() {
            return "[" + memory.kind().label + "] " + uncertaintyPhrase
                    + clip(Rules.redact(memory.body()), MAX_CONTEXT_ITEM_CHARS) + " " + citation;
        }
    }

    record PromptContext(String text, int tokens, List<String> citedMemoryIds, List<Recalled> memories) {}

    private SharedExperienceMemory() {}

    // ------------------------------------------------------------------ stable keys / classification

    static String eventIdFrom(String raw) {
        if (raw == null) return "";
        String s = raw.strip().replaceAll("[^\\p{L}\\p{N}_:.-]+", "_");
        if (s.length() > 80) s = s.substring(0, 80);
        return s;
    }

    static String eventKey(Kind kind, String eventId) {
        if (kind == null) return "";
        String id = eventIdFrom(eventId);
        if (id.isEmpty()) id = shortHash(kind.code + "|" + eventId);
        return kind.eventPrefix() + id;
    }

    static Kind kindOfEventKey(String key) {
        if (key == null || !key.startsWith(EVENT_PREFIX)) return null;
        for (Kind k : Kind.values()) if (key.startsWith(k.eventPrefix())) return k;
        return null;
    }

    static String entryKind(Kind kind) {
        if (kind == Kind.PREDICTION) return "open";
        if (kind == Kind.CHARACTER_OPINION) return "long";
        return "episode";
    }

    static String uncertaintyPhrase(int confidence) {
        if (confidence >= 80) return "";
        if (confidence >= 55) return "おそらく ";
        return "はっきりしないが（推測） ";
    }

    // ------------------------------------------------------------------ recording

    /**
     * Records a structured shared experience. Duplicate active event keys are idempotent (existing id is
     * returned instead of appending a log line). Invalid sources/kinds fail closed with -1.
     */
    static long record(Store store, Kind kind, String workTitle, String eventId, String summary, String detail,
                       int importance, int confidence, boolean userShared, long occurredAt, List<String> sourceIds) {
        if (store == null || kind == null || summary == null || summary.isBlank()) return -1;
        try {
            List<String> sources = MemoryKeys.normalizeSourceIds(sourceIds == null ? List.of() : sourceIds);
            String safeSummary = clip(Rules.redact(summary.strip().replaceAll("\\s+", " ")), 240);
            String safeDetail = detail == null ? "" : clip(Rules.redact(detail.strip().replaceAll("\\s+", " ")), 320);
            if (safeSummary.isEmpty()) return -1;
            String key = eventKey(kind, eventId == null || eventId.isBlank()
                    ? shortHash((workTitle == null ? "" : workTitle) + "|" + safeSummary) : eventId);
            long existing = findByEventKey(store, key);
            if (existing > 0) return existing;
            String body = "[" + kind.label + "] " + safeSummary + (safeDetail.isEmpty() ? "" : " / " + safeDetail);
            if (body.length() > MAX_BODY_CHARS) body = body.substring(0, MAX_BODY_CHARS - 1) + "…";
            String source = userShared ? "user" : "ai";
            int w = Math.max(1, Math.min(5, importance));
            int c = Math.max(0, Math.min(100, confidence));
            return store.addDetailedAt(occurredAt, entryKind(kind), body, source, w, c,
                    workTitle == null ? "" : workTitle, key, sources, false);
        } catch (RuntimeException bad) {
            return -1;
        }
    }

    static long recordWatchedVideo(Store store, String workTitle, String eventId, String summary, String detail,
                                   int importance, int confidence, boolean userShared, long occurredAt, List<String> sourceIds) {
        return record(store, Kind.WATCHED_VIDEO, workTitle, eventId, summary, detail, importance, confidence,
                userShared, occurredAt, sourceIds);
    }

    static long recordWatchedAnime(Store store, String workTitle, String eventId, String summary, String detail,
                                   int importance, int confidence, boolean userShared, long occurredAt, List<String> sourceIds) {
        return record(store, Kind.WATCHED_ANIME, workTitle, eventId, summary, detail, importance, confidence,
                userShared, occurredAt, sourceIds);
    }

    static long recordWebFinding(Store store, String workTitle, String eventId, String summary, String detail,
                                 int importance, int confidence, boolean userShared, long occurredAt, List<String> sourceIds) {
        return record(store, Kind.WEB_FINDING, workTitle, eventId, summary, detail, importance, confidence,
                userShared, occurredAt, sourceIds);
    }

    static long recordGameMoment(Store store, GameOutcome outcome, String workTitle, String eventId, String summary,
                                 String detail, int importance, int confidence, boolean userShared, long occurredAt,
                                 List<String> sourceIds) {
        Kind kind = outcome == GameOutcome.SUCCESS ? Kind.GAME_SUCCESS
                : outcome == GameOutcome.COMEBACK ? Kind.GAME_COMEBACK : Kind.GAME_FAILURE;
        return record(store, kind, workTitle, eventId, summary, detail, importance, confidence,
                userShared, occurredAt, sourceIds);
    }

    static long recordPrediction(Store store, String workTitle, String predictionId, String statement,
                                 double probability, int confidence, boolean userShared, long occurredAt,
                                 List<String> sourceIds) {
        if (statement == null || statement.isBlank()) return -1;
        String detail = "確率 " + Math.round(Math.max(0, Math.min(1, probability)) * 100) + "%";
        return record(store, Kind.PREDICTION, workTitle, "prediction:" + predictionId, statement, detail,
                4, confidence, userShared, occurredAt, sourceIds);
    }

    /**
     * Records a prediction outcome and links it back to the original prediction entry through a
     * {@code prediction_result} derived row. An unknown/deleted prediction id fails closed.
     */
    static long recordPredictionOutcome(Store store, String workTitle, long predictionEntryId, String outcomeId,
                                        String outcomeSummary, boolean hit, int confidence, boolean userShared,
                                        long occurredAt, List<String> sourceIds) {
        if (store == null || predictionEntryId <= 0 || outcomeSummary == null || outcomeSummary.isBlank()) return -1;
        if (store.memoryRow(predictionEntryId) == null) return -1;
        try {
            List<String> supplied = MemoryKeys.normalizeSourceIds(sourceIds == null ? List.of() : sourceIds);
            List<String> sources = new ArrayList<>(supplied);
            String predictionSource = "entry:" + predictionEntryId;
            if (!sources.contains(predictionSource)) sources.add(predictionSource);
            String summary = (hit ? "予想的中: " : "予想外れ: ") + outcomeSummary.strip();
            long id = record(store, Kind.PREDICTION_OUTCOME, workTitle, "outcome:" + (outcomeId == null ? "" : outcomeId),
                    summary, hit ? "当たった" : "外れた", 4, confidence, userShared, occurredAt, sources);
            if (id <= 0) return -1;
            List<String> derivedSources = new ArrayList<>();
            derivedSources.add("entry:" + id);
            derivedSources.add(predictionSource);
            for (String s : supplied) if (!derivedSources.contains(s)) derivedSources.add(s);
            long gen = store.deletionGeneration();
            JSONObject data = new JSONObject().put("prediction_entry_id", predictionEntryId).put("hit", hit);
            long derived = store.addDerivedWithData(gen, "prediction_result", "memory", workTitle == null ? "" : workTitle,
                    summary, derivedSources, data);
            if (derived <= 0) {
                try { store.delete(id); } catch (RuntimeException ignored) {}
                return -1;
            }
            return id;
        } catch (RuntimeException | org.json.JSONException bad) {
            return -1;
        }
    }

    static long recordSharedJoke(Store store, String workTitle, String jokeId, String label, String topic,
                                 String text, int importance, int confidence, boolean userShared, long occurredAt,
                                 List<String> sourceIds) {
        if (text == null || text.isBlank()) return -1;
        String summary = (label == null || label.isBlank() ? "冗談" : label.strip()) + ": " + text.strip();
        try {
            List<String> supplied = MemoryKeys.normalizeSourceIds(sourceIds == null ? List.of() : sourceIds);
            long id = record(store, Kind.SHARED_JOKE, workTitle, "joke:" + (jokeId == null ? "" : jokeId),
                    summary, "", importance, confidence, userShared, occurredAt, supplied);
            if (id <= 0) return -1;
            List<String> derivedSources = new ArrayList<>();
            derivedSources.add("entry:" + id);
            for (String s : supplied) if (!derivedSources.contains(s)) derivedSources.add(s);
            JSONObject data = new JSONObject().put("joke_id", jokeId == null ? "" : jokeId)
                    .put("label", label == null ? "" : label).put("topic", topic == null ? "" : topic);
            long gen = store.deletionGeneration();
            store.addDerivedWithData(gen, "inside_joke", "memory", workTitle == null ? "" : workTitle,
                    summary, derivedSources, data);
            return id;
        } catch (RuntimeException | org.json.JSONException bad) {
            return -1;
        }
    }

    /**
     * Records a grounded character opinion (and optional previous opinion) with required live evidence
     * sources. The primary entry and the {@code character_opinion} derived row are removed together with
     * evidence deletion. No opinion is recorded without at least one source.
     */
    static long recordCharacterOpinion(Store store, String workTitle, String topic, String opinion,
                                       String previousOpinion, int confidence, long occurredAt,
                                       List<String> evidenceSourceIds) {
        if (store == null || topic == null || topic.isBlank() || opinion == null || opinion.isBlank()) return -1;
        if (evidenceSourceIds == null || evidenceSourceIds.isEmpty()) return -1;
        try {
            List<String> supplied = MemoryKeys.normalizeSourceIds(evidenceSourceIds);
            if (supplied.isEmpty()) return -1;
            String summary = topic.strip() + ": " + opinion.strip();
            String detail = previousOpinion == null || previousOpinion.isBlank() ? "" : "以前: " + previousOpinion.strip();
            long id = record(store, Kind.CHARACTER_OPINION, workTitle,
                    "opinion:" + topic.strip() + ":" + occurredAt, summary, detail, 4, confidence, true,
                    occurredAt, supplied);
            if (id <= 0) return -1;
            List<String> derivedSources = new ArrayList<>();
            derivedSources.add("entry:" + id);
            for (String s : supplied) if (!derivedSources.contains(s)) derivedSources.add(s);
            JSONObject data = new JSONObject().put("topic", topic.strip())
                    .put("previous", previousOpinion == null ? "" : previousOpinion.strip());
            long gen = store.deletionGeneration();
            long derived = store.addDerivedWithData(gen, "character_opinion", "memory",
                    workTitle == null ? "" : workTitle, summary, derivedSources, data);
            if (derived <= 0) {
                try { store.delete(id); } catch (RuntimeException ignored) {}
                return -1;
            }
            return id;
        } catch (RuntimeException | org.json.JSONException bad) {
            return -1;
        }
    }

    /** Most recent stored opinion text for a topic (empty when none), used to show opinion change. */
    static Stored latestOpinion(Store store, String workTitle, String topic) {
        List<Recalled> recent = recent(store, Kind.CHARACTER_OPINION, workTitle, System.currentTimeMillis(), 16);
        for (Recalled r : recent) {
            if (r.memory().body().contains(topic == null ? "" : topic.strip())) return r.memory();
        }
        return null;
    }

    // ------------------------------------------------------------------ retrieval

    static List<Recalled> recall(Store store, String query, String workTitle, long now, int limit) {
        if (store == null || limit <= 0) return List.of();
        if (store.hasPendingDeletions()) return List.of();
        String rawQ = query == null ? "" : query.strip();
        String work = workTitle == null ? "" : workTitle.strip();
        String q = stripKnownTitles(store, rawQ, work);
        if (q.isBlank()) q = rawQ;
        List<SqliteMemorySearch.Hit> hits;
        try {
            hits = store.searchMemories(q, new SqliteMemorySearch.Filter(work, "", 0L, Long.MAX_VALUE, 0, ""),
                    Math.max(limit * 4, 16), true);
        } catch (RuntimeException ignored) { return List.of(); }
        List<Recalled> out = new ArrayList<>();
        List<Long> cited = new ArrayList<>();
        for (SqliteMemorySearch.Hit hit : hits) {
            if (out.size() >= limit) break;
            Stored s = fromDoc(hit.doc());
            if (s == null) continue;
            out.add(new Recalled(s, hit.score(), uncertaintyPhrase(s.confidence()), "[出典: entry:" + s.id() + "]"));
            cited.add(s.id());
        }
        if (!cited.isEmpty()) { try { store.noteRetrievals(cited, now); } catch (RuntimeException ignored) {} }
        return out;
    }

    /**
     * Removes work titles already known to the memory store (including the caller-supplied current work)
     * from a natural query so the work-name tokens do not dilute the abstention coverage floor, while a
     * query mentioning a title without passing the work filter still finds the matching body.
     */
    static String stripKnownTitles(Store store, String query, String workTitle) {
        if (query == null) return "";
        String stripped = query.strip();
        if (workTitle != null && !workTitle.isBlank()) stripped = stripped.replace(workTitle.strip(), " ");
        if (store != null) {
            try (Cursor c = store.getReadableDatabase().rawQuery(
                    "SELECT DISTINCT work_key FROM entries WHERE work_key<>''", null)) {
                while (c.moveToNext()) {
                    String title = c.getString(0);
                    if (title != null && title.strip().length() >= 2) {
                        stripped = stripped.replace(title.strip(), " ");
                    }
                }
            } catch (RuntimeException ignored) {}
        }
        stripped = stripped.replaceAll("\\s+", " ").strip();
        return stripped.isEmpty() ? query.strip() : stripped;
    }

    static List<Recalled> recent(Store store, Kind kind, String workTitle, long now, int limit) {
        if (store == null || kind == null || limit <= 0) return List.of();
        if (store.hasPendingDeletions()) return List.of();
        String work = workTitle == null ? "" : workTitle.strip();
        List<SqliteMemorySearch.Hit> hits;
        try {
            hits = store.searchMemories("", new SqliteMemorySearch.Filter(work, "", 0L, Long.MAX_VALUE, 0, ""),
                    Math.max(limit * 6, 32), true);
        } catch (RuntimeException ignored) { return List.of(); }
        List<SqliteMemorySearch.Hit> filtered = new ArrayList<>();
        for (SqliteMemorySearch.Hit h : hits) if (h.doc().eventKey != null && h.doc().eventKey.startsWith(kind.eventPrefix())) filtered.add(h);
        filtered.sort((a, b) -> Long.compare(b.doc().updated, a.doc().updated));
        List<Recalled> out = new ArrayList<>();
        for (int i = 0; i < filtered.size() && out.size() < limit; i++) {
            SqliteMemorySearch.Hit h = filtered.get(i);
            Stored s = fromDoc(h.doc());
            if (s == null) continue;
            out.add(new Recalled(s, h.score(), uncertaintyPhrase(s.confidence()), "[出典: entry:" + s.id() + "]"));
        }
        return out;
    }

    static PromptContext context(Store store, String query, String workTitle, long now, int maxItems, int maxTokens) {
        int items = Math.max(1, maxItems);
        // Fetch a wider window so near-duplicate hits can be collapsed without leaving the
        // context short when distinct memories are available further down the ranked list.
        List<Recalled> recall = recall(store, query, workTitle, now, Math.max(items * 3, items + 4));
        return assembleContext(recall, items, maxTokens);
    }

    /**
     * Pure prompt-context assembly (no store, no API): collapses near-duplicate memories by live
     * event key or normalized body, keeps citations unique, and packs whole rendered lines while
     * the token estimate stays inside the budget. If even the first line exceeds the budget, it is
     * clipped to fit (never returned empty when recall had a usable hit, and never cut mid-line
     * without an explicit ellipsis).
     */
    static PromptContext assembleContext(List<Recalled> recalled, int maxItems, int maxTokens) {
        List<Recalled> source = recalled == null ? List.of() : recalled;
        int items = Math.max(1, maxItems);
        int limitTokens = Math.max(16, maxTokens);
        StringBuilder b = new StringBuilder();
        List<String> ids = new ArrayList<>();
        List<Recalled> used = new ArrayList<>();
        LinkedHashSet<String> seenEvents = new LinkedHashSet<>();
        LinkedHashSet<String> seenBodies = new LinkedHashSet<>();
        LinkedHashSet<String> seenCitations = new LinkedHashSet<>();
        Recalled firstUsable = null;
        for (Recalled r : source) {
            if (r == null || r.memory() == null) continue;
            if (firstUsable == null) firstUsable = r;
            if (used.size() >= items) break;
            String eventKey = r.memory().eventKey() == null ? "" : r.memory().eventKey().strip();
            if (!eventKey.isEmpty() && !seenEvents.add(eventKey)) continue;
            String body = normalizeBody(r.memory().body());
            if (!body.isEmpty() && !seenBodies.add(body)) continue;
            if (!seenCitations.add(r.citation())) continue;
            String line = "- " + r.rendered();
            String candidate = b.length() == 0 ? line : b + "\n" + line;
            if (CallBudget.estimateTokens(candidate) > limitTokens) continue;
            b.setLength(0);
            b.append(candidate);
            ids.add(r.citation());
            used.add(r);
        }
        if (used.isEmpty() && firstUsable != null) {
            String clipped = clipToTokens("- " + firstUsable.rendered(), limitTokens);
            if (!clipped.isEmpty()) {
                b.append(clipped);
                ids.add(firstUsable.citation());
                used.add(firstUsable);
            }
        }
        String text = b.toString();
        return new PromptContext(text, CallBudget.estimateTokens(text), List.copyOf(ids), List.copyOf(used));
    }

    private static String normalizeBody(String body) {
        if (body == null) return "";
        return Rules.redact(body).toLowerCase(Locale.ROOT)
                .replaceAll("[\\s\\p{Punct}、。，．・！？「」『』（）【】…]+", "");
    }

    private static String clipToTokens(String line, int limitTokens) {
        if (line == null || line.isEmpty()) return "";
        if (CallBudget.estimateTokens(line) <= limitTokens) return line;
        int lo = 0, hi = line.length();
        while (lo < hi) {
            int mid = (lo + hi + 1) >>> 1;
            if (CallBudget.estimateTokens(line.substring(0, mid)) <= limitTokens) lo = mid;
            else hi = mid - 1;
        }
        String cut = line.substring(0, lo);
        while (!cut.isEmpty() && CallBudget.estimateTokens(cut + "…") > limitTokens) {
            cut = cut.substring(0, cut.length() - 1);
        }
        return cut.isEmpty() ? "" : cut + "…";
    }

    static PromptContext context(Store store, String query, String workTitle, long now) {
        return context(store, query, workTitle, now, 3, 240);
    }

    static String promptContext(Store store, String query, String workTitle, long now, int maxItems, int maxTokens) {
        return context(store, query, workTitle, now, maxItems, maxTokens).text();
    }

    static Stored fromDoc(SqliteMemorySearch.Doc d) {
        if (d == null) return null;
        Kind k = kindOfEventKey(d.eventKey);
        if (k == null) return null;
        List<String> sources = MemoryKeys.parseSourceIds(d.sourceIds);
        String body = d.body == null ? "" : d.body;
        return new Stored(d.id, k, d.workKey == null ? "" : d.workKey, d.eventKey == null ? "" : d.eventKey,
                body, "", d.source == null ? "" : d.source, d.weight, d.confidence, d.pinned, d.archived,
                List.copyOf(sources), d.updated);
    }

    // ------------------------------------------------------------------ maintenance

    /**
     * Explicit maintenance entry (not auto-scheduled, no new user setting): archives low-value rows
     * softly via schema v6 retention. Pinned rows are protected; explicit delete still wins.
     */
    static int consolidate(Store store, long now, MemoryRetention.Policy policy) {
        if (store == null) return 0;
        MemoryRetention.Policy p = policy == null ? MemoryRetention.Policy.ADAPTIVE : policy;
        return store.applyRetention(p, now, 200, 30);
    }

    static long findByEventKey(Store store, String eventKey) {
        if (store == null || eventKey == null || eventKey.isBlank()) return -1;
        try (Cursor c = store.getReadableDatabase().query("entries", new String[]{"id"},
                "event_key=? AND kind NOT IN ('chat','log','feedback') AND disabled=0 AND archived=0",
                new String[]{eventKey}, null, null, "id ASC", "1")) {
            return c.moveToFirst() ? c.getLong(0) : -1;
        } catch (RuntimeException ignored) { return -1; }
    }

    private static String shortHash(String raw) {
        try {
            MessageDigest md = MessageDigest.getInstance("SHA-256");
            byte[] out = md.digest((raw == null ? "" : raw).getBytes(StandardCharsets.UTF_8));
            StringBuilder b = new StringBuilder();
            for (int i = 0; i < 6 && i < out.length; i++) b.append(String.format(Locale.ROOT, "%02x", out[i] & 0xff));
            return b.toString();
        } catch (Exception impossible) { throw new IllegalStateException(impossible); }
    }

    private static String clip(String s, int max) {
        if (s == null) return "";
        String t = s.strip().replaceAll("\\s+", " ");
        return t.length() <= max ? t : t.substring(0, Math.max(0, max - 1)) + "…";
    }
}

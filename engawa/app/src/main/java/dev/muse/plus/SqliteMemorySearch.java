package dev.muse.plus;

import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import org.json.JSONObject;

/**
 * SQLite-backed memory search with bounded candidate retrieval and optional lightweight rescoring.
 * No large model, network call or unbounded in-memory corpus is used; only the query candidates
 * (at most {@link #CANDIDATE_LIMIT}) are materialized in Java for exact BM25 + importance/recency
 * ranking. Deletion is synchronous with the {@code entries} row and its postings.
 */
final class SqliteMemorySearch {
    static final int CANDIDATE_LIMIT = 2000;
    /**
     * Phase 18 abstention floor: a document must cover at least this share (by weighted query-term
     * count) of the coverage terms (pure Han/Latin/digit terms; Han unigrams count half; Hiragana-only
     * queries fall back to all terms). Unknown
     * natural-language questions that only share particles/noise are rejected instead of returning the
     * least-unrelated memory. Tuned on synthetic natural Japanese questions; see FAILURE_CASES.json.
     */
    static final double MIN_COVERAGE = 0.45;

    private SqliteMemorySearch() {}

    record Filter(String workKey, String eventKey, long fromMs, long toMs, int minWeight, String kind) {
        static Filter all() { return new Filter("", "", 0L, Long.MAX_VALUE, 0, ""); }
        boolean accepts(Doc d) {
            if (d.disabled != 0 || d.archived != 0) return false;
            if (d.kind.equals("chat") || d.kind.equals("log") || d.kind.equals("feedback")) return false;
            if (!workKey.isBlank() && !MemoryKeys.workKey(workKey).equals(d.workKey)) return false;
            if (!eventKey.isBlank() && !eventKey.equals(d.eventKey)) return false;
            if (fromMs > 0 && d.updated < fromMs) return false;
            if (toMs > 0 && toMs < Long.MAX_VALUE && d.updated > toMs) return false;
            if (minWeight > 0 && d.weight < minWeight) return false;
            return kind.isBlank() || kind.equals(d.kind);
        }
    }

    static final class Doc {
        long id;
        String kind = "", body = "", source = "", workKey = "", eventKey = "", sourceIds = "[]";
        int weight = 3, confidence = 100, disabled = 0, archived = 0, pinned = 0, retrievalCount = 0, length = 0;
        long updated = 0, lastRetrievedAt = 0;

        JSONObject toJson() {
            JSONObject row = new JSONObject();
            try {
                row.put("id", id).put("kind", kind).put("body", body).put("source", source)
                        .put("weight", weight).put("updated", updated).put("confidence", confidence)
                        .put("disabled", disabled).put("archived", archived).put("work_key", workKey)
                        .put("event_key", eventKey).put("source_ids", sourceIds).put("pinned", pinned)
                        .put("retrieval_count", retrievalCount).put("last_retrieved_at", lastRetrievedAt);
            } catch (org.json.JSONException impossible) { throw new IllegalStateException(impossible); }
            return row;
        }
    }

    record Hit(Doc doc, double score, double lexical, double bm25, boolean exact) {}

    static final String DOC_SELECT = "SELECT e.id,e.kind,e.body,e.source,e.weight,e.updated,e.confidence,e.disabled,"
            + "e.archived,e.work_key,e.event_key,e.source_ids,e.pinned,e.retrieval_count,e.last_retrieved_at,"
            + "COALESCE(d.length,0) AS doc_len FROM entries e LEFT JOIN " + MemorySearchIndex.DOCS_TABLE
            + " d ON d.entry_id=e.id ";

    static List<Doc> fetchDocs(SQLiteDatabase db, List<Long> ids) {
        List<Doc> out = new ArrayList<>();
        for (int start = 0; start < ids.size(); start += 350) {
            int end = Math.min(ids.size(), start + 350);
            StringBuilder in = new StringBuilder();
            String[] args = new String[end - start];
            for (int i = start; i < end; i++) {
                if (i > start) in.append(',');
                in.append('?');
                args[i - start] = Long.toString(ids.get(i));
            }
            try (Cursor c = db.rawQuery(DOC_SELECT + "WHERE e.id IN (" + in + ")", args)) {
                while (c.moveToNext()) out.add(readDoc(c));
            }
        }
        return out;
    }

    static Doc readDoc(Cursor c) {
        Doc d = new Doc();
        d.id = c.getLong(0);
        d.kind = c.getString(1);
        d.body = c.getString(2);
        d.source = c.getString(3);
        d.weight = c.getInt(4);
        d.updated = c.getLong(5);
        d.confidence = c.getInt(6);
        d.disabled = c.getInt(7);
        d.archived = c.getInt(8);
        d.workKey = c.getString(9);
        d.eventKey = c.getString(10);
        d.sourceIds = c.getString(11);
        d.pinned = c.getInt(12);
        d.retrievalCount = c.getInt(13);
        d.lastRetrievedAt = c.getLong(14);
        d.length = c.getInt(15);
        return d;
    }

    static List<Hit> browse(SQLiteDatabase db, Filter filter, int limit) {
        Filter f = filter == null ? Filter.all() : filter;
        StringBuilder sql = new StringBuilder(DOC_SELECT).append("WHERE e.kind NOT IN ('chat','log','feedback') ")
                .append("AND e.disabled=0 AND e.archived=0 ");
        List<String> args = new ArrayList<>();
        appendFilter(sql, args, f);
        sql.append(" ORDER BY e.pinned DESC, e.weight DESC, e.updated DESC, e.id DESC LIMIT ?");
        args.add(Integer.toString(Math.max(1, limit)));
        List<Hit> out = new ArrayList<>();
        try (Cursor c = db.rawQuery(sql.toString(), args.toArray(new String[0]))) {
            while (c.moveToNext()) {
                Doc d = readDoc(c);
                double score = d.pinned != 0 ? 1.0 : 0.5 + 0.1 * d.weight / 5.0;
                out.add(new Hit(d, score, score, 0, false));
            }
        }
        return out;
    }

    private static void appendFilter(StringBuilder sql, List<String> args, Filter f) {
        if (!f.workKey().isBlank()) { sql.append("AND e.work_key=? "); args.add(MemoryKeys.workKey(f.workKey())); }
        if (!f.eventKey().isBlank()) { sql.append("AND e.event_key=? "); args.add(MemoryKeys.eventKey(f.eventKey())); }
        if (f.fromMs() > 0) { sql.append("AND e.updated>=? "); args.add(Long.toString(f.fromMs())); }
        if (f.toMs() > 0 && f.toMs() < Long.MAX_VALUE) { sql.append("AND e.updated<=? "); args.add(Long.toString(f.toMs())); }
        if (f.minWeight() > 0) { sql.append("AND e.weight>=? "); args.add(Integer.toString(f.minWeight())); }
        if (!f.kind().isBlank()) { sql.append("AND e.kind=? "); args.add(f.kind()); }
    }

    /**
     * @param rerank false = pure lexical score; true = hybrid score using importance, recency, confidence,
     *               work/event match, pin and exact-phrase evidence (lightweight linear reranker).
     * @param now    wall clock used only for recency; pass 0 to disable recency.
     */
    static List<Hit> search(SQLiteDatabase db, MemorySearchIndex index, String query, Filter filter,
                            int limit, boolean rerank, long now) {
        Filter f = filter == null ? Filter.all() : filter;
        if (query == null || query.isBlank()) return browse(db, f, limit);
        List<Long> ids = index.candidateIds(db, query, f.workKey(), f.eventKey(), f.fromMs(), f.toMs(), f.minWeight(), CANDIDATE_LIMIT);
        if (ids.isEmpty()) return List.of();
        List<Doc> docs = fetchDocs(db, ids);
        List<String> terms = MemorySearchIndex.queryTerms(query);
        if (terms.isEmpty()) return List.of();
        long n = Math.max(1, index.docCount(db));
        long total = Math.max(1, index.totalLength(db));
        double avg = (double) total / n;
        Map<String, Long> dfMap = index.dfs(db, terms);
        Map<String, Long> dfs = new HashMap<>();
        for (String term : terms) {
            long d = Math.max(1, dfMap.getOrDefault(term, 0L));
            dfs.put(term, d);
        }
        double k1 = MemoryIndex.K1, b = MemoryIndex.B;
        int effectiveTerms = Math.max(1, MemoryIndex.effectiveTerms(query));
        String needle = query.strip().replaceAll("\\s+", " ");
        // Phase 18: informative query terms and their weights for the abstention floor.
        Map<String, Double> informative = new HashMap<>();
        double informativeTotal = 0, allTotal = 0;
        for (String term : terms) {
            double w = MemoryIndex.isCoverageTerm(term) ? (term.codePointCount(0, term.length()) >= 2 ? 1.0 : 0.5) : 0.0;
            informative.put(term, w);
            allTotal += 1.0;
            informativeTotal += w;
        }
        boolean useInformative = informativeTotal > 0;
        double coverageDenominator = useInformative ? informativeTotal : allTotal;
        List<Hit> pending = new ArrayList<>();
        double maxRaw = 0;
        for (Doc d : docs) {
            if (!f.accepts(d)) continue;
            List<String> bodyTerms = MemoryIndex.terms(d.body);
            Map<String, Integer> tf = new HashMap<>();
            for (String t : bodyTerms) if (dfs.containsKey(t)) tf.merge(t, 1, Integer::sum);
            if (tf.isEmpty()) continue;
            double matchedCoverage = 0;
            for (String t : tf.keySet()) {
                if (!dfs.containsKey(t)) continue;
                matchedCoverage += useInformative ? informative.getOrDefault(t, 0.0) : 1.0;
            }
            if (coverageDenominator <= 0 || matchedCoverage / coverageDenominator < MIN_COVERAGE) continue;
            double docLen = d.length > 0 ? d.length : Math.max(1, bodyTerms.size());
            double raw = 0;
            for (String t : terms) {
                Integer count = tf.get(t);
                if (count == null || count <= 0) continue;
                double df = dfs.getOrDefault(t, 1L);
                double idf = Math.log(1 + (n - df + .5) / (df + .5));
                double tfPart = count * (k1 + 1) / (count + k1 * (1 - b + b * docLen / Math.max(1e-9, avg)));
                raw += idf * tfPart;
            }
            if (raw <= 0) continue;
            maxRaw = Math.max(maxRaw, raw);
            pending.add(new Hit(d, raw, 0, raw, d.body.contains(needle)));
        }
        if (pending.isEmpty()) return List.of();
        List<Hit> hits = new ArrayList<>(pending.size());
        double finalMaxRaw = Math.max(1e-9, maxRaw);
        for (Hit h : pending) {
            Doc d = h.doc();
            double lex = .5 * MemoryIndex.normalize(h.bm25(), effectiveTerms) + .5 * h.bm25() / finalMaxRaw;
            double score = lex;
            if (rerank) {
                double recency = 0;
                if (now > 0 && d.updated > 0 && now >= d.updated) {
                    recency = Math.pow(.5, (now - d.updated) / (45.0 * 86400000.0));
                }
                boolean scope = !f.workKey().isBlank() && MemoryKeys.workKey(f.workKey()).equals(d.workKey);
                score = .70 * lex
                        + .08 * (d.weight / 5.0)
                        + .06 * recency
                        + .04 * (d.confidence / 100.0)
                        + .03 * (scope ? 1.0 : 0.0)
                        + .03 * (d.pinned != 0 ? 1.0 : 0.0)
                        + .02 * ("user".equals(d.source) ? 1.0 : 0.0)
                        + .04 * (h.exact() ? 1.0 : 0.0);
            }
            hits.add(new Hit(d, score, lex, h.bm25(), h.exact()));
        }
        hits.sort((a, bHit) -> {
            int c = Double.compare(bHit.score(), a.score());
            if (c != 0) return c;
            c = Integer.compare(bHit.doc().pinned, a.doc().pinned);
            if (c != 0) return c;
            c = Integer.compare(bHit.doc().weight, a.doc().weight);
            if (c != 0) return c;
            c = Long.compare(bHit.doc().updated, a.doc().updated);
            return c != 0 ? c : Long.compare(bHit.doc().id, a.doc().id);
        });
        return new ArrayList<>(hits.subList(0, Math.min(Math.max(1, limit), hits.size())));
    }
}

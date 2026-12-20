package dev.muse.plus;

import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import android.database.sqlite.SQLiteStatement;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;

/**
 * Durable SQLite inverted index for approved-memory retrieval.
 *
 * <p>The index lives in the existing {@code muse.db} (no separate database, no native library). Terms
 * are the same Japanese bigram/Han-unigram/Latin-word terms as {@link MemoryIndex}; postings are
 * stored in {@code memory_search_postings} keyed by {@code (term, entry_id)} with a reverse
 * {@code entry_id} index for synchronous deletion, and document frequencies live in
 * {@code memory_search_stats} so selective query terms bound candidate scans. Candidate selection is
 * bounded in SQLite, then exact lexical/importance/recency rescoring stays in Java over at most the
 * configured candidate limit. Cached statements are re-bound whenever SQLiteOpenHelper reopens the
 * database.</p>
 */
final class MemorySearchIndex {
    static final int MAX_TERMS_PER_DOC = 256;
    static final int MAX_QUERY_TERMS = 32;

    static final String DOCS_TABLE = "memory_search_docs";
    static final String POSTINGS_TABLE = "memory_search_postings";
    static final String STATS_TABLE = "memory_search_stats";
    static final String META_TABLE = "memory_search_meta";

    static final String[] DDL = {
            "CREATE TABLE IF NOT EXISTS " + DOCS_TABLE + " (entry_id INTEGER PRIMARY KEY, length INTEGER NOT NULL)",
            "CREATE TABLE IF NOT EXISTS " + POSTINGS_TABLE + " (term TEXT NOT NULL, entry_id INTEGER NOT NULL, tf INTEGER NOT NULL, PRIMARY KEY(term, entry_id)) WITHOUT ROWID",
            "CREATE INDEX IF NOT EXISTS idx_memory_search_postings_entry ON " + POSTINGS_TABLE + "(entry_id)",
            "CREATE TABLE IF NOT EXISTS " + STATS_TABLE + " (term TEXT PRIMARY KEY, df INTEGER NOT NULL) WITHOUT ROWID",
            "CREATE TABLE IF NOT EXISTS " + META_TABLE + " (key TEXT PRIMARY KEY, value TEXT NOT NULL) WITHOUT ROWID"
    };

    private SQLiteDatabase bound;
    private SQLiteStatement insPosting, insDoc, delPostings, delDoc, updMeta, insMeta, updStat, insStat, delStat;

    static void ensureSchema(SQLiteDatabase db) {
        for (String ddl : DDL) db.execSQL(ddl);
        db.execSQL("INSERT OR IGNORE INTO " + META_TABLE + "(key,value) VALUES('doc_count','0')");
        db.execSQL("INSERT OR IGNORE INTO " + META_TABLE + "(key,value) VALUES('total_len','0')");
    }

    private void bind(SQLiteDatabase db) {
        if (bound == db) return;
        close();
        bound = db;
        ensureSchema(db);
        insPosting = db.compileStatement("INSERT OR REPLACE INTO " + POSTINGS_TABLE + "(term,entry_id,tf) VALUES(?,?,?)");
        insDoc = db.compileStatement("INSERT OR REPLACE INTO " + DOCS_TABLE + "(entry_id,length) VALUES(?,?)");
        delPostings = db.compileStatement("DELETE FROM " + POSTINGS_TABLE + " WHERE entry_id=?");
        delDoc = db.compileStatement("DELETE FROM " + DOCS_TABLE + " WHERE entry_id=?");
        updMeta = db.compileStatement("UPDATE " + META_TABLE + " SET value=CAST(value AS INTEGER)+? WHERE key=?");
        insMeta = db.compileStatement("INSERT OR REPLACE INTO " + META_TABLE + "(key,value) VALUES(?,?)");
        updStat = db.compileStatement("UPDATE " + STATS_TABLE + " SET df=df+? WHERE term=?");
        insStat = db.compileStatement("INSERT OR REPLACE INTO " + STATS_TABLE + "(term,df) VALUES(?,?)");
        delStat = db.compileStatement("DELETE FROM " + STATS_TABLE + " WHERE term=? AND df<=0");
    }

    void close() {
        for (SQLiteStatement s : new SQLiteStatement[]{insPosting, insDoc, delPostings, delDoc, updMeta, insMeta, updStat, insStat, delStat}) {
            if (s != null) try { s.close(); } catch (RuntimeException ignored) {}
        }
        insPosting = insDoc = delPostings = delDoc = updMeta = insMeta = updStat = insStat = delStat = null;
        bound = null;
    }

    private static String sqlString(String s) {
        return "'" + s.replace("'", "''") + "'";
    }

    void remove(SQLiteDatabase db, long entryId) {
        bind(db);
        remove(db, entryId, true);
    }

    private void bumpMeta(SQLiteDatabase db, String key, long delta) {
        updMeta.clearBindings();
        updMeta.bindLong(1, delta);
        updMeta.bindString(2, key);
        int updated = updMeta.executeUpdateDelete();
        if (updated == 0) {
            insMeta.clearBindings();
            insMeta.bindString(1, key);
            insMeta.bindString(2, Long.toString(Math.max(0, delta)));
            insMeta.executeInsert();
        }
    }

    private void remove(SQLiteDatabase db, long entryId, boolean maintainStats) {
        long oldLength = -1;
        try (Cursor c = db.query(DOCS_TABLE, new String[]{"length"}, "entry_id=?", new String[]{Long.toString(entryId)}, null, null, null)) {
            if (c.moveToFirst()) oldLength = c.getLong(0);
        }
        if (maintainStats) {
            StringBuilder termsIn = new StringBuilder();
            try (Cursor c = db.rawQuery("SELECT term FROM " + POSTINGS_TABLE + " WHERE entry_id=?", new String[]{Long.toString(entryId)})) {
                while (c.moveToNext()) {
                    if (termsIn.length() > 0) termsIn.append(',');
                    termsIn.append(sqlString(c.getString(0)));
                }
            }
            if (termsIn.length() > 0) {
                db.execSQL("UPDATE " + STATS_TABLE + " SET df=df-1 WHERE term IN (" + termsIn + ")");
                db.execSQL("DELETE FROM " + STATS_TABLE + " WHERE df<=0");
            }
        }
        delPostings.clearBindings();
        delPostings.bindLong(1, entryId);
        delPostings.executeUpdateDelete();
        delDoc.clearBindings();
        delDoc.bindLong(1, entryId);
        delDoc.executeUpdateDelete();
        if (oldLength >= 0) {
            bumpMeta(db, "doc_count", -1);
            bumpMeta(db, "total_len", -oldLength);
        }
    }

    void index(SQLiteDatabase db, long entryId, String text) {
        bind(db);
        remove(db, entryId, true);
        LinkedHashMap<String, Integer> counts = termCounts(text);
        if (counts.isEmpty()) return;
        int length = 0;
        for (Integer n : counts.values()) length += n;
        StringBuilder postingsSql = new StringBuilder();
        postingsSql.append("INSERT OR REPLACE INTO ").append(POSTINGS_TABLE).append("(term,entry_id,tf) VALUES ");
        StringBuilder statTerms = new StringBuilder();
        boolean first = true;
        for (Map.Entry<String, Integer> e : counts.entrySet()) {
            if (!first) { postingsSql.append(','); statTerms.append(','); }
            first = false;
            String lit = sqlString(e.getKey());
            postingsSql.append('(').append(lit).append(',').append(entryId).append(',').append(e.getValue()).append(')');
            statTerms.append(lit);
        }
        db.beginTransaction();
        try {
            insDoc.clearBindings();
            insDoc.bindLong(1, entryId);
            insDoc.bindLong(2, length);
            insDoc.executeInsert();
            db.execSQL(postingsSql.toString());
            db.execSQL("INSERT OR IGNORE INTO " + STATS_TABLE + "(term,df) VALUES "
                    + zeroStatsValues(counts.keySet()));
            db.execSQL("UPDATE " + STATS_TABLE + " SET df=df+1 WHERE term IN (" + statTerms + ")");
            bumpMeta(db, "doc_count", 1);
            bumpMeta(db, "total_len", length);
            db.setTransactionSuccessful();
        } finally {
            db.endTransaction();
        }
    }

    private static LinkedHashMap<String, Integer> termCounts(String text) {
        LinkedHashMap<String, Integer> counts = new LinkedHashMap<>();
        for (String term : MemoryIndex.terms(text)) {
            if (counts.containsKey(term)) counts.put(term, counts.get(term) + 1);
            else if (counts.size() < MAX_TERMS_PER_DOC) counts.put(term, 1);
        }
        return counts;
    }

    private static String zeroStatsValues(java.util.Collection<String> terms) {
        StringBuilder b = new StringBuilder();
        for (String term : terms) {
            if (b.length() > 0) b.append(',');
            b.append('(').append(sqlString(term)).append(",0)");
        }
        return b.toString();
    }

    void clear(SQLiteDatabase db) {
        bind(db);
        db.delete(POSTINGS_TABLE, null, null);
        db.delete(DOCS_TABLE, null, null);
        db.delete(STATS_TABLE, null, null);
        db.delete(META_TABLE, null, null);
        ensureSchema(db);
    }

    void rebuild(SQLiteDatabase db) {
        bind(db);
        clear(db);
        boolean own = !db.inTransaction();
        if (own) db.beginTransaction();
        try {
            StringBuilder postings = new StringBuilder();
            StringBuilder docsSql = new StringBuilder();
            int pending = 0, pendingDocs = 0;
            long docs = 0, totalLen = 0;
            try (Cursor c = db.rawQuery("SELECT id, body FROM entries WHERE kind NOT IN ('chat','log','feedback') ORDER BY id", null)) {
                while (c.moveToNext()) {
                    long id = c.getLong(0);
                    LinkedHashMap<String, Integer> counts = termCounts(c.getString(1));
                    if (counts.isEmpty()) continue;
                    int length = 0;
                    for (Integer n : counts.values()) length += n;
                    if (pendingDocs > 0) docsSql.append(',');
                    docsSql.append('(').append(id).append(',').append(length).append(')');
                    pendingDocs++;
                    for (Map.Entry<String, Integer> e : counts.entrySet()) {
                        if (pending > 0) postings.append(',');
                        postings.append('(').append(sqlString(e.getKey())).append(',').append(id).append(',')
                                .append(e.getValue()).append(')');
                        pending++;
                    }
                    docs++;
                    totalLen += length;
                    if (pending >= 800) {
                        db.execSQL("INSERT OR REPLACE INTO " + POSTINGS_TABLE + "(term,entry_id,tf) VALUES " + postings);
                        postings.setLength(0);
                        pending = 0;
                    }
                    if (pendingDocs >= 200) {
                        db.execSQL("INSERT OR REPLACE INTO " + DOCS_TABLE + "(entry_id,length) VALUES " + docsSql);
                        docsSql.setLength(0);
                        pendingDocs = 0;
                    }
                }
            }
            if (pending > 0) {
                db.execSQL("INSERT OR REPLACE INTO " + POSTINGS_TABLE + "(term,entry_id,tf) VALUES " + postings);
            }
            if (pendingDocs > 0) {
                db.execSQL("INSERT OR REPLACE INTO " + DOCS_TABLE + "(entry_id,length) VALUES " + docsSql);
            }
            db.execSQL("INSERT OR REPLACE INTO " + META_TABLE + "(key,value) VALUES('doc_count',?),('total_len',?)",
                    new Object[]{Long.toString(docs), Long.toString(totalLen)});
            db.execSQL("INSERT OR REPLACE INTO " + STATS_TABLE + "(term,df) SELECT term, COUNT(*) FROM " + POSTINGS_TABLE + " GROUP BY term");
            if (own) db.setTransactionSuccessful();
        } finally {
            if (own) db.endTransaction();
        }
    }

    long docCount(SQLiteDatabase db) {
        return meta(db, "doc_count");
    }

    long totalLength(SQLiteDatabase db) {
        return meta(db, "total_len");
    }

    private long meta(SQLiteDatabase db, String key) {
        try (Cursor c = db.query(META_TABLE, new String[]{"value"}, "key=?", new String[]{key}, null, null, null)) {
            if (c.moveToFirst()) {
                try { return Long.parseLong(c.getString(0)); } catch (NumberFormatException ignored) {}
            }
        } catch (RuntimeException missingTable) { return 0; }
        return 0;
    }

    long df(SQLiteDatabase db, String term) {
        try (Cursor c = db.query(STATS_TABLE, new String[]{"df"}, "term=?", new String[]{term}, null, null, null)) {
            return c.moveToFirst() ? c.getLong(0) : 0;
        } catch (RuntimeException missingStats) { return 0; }
    }

    /** One indexed query for all query-term document frequencies. */
    Map<String, Long> dfs(SQLiteDatabase db, List<String> terms) {
        Map<String, Long> out = new LinkedHashMap<>();
        if (terms == null || terms.isEmpty()) return out;
        StringBuilder in = new StringBuilder();
        String[] args = new String[terms.size()];
        for (int i = 0; i < terms.size(); i++) {
            if (i > 0) in.append(',');
            in.append('?');
            args[i] = terms.get(i);
        }
        try (Cursor c = db.query(STATS_TABLE, new String[]{"term", "df"}, "term IN (" + in + ")", args, null, null, null)) {
            while (c.moveToNext()) out.put(c.getString(0), c.getLong(1));
        } catch (RuntimeException missingStats) { /* empty map = no matches */ }
        return out;
    }

    static List<String> queryTerms(String query) {
        LinkedHashSet<String> distinct = new LinkedHashSet<>(MemoryIndex.terms(query));
        if (distinct.size() <= MAX_QUERY_TERMS) return new ArrayList<>(distinct);
        // Bound SQL variables on very long queries: keep the longest (most selective) terms first,
        // preserving a Han unigram when a query is entirely a long CJK run.
        List<String> ordered = new ArrayList<>(distinct);
        ordered.sort((a, b) -> {
            int c = Integer.compare(b.length(), a.length());
            return c != 0 ? c : a.compareTo(b);
        });
        return new ArrayList<>(ordered.subList(0, MAX_QUERY_TERMS));
    }

    /** Picks rarest terms so a query mixing a selective token with a common word does not scan all common postings. */
    private List<String> selectiveTerms(SQLiteDatabase db, List<String> terms) {
        final class Weighted { final String term; final long df; Weighted(String t, long d) { term = t; df = d; } }
        Map<String, Long> counts = dfs(db, terms);
        List<Weighted> list = new ArrayList<>();
        for (String term : terms) {
            long count = counts.getOrDefault(term, 0L);
            if (count > 0) list.add(new Weighted(term, count));
        }
        if (list.isEmpty()) return List.of();
        list.sort(Comparator.comparingLong(w -> w.df));
        long docs = Math.max(1, docCount(db));
        long selectiveLimit = Math.max(64, docs / 8);
        List<String> out = new ArrayList<>();
        for (Weighted w : list) {
            if (out.size() >= 12) break;
            if (w.df <= selectiveLimit) out.add(w.term);
        }
        if (out.isEmpty()) {
            for (int i = 0; i < Math.min(4, list.size()); i++) out.add(list.get(i).term);
        }
        return out;
    }

    /**
     * Bounded candidate entry ids for a query using the durable postings index. Ordering is a cheap
     * SQL pre-rank; exact BM25 and importance/recency rescoring happens in Java over at most {@code limit}.
     */
    List<Long> candidateIds(SQLiteDatabase db, String query, String workKey, String eventKey,
                            long minUpdated, long maxUpdated, int minWeight, int limit) {
        bind(db);
        List<String> terms = selectiveTerms(db, queryTerms(query));
        if (terms.isEmpty() || limit <= 0) return List.of();
        StringBuilder sql = new StringBuilder();
        sql.append("SELECT p.entry_id, SUM(p.tf) AS rough FROM ").append(POSTINGS_TABLE).append(" p ")
                .append("JOIN entries e ON e.id=p.entry_id ")
                .append("WHERE p.term IN (");
        for (int i = 0; i < terms.size(); i++) { if (i > 0) sql.append(','); sql.append('?'); }
        sql.append(") AND e.kind NOT IN ('chat','log','feedback') AND e.disabled=0 AND e.archived=0");
        List<String> args = new ArrayList<>(terms);
        if (workKey != null && !workKey.isBlank()) { sql.append(" AND e.work_key=?"); args.add(MemoryKeys.workKey(workKey)); }
        if (eventKey != null && !eventKey.isBlank()) { sql.append(" AND e.event_key=?"); args.add(MemoryKeys.eventKey(eventKey)); }
        if (minUpdated > 0) { sql.append(" AND e.updated>=?"); args.add(Long.toString(minUpdated)); }
        if (maxUpdated > 0 && maxUpdated < Long.MAX_VALUE) { sql.append(" AND e.updated<=?"); args.add(Long.toString(maxUpdated)); }
        if (minWeight > 0) { sql.append(" AND e.weight>=?"); args.add(Integer.toString(minWeight)); }
        sql.append(" GROUP BY p.entry_id ORDER BY rough DESC, e.pinned DESC, e.weight DESC, e.updated DESC LIMIT ?");
        args.add(Integer.toString(limit));
        List<Long> out = new ArrayList<>();
        try (Cursor c = db.rawQuery(sql.toString(), args.toArray(new String[0]))) {
            while (c.moveToNext()) out.add(c.getLong(0));
        }
        return out;
    }

    /** Candidate ids containing every bigram/word term of one query word (for long-tail exact prefilter). */
    List<Long> wordCandidateIds(SQLiteDatabase db, String word, int limit) {
        bind(db);
        LinkedHashSet<String> terms = new LinkedHashSet<>(MemoryIndex.terms(word));
        if (terms.isEmpty() || limit <= 0) return List.of();
        List<String> q = new ArrayList<>(terms);
        if (q.size() > MAX_QUERY_TERMS) q = new ArrayList<>(q.subList(0, MAX_QUERY_TERMS));
        StringBuilder sql = new StringBuilder();
        sql.append("SELECT p.entry_id FROM ").append(POSTINGS_TABLE).append(" p JOIN entries e ON e.id=p.entry_id ")
                .append("WHERE p.term IN (");
        for (int i = 0; i < q.size(); i++) { if (i > 0) sql.append(','); sql.append('?'); }
        sql.append(") AND e.kind NOT IN ('chat','log','feedback') AND e.disabled=0 AND e.archived=0 ")
                .append("GROUP BY p.entry_id HAVING COUNT(DISTINCT p.term)=? ")
                .append("ORDER BY MAX(e.weight) DESC, MAX(e.id) DESC LIMIT ?");
        List<String> args = new ArrayList<>(q);
        args.add(Integer.toString(q.size()));
        args.add(Integer.toString(limit));
        List<Long> out = new ArrayList<>();
        try (Cursor c = db.rawQuery(sql.toString(), args.toArray(new String[0]))) {
            while (c.moveToNext()) out.add(c.getLong(0));
        }
        return out;
    }
}

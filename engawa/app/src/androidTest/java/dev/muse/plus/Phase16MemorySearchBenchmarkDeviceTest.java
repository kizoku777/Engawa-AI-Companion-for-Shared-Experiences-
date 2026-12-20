package dev.muse.plus;

import android.content.Context;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import android.database.sqlite.SQLiteStatement;
import android.os.SystemClock;
import androidx.test.platform.app.InstrumentationRegistry;
import java.io.File;
import java.io.FileOutputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Locale;
import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Assume;
import org.junit.Test;
import org.junit.runner.RunWith;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import static org.junit.Assert.*;

/**
 * Phase 16 opt-in Android device benchmark (synthetic data only, CPU/SQLite, no API/GPU):
 * compares the legacy Stage3/rows500/LIKE baselines with the durable SQLite postings index and
 * lightweight reranker at 1k / 10k / 100k (optionally 300k) memories on a real Android 15 emulator.
 * Pass -e phase16Bench 1 [-e phase16BenchScales 1000,10000,100000].
 */
@RunWith(AndroidJUnit4.class)
public class Phase16MemorySearchBenchmarkDeviceTest {
    private static final String DB = "phase16-search-benchmark.db";
    private static final int QUERIES = 20;
    private static final int PASSES = 2;

    private static List<String> scales(String arg) {
        List<String> out = new ArrayList<>();
        if (arg == null || arg.isBlank()) arg = "1000,10000,100000";
        for (String part : arg.split(",")) if (!part.isBlank()) out.add(part.strip());
        return out;
    }

    private static void insertDataset(Store store, int n, long now) {
        SQLiteDatabase db = store.getWritableDatabase();
        final int batch = 100;
        db.beginTransaction();
        try {
            StringBuilder sql = new StringBuilder("INSERT INTO entries(kind,body,source,weight,updated,confidence,disabled,"
                    + "work_key,event_key,source_ids,pinned,archived,retrieval_count,last_retrieved_at,deletion_generation) VALUES ");
            int inBatch = 0;
            for (int i = 0; i < n; i++) {
                boolean gold = i < 10;
                String kind = "episode";
                String body;
                String source;
                int weight;
                long updated;
                String work;
                String event;
                if (gold) {
                    body = "重要な共同体験 金標" + i + "号 特別な合図 星灯り 作品g" + i + " 詳細記録";
                    source = "user";
                    weight = 5;
                    updated = now - (i + 1L) * 86_400_000L;
                    work = MemoryKeys.workKey("作品g" + i);
                    event = "evt-" + i;
                } else {
                    body = "通常記憶 作品w" + (i % 20) + " 共同体験 記録 番号" + i + " 木漏れ日 星灯り 日記 詳細 連続記録";
                    source = (i % 5 == 0) ? "ai" : "user";
                    weight = 1 + (i % 3);
                    updated = now - (long) i * 60_000L;
                    work = MemoryKeys.workKey("作品w" + (i % 20));
                    event = "";
                }
                if (inBatch > 0) sql.append(',');
                sql.append("('").append(kind).append("','").append(body.replace("'", "''")).append("','")
                        .append(source).append("',").append(weight).append(',').append(updated).append(',')
                        .append(gold ? 95 : 80).append(",0,'").append(work).append("','").append(event)
                        .append("','[]',").append(gold ? 1 : 0).append(",0,0,0,0)");
                inBatch++;
                if (inBatch == batch || i == n - 1) {
                    db.execSQL(sql.toString());
                    sql.setLength(0);
                    sql.append("INSERT INTO entries(kind,body,source,weight,updated,confidence,disabled,"
                            + "work_key,event_key,source_ids,pinned,archived,retrieval_count,last_retrieved_at,deletion_generation) VALUES ");
                    inBatch = 0;
                }
            }
            db.setTransactionSuccessful();
        } finally { db.endTransaction(); }
    }

    private static double percentile(long[] sortedNanos, double p) {
        if (sortedNanos.length == 0) return 0;
        int idx = Math.min(sortedNanos.length - 1, (int) Math.ceil(p * sortedNanos.length) - 1);
        return sortedNanos[Math.max(0, idx)] / 1_000_000.0;
    }

    private interface QueryFn { int run(int queryIndex, long now) throws Exception; }

    private static JSONObject measure(String method, int n, QueryFn fn, long now, long buildMs, long indexMs,
                                      SQLiteDatabase db, MemorySearchIndex index, String notes) throws Exception {
        long[] lat = new long[QUERIES * PASSES];
        int hitCount = 0, runs = 0;
        for (int warm = 0; warm < QUERIES; warm++) fn.run(warm, now); // warm-up pass
        int at = 0;
        for (int pass = 0; pass < PASSES; pass++) {
            for (int q = 0; q < QUERIES; q++) {
                long t0 = System.nanoTime();
                int found = fn.run(q, now);
                lat[at++] = System.nanoTime() - t0;
                runs++;
                if (q < 10) hitCount += found; // queries 0..9 target gold 0..9; 10..19 are shared-term variants
            }
        }
        Arrays.sort(lat);
        double recall = hitCount / (double) (10 * PASSES);
        JSONObject o = new JSONObject();
        o.put("method", method);
        o.put("scale", n);
        o.put("queries", QUERIES);
        o.put("passes", PASSES);
        o.put("recall_at_10", round4(recall));
        o.put("p50_ms", round3(percentile(lat, 0.50)));
        o.put("p95_ms", round3(percentile(lat, 0.95)));
        o.put("p99_ms", round3(percentile(lat, 0.99)));
        o.put("max_ms", round3(percentile(lat, 1.0)));
        o.put("build_ms", buildMs);
        o.put("index_build_ms", indexMs);
        o.put("doc_count", index.docCount(db));
        o.put("db_bytes", dbBytes(db));
        o.put("candidate_limit", SqliteMemorySearch.CANDIDATE_LIMIT);
        o.put("notes", notes);
        return o;
    }

    private static double round4(double v) { return Math.round(v * 10000.0) / 10000.0; }
    private static double round3(double v) { return Math.round(v * 1000.0) / 1000.0; }

    private static long dbBytes(SQLiteDatabase db) {
        try (Cursor c = db.rawQuery("PRAGMA page_count", null)) {
            long pages = c.moveToFirst() ? c.getLong(0) : 0;
            try (Cursor p = db.rawQuery("PRAGMA page_size", null)) {
                long size = p.moveToFirst() ? p.getLong(0) : 0;
                return pages * size;
            }
        }
    }

    private static long countPostings(SQLiteDatabase db) {
        try (Cursor c = db.rawQuery("SELECT COUNT(*) FROM memory_search_postings", null)) {
            return c.moveToFirst() ? c.getLong(0) : 0;
        }
    }

    /** Emulates the pre-Phase16 Store.related candidate cap: newest 500 memory rows only. */
    private static int legacyRows500(SQLiteDatabase db, String query, int goldIndex, long now) {
        int best = -1;
        try (Cursor c = db.rawQuery("SELECT id,kind,body,source,weight,updated,confidence FROM entries "
                + "WHERE kind NOT IN ('chat','log','feedback') AND disabled=0 ORDER BY id DESC LIMIT 500", null)) {
            while (c.moveToNext()) {
                long id = c.getLong(0);
                int score = MemoryRank.score(c.getString(1), c.getString(2), c.getString(3), c.getInt(4),
                        c.getLong(5), c.getInt(6), false, query, now);
                if (score > 0 && id == goldIndex + 1) best = 1;
            }
        }
        return best == 1 ? 1 : 0;
    }

    @Test public void benchmarkDurableSqliteIndexAndLegacyOnDevice() throws Exception {
        String args = InstrumentationRegistry.getArguments().getString("phase16Bench");
        Assume.assumeTrue("phase16Bench=1 required", "1".equals(args));
        Context context = InstrumentationRegistry.getInstrumentation().getTargetContext();
        List<String> scaleStrings = scales(InstrumentationRegistry.getArguments().getString("phase16BenchScales"));
        JSONArray rows = new JSONArray();
        JSONObject meta = new JSONObject();
        meta.put("schema", "engawa-phase16-memory-search-benchmark-v1");
        meta.put("device", android.os.Build.MODEL + " / Android " + android.os.Build.VERSION.RELEASE);
        meta.put("sdk", android.os.Build.VERSION.SDK_INT);
        meta.put("candidate_limit", SqliteMemorySearch.CANDIDATE_LIMIT);
        meta.put("index_terms_per_doc_cap", MemorySearchIndex.MAX_TERMS_PER_DOC);
        meta.put("notes", "Synthetic memories; emulator framework SQLite/Java; host-proxy only, not physical device PSS/battery.");
        long now = System.currentTimeMillis();
        for (String scaleString : scaleStrings) {
            int n = Integer.parseInt(scaleString);
            context.deleteDatabase(DB);
            Store store = new Store(context, DB);
            try {
                SQLiteDatabase db = store.getWritableDatabase();
                long t0 = System.nanoTime();
                insertDataset(store, n, now);
                long buildMs = (System.nanoTime() - t0) / 1_000_000L;
                MemorySearchIndex index = new MemorySearchIndex();
                long ti = System.nanoTime();
                try { index.rebuild(db); } finally { index.close(); }
                long indexMs = (System.nanoTime() - ti) / 1_000_000L;

                // Method A: current in-memory NarrativeRecall with its hard capacity.
                NarrativeRecall recall = new NarrativeRecall();
                try (Cursor c = db.rawQuery("SELECT id,kind,body,source,weight,updated,confidence,work_key,pinned FROM entries "
                        + "WHERE kind NOT IN ('chat','log','feedback') ORDER BY id", null)) {
                    while (c.moveToNext()) {
                        boolean gold = c.getLong(0) <= 10;
                        recall.put(new NarrativeRecall.Item(c.getLong(0), "entry:" + c.getString(1), c.getString(7),
                                java.util.Set.of(), c.getString(2), c.getInt(4) * 20, 0, c.getLong(5), -1,
                                c.getInt(6), gold, "", 0));
                    }
                }
                rows.put(measure("A_stage3_narrative_recall_cap5000", n, (qi, at) -> {
                    int gold = qi % 10;
                    String query = "金標" + gold + "号 特別な合図";
                    var hits = recall.search(query, java.util.Set.of(), "", Long.MAX_VALUE, at, 10, NarrativeRecall.Options.FULL);
                    return hits.stream().anyMatch(h -> h.item().id() == gold + 1) ? 1 : 0;
                }, now, buildMs, indexMs, db, index, "in-memory NarrativeRecall (Phase 9/current) capacity=" + NarrativeRecall.CAPACITY));

                // Method B: old Store.related newest-500 candidate behavior.
                rows.put(measure("B_legacy_store_related_rows500", n, (qi, at) -> {
                    int gold = qi % 10;
                    return legacyRows500(db, "共同体験 金標" + gold + "号", gold, at);
                }, now, buildMs, indexMs, db, index, "pre-Phase16 Store.related SQL LIMIT 500 candidates (oldest gold unreachable for n>=501)"));

                // Method C: naive SQLite LIKE scan (no term index).
                rows.put(measure("C_sqlite_like_scan", n, (qi, at) -> {
                    int gold = qi % 10;
                    int found = 0;
                    try (Cursor c = db.rawQuery("SELECT id FROM entries WHERE kind NOT IN ('chat','log','feedback') "
                                    + "AND disabled=0 AND archived=0 AND body LIKE ? ESCAPE '\\' ORDER BY weight DESC, id DESC LIMIT 50",
                            new String[]{"%金標" + gold + "号%"})) {
                        while (c.moveToNext()) if (c.getLong(0) == gold + 1) found = 1;
                    }
                    return found;
                }, now, buildMs, indexMs, db, index, "SQLite LIKE substring scan (lexical fallback, no postings)"));

                // Method D: durable SQLite postings, exact BM25 lexical only.
                rows.put(measure("D_sqlite_postings_lexical", n, (qi, at) -> {
                    int gold = qi % 10;
                    String query = "共同体験 金標" + gold + "号";
                    var hits = store.searchMemories(query, SqliteMemorySearch.Filter.all(), 10, false);
                    return hits.stream().anyMatch(h -> h.doc().id == gold + 1) ? 1 : 0;
                }, now, buildMs, indexMs, db, index, "durable SQLite postings + exact BM25 lexical only; bounded candidates=2000"));

                // Method E: same index with time/importance/work/event filters, lexical only.
                rows.put(measure("E_sqlite_postings_filtered_lexical", n, (qi, at) -> {
                    int gold = qi % 10;
                    String query = "共同体験 金標" + gold + "号";
                    var filter = new SqliteMemorySearch.Filter("作品g" + gold, "evt-" + gold, 0L, Long.MAX_VALUE, 5, "episode");
                    var hits = store.searchMemories(query, filter, 10, false);
                    return hits.stream().anyMatch(h -> h.doc().id == gold + 1) ? 1 : 0;
                }, now, buildMs, indexMs, db, index, "postings + SQLite work_key/event_key/weight/time/kind filter; lexical only"));

                // Method F: same filtered candidates + lightweight linear reranker.
                rows.put(measure("F_sqlite_postings_filtered_reranked", n, (qi, at) -> {
                    int gold = qi % 10;
                    String query = "共同体験 金標" + gold + "号";
                    var filter = new SqliteMemorySearch.Filter("作品g" + gold, "evt-" + gold, 0L, Long.MAX_VALUE, 5, "episode");
                    var hits = store.searchMemories(query, filter, 10, true);
                    return hits.stream().anyMatch(h -> h.doc().id == gold + 1) ? 1 : 0;
                }, now, buildMs, indexMs, db, index, "postings + filters + bounded lightweight linear reranker (lexical/importance/recency/confidence/work/pin)"));

                // Post-check: unknown query abstains; explicit delete removes from index and never resurrects.
                JSONObject check = new JSONObject();
                check.put("scale", n);
                check.put("unknown_abstained", store.searchMemories("存在しない未知語XYZ", SqliteMemorySearch.Filter.all(), 10, true).isEmpty());
                store.delete(1);
                boolean hitDeleted = store.searchMemories("金標0号 特別な合図", SqliteMemorySearch.Filter.all(), 10, true)
                        .stream().anyMatch(h -> h.doc().id == 1);
                check.put("deleted_resurrections", hitDeleted ? 1 : 0);
                check.put("db_bytes", dbBytes(db));
                check.put("postings", countPostings(db));
                check.put("java_heap_used_mb", round3((Runtime.getRuntime().totalMemory() - Runtime.getRuntime().freeMemory()) / 1048576.0));
                meta.put("postcheck_" + n, check);
                assertTrue("unknown query must abstain", check.getBoolean("unknown_abstained"));
                assertEquals("deleted row must not resurface", 0, check.getInt("deleted_resurrections"));
            } finally {
                store.close();
                context.deleteDatabase(DB);
            }
        }
        JSONObject root = new JSONObject();
        root.put("meta", meta);
        root.put("rows", rows);
        File dir = context.getExternalFilesDir(null);
        if (dir == null) dir = context.getFilesDir();
        File out = new File(dir, "phase16_search_benchmark_" + SystemClock.elapsedRealtime() + ".json");
        try (FileOutputStream fos = new FileOutputStream(out)) {
            fos.write(root.toString(2).getBytes(StandardCharsets.UTF_8));
        }
        android.util.Log.i("Phase16Bench", "wrote " + out.getAbsolutePath() + " rows=" + rows.length());
        assertTrue(out.isFile() && out.length() > 0);
    }
}

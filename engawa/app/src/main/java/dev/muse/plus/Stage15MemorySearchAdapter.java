package dev.muse.plus;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import org.json.JSONObject;

/**
 * Stage 15-informed retrieval adapter over the existing Store v5 memory rows and Phase 16 derived ledger.
 * It adds no SQLite schema/table, no embedding model and no network: the caller passes the candidate rows
 * from {@code Store.relatedCandidates(query)} (or equivalent existing v5 rows) and the existing
 * {@link NarrativeMemory.Persistence} that holds the ledger tombstones. Deleted sources/texts/works are
 * filtered out BEFORE lexical scoring or retrieval, so tombstoned memory can never be resurrected.
 * v6 canonical-memory integration is intentionally left as an adapter contract (handoff), not built here.
 */
final class Stage15MemorySearchAdapter {
    private static final int MAX_TEXT = 240;

    record Hit(String id, String kind, String text, List<String> sourceIds, double score,
               boolean derived, long atMs) {}

    private Stage15MemorySearchAdapter() {}

    /**
     * Retrieves live memory hits for a query. Null/blank query returns no hits (no guessed recall).
     * {@code rows} follow the Store COLUMNS shape: id, kind, body, source, weight, updated, confidence, disabled.
     */
    static List<Hit> search(List<JSONObject> rows, NarrativeMemory.Persistence ledger, String query,
                            String work, long now, int limit) {
        if (query == null || query.isBlank()) return List.of();
        int cap = Math.max(1, Math.min(limit <= 0 ? 5 : limit, 12));
        String safeWork = work == null ? "" : work.strip();
        List<Hit> hits = new ArrayList<>();
        if (rows != null) {
            for (JSONObject row : rows) {
                if (row == null) continue;
                long id = row.optLong("id", -1L);
                if (id < 0L || row.optLong("disabled", 0L) != 0L) continue;
                String body = row.optString("body", "");
                if (body.isBlank()) continue;
                // Stage 15 deletion contract: apply durable tombstones BEFORE any retrieval/scoring.
                if (isTombstoned(ledger, "entry:" + id, body)) continue;
                String clean = Rules.redact(body);
                if (clean.isBlank() || quarantined(body)) continue;
                int relevance = Rules.relevance(query, clean);
                if (relevance <= 0 || !matchesWork(clean, safeWork)) continue;
                double score = Math.min(1.0, relevance / 6.0) + recencyBonus(row.optLong("updated", 0L), now)
                        + Math.min(0.15, Math.max(0, row.optInt("weight", 0)) * 0.01);
                hits.add(new Hit("entry:" + id, row.optString("kind", "memory"), truncate(clean, MAX_TEXT),
                        List.of("entry:" + id), score, false, row.optLong("updated", 0L)));
            }
        }
        if (ledger != null) {
            for (UnifiedMemoryLedger.Derived d : UnifiedMemoryLedger.liveDerived(ledger, now)) {
                if (d == null || d.text().isBlank()) continue;
                if (isTombstoned(ledger, null, d.text())) continue;
                if (!safeWork.isEmpty() && !d.workKey().isEmpty() && !d.workKey().equals(safeWork)) continue;
                String clean = Rules.redact(d.text());
                if (clean.isBlank() || quarantined(d.text())) continue;
                int relevance = Rules.relevance(query, clean);
                if (relevance <= 0) continue;
                double score = Math.min(1.0, relevance / 6.0) + 0.10
                        + Math.min(0.10, Math.max(0, d.importance()) / 1000.0)
                        + recencyBonus(d.createdAt(), now) * 0.5;
                hits.add(new Hit(d.id(), d.kind(), truncate(clean, MAX_TEXT), d.sourceIds(), score, true,
                        d.createdAt()));
            }
        }
        // Same text seen as both a row and a derived summary is returned once (best score).
        Map<String, Hit> unique = new LinkedHashMap<>();
        for (Hit h : hits) {
            String key = SocialWebScreenEngine.compact(h.text());
            if (key.isEmpty()) continue;
            Hit prev = unique.get(key);
            if (prev == null || h.score() > prev.score()) unique.put(key, h);
        }
        List<Hit> out = new ArrayList<>(unique.values());
        out.sort(Comparator.comparingDouble((Hit h) -> -h.score()).thenComparingLong(h -> -h.atMs()));
        return List.copyOf(out.subList(0, Math.min(cap, out.size())));
    }

    /** Compact prompt context with source citations; never called API text itself. */
    static String promptContext(List<Hit> hits) {
        if (hits == null || hits.isEmpty()) return "";
        StringBuilder b = new StringBuilder("[記憶検索 Stage15]");
        for (Hit h : hits) {
            b.append("\n- [").append(h.kind()).append("] ").append(h.text());
            if (!h.sourceIds().isEmpty()) b.append(" (出典:").append(String.join(",", h.sourceIds())).append(")");
        }
        return b.toString();
    }

    private static boolean isTombstoned(NarrativeMemory.Persistence ledger, String sourceId, String text) {
        if (ledger == null) return false;
        if (sourceId != null && UnifiedMemoryLedger.isSourceDeleted(ledger, sourceId)) return true;
        return text != null && !text.isBlank() && UnifiedMemoryLedger.isTextDeleted(ledger, text);
    }

    private static boolean matchesWork(String text, String work) {
        if (work.isEmpty()) return true;
        // Works are optional metadata on v5 rows; when present as a work prefix, keep only the active work.
        return !text.startsWith("work:") || text.startsWith("work:" + work);
    }

    private static boolean quarantined(String text) {
        try {
            String[] san = AutonomyPerception.sanitize(text);
            return san.length > 1 && "1".equals(san[1]);
        } catch (RuntimeException ignored) {
            return true;
        }
    }

    private static double recencyBonus(long atMs, long now) {
        if (atMs <= 0 || now <= 0) return 0.0;
        long age = Math.max(0L, now - atMs);
        long week = 7L * 24L * 3_600_000L;
        if (age >= week) return 0.0;
        return 0.08 * (1.0 - age / (double) week);
    }

    private static String truncate(String s, int max) {
        if (s == null) return "";
        String one = s.replaceAll("\\s+", " ").strip();
        return one.length() <= max ? one : one.substring(0, Math.max(0, max - 1)) + "…";
    }
}

package dev.muse.plus;

import java.util.List;

/**
 * Store-facing Phase 16 memory integration helpers: derived-memory prompt context with source citations,
 * deletion-safe summary creation and numeric diagnostics. Opt-in via {@link Phase16Flags#MEMORY}.
 */
final class UnifiedMemoryIntegration {
    private UnifiedMemoryIntegration() {}

    /** Prompt lines for live derived summaries/reflections, each citing its source ids. */
    static String derivedContext(Store store, String query, String work, long now) {
        if (store == null || !Phase16Flags.enabled(store, Phase16Flags.MEMORY)) return "";
        try {
            return derivedContext(store.narrative(), query, work, now, 3);
        } catch (RuntimeException ignored) {
            return "";
        }
    }

    static String derivedContext(NarrativeMemory.Persistence p, String query, String work, long now, int limit) {
        if (p == null) return "";
        List<UnifiedMemoryLedger.Derived> live = UnifiedMemoryLedger.liveDerived(p, now);
        if (live.isEmpty()) return "";
        String q = query == null ? "" : query;
        String w = work == null ? "" : work.strip();
        StringBuilder out = new StringBuilder();
        int shown = 0;
        for (UnifiedMemoryLedger.Derived d : live) {
            if (shown >= Math.max(1, limit)) break;
            if (!w.isEmpty() && !d.workKey().isEmpty() && !d.workKey().equals(w)) continue;
            if (!q.isBlank() && !d.pinned() && !matches(q, d.text()) && !matches(q, d.kind())) continue;
            if (out.length() > 0) out.append('\n');
            String text = d.text();
            if (text.length() > 200) text = text.substring(0, 199) + "…";
            out.append('[').append(d.kind()).append("][出典: ").append(String.join(", ", d.sourceIds()))
                    .append("] ").append(Rules.redact(text));
            shown++;
        }
        return out.toString();
    }

    private static boolean matches(String query, String text) {
        if (text == null || text.isBlank()) return false;
        List<String> words = NarrativeMemory.prefilterWords(query);
        if (words.isEmpty()) return true;
        for (String w : words) if (text.contains(w)) return true;
        return false;
    }

    /** Creates a derived summary only with live source ids; returns null when sources are missing/deleted. */
    static UnifiedMemoryLedger.Derived putDerived(Store store, String kind, String text, List<String> sourceIds,
                                                 String workKey, long now, int importance, boolean pinned) {
        if (store == null || !Phase16Flags.enabled(store, Phase16Flags.MEMORY)) return null;
        try {
            String safe = Rules.redact(text == null ? "" : text);
            if (safe.isBlank()) return null;
            return UnifiedMemoryLedger.putDerived(store.narrative(), kind, safe, sourceIds, workKey, now, importance, pinned);
        } catch (RuntimeException ignored) {
            return null;
        }
    }

    static String diagnostics(Store store) {
        if (store == null) return "{}";
        try { return UnifiedMemoryLedger.summaryJson(store.narrative()); } catch (RuntimeException ignored) { return "{}"; }
    }
}

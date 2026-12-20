package dev.muse.plus;

/**
 * Phase 16 deletion fan-out called by Store deletion paths. Memory ledger tombstones are written by Store
 * itself; this hook propagates the same deletion to persisted humor/inside-joke and reflection ledgers using
 * the caller's own deletion-generation-guarded narrative handle (never a different Store instance).
 * It is best-effort and never throws into Store's deletion transaction.
 */
final class Phase16DeletionHooks {
    private Phase16DeletionHooks() {}

    static void onEntryDeleted(NarrativeMemory.Persistence p, long entryId, String text, long now) {
        if (p == null || entryId <= 0) return;
        try {
            String source = UnifiedMemoryLedger.ENTRY_PREFIX + entryId;
            try { HumorStateStore.onMemoryDeleted(p, source, text, now); } catch (RuntimeException ignored) {}
            try { StructuredReflectionLedger.onSourceDeleted(p, source, text, now); } catch (RuntimeException ignored) {}
        } catch (RuntimeException ignored) {}
    }

    static void onWorkDeleted(NarrativeMemory.Persistence p, String title, String workKey, long now) {
        if (p == null) return;
        try {
            try { HumorStateStore.onWorkDeleted(p, workKey, title, now); } catch (RuntimeException ignored) {}
            try { StructuredReflectionLedger.onWorkDeleted(p, workKey, title, now); } catch (RuntimeException ignored) {}
        } catch (RuntimeException ignored) {}
    }
}

# Phase 18 Schema v6 Migration and Unified Memory Ledger Report

## 1. Scope and branch

- Branch: `integration/phase18-memory-intelligence`, base `integration/phase16-unified-experience` (`745e355`).
- Goal (Phase 1): compare the PR #24 `UnifiedMemoryLedger` with the schema v6 implementation on
  `origin/feature/phase16-memory-reliability` (`1c6428e`) and remove double ledger/deletion management.
- No new database file, no embedding model, no GPU/paid API, and no release/signing key change.
- Reference branches inspected: `feature/phase16-memory-reliability`, `research/personality-shared-memory-lab`,
  `research/personality-shared-memory-gpu-lab`, `research/astra-phase15-independent-review`. Only portable
  schema/search/retention code was ported; research branches are not merged.

## 2. Decision: one canonical memory ledger

Before Phase 18 the product had two parallel ledgers:

1. PR #24 `UnifiedMemoryLedger` stored derived records/tombstones under the narrative key
   `phase16:memory:ledger` (JSON), while `Store.delete` also propagated through `Phase16DeletionHooks`.
2. The feature-branch schema v6 implementation stored `derived_memories` / `derived_sources` /
   `deletion_tombstones` tables plus `entries.work_key` / `event_key` / `source_ids` / `pinned` /
   `archived` / retrieval counters and a durable SQLite postings index.

The feature-branch schema v6 tables are now the **single canonical long-term memory ledger**:

- `UnifiedMemoryLedger` remains the API used by Phase 16 cognition code, but when the
  `NarrativeMemory.Persistence` handle is backed by the real `Store` (new
  `NarrativeMemory.Persistence.storeBacking()` / `Store.storeBacking()`), every operation delegates to
  schema v6:
  - `putDerived` -> `Store.addDerivedWithData` (kind/scope/work_key/source_ids/importance/pinned);
  - `liveDerived` -> active `derived_memories` rows;
  - `derivedCount` / `summaryJson` / `deletedSources` / `isSourceDeleted` / `isTextDeleted` -> v6 tables;
  - `save` is a no-op on the Store path (no duplicate JSON write).
- Pure-JVM tests that use fake/in-memory `NarrativeMemory.Persistence` keep the original JSON fallback
  behavior for compatibility; no product path writes the duplicate ledger.
- `Store.delete` / `deleteWorkEntries` are the canonical deletion paths: they commit the durable
  marker + tombstone (id and 16-hex text hash only), erase dependent derived rows transitively, remove
  search postings and archive rows, and then call `Phase16DeletionHooks` only to synchronize the
  humor/reflection JSON feature caches (no second derived/tombstone ledger).

### One-time migration of the legacy Phase 16 narrative ledger

`Store.ensureV6Tables` calls `migrateLegacyPhase16Ledger(db)` once on open/upgrade when the key
`phase16:memory:ledger` exists:

- `deleted_hashes` become `deletion_tombstones` rows (`scope=legacy_hash`, `target_id=legacy_hash:<h>`,
  `text_hash16=<h>`, reason `legacy_ledger_migration`); raw text never enters tombstones.
- `deleted_sources` with valid v6 source-id forms (`entry:<digits>`, `derived:<digits>`, `event:<nonempty>`,
  `work:<nonempty>`) become tombstones; opaque pre-v6 `derived:d_*` ids are skipped because they are not
  valid v6 source ids.
- `derived` records are re-created in `derived_memories` + `derived_sources` only if at least one source
  is live in v6; `work_key`, `text`, `created_at` are kept, and `importance`/`pinned` are preserved in the
  `data` JSON column (read back by the ledger adapter). Records with no live normalized source are
  dropped fail-closed.
- The legacy narrative key is deleted in a `finally` block after migration so the old ledger cannot be
  read or written again. Malformed legacy JSON removes the key fail-closed.

## 3. Schema v6 delta (ported and hardened)

### Entries columns added (all existing rows keep safe defaults)

```sql
work_key            TEXT    NOT NULL DEFAULT ''
event_key           TEXT    NOT NULL DEFAULT ''
source_ids          TEXT    NOT NULL DEFAULT '[]'
pinned              INTEGER NOT NULL DEFAULT 0
archived            INTEGER NOT NULL DEFAULT 0
retrieval_count     INTEGER NOT NULL DEFAULT 0
last_retrieved_at   INTEGER NOT NULL DEFAULT 0
deletion_generation INTEGER NOT NULL DEFAULT 0
```

Indexes: `idx_entries_work_key`, `idx_entries_event_key`, `idx_entries_updated`,
`idx_entries_kind_updated`.

### New tables (same `muse.db`, no second DB)

- `derived_memories(id, kind, scope, work_key, source_ids, generation, text, data, created_at, updated_at, status)`
- `derived_sources(source_id, derived_id)` + reverse index
- `deletion_tombstones(generation, scope, target_id, text_hash16, deleted_at, reason)` + target/hash indexes
- `memory_search_docs`, `memory_search_postings`, `memory_search_stats`, `memory_search_meta`
  (SQLite postings index; tokenizer stays the existing `MemoryIndex` Japanese bigram + Han unigram +
  Latin word implementation, no new native library or FTS table).

`deletion_state` from v5 is retained; its monotonically increasing `generation` is the fence used by
`addDetailed`/`addDerived`/derived deletion and by `Store.narrative()` epoch/consent guards.

### Phase 18 hardening beyond the reference branch

- `Store.write` and `addDerivedWithData` refuse text whose `PrivacySanitizer.textHash16` appears in
  `deletion_tombstones` (`isTextTombstoned`): backup import / add of a deleted memory or derived text is
  blocked after deletion and after restart.
- `UnifiedMemoryLedger` Store-backed adapter (above) removes double ledger management and legacy key
  migration preserves importance/pinned.
- `Store.relatedCandidates(query)` compatibility helper is capped by `SqliteMemorySearch.CANDIDATE_LIMIT`
  (2000) over the durable index; `RELATED_CANDIDATE_CAP` kept for Phase 16 device tests.
- `SharedExperienceMemory` uses `Store.addDetailedAt(...)` so virtual long-term evaluations and imported
  shared experiences can set the real event time while still going through the generation/tombstone
  guarded write path.
- Search abstention uses `SqliteMemorySearch.MIN_COVERAGE = 0.45` over pure Han/Latin/digit query terms
  (see `FAILURE_CASES.json` for the residual limitation).

## 4. Migration procedure, rollback and restart safety

- Fresh DB: `Store.onCreate` creates v6 tables/indexes directly.
- Existing v3/v5 DB: `Store.onUpgrade` applies the prior DDL steps and then `upgradeToSix(db)`:
  `ALTER TABLE` missing columns, create v6 tables/indexes, backfill `work_key` from explicit
  `ViewingSession` tags, set `deletion_generation`, and backfill the postings index from existing live
  memory rows.
- All upgrade DDL/backfill runs inside `SQLiteOpenHelper`'s upgrade transaction. A failing migration throws
  and rolls back: the legacy database stays readable at its old user_version with its original rows
  intact (verified by `failedMigrationRollsBackAndLeavesLegacyDatabaseReadable`).
- `Store.onOpen` runs an idempotent `ensureV6Tables` (CREATE IF NOT EXISTS / INSERT OR IGNORE) for
  databases opened by earlier builds of the same version.
- `recoverPendingStoreMutations` completes interrupted entry/work/derived/source deletion after restart;
  durable markers are only cleared after physical deletion succeeds. `completeEntryDelete` /
  `completeWorkDelete` are called by `CompanionMemory` after the episodic mirror is erased.
- Export/backup import still works for fresh live text; deleted ids/hashes cannot be resurrected.

## 5. Verification evidence

Device tests on the dedicated Android 15 (API 35 x86_64) emulator (`Phase15QA`, port 5580), synthetic
data only:

- `Phase16MemorySchemaDeviceTest`: **8/8 PASS**
  - `migratesV5DatabasePreservingRowsAndBuildsV6Structures`
  - `migratesVersion3DatabaseLikePublished051WithoutLosingData`
  - `failedMigrationRollsBackAndLeavesLegacyDatabaseReadable`
  - `entryDeleteCascadesDerivedClosureAndBlocksStaleWritersAfterRestart`
  - `workDeleteUsesStableKeyAndCascadesWithoutPrefixCollision`
  - `consentWithdrawalAndFullWipeClearDerivedStateAndTombstonesOnlyKeepIds`
  - `searchIndexFindsOldestRowBeyondFiveHundredAndRespectsFiltersAndDeletion`
  - `retentionArchivesSoftlyProtectsPinsAndExplicitDeleteStillWins`
- `Phase16DeletionRestartDeviceTest`: **2/2 PASS** (commit marker then process halt; restart recovery
  removes rows, derived rows and index entries, no resurrection).
- `Phase16UnifiedDeviceTest`: **4/4 PASS** (Phase 16 ledger/humor/reflection deletion propagation,
  backup import tombstone guard, default-OFF flags, budget ledger wipe).
- `Phase18SharedMemoryDeviceTest`: **6/6 PASS** (see below), including
  `legacyPhase16LedgerMigratesOnceIntoV6Tables` which seeds the old narrative ledger, reopens the Store,
  verifies one-time migration into `derived_memories`/`deletion_tombstones` (importance/pinned preserved,
  legacy key removed, deleted text hash blocks resurrection) and verifies a second reopen does not duplicate.
- JVM: `Phase16MemoryFoundationTest`, `Phase16RetentionSimulationTest`, `Phase16MemoryIntegrationTest`,
  `Phase18SearchLogicTest` and the full suite (see `REGRESSION_REPORT.md`).

## 6. Residual limitations

- No physical device migration timing/storage measurement; emulator synthetic DBs only.
- Automatic forgetting is soft (`archived=1`, still visible/exportable); explicit user delete is physical
  and tombstoned. Pinned rows cannot be auto-archived but are always explicitly deletable.
- No cryptographic erase guarantee (SQLite `secure_delete`/`VACUUM` are not changed).
- Opaque legacy `derived:d_*`-only derived rows from the old narrative ledger are not migrated (fail-closed).
- Search energy floor is tuned on synthetic natural Japanese questions; no human relevance judgments yet.

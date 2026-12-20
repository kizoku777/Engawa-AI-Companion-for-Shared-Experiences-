# Agent 2 — Memory / Personality Handoff (Phase 18 canonical memory, PR #29)

Owner: Agent 2「記憶・人格担当」
Model: DeepSeek V4.1 Flash 1214 Free (`opencode/deepseek-v4.1-flash-free`) — unchanged throughout.
Worktree: `C:\Users\junca\.t3\worktrees\engawa-dev\engawa-t3-frontend-675f12021ffadc5f`
Branch: `engawa/t3-frontend`
Base: `origin/integration/phase18-canonical-memory` @ `8e91f740b222adb25b561f1c641f361881f0f099` (PR #29)

## Phase 0 — verified starting facts

- `git status --short` empty before any edit.
- v6 canonical schema in `Store.java` (entries, derived_memories, tombstones, deletion generation, `applyRetention`, deletion cascade on work/entry/text/source).
- Product memory base = `SharedExperienceMemory` on v6 `entries`; `UnifiedMemoryLedger` is only the pure-JVM fallback when `storeBacking()` is absent (not a live duplicate).
- `Phase17Coordinator` records observations through `SharedExperienceMemory.record(...)` into `entries`; derived rows via `store.addDerived*` (source-live + generation + text-tombstone guarded).
- Flags: `Phase17Flags` / `Phase18Flags` default OFF/LEGACY; recording and prompt wiring are debug opt-in only. No API calls made in this work.
- Existing eval evidence (already on disk under `engawa/quality/phase18/`, NOT re-run here): natural search 41 cases (34/34 hit, 7/7 abstain), 120 long-horizon comparisons, retention simulation 5 seeds.

## Audit findings (before edits)

### Duplicate memory
1. `SharedExperienceMemory.context(...)` (3 items / 240 tokens) did not dedupe near-identical bodies or repeated event keys; duplicate memories could consume the whole token budget and read unnaturally in the prompt.
2. When no line fit the token budget (first over-budget line skipped, next line only larger), `context` returned an empty context even though recall had hits.
3. `Phase17Coordinator.promptContext` / `chatPromptContext` built recall lines without dedupe and finally `clip(sb, 900/800)`, cutting mid-line and dropping sections arbitrarily.
4. `MemoryArchive` (gzip blob `archive:blob`) is still written on every `Store.recordEntryWrite` and loaded via `CompanionMemory.ensureEngine` → `store.memoryArchive()`; its search (`legacySearch`) has no product caller now that v6 `SqliteMemorySearch` is canonical. Store-owned; proposal in §Proposals, not edited here.

### Disconnected memory
- `SharedExperienceMemory.context` is wired in `CompanionMemory.promptContext` only behind Phase18 debug opt-in (`Phase18Flags.MEMORY_CONTEXT`); `Phase17Coordinator.promptContext`/`chatPromptContext` only behind `Phase17Flags.optIn`. Default LEGACY/SHADOW paths remain unchanged (intentional). Nothing in this change alters flags or defaults.

### Deletion resurrection
1. `Store.edit(id, body, weight)` does not check `isTextTombstoned` before writing the new body, so editing a live row to deleted text could reintroduce deleted content into the canonical table. `Store.java` is off-limits → proposal + regression test idea below.
2. Deletion tombstones store `entry:<id>` + 16-hex text hash, not `event_key`; re-recording the same `eventId` with different body text after deletion could create a fresh active row. Proposal below.
3. `UnifiedMemoryLedger` fallback already blocks resurrected derived rows by source/text hash (existing tests in `Phase16MemoryIntegrationTest`); v6 uses SQL tombstones. Verified no live duplicate path.

### API token consumption
- `context` default 3 items / 240 tokens via `CallBudget.estimateTokens`; rendered body clip 160 chars + hedge + citation.
- `Phase17Coordinator.promptContext` cap 900 chars, `chatPromptContext` cap 800 chars, each recall text clip 80/90 chars, up to 4 recalls. Character caps are not token estimates and the old final `clip` could chop a line and leave unreadable fragments that still cost tokens.
- No extra API calls are added by this change; all logic is local/pure.

## Scope declaration

Editable (this task):
- `engawa/app/src/main/java/dev/muse/plus/SharedExperienceMemory.java`
- `engawa/app/src/main/java/dev/muse/plus/Phase17Coordinator.java`
- `engawa/app/src/main/java/dev/muse/plus/MemoryRetention.java` (only if verified needed)
- `engawa/app/src/test/java/dev/muse/plus/Phase17PureIntegrationTest.java` / new `Phase18MemoryPersonalityJvmTest.java`
- `engawa/quality/t3-parallel/AGENT2_MEMORY_PERSONALITY_HANDOFF.md` and `engawa/quality/t3-parallel/agent2/*`

Not edited (off-limits / other agents):
- `Store.java`, `UnifiedExperienceController.java`, `UnifiedPerceptionRouter.java`, `MuseOverlay.java`, `AutonomyHost.java`, `ScreenAccess.java`, `Phase19*`, `SocialWeb*`
- README / PROGRESS / DEVELOPMENT_STATUS / MASTER_INTEGRATION_MATRIX.csv / RESEARCH_STATE.json / API_BUDGET_REPORT.md / QUALITY_FREEZE.md
- Existing `engawa/quality/phase18/*` evidence files
- Other worktrees

## Planned edits (minimal, evidence-based)

1. `SharedExperienceMemory`: extract pure `assembleContext(List<Recalled>, maxItems, maxTokens)` used by `context(...)`:
   - dedupe by live event key (or normalized body when no event key), dedupe citations;
   - pack whole rendered lines under token budget;
   - if nothing fits, clip the first line to the budget (never mid-render, never empty when recall is non-empty);
   - `context` fetches a wider recall window (`maxItems*3`) so dedupe can backfill up to `maxItems`.
2. `Phase17Coordinator`: extract pure `recallSection(...)` + `joinSections(...)` used by `promptContext` / `chatPromptContext`:
   - dedupe recall lines by id/normalized text, cap items, clip each item body as before (80/90 chars);
   - join whole newline-separated sections under 900/800 chars, dropping trailing sections that do not fit instead of cutting mid-line; a single oversized first section is clipped at its last complete line.
   - `Phase17Flags` / `recallCanonical` / shadow path untouched (source assertions in `Phase17PureIntegrationTest` remain true).
3. New JVM test suite `Phase18MemoryPersonalityJvmTest`:
   - context dedupe (same body / same event key), ≤3 items, ≤240 tokens, unique citations, budget fallback non-empty;
   - long-horizon (30/90/365/1095 days) retention score monotonic decay + uncertainty hedge rendering stays hedged, never promoted to fact;
   - inside-joke deletion/rejection permanence (`seed` blocked, freshness 0, `advance` never revives);
   - `PersonalityEvolution.forgetEvidence` recompute (`deletionRecomputes`, preference returns to baseline, replay consistent after reload);
   - `UnifiedMemoryLedger` no-resurrection after entry/work/text deletion;
   - `Phase17Coordinator.joinSections` / recall section no mid-line truncation and cap respected.

## Verification plan

```
$env:ANDROID_HOME = 'C:\Users\junca\AppData\Local\Android\Sdk'
.\gradlew.bat --offline --no-daemon :app:testDebugUnitTest `
  --tests "dev.muse.plus.Phase16Memory*" `
  --tests "dev.muse.plus.Phase16Retention*" `
  --tests "dev.muse.plus.Phase17*" `
  --tests "dev.muse.plus.Phase18*"
```
Record exact executed/failed/skipped counts. No emulator/device runs (3 agents parallel); JVM only. No paid API calls.

### Actual verification (2026-12-21 local)

Command run as above (`ANDROID_HOME=C:\Users\junca\AppData\Local\Android\Sdk`, `--offline --no-daemon`), exit 0, BUILD SUCCESSFUL. Raw log: `engawa/quality/t3-parallel/agent2/targeted_jvm_tests.log`.

| Suite | Tests | Failures | Errors | Skipped |
|---|---|---|---|---|
| Phase16MemoryFoundationTest | 4 | 0 | 0 | 0 |
| Phase16MemoryIntegrationTest | 5 | 0 | 0 | 0 |
| Phase16RetentionSimulationTest | 1 | 0 | 0 | 0 |
| Phase17ExperienceReplayTest | 1 | 0 | 0 | 0 |
| Phase17PureIntegrationTest | 17 | 0 | 0 | 0 |
| Phase18MemoryPersonalityJvmTest (new) | 12 | 0 | 0 | 0 |
| Phase18SearchLogicTest | 3 | 0 | 0 | 0 |
| **Total** | **43** | **0** | **0** | **0** |

Existing `engawa/quality/phase18/*` eval results (natural search 41 cases, 120 long-horizon comparisons, retention simulation 5 seeds) were NOT re-run or modified; they remain prior evidence on disk.

### Files changed by Agent 2

- `engawa/app/src/main/java/dev/muse/plus/SharedExperienceMemory.java` — pure `assembleContext(...)`: collapse duplicate `eventKey` and normalized bodies, unique citations, whole-line token packing, first-line clip fallback (non-empty context).
- `engawa/app/src/main/java/dev/muse/plus/Phase17Coordinator.java` — pure `recallSection(...)` / `joinSections(...)`: dedupe recall lines, whole-line character caps (900/800) with trailing-section drop instead of mid-line `clip`. Flags/shadow path untouched.
- `engawa/app/src/test/java/dev/muse/plus/Phase18MemoryPersonalityJvmTest.java` (new) — 12 JVM regression tests (context dedupe/budget/hedges, 30/90/365/1095-day retention, inside-joke rejection/deletion permanence, personality evidence recompute, ledger no-resurrection, section packing).
- `engawa/quality/t3-parallel/AGENT2_MEMORY_PERSONALITY_HANDOFF.md` — this document.
- `engawa/quality/t3-parallel/agent2/targeted_jvm_tests.log` — raw gradle output for the verification run.

No `Store.java` / `AutonomyHost.java` / `MuseOverlay.java` / `UnifiedExperienceController.java` / `UnifiedPerceptionRouter.java` / `ScreenAccess.java` / `Phase19*` / `SocialWeb*` / README / matrix / frozen-evidence edits. No commit-force, no main merge, no API calls, no emulator runs.

Risks:
- `Phase17PureIntegrationTest` contains source-text assertions (`shadowBody` must not contain `SharedExperienceMemory.recall`; `AutonomyHost`/`ChatPanel` wiring strings). Edits keep them intact.
- `SharedExperienceMemory.context` output ordering must stay stable (score order from `recall`) so prompt behavior does not regress.
- Token fallback must never exceed `maxTokens` (asserted in test).
- No schema/Store changes, so existing Android-only v6 tests are unaffected; run the targeted JVM set to confirm.

## Proposals for Store-owned follow-ups (not implemented here)

1. `Store.edit(id, body, weight)`: reject when `isTextTombstoned(body)` is true (return -1 / no-op) or when new body differs only in whitespace from a tombstoned hash. Regression idea: record entry → delete it → create another live entry → `edit(liveId, deletedBody, 3)` must fail and not change the row.
2. Tombstone by `event_key`: store `event:<eventKey>` in `deletion_tombstones` on delete so `SharedExperienceMemory.record` with the same `eventId` and different text after deletion fails closed rather than creating a new row. Regression idea: record `shared:web:e1` → delete → record `shared:web:e1` with new summary → must return -1 (or be suppressed).
3. Retire `MemoryArchive` write in `Store.recordEntryWrite` / `CompanionMemory.ensureEngine` now that v6 `SqliteMemorySearch` is canonical, or gate it strictly to legacy mode, to remove a duplicate persisted memory copy. Regression idea: after memory write, `store.memoryArchive()` blob is not grown in canonical mode; search still finds the entry via v6 index.

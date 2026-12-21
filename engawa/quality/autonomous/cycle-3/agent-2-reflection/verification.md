# Cycle 3 Agent 2 (memory / persona / shared experience) verification

- Model: `opencode-go/deepseek-v4.1-flash` (fixed; no fallback)
- Task: repair `phase16Reflection` standalone runtime path and keep legacy reflection fallback when no canonical source exists
- Base worktree: `t3/b9812ac9` (`16dc342`, contains PR #36 cycle-2 integration line)
- Scope changed: `AutonomyHost.java`, `MuseOverlay.java`, `Phase16ReflectionIntegrationTest.java`
- Paid API calls: 0 / GPU: 0 / new dependencies: 0 / new schema or DB: 0 / emulator used: no

## Defect and fix

Baseline (`16dc342`):
- `AutonomyHost.step` starts `memoryEntryId = -1`.
- `recordRuntimeExperience` returned `-1` unless debug `phase18SharedMemory` was on, so the canonical writer was skipped when only `phase16Reflection` was enabled.
- `maybeCanonicalReflection` returned `null` immediately on `memoryEntryId <= 0`.
- `MuseOverlay.rememberFrame` set `canonicalReflection = phase16Reflection || phase18ReflectionMemory`, suppressing legacy Phase 11 reflection even though no canonical reflection could be produced. Result: standalone `phase16Reflection` opt-in silently disabled all reflection.

Fix:
- `AutonomyHost.recordRuntimeExperience` now allows its existing consent-checked, deduplicated canonical source-entry write when any of `phase18SharedMemory`, `phase16Reflection`, or `phase18ReflectionMemory` is debug-enabled (`runtimeExperienceSourceEnabled`). Default OFF and release builds still fail closed before the write.
- `maybeCanonicalReflection` no longer requires a positive `memoryEntryId`; it first resolves the live source entry from the runtime writer, or falls back to the top live relevant canonical entry from `SharedExperienceMemory.recall` (`reflectionSourceEntryId`). It still requires permitted non-confidential observation, narrative/history consent, a live source entry, and the existing 60 s per-signature debounce.
- When non-unified Phase 17 explicit opt-in already persists structured reflection, the canonical writer yields to it so there is one writer. Combined Phase 18 shared memory still uses the same single `recordRuntimeExperience` call (no duplicate save); unified Phase 16/19 keeps the single unified speech path.
- `MuseOverlay` suppresses legacy reflection only when canonical reflection flags are on AND `canonicalReflectionGrounded` is true (current observation can write a canonical source or a live non-disabled/non-archived canonical memory row exists). With no canonical source, legacy Phase 11 reflection remains available.
- Extracted pure package-private helpers in `AutonomyHost` (`canonicalReflectionEnabled`, `runtimeExperienceSourceEnabled`, `canonicalReflectionGrounded`, `reflectionSourceEntryId`, `reflectionDebounced`, `persistStructuredReflection`) are called by the real runtime path and exercised directly by JVM regressions.

## Regression tests added (`Phase16ReflectionIntegrationTest`, 5 -> 9 tests)

1. `reflectionOptInAloneReachesCanonicalWriterAndKeepsLegacyFallback`: standalone reflection source writer gate, default-OFF false, grounded vs no-source fallback, consent/confidential block.
2. `standaloneReflectionSourceResolutionUsesMemoryEntryOrLiveRecall`: `memoryEntryId=-1` resolves a live recalled entry id; no live id never persists an ungrounded reflection.
3. `reflectionDebounceKeepsSixtySecondWindow`: same signature blocked below 60 s and allowed at 60 s.
4. `standaloneReflectionIsCitedToLiveSourceAndPurgedBySourceWorkAndTombstone`: actual `persistStructuredReflection` writes a `StructuredReflectionLedger` record and a `UnifiedMemoryLedger` derived `reflection` row citing live `entry:42` / evidence `entry:42`; source entry deletion removes both; tombstoned claim/source cannot be re-created; work deletion removes work-bound reflection and derived row from both ledgers.

## Local verification (JDK 17 Microsoft 17.0.20.1, `--offline --no-daemon`, `ANDROID_HOME` local SDK)

1. Baseline targeted JVM (before code change): `:app:testDebugUnitTest --tests dev.muse.plus.CoreProductP0RepairTest --tests dev.muse.plus.Phase16ReflectionIntegrationTest` -> BUILD SUCCESSFUL (8 tests; existing reflection test count 5). Log: `baseline-targeted.log`.
2. Targeted JVM after fix: same command -> BUILD SUCCESSFUL (12 tests: `Phase16ReflectionIntegrationTest` 9, `CoreProductP0RepairTest` 3; 0 failures). Log: `targeted-after.log`.
3. Android instrumentation compile after fix: `:app:compileDebugAndroidTestJavaWithJavac` -> BUILD SUCCESSFUL (compile only). Log: `androidtest-compile-after.log`.
4. Full JVM regression after fix: `:app:testDebugUnitTest --rerun-tasks` -> BUILD SUCCESSFUL; JUnit XML: **154 suites / 872 tests / 0 failures / 0 errors / 0 skipped**. Log: `jvm-full-after.log`.

## Before / after

- Metric: standalone `phase16Reflection` runtime reflection reachability, plus default-OFF/consent/deletion invariants.
- Baseline: `AutonomyHost.java:435-459,555-602` returns `memoryEntryId=-1` / `reflection=null` unless Phase 17 opt-in or Phase 18 `phase18SharedMemory` supplies an entry; `MuseOverlay.java:2592-2594` suppresses legacy reflection solely on `phase16Reflection`; existing tests only checked source strings.
- After: reflection-only debug opt-in writes one consent-checked, deduplicated canonical source entry and persists a structured reflection citing it (or resolves an existing live canonical entry); when no canonical source exists `canonicalReflectionGrounded` is false so legacy reflection is not suppressed. Source/work deletion and tombstones propagate through both the structured reflection ledger and derived memory ledger.
- Improved: true for the JVM-verified source-resolution/grounding/persistence/deletion contract.

## Not executed locally / residual

- No Android emulator or device was used. Android instrumentation tests (including new runtime coverage if later added) were compile-only locally; CI `android-tests` should execute them.
- The JVM regression exercises the pure helpers called by `AutonomyHost`/`MuseOverlay` against fake `NarrativeMemory.Persistence`, not a live Android `Store`/`RecyclerView` harness. Real SQLite consent-withdrawal/tombstone-recovery integration remains covered by existing Android instrumentation tests in CI (`Phase18ConsentWithdrawalDeviceTest` etc.) plus compile verification here.
- Legacy reflection fallback is verified by the pure grounding predicate; no real UI/emulator observation was performed.

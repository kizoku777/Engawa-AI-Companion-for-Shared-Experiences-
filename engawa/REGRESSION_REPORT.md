# Phase 16 Regression Report

> Current as of 2026-12-21 JST: PR #29 and #33 merged into main (`38c044b`). [Main CI run 50729300988](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions/runs/50729300988) succeeded. Older branch/draft descriptions are historical. Real-device/human acceptance and release gates remain pending. See [current status](DEVELOPMENT_STATUS.md).


Branch: `integration/phase16-unified-experience`  
Base: `650a21b` (`fix/phase15-release-reliability`; `39e8cb0` fix + docs; PR #22 was merged to `main` as `2c83d36` during verification, so the review PR contains only Phase 16 changes)  
Code commits: `b2f7e77` + `8deaef1` (stop/deletion fail-closed controller guard); final JVM, Android, probes, migration and build verification below run on HEAD  
Environment: Windows, JDK 17 (`C:\Program Files\Microsoft\jdk-17.0.20.101-hotspot`), Android SDK platform 35, **offline Gradle only** (`--offline`), no paid API, no GPU, no new external dependency. Android tests on dedicated isolated AVD `Phase15QA` (`ANDROID_AVD_HOME=%TEMP%\opencode\avd-phase15-release`, AVD API 35 x86_64, 320x640, `emulator-5580`); other emulators/worktrees untouched.

## 1. JVM unit tests (full suite)

- **131 suites / 687 tests / 0 failed / 0 errors / 0 skipped** (Phase 15.1 baseline was 123 suites / 647 tests; Phase 16 adds 8 suites / 40 tests, no existing test deleted; `StoreTest` (Android) updated for deletion tombstone import contract).
- Phase 16 test suites: `Phase16MemoryIntegrationTest`, `Phase16ReflectionIntegrationTest`, `Phase16HumorIntegrationTest`, `Phase16EmbodiedRouterTest`, `Phase16PerceptionAcousticTest`, `Phase16EscalationBudgetTest`, `Phase16UnifiedExperienceTest`, `Phase16EvaluationTest`.
- Evidence: `quality/phase16/after/jvm-summary.json`, `quality/phase16/after/jvm-xml/`.

## 2. Lint / build / release compile / APK

- `lintDebug`: **0 errors, 40 warnings** (same warning count as Phase 15.1 baseline; no new error).
- `assembleDebug`, `assembleDebugAndroidTest`, `compileReleaseJavaWithJavac`: **BUILD SUCCESSFUL**.
- APK: **111,034,091 bytes**, SHA-256 `143491cd92f76712f4a71e439e93c8f05e393d9d6716dd2dd51c62258e37d4b0` (prior Phase 15.1 debug APK 108,903,301 bytes; delta +2,130,790 bytes (+1.96%) from new Phase 16 production classes/dex and 12,204 bytes humor TSV assets). Verified copy saved outside repo: `C:\Users\junca\AppData\Local\Temp\opencode\phase16-verified\Engawa-0.6.0-phase16-debug.apk` with `.sha256`.
- APK audit: `quality/phase16/after/apk-audit.txt`; only new assets are `assets/humor/linear_authored.tsv` (3,229 B) and `assets/humor/mlp_authored.tsv` (8,975 B); no new native/model binary added.

## 3. Android 15 full instrumentation (dedicated emulator)

- Command: `adb -s emulator-5580 shell am instrument -w -r -e notClass dev.muse.plus.UpgradeFrom051Test -e rebindFixtureService true dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner`
- Result: **78 tests / 68 passed / 0 failed / 10 skipped** (the 10 skips are the same existing opt-in tests as Phase 15.1; elapsed 238.7 s). Phase 16 adds `Phase16UnifiedDeviceTest` 4/4 pass (501st+ memory retrieval with 516 rows, delete propagation + backup import refusal on real SQLite, default-off flags, budget ledger persistence + clearAll wipe).
- Emulator info: `ro.build.version.sdk=35; ro.build.version.release=15; ro.product.model=Android SDK built for x86_64; ro.product.cpu.abi=x86_64; sys.boot_completed=1; wm_size=Physical size: 320x640`
- Evidence: `quality/phase16/after/full-android-instrumentation-raw.txt`, `full-android-test-results.xml`, `full-android-test-summary.txt`, `emulator-Phase16QA-info.txt`, `full-android-elapsed.txt`.

## 4. Independent privacy probes

- Adapter `run_privacy_probes.py` (unchanged probe source) against code commit `0512814`: **12 tests / 0 failures / 0 errors** (12/12 pass).
- Evidence: `quality/phase16/after/audit-privacy-probes/SUMMARY.json`, XML and log.

## 5. Runtime reliability replay + fault injection

- `run_replay_suite.py` against `0512814`: **28 tests / 0 failures / 0 errors / 0 skipped**; includes FaultInjection 25/25, RuntimeReplay, LongRunStress, ApiRouteEval. No paid API called.
- Evidence: `quality/phase16/after/runtime-replay/` (`SUMMARY.json`, XMLs, `REPLAY_TRACE.json`, `FAULT_INJECTION_RESULTS.json`, `LONGRUN_RESULTS.json`, `API_ROUTE_RESULTS.json`).

## 6. 0.5.1 → 0.6 migration/update check

Disposable temporary keys only (generated under temp lab dir, deleted after run; never committed/registered). Results:
  - UPGRADE_CHECK_PASS
  - RESULT published 0.5.1-preview -> check-signed 0.6: rejected (INSTALL_FAILED_UPDATE_INCOMPATIBLE)
  - RESULT 0.5.1 source built SeedFrom051 wrote its own data and exported 6 memories as JSON
  - RESULT another-key 0.6 APK rejected while 0.5.1 data/DB stayed in place
  - RESULT same-key in-place update 0.5.1-preview -> 0.6.0-dev (check-signed): updatedOver051 passed
  - RESULT force-stop + restartedAfterForceStop: persona/memory state identical
  - RESULT fresh 0.6 install + 0.5.1 JSON import: 6 memories restored without duplicates
- Evidence: `quality/phase16/after/upgrade-check.log`; seeded export snapshot in `quality/phase16/after/upgrade-051-seed/` (synthetic 0.5.1 seed data, not user data).

## 7. Delete / process-kill / restart recovery

- Phase 1 (`clearAll` then abrupt `Runtime.halt`) exit 0 with expected process crash; phase 2 restart recovery `OK (1 test)` with no recallable memory.
- Evidence: `quality/phase16/after/kill-restart-phase1.txt`, `kill-restart-phase2.txt`.

## 8. ≥30 minute continuous soak

```
started=2026-12-20 20:37:43
finished=2026-12-20 21:08:47
elapsedSec=1864.0
exit=0
Time: 1,860.448
OK (1 test)
INSTRUMENTATION_CODE: -1
```
Soak device metrics (`soak-coving-31min-metrics.txt`):
```
coving_final device=Android SDK built for x86_64 sdk=35 minutes=31 elapsedMs=1860011 frames=620 engineSteps=620 decisions=620 spoken=1 speechCandidates=1 bodyOnly=0 repeatSuppressed=0 interruptGuards=0 quietBody=0 memoryBackedKept=1 modelRequests=44 actualApiCalls=0 actualCostUsd=0.0 engineMeanMs=3.0137 engineMaxMs=55.555 engineBytes=43729 warmPssKb=36257 finalPssKb=38012 warmJavaKb=3192 finalJavaKb=3908 warmNativeKb=6478 finalNativeKb=6855
source_note=appended by Phase 16 verification from device /sdcard/Download/engawa-phase7 (pulled after 31-min trial; 0 paid API calls)
```
- Test: `CoViewingProductDeviceTest#thirtyMinuteCoViewingTrial` on dedicated emulator with `-e engawaCoViewing true -e engawaCoViewingMinutes 31` (real-time elapsed ≥30 min).
- Evidence: `quality/phase16/after/soak-coving-31min-raw.txt`, `soak-coving-31min-status.txt`.

## 9. APK size / PSS / CPU (emulator snapshot; not physical device)

```
# Emulator snapshot on dedicated Phase15QA (API 35 x86_64); NOT physical Motorola edge 40

ro.build.version.sdk=35
ro.product.model=Android SDK built for x86_64
ro.product.cpu.abi=x86_64
pid=5645
--- dumpsys meminfo dev.muse.plus (key lines) ---
Java Heap:    11984                          41188
Native Heap:    28400                          32484
TOTAL PSS:    71633            TOTAL RSS:   196840      TOTAL SWAP (KB):        0
--- /proc/meminfo (key lines) ---
MemTotal:        2532436 kB
MemFree:          406684 kB
MemAvailable:    1553068 kB
--- top snapshot (dev.muse.plus / summary) ---
Tasks: 311 total,   1 running, 310 sleeping,   0 stopped,   0 zombie
Mem:  2532436K total,  2126972K used,   405464K free,    80088K buffers
PID USER         PR  NI VIRT  RES  SHR S[%CPU] %MEM     TIME+ ARGS
5645 u0_a178      10 -10  15G 190M 112M S 12.9   7.6   0:09.39 dev.muse.plus
--- cpuinfo (dev.muse.plus line) ---
```
- Emulator PSS/CPU numbers are not representative of Motorola edge 40 ARM64; real-device measurements remain unchecked in `REAL_DEVICE_CHECKLIST.md`.
- Evidence: `quality/phase16/after/device-metrics.txt`.

## 10. Synthetic offline experience comparison

- 5 domains (X, YouTube, Web, Anime, StudyReading) × 15 min = **40 before/after pairs**, source explicitly `synthetic_offline_replay_not_human_or_real_device`.
- Legacy baseline (existing gate heuristic + API convention): 40 speaks / 40 API-equivalent calls, 10 tense-scene speaks, 10 reading/study speaks.
- Integrated controller: **14 local utterances / 0 API calls**, 20 SILENT_EMBODIED (existing 53 clips), 6 silence; 0 user-speaking interruptions, 0 tense-scene speaks, 0 reading/study speaks; all 40 pairs changed.
- Local JVM latency probe: controller p50 90 µs / p95 191 µs / max 997 µs over 300 steps; 200 ledger ops total 307972 µs, 0 live derived after deletion.
- **No human evaluation and no real-device recording**; see `EXPERIENCE_COMPARISON.md`.

## 11. Known limits / release gates

- Physical Motorola edge 40 ARM64 testing, human funniness/naturalness evaluation and real paid-API billing validation were **not** performed.
- Release signing keys remain unregistered (CI `release-signed-apk` skipped); no release/tag/publication, no main merge; quality freeze continues.
- Character/UX branches remain held and unmodified in this branch; existing 53 actions/lip-sync/afterglow/gaze/veranda/onboarding preserved.
- Full residual failure/limitation list: `FAILURE_CASES.json`.
- **Note:** soak ran on the `b2f7e77` built APK (31-minute real-time co-viewing trial, flags default OFF); final HEAD `0512814` adds only a fail-closed controller guard for humor-level stop/deletion (debug `phase16Experience` path, OFF by default), covered by `Phase16UnifiedExperienceTest`; JVM, Android instrumentation, privacy/runtime probes, migration and kill/restart were re-run on final HEAD.

---

# Phase 18 Regression, Evaluation and Release-Gate Evidence

Branch `integration/phase18-memory-intelligence`, base `integration/phase16-unified-experience` (`745e355`).
Dedicated Android 15 emulator `Phase15QA` (API 35 x86_64, port 5580, isolated AVD home). No paid API,
GPU, human evaluation, physical device, release signing/publication or main merge was performed. All
new Phase 18 flags are debug-only and OFF by default; schema v6 migration/indexing and tombstone safety
are structural (see `SCHEMA_MIGRATION_REPORT.md`). Evidence is under `quality/phase18/`.

## 1. Full JVM unit suite

Command: `cmd /c "gradlew.bat --offline testDebugUnitTest"` from `engawa/` with the local JDK 17 and
Android SDK. XML reports: `app/build/test-results/testDebugUnitTest/TEST-*.xml`.

- Result: **134 suites / 695 tests / 695 passed / 0 failed / 0 skipped** (Gradle `testDebugUnitTest` BUILD SUCCESSFUL; `quality/phase18/jvm-summary.json`, `jvm-full-gradle.log`)
- Highlighted new/ported suites: Phase16MemoryFoundationTest 4/4, Phase16RetentionSimulationTest 1/1, Phase18SearchLogicTest 3/3, Phase16MemoryIntegrationTest 5/5, CompanionScenarioTest 8/8 — all pass
- `Phase16RetentionSimulationTest` wrote `app/build/phase16/retention_results.json` (100 rows = 5
  policies × 5 seeds × 30/90/365/1095 days), copied to `quality/phase18/retention_results.json`;
  adaptive retention keeps important recall 1.0 and old-noise retention 0 at all horizons with bounded
  active rows, pinned loss 0, resurrections 0.
- `Phase18SearchLogicTest` verifies NFKC width folding, Katakana→Hiragana folding, coverage-term rules
  and the deliberate kanji≠kana behavior.

## 2. Lint, release compile and debug APK

Command: `cmd /c "gradlew.bat --offline lintDebug compileReleaseJavaWithJavac assembleDebug assembleDebugAndroidTest"`.

- Lint result: **0 errors / 40 warnings** (same warning baseline: DefaultLocale 12, SetTextI18n 11, UseSwitchCompatOrMaterialCode 7, ClickableViewAccessibility 5, ViewConstructor 3, RtlHardcoded 1, UseCompatLoadingForDrawables 1; `quality/phase18/lint-summary.txt`, `lint-results-debug.xml`) (report copied to `quality/phase18/lint-results-debug.xml`).
- `compileReleaseJavaWithJavac` succeeded; `app-debug.apk` and the androidTest APK built.
- Debug APK size/SHA-256: `app-debug.apk` **111,234,203 bytes**, SHA-256 `007e681287ecc69ba7662ab3a55d3c34eba55e05261ca0ac8e3851709d1e832b`; androidTest APK 2,526,051 bytes, SHA-256 `39b651c4038fb20fe092fa74a848abac0ca99e3a31d49b851df18fe09f731777`; verified copy kept at `C:\Users\junca\AppData\Local\Temp\opencode\phase18-verified\Engawa-0.6.0-phase18-debug.apk` (same SHA-256); see `quality/phase18/apk-audit.txt` (verified copy kept outside the repository; release signing
  remains unconfigured and `release-signed-apk` stays skipped).

## 3. Android 15 emulator: focused schema/shared-memory tests

All on the dedicated emulator only (never other sessions' emulators). Synthetic DBs/prefs sandboxes.

| Test class | Result | Coverage |
| --- | --- | --- |
| `Phase16MemorySchemaDeviceTest` | 8/8 PASS | v3/v5→v6 migration, failed-migration rollback, entry/work deletion derived closure, stale generation rejection, consent/full wipe, index >500, retention/pin/delete |
| `Phase16DeletionRestartDeviceTest` | 2/2 PASS | durable marker commit then halt; restart recovery removes rows/derived/index, no resurrection |
| `Phase16UnifiedDeviceTest` | 4/4 PASS | >500 candidate retrieval, Phase16 ledger/humor/reflection deletion propagation, backup import tombstone guard, default-OFF flags, budget ledger wipe |
| `Phase18SharedMemoryDeviceTest` | 6/6 PASS | structured shared experiences/idempotency/hedging, bounded cited opt-in context & adaptive archiving, reflection evidence + deletion cascade, humor cooldown/rejection/interruption/deletion, restart tombstones + import resurrection guard, one-time legacy ledger migration into v6 (importance/pinned preserved, reopen idempotent) |

Focused log: `quality/phase18/phase18-device-tests.txt`.

## 4. Android 15 emulator: full instrumentation regression

Command: `am instrument -w -r -e notClass dev.muse.plus.UpgradeFrom051Test -e rebindFixtureService true dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner`
(all opt-in tests with `Assume` skip when their arguments are absent).

- Result: parsed 98 tests: passed=82 failed=0 skipped=16 (instrumentation excluding UpgradeFrom051Test; 0 failures, elapsed 444.4 s. The 16 skips are opt-in: 10 pre-existing Phase-16-base skips + 2 `Phase16DeletionRestartDeviceTest` requiring `phase16Kill=1` (run separately 2/2 PASS in the focused run) + 1 benchmark requiring `phase16Bench=1` (run separately 1k/10k/100k/300k) + 3 Phase18 evaluation classes requiring `phase18Eval=1` (run separately, all pass). Logs: `quality/phase18/full-android-instrumentation-raw.txt`, `full-android-test-results.xml`, `full-android-elapsed.txt`.)
- Logs: `quality/phase18/full-android-instrumentation-raw.txt`,
  `quality/phase18/full-android-test-summary.txt`,
  `quality/phase18/full-android-test-results.xml`; elapsed in `full-android-elapsed.txt`.
- `UpgradeFrom051Test` remains a separate manual/CI upgrade check and is excluded from this suite as in
  Phase 16; no live 0.5.1 upgrade test was claimed here beyond the schema v3 migration test.

## 5. Phase 18 evaluations (opt-in `-e phase18Eval 1`, synthetic only)

| Evaluation | Result | Evidence |
| --- | --- | --- |
| Natural Japanese questions over 6,017 memories | 34/34 expected memories hit@10 & top-1 (general index and product layer); 7/7 abstention (6 unknown + 1 kanji-kana limitation); 0 false grounding; legacy newest-500 baseline 0/34; hedge 2/2 | `quality/phase18/phase18_natural_search_eval.json` |
| Virtual 30/90/365/1095-day usage + 120 conversation comparisons | 106/106 expected-memory hit & citation (100%), 14/14 abstention, 4/4 hedge; baseline empty context 0 grounded; long-term important memories 6/6 alive at every checkpoint; low-value shared chatter 4/4 archived from day 90 (0 at day 30, <35-day policy floor); context tokens avg 36.825 / max 70 (cap 240) | `quality/phase18/phase18_longterm_eval.json`, `phase18_conversation_comparisons.csv` |
| Reflection evidence accuracy | 32 cases: 22/22 expected reflections created, required evidence & `evidenceFor` 100%, 36/36 cited ids valid/live, 0 fabricated, 4/4 corrections, 4/4 timing-blocked non-speakable, 8/8 unknown abstained, 2/2 deleted refused | `quality/phase18/phase18_reflection_humor_eval.json` |
| Humor appropriateness/safety | 46 cases: 12/12 positive grounded jokes with citation; 0 violations across cooldown (6), explicit rejection (8), interruption route gates (8), unknown (8), deleted (4) | same |
| API cost / budget | Cost upper bound from context +¥2.7840/month avg, +¥18.144/month at 240-token cap on 1,680 attempts; 60h `UnifiedBudgetGuard` simulation spent ¥276.9779 baseline vs ¥287.4755 with max context (remaining ¥212.5245), within ¥500 | `quality/phase18/phase18_longterm_eval.json` -> `cost_projection`, `budget_simulation`; `API_BUDGET_REPORT.md` |

**No human evaluation and no LLM-judge evaluation was performed**; all results are synthetic,
deterministic structural/rule metrics, not naturalness/funniness judgments.

## 6. Memory search benchmark (dedicated emulator, synthetic data)

`Phase16MemorySearchBenchmarkDeviceTest` with `-e phase16Bench 1 -e phase16BenchScales 1000,10000,100000,300000`
(Methods A–F; raw JSON under `quality/phase18/memory_search_benchmark_*.json`, flat CSV
`MEMORY_SEARCH_BENCHMARK.csv`). Selected durable-index rows (methods D/E/F; full table in CSV):
`300k: build 51,073 ms, index build 183,562 ms, DB 521,756,672 B (~497.6 MiB), postings 12,599,940, D/E/F gold Recall@10 1.0, D p50/p95/p99 2.554/4.195/4.408 ms, F 2.249/4.261/5.458 ms; legacy newest-500 B recall 0 (p50 970 ms), LIKE scan C p50 380 ms (recall 1), in-memory A p50 7.9 ms (recall 1, non-durable). At 1k/10k/100k, D/E/F recall 1.0 with index build 1.046/6.029/56.556 s and DB 1.64/15.79/163.62 MiB. Unknown abstained and deleted resurrections 0 at every scale; full 24-row table in `MEMORY_SEARCH_BENCHMARK.csv`.`

- Post-checks at every scale: unknown query abstained, deleted row resurrections 0.
- Emulator framework SQLite/Java x86_64, synthetic data only; 300k database is large (~500 MB class) and
  not a physical-device storage/thermal/battery measurement. Lexical BM25 cannot match pure semantic
  paraphrases with no shared terms (see `FAILURE_CASES.json`).

## 7. Invariants and release gate

- Single canonical v6 ledger: `UnifiedMemoryLedger` delegates to Store v6 on real handles; legacy
  `phase16:memory:ledger` migrated once and removed; Store deletion + tombstones + postings removal are
  canonical; `Phase16DeletionHooks` only synchronizes humor/reflection JSON caches.
- Deleted text hashes block resurrection through add/import after restart; stale writers from old
  generations are rejected; v3/v5 migration failure rolls back without data loss.
- All Phase 18 flags default OFF; `phase18MemoryContext` is the only product prompt hook and remains
  debug-pref-gated; recording/retention/bridge calls are opt-in APIs. No character/UX files were modified.
- No new paid API call, GPU use, signing-key registration, release/RC publication, or direct main push.
- Not executed / residual limits: human naturalness/insight/funniness evaluation, physical Motorola
  edge 40 validation, live DeepSeek billing, release signing/publication; kanji↔kana reading limitation;
  synthetic-tuned abstention floor; legacy opaque `derived:d_*` records not migrated; automatic
  retention keeps <~35-day memories (so no archive at day 30). Full list: `FAILURE_CASES.json`.


## 8. PR #29 P0 repair addendum (2026-12-21)

Branch `integration/phase18-canonical-memory` (PR #29), base `main` `11cde2a`, before-repair head `f046236`,
code repair commit `233b0cc`. Full before/after P0 matrix: `CORE_PRODUCT_INTEGRATION_REPORT.md`; evidence files:
`quality/phase18/p0-repair/`.

### 8.1 Environment and commands (offline, no paid API, no GPU)

- Windows worktree `p29-repairs`, JDK 17 (`C:\Program Files\Microsoft\jdk-17.0.20.101-hotspot`), Android SDK 35,
  Gradle wrapper offline (`--offline`), dedicated emulator `emulator-5580` (`Phase15QA`, Android 15 / API 35 x86_64).
- JVM: `cd engawa && gradlew.bat --offline testDebugUnitTest`
- Build/lint: `gradlew.bat --offline lintDebug assembleDebug assembleDebugAndroidTest compileReleaseJavaWithJavac`
- Android 15 full suite (fixture `MuseFixture-debug.apk` installed, CI-equivalent exclusions):
  `ANDROID_SERIAL=emulator-5580 gradlew.bat --offline :app:connectedDebugAndroidTest -Pandroid.testInstrumentationRunnerArguments.notClass=dev.muse.plus.UpgradeFrom051Test -Pandroid.testInstrumentationRunnerArguments.rebindFixtureService=true`

### 8.2 Results (after P0 repair)

- **JVM full suite:** **150 suites / 805 tests / 0 failed / 0 errors / 0 skipped** (baseline PR #29 before repair:
  149 suites / 801 tests; added `PrivacySanitizerTest.phoneFollowedByCardStillRedactsCardNumber` + new
  `CoreProductP0RepairTest` 3 tests; no existing test deleted, skipped or relaxed).
- **Lint/build:** `lintDebug` **0 errors / 51 warnings** (warnings are pre-existing UI accessibility/locale/text
  items in `MuseOverlay`/UI code; none in the new repair files); `assembleDebug`, `assembleDebugAndroidTest`,
  `compileReleaseJavaWithJavac` **BUILD SUCCESSFUL**. Debug APK 113,683,757 bytes, SHA-256
  `32e54a24b6551799cdb5b0e325741c7a655ce60fdfa423658ff6a96f496e9baa`.
- **Android 15 full device suite:** **114 tests / 93 passed / 0 failed / 21 skipped** (XML
  `full-android-results.xml`; Gradle console summary "Finished 135 tests" is the runner progress counter, XML
  totals are authoritative). The 21 skips are the pre-existing opt-in soak/benchmark/evaluation and two-stage
  deletion-restart tests that require explicit runner arguments; no test was deleted or newly skipped.
  - `ScreenObservationTest`: 4/4 pass, including `autonomousEngineReactsOnTheDeviceWithoutAModel` (default
    retention keeps no screen text) and fixture observation.
  - New `Phase18CanonicalRuntimeDeviceTest`: 3/3 pass ? default-off inertness and opt-in unified controller +
    canonical memory/reflection/humor/rejection writes, each looped over normal `device` and `cloud`+`deepseek`
    (offline, zero paid calls).
  - `Phase17DeviceTest` 6/6, `Phase18SharedMemoryDeviceTest` 6/6, `Phase16UnifiedDeviceTest` 4/4, `StoreTest` 4/4,
    `Phase16MemorySchemaDeviceTest` 8/8 pass.
- **Focused P0 tests:** `CoreProductP0RepairTest` 3/3 (budget defaults/FX, live remaining fraction including
  held/unknown reservations, runtime call paths and absence of hardcoded 0.8), `PrivacySanitizerTest` all pass
  including phone?card regression.
- **CI (after push):** GitHub Actions `Engawa APK` run [50650072881](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions/runs/50650072881) on commit `b102c7e`: **debug-apk success, android-tests success, upgrade-from-051 success**, release-signed-apk skipped (pull_request). The `upgrade-from-051` job covers the published
  0.5.1-preview data writer, same-key in-place update, force-stop, uninstall + JSON import checks in `ci/check-upgrade.sh`;
  it was not run locally. A docs/evidence follow-up commit re-triggers CI; final head checks are tracked on PR #29.
- **Not run in this repair pass:** physical Motorola edge 40 evaluation, approved live paid DeepSeek billing
  reconciliation, release signing/publication. Public-release freeze remains; see `QUALITY_FREEZE.md` and
  `FAILURE_CASES.json` `P29-F01..F04`.

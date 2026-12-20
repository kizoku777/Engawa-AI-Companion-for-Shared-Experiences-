# Phase 16 Regression Report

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

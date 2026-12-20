# Regression Report — Phase 19 Social & Web Screen Understanding (with Phase 16 baseline)

Branch: `integration/phase19-social-web-understanding`  
Base: `origin/main` `11cde2aa40a8d704476943e2fb327fc50b7ea2eb` (Phase 16 merged via PR #24)  
Environment: Windows, JDK 17 (`C:\Program Files\Microsoft\jdk-17.0.20.101-hotspot`), Android SDK platform 35, **offline Gradle only** (`--offline`), **0 paid API calls**, no GPU, no new external dependency. Android tests ran on a dedicated isolated AVD `EngawaP19` (`ANDROID_AVD_HOME=%TEMP%\opencode\avd-phase19`, generic profile API 35 x86_64, 320x640 mdpi, `emulator-5598`); other emulators/worktrees were not touched. Evidence directory: `engawa/quality/phase19/after/`.

## P19-1. JVM unit tests (full suite)

- **132 suites / 697 tests / 0 failures / 0 errors / 0 skipped** (Phase 16 baseline 131 suites / 687 tests; Phase 19 adds 1 suite / 10 tests, no existing test deleted or relaxed). `Phase19SocialWebTest`: **10/10 pass** (proxy fixture evaluation/scorecard, flags, YouTube/X/Web rules, missing/injection/PII, Router LEGACY/SHADOW/ON separation, Controller local text + API block, existing Ledger persistence/deletion propagation, 120/hour consultation cap).
- Command: `.\gradlew.bat --offline --no-daemon :app:testDebugUnitTest :app:lintDebug :app:assembleDebug :app:assembleDebugAndroidTest :app:compileReleaseJavaWithJavac --console=plain`
- Evidence: `quality/phase19/after/jvm-summary.json`, `quality/phase19/after/jvm-xml/`, `quality/phase19/after/build-lint-gradle.log`.
- Note: re-running full JVM also regenerates the Phase 16 `quality/phase16/*` timing summaries; those generated files were restored to base so Phase 16 baseline evidence is untouched. Phase 19 writes only `quality/phase19/`.

## P19-2. Lint / build / release compile / APK

- `lintDebug`: **0 errors, 40 warnings** (same 40 warnings as Phase 16 baseline; no new error/warning rule).
- `assembleDebug`, `assembleDebugAndroidTest`, `compileReleaseJavaWithJavac`: **BUILD SUCCESSFUL**.
- Debug APK: **111,204,811 bytes**, SHA-256 `28a66b4fc8b0b3e2f236c3adc1f9dd59404fd79ca874cdaf18b87eaee196f95e` (Phase 16 debug APK 111,034,091 bytes; delta **+170,720 bytes / +0.15%** from Phase 19 production classes; no new native/model assets). This is a debug/test-signed candidate, not a release-signed or published APK.
- `app-debug-androidTest.apk`: 2,448,495 bytes, SHA-256 `f4d1adf49fa9897cdca3689d55a3b9c075e56009dd14a32742bce549627bf798`.
- APK audit: **706 entries**, **0 forbidden research/test entries**, 238 asset entries; `assets/humor/*` and existing ML Kit/SenseVoice/YAMNet/ONNX entries are the same set as Phase 16; the evaluation fixture, raw research OCR data and test APKs are **not bundled**. No new OCR/ASR/model weights (0 files / 0 bytes).
- Evidence: `quality/phase19/after/build-summary.txt`, `lint-summary.txt`, `apk-audit.txt`.

## P19-3. Android 15 full instrumentation (dedicated emulator)

- Command: `adb -s emulator-5598 shell am instrument -w -r -e notClass dev.muse.plus.UpgradeFrom051Test -e rebindFixtureService true dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner`
- Result: **80 tests / 70 passed / 0 failed / 10 skipped** (same 10 existing opt-in skips as Phase 16; elapsed **222.7 s**, summary `OK (80 tests)`). Phase 16 baseline was 78 tests / 68 passed / 0 failed / 10 skipped; Phase 19 adds `Phase19SocialWebDeviceTest` **2/2 pass**:
  - `realStoreV5PersistsScreenMemoryAndDeletionConsentWipePropagate`: real SQLite schema stays **v5**; default LEGACY; debug explicit opt-in; `SocialWebExperienceBridge.remember` persists to existing `entries` + `UnifiedMemoryLedger`; duplicate observation returns -1; `Store.delete` cascades to derived ledger and tombstones the source; `withdrawNarrativeConsent` deletes `source=screen19` entries and tombstones the derived source; `clearAll` leaves no screen rows/keys.
  - `mockOverlayExecutionPathRunsPhase19OnStoresAndShadowIsWriteFree`: real `MuseOverlay` mock path in explicit opt-in mode produces `画面理解19 mode=on` diagnostics, persists real Store v5 memory + derived ledger + `画面理解 Phase19` decision trace; in SHADOW mode counters increase, report exposes diagnostics, and **zero** Phase 19 memory rows/traces are written.
- Existing device regressions pass including `Phase16UnifiedDeviceTest` (4/4), `StoreTest`, `NarrativeTest`, `ConsentDeviceTest`, `Phase14DeviceTest`, `ScreenObservationTest` (4/4), `ActivityTest`, `OverlayTest`, `CharacterPackTest`, `Phase9DeviceTest`.
- Emulator info: `ro.build.version.sdk=35`, `ro.build.version.release=15`, `ro.product.model=Android SDK built for x86_64`, `ro.product.cpu.abi=x86_64`, `sys.boot_completed=1`, `wm size 320x640`, `density 160`.
- Environment note (honest): the first AVD was created with the `pixel_6` device profile then config-edited to 320x640. On that profile the fixture `Reader`'s ActionBar overlapped the lesson text (`TextView` at `[0,0][320,40]` hidden behind the ActionBar); **unmodified base `11cde2a` APK also failed** `ScreenObservationTest#oneTapSeesReaderAndConversationOperatesIt` there. Recreating the AVD with the generic profile matching the Phase 16 baseline (`avdmanager ...` without `-d`, 320x640 mdpi) fixed the fixture rendering; the full suite then passed 0 failures on an idle host. No product code was changed for this. (Earlier `Phase9DeviceTest` frame-stall failure during a test run with concurrent Gradle/host load passed individually in 2.18 s and passed in the idle full-suite rerun.)
- Evidence: `quality/phase19/after/full-android-instrumentation-raw.txt`, `full-android-test-summary.txt`, `full-android-test-results.csv`, `emulator-EngawaP19-info.txt`.

## P19-4. 0.5.1 → 0.6 migration / update check

- Script: `engawa/tools/phase19/run_upgrade_check.ps1` (PowerShell port of `ci/check-upgrade.sh`; disposable keys generated and used only under `%TEMP%\opencode\phase19-upgrade-lab`, deleted at the end; never committed or registered; synthetic seed data only).
- Results (**UPGRADE_CHECK_PASS**, finished 2026-12-21 00:42:27):
  - Published `Engawa-0.5.1-preview.apk` SHA-256 matched pinned `09940282e8784df164e707b978ab6786fe6b62c86dd5de5bed3366c80e2e8879`.
  - Published 0.5.1-preview → check-signed 0.6: **rejected** (`INSTALL_FAILED_UPDATE_INCOMPATIBLE`, signature mismatch).
  - `SeedFrom051#seedAsA051User` ran on check-signed 0.5.1 copy and exported **6 memories** as JSON.
  - Other-key 0.6 APK while 0.5.1 data present: **rejected**; 0.5.1 database stayed in place.
  - Same-key in-place update 0.5.1-preview → 0.6.0-dev (check-signed): `UpgradeFrom051Test#updatedOver051` **passed** (settings, memories, narrative, permissions, budget, device-only, retired-model question).
  - Force-stop + restart: `UpgradeFrom051Test#restartedAfterForceStop` **passed** (persona state identical).
  - Fresh 0.6 install + 0.5.1 JSON import: `UpgradeFrom051Test#reinstalledAndImported051Export` **passed** (6 memories restored, second import not duplicated; documented non-JSON data absent).
- Not verified: persistent release signing key and release-key same-key update path (owner gate; release signing key remains unregistered).
- Evidence: `quality/phase19/after/upgrade-check.log`.

## P19-5. Delete / process-kill / restart recovery

- Phase 1 (`clearAll` then abrupt process kill): `INSTRUMENTATION_RESULT: shortMsg=Process crashed.` (expected abrupt exit).
- Phase 2 (restart recovery): `OK (1 test)` with no recallable memory.
- Evidence: `quality/phase19/after/kill-restart-phase1.txt`, `kill-restart-phase2.txt`.

## P19-6. ≥30 minute continuous soak

- Command: `adb -s emulator-5598 shell am instrument -w -r -e engawaCoViewing true -e engawaCoViewingMinutes 31 -e class dev.muse.plus.CoViewingProductDeviceTest#thirtyMinuteCoViewingTrial dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner`
- Result: **OK (1 test)**. Host wall time 00:42:43–01:22:20 (JUnit `Time: 2,376.412 s`; the emulator virtual clock ran slower than host wall time under shared host load), while the test's co-viewing loop ran its required internal **31.0 min** (`elapsedMs=1860016`, assertion passed) with **620 frames / 620 engine steps / 620 decisions**, 1 local spoken reaction, 44 model requests in mock/offline mode, **actualApiCalls=0**, `actualCostUsd=0.0`, `engineMeanMs=2.3758`, `engineMaxMs=28.204`, PSS 35,988→37,601 kB, Java heap 2,876→3,976 kB, native heap 6,268→6,911 kB (emulator x86_64, not physical device).
- Evidence: `quality/phase19/after/soak-coving-31min-raw.txt`, `soak-coving-31min-status.txt`, `soak-coving-31min-metrics.txt` (`coving_final` line).

## P19-7. LEGACY unchanged and old-vs-new comparison

- **LEGACY (default):** `phase19Mode` unset → `Phase19Flags` resolves `LEGACY`; `UnifiedPerceptionRouter.plan` Phase 19 branch does not run; `MuseOverlay` Phase 19 probes return immediately; no new normal setting; release always falls back to LEGACY. All existing JVM tests (687 baseline + 10 new) and all 80 Android instrumentation tests pass; `Phase19SocialWebTest` explicitly verifies LEGACY has no `socialWeb` plan payload, SHADOW attaches diagnostics only, and ON is required for writes/local screen decisions. `Store.java` only extends the `narrativeMemory` consent-withdrawal scope for `source=screen19` rows (no behavior change when no Phase 19 rows exist; no schema change; v5 verified on device).
- **Old-vs-new JVM proxy evaluation** (same frozen 84-screen Stage 2 DOM-proxy fixture; **not native Android, not human labels, not real API**; evidence `quality/phase19/SCORECARD.csv`, `scorecard.json`, `legacy_vs_phase19.json`, `EXPERIENCE_COMPARISON.generated.json`):

| Domain | Answerable (correct/total) Phase19 | Answerable accuracy | Legacy Phase16 accuracy | Unanswerable abstain | Category / Attribution / Title / Key point |
|---|---:|---:|---:|---:|---|
| X / SNS | 117/140 | **0.8357** | 0.4429 (62/140) | **1.0000** (32/32) | 1.000 / 1.000 / 0.964 / 0.607 |
| YouTube | 125/139 | **0.8993** | 0.4820 (67/139) | **1.0000** (32/32) | 1.000 / 1.000 / 1.000 / 0.745 |
| Web | 130/140 | **0.9286** | 0.4357 (61/140) | **1.0000** (32/32) | 1.000 / 1.000 / 1.000 / 0.821 |

- Revisit duplicate suppression (same screen observed 10 s later): **84/84 = 1.0000** Phase 19 vs **0/84** Phase 16 LEGACY (5 s window).
- **Issue #26 90% target for every domain is NOT achieved**: X 83.57% and YouTube 89.93% are below 90% on this proxy; Web 92.86% is proxy-only. `all_domains_90pct_each=false` is recorded in the scorecard. Real Android native AX/ML Kit/ASR measurement, human labels, real X-app screens and real DeepSeek API were not run.
- Language breakdown (answerable): X ja 31/35, en 50/60, zh-Hant 29/35, zh-Hans 7/10 (only 2 zh-Hans screens); YouTube ja 34/35, en 34/34, zh-Hant 28/35, zh-Hans 29/35; Web ja 30/35, en 33/35, zh-Hant 33/35, zh-Hans 34/35.

## P19-8. Independent privacy / fault probes and paid API

- Policy/privacy/fault probe harnesses from the Phase 16 baseline (`audit-privacy-probes`, runtime replay/fault injection) were **not re-run** on Phase 19 HEAD; the Phase 16 evidence at base `11cde2a` is preserved in `quality/phase16/after/`. Phase 19 adds no new network/API path and reuses `PrivacySanitizer`/`Rules`/`AutonomyPerception`/existing budget guards; the related JVM tests (`Phase15PrivacyIntegrationTest`, `Phase15ApiReliabilityContractTest`, `Phase16EscalationBudgetTest`, `Phase16UnifiedExperienceTest`, `Phase19SocialWebTest`) pass inside the 697-test JVM run. Real-device privacy/fault probes remain required for release gates.
- **Paid API calls: 0. GPU: none. CPU only.**

## P19-9. Known limits / release gates

- Proxy evaluation only; 90% acceptance (Issue #26) **not met** and not claimed. Physical Motorola edge 40 validation, human evaluation, real native X/YouTube screens, ML Kit signal quality, real ASR/playback audio, live DeepSeek quality/billing remain unverified.
- Phase 17 (PR #25: schema v6/persistent index/shared experience memory/personality/humor) and Phase 18 (PR #27: rendering/UX) are unmerged Draft PRs; Phase 19 uses existing Phase 16 hooks and does not reimplement or modify them. Adapter rewiring after their merge is pending.
- Release signing key is not registered; no main merge, RC, public release, tag or default ON. Quality freeze continues.
- Full residual list: `FAILURE_CASES.json` (Phase 16 `P16-*` cases preserved + Phase 19 `P19-F01`..`P19-F12`).

---

# Phase 16 Regression Report (baseline, preserved verbatim)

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

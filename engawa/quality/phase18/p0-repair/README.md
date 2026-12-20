# PR #29 P0 repair evidence (2026-12-21)

Branch `integration/phase18-canonical-memory` (PR #29), base `main` `11cde2a`, before-repair head `f046236`,
code repair commit `233b0cc` plus docs/evidence follow-up. All data is synthetic; zero paid API calls, zero GPU,
no physical device, no release/signing-key change. Dedicated Android 15 emulator: `emulator-5580` (`Phase15QA`,
API 35 x86_64); never touched `emulator-5596`/`emulator-5598`.

Before/after P0 matrix and DUP cleanup summary: `../../../CORE_PRODUCT_INTEGRATION_REPORT.md`.

| File | Contents |
| --- | --- |
| `jvm-summary.json` | Full JVM suite result: 150 suites / 805 tests / 0 failed / 0 errors / 0 skipped (before: 149/801; added privacy regression + 3 P0 contract tests) |
| `jvm-full-log.txt` | `gradlew --offline testDebugUnitTest` output |
| `build-lint-gradle.log`, `lint-summary.txt` | `lintDebug` 0 errors / 51 warnings (existing UI/locale/accessibility warnings; none in repair files); `assembleDebug`, `assembleDebugAndroidTest`, `compileReleaseJavaWithJavac` successful |
| `apk-audit.txt` | Debug APK size / SHA-256 recorded at verification time |
| `full-android-results.xml`, `full-android-log.txt`, `android-summary.txt` | CI-equivalent Android 15 connected suite (fixture installed, `UpgradeFrom051Test` excluded): 114 tests / 93 passed / 0 failed / 21 existing opt-in skips; new `Phase18CanonicalRuntimeDeviceTest` 3/3 pass; `ScreenObservationTest` 4/4 pass |
| `../README.md` | Phase 18 evidence index updated to point here |

Notes:
- `Phase18CanonicalRuntimeDeviceTest` loops every assertion over normal `device` and `cloud`+`deepseek` (offline,
  no key/shareContext) modes: default-off inertness; opt-in `PHASE16_UNIFIED` execution with schema v6 memory +
  reflection writes; opt-in local humor use + explicit rejection feedback writes.
- CI: GitHub Actions `Engawa APK` run [50650072881](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions/runs/50650072881) on commit `b102c7e`: **debug-apk success, android-tests success, upgrade-from-051 success**, release-signed-apk skipped (pull_request). The `upgrade-from-051` job covers the published 0.5.1-preview update/import
  checks. Local evidence does not claim a paid API billing reconciliation or physical-device evaluation. See
  `FAILURE_CASES.json` `P29-F01..F04`.

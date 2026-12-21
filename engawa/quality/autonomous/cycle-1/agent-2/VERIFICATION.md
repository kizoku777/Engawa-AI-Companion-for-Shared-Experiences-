# Phase 19 cycle-1 / agent-2 verification log

- Worktree branch: `t3/phase19-screen-understanding`
- Base main: `3a5ba66` (PR #29 Phase 18 canonical memory)
- Model: `opencode-go/deepseek-v4.1-flash` (fixed)
- Paid API calls: 0
- GPU: none
- New dependencies: none
- Environment: JDK 17.0.20.1, Android SDK via `%LOCALAPPDATA%\Android\Sdk`, Gradle `--offline --no-daemon`

## Commands and results

1. Targeted Phase 19 JVM test (includes frozen fixture evaluation writer):
   - `.\gradlew.bat --offline --no-daemon :app:testDebugUnitTest --tests "dev.muse.plus.Phase19SocialWebTest"`
   - Result: BUILD SUCCESSFUL; `Phase19SocialWebTest`: 13 tests / 0 failures / 0 errors / 0 skipped
     (after round 1: added title PII/injection isolation and observe-consent fail-closed tests).
2. Full JVM regression:
   - `.\gradlew.bat --offline --no-daemon :app:testDebugUnitTest`
   - Result: BUILD SUCCESSFUL; 151 suites / 818 tests / 0 failures / 0 errors / 0 skipped.
3. Android instrumentation test compilation (execution NOT performed; emulator prohibited this cycle):
   - `.\gradlew.bat --offline --no-daemon :app:compileDebugAndroidTestJavaWithJavac`
   - Result: BUILD SUCCESSFUL (includes `Phase19SocialWebDeviceTest` compile, observe=false memory block check).
4. Release Java compilation (release flag fail-closed check):
   - `.\gradlew.bat --offline --no-daemon :app:compileReleaseJavaWithJavac`
   - Result: BUILD SUCCESSFUL.

## Round 1 review fixes verified

- Title path (`pageTitle`/`windowTitle`): ScreenAccess redacts window title; SocialWebScreenEngine applies `AutonomyPerception.sanitize` + `Rules.redact` + handle anonymization via `rawOf`, flags `injectionQuarantined=true`/`sw_injection_quarantined`, and `localReaction`/`promptHint`/`memorySummary` redact outputs. JVM test injects email/phone/card/@handle/prompt injection through pageTitle and windowTitle and verifies no raw values leak.
- Observe consent fail-closed: `observe=false` yields blocked engine Observation (no title/url/content, SILENT, `sw_consent_denied`), router plan `socialWebActive=false`/`socialWeb=null`/`phase19_consent_required`/cloud flags false, bridge localReaction/promptHint/memorySummary empty, controller IGNORE with no API call; device-test also asserts memory write returns -1 with observe=false.

## Proxy evaluation (fixed DOM-proxy fixture; NOT device/human/real API)

| Domain | Before PR #30 | After | After key_point |
|---|---:|---:|---:|
| X / SNS | 117/140 = 0.8357 | 132/140 = 0.9429 | 49/56 = 0.8750 (was 0.6071) |
| YouTube | 125/139 = 0.8993 | 131/139 = 0.9424 | 47/55 = 0.8545 (was 0.7455) |
| Web | 130/140 = 0.9286 | 134/140 = 0.9571 | 50/56 = 0.8929 (was 0.8214) |

- Unanswerable abstain: 32/32 each = 1.0000, false answers 0.
- Revisit duplicate suppression: 84/84 = 1.0000 (Phase 16 LEGACY 0/84).
- Residual proxy failures kept: 22 (weak-reference noise; see `phase19/scorecard.json`).
- Legacy comparison: X 0.4429 / YouTube 0.4820 / Web 0.4357.

## Evidence files in this directory

- `phase19/scorecard.json`
- `phase19/SCORECARD.csv`
- `phase19/legacy_vs_phase19.json`
- `phase19/EXPERIENCE_COMPARISON.generated.json`

## Not executed / unresolved

- Dedicated AVD / physical Android instrumentation (`connectedDebugAndroidTest`) was not run this cycle.
- Physical Motorola edge 40, human labels/evaluation and real DeepSeek API billing reconciliation: 0 runs.
- Direct `Store.withdrawNarrativeConsent()` deletion of `shared:*` rows depends on the concurrent `Store.java` task; this branch writes `source=screen19` + `event_key=shared:<kind>:obs_*` and provides live overlay cleanup only.

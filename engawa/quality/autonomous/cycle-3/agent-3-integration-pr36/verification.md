# Cycle 3 / Agent 3 PR #36 integration repair verification (2026-12-21)

- Model fixed: `opencode-go/deepseek-v4.1-flash` (providerInstanceId: opencode). No model fallback/switch.
- Paid API calls: 0. GPU / Colab: 0 (CPU-only Gradle/JVM verification).
- New dependencies / external services / schema changes / new voice-output work: 0.
- Branch pushed: `integration/engawa-auto-a9bf6034-c1` (fast-forward only; PR #36 Draft unchanged in state) and `t3/bfc6dd6a`.

## Baseline (audited before repair)

- PR #36 head `16dc34202f6a871a5ba1969a9dcd7d0693365a28` was OPEN Draft / MERGEABLE / UNSTABLE.
- `git merge-base --is-ancestor 525562c origin/integration/engawa-auto-a9bf6034-c1` exit 1; `0996d41` exit 1. Docs/PR body wrongly said the approved fixture fix was already integrated.
- `git diff --check origin/main..16dc342` exit 2: trailing whitespace in `cycle-2/integration-pr36-c2/jdk17-full-jvm-androidtest-compile.log:2`, `jdk21-lint.log:2`, `jdk21-targeted-jvm-androidtest-compile.log:2`. `git diff --check 63c6e04..origin/t3/fix-android-tests-timeout-1` exit 2 on `cycle-2/agent-3-android-tests/fixture-assemble.log:2`.
- Post-push CI run `50753853721` (head `16dc342`): `android-tests` failure (108 passed / 1 failed / 21 skipped; `Phase19SocialWebDeviceTest.mockOverlayV3PathRunsPhase19OnStoresCanonicalMemoryAndShadowIsWriteFree` timeout `phase19 on report and canonical memory`); `debug-apk`/`upgrade-from-051` success, `release-signed-apk`/`eval` skipped.

## Repair commits

- `3d19e4f9faac9dcbf4cce43bbd0dcdfa29339b78` — `--no-ff` merge of approved `t3/fix-android-tests-timeout-1` `525562c0e748c0276fd13c4d380cf61fe0e0a051` (commits `0996d41` + `525562c`) on top of existing `16dc342` (first parent `16dc342`, second parent `525562c`). No force push, rebase, or head rewrite. No conflicts.
- `5f73dbabade37f8f9b1b19ba8f52735d6039b26f` — whitespace-only cleanup of the four cycle-2 logs (3 integration logs + merged `agent-3-android-tests/fixture-assemble.log`). Evidence content unchanged.

Verified on repair head `5f73dba`:

- `git merge-base --is-ancestor 525562c HEAD` exit 0; `0996d41 HEAD` exit 0; `16dc342 HEAD` exit 0; `origin/main HEAD` exit 0.
- `git diff 16dc342..3d19e4f` touches only `Phase19SocialWebDeviceTest.java` (+7/-1), `Reader.java` (+15, opt-in `separateLines`), and `cycle-2/agent-3-android-tests/` evidence. The device test adds `separateLines=true`, visible `出典: https://news.example.org/lighthouse`, and a grounded-body assertion; existing assertions remain and Stage 15 uncertain suppression/product code are unchanged.
- `git diff --check origin/main..5f73dba` exit 0.
- JSON parse OK for `FAILURE_CASES.json` and `RESEARCH_STATE.json`; strict `csv.reader` 64 rows all 8 columns.

## Local commands and results on `5f73dba` (`--offline --no-daemon`)

1. JDK17 (`C:\Program Files\Microsoft\jdk-17.0.20.101-hotspot`):
   `.\gradlew.bat --offline --no-daemon :app:testDebugUnitTest :app:compileDebugAndroidTestJavaWithJavac`
   - BUILD SUCCESSFUL in 3m12s; 154 suites / 868 tests / 0 failures / 0 errors / 0 skipped; `compileDebugAndroidTestJavaWithJavac` success (compile only).
   - Log: `jdk17-full-jvm-androidtest-compile.log`.
2. JDK21 (Temurin 21.0.7):
   `.\gradlew.bat --offline --no-daemon :app:testDebugUnitTest --tests dev.muse.plus.Phase18MemoryPersonalityJvmTest --tests dev.muse.plus.Phase19SocialWebTest --tests dev.muse.plus.Phase19Stage15CognitionTest --tests dev.engawa.policy.PrivacySanitizerTest --tests dev.muse.plus.RulesTest :app:compileDebugAndroidTestJavaWithJavac`
   - BUILD SUCCESSFUL in 1m27s; 5 suites / 71 tests / 0 failures / 0 errors / 0 skipped; AndroidTest compile success.
   - Log: `jdk21-targeted-jvm-androidtest-compile.log`.
3. JDK17 screen fixture build:
   `.\gradlew.bat -p tests/screen-fixture assembleDebug --offline --no-daemon`
   - BUILD SUCCESSFUL in 25s.
   - Log: `screen-fixture-assemble.log`.
4. Test-generated scorecard/quality files were restored to HEAD before commit.

## CI facts after repair

- PR #36 post-repair run `50756399997` (Engawa APK, head `5f73dbabade37f8f9b1b19ba8f52735d6039b26f`): conclusion **success**.
  - `debug-apk`: pass
  - `upgrade-from-051`: pass
  - `android-tests`: pass (Starting 130 tests on emulator-5556 API 35; Android 15 device results: **109 passed, 0 failed, 21 skipped**; screen fixture passed; periodic captions passed)
  - `release-signed-apk`: skipped (pull_request)
  - Engawa expression eval run `50756391326`: skipped
- Historical reference: fix branch `t3/fix-android-tests-timeout-1` @ `525562c` workflow_dispatch run `50751146502` all jobs success, android-tests 110 passed / 0 failed / 18 skipped (128 tests). Difference on PR #36 head: 2 additional `Phase17DeviceTest` tests from `16dc342` (130 total) and 21 skipped on this run; 0 failed.
- This verification record is committed in a docs-only follow-up commit after run `50756399997`; final head CI is recorded in the PR #36 body/checks.

## Unresolved / non-claims

- Local Android instrumentation remains compile-only (no emulator/physical device locally); PR-head CI emulator run `50756399997` is the runtime evidence.
- Physical device (Motorola edge 40), real screen/OCR, human evaluation, paid/live DeepSeek API, Issue #26 acceptance: not executed.
- `Phase17Coordinator.chatPromptContext` workKey runtime behavior passed CI instrumentation on run `50756399997`; real prompt token/billing reduction unmeasured.
- Main merge, release, tags, signing, default enablement, and new voice output were not performed; owner approval pending.

## Subsequent docs/readiness CI runs and whitespace finalization

- `cd367f2` CI run `50759799424` success; `e05cf68` CI run `50783874133` success (`debug-apk`/`upgrade-from-051`/`android-tests` pass; android-tests 130 tests = 109 passed / 0 failed / 21 skipped; `release-signed-apk`/eval skipped).
- `e05cf68` added three readiness docs with trailing whitespace; the final follow-up strips whitespace only and records the runs so `git diff --check origin/main..HEAD` exits 0. No product code/test/dependency/schema changes.

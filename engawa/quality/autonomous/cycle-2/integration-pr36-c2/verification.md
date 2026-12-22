# Cycle 2 integration verification (2026-12-21, corrected by Cycle 3 audit)

Model fixed: `opencode-go/deepseek-v4.1-flash` (providerInstanceId: opencode). No model fallback, no paid API, GPU 0, new dependencies 0.

## Correction of the original Cycle 2 record

The original version of this file claimed that PR #36 head `16dc34202f6a871a5ba1969a9dcd7d0693365a28` already contained approved `t3/fix-android-tests-timeout-1` `525562c0e748c0276fd13c4d380cf61fe0e0a051` and that `git diff --check` was clean. Both claims were false:

- `git merge-base --is-ancestor 525562c origin/integration/engawa-auto-a9bf6034-c1` exited 1 at `16dc342` (and `0996d41` also exited 1). The approved fixture fix was not in the PR branch tree.
- Post-push PR #36 CI run `50753853721` on `16dc342` failed `android-tests` (108 passed / 1 failed / 21 skipped; `Phase19SocialWebDeviceTest.mockOverlayV3PathRunsPhase19OnStoresCanonicalMemoryAndShadowIsWriteFree` timeout `phase19 on report and canonical memory`).
- `git diff --check origin/main..16dc342` exited 2 on trailing whitespace in three `cycle-2/integration-pr36-c2/` logs. Merging `525562c` also brings `cycle-2/agent-3-android-tests/fixture-assemble.log`, which had the same trailing whitespace.

## Integration repair (Cycle 3 audit)

- Base: existing Draft PR #36 head branch `integration/engawa-auto-a9bf6034-c1` at `16dc34202f6a871a5ba1969a9dcd7d0693365a28`.
- Merged approved `t3/fix-android-tests-timeout-1` `525562c0e748c0276fd13c4d380cf61fe0e0a051` (commits `0996d41` + `525562c`) with a `--no-ff` merge commit `3d19e4f9faac9dcbf4cce43bbd0dcdfa29339b78` whose first parent is `16dc342`; the existing head was not rewritten (no force push/rebase). No conflicts.
- Ancestry verified after the merge: `git merge-base --is-ancestor 525562c HEAD` exit 0, `0996d41 HEAD` exit 0, `16dc342 HEAD` exit 0, `origin/main HEAD` exit 0.
- Diff `16dc342..3d19e4f` contains only `Phase19SocialWebDeviceTest.java` (+7/-1), `Reader.java` (+15, opt-in `separateLines`), and the branch's `cycle-2/agent-3-android-tests/` evidence files. The mockOverlay v3 fixture now renders visible `出典: https://news.example.org/lighthouse` with `separateLines=true` and adds the grounded-body assertion; existing assertions (event_key, source/language/missing, deletion, write-free SHADOW, decision non-change) are retained. Stage 15 uncertain suppression and product code are unchanged.
- Commit `5f73dbabade37f8f9b1b19ba8f52735d6039b26f` stripped whitespace-only trailing spaces from the four logs (`cycle-2/integration-pr36-c2/` 3 logs and `cycle-2/agent-3-android-tests/fixture-assemble.log`); evidence content was not altered.
- No main merge/push, release/tag, default enablement, new dependency, schema change, paid API, GPU, or voice-output work. Android emulator/device not used locally.

## Local tests on repair head `5f73dba` (`--offline --no-daemon`)

| Command | Result |
|---|---|
| JDK17: `gradlew.bat --offline --no-daemon :app:testDebugUnitTest :app:compileDebugAndroidTestJavaWithJavac` | BUILD SUCCESSFUL in 3m12s; 154 suites / 868 tests / 0 failures / 0 errors / 0 skipped; AndroidTest compile success (compile only, not executed) |
| JDK21 (Temurin 21.0.7): `gradlew.bat --offline --no-daemon :app:testDebugUnitTest --tests dev.muse.plus.Phase18MemoryPersonalityJvmTest --tests dev.muse.plus.Phase19SocialWebTest --tests dev.muse.plus.Phase19Stage15CognitionTest --tests dev.engawa.policy.PrivacySanitizerTest --tests dev.muse.plus.RulesTest :app:compileDebugAndroidTestJavaWithJavac` | BUILD SUCCESSFUL in 1m27s; 5 suites / 71 tests / 0 failures / 0 errors / 0 skipped; AndroidTest compile success |
| JDK17: `gradlew.bat -p tests/screen-fixture assembleDebug --offline --no-daemon` | BUILD SUCCESSFUL in 25s (Reader `separateLines` compiles) |

New repair logs are under `quality/autonomous/cycle-3/agent-3-integration-pr36/` (`jdk17-full-jvm-androidtest-compile.log`, `jdk21-targeted-jvm-androidtest-compile.log`, `screen-fixture-assemble.log`). Logs in this cycle-2 directory remain the original Cycle 2 runs, with trailing whitespace only stripped.

Other checks: JSON parse OK for `RESEARCH_STATE.json` and `FAILURE_CASES.json`; strict `csv.reader` all 64 rows (header + 63 data) have 8 columns; `git diff --check origin/main..5f73dba` exit 0; `origin/main` is ancestor of HEAD.

## CI facts

- Pre-fix PR #36 head `63c6e04` run 50734277569: failure (android-tests 106 passed / 1 failed / 21 skipped, mockOverlay timeout).
- Immediate pre-repair PR #36 head `16dc342` run 50753853721: failure; `debug-apk` and `upgrade-from-051` success, `android-tests` failure (108 passed / 1 failed / 21 skipped, mockOverlay timeout), `release-signed-apk`/`eval` skipped.
- Approved fix branch `t3/fix-android-tests-timeout-1` @ `525562c` workflow_dispatch run 50751146502: all jobs success; android-tests 110 passed / 0 failed / 18 skipped (128 total).
- Post-repair PR #36 push run `50756399997` (Engawa APK, head `5f73dabade37f8f9b1b19ba8f52735d6039b26f`): **success**; `debug-apk` pass, `upgrade-from-051` pass, `android-tests` pass (Starting 130 tests on emulator-5556 API 35; Android 15 device results: **109 passed, 0 failed, 21 skipped**; screen fixture passed; periodic captions passed), `release-signed-apk` skipped, Engawa expression eval run `50756391326` skipped. The 130 total = 128 fix-branch tests + 2 added `Phase17DeviceTest` tests already in `16dc342`; skip count was 21 on this PR-head run (not 18), and 0 failed.

## Unresolved / handoff

- This record is committed in a docs-only follow-up after run `50756399997`; the follow-up commit does not change code/tests. Final PR #36 head CI is recorded in the PR body/checks.
- Android instrumentation (including new `Phase17DeviceTest` workKey scoping/fallback/deletion tests and `Phase19SocialWebDeviceTest`) executed in CI emulator on run `50756399997` but not locally; physical device / human evaluation not performed.
- `Phase17Coordinator.chatPromptContext` workKey is wired and pure-JVM verified; real Store end-to-end prompt and real token/billing reduction unmeasured.
- main merge / release / tags / default enablement require owner approval.

## Subsequent docs/readiness commits (Cycle 3 finalization)

- `cd367f245f96d7c592cf13b54e33cf7eb94314ea` (docs correction + cycle-3 logs) passed CI run `50759799424` (Engawa APK, head `cd367f2`): success; `debug-apk` pass, `upgrade-from-051` pass, `android-tests` pass (130 tests = 109 passed / 0 failed / 21 skipped), `release-signed-apk`/eval skipped.
- `e05cf683ea60c0d90aecb97c5ee7035f3c767723` (main readiness docs) passed CI run `50783874133` (Engawa APK, head `e05cf68`): success; same job results and android-tests 130 tests = 109 passed / 0 failed / 21 skipped.
- That commit added three readiness docs with trailing whitespace (`MAIN_MERGE_READINESS.md:3-4`, `FIRST_MILESTONE_CHECKLIST.md:3-4`, `UNINTEGRATED_AND_RISK_REGISTER.md:3-4`); the final follow-up strips whitespace only and records these runs so `git diff --check origin/main..HEAD` exits 0. Product code/tests/schema/dependencies unchanged.

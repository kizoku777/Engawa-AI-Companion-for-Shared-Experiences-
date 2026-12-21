# Cycle 2 integration verification (2026-12-21)

Model fixed: `opencode-go/deepseek-v4.1-flash` (providerInstanceId: opencode). No model fallback, no paid API, GPU 0, new dependencies 0.

## Integration

- Base: existing Draft PR #36 head branch `integration/engawa-auto-a9bf6034-c1` at `63c6e0454d20418ca77ca062dd5c8edca9686b8a`.
- Fast-forwarded PR #36 branch to approved `t3/sync-pr36-latest-main` `fc810972eaa22537a8c883e8ffc800c4d78930b1` (contains approved `t3/fix-android-tests-timeout-1` `525562c0e748c0276fd13c4d380cf61fe0e0a051` and merged latest `origin/main` `0c027390cbf95728ce527a886decdae35a83a698`).
- Merged approved `t3/workkey-scoped-memory-recall` `503230661b0ebc439c721dbba3feb3d1ce6e7566` with `--no-ff`; no conflicts.
- No force push, no rebase, no main push/merge, no existing branch/PR/artifact deletion. Android emulator/device not used.

## Local tests (`--offline --no-daemon`)

| Command | Result |
|---|---|
| JDK17: `gradlew.bat --offline --no-daemon :app:testDebugUnitTest :app:compileDebugAndroidTestJavaWithJavac` | BUILD SUCCESSFUL in 3m11s; 154 suites / 868 tests / 0 failures / 0 errors / 0 skipped; AndroidTest compile success (compile only, not executed) |
| JDK21 (Temurin 21.0.7): `gradlew.bat --offline --no-daemon :app:testDebugUnitTest --tests dev.muse.plus.Phase18MemoryPersonalityJvmTest --tests dev.muse.plus.Phase19SocialWebTest --tests dev.muse.plus.Phase19Stage15CognitionTest --tests dev.engawa.policy.PrivacySanitizerTest --tests dev.muse.plus.RulesTest :app:compileDebugAndroidTestJavaWithJavac` | BUILD SUCCESSFUL in 1m07s; 5 suites / 71 tests / 0 failures / 0 errors / 0 skipped; AndroidTest compile success |
| JDK21: `gradlew.bat --offline --no-daemon :app:lintDebug` | BUILD SUCCESSFUL; 0 errors / 51 warnings |

Logs in this directory: `jdk17-full-jvm-androidtest-compile.log`, `jdk21-targeted-jvm-androidtest-compile.log`, `jdk21-lint.log`.

Other checks: JSON parse OK for `RESEARCH_STATE.json` and `FAILURE_CASES.json`; strict `csv.reader` all 64 rows (header + 63 data) have 8 columns; `git diff --check origin/main..HEAD` clean; `origin/main` is ancestor of HEAD.

## CI facts

- Pre-fix PR #36 head `63c6e04` run 50734277569: failure (android-tests 106 passed / 1 failed / 21 skipped, `Phase19SocialWebDeviceTest.mockOverlayV3PathRunsPhase19OnStoresCanonicalMemoryAndShadowIsWriteFree` timeout).
- Approved fix branch `t3/fix-android-tests-timeout-1` @ `525562c` workflow_dispatch run 50751146502: all jobs success; android-tests 110 passed / 0 failed / 18 skipped (128 total; skip reduction from 3 PCM/VAD tests executing, no skip added/removed).
- PR #36 post-integration push CI: pending confirmation (not watched/polled per instruction).

## Unresolved / handoff

- PR #36 post-push CI result must be confirmed.
- Android instrumentation (including new `Phase17DeviceTest` workKey scoping/fallback/deletion tests and `Phase19SocialWebDeviceTest`) executed in CI emulator for branch fix run but not locally; physical device / human evaluation not performed.
- `Phase17Coordinator.chatPromptContext` workKey is wired and pure-JVM verified; real Store end-to-end prompt and real token/billing reduction unmeasured.
- main merge / release / tags / default enablement require owner approval.

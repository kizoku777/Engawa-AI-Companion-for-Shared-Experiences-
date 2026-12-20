# Cycle 2 integration candidate verification (2026-12-21)

- Candidate branch: `t3/integrate-approved-engawa-work` (Draft PR #33, updated via local branch `t3/integrate-approved-engawa-work-c2`)
- Base: `origin/main` `3a5ba662379c3416055045b61f1ace25aedaa0bc` (already an ancestor of PR #33 head `7cb598c`)
- Model: `opencode-go/deepseek-v4.1-flash` (fixed; no fallback)
- Paid API calls: 0 / GPU: 0 / new dependencies: 0 / Android emulator: not used

## Merged approved branches (`--no-ff`, no conflicts)

| Branch | Head SHA | Scope |
| --- | --- | --- |
| `t3/chatpanel-consent-persistence` | `a9cca7ae5c4d7e4c2ceeb43cdc1f6c865c8c1392` | Gate `AdaptiveProfile.observeUserMessage` inside explicit local-save block; isolate ChatPanel consent matrix tokens; add JVM contract tests (+2) |
| `t3/fix-consent-withdrawal-deletion` | `ec9e7227e3176094839b2351b6aecf7af80db1f0` | NFKC-normalized AdaptiveProfile deletion (disabled/journal/cold-start), Store delete/deleteWork + consent withdrawal recovery purge, Phase18/19 test fixture repairs, JVM regressions (+5) |
| `t3/phase18-memory-context` | `c8b875b94d0592f7bff1f2e2a9c27bdf14e1462e` | Recover `origin/t3-frontend` `5f173a4`: SharedExperienceMemory dedupe/token caps, Phase17Coordinator line/section assembly, Phase18MemoryPersonalityJvmTest (+12) |

## Local verification (JDK 21 Temurin 21.0.7, `--offline --no-daemon`)

1. `.\gradlew.bat --offline --no-daemon --rerun-tasks :app:testDebugUnitTest :app:compileDebugAndroidTestJavaWithJavac :app:assembleDebug`
   - BUILD SUCCESSFUL in 3m 50s (51 tasks executed)
   - JVM XML: **153 suites / 849 tests / 0 failures / 0 errors / 0 skipped**
     (baseline before Cycle 2 merges: 152 suites / 830 tests; +2 +5 +12 = +19)
   - Targeted classes: `MemoryConsentRetentionTest` 13/13, `PersonalAdaptationPhase12Test` 11/11, `Phase13CognitiveCompanionTest` 7/7, `Phase18MemoryPersonalityJvmTest` 12/12
   - `compileDebugAndroidTestJavaWithJavac`: SUCCESS (compile only)
   - `app/build/outputs/apk/debug/app-debug.apk`: 113,749,293 bytes, SHA-256 `6F0D40035D738D8D532515A05E54EF39C9CD80D037100A2CD05F83072D0D0A3D`
   - Log: `gradle-full-jvm-android-build.log`
2. `.\gradlew.bat --offline --no-daemon :app:lintDebug`
   - BUILD SUCCESSFUL in 55s; **0 errors / 51 warnings**
   - Log: `gradle-lint.log`
3. `git diff --check` against base `7cb598c`: only existing trailing whitespace in approved-branch log evidence files (`quality/autonomous/cycle-2/agent-3/*-jvm-*.log`), no source whitespace errors.
4. Unrelated test-side-effect edits to `engawa/SCORECARD.csv` and existing `engawa/quality/**` files were reverted after the run.

## Not executed / unresolved (not treated as success)

- `connectedDebugAndroidTest` / real Android runner: **not executed locally** (emulator prohibited by task; no physical device run). `ChatPanelConsentDeviceTest` 4 combinations, `Phase18ConsentWithdrawalDeviceTest`, `Phase19SocialWebDeviceTest`, `ObservationRetentionDeviceTest` are compile-verified only; CI `android-tests` confirmation is pending. Existing skip count 21 expected unchanged in CI (not measured locally).
- `upgrade-from-051`: not executed locally (requires device/emulator/CI).
- CI runs `android-tests`, `debug-apk`, `upgrade-from-051`: pending after push.
- Residual non-blocker from review: `AdaptiveProfile.textMatches` / `stripSettingsMap` reverse containment `n.contains(c)` can over-delete unrelated observations or explicit settings when a deletion body contains generic short values (`like`, `low`, `high`, `brief`, `detailed`). Recorded as `C2-F01`; follow-up precision regression recommended.
- `SocialWebScreenEngine` BOILER pattern treats short lines containing `同意` as chrome; Phase19 fixture uses neutral wording; product classification change is out of scope.
- `Phase17Coordinator.chatPromptContext` `workKey` remains unused (existing behavior).
- Phase18 memory-context token cap is a pure-JVM/estimated-token contract; no real API input-token or billing reduction was measured.
- Physical device (Motorola edge 40), human evaluation, real DeepSeek API, paid services and research GPU remain unexecuted/approved separately. Main merge, release, tags and force push are not performed; owner approval pending.

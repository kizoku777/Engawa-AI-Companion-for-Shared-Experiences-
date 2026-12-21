# Cycle 3 / Agent 3 verification: AdaptiveProfile reverse-containment precision (C2-F01)

- Date: 2026-12-21
- Model: `opencode-go/deepseek-v4.1-flash` (fixed; no fallback)
- Branch: `t3/preserve-profile-on-forget` (based on integration candidate `268fc73`)
- Task: P1 / Agent 2 memory-personality-shared-experience residual `C2-F01`
- Paid API calls: 0
- GPU / Colab: none used (CPU-only Gradle/JVM verification)
- New dependencies / external services / prefs keys / schema: none
- New voice-output development: none
- Android emulator / device instrumentation: not used

## Scope

Changed only the two task target files:

- `engawa/app/src/main/java/dev/muse/plus/AdaptiveProfile.java`
- `engawa/app/src/test/java/dev/muse/plus/PersonalAdaptationPhase12Test.java`

Verification evidence was saved under `engawa/quality/autonomous/cycle-3/agent-3/`.

## Baseline (`268fc73` + new regressions, original production code)

- `anyVariantMatches` applied reverse containment (`c.length() >= 2 && n.contains(c)`) to every
  candidate, including observation `value`/`domain` and explicit/hidden setting keys/values.
- With `topic:音楽=like`, explicit `conversation_frequency=low`, `explanation_detail=brief`, and a
  hidden `topic:隠し湯=["like"]`, deleting the unrelated body
  `"I like to follow a slow, brief note."` matched `like` in `I like`, `low` in `slow`, and `brief`
  directly, removing the unrelated observation/settings/hidden state.
- Targeted run with the new regressions against original production code:
  `.\gradlew.bat --offline --no-daemon :app:testDebugUnitTest --tests dev.muse.plus.PersonalAdaptationPhase12Test --rerun-tasks`
  - JDK 17.0.20.1 (Microsoft Build)
  - **13 tests / 2 failures / 0 errors / 0 skipped**
  - New `forgetText` and `forgetWork` regressions both failed with
    `expected:<0> but was:<1>`.
  - Log: `baseline-targeted.log`; XML: `baseline-targeted-results.xml`.

## After

- `variantMatches(c, n, allowReverse)` keeps forward containment `c.contains(n)` always, while
  reverse containment `n.contains(c)` is gated by `allowReverse`.
- `obsMatches` allows reverse containment only for observation `note` derived candidates; observation
  `value` and `domain` use forward-only matching (topic-prefixed domains still use the extracted-topic
  reverse branch).
- `stripSettingsMap` (explicit and hidden keys/values) uses forward-only matching by default;
  `topic:` candidates still match via the extracted-topic branch.
- Added two JVM regressions in `PersonalAdaptationPhase12Test` for `forgetText` and `forgetWork`,
  asserting the unrelated `topic:音楽=like` observation, explicit `low`/`brief` settings and hidden
  `topic:隠し湯=["like"]` survive in memory, persisted root and journal after restart.

### Commands and results (JDK 17.0.20.1)

1. Targeted regression after fix:
   `.\gradlew.bat --offline --no-daemon :app:testDebugUnitTest --tests dev.muse.plus.PersonalAdaptationPhase12Test --rerun-tasks`
   - BUILD SUCCESSFUL; **13 tests / 0 failures / 0 errors / 0 skipped**.
   - Log: `after-fix-targeted.log`; XML: `after-fix-targeted-results.xml`.
2. Full JVM regression:
   `.\gradlew.bat --offline --no-daemon :app:testDebugUnitTest --rerun-tasks`
   - BUILD SUCCESSFUL; **153 suites / 851 tests / 0 failures / 0 errors / 0 skipped**
     (baseline 849 + 2 new regressions; existing 11 tests in Phase12 and all other suites unchanged).
   - Log: `after-full-jvm.log`.
3. Unrelated pre-existing tests rewrote tracked evidence files (`SCORECARD.csv`,
   `quality/autonomous/cycle-1/agent-2/phase19/*`, `quality/phase16/*`); these test side effects were
   reverted so only target files and the new cycle-3 agent directory remain changed.

## Before / after summary

| Metric | Baseline | After |
| --- | --- | --- |
| New precision regressions (`PersonalAdaptationPhase12Test`) | 2 failures / 13 tests | 0 failures / 13 tests |
| Full JVM suite | 153 suites / 849 tests before new tests; targeted original + 2 new tests = 2 failures | 153 suites / 851 tests / 0 failures / 0 errors / 0 skipped |
| Unrelated body `"I like to follow a slow, brief note."` | removes `topic:音楽=like` observation (and generic explicit/hidden values) | retains observation, `conversation_frequency=low`, `explanation_detail=brief`, hidden state |

## Not executed / unresolved

- No real API, paid service, GPU/Colab, Android emulator or physical device was used; verification is
  pure JVM/unit level (proxy-free contract test).
- Device/instrumentation behavior and CI `android-tests` remain for integration/CI confirmation.
- Existing `C2-F01` residual entry in `FAILURE_CASES.json` / status docs was not edited because edits
  are limited to the two task target files (apart from new verification logs); integration owner may
  mark the residual resolved when merging.

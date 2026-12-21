# Cycle 2 / Agent 1 verification — ChatPanel consent persistence (PR #33 android-tests)

- Date: 2026-12-21
- Model: `opencode-go/deepseek-v4.1-flash` (fixed; no fallback)
- Branch: `t3/chatpanel-consent-persistence`
- Base commit: `7cb598c` (PR #33 head, `t3/integrate-approved-engawa-work`)
- Paid API calls: 0 / New dependencies: 0 / New external services: 0 / Emulator: not used

## Baseline (CI run 50676965765 job 156373663540, commit 7cb598cf6f54a153d35d82301f39be72567228a4)

- `android-tests`: 99 passed / 5 failed / 21 skipped.
- `ChatPanelConsentDeviceTest.fourChatSaveAndHistoryCombinationsPersistOnlyExplicitlyConsentedRows`:
  `local ON/history ON must not duplicate automatic+explicit episodic hits expected:<1> but was:<2>`.
- Baseline `ChatPanel.java:177` called `store.adaptation().observeUserMessage(message, now)` unconditionally on
  every send, before the local save switch was consulted (`boolean remember = save.isChecked()` at line 255), so
  local save OFF with `adaptationEnabled=true` persisted AdaptiveProfile root/journal observations.
- The other 4 Android failures in that CI run were `Phase18ConsentWithdrawalDeviceTest` (3) and
  `Phase19SocialWebDeviceTest` (1), outside this task's files.

## Root cause of the ON/ON "2 hits"

Two separate causes were confirmed:

1. **AdaptiveProfile leak on OFF (real P0 code leak):** `ChatPanel.send` observed the user message unconditionally.
   Moved the observation into the explicit `if (remember)` save block in `ChatPanel.request` so:
   - local save OFF: no AdaptiveProfile root (`adaptation:v1`) or journal (`adaptation_journal:v1`) write, even with
     `adaptationEnabled=true` and global `history=true`;
   - local save ON: exactly one explicit-path `observeUserMessage` call, independent of the memory write try/catch.
2. **ON/ON 2-hit failure was a test-query cross-match, not a second write:** the baseline test reused one random
   suffix for all four combinations and only changed the `ON/OFF` label, so the ON/OFF and ON/ON memories shared
   almost the entire utterance. A temporary JVM probe (`EpisodicMemoryEngine` + `InMemoryStore`, removed afterwards)
   saved one explicit ON/OFF record and one explicit ON/ON record; the ON/ON query returned 2 hits (its own record
   plus the ON/OFF record: scores 0.972 and 0.854). There was only one explicit `rememberExplicit` write per turn;
   `AutonomyHost.automaticUserTurnWrite(true, ...)` returns false for all four combinations and `AutonomyHost`
   automatic writes remain gated at lines 375 and 526.
   The device test now uses a wholly unique random token and topic per combination, and adds exact assertions
   (`hitCount==1`, `dbRowCount==1`) instead of relaxing expectations.

## Changes

- `engawa/app/src/main/java/dev/muse/plus/ChatPanel.java`
  - Removed unconditional `observeUserMessage` from `send()`.
  - Added one `observeUserMessage` call inside the `if (remember)` explicit save block (`remember = save.isChecked()`).
- `engawa/app/src/androidTest/java/dev/muse/plus/ChatPanelConsentDeviceTest.java`
  - `adaptationEnabled=true` test matrix; unique token/topic/message per combination.
  - OFF asserts AdaptiveProfile root and journal are byte-identical before/after send.
  - ON asserts root observations +1 and `user_message` journal events +1 (single explicit call).
  - ON asserts exactly 1 episodic hit and 1 episodic DB row; ON/ON equals ON/OFF baseline for hits/DB/chat rows.
  - Snapshots/restores `adaptation:v1` / journal in setup/teardown and clears in-memory adaptation state at teardown.
- `engawa/app/src/test/java/dev/muse/plus/MemoryConsentRetentionTest.java`
  - Added source/contract test locking adaptation observation behind the local save gate, one explicit call, and
    both automatic user-turn write sites gated by `automaticUserTurnWrite`.
  - Added pure-JVM engine test proving four distinct explicit chat utterances each persist and recall exactly one
    own hit, and each parses one adaptation signal.

## Commands and results (JDK 17 targeted / JDK 21 full)

1. Targeted JVM + Android test compile (JDK 17.0.20.101, offline, no daemon):
   - `.\gradlew.bat --offline --no-daemon :app:testDebugUnitTest --tests "dev.muse.plus.MemoryConsentRetentionTest" :app:compileDebugAndroidTestJavaWithJavac`
   - BUILD SUCCESSFUL in 32s (first run; after adding final JVM test, targeted rerun BUILD SUCCESSFUL in 47s)
   - `MemoryConsentRetentionTest`: tests=13 failures=0 errors=0 skipped=0 (baseline 11 in this class)
2. Full JVM (JDK 21.0.7, offline, no daemon):
   - `.\gradlew.bat --offline --no-daemon :app:testDebugUnitTest`
   - BUILD SUCCESSFUL in 3m 40s
   - XML results: 152 suites / 832 tests / 0 failures / 0 errors / 0 skipped
   - Baseline was 830 JVM tests (cycle-1 record); +2 new tests in `MemoryConsentRetentionTest` (11 -> 13).
3. Android debug build + Android test compile (JDK 21.0.7, offline, no daemon):
   - `.\gradlew.bat --offline --no-daemon :app:compileDebugAndroidTestJavaWithJavac :app:assembleDebug`
   - BUILD SUCCESSFUL in 22s (up-to-date after prior successful 4m 09s full command)
   - `app/build/outputs/apk/debug/app-debug.apk` produced.
4. `git diff --check` clean. Test side-effect rewrites to unrelated `engawa/quality/**` and `engawa/SCORECARD.csv`
   were reverted; only the 3 task files (+ this log directory) are changed.

## Not executed / unresolved

- Android emulator/device instrumentation was not executed locally (emulator prohibited by task; physical device
  evaluation is human-deferred). `ChatPanelConsentDeviceTest` is compile-verified only here; the 4-combination
  Android runner result must be confirmed by PR #33 CI / integration owner after merging this branch.
- `upgrade-from-051` was not executed locally (device/emulator needed); `debug-apk` local build passed.
- Full `android-tests` suite still depends on the separate fixes for the 3 `Phase18ConsentWithdrawalDeviceTest`
  failures and 1 `Phase19SocialWebDeviceTest` failure observed in the same baseline CI run.

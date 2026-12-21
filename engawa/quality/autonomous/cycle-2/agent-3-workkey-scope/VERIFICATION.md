# Cycle 2 / Agent 3 verification: workKey-scoped Phase 17 chat recall

- Date: 2026-12-21
- Model: `opencode-go/deepseek-v4.1-flash` (fixed; no fallback)
- Branch: `t3/workkey-scoped-memory-recall`
- Base commit: `0c027390cbf95728ce527a886decdae35a83a698` (`origin/main`)
- Paid API calls: 0
- GPU / Colab: none used (CPU-only Gradle/JVM verification)
- New dependencies / external services: none
- DB schema changes: none
- New voice-output development: none

## Scope

Only the three task target files were changed:

- `engawa/app/src/main/java/dev/muse/plus/Phase17Coordinator.java`
- `engawa/app/src/test/java/dev/muse/plus/Phase18MemoryPersonalityJvmTest.java`
- `engawa/app/src/androidTest/java/dev/muse/plus/Phase17DeviceTest.java`

Task verification logs are stored in this new directory
(`engawa/quality/autonomous/cycle-2/agent-3-workkey-scope/`) so the earlier
cycle-2 agent-3 evidence is not overwritten.

## Before (baseline `0c02739`)

- `Phase17Coordinator.chatPromptContext` accepted `workKey` but ignored it and
  called `recallCanonical(store, query, 4, nowMs)`.
- `recallCanonical` always called `SharedExperienceMemory.recall(store, query,
  "", now, limit)`, so `SqliteMemorySearch.Filter.workKey` was always empty and
  no current-work scoping/prioritization happened from the chat path.
- `Phase18MemoryPersonalityJvmTest`: 12 tests.
- `Phase17DeviceTest`: 6 instrumentation tests (compile-only for this task).
- Full JVM baseline: 153 suites / 852 tests (856 after adding 4 JVM tests).

## After

- `chatPromptContext` passes `workKey` into the new `recallCanonical(store,
  query, workKey, 4, nowMs)` overload.
- `workKey` is normalized with `MemoryKeys.workKey` via `recallWorkKey` (same
  normalization used for stored `entries.work_key` values).
- When the normalized scope is non-empty, current-work memories are recalled
  first with the canonical `SharedExperienceMemory.recall` work filter. Only
  remaining slots are filled by the unscoped lexical recall as cross-work
  fallback, bounded by the existing limit and the relevance/abstention floor.
- `mergeScopedRecall` keeps current-work hits first and deduplicates by entry id
  and normalized recall text, so fallback cannot repeat or displace scoped hits.
- Existing `recallSection`/`joinSections` caps (90/560 chars for chat recall and
  800 chars total), `LEGACY`/`SHADOW` empty return, deletion/tombstone and
  consent-withdrawal fail-closed behavior remain in place.
- Added 4 pure-JVM tests and 2 real-Store instrumentation tests (compiled).

## Commands and results

1. Targeted JVM + Android test compile (JDK 17 Microsoft 17.0.20.1):
   - `.\gradlew.bat --offline --no-daemon :app:testDebugUnitTest --tests dev.muse.plus.Phase18MemoryPersonalityJvmTest :app:compileDebugAndroidTestJavaWithJavac`
   - BUILD SUCCESSFUL; `Phase18MemoryPersonalityJvmTest`: 16 tests / 0 failures / 0 errors / 0 skipped.
   - Log: `targeted-jvm-jdk17.log`.

2. Targeted JVM + Android test compile (JDK 21 Temurin 21.0.7):
   - Same command with JDK 21 `JAVA_HOME`.
   - BUILD SUCCESSFUL; `Phase18MemoryPersonalityJvmTest`: 16 tests / 0 failures / 0 errors / 0 skipped.
   - Log: `targeted-jvm-jdk21.log`.

3. Full JVM regression + Android test compile (JDK 21 Temurin 21.0.7):
   - `.\gradlew.bat --offline --no-daemon :app:testDebugUnitTest :app:compileDebugAndroidTestJavaWithJavac`
   - BUILD SUCCESSFUL; 153 suites / 856 tests / 0 failures / 0 errors / 0 skipped.
   - Log: `full-jvm-jdk21.log`.

4. Full JVM regression (JDK 17 Microsoft 17.0.20.1):
   - `.\gradlew.bat --offline --no-daemon :app:testDebugUnitTest`
   - BUILD SUCCESSFUL; 153 suites / 856 tests / 0 failures / 0 errors / 0 skipped.
   - Log: `full-jvm-jdk17.log`.

Note: the full JVM suite regenerates tracked quality CSV/JSON snapshots as a
test side effect; those generated diffs were reverted before commit so only the
three target files and this log directory are committed.

## Not executed / unresolved

- Android instrumentation execution was not run: the task prohibits emulator
  use and no physical Android device is attached. `Phase17DeviceTest` additions
  were verified by `compileDebugAndroidTestJavaWithJavac` and are proposed for
  device/CI execution.
- No real API or real-device memory-quality improvement is claimed.
- `engawa/FAILURE_CASES.json` still contains the prior note that
  `chatPromptContext workKey` is unused; it is outside the allowed edit files
  and should be updated by the integration owner.

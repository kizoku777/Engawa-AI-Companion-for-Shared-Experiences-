# Cycle 3 Agent 2 verification (2026-12-21)

- Model: `opencode-go/deepseek-v4.1-flash` (fixed; no fallback)
- Base: `t3/fix-consent-tombstone-recovery` at `268fc73` (cycle-2 integration candidate / PR #33 lineage)
- Scope: `engawa/app/src/main/java/dev/muse/plus/Store.java`, `engawa/app/src/androidTest/java/dev/muse/plus/StoreTest.java`
- Paid API calls: 0 / GPU: 0 / new dependencies: 0 / new schema: none / emulator used: no

## Defect and fix

- Baseline `Store.java:1135` passed the DDL constant `TOMBSTONE_TABLE` (`CREATE TABLE IF NOT EXISTS deletion_tombstones ...`)
  as the table-name argument of `db.query(...)`. SQLite raised a `near CREATE` syntax error, swallowed by the
  surrounding `catch (RuntimeException ignored)`. In the tombstone-only recovery window (entry rows already removed by
  the committed consent transaction), `removedObservationIds` is empty, so `diaryDeletedIds` stayed empty and neither
  `Diary.Book.forgetSource` nor `MemoryArchive.delete` ran for the deleted entry ids.
- Fix: added `TOMBSTONE_TABLE_NAME = "deletion_tombstones"` as the real table-name constant for SQL calls, kept
  `TOMBSTONE_TABLE` as the `execSQL`-only DDL script, and routed all `deletion_tombstones` SQL through the name
  constant, including the consent-recovery query in `applyConsentScope`. No schema change.

## Regression test added

- `StoreTest.tombstoneOnlyConsentRecoveryCleansDiaryAndArchive` (Android instrumentation test in `androidTest`):
  seeds Phase 18/19 observations, an unrelated entry, a history-conversation entry, mixed/target-only/unrelated/manual
  diaries, and the persisted archive; then atomically writes generation + `consent_withdraw:<gen>` marker +
  `scope='entry'` `consent_withdraw` tombstones + physically deletes the observation entries/search rows (crash window
  before diary/archive cleanup). After `Store` reopen it asserts:
  - deleted-entry diary items/body lines and target-only diary are removed; manual diary, unrelated entry diary, and
    history-conversation diary are retained;
  - deleted archive items are removed from the persisted blob while unrelated/history items remain;
  - unrelated memory and history conversation rows/search results are retained;
  - consent marker is completed and tombstones contain only ids/hashes (no raw deleted body).

## Local verification (JDK 17 Microsoft 17.0.20.1, `--offline --no-daemon`, Android SDK via `ANDROID_HOME`)

1. Targeted JVM + Android instrumentation compile:
   `.\gradlew.bat --offline --no-daemon :app:compileDebugAndroidTestJavaWithJavac :app:testDebugUnitTest --tests dev.muse.plus.DiaryTest --tests dev.muse.plus.MemoryArchiveTest --tests dev.muse.plus.MemoryConsentRetentionTest --tests dev.muse.plus.Phase16MemoryIntegrationTest --tests dev.muse.plus.Phase18MemoryPersonalityJvmTest --tests dev.muse.plus.Phase18SearchLogicTest --tests dev.muse.plus.CoreProductP0RepairTest --tests dev.muse.plus.PersonalAdaptationPhase12Test`
   - BUILD SUCCESSFUL in 1m 09s; `compileDebugAndroidTestJavaWithJavac` SUCCESS (compile only)
   - Log: `targeted-jvm-and-androidtest-compile.log`
2. Full JVM regression:
   `.\gradlew.bat --offline --no-daemon :app:testDebugUnitTest --rerun-tasks`
   - BUILD SUCCESSFUL in 3m 15s
   - JVM XML: **153 suites / 849 tests / 0 failures / 0 errors / 0 skipped**
   - Log: `jvm-full.log`

## Not executed locally / unresolved

- `StoreTest.tombstoneOnlyConsentRecoveryCleansDiaryAndArchive` is compile-verified locally only. No emulator was used
  per task rules (an unrelated emulator device was visible on adb and was not touched); it must be executed by CI
  `android-tests` (expected total passed +1, 0 failed, 21 skipped).
- Before/after runtime comparison of the new instrumentation test was not executed locally; the baseline failure mode
  is established from `Store.java:1135` SQL misuse and the swallowed exception, and the new test asserts the recovered
  diary/archive state that the baseline leaves dirty.

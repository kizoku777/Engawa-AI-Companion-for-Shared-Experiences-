# Cycle 4 Agent 1 verification (2026-12-21)

- Model: `opencode-go/deepseek-v4.1-flash` (fixed; no fallback)
- Base: PR #33 / `origin/t3/integrate-approved-engawa-work` head `b91fd2818ba57a81005d7251836ad15edf037a50`
- Working branch: `t3/fix-crash-recovery-generation-fixture`
- Scope: `engawa/app/src/androidTest/java/dev/muse/plus/Phase18ConsentWithdrawalDeviceTest.java` only (fixture fix)
- Paid API calls: 0 / GPU: 0 / new dependencies: 0 / product code or schema changes: none / Android emulator: not used

## Defect and fix

- CI run `50690149282` (`android-tests`) failed only at
  `crashRecoveryMarkerCompletesSameDeletionIdempotently` line 604:
  `recovery does not advance generation expected:<1> but was:<0>`
  (105 passed / 1 failed / 21 skipped).
- The crash-window fixtures at lines 533 and 850 executed
  `UPDATE deletion_state SET value=? WHERE key='generation'` on a freshly created DB where the
  `generation` row does not exist yet (`db()` returns a new `nanoTime`-named database).
  The UPDATE affected 0 rows and `deletionGeneration()` (Store.java:1000-1002) fell back to 0.
- Product code is already correct: `Store.delWrite` (Store.java:711-715) uses
  `insertWithOnConflict(..., CONFLICT_REPLACE)` and `beginDeletion` writes the generation row via
  `delWrite`. Therefore the fix keeps product code untouched and changes both fixture writes to
  `INSERT OR REPLACE INTO deletion_state(key,value) VALUES(?,?)`
  (`Phase18ConsentWithdrawalDeviceTest.java:533-534` and `:850-851`), matching production
  persistence semantics for both fresh and existing DBs.
- No assertions were removed, skipped or weakened. Line 604 (`markerGeneration == deletionGeneration`),
  line 645 (replay generation unchanged), re-import refusal, marker replay, retained search, and
  tombstone hash-only assertions remain intact.

## Local verification (JDK 17.0.20.1 Microsoft, `--offline --no-daemon`, Android SDK via `ANDROID_HOME`)

1. `.\gradlew.bat compileDebugAndroidTestJavaWithJavac --offline --no-daemon --console=plain`
   - BUILD SUCCESSFUL (first run after edit: 40s, 27 tasks executed; logged rerun: 20s up-to-date)
   - Log: `androidtest-compile.log`
2. `.\gradlew.bat :app:testDebugUnitTest --offline --no-daemon --console=plain`
   - BUILD SUCCESSFUL in 2m 51s
   - JVM XML: **153 suites / 851 tests / 0 failures / 0 errors / 0 skipped**
   - Log: `jvm-full.log` (test-side-effect edits to unrelated tracked evaluation files were reverted)
3. SQLite semantics reproduction (Python in-memory SQLite, same DDL):
   - Baseline `UPDATE` on a fresh DB: `changes = 0`, `generation = None` (Store default 0)
   - Fixed `INSERT OR REPLACE` on a fresh DB: `generation = ('1',)`
   - Fixed `INSERT OR REPLACE` replay: `generation = ('2',)`, `rows = 1` (still one key row)
   - Log: `sqlite-semantics.txt`

## Not executed locally / unresolved

- Android instrumentation (`connectedDebugAndroidTest`) was **not executed locally** because the
  emulator is prohibited by the task and no physical device is used. `crashRecoveryMarkerCompletesSameDeletionIdempotently`
  and `consentMarkerRecoveryWithMirrorRemovesEpisodicObservationsAfterRestart` are compile-verified only here.
- CI (`engawa-android.yml`) triggers on pull requests to the integration candidate branch, not on this
  feature branch push (push filters: main, feature/**, chore/**). No Draft PR was created by this worker.
  Integration lead must merge/push this branch into `origin/t3/integrate-approved-engawa-work` (PR #33)
  and confirm `debug-apk=success`, `upgrade-from-051=success`, `android-tests=success` with
  0 failed and the existing 21 skips unchanged, then record run ID / head SHA / counts.
- No main merge/push, force push, tags, releases, signature changes, new services or paid API calls.

# Cycle 3 integration candidate verification (2026-12-21)

- Candidate branch: `t3/integrate-approved-engawa-work` (existing Draft PR #33, updated via local branch `t3/integrate-approved-engawa-work-c3`)
- Base: `origin/main` `3a5ba662379c3416055045b61f1ace25aedaa0bc` (ancestor of PR #33 head `268fc732a00b37fbdc957bbec47d6af0a1803d13`)
- Model: `opencode-go/deepseek-v4.1-flash` (fixed; no fallback)
- Paid API calls: 0 / GPU: 0 / new dependencies: 0 / Android emulator: not used

## Merged approved branches (`--no-ff`, no conflicts)

| Branch | Head SHA | Scope |
| --- | --- | --- |
| `t3/phase18-deletion-search-contract` | `f3b508714ba7663ca535b35564de962fabe3d9fe` | Replace deleted fixture wording in `Phase18ConsentWithdrawalDeviceTest.crashRecoveryMarkerCompletesSameDeletionIdempotently` with deletion-only marker `撤去テスト`, verify deletion-marker hits in crash window and absent after recovery/replay, assert deleted IDs absent from shared-term/deleted-phrase hits, and retain/searchable checks for normal/history/derived retained data. No tests removed, skipped or weakened. |
| `t3/fix-consent-tombstone-recovery` | `bc3dbff4194a6944b9be6a5a6c9969ade38d7151` | `Store.applyConsentScope` queried the DDL constant `TOMBSTONE_TABLE` as a table name and swallowed the resulting SQL error. Added `TOMBSTONE_TABLE_NAME = "deletion_tombstones"` for SQL references while keeping `TOMBSTONE_TABLE` as execSQL-only DDL. Added instrumentation regression `StoreTest.tombstoneOnlyConsentRecoveryCleansDiaryAndArchive` for tombstone-only recovery after entry rows are gone (diary items/body, archive, manual/out-of-scope/history retention, tombstone hash-only contract). |
| `t3/preserve-profile-on-forget` | `57c457ed5724f891fece5ef54b1969901bad4f08` | `AdaptiveProfile` reverse containment (`n.contains(c)`) limited to derived note candidates and extracted topic labels; observation value/domain and explicit/hidden settings keys/values use forward matching only. Added 2 JVM precision regressions (`PersonalAdaptationPhase12Test`) for unrelated deletion body containing generic words like/slow/brief preserving observation, explicit low/brief settings and hidden state for both `forgetText` and `forgetWork`. |

## Local verification (JDK 17.0.20.1 Microsoft, `--offline --no-daemon`)

1. `.\gradlew.bat --offline --no-daemon --rerun-tasks :app:testDebugUnitTest :app:compileDebugAndroidTestJavaWithJavac :app:assembleDebug`
   - BUILD SUCCESSFUL in 3m 9s (51 actionable tasks: 51 executed)
   - JVM XML: **153 suites / 851 tests / 0 failures / 0 errors / 0 skipped**
     (baseline before Cycle 3 merges: 153 suites / 849 tests; +2 precision regressions from `t3/preserve-profile-on-forget`)
   - Targeted class: `PersonalAdaptationPhase12Test` 13/13 (0 failures / 0 errors / 0 skipped)
   - `compileDebugAndroidTestJavaWithJavac`: SUCCESS (compile only)
   - `app/build/outputs/apk/debug/app-debug.apk`: 113,749,293 bytes, SHA-256 `E04C5CB77D8C923E1DF54CAF05A30B3093D3D0FAF854516CA7A07EA46FEB1BCF`
   - Log: `gradle-full-jvm-android-build.log`
2. `.\gradlew.bat --offline --no-daemon :app:lintDebug`
   - BUILD SUCCESSFUL in 58s; **0 errors / 51 warnings**
   - Log: `gradle-lint.log`
3. `git diff --check` against base / `origin/main` for source paths: no issues.
4. Unrelated test-side-effect edits to `engawa/SCORECARD.csv` and existing `engawa/quality/**` files were reverted after the run.

## Post-push CI verification (Cycle 4 update, 2026-12-21)

Source: `gh run view 50690149282 --json ...` and `gh run view 50690149282 --log-failed` against PR #33 head `b91fd2818ba57a81005d7251836ad15edf037a50` (short `b91fd28`).

- Workflow: **Engawa APK**, run ID **50690149282**, head SHA `b91fd2818ba57a81005d7251836ad15edf037a50`, status `completed`, conclusion **failure**, updated 2026-12-20T22:49:52Z.
- Job results:

| Job | Conclusion | Job ID |
| --- | --- | --- |
| `debug-apk` | **success** | 156415287228 |
| `upgrade-from-051` | **success** | 156415287037 |
| `android-tests` | **failure** | 156415287239 |
| `release-signed-apk` | skipped | 156416798771 |

- Separate workflow: Engawa expression eval run **50690146025** (same head `b91fd28`) conclusion **skipped**.
- `android-tests` result: started **127 tests** on emulator-5556 Android 15; final notice **105 passed / 1 failed / 21 skipped** (screen fixture: passed; periodic captions: passed).
- Single failure: `dev.muse.plus.Phase18ConsentWithdrawalDeviceTest > crashRecoveryMarkerCompletesSameDeletionIdempotently`, `Phase18ConsentWithdrawalDeviceTest.java:604`, `java.lang.AssertionError: recovery does not advance generation expected:<1> but was:<0>`.
- Cause (test fixture defect): the crash-window fixture at `Phase18ConsentWithdrawalDeviceTest.java:533` and `:850` runs `UPDATE deletion_state SET value=? WHERE key='generation'`. A fresh Store has no `generation` row in `deletion_state` until the first deletion writes one (`Store.delWrite` uses `insertWithOnConflict`; `Store.deletionGeneration()` returns 0 when the row is absent), so both `UPDATE` statements affect 0 rows and `markerGeneration` (=1) is not persisted. After recovery removes the `consent_withdraw:1` marker, the assertion at `:604` observes generation 0 instead of markerGeneration 1. This is a fixture setup defect, not evidence that product deletion/recovery logic lost data; nevertheless the CI run is failure, not green.
- Task1 fix tracking: fixture correction approved as `t3/fix-crash-recovery-generation-fixture` (`8781455a70857c61703dc7a8728f4ddb14f45040`) and merged into PR #33 branch in Cycle 4 (see the Cycle 4 post-fix CI section below). The Cycle 3 run 50690149282 above remains a historical failure; the new run after the fix is recorded below.

## Cycle 4 post-fix CI verification (2026-12-21)

Source: `gh run view 50694195391 --json ...` and `gh run view 50694195391 --log` against PR #33 head `17bc98f3470c05546210eb76db9a4bc4515ff365` (Cycle 4 integration of approved branches `t3/fix-crash-recovery-generation-fixture` 8781455, `t3/update-pr33-ci-evidence` dd6c20f and `t3/socialweb-consent-context` 3f090f1, plus local verification evidence).

- Workflow: **Engawa APK**, run ID **50694195391**, head SHA `17bc98f3470c05546210eb76db9a4bc4515ff365`, status `completed`, conclusion **success**, updated 2026-12-20T23:29:12Z.
- Job results:

| Job | Conclusion | Job ID |
| --- | --- | --- |
| `debug-apk` | **success** | 156428089317 |
| `upgrade-from-051` | **success** | 156428089160 |
| `android-tests` | **success** | 156428089375 |
| `release-signed-apk` | skipped | 156429586100 |

- Separate workflow: Engawa expression eval run **50694189598** (same head `17bc98f`) conclusion **skipped**.
- `android-tests` result: **Starting 127 tests** on emulator-5556 Android 15; final notice **106 passed / 0 failed / 21 skipped** (screen fixture: passed; periodic captions: passed). The 21 existing skips are unchanged from run 50690149282; line604 (`crashRecoveryMarkerCompletesSameDeletionIdempotently`) and the remaining Phase18/StoreTest/Phase19/ChatPanel/ObservationRetention instrumentation suite completed with 0 failures. This is CI emulator verification, not physical-device or human acceptance.
- Local Cycle 4 verification (details in `quality/autonomous/cycle-4/integration-c4/verification.md`): JVM **153 suites / 852 tests / 0 failures / 0 errors / 0 skipped** on JDK17, `lintDebug` 0 errors / 51 warnings, `assembleDebug` success and `compileDebugAndroidTestJavaWithJavac` success; `FAILURE_CASES.json` C2-F03 updated to fixed / CI verified (consent UI label chrome rule + bidirectional JVM regression + device fixture).

## Not executed / unresolved (not treated as success)

- `connectedDebugAndroidTest` / real Android runner: **not executed locally** (emulator prohibited by task; no physical device). `Phase18ConsentWithdrawalDeviceTest`, `StoreTest` (including new `tombstoneOnlyConsentRecoveryCleansDiaryAndArchive`), `ChatPanelConsentDeviceTest`, `Phase19SocialWebDeviceTest` and `ObservationRetentionDeviceTest` are compile-verified locally; CI run 50694195391 executed the 127-test instrumentation suite green on emulator-5556 Android 15 (106 passed / 0 failed / 21 skipped). Local emulator / physical device run remains unexecuted.
- `upgrade-from-051`: not executed locally; CI run 50694195391 job `upgrade-from-051` **succeeded** (run 50690149282 also succeeded).
- CI jobs in run 50694195391: `debug-apk` success, `upgrade-from-051` success, `android-tests` success, `release-signed-apk` skipped; Engawa expression eval run 50694189598 skipped. Historical run 50690149282 (head b91fd28) failed android-tests on the line604 fixture defect, which Cycle 4 fixed with `INSERT OR REPLACE` fixtures and unchanged assertions.
- Previous baseline CI run 50685780194 job 156401419411 was failure (104 passed / 1 failed / 21 skipped) on `crashRecoveryMarkerCompletesSameDeletionIdempotently` line 559; that history remains, while Cycle 4 CI run 50694195391 is green on the emulator suite.
- Residual non-blocker `C2-F01` is addressed in code with 2 JVM precision regressions and CI run 50694195391 is green, but retention is not exhaustively proven for every possible generic value/domain and physical-device confirmation is still pending.
- Residual limitations remain: `Phase17Coordinator.chatPromptContext` workKey unused; Phase18 prompt token cap is pure-JVM estimated-token contract only; C2-F03 consent heuristic covers label-shaped consent chrome (e.g. 同意/同意する/すべて同意/Cookieに同意/同意して続行/Accept all), not every possible real-world banner layout, and real-screen/human evaluation is pending. `SocialWebScreenEngine` bare `同意` BOILER false positive is fixed in Cycle 4.
- Physical device (Motorola edge 40), human evaluation, real DeepSeek API, paid services and research GPU remain unexecuted/approved separately. Main merge, release, tags and force push are not performed; default remains `LEGACY` with Phase 19 debug-only opt-in, and owner approval is pending.

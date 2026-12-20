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

## Not executed / unresolved (not treated as success)

- `connectedDebugAndroidTest` / real Android runner: **not executed locally** (emulator prohibited by task; no physical device). `Phase18ConsentWithdrawalDeviceTest`, `StoreTest` (including new `tombstoneOnlyConsentRecoveryCleansDiaryAndArchive`), `ChatPanelConsentDeviceTest`, `Phase19SocialWebDeviceTest` and `ObservationRetentionDeviceTest` are compile-verified only; CI `android-tests` confirmation is pending after push. The new StoreTest method may increase the executed instrumentation test count by 1 above the previous 126-test configuration; existing skips are expected to stay 21.
- `upgrade-from-051`: not executed locally; CI confirmation pending.
- CI runs `android-tests`, `debug-apk`, `upgrade-from-051`: pending after push.
- Previous baseline CI run 50685780194 job 156401419411 was failure (104 passed / 1 failed / 21 skipped) on `crashRecoveryMarkerCompletesSameDeletionIdempotently` line 559; local evidence here is JVM + instrumentation compile only, so CI is the final device confirmation.
- Residual non-blocker `C2-F01` is addressed in code with 2 JVM precision regressions for the listed generic values; retention is not exhaustively proven for every possible generic value/domain, and device/CI confirmation is pending.
- Existing residual limitations remain: `SocialWebScreenEngine` BOILER pattern treats short lines containing `同意` as chrome (Phase19 fixture neutral; product change out of scope); Phase17Coordinator.chatPromptContext workKey unused; Phase18 prompt token cap is pure-JVM estimated-token contract only.
- Physical device (Motorola edge 40), human evaluation, real DeepSeek API, paid services and research GPU remain unexecuted/approved separately. Main merge, release, tags and force push are not performed; owner approval pending.

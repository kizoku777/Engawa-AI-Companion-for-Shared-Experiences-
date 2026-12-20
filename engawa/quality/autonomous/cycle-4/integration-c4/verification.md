# Cycle 4 integration candidate verification (2026-12-21)

- Candidate branch: `t3/integrate-approved-engawa-work` (existing Draft PR #33, updated via local branch `t3/integrate-approved-engawa-work-c4`)
- Base: `origin/main` `3a5ba662379c3416055045b61f1ace25aedaa0bc` (ancestor of PR #33 head `b91fd2818ba57a81005d7251836ad15edf037a50`)
- Previous PR #33 head: `b91fd2818ba57a81005d7251836ad15edf037a50`
- Model: `opencode-go/deepseek-v4.1-flash` (fixed; no fallback)
- Paid API calls: 0 / GPU: 0 / new dependencies: 0 / schema changes: 0 / Android emulator: not used

## Merged approved branches (`--no-ff`, no conflicts)

| Branch | Head SHA | Scope |
| --- | --- | --- |
| `t3/fix-crash-recovery-generation-fixture` | `8781455a70857c61703dc7a8728f4ddb14f45040` | `Phase18ConsentWithdrawalDeviceTest.java:533-534` and `:850-851` changed from `UPDATE deletion_state SET value=? WHERE key='generation'` to `INSERT OR REPLACE INTO deletion_state(key,value) VALUES('generation',?)` so a fresh DB persists `markerGeneration` like production `Store.delWrite`. Assertions at `:604`/`:645`, skips, product code and schema unchanged. |
| `t3/update-pr33-ci-evidence` | `dd6c20f95eae6075be3dc9de0b660ddc3446e7ab` | Documents PR #33 head `b91fd28` CI run 50690149282 failure facts (debug-apk/upgrade-from-051 success, release-signed-apk/expression eval skipped, android-tests 127 tests = 105 passed / 1 failed / 21 skipped, line604 `expected:<1> but was:<0>`, fixture cause at `:533`/`:850`) in README/DEVELOPMENT_STATUS/PROGRESS/FAILURE_CASES and cycle-3 integration evidence, with post-fix CI unconfirmed. |
| `t3/socialweb-consent-context` | `3f090f16068afa110fae9ae5af732ac142cd9761` | C2-F03: removed bare `同意` from `SocialWebScreenEngine.BOILER`; added anchored `CONSENT_UI_LABEL` (<=40-char whole label forms) so consent UI labels stay chrome(NAV) while consent-containing short prose/headings stay content. Added bidirectional JVM regression in `Phase19SocialWebTest` (suite 15 tests) and updated `Phase19SocialWebDeviceTest` fixture to a consent-containing body checked for persist/search/withdraw. |

## Local verification (JDK 17.0.20.1 Microsoft, `--offline --no-daemon`, ANDROID_HOME set)

1. `.\gradlew.bat --offline --no-daemon --rerun-tasks :app:testDebugUnitTest :app:compileDebugAndroidTestJavaWithJavac :app:assembleDebug`
   - BUILD SUCCESSFUL in 3m 16s (51 actionable tasks: 51 executed)
   - JVM XML: **153 suites / 852 tests / 0 failures / 0 errors / 0 skipped**
     (Cycle 3 baseline 153 suites / 851 tests; +1 from `t3/socialweb-consent-context` regression)
   - Targeted classes: `Phase19SocialWebTest` 15/15, `PersonalAdaptationPhase12Test` 13/13, `Phase13CognitiveCompanionTest` 7/7, `Phase18MemoryPersonalityJvmTest` 12/12
   - `compileDebugAndroidTestJavaWithJavac`: SUCCESS (compile only)
   - `app/build/outputs/apk/debug/app-debug.apk`: 113,749,293 bytes, SHA-256 `0A29B48C40C005DB3AE769F600BF525B0631D6B418BCA4AC24D79A0720B1EF47`
   - Log: `gradle-full-jvm-android-build.log`
2. `.\gradlew.bat --offline --no-daemon :app:lintDebug`
   - BUILD SUCCESSFUL in 15s (up-to-date report reused); **0 errors / 51 warnings**
   - Log: `gradle-lint.log`
3. `git diff --check` / status: only new cycle-4 integration evidence untracked; unrelated test-side-effect edits to `SCORECARD.csv` and existing `quality/**` files were reverted after the run.
4. Proxy evaluation (from approved branch evidence `cycle-4/agent-3/proxy-scorecard-after.json`): X 132/140 = 0.9429, YouTube 131/139 = 0.9424, Web 134/140 = 0.9571; abstain 32/32 each; revisit suppression 84/84; identical to Cycle 3 baseline. Proxy-only, not device/human evaluation.

## Post-push CI verification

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
- `android-tests` result: **Starting 127 tests** on emulator-5556 Android 15; final notice **106 passed / 0 failed / 21 skipped** (screen fixture: passed; periodic captions: passed). Existing skips 21 unchanged; line604 crash-recovery test and the full Phase18/StoreTest/Phase19/ChatPanel/ObservationRetention instrumentation suite completed with 0 failures. CI emulator evidence only.
- Local note: the repository docs/evidence commit containing these recorded results is a docs-only follow-up head after `17bc98f`; its own CI result is tracked in the final handoff/PR checks, not back-dated into this file.

## Not executed / unresolved (not treated as success)

- `connectedDebugAndroidTest` / real Android runner: **not executed locally** (emulator prohibited by task; no physical device). `Phase18ConsentWithdrawalDeviceTest`, `StoreTest`, `ChatPanelConsentDeviceTest`, `Phase19SocialWebDeviceTest` and `ObservationRetentionDeviceTest` are compile-verified locally; CI run 50694195391 executed the 127-test instrumentation suite green on emulator-5556 Android 15 (106 passed / 0 failed / 21 skipped).
- `upgrade-from-051`: not executed locally; CI run 50694195391 job `upgrade-from-051` **succeeded**.
- Physical device (Motorola edge 40), human evaluation, real DeepSeek API, paid services and research GPU remain unexecuted. Issue #26 acceptance, main merge, release, tags and force push are not performed; default remains `LEGACY` with Phase 19 debug-only opt-in, owner approval pending.

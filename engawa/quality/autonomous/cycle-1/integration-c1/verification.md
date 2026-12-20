# Cycle 1 integration candidate (PR #33) verification

- Date: 2026-12-21
- Base: `origin/main` = `3a5ba662379c3416055045b61f1ace25aedaa0bc`
- Branch: `t3/integrate-approved-engawa-work` (Draft PR #33)
- Model: `opencode-go/deepseek-v4.1-flash` (fixed; no fallback, no paid API, no GPU)
- Already in PR #33 before this pass:
  - `t3/memory-consent-gate` (`9ed13d5`)
  - `t3/phase19-screen-understanding` (`f769b0f`)
- Approved branches integrated in this pass (all merges clean, no conflicts):
  - `t3/fix-phase19-ci-regressions` (`a19c841`) fast-forward
  - `t3/prevent-chat-memory-leaks` (`1050286`) merge commit `0545cca`
  - `t3/narrative-diary-consent-cleanup` (`67eddca`, based on `origin/t3/narrative-consent-screen-memory` `58b28ab`) merge commit `6891c70`
- Environment: JDK 17.0.20.101 (Microsoft) and Temurin 21.0.7 (Gradle JDK store), Android SDK `C:/Users/junca/AppData/Local/Android/Sdk`, Gradle `--offline --no-daemon`
- Paid API calls: 0 / GPU: none / New dependencies: none / New external services: none / New voice-output development: none

## Baseline (PR #33 head `5289e46`, CI run 50668879627)

- `debug-apk`: 827 tests completed, 2 failed (`Phase19SocialWebTest` CJK cue role failures on JDK 21).
- `android-tests`: 95 passed / 3 failed / 21 skipped (`ObservationRetentionDeviceTest` confidential rejection token collision, `Phase19SocialWebDeviceTest` realStoreV6 ordering and mockOverlay setup order).
- `upgrade-from-051`: pass. `eval` / `release-signed-apk`: skipped.

## Commands and results after integration

1. JDK 17 targeted JVM:
   - `JAVA_HOME=C:\Program Files\Microsoft\jdk-17.0.20.101-hotspot` `.\gradlew.bat --offline --no-daemon :app:testDebugUnitTest --tests "dev.muse.plus.Phase19SocialWebTest" --tests "dev.muse.plus.MemoryConsentRetentionTest"`
   - BUILD SUCCESSFUL in 51s
   - `Phase19SocialWebTest`: tests=14 failures=0 errors=0 skipped=0
   - `MemoryConsentRetentionTest`: tests=11 failures=0 errors=0 skipped=0
   - Targeted total: 25 tests / 0 failures / 0 errors / 0 skipped
2. JDK 21 full JVM + compile/build:
   - `JAVA_HOME=C:\Users\junca\.gradle\jdks\eclipse_adoptium-21-amd64-windows.2` `.\gradlew.bat --offline --no-daemon :app:testDebugUnitTest :app:compileDebugAndroidTestJavaWithJavac :app:compileReleaseJavaWithJavac :app:assembleDebug`
   - BUILD SUCCESSFUL in 4m 17s
   - Full JVM XML results: 152 suites / 830 tests / 0 failures / 0 errors / 0 skipped (827 baseline + 1 CJK boundary regression + 2 ChatPanel consent contract tests; no existing tests removed)
   - `Phase19SocialWebTest`: 14/14; `MemoryConsentRetentionTest`: 11/11
   - `compileDebugAndroidTestJavaWithJavac`: BUILD SUCCESSFUL (compiled only; includes `ObservationRetentionDeviceTest`, `Phase19SocialWebDeviceTest`, `Phase18ConsentWithdrawalDeviceTest`, `ChatPanelConsentDeviceTest`)
   - `compileReleaseJavaWithJavac`: BUILD SUCCESSFUL
   - `assembleDebug`: BUILD SUCCESSFUL (`app/build/outputs/apk/debug/app-debug.apk`, 113,732,909 bytes)
3. JDK 21 Android lint:
   - `.\gradlew.bat --offline --no-daemon :app:lintDebug`
   - BUILD SUCCESSFUL in 58s; lint report: 0 errors / 51 warnings

## Not executed / unresolved

- Android emulator was not used and `connectedDebugAndroidTest` was not executed. The four instrumentation tests above are compile-verified only locally; real-device/CI execution and the original 3 failing device tests plus unchanged 21 existing skips and `upgrade-from-051` remain to be confirmed by PR #33 CI after push.
- Physical Motorola edge 40, human evaluation, real DeepSeek API billing reconciliation: 0 runs.
- Optional hardening not implemented: `Store.applyConsentScope` runs `adaptation().forgetText` after transaction commit; a crash in that narrow window relies on next cleanup, while diary cleanup recovers from entry tombstones.
- Phase 19 scores remain DOM-proxy-only; flags remain LEGACY default/debug-only opt-in; main merge/public/tag/release require owner approval.
- Other open PRs/branches (#32, #30, #25, #23, #3, etc.) were not modified, closed, or deleted.

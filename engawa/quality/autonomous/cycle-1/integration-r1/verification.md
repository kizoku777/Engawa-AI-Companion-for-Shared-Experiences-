# Cycle 1r integration candidate verification

- Date: 2026-12-21
- Base: `origin/main` = `3a5ba662379c3416055045b61f1ace25aedaa0bc`
- Branch: `t3/integrate-approved-engawa-work`
- Model: `opencode-go/deepseek-v4.1-flash` (fixed; no fallback)
- Integrated approved branches:
  - `t3/memory-consent-gate` (`9ed13d5`)
  - `t3/phase19-screen-understanding` (`f769b0f`)
- Conflicts during merge: none (both merged cleanly with `--no-ff` onto latest `origin/main`)
- Environment: JDK 17.0.20.1, Android SDK `C:/Users/junca/AppData/Local/Android/Sdk`, Gradle `--offline --no-daemon`
- Paid API calls: 0
- GPU: none used
- New dependencies / external services: none
- New voice output development: none

## Commands and results

1. Targeted JVM tests:
   - `.\gradlew.bat --offline --no-daemon :app:testDebugUnitTest --tests "dev.muse.plus.Phase19SocialWebTest" --tests "dev.muse.plus.MemoryConsentRetentionTest"`
   - BUILD SUCCESSFUL
   - `Phase19SocialWebTest`: 13 tests / 0 failures / 0 errors / 0 skipped
   - `MemoryConsentRetentionTest`: 9 tests / 0 failures / 0 errors / 0 skipped
   - Targeted total: 22 tests / 0 failures / 0 errors / 0 skipped
2. Full JVM regression:
   - `.\gradlew.bat --offline --no-daemon :app:testDebugUnitTest`
   - BUILD SUCCESSFUL
   - 152 suites / 827 tests / 0 failures / 0 errors / 0 skipped
3. Android instrumentation test compilation (compile only, NOT executed):
   - `.\gradlew.bat --offline --no-daemon :app:compileDebugAndroidTestJavaWithJavac`
   - BUILD SUCCESSFUL
4. Release Java compilation:
   - `.\gradlew.bat --offline --no-daemon :app:compileReleaseJavaWithJavac`
   - BUILD SUCCESSFUL
5. Debug APK assembly:
   - `.\gradlew.bat --offline --no-daemon :app:assembleDebug`
   - BUILD SUCCESSFUL

## Not executed / unresolved

- Android emulator was not used and `connectedDebugAndroidTest` was not run.
  `Phase19SocialWebDeviceTest` and `ObservationRetentionDeviceTest` compiled only.
- Physical Motorola edge 40, human evaluation and real DeepSeek API billing reconciliation: 0 runs.
- Phase 19 proxy scores remain proxy-only (X 0.9429, YouTube 0.9424, Web 0.9571; abstain 32/32 each; revisit suppression 84/84).
- `Store.withdrawNarrativeConsent()` direct deletion of `source=screen19` / `shared:<kind>:obs_*` rows remains unresolved; the merged
  `t3/memory-consent-gate` branch gates runtime episodic writes in `CompanionMemory`/`ChatPanel` and does not modify `Store.java`.
- Other open PRs/branches (#32, #30, #25, #23, #3, etc.) were not modified or merged.
- main merge requires owner review and approval; flags remain LEGACY default / debug-only opt-in, public release remains NO-GO.

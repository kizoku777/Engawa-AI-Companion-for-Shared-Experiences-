# Engawa

[日本語](README.md) | **English**

**AI Companion for Shared Experiences**

Celebrate a game's turning point together. Recall a theory from an earlier episode. Keep quiet company while studying.

Engawa is an independent Android AI companion designed to share everyday experiences through conversation, gestures, emotional expressions and memories.
**0.6.0-dev · Android 14+ · 2026-12-21**

[PR #29](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/29) landed on [main at 3a5ba66](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/commit/3a5ba662379c3416055045b61f1ace25aedaa0bc). The public preview remains v0.5.1-preview. The [release freeze](QUALITY_FREEZE.md) still applies.

## What is on main

| Area | Status |
|---|---|
| Perception | Screen text, subtitles and visual changes from permitted sources. The Stage 11 acoustic gate uses playback availability and voice activity. |
| Memory | SQLite v6 provides BM25 retrieval, source tracking and deletion of derived memories. |
| Companion | AutonomyHost coordinates speech, gestures and silence. LEGACY remains the default. Experimental reflection, personality and humor features require debug opt-in. |
| Character and UI | Character packs, Canvas rendering, 53 actions, veranda and onboarding are integrated. Physical-device evaluation is pending. |
| DeepSeek | Requests reserve and settle costs. The default monthly cap is USD 3.03, about JPY 500 at the assumed rate of 165. Actual billing remains unverified. |

[Phase 19](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/30) is pending. The [milestone](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/26) requires at least 90% content understanding **in each** of YouTube, X and Web. Native app and human evaluation remain outstanding.

## Verification and distribution

PR #29 passed 805 JVM tests. Android 15 emulator results were 93 passed, 0 failed and 21 existing opt-in skips. Lint reported 0 errors and 51 warnings.

[Integration evidence](engawa/CORE_PRODUCT_INTEGRATION_REPORT.md) · [Runtime paths](engawa/ACTIVE_EXECUTION_PATHS.md) · [Budget](engawa/API_BUDGET_REPORT.md) · [Post-merge CI](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions/runs/50651939410)

- [v0.5.1-preview](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/releases/tag/v0.5.1-preview) is the older public preview, not Phase 15. It is also used by the upgrade compatibility workflow.
- [Actions](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions) contains development-build results and time-limited artifacts; those are not public releases.
- [Setup](engawa/README.md), [signing and migration](engawa/SIGNING.md). Different APK signing keys prevent in-place upgrades; check export limitations before uninstalling.
- Build with JDK 21, Android SDK 35 and Gradle Wrapper 8.10.2 (Java 17 source compatibility):

```sh
cd engawa
./gradlew :app:testDebugUnitTest :app:lintDebug :app:assembleDebug
```

## Documentation

- [Technology and architecture (Japanese)](engawa/TECHNOLOGY.md)
- [Current development status](engawa/DEVELOPMENT_STATUS.md)
- [Research and branch index](engawa/REPOSITORY_INDEX.md)
- [Roadmap](engawa/ENGAWA_ROADMAP.md)
- [Privacy hardening](engawa/PRIVACY_HARDENING_REPORT.md) / [persistence recovery](engawa/PERSISTENCE_RECOVERY_REPORT.md)
- [Phase 15.1 quality recovery report](engawa/PHASE15_1_QUALITY_RECOVERY_REPORT.md) / [reproduce](engawa/REPRODUCE_PHASE15_1.md) / [failure cases](engawa/FAILURE_CASES_PHASE15_1.json) / [matrix](engawa/QUALITY_RECOVERY_MATRIX.csv) / [real-device checklist](engawa/PHASE15_1_REAL_DEVICE_CHECKLIST.md)
- [Rights and distribution](RIGHTS_AND_DISTRIBUTION.md) / [asset terms](ASSET_LICENSE.md) / [third-party notices](engawa/THIRD_PARTY_NOTICES.md)

Screen and audio access, memory persistence and cloud sharing are separately controlled. User-authored storage and exports may contain unredacted data; no perfect sensitive-information detection or cryptographic erasure is claimed.

Tohoku Itako © SSS LLC. Unofficial, noncommercial, free fan project; software licenses do not grant rights to character artwork or third-party assets.

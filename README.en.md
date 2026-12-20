# Engawa

[日本語](README.md) | **English**

**AI Companion for Shared Experiences**

Celebrate a game's turning point together. Recall a theory from an earlier episode. Keep quiet company while studying.

Engawa is an independent Android AI companion designed to share everyday experiences through conversation, gestures, emotional expressions and memories.

> **Development preview — 0.6.0-dev, Phase 15**  
> Android 14+. Updated 2026-12-20. The verified product baseline is [`a30a2b8`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/commit/a30a2b817def9eb6842e1ba6017395c5aeff7b8b). This is not a stable public release or a physical-device-validated build.

> **Latest integration CI: 5 unresolved Android test failures.** [Run 50588679530](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions/runs/50588679530) passed JVM/lint/debug APK and upgrade checks, but Android 15 reported 59 passed / 5 failed / 10 skipped. Persistent signing keys are not configured. [Issue #21](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/21) tracks the failures; no new release is being published.

> **Quality repair freeze:** resolve all five [Issue #21](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/21) regressions first. Feature/UI work and research adoption into the product are paused; no release until the quality gates and owner approval. [Quality freeze / release gates (Japanese)](QUALITY_FREEZE.md).

## Unified integration candidate: `integration/unified-engawa-experience` (2026-12-20)

An independent candidate branch from the frozen `main` baseline (`147f6db`) combines the Issue #21 fix with research and UX work in one companion. **All new unified capabilities are opt-in and OFF by default.** It does not modify `main`, publish a release, or lift the quality freeze.

| Item | Status |
| --- | --- |
| Issue #21 (five Phase 15 Android 15 regressions) | `39e8cb0` preserved as `3af672f`; Phase 15.1 evidence included (JVM 647 tests, Android 15 emulator 64 pass / 0 fail / 10 skip, kill/restart, 31-minute soak, 12 privacy probes, 25 fault probes) |
| Unified candidates (default OFF) | `unifiedMemory`, `unifiedCognition`, `unifiedHumor`, `unifiedPerception`, `unifiedBudgetGuard`. No normal settings UI was added; every default is `false`. See [enabled features report](engawa/ENABLED_FEATURES_REPORT.md) |
| Adopted UX and rendering | `21ebee4` (veranda, time themes, onboarding, speech bubbles) and `f0780a3` (visual P0 recovery, generic character-pack spec, quality polish) merged. The portable rendering engine stays debug-only opt-in and fails closed to LEGACY in release |
| Evaluation and budget | Synthetic JVM comparison [EXPERIENCE_EVALUATION.md](engawa/EXPERIENCE_EVALUATION.md) (not real API/device/human evidence) and 60 h/month ≤500 JPY estimate [API_BUDGET_REPORT.md](engawa/API_BUDGET_REPORT.md) |
| Verification | [REGRESSION_REPORT.md](engawa/REGRESSION_REPORT.md). 0 paid API calls, no GPU. Physical Motorola edge 40, real Android Canvas rendering, real DeepSeek output and human evaluation remain unverified |
| Deliverables | [Integration matrix](engawa/MASTER_INTEGRATION_MATRIX.csv) · [Architecture](engawa/UNIFIED_ARCHITECTURE.md) · [Failure cases](engawa/FAILURE_CASES.json) · [License audit](engawa/LICENSE_AUDIT.md) · [Reproduce](engawa/REPRODUCE.md) · [Roadmap](engawa/ROADMAP.md) |

## Features and status

| Area | Status |
| --- | --- |
| Screen, subtitle and playback audio observation | Implemented with user consent, ML Kit OCR, accessibility, SenseVoice and YAMNet; real-game generalization remains under study |
| Character expressions | Existing 53 motion IDs, WebP rendering, lip-sync and embodied arbitration; experimental body flags default off |
| Memory and cognition | SQLite, episodic memory, work-specific narrative, predictions, truth maintenance and OCC appraisal |
| Autonomous speech | On-device v3 engine. LEGACY is the default; the distilled gate is debug-only SHADOW and DISTILLED is disabled |
| Privacy and recovery | Central sanitizer, deletion generations, durable recovery, app exclusions, usage budgets; not a guarantee of complete PII detection |
| Stage 11 acoustic understanding | Research reference + candidate (default OFF). Only the pure-Java event state machine and audio-unavailable gate were ported; no research weights are bundled; real-device audio is unverified |
| Stage 12 Japanese humor | Candidate (default OFF). 360-case parity, unified safety gate, persistent explicit rejection/cooldown. Synthetic authored data only; no human or real-LLM evaluation |
| Long-term shared memory, forgetting, reflection and personality growth | Candidate (default OFF). `unifiedMemory` adds cited derived records, tombstones and deletion cascades; device performance and real-data evaluation are not measured |
| Portable animation and character pack exchange | Candidate assets (renderer default OFF / debug only). Stage 4/V2 renderer and generic pack spec; Java2D real-pixel evidence exists, Android Canvas/device verification is pending |

Engawa prioritizes local lightweight processing and selectively consults a cloud model (primarily DeepSeek) with consent and budget controls. The embedded general-purpose LLM was removed in 0.6. Offline mode retains local activity and expressions rather than promising full LLM intelligence.

## Verification and distribution

The Phase 15 baseline reports **645/645 JVM tests**, lint **0 errors / 40 warnings**, 25/25 independent fault probes and a dedicated Android 15 emulator kill/restart recovery test. Physical Motorola edge 40 performance, human-rated quality and real-world model accuracy are not verified. Synthetic results are not production accuracy.

The unified candidate branch (`integration/unified-engawa-experience`, 2026-12-20) measured **142 JVM suites / 763 tests / 0 failures / 0 errors / 0 skipped**, `lintDebug` **0 errors / 51 warnings**, and successful `assembleDebug` / `assembleDebugAndroidTest` / `compileReleaseJavaWithJavac`. On a dedicated Android 15 AVD: `UnifiedStoreDeviceTest` **3/3**, the existing regression set (Store / Narrative / Phase 11 Memory / Consent / CharacterPack / Activity / Overlay) **20/20**, and UX capture + Phase 14 **4/4** passed. The full device suite reported **67 passed / 1 failed / 10 skipped of 78**; the unresolved failure is the existing test `ScreenObservationTest.oneTapSeesReaderAndConversationOperatesIt`. See [REGRESSION_REPORT.md](engawa/REGRESSION_REPORT.md) for details and for what remains unverified (physical Motorola edge 40, real DeepSeek API, real Android Canvas rendering, human evaluation). Phase 15.1 evidence (JVM 647, Android 15 64 pass / 0 fail / 10 skip of 74, kill/restart, 31-minute soak, 12 privacy probes, 25/25 fault probes) is included under `engawa/quality/phase15_1/after/`.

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
- [Rights and distribution](RIGHTS_AND_DISTRIBUTION.md) / [asset terms](ASSET_LICENSE.md) / [third-party notices](engawa/THIRD_PARTY_NOTICES.md)

Screen and audio access, memory persistence and cloud sharing are separately controlled. User-authored storage and exports may contain unredacted data; no perfect sensitive-information detection or cryptographic erasure is claimed.

Tohoku Itako © SSS LLC. Unofficial, noncommercial, free fan project; software licenses do not grant rights to character artwork or third-party assets.

# Engawa

[日本語](README.md) | **English**

**AI Companion for Shared Experiences**

Celebrate a game's turning point together. Recall a theory from an earlier episode. Keep quiet company while studying.

Engawa is an independent Android AI companion designed to share everyday experiences through conversation, gestures, emotional expressions and memories.

> **Development preview — 0.6.0-dev, Phase 15**  
> Android 14+. Updated 2026-12-20. The verified product baseline is [`a30a2b8`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/commit/a30a2b817def9eb6842e1ba6017395c5aeff7b8b). This is not a stable public release or a physical-device-validated build.

> **Quality-repair status (merged to main via PR #22 as `2c83d36`):** `fix/phase15-release-reliability` (base `147f6db`, fix `39e8cb0`) fixes all five [Issue #21](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/21) Android 15 regressions. Dedicated Android 15 emulator full regression: **64 passed / 0 failed / 10 skipped (existing opt-in skips)**; JVM **647/647**; lint **0 errors / 40 warnings**; privacy probes **12/12**; fault probes **25/25**; process-kill/restart recovery passed; 31分連続稼働成功（実時間1,860.529秒・620 frames・API 0回）; 0.5.1移行・同一試験鍵更新経路は成功（リリース署名鍵は未登録）. Persistent signing keys are still not configured, no physical-device run was performed, and main merge/RC/public release remain pending. The quality freeze and release hold continue. See the [Phase 15.1 report](engawa/PHASE15_1_QUALITY_RECOVERY_REPORT.md).
>
> Earlier main CI [run 50588679530](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions/runs/50588679530) (main `a81a3cb`) passed JVM/lint/debug APK and upgrade checks but had 59 passed / 5 failed / 10 skipped on Android 15; that remains the historical baseline until this fix is reviewed and merged.

> **Quality repair freeze:** the five [Issue #21](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/21) regressions are fixed and verified on the quality-repair branch, but are **not merged to main** yet. Feature/UI work and research adoption into the product remain paused; no release until the remaining quality gates and owner approval. [Quality freeze / release gates (Japanese)](QUALITY_FREEZE.md).

## Features and status

| Area | Status |
| --- | --- |
| Screen, subtitle and playback audio observation | Implemented with user consent, ML Kit OCR, accessibility, SenseVoice and YAMNet; real-game generalization remains under study |
| Character expressions | Existing 53 motion IDs, WebP rendering, lip-sync and embodied arbitration; experimental body flags default off |
| Memory and cognition | SQLite, episodic memory, work-specific narrative, predictions, truth maintenance and OCC appraisal |
| Autonomous speech | On-device v3 engine. LEGACY is the default; the distilled gate is debug-only SHADOW and DISTILLED is disabled |
| Privacy and recovery | Central sanitizer, deletion generations, durable recovery, app exclusions, usage budgets; not a guarantee of complete PII detection |
| New perception models, humor, long-term forgetting and continuous mesh animation | Research candidates, **not shipped**. `feature/portable-character-animation` (`5b66cfe`) is a frozen, unintegrated candidate. See the [research index](engawa/REPOSITORY_INDEX.md) |

Engawa prioritizes local lightweight processing and selectively consults a cloud model (primarily DeepSeek) with consent and budget controls. The embedded general-purpose LLM was removed in 0.6. Offline mode retains local activity and expressions rather than promising full LLM intelligence.

## Verification and distribution

The Phase 15 baseline reports **645/645 JVM tests**, lint **0 errors / 40 warnings**, 25/25 independent fault probes and a dedicated Android 15 emulator kill/restart recovery test. Physical Motorola edge 40 performance, human-rated quality and real-world model accuracy are not verified. Synthetic results are not production accuracy.

Quality-repair branch `fix/phase15-release-reliability` (unmerged) reports **647/647 JVM tests** (645 preserved + 2 regression tests), lint **0 errors / 40 warnings**, dedicated Android 15 emulator **74 tests / 64 passed / 0 failed / 10 skipped (same existing opt-in skips)**, privacy probes **12/12**, fault probes **25/25** (runtime replay 28/28; 24h/72h virtual safety violations 0), kill/restart recovery passed, 31分連続稼働成功（実時間1,860.529秒・620 frames・API 0回）, 0.5.1移行・同一試験鍵更新経路は成功（リリース署名鍵は未登録）. Signing keys, physical-device evaluation, main merge, RC and public release remain pending.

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


## Phase 16 integration status (2026-12-20, branch `integration/phase16-unified-experience`, not merged to main)

Phase 16 connects validated research and existing Engawa modules into the existing memory, cognition, speech, embodiment, screen/audio, DeepSeek coordination and budget paths. **Every new capability is debug-only and OFF by default**; LEGACY, the existing 53 actions and existing consent/deletion/budget contracts are preserved. No paid API call, GPU, new research, new DB/schema or new bundled model was added.

- Base: `650a21b` (`fix/phase15-release-reliability`; PR #22 was merged to `main` as `2c83d36` during Phase 16 verification, so this PR contains only Phase 16 changes against `main`). This branch has not been merged to main; no release signing-key registration, publication or tags.
- Implemented: 501st+ memory candidate retrieval fix; provenance `source_ids`, tombstones and transitive derived-record deletion; summary source-link enforcement; saved-vector integrity guard; structured reflection wired through TruthMaintenanceLayer/NarrativeUnderstanding/WorldModelSession/OccAppraisal/AdaptiveProfile/ReflectionTiming; unified Stage 12 humor policy + two tiny models (3,229 B / 8,975 B) + inside-joke state store + nonverbal mapping to existing 53 clips; unified `SPEAK | SILENT_EMBODIED | IGNORE` router; generic screen/acoustic router for X/YouTube/web/reading-study/anime + pure-Java Stage 11 acoustic gate; 5-level DeepSeek escalation router; ¥500/month bucket budget guard.
- Held: character/UX branches (`fix/portable-character-visual-quality`, `feature/immersive-veranda-ux`, etc.) are not integrated because Android real-pixel/device and human evaluation remain unverified and other workstreams are in progress; existing bubbles/veranda/onboarding/53 actions are untouched. Social & Web Understanding research is `in_progress`, so X/web expose input contracts only (no research model imported).
- Verification: JVM **131 suites / 687 tests / 0 failed / 0 skipped**; lint **0 errors / 40 warnings**; release Java compilation passed; dedicated Android 15 emulator (API 35 x86_64, port 5580) full regression **78 tests / 68 passed / 0 failed / 10 skipped (existing opt-ins)**; privacy probes **12/12**; runtime replay **28/28** (fault injection 25/25); 0.5.1 migration, kill/restart and 31-minute soak (see `engawa/REGRESSION_REPORT.md`); APK size/SHA-256 under `quality/phase16/after/`.
- Synthetic comparison: X/YouTube/Web/Anime/StudyReading 15 min each = **40 before/after pairs** saved from deterministic offline synthetic replay (`engawa/quality/phase16/experience_comparison.csv`). Legacy 40 utterances/40 API-equivalent → integrated 14 local utterances, 0 API, 20 silent-embodied, 6 silence; 0 interruptions while user speaking; 0 tense-scene speech. **Synthetic/offline, not human or real-device evaluation.**
- Not executed: physical Motorola edge 40, human naturalness/funniness evaluation, live DeepSeek billing verification, release signing/publication. Quality freeze continues.
- Details: `engawa/INTEGRATED_FEATURES_REPORT.md`, `engawa/UNIFIED_ARCHITECTURE.md`, `engawa/ACTIVE_EXECUTION_PATHS.md`, `engawa/MASTER_INTEGRATION_MATRIX.csv`, `engawa/REGRESSION_REPORT.md`, `engawa/REAL_DEVICE_CHECKLIST.md`.

## Phase 19 Social & Web screen-understanding status (2026-12-21, branch `integration/phase19-social-web-understanding`, Draft PR, not merged to main)

For [Issue #26](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/26), the best Stage 2 configuration (AX + OCR + observed title/URL rules) and Stage 14 layout separation, deduplication, consultation and memory contracts are integrated as pure-Java `SocialWebScreenEngine` on the real product path. **Default is LEGACY (OFF)**; SHADOW and explicit opt-in are **debug-only**, and Release always falls back to LEGACY. No new normal setting, Gradle dependency, OCR/ASR engine, model weights (**0 files / 0 bytes**) or database/schema change (Store remains v5). VLM teachers, distilled students, embeddings/rerankers and RapidOCR/tesseract are rejected.

- Wiring: existing `ScreenAccess` (visible AX nodes + existing ML Kit OCR lines + title + non-password address-bar-like URL only) -> `UnifiedPerceptionRouter` -> `UnifiedExperienceController` -> existing `SpontaneousSpeechGate` / `EmbodiedBody` 53 IDs / `ReflectionIntegration` / `UnifiedHumorPolicy` / `UnifiedEscalationRouter` / `UnifiedBudgetGuard`. Screen memories use existing Store v5 + `UnifiedMemoryLedger` with source links, following existing delete/consent-withdrawal/wipe cascades. **Phase 17 (PR #25: schema v6 / shared experience memory / personality) and Phase 18 (PR #27: rendering/UX) are unmerged and are not reimplemented**; Phase 19 connects to existing Phase 16 hooks.
- Screen understanding: YouTube (title, channel, subtitles/dialogue, watched range, comment/ad/related exclusion), X (author, quote, reply, ads, thread context, duplicate/revisit suppression, handle anonymization), Web (headings/body, ad/nav/comment/related separation, verbatim claim/evidence extraction, read range, URL-host attribution) in ja/en/zh-Hant/zh-Hans, with existing injection quarantine and PII redaction applied to every line.
- DeepSeek consultation: no new network path; Phase 19 only **restricts** existing gates (`DEVICE_ONLY` / `TEXT_ONLY` / `ONE_IMAGE_PLUS_TEXT` / `SILENT`, 120 calls/hour cap). **Zero paid API calls**, CPU only. 60h/month and 500 JPY/month estimates are in `engawa/API_BUDGET_REPORT.md`.
- Evaluation (**JVM proxy**, 84 Stage 2 real screens rebuilt as DOM-proxy AX + research OCR lines; weak DOM-derived references, no human labels, not native Android measurement): answerable X **0.8357** (117/140) / YouTube **0.8993** (125/139) / Web **0.9286** (130/140); unanswerable abstain **1.0000** in all three domains (32/32 each); revisit duplication suppression **84/84** (Phase 16 LEGACY 0/84). Legacy answerable accuracy: X 0.4429 / YouTube 0.4820 / Web 0.4357. **The Issue #26 90% target for every domain is not achieved** (X and YouTube are below 90%; key_point 0.607-0.821). Real-device and human-labelled acceptance has not been performed; no 90% / real-device-verified / release-ready claim is made. See `engawa/SCORECARD.csv` / `engawa/quality/phase19/`.
- Verification: full JVM regression, lint, dedicated Android 15 AVD regression, migration, kill/restart and 30-minute soak results are recorded in `engawa/REGRESSION_REPORT.md`. Release signing key, physical Motorola edge 40, real DeepSeek API, human evaluation, main merge, publication and default ON remain unexecuted or pending owner approval.
- Documents: `engawa/PHASE19_INTEGRATION_REPORT.md`, `engawa/SCREEN_UNDERSTANDING_REPORT.md`, `engawa/SCREEN_UNDERSTANDING_ACCEPTANCE.md`, `engawa/ANDROID_INTEGRATION_REPORT.md`, `engawa/MASTER_INTEGRATION_MATRIX.csv`, `engawa/ACTIVE_EXECUTION_PATHS.md`, `engawa/API_BUDGET_REPORT.md`, `engawa/FAILURE_CASES.json`, `engawa/REPRODUCE.md`.
# Engawa

[日本語](README.md) | **English**

**AI Companion for Shared Experiences**

Celebrate a game's turning point together. Recall a theory from an earlier episode. Keep quiet company while studying.

Engawa is an independent Android AI companion designed to share everyday experiences through conversation, gestures, emotional expressions and memories.

> **Development — 0.6.0-dev**
> Android 14+. Updated 2026-12-21. The current `main` baseline is [`38c044b`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/commit/38c044baf6055791f667dd92d2d71b284ea43e3b) (PR #33 merged to main; merge source head [`470708d`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/commit/470708dc9fe14332a14daa6cfc8ad8c8ca8f2ed4), mergedAt 2026-12-21T04:36:37Z). The latest main CI is Engawa APK run `50729300988` (head `38c044b`): `debug-apk` / `upgrade-from-051` / `android-tests` passed (Android 15 emulator: 106 passed / 0 failed / 21 skipped, screen fixture passed, periodic captions passed). `release-signed-apk` job concluded success but no signed APK was generated because persistent signing-key secrets are unregistered. PR #33 integrated the Phase 19 Method C screen understanding forward port (default LEGACY, release fail-closed, debug-only opt-in), consent gate, consent-withdrawal deletion, reuse of schema v6 canonical memory, C2-F03 consent UI label restriction, and the Cycle 4 fixture fix into main. This is not a stable public release or a physical-device-validated build. See [main integration status](engawa/MAIN_MERGE_READINESS.md) and [First Milestone checklist](engawa/FIRST_MILESTONE_CHECKLIST.md).

> **Quality-repair status (merged to main via PR #22 as `2c83d36`):** `fix/phase15-release-reliability` (base `147f6db`, fix `39e8cb0`) fixed the five [Issue #21](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/21) Android 15 regressions and is merged to main. At that time, dedicated Android 15 emulator full regression was **64 passed / 0 failed / 10 skipped (existing opt-in skips)**; JVM **647/647**; lint **0 errors / 40 warnings**; privacy probes **12/12**; fault probes **25/25**; process-kill/restart recovery passed; 31-minute soak passed (real time 1,860.529 s, 620 frames, 0 API calls); 0.5.1 migration/same-test-key update path passed (persistent release signing key not registered). No physical-device run was performed; the public-release freeze and hold continue. See the [Phase 15.1 report](engawa/PHASE15_1_QUALITY_RECOVERY_REPORT.md).

> **Quality and public-release freeze (continuing):** Issue #21 regressions are fixed and merged, but public releases (e.g. 0.6.0-preview), tags, signing-key registration/changes and default-ON flags remain frozen until explicit owner approval. Feature/UI additions and unapproved research integration remain paused; work is limited to post-merge review of PR #33 (merged as `38c044b`), docs-only reconciliation and remaining gates. Physical Motorola edge 40 validation, human evaluation, live DeepSeek API billing reconciliation and formal Issue #26 acceptance are not executed; public release remains **NO-GO**. [Quality freeze / release gates (Japanese)](QUALITY_FREEZE.md).

## Features and status

| Area | Status |
| --- | --- |
| Screen, subtitle and playback audio observation | Implemented with user consent, ML Kit OCR, accessibility, SenseVoice and YAMNet; real-game generalization remains under study |
| Character expressions | Existing 53 motion IDs, WebP rendering, lip-sync and embodied arbitration; experimental body flags default off |
| Memory and cognition | SQLite schema v6 canonical memory on `main` via PR #29 (`entries`, `derived_memories`, `deletion_tombstones`), episodic memory, work-specific narrative, predictions, truth maintenance and OCC appraisal; Phase 16/18 experimental flags are debug-only opt-in, default OFF |
| Phase 19 Method C screen understanding / consent gate | **Merged to main via PR #33 (`38c044b`)**. `SocialWebScreenEngine` / `SocialWebExperienceBridge` / `Phase19Flags`, default LEGACY, release fail-closed, runtime memory consent gate and consent-withdrawal deletion. Experimental features are debug-only opt-in (class B); existing default paths are class A. Proxy reference X 0.9429 / YouTube 0.9424 / Web 0.9571 is fixed JVM DOM-proxy fixture only, not real-screen, human evaluation or Issue #26 acceptance |
| Autonomous speech | On-device v3 engine. LEGACY is the default; the distilled gate is debug-only SHADOW and DISTILLED is disabled |
| Privacy and recovery | Central sanitizer, deletion generations, durable recovery, app exclusions, usage budgets; not a guarantee of complete PII detection |
| New perception models, humor, long-term forgetting and continuous mesh animation | Research candidates, **not shipped**. `feature/portable-character-animation` (`5b66cfe`) is a frozen, unintegrated candidate. See the [research index](engawa/REPOSITORY_INDEX.md) |

Engawa prioritizes local lightweight processing and selectively consults a cloud model (primarily DeepSeek) with consent and budget controls. The embedded general-purpose LLM was removed in 0.6. Offline mode retains local activity and expressions rather than promising full LLM intelligence.

## Verification and distribution

**Latest main (PR #33 merge commit `38c044b` / merge source head `470708d`)**: local JDK 17 full JVM **153 suites / 852 tests / 0 failures / 0 errors / 0 skipped**, `lintDebug` **0 errors / 51 warnings**, `assembleDebug` passed (APK 113,749,293 bytes, SHA-256 `0A29B48C40C005DB3AE769F600BF525B0631D6B418BCA4AC24D79A0720B1EF47`), `compileDebugAndroidTestJavaWithJavac` passed (**compile only**). **Latest main CI** Engawa APK run `50729300988` (head `38c044b`, updated 2026-12-21T04:43:56Z) passed `debug-apk` / `upgrade-from-051` / `android-tests` (Android 15 emulator: 106 passed / 0 failed / 21 skipped, screen fixture passed, periodic captions passed). `release-signed-apk` job concluded success but no signed APK was generated because persistent signing-key secrets are unregistered. Local `connectedDebugAndroidTest` and `upgrade-from-051` were not executed (no emulator/device locally). **Physical Motorola edge 40, real-screen Accessibility/ML Kit OCR, human labels/evaluation and live DeepSeek API billing reconciliation, and formal Issue #26 acceptance are not executed (0 cases)**; proxy reference values (X 132/140=0.9429, YouTube 131/139=0.9424, Web 134/140=0.9571, abstain 32/32 each, revisit 84/84) are not real-data 90% achievement or formal acceptance. See [MAIN_MERGE_READINESS.md](engawa/MAIN_MERGE_READINESS.md), [FIRST_MILESTONE_CHECKLIST.md](engawa/FIRST_MILESTONE_CHECKLIST.md), [SCREEN_UNDERSTANDING_ACCEPTANCE.md](engawa/SCREEN_UNDERSTANDING_ACCEPTANCE.md).

Historical Phase 15 baseline (`a30a2b8`) / Phase 15.1 (merged to main via PR #22 `2c83d36`) report: **647/647 JVM tests**, lint **0 errors / 40 warnings**, 25/25 independent fault probes, 12/12 privacy probes, dedicated Android 15 emulator kill/restart recovery, 0.5.1 migration/same-test-key update path passed (release signing key not registered). Persistent signing key, physical-device evaluation and public release remain pending. Synthetic results are not production accuracy.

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
- [Main integration status (PR #33 merged as 38c044b / main CI run 50729300988)](engawa/MAIN_MERGE_READINESS.md)
- [First Milestone checklist (Issue #26)](engawa/FIRST_MILESTONE_CHECKLIST.md)
- [Screen understanding acceptance (proxy vs device/human/API)](engawa/SCREEN_UNDERSTANDING_ACCEPTANCE.md)
- [Integration matrix A–G](engawa/MASTER_INTEGRATION_MATRIX.csv) / [active execution paths](engawa/ACTIVE_EXECUTION_PATHS.md) / [API budget report (estimates, not bills)](engawa/API_BUDGET_REPORT.md) / [real-device checklist (not executed)](engawa/REAL_DEVICE_CHECKLIST.md)
- [Research and branch index](engawa/REPOSITORY_INDEX.md)
- [Roadmap](engawa/ENGAWA_ROADMAP.md)
- [Privacy hardening](engawa/PRIVACY_HARDENING_REPORT.md) / [persistence recovery](engawa/PERSISTENCE_RECOVERY_REPORT.md)
- [Phase 15.1 quality recovery report](engawa/PHASE15_1_QUALITY_RECOVERY_REPORT.md) / [reproduce](engawa/REPRODUCE_PHASE15_1.md) / [failure cases](engawa/FAILURE_CASES_PHASE15_1.json) / [matrix](engawa/QUALITY_RECOVERY_MATRIX.csv) / [real-device checklist](engawa/PHASE15_1_REAL_DEVICE_CHECKLIST.md)
- [Rights and distribution](RIGHTS_AND_DISTRIBUTION.md) / [asset terms](ASSET_LICENSE.md) / [third-party notices](engawa/THIRD_PARTY_NOTICES.md)

Screen and audio access, memory persistence and cloud sharing are separately controlled. User-authored storage and exports may contain unredacted data; no perfect sensitive-information detection or cryptographic erasure is claimed.

Tohoku Itako © SSS LLC. Unofficial, noncommercial, free fan project; software licenses do not grant rights to character artwork or third-party assets.


## Phase 16 integration status (historical 2026-12-20 record; merged to main via PR #24. The Phase 16/18 sections below are history)

> The sections below are historical integration records. The current source of truth is `main` `38c044b` (PR #33 merged; merge source head `470708d`) with main CI run `50729300988` success. This docs-only reconciliation branch `t3/pr33-ci-integration-readiness` is not merged. See [DEVELOPMENT_STATUS.md](engawa/DEVELOPMENT_STATUS.md) and [MAIN_MERGE_READINESS.md](engawa/MAIN_MERGE_READINESS.md).

Phase 16 connects validated research and existing Engawa modules into the existing memory, cognition, speech, embodiment, screen/audio, DeepSeek coordination and budget paths. **Every new capability is debug-only and OFF by default**; LEGACY, the existing 53 actions and existing consent/deletion/budget contracts are preserved. No paid API call, GPU, new research, new DB/schema or new bundled model was added.

- Base: `650a21b` (`fix/phase15-release-reliability`; PR #22 was merged to `main` as `2c83d36` during Phase 16 verification, so this PR contains only Phase 16 changes against `main`). This branch has not been merged to main; no release signing-key registration, publication or tags.
- Implemented: 501st+ memory candidate retrieval fix; provenance `source_ids`, tombstones and transitive derived-record deletion; summary source-link enforcement; saved-vector integrity guard; structured reflection wired through TruthMaintenanceLayer/NarrativeUnderstanding/WorldModelSession/OccAppraisal/AdaptiveProfile/ReflectionTiming; unified Stage 12 humor policy + two tiny models (3,229 B / 8,975 B) + inside-joke state store + nonverbal mapping to existing 53 clips; unified `SPEAK | SILENT_EMBODIED | IGNORE` router; generic screen/acoustic router for X/YouTube/web/reading-study/anime + pure-Java Stage 11 acoustic gate; 5-level DeepSeek escalation router; ¥500/month bucket budget guard.
- Held: character/UX branches (`fix/portable-character-visual-quality`, `feature/immersive-veranda-ux`, etc.) are not integrated because Android real-pixel/device and human evaluation remain unverified and other workstreams are in progress; existing bubbles/veranda/onboarding/53 actions are untouched. Social & Web Understanding research is `in_progress`, so X/web expose input contracts only (no research model imported).
- Verification: JVM **131 suites / 687 tests / 0 failed / 0 skipped**; lint **0 errors / 40 warnings**; release Java compilation passed; dedicated Android 15 emulator (API 35 x86_64, port 5580) full regression **78 tests / 68 passed / 0 failed / 10 skipped (existing opt-ins)**; privacy probes **12/12**; runtime replay **28/28** (fault injection 25/25); 0.5.1 migration, kill/restart and 31-minute soak (see `engawa/REGRESSION_REPORT.md`); APK size/SHA-256 under `quality/phase16/after/`.
- Synthetic comparison: X/YouTube/Web/Anime/StudyReading 15 min each = **40 before/after pairs** saved from deterministic offline synthetic replay (`engawa/quality/phase16/experience_comparison.csv`). Legacy 40 utterances/40 API-equivalent → integrated 14 local utterances, 0 API, 20 silent-embodied, 6 silence; 0 interruptions while user speaking; 0 tense-scene speech. **Synthetic/offline, not human or real-device evaluation.**
- Not executed: physical Motorola edge 40, human naturalness/funniness evaluation, live DeepSeek billing verification, release signing/publication. Quality freeze continues.
- Details: `engawa/INTEGRATED_FEATURES_REPORT.md`, `engawa/UNIFIED_ARCHITECTURE.md`, `engawa/ACTIVE_EXECUTION_PATHS.md`, `engawa/MASTER_INTEGRATION_MATRIX.csv`, `engawa/REGRESSION_REPORT.md`, `engawa/REAL_DEVICE_CHECKLIST.md`.


## Phase 18 — Long-Term Shared Memory Integration (merged to main via PR #29 `3a5ba66`; history below)

Branch: `integration/phase18-memory-intelligence` (base `integration/phase16-unified-experience` `745e355`).
PR #29 was merged to main; PR #33 (merged to main as `38c044b`) reuses this schema v6 canonical memory and added the Phase 19 Method C screen understanding forward port plus consent gate / consent-withdrawal deletion.
All new Phase 18 flags are debug-only and OFF by default;
no paid API, GPU, release, signing-key or other-team character/UX change was made.

- **One canonical memory ledger:** schema v6 (`derived_memories` / `derived_sources` /
  `deletion_tombstones` + `entries.work_key` / `event_key` / `source_ids` / `pinned` / `archived` /
  retrieval counters) replaces the parallel Phase 16 narrative ledger. `UnifiedMemoryLedger` now delegates
  to schema v6 for real `Store` handles; the legacy `phase16:memory:ledger` JSON is migrated once and
  removed. Deleted text hashes block backup-import resurrection; stale writers are rejected by the
  deletion-generation guard.
- **Durable search:** SQLite postings index + exact BM25 + lightweight reranker over `muse.db`; benchmarked
  at 1k / 10k / 100k / 300k synthetic memories; independent natural-Japanese-question evaluation
  (orthographic variants, work-title omission/paraphrase, old-vs-recent/importance, unknown abstention).
- **Structured shared experiences:** `SharedExperienceMemory` stores watched videos/anime, web/X findings,
  game success/failure/comeback, predictions/results, shared jokes and character opinions/changes with
  stable keys, citations, explicit uncertainty, soft adaptive forgetting and deletion propagation.
- **Memory-grounded reflection/humor:** `MemoryCognitionBridge` reuses `ReflectionIntegration`,
  `UnifiedHumorPolicy` and `SpontaneousEmbodiedRouter` (yesterday's video, prediction correction,
  days-ago game moments, no rejected-joke reuse, cooldown, no interruption), plus opt-in cited memory
  context (≤3 items / 240 estimated tokens) in `CompanionMemory.promptContext`.
- **Synthetic evaluation only (not human or LLM-judge):** 120 Japanese shared-experience conversation
  comparisons across virtual 30/90/365/1095-day checkpoints, reflection evidence audit, humor safety audit,
  prompt token and ¥500/month budget simulation. See [SHARED_EXPERIENCE_MEMORY_REPORT.md](engawa/SHARED_EXPERIENCE_MEMORY_REPORT.md),
  [SCHEMA_MIGRATION_REPORT.md](engawa/SCHEMA_MIGRATION_REPORT.md), [REFLECTION_AND_HUMOR_COMPARISON.md](engawa/REFLECTION_AND_HUMOR_COMPARISON.md),
  [MEMORY_INTEGRATION_REPORT.md](engawa/MEMORY_INTEGRATION_REPORT.md), [API_BUDGET_REPORT.md](engawa/API_BUDGET_REPORT.md),
  [MEMORY_SEARCH_BENCHMARK.csv](engawa/MEMORY_SEARCH_BENCHMARK.csv), [REGRESSION_REPORT.md](engawa/REGRESSION_REPORT.md),
  [FAILURE_CASES.json](engawa/FAILURE_CASES.json), [REPRODUCE.md](engawa/REPRODUCE.md), and `engawa/quality/phase18/`.
- **Quality freeze continues:** no physical-device validation, no release/RC. At the time of this record no main merge was performed; PR #29 was later merged to main `3a5ba66`, PR #33 was merged to main `38c044b` (main CI run `50729300988` success), and this docs-only reconciliation branch remains unmerged with physical-device/human evaluation still unexecuted.

## Phase 18 character & UX final integration (historical 2026-12-20 record; merged to main via PR #29 `3a5ba66`)

Uses PR #24 (`745e355`, `integration/phase16-unified-experience`) as the sole source of truth for all intelligence layers and selectively merges only the Phase 17 portable character renderer, character packs, immersive veranda/time-theme/bubble/onboarding UX, and API 35 screen-fixture fix with zero duplicate intelligence modules. **All experimental flags remain OFF by default**, original artwork is untouched, 0 paid API calls, no GPU, and `QUALITY_FREEZE.md` remains in effect.

- **Phase 1 (CI EOL fix):** Added `.gitattributes` enforcing `text eol=lf` for character-pack `.json`/`.md` (and `binary` for `.webp`/`.png`), updated `rehash_pack.py`/`build_packs.py` to always emit LF, and regenerated `itako/manifest.json` (`expressions.json` 2,517 B) and `aurora_pixel/manifest.json` (`expressions.json` 516 B) from canonical LF bytes. Verified identical hashes across Windows and Linux fresh checkouts and GitHub Actions CI.
- **Phase 2–3 (zero-duplication merge & pack portability):** Preserved 100% of PR #24's memory ledger/deletion, reflection, `UnifiedHumorPolicy`/`TinyHumorModel`, speech/embodied router, perception/acoustic router, and budget guard while adding the zero-hardcode `Stage4CharacterRenderer` + `AndroidCharacterCanvas` (with 3 Android-only visual bug fixes), `itako`/`aurora_pixel` pack swap, and veranda UX. See [CHARACTER_PACK_AUTHORING_GUIDE.md](engawa/CHARACTER_PACK_AUTHORING_GUIDE.md).
- **Phase 4 (verification):** JVM **144 suites / 775 tests / 0 failures**, lint **0 errors / 51 warnings**, release Java compile passed, dedicated Android 15 emulator (API 35, `emulator-5598`) full regression **`OK (82 tests)` / 0 failures** (`Phase16UnifiedDeviceTest` 4/4, `ScreenObservationTest` 4/4, `Phase17AndroidCanvasVerificationDeviceTest` 3/3, `UxAfterCaptureAndRegressionDeviceTest` 1/1), 30-minute real-time Android 15 Canvas soak **`OK (1 test)`** (1,800.01 s / 38,782 frames / p50 3.644 ms / p99 10.685 ms / PSS 56,975→57,359 kB / 0 inversions / 0 lip-sync conflicts / 0 draw-after-stop), **GitHub Actions CI (PR #27 run `50630266699`) 100% PASS** (`debug-apk`, `android-tests` 70 passed / 0 failed / 12 skipped, `upgrade-from-051`), 5 real Android 15 co-viewing demo MP4/GIFs (mock dialogue explicitly labeled), verified Debug APK SHA-256 `59aa152834d72a2fd9a7ca82a597a0fc2e7f4aa491ea655495244dfa295b262d`.
- **Not executed:** Physical Motorola edge 40, human subjective evaluation, live DeepSeek API calls, persistent release signing/publication. Details: [PHASE18_INTEGRATION_REPORT.md](engawa/PHASE18_INTEGRATION_REPORT.md).

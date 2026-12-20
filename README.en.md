# Engawa

[日本語](README.md) | **English**

**AI Companion for Shared Experiences**

Celebrate a game's turning point together. Recall a theory from an earlier episode. Keep quiet company while studying.

Engawa is an independent Android AI companion designed to share everyday experiences through conversation, gestures, emotional expressions and memories.

> **Development preview — 0.6.0-dev, Phase 15**  
> Android 14+. Updated 2026-12-20. The verified product baseline is [`a30a2b8`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/commit/a30a2b817def9eb6842e1ba6017395c5aeff7b8b). This is not a stable public release or a physical-device-validated build.

> **Phase 20 integration preparation (2026-12-21, Agent 3 independent QA):** PR #29 is merged to main (`3a5ba662379c3416055045b61f1ace25aedaa0bc`). PR #30 (Phase 19 social/web screen understanding) is an unmerged draft (`6708c25`) that conflicts with main and currently fails the `debug-apk` CI check (root cause: JDK 21 vs local JDK 17 `\b` word-boundary behavior after Japanese text). See the [T3 parallel development / Phase 20 plan](engawa/T3_PARALLEL_DEVELOPMENT.md) and the [Agent 3 handoff and audit](engawa/quality/t3-parallel/AGENT3_INTEGRATION_QA_HANDOFF.md). Public release, signing keys and default flags remain frozen/unchanged.

> **Quality-repair status (merged to main via PR #22 as `2c83d36`):** `fix/phase15-release-reliability` (base `147f6db`, fix `39e8cb0`) fixes all five [Issue #21](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/21) Android 15 regressions. Dedicated Android 15 emulator full regression: **64 passed / 0 failed / 10 skipped (existing opt-in skips)**; JVM **647/647**; lint **0 errors / 40 warnings**; privacy probes **12/12**; fault probes **25/25**; process-kill/restart recovery passed; 31分連続稼働成功（実時間1,860.529秒・620 frames・API 0回）; 0.5.1移行・同一試験鍵更新経路は成功（リリース署名鍵は未登録）. Persistent signing keys are still not configured, no physical-device run was performed, and RC/public release remain pending. The quality freeze and release hold continue. See the [Phase 15.1 report](engawa/PHASE15_1_QUALITY_RECOVERY_REPORT.md).
>
> Earlier main CI [run 50588679530](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions/runs/50588679530) (main `a81a3cb`) passed JVM/lint/debug APK and upgrade checks but had 59 passed / 5 failed / 10 skipped on Android 15; that remains the historical baseline until this fix is reviewed and merged.

> **Quality repair freeze:** the five [Issue #21](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/21) regressions are fixed and merged to main via PR #22 / #24. Public release, signing keys and default flags remain paused until the remaining quality gates and owner approval; Phase 20 integration is prepared on a review branch without direct pushes to main. [Quality freeze / release gates (Japanese)](QUALITY_FREEZE.md).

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

Quality-repair branch `fix/phase15-release-reliability` (merged to main via PR #22 as `2c83d36`) reports **647/647 JVM tests** (645 preserved + 2 regression tests), lint **0 errors / 40 warnings**, dedicated Android 15 emulator **74 tests / 64 passed / 0 failed / 10 skipped (same existing opt-in skips)**, privacy probes **12/12**, fault probes **25/25** (runtime replay 28/28; 24h/72h virtual safety violations 0), kill/restart recovery passed, 31分連続稼働成功（実時間1,860.529秒・620 frames・API 0回）, 0.5.1移行・同一試験鍵更新経路は成功（リリース署名鍵は未登録）. Signing keys, physical-device evaluation, main merge, RC and public release remain pending.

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


## Phase 18 — Long-Term Shared Memory Integration (review branch, debug flags OFF)

Branch: `integration/phase18-memory-intelligence` (base `integration/phase16-unified-experience` `745e355`).
Main is untouched; this is a review branch only. All new Phase 18 flags are debug-only and OFF by default;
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
- **Quality freeze continues:** no physical-device validation, no release/RC, no main merge until owner
  review and real-device/human evaluation.

## Phase 18 character & UX final integration (2026-12-20, branch `integration/phase18-character-experience`, not merged to main)

Uses PR #24 (`745e355`, `integration/phase16-unified-experience`) as the sole source of truth for all intelligence layers and selectively merges only the Phase 17 portable character renderer, character packs, immersive veranda/time-theme/bubble/onboarding UX, and API 35 screen-fixture fix with zero duplicate intelligence modules. **All experimental flags remain OFF by default**, original artwork is untouched, 0 paid API calls, no GPU, and `QUALITY_FREEZE.md` remains in effect.

- **Phase 1 (CI EOL fix):** Added `.gitattributes` enforcing `text eol=lf` for character-pack `.json`/`.md` (and `binary` for `.webp`/`.png`), updated `rehash_pack.py`/`build_packs.py` to always emit LF, and regenerated `itako/manifest.json` (`expressions.json` 2,517 B) and `aurora_pixel/manifest.json` (`expressions.json` 516 B) from canonical LF bytes. Verified identical hashes across Windows and Linux fresh checkouts and GitHub Actions CI.
- **Phase 2–3 (zero-duplication merge & pack portability):** Preserved 100% of PR #24's memory ledger/deletion, reflection, `UnifiedHumorPolicy`/`TinyHumorModel`, speech/embodied router, perception/acoustic router, and budget guard while adding the zero-hardcode `Stage4CharacterRenderer` + `AndroidCharacterCanvas` (with 3 Android-only visual bug fixes), `itako`/`aurora_pixel` pack swap, and veranda UX. See [CHARACTER_PACK_AUTHORING_GUIDE.md](engawa/CHARACTER_PACK_AUTHORING_GUIDE.md).
- **Phase 4 (verification):** JVM **144 suites / 775 tests / 0 failures**, lint **0 errors / 51 warnings**, release Java compile passed, dedicated Android 15 emulator (API 35, `emulator-5598`) full regression **`OK (82 tests)` / 0 failures** (`Phase16UnifiedDeviceTest` 4/4, `ScreenObservationTest` 4/4, `Phase17AndroidCanvasVerificationDeviceTest` 3/3, `UxAfterCaptureAndRegressionDeviceTest` 1/1), 30-minute real-time Android 15 Canvas soak **`OK (1 test)`** (1,800.01 s / 38,782 frames / p50 3.644 ms / p99 10.685 ms / PSS 56,975→57,359 kB / 0 inversions / 0 lip-sync conflicts / 0 draw-after-stop), **GitHub Actions CI (PR #27 run `50630266699`) 100% PASS** (`debug-apk`, `android-tests` 70 passed / 0 failed / 12 skipped, `upgrade-from-051`), 5 real Android 15 co-viewing demo MP4/GIFs (mock dialogue explicitly labeled), verified Debug APK SHA-256 `59aa152834d72a2fd9a7ca82a597a0fc2e7f4aa491ea655495244dfa295b262d`.
- **Not executed:** Physical Motorola edge 40, human subjective evaluation, live DeepSeek API calls, persistent release signing/publication. Details: [PHASE18_INTEGRATION_REPORT.md](engawa/PHASE18_INTEGRATION_REPORT.md).

# Engawa

[日本語](README.md) | **English**

**AI Companion for Shared Experiences**

Celebrate a game's turning point together. Recall a theory from an earlier episode. Keep quiet company while studying.

Engawa is an independent Android AI companion designed to share everyday experiences through conversation, gestures, emotional expressions and memories.

> **Development preview — 0.6.0-dev, Phase 15**  
> Android 14+. Updated 2026-12-20. The verified product baseline is [`a30a2b8`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/commit/a30a2b817def9eb6842e1ba6017395c5aeff7b8b). This is not a stable public release or a physical-device-validated build.

> **Quality-repair branch status (not merged to main):** `fix/phase15-release-reliability` (base `147f6db`, fix `39e8cb0`) fixes all five [Issue #21](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/21) Android 15 regressions. Dedicated Android 15 emulator full regression: **64 passed / 0 failed / 10 skipped (existing opt-in skips)**; JVM **647/647**; lint **0 errors / 40 warnings**; privacy probes **12/12**; fault probes **25/25**; process-kill/restart recovery passed; 31分連続稼働成功（実時間1,860.529秒・620 frames・API 0回）; 0.5.1移行・同一試験鍵更新経路は成功（リリース署名鍵は未登録）. Persistent signing keys are still not configured, no physical-device run was performed, and main merge/RC/public release remain pending. The quality freeze and release hold continue. See the [Phase 15.1 report](engawa/PHASE15_1_QUALITY_RECOVERY_REPORT.md).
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

## Phase 17 (Shared Experience & Personality Integration) — unmerged development branch

- **Branch:** `integration/phase17-shared-experience` (`main` untouched, no release/publication; release hold continues). Based on `origin/main` @ `147f6db` with Phase 15.1 `650a21b` and Phase 16 `1c6428e` merged in.
- **LEGACY remains the default:** Phase 17 features are not enabled for normal users. They run only in debug builds via `phase17Mode=shadow` (numeric diagnostics only, no writes) or `phase17Mode=on` + `phase17ExplicitOptIn=true` (explicit verification opt-in); release builds always resolve to LEGACY. No new normal user settings were added.
- **Implemented:** 8-type shared-experience memory (reuses Phase 16 SQLite v6, no new DB, viewing is not endorsement, relevant-only recall, unknown-term abstention), structured reflection (TruthMaintenanceLayer / NarrativeUnderstanding / WorldModelSession / ReflectionTiming; future evidence rejected, plot recap/generic impressions/future leaks refused), character personality evolution (bounded, reversible, anti-sycophancy, absence never degrades, deletion recomputes to baseline), Japanese humor (Stage 12 UnifiedHumorPolicy unified safety guard, A/B/C/D strategy comparison, silent tsukkomi), inside-joke lifecycle (candidate/forming/mature/saturated/dormant/rediscovered/rejected/deleted; explicit rejection permanent; deletion prevents resurrection), speech/embodied arbitration (6 channels; suppressed during video explanation, user speech, focus, tense/serious scenes), and a DeepSeek monthly 500-yen budget plan (60 h/month; worst 0.47196 yen/call, 17 calls/h = 1,020 calls/month = 481.40 yen, max 1,059 calls).
- **Real product paths:** `AutonomyHost.step` -> `Phase17Coordinator.process` (opt-in only), Phase 17 context appended to the existing single think/chat requests (no extra API calls), `MuseOverlay.worldModelForPhase17()`, and deletion hooks. LEGACY has zero side effects.
- **Verification (commit `f627f68`, dedicated AVD `EngawaP17` / `emulator-5596`):** JVM **127 classes / 670 tests / 0 failures / 0 errors / 0 skipped**; Android 15 full device suite **OK (97 tests)**; Phase 16 schema **8/8**; Phase 17 kill/restart **phase 2 OK**; Phase 16 kill/restart rerun **OK**; privacy probes **12/12**; runtime **28 tests / 25/25 fault probes**; lint **0 errors / 40 warnings**; debug APK 111,101,594 B / SHA-256 `a6239eda…0527f093`. See `engawa/REGRESSION_REPORT.md` and `engawa/phase17_evidence/phase17_soak.log` for the 31-minute soak result.
- **Experience comparison:** 9 scenarios x 7 = **63 old-vs-improved pairs** (52 non-blank improved, 11 intentional silence, A-E mode comparison). **All utterances are deterministic mock/rule outputs, not real LLM output; 0 paid API calls, 0 human evaluators, no funniness/naturalness claim.**
- **Constraints:** CPU only (GPU 0), 0 paid API calls, 0 personal/Astra sealed data. Colab Social & Web Understanding and Antigravity animation/UX fixes are not integrated. Physical device, real DeepSeek quality evaluation and human evaluation were not performed.
- **Details:** [Phase 17 integration report](engawa/PHASE17_INTEGRATION_REPORT.md) / [active execution paths](engawa/ACTIVE_EXECUTION_PATHS.md) / [integration matrix](engawa/MASTER_INTEGRATION_MATRIX.csv) / [experience comparison](engawa/EXPERIENCE_COMPARISON.md) / [Japanese examples](engawa/JAPANESE_CONVERSATION_EXAMPLES.md) / [regression report](engawa/REGRESSION_REPORT.md) / [reproduce](engawa/REPRODUCE.md) / [API budget](engawa/API_BUDGET_REPORT.md) / [failure cases](engawa/FAILURE_CASES.JSON).

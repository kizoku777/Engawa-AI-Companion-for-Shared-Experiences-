# Engawa

[日本語](README.md) | **English**

**AI Companion for Shared Experiences**

An AI companion for Android 14+ that shares everyday smartphone experiences. An unofficial, free, noncommercial personal project.

Rather than simply answering questions, Engawa aims to understand permitted screen and playback-audio signals, recall shared experiences, and choose comments, expressive gestures, or quiet presence.

## What we’re building

**December 29, 2026** · [v0.7.0-preview](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/releases/tag/v0.7.0-preview) for Android 14+ enables integrated cognition, shared memory, screen understanding, character motion and streaming speech by default. Existing preferences, permissions and consent still apply.

### Two characters commenting on a game

When the player falls into the same pit again, one character might remember the last attempt and the other might tease them about it. If the player speaks up, the pair should drop any stale lines and respond. We’re testing how two characters use screen changes and shared memories to decide who speaks next and when to stay quiet.

A [30-minute trial](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/blob/e9a630e2dcc29c90dbf317ae4f5e82f0d936f90f/research/multi-character-dialogue/stage_a3/GAME_COMMENTARY_REPORT.md) combined casual conversation with commentary on a custom game. It displayed 81 spoken lines as text and nine pauses. Generating a batch of lines took 38.28 seconds on average, leaving gaps in the conversation. [Follow-up work](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/blob/e9a630e2dcc29c90dbf317ae4f5e82f0d936f90f/research/multi-character-dialogue/AUTO_PROGRESS.md) explores prefetching, streaming and interruptions.

### Expressions that fit the conversation

A character saying “I wasn’t surprised” should rarely look startled. The [Android prototype](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/blob/49dce4b527f0059b156884417437238e22b1758c/research/psd-emotional-expression-integration/ANDROID_INTEGRATION_HANDOFF.md) uses negation, quoted speech, mood and shared memories to choose among 18 expressions while preserving the existing motion. Users supply a local PSD or ZIP. The artwork is excluded and both import and emotional expression controls default to off.

After rule changes, the system matched the expected context in [98.44% of 320 synthetic scenes](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/blob/49dce4b527f0059b156884417437238e22b1758c/research/psd-emotional-expression-integration/ABLATION_AND_INDEPENDENT_EVAL_REPORT.md). Human review of natural conversations is pending.

[Research notes in Japanese](research/README.md) · [Draft integration PR #36](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/36)

## The experience we are aiming for

- Watch YouTube together and react to the content and earlier scenes.
- Share observations about X posts and web articles, recalling relevant memories.
- Build a relationship through shared memories and recurring inside jokes.
- Support study and reading without needlessly interrupting.
- Choose speech bubbles, expressions, gestures, or silence according to the situation.

These are product goals and design directions. The development version integrates the foundations below; actual experience quality is still being evaluated.

## What is in main

**[v0.7.0-preview](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/44) · Persistent signing and preview defaults**

- Switch sentence-by-sentence chat playback in Settings. Choose the hybrid rig, Stage4 mesh or original WebP under character preferences. PSD emotion routing applies only to a locally imported, active pack.
- The multi-character session factory is available to structured streams. Standard chat keeps its single speaker. Automatic two-speaker commentary remains a research prototype.

- **Product:** Phase 18 and Phase 19 are merged into [main](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/main) ([#29](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/29), [#33](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/33)); product baseline [`38c044b`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/commit/38c044baf6055791f667dd92d2d71b284ea43e3b).
- **Repository:** [#34](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/34) and [#35](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/35) are merged. Retired Kiro specifications were removed from the current tree; research is grouped and indexed in [research/](research/README.md).
- **Real-device UX and rendering (`main`):**
  - **UX improvements:** double-tap immediate screen commentary, opt-in Turbo Mode for fast-moving apps (such as X), screen-first topic priority, scrollable long speech bubbles, and an expression pace guard to prevent overly rapid switches.
  - **Screen-processing cost optimization (`main`):** OCR/VLM resolution separation + patch-aligned WebP Q75 (`VisionImageEncoder`), pan/scroll/HSV-cut/dHash-echo/thermal filter (`VisionEscalationFilter`), Text-First routing + incremental text-delta compression (`ScreenTextCompressor`), 2-stage neutral scene-memo separation wired through the default v3 `AutonomyHost` path (`SceneMemo` / `VisionPerceptionClient`), and API-tab savings/cache-rate warnings. See the [AI handoff guide (JP)](engawa/VISION_COST_OPTIMIZATION.md).
  - **Rendering, assets and structure:** Hybrid 2.5D layered rig (`itako_hybrid_rig`: hands-free base art, independent teacup prop, zero-ghost pose transitions, 53/53 individual Android 15 Canvas verification at `4.92 ms` p50 @ 60fps), local-only PSD/ZIP tachie importer (zero bundled third-party art, safe defaults), and modular `MuseOverlay` helpers (`OverlayMascotBridge` / `OverlayBubbleHelper`).
- **First milestone:** Each of the three domains exceeds 90% on a fixed proxy evaluation. **Real-device and human acceptance remains incomplete** ([#26](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/26)).
- **Distribution and privacy** · This is a prerelease. Screen capture, playback capture, storage and external sharing require their own permissions. Turbo mode and additional vision calls remain optional. Standalone DISTILLED speech and developer diagnostics stay disabled in the distributed app.

### First-milestone evaluation

| Domain | Answerable proxy accuracy | Key-point coverage | Target |
| --- | ---: | ---: | ---: |
| YouTube | 131/139 (94.24%) | 85.45% | 90% |
| X / SNS | 132/140 (94.29%) | 87.50% | 90% |
| Web | 134/140 (95.71%) | 89.29% | 90% |

Each domain abstained on 32/32 unanswerable cases. These are fixed proxy results using DOM and related fixtures, **not actual Android screen understanding or human-rated accuracy**. Key-point coverage still needs improvement.

[Acceptance criteria](engawa/SCREEN_UNDERSTANDING_ACCEPTANCE.md) · [Scorecard](engawa/SCORECARD.csv)

## Features and technology

| Area | Integrated technology |
| --- | --- |
| Screen understanding | Accessibility, ML Kit OCR, title/URL and temporal evidence, Phase 19 SocialWebScreenEngine on permitted content |
| Audio and speech activity | YAMNet, SenseVoice, Silero VAD, Stage 11 acoustic gate. Playback-audio recognition and voice output are separate |
| Long-term memory | SQLite v6, source-linked shared experiences, persistent BM25 retrieval, retention, deletion propagation, consent withdrawal and restart recovery |
| Personality, reflection and humor | Evidence and counterevidence, appraisal, reflection, personality evolution, inside jokes and speech/gesture arbitration |
| Character and UX | 53 actions, replaceable character packs, hybrid 2.5D layered rig (default, with legacy fallback), local-only PSD/ZIP tachie import (no third-party art bundled), double-tap immediate commentary, opt-in Turbo Mode, scrollable speech bubbles, veranda and onboarding |
| API and privacy | DeepSeek, monthly ¥500 budget guard at conservative 165 JPY/USD, pre-call reservations, privacy filtering, consent, stop and deletion controls |

Use on-device signals, decisions and retrieval where possible; delegate necessary language reasoning to the cloud. No additional always-resident large language model. Rejected distilled models remain research records.

Advanced game recognition, natural video/environmental audio understanding, humor quality and long real-device sessions remain unproven or unverified. The budget target is **¥500 or less for 2 hours/day × 30 days (60 hours/month)**; actual billing reconciliation is pending. New voice-output development is not currently planned.

[Technology and research adoption](engawa/TECHNOLOGY.md) · [Active execution paths](engawa/ACTIVE_EXECUTION_PATHS.md)

## Try or develop

- **Latest public preview** · [v0.7.0-preview](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/releases/tag/v0.7.0-preview), signed with the persistent certificate, versionCode 7.
- **Migration warning** · Public v0.6.0-preview and earlier have different signers and cannot be upgraded in place. Export memories as JSON first. Chats, settings and API keys are outside that backup. Keep the old installation if you cannot afford to lose its data. [Migration guide](engawa/SIGNING.md)
- **Previous comparison/upgrade baseline:** [v0.5.1-preview](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/releases/tag/v0.5.1-preview) (older baseline kept for upgrade checks; obsolete preview and backup releases were removed).
- **Development version:** [main](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/main) · [GitHub Actions](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions). Not a formal release. Read the [signing and upgrade guide](engawa/SIGNING.md) before installing APKs with different signatures.
- **Build:** Android 14+ (minSdk 34), SDK 35, JDK 21, Gradle wrapper 8.10.2. [Android guide](engawa/README.md)

### Verification

| Check | Result |
| --- | --- |
| [Product integration PR #33](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions/runs/50695173604) | JVM/build, Android regression and 0.5.1 migration passed; Android 106 passed, 0 failed, 21 existing conditional skips |
| [Cleanup PR #35](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions/runs/50733197995) | debug-apk, android-tests and upgrade-from-051 all passed |
| [Post-cleanup main CI](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions/runs/50734115746) | debug-apk passed. Android regression and migration were blocked by Maven Central HTTP 429 during dependency resolution; require re-verification |
| Real-device UX & hybrid rig automated tests & rendering QA | Full JVM unit test suite passed (including UX, Turbo Mode, PSD importer, hybrid rig and overlay helper split); 53/53 individual Android 15 Canvas actions verified with `4.92 ms` p50 draw time (60fps equivalent) |
| Physical device and human acceptance | Not performed/completed. Motorola edge 40 30/60/120-minute operation, understanding, rendering, thermal/battery, deletion recovery and billing remain to be measured |

## Repository layout

```text
engawa/                      Android product, tests and developer docs
research/
  perception-lab/            Perception research
  autonomous-engine/         Autonomous cognition / Colab notebook
  spontaneous-speech-gate/   Speech-gate evaluation and reproduction
  README.md                  Research index and independent branches
.github/workflows/           CI
```

Research files were relocated without changing their contents. Independent research weights, evaluations and failed experiments remain accessible through the index, without unnecessarily duplicating research artifacts in the product. Old development branches have not been deleted.

| Documentation | Purpose |
| --- | --- |
| [Current status](engawa/DEVELOPMENT_STATUS.md) | Integrated, unverified and deferred work |
| [Vision cost optimization handoff (JP)](engawa/VISION_COST_OPTIMIZATION.md) | Policy, implementation map and guardrails for reducing the 85% screen API cost |
| [Roadmap](engawa/ENGAWA_ROADMAP.md) | First-milestone acceptance, API optimization, UX, life/study management and research |
| [Research index](research/README.md) | Studies, evaluation, reproduction and pinned commits |
| [Repository index](engawa/REPOSITORY_INDEX.md) | Product, research, issues and PRs |
| [Quality and release gates](QUALITY_FREEZE.md) | Safety, signing and publication conditions |
| [Autonomous development ledger #31](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/31) | Tasks, failed attempts and handovers |
| [Maintenance](REPOSITORY_MAINTENANCE.md) | Retired documents and branch cleanup |

## Safety and rights

Screen observation, playback audio, cloud transmission and retention are subject to consent. Sensitive-data detection is not perfect; raw inputs and exports also require care.

Tohoku Itako © SSS LLC. Software and artwork licenses are separate. [Rights and distribution](RIGHTS_AND_DISTRIBUTION.md) · [Asset terms](ASSET_LICENSE.md) · [Third-party notices](engawa/THIRD_PARTY_NOTICES.md)

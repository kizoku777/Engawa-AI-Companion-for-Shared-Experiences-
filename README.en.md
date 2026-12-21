# Engawa

[日本語](README.md) | **English**

**AI Companion for Shared Experiences** — Android 14+, unofficial free noncommercial fan project.

Engawa shares everyday smartphone experiences, watching permitted screen and playback-audio signals, recalling shared memories and choosing brief comments, expressive gestures or quiet presence.

## Current development status (2026-12-21 JST)

Phase 18 canonical memory/character/UX and Phase 19 screen understanding are merged into `main` ([#29](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/29), [#33](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/pull/33), product baseline [`38c044b`](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/commit/38c044baf6055791f667dd92d2d71b284ea43e3b)). **Implementation and fixed proxy milestone reached; real-device/human acceptance is still pending.** Release freeze, LEGACY defaults and debug-only experimental opt-ins remain unchanged. DISTILLED is disabled.

| Domain | Answerable proxy accuracy | Target |
| --- | ---: | ---: |
| YouTube | 131/139 (94.24%) | 90% |
| X / SNS | 132/140 (94.29%) | 90% |
| Web | 134/140 (95.71%) | 90% |

Each domain abstained on 32/32 unanswerable proxy cases. Key-point coverage remains below 90% (YouTube 85.45%, X 87.50%, Web 89.29%). These are not native Android or human-rated accuracy figures. See [acceptance criteria](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/26) and [scorecard](engawa/SCORECARD.csv).

## What's in main

- Accessibility + ML Kit OCR, visible title/URL and Phase 19 social/web context; YAMNet, SenseVoice and VAD acoustic evidence.
- Canonical SQLite schema v6, persistent memory retrieval, provenance, deletion/cold-start recovery, bounded context and consent guards.
- Reflection, personality, humor/rejection management and speech-versus-gesture arbitration; new paths remain experimental.
- Existing 53 action IDs, portable character packs, veranda and onboarding improvements; actual device visual quality is unverified.
- DeepSeek monthly ¥500 guard at conservative 165 JPY/USD; actual billing for 60 hours/month remains unverified.
- No new always-resident large language model. Rejected teacher/student models remain research records. Advanced game understanding and human humor quality are not proven.

## Try or develop

- [Old public preview v0.5.1-preview](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/releases/tag/v0.5.1-preview) does not include the latest repairs.
- [Main](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/tree/main) and [Actions](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions): development builds, not a new public release.
- [PR #33 CI](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/actions/runs/50695173604): debug/JVM, Android and 0.5.1 migration passed; Android 106 passed, 0 failed, 21 existing conditional skips.
- [Android guide](engawa/README.md) / [signing and upgrades](engawa/SIGNING.md). JDK 21, Android SDK 35, Gradle wrapper 8.10.2.

## Documentation

[Current status](engawa/DEVELOPMENT_STATUS.md) · [Roadmap](engawa/ENGAWA_ROADMAP.md) · [Technology](engawa/TECHNOLOGY.md) · [Repository index](engawa/REPOSITORY_INDEX.md) · [Research index](research/README.md) · [Release freeze](QUALITY_FREEZE.md) · [Autonomous development ledger](https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-/issues/31) · [Maintenance](REPOSITORY_MAINTENANCE.md)

Consent, deletion and stop controls are present but sensitive-data detection is not perfect. Tohoku Itako © SSS LLC. Software licenses do not grant rights to third-party artwork. See [rights and distribution](RIGHTS_AND_DISTRIBUTION.md), [asset terms](ASSET_LICENSE.md), and [third-party notices](engawa/THIRD_PARTY_NOTICES.md).

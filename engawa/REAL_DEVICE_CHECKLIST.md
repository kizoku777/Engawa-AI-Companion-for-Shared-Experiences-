# Phase 16 Real-Device Checklist (NOT EXECUTED)

**Status: all items below are unchecked.** Phase 16 verification used JVM tests and a dedicated Android 15 x86_64 API 35 emulator only. No physical Motorola edge 40 or human evaluation was performed. Do not claim any item as verified until performed on the target device with a release-signing key under owner approval.

## Hardware / environment
- [ ] Motorola edge 40 (Android 15, arm64-v8a) clean install and in-place update from an approved signed build.
- [ ] Release signing key registered through owner-approved process and CI release job verified (currently unconfigured; release signing skipped).
- [ ] Battery temperature, thermal throttling, battery drain over 30+ min continuous observation at 2 h/day usage profile.
- [ ] PSS/RSS/proc memory on ARM64 (emulator PSS is recorded separately and not representative).
- [ ] CPU usage / frame timing for `EmbodiedBody` 53 actions, lip-sync, emotion afterglow and gaze during observation.
- [ ] Offline mode behavior after airplane mode/network loss/recovery.

## Screen / audio perception
- [ ] Real ML Kit OCR extraction on X, YouTube, web browser, reading/study apps and anime streaming (DRM-protected video must remain unavailable, no bypass).
- [ ] Accessibility/OCR line role filter on real pages: ads/navigation/comments excluded, handles redacted, no personal data persisted.
- [ ] `ScreenChangeAnalyzer` + near-duplicate suppression during scrolling and static scenes.
- [ ] YAMNet/SenseVoice existing optional model download, consent and `Stage11AcousticGate` hysteresis/refractory with real game/anime/film audio (no audio-only reaction).
- [ ] `AudioPlaybackCapture` compatibility/DRM behavior and mic+playback simultaneous capture.
- [ ] Audio unavailable/capture failure falls back to zero audio contribution with visual paths unchanged.

## Consent / privacy / deletion
- [ ] Cloud text/image/multi-frame controls remain blocked without observe/shareContext/vision consent; offline/device-only/SEVERE tier block.
- [ ] Screen text prompt-injection attempts in real apps are isolated as untrusted data, never executed; confirm no raw screen text leaks into logs/API prompts/debug report.
- [ ] Stop/deletion/consent withdrawal during in-flight request cancels/clears local text and does not create late writes.
- [ ] Deleting memory/work/clearAll propagates to ledger derived records, inside jokes, reflections and budget ledger; backup import cannot resurrect deleted text.
- [ ] Process kill/restart after clearAll leaves no recallable rows/derived data on physical device (emulator test passed).
- [ ] 0.5.1→0.6 migration with real user data (emulator disposable-key check passed; real release key update still required).

## Features / behavior
- [ ] `phase16Experience`, `phase16Humor`, `phase16Reflection`, `phase16Memory`, `phase16Perception`, `phase16Escalation`, `phase16Budget`, `phase16TinyHumorModel`, `phase16InsideJokes` remain OFF by default in release; debug-only opt-in cannot be enabled in release builds.
- [ ] Legacy default behavior unchanged; `DISTILLED` unreachable; SHADOW counters only.
- [ ] Humor policy: no interrupted speech, no jokes during distress/serious scenes, rejected topics never re-proposed, inside-joke cooldown/saturation, 53 existing clips only.
- [ ] Reflection: truth/narrative/world/OCC/profile/timing connections, bounded emotion, no network calls.
- [ ] Unified budget guard: reserve/reject/settle with real (mock-key/mock-network) call, no spend above ¥500/month cap, token dimensions logged; real API only with explicit owner approval and a separate budget validation, never with personal keys in tests.
- [ ] Animation/UX hold: existing bubble/veranda/onboarding unchanged; portable character P0/immersive veranda branches not merged until owner/real-pixel/device/human evaluation.

## Human / quality evaluation
- [ ] Human evaluation protocol (at least independent Japanese speakers) for humor naturalness/appropriateness and reflection quality; synthetic 360-scenario metrics are safety/regression only.
- [ ] Real-device soak ≥30 min with screen on/off, background, rotation, low battery/power-save, thermal states.
- [ ] Log review for crashes/ANRs and privacy regressions.

# Real-Device Checklist (Phase 16/18/19; NOT EXECUTED)

**Status (updated 2026-12-21, round 2 review reflected): all items below are unchecked.** Verification so far is local JVM tests, Android test compilation only locally, and GitHub Actions Android 15 emulator runs. PR #33 is merged to main as `38c044baf6055791f667dd92d2d71b284ea43e3b` (mergedAt 2026-12-21T04:36:37Z, merge source head `470708d`); main latest CI is Engawa APK run `50729300988` (head `38c044b`), `android-tests` success (106 passed / 0 failed / 21 skipped on emulator-5556), `upgrade-from-051` success, `debug-apk` success, `release-signed-apk` job success but no signed APK because persistent signing-key Secrets are unregistered (PR checks rollup shows skipped). Pre-merge PR #33 run `50695173604` (head `470708d`) was also green. Local JDK17 JVM: 153 suites / 852 tests / 0 failures / 0 errors / 0 skipped; lint 0 errors / 51 warnings; `compileDebugAndroidTestJavaWithJavac` success (compile only). No physical Motorola edge 40, real-screen Accessibility/ML Kit OCR, human label/human evaluation, or live DeepSeek API/billing reconciliation was performed. CI emulator green is **not** real-device evidence and does **not** grant Issue #26 formal acceptance. No new dependencies, no schema changes (schema v6 on main via PR #29 is reused by PR #33), no paid API calls (0), no GPU. Do not claim any item as verified until performed on the target device with a release-signing key under owner approval.

## Hardware / environment
- [ ] Motorola edge 40 (Android 15, arm64-v8a) clean install and in-place update from an approved signed build.
- [ ] Release signing key registered through owner-approved process and CI release job verified (currently unconfigured; release signing skipped).
- [ ] Battery temperature, thermal throttling, battery drain over 30+ min continuous observation at 2 h/day usage profile.
- [ ] PSS/RSS/proc memory on ARM64 (emulator PSS is recorded separately and not representative).
- [ ] CPU usage / frame timing for `EmbodiedBody` 53 actions, lip-sync, emotion afterglow and gaze during observation.
- [ ] Offline mode behavior after airplane mode/network loss/recovery.

## Screen / audio perception
- [ ] Phase 19 Method C on real X / YouTube / Web screens: real Accessibility tree + ML Kit OCR lines + title/URL candidates; measure capture success rate and 90% accuracy with real data/human labels (proxy 0.9429 / 0.9424 / 0.9571 on fixed JVM DOM-proxy fixture is not real-screen or human-labeled accuracy).
- [ ] Phase 19 consent UI labels on real banners (`CONSENT_UI_LABEL` heuristic covers <=40-char whole labels; verify consent-containing prose is not treated as chrome and actual consent banners are treated as NAV/chrome).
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
- [ ] narrativeMemory consent withdrawal removes `source=screen19` / `shared:<kind>:obs_*` rows, derived records, search index entries, episodic mirror and entry-derived diary/adaptation while preserving manual diary, out-of-scope memories and history conversations (CI emulator `android-tests` passed on main run `50729300988`; real device still unverified).
- [ ] Deleting memory/work/clearAll propagates to ledger derived records, inside jokes, reflections and budget ledger; backup import cannot resurrect deleted text.
- [ ] Process kill/restart after clearAll leaves no recallable rows/derived data on physical device (emulator test passed).
- [ ] 0.5.1→0.6 migration with real user data (emulator disposable-key check passed; real release key update still required).

## Features / behavior
- [ ] `phase16Experience`, `phase16Humor`, `phase16Reflection`, `phase16Memory`, `phase16Perception`, `phase16Escalation`, `phase16Budget`, `phase16TinyHumorModel`, `phase16InsideJokes` remain OFF by default in release; debug-only opt-in cannot be enabled in release builds.
- [ ] `phase19Mode` remains LEGACY in release (release fail-closed); SHADOW / EXPLICIT_OPT_IN are debug-only opt-in and cannot be enabled in release builds.
- [ ] Schema v6 canonical memory remains intact on device (entries, derived_memories, derived_sources, deletion_tombstones, generation guard); no schema change in PR #33; verify 0.5.1 upgrade and same-key update with persistent release key.
- [ ] Legacy default behavior unchanged; `DISTILLED` unreachable; SHADOW counters only.
- [ ] Humor policy: no interrupted speech, no jokes during distress/serious scenes, rejected topics never re-proposed, inside-joke cooldown/saturation, 53 existing clips only.
- [ ] Reflection: truth/narrative/world/OCC/profile/timing connections, bounded emotion, no network calls.
- [ ] Unified budget guard: reserve/reject/settle with real (mock-key/mock-network) call, no spend above ¥500/month cap, token dimensions logged; real API only with explicit owner approval and a separate budget validation, never with personal keys in tests.
- [ ] Animation/UX hold: existing bubble/veranda/onboarding unchanged; portable character P0/immersive veranda branches not merged until owner/real-pixel/device/human evaluation.

## Human / quality evaluation
- [ ] Human evaluation protocol (at least independent Japanese speakers) for humor naturalness/appropriateness and reflection quality; synthetic 360-scenario metrics are safety/regression only.
- [ ] Real-device soak ≥30 min with screen on/off, background, rotation, low battery/power-save, thermal states.
- [ ] Log review for crashes/ANRs and privacy regressions.
- [ ] Issue #26 formal acceptance decision (requires real-screen path, real data, human labels and human evaluation; proxy metrics alone are insufficient). Public release remains NO-GO until all gates and owner approval.

Related: [MAIN_MERGE_READINESS.md](MAIN_MERGE_READINESS.md) (PR #33 merged to main as `38c044b` / main CI run `50729300988`; docs-only reconciliation branch unmerged), [FIRST_MILESTONE_CHECKLIST.md](FIRST_MILESTONE_CHECKLIST.md), [SCREEN_UNDERSTANDING_ACCEPTANCE.md](SCREEN_UNDERSTANDING_ACCEPTANCE.md), `quality/autonomous/cycle-4/integration-c4/verification.md`.

# Phase 16 Screen & Audio Understanding Report

## 1. Scope and research classification

Phase 5 connects the existing device perception signals into a generic router for **X, YouTube, web browsing, reading/study and anime** (plus game), using only already-shipped capabilities: ML Kit OCR / Accessibility text, ScreenChangeAnalyzer frame-change flags, SenseVoice/VAD flags and YAMNet hit categories, plus RuntimeBudget tiers and consent preferences.

- `origin/research/social-web-understanding-indep` (`e58f1fa`) and parallel `origin/research/social-web-understanding` are **partial/in_progress**: 35 web / 34 YouTube synthetic items, no real X screens, no GPU teacher, no human evaluation; recommended local heuristics are not product code. Classification **D / input contract only**. `UnifiedPerceptionRouter` emits `social_web:post_thread_contract_v1` (X) and `social_web:article_contract_v1` (web); no research `ArticleBodyExtractor`, `ScreenLayoutRoles`, `TinyRoleModel`, OmniParser/Qwen or embedding is bundled or claimed as integrated.
- Stage 11 acoustic study (`origin/research/stage11-acoustic-understanding` @ `1982e06`): handoff recommends only Silero VAD (via existing sherpa AAR) + pure-Java state machine + audio-available gate as safe Tier 1; classifiers (Conformer-lite student, TinyTCN, CLAP fusion) are research/non-commercial or below target. Phase 16 integrates **pure-Java** `AcousticEventStateMachine` and `Stage11AcousticGate` selectively (**B**, behind debug `phase16Perception`); no ONNX/TFLite/student/TinyTCN/CLAP/Silero weights are bundled or downloaded. Existing optional user-downloaded SenseVoice/YAMNet paths are untouched.
- Stage 8/9/10 research models remain **D/E** (no weights bundled); existing Stage 8 gate signals / SHADOW feature mapping unchanged.

## 2. Implemented modules

### `UnifiedPerceptionRouter`
- Platform detection by package/activity/title: X, YouTube, Web, ReadingStudy, Anime, Game, Unknown. Contracts: `social_web:*_contract_v1`, `youtube:caption_contract_v1`, `study:page_contract_v1`, `anime:subtitle_contract_v1`, `game:event_contract_v1`, `generic:screen_contract_v1`.
- Line extraction: splits on newlines, strips blank, `Rules.redact` PII, replaces `@handle` with `[user]`, caps 40 lines / 240 chars; classifies roles HEADING/BODY/SUBTITLE/DIALOGUE/NAV/COMMENT/AD/UNKNOWN. NAV/AD/COMMENT lines are dropped from extraction; timestamp prefixes removed for subtitles; anime/YouTube short lines become subtitle/dialogue.
- Near-duplicate suppression: 64-bit local SimHash over extracted content only (not raw screen chrome); same platform within 5 s and Hamming distance ≤3 → `duplicateSuppressed`, lines emptied, reason `no_repeat_capture`; stops repeated capture/reaction/memory writes. Different content or >5 s is not suppressed.
- Consent/tier gates: `cloudTextAllowed` requires observe + shareContext + not offline/deviceOnly + tier != SEVERE; `cloudImageAllowed` additionally requires image + cloudVision or deepseekImages; `multiFrameAllowed` only for YouTube/Anime + FULL tier + image allowed + not user speaking. (Plan flags are consumed by escalation router too.)
- Audio: audio requires consent+availability; unavailable forces audio contribution zero; `audioCandidateOnly` true only when audio available; `speechReactionAllowed` always false — **audio alone never triggers speech or body reaction**.
- `reset()` clears dedupe and acoustic state on scene reset.

### `AcousticEventStateMachine`
Pure-Java frame-level decoder ported in behavior from Stage 11 research: per-class high/low hysteresis, minimum duration frames, same-class merge gap, refractory period, flush, reset. No dependencies.

### `Stage11AcousticGate`
Applied to existing `AcousticEvents.Hit` lists before Stage 8 feature ingestion when `phase16Perception` is enabled (`MuseOverlay.acoustic`):
- `audioAvailable(false)` clears state and returns empty list.
- High threshold 0.56, low 0.28, min duration 160 ms, merge gap 400 ms, refractory 1500 ms for repeated hits; weak-only hits counted/dropped; repeated hits within refractory suppressed.
- `vadFrame` / `asrGateOpen(now)` / static `asrAllowed(audioAvailable, vadSpeech, lastSpeechAt, now)`: ASR gate opens only when audio available, VAD speech true and ≥600 ms since last speech activity; short gaps are not barge-in/end-of-utterance. `asrMode(tier)` maps FULL/LIGHT→all, MODERATE→priority, SEVERE→off.
- `speechReactionAllowed()` always false; `candidateOnly()` true; numeric-only `summaryJson` for diagnostics.

## 3. Tests executed

`Phase16PerceptionAcousticTest` (6 tests):
1. Platform detection/contracts across all five required domains (X, YouTube, Web, ReadingStudy, Anime) + Game/Unknown.
2. Line roles: ads/nav/comments filtered, handles redacted to `[user]`, original handle absent, subtitles/dialogue/heading roles detected; anime reasons include `subtitle_platform`, multi-frame allowed only FULL tier + consent + image.
3. Near-duplicate suppression within 2 s (empty lines + reason), non-duplicate different content retained; cloud gating with missing consent, SEVERE tier, device-only mode.
4. Audio unavailable forces zero audio contribution/reasons and no ASR/candidate/reaction; audio available remains candidate-only and never speech reaction.
5. `Stage11AcousticGate` hysteresis/weak drop/refractory/restart/audio-unavailable/asr-gap thresholds/summary; `AcousticEventStateMachine` merge and min-duration behavior.
6. Runtime: full Android device suite pass; `MuseOverlay.acoustic` hook compiles and is inert when flag off.

## 4. Limitations

- ML Kit OCR/extraction and YAMNet/SenseVoice real-world accuracy on real X/YouTube/anime/game screens was not measured in this phase; only deterministic router/state-machine logic and synthetic tests were run.
- Social/Web research remains contract-only; no ArticleBodyExtractor/BM25/TinyRoleModel integration.
- Silero VAD ONNX is not newly wired by this branch (existing user-download/consent paths only); Stage 11 pure-Java gate operates on existing hit lists.
- Multi-frame image routing is only a plan level; actual multi-image capture/sending was not exercised (no paid API).
- Emulator is x86_64 API 35, not ARM64 physical device.

# External animation pipeline — Neon research handoff

Date: 2026-12-22 JST. Status: **Phase 0 static audit complete, implementation and device evaluation pending**.
Product main pinned at `0c027390cbf95728ce527a886decdae35a83a698`. Do not merge or publish until human/device acceptance.
This is separate from `research/gpu-character-animation-reconstruction`; preserve that branch and its GPU blocker.

## Goal
Keep Engawa's existing 53 unique semantic action IDs, cognition, speech/observation/memory and character identity. Investigate reuse of existing open-source animation authoring and runtime techniques to remove visibly abrupt expressions, pose drift and jerky motion on Android, without requiring GPU or paid API for the baseline. Do not replace the product with a desktop app. Keep all experimental paths debug-only/default-off; release remains LEGACY.

## Pinned upstreams and licensing
- [Make Desktop Pet](https://github.com/jj199703/make-desktop-pet/tree/833edabf9a2825f2f5d3865fee2c84adb41db1c7), MIT code. [Skill](https://github.com/jj199703/make-desktop-pet/blob/833edabf9a2825f2f5d3865fee2c84adb41db1c7/plugins/make-desktop-pet/skills/make-desktop-pet/SKILL.md) inspected. Its documented workflow includes 12 chronological frames per action by default, fixed 256x320 authoring canvas, torso/baseline anchors, individual frame duration, timing previews, asset validation, state-lazy decoding and WebP packaging. Windows Rust/Win32 runtime is not Android-compatible. The generation step depends on an available image generator; don't import that dependency or run external code blindly. Use existing authorized Engawa assets first. No generated substitute art if blocked.
- [Desktop Pet](https://github.com/TonyNa-code/desktop-pet/tree/10692367940c9c16e31b1fa21b4351ac726e2a24), MIT source. [Asset notice](https://github.com/TonyNa-code/desktop-pet/blob/10692367940c9c16e31b1fa21b4351ac726e2a24/ASSET_NOTICE.md) does not give blanket redistribution rights for artwork. Inspect character-pack manifest, sprite timing, optional Live2D motion/expression mapping. Do not copy bundled art, app icon or proprietary Cubism core. If a Live2D comparison is warranted, propose separately and obtain authorization for specific assets; no bundled model.
- Audit licenses of individual files/dependencies at pinned SHAs before copying. Preserve MIT notices with reused code; record file origins, upstream commit and local changes in THIRD_PARTY_NOTICES.md. Do not copy third-party art into public repo or APK without verified redistribution permission. Do not upload current character art to external services without authorization. Do not treat free download as open license.

## Phase 0 findings (verified static, not device results)
See `baseline_manifest.json` for every timing row. Base: 16 definitions; expansion: 38 definitions; overlap `sad` means 53 unique semantic IDs. Base 27 expressions, 38 poses, 18 layers. Both manifests already provide duration metadata; do NOT rewrite as if constant timing were used.
- `engawa/app/src/main/java/dev/muse/plus/MascotTrack.java`: TRANSITION_MS=140, MIN_MAJOR_DWELL_MS=160; existing cross-fade bookkeeping, variable durations, interruptibility. Verify actual draw/blink/lip arbitration before changing.
- `WebpMascot.java`: existing 48 MiB decoded bitmap LRU, single decode worker, spring transform state, fixed 1024 canvas coordinate system, default cadence caps 38/84/160 ms (~26.3/11.9/6.25 Hz upper bound for respective intervals, not actual measured FPS). Test if cadence or path selection causes apparent stutter. Cache misses and anchor drift are hypotheses, not established root causes.
- `engawa/CHARACTER_RIG_ARCHITECTURE.md` and `engawa/UX_INTEGRATION_CONTRACT.md`: existing Stage4 portable pack system, semantic Action53Bridge, CharacterRigState, Stage4CharacterRenderer, PortableCharacterController and fail-closed debug flags. Reuse boundaries rather than invent a third parallel cognition or animation architecture.
- Current base example: idle_alive 3000+130 ms; walk 210+210 ms; surprise 220/160/520/420/700 ms. Discrete samples do not imply measured frame rate, and a phase may reference the same image with procedural transforms.

## Phase 1: reproduce and compare before changing Android
1. Read the complete pinned upstream skill, reference format and actual scripts (compose_sequence, split_strip, render_sequence_preview, packager; verify implementations, not README claims). Record exact imports and licenses. Examine Desktop Pet character JSON and Live2D abstraction, not Electron or chat subsystem.
2. Use the existing Engawa manifests and authorized local assets, including original anchors. Build a headless authoring/validation tool in this research branch. Normalize coordinate spaces without individually maximizing bounding boxes or forcing airborne frames to ground. Preserve raw originals. Distinguish meaningful artistic body motion from accidental image alignment drift.
3. Generate baseline and candidate contact sheets/timed previews for idle, happy, surprise, walk, jump, sleep plus 3 representative reactions. Benchmark duration distributions, intended vs unintended switches, anchor/scale drift, loop continuity, clipping and transparency halos. No fake intermediate generated art. If required assets cannot legally be used or are absent, log blockers and work on synthetic fixtures only.
4. Compare three arms on identical event trace: A legacy, B existing Stage4 debug backend, C imported authoring/timing methods applied to current render path. Freeze input events, image resolution, device and battery/thermal state. If no device, mark device metrics untested instead of extrapolating.

## Phase 2: experimental runtime
- Retain all 53 unique IDs and fallback behavior; confirm ID resolution in a test, including duplicated sad mapping.
- Decouple emotion dwell (target 2–4 s, urgent evidence-backed reactions may interrupt) from animation frames, blinks, gaze, mouth and breathing. Do not introduce new autonomous events or delay lip sync.
- Preserve existing cross-fade where appropriate; test ghosting and do not blindly blend dissimilar full-body poses. Per-frame durations must support anticipation, hold, impact, follow-through; use existing springs/easing rather than adding arbitrary random face swaps. Preserve true animation arcs; do not suppress deliberate action motion.
- Profile 30 fps visible active/idle mode where budget permits, vsync-aligned experimental scheduling; respect existing low-power/thermal/screen-off lifecycle. Retain a smooth last-good frame if assets decode late, use async bounded prefetch, no UI-thread decoding.
- Existing pack/renderer paths remain intact when experimental debug flag OFF; release must reject experimental flag. No cognition, LLM API, privacy/consent, storage, release-signing or default setting changes. No new unrestricted capture. Any optional recording test must use safe synthetic screen data in debug build only; protection remains on by default.
- Do not adopt Live2D runtime or change default rendering architecture in this task; if comparison warrants it, document separate proposal.

## Acceptance and evidence
- Same known input event trace, timestamped actual frame intervals (P50/P95/P99), intentional/unintentional expression switches, transition count, cache hits/misses and decode latency, anchor drift in source and display pixels, scaling, memory and CPU/GPU.
- Idle 10 s: no unintended emotion replacement, visibly natural blink and breath. Three triggered emotions: smooth transitions and no unintentional anchor jumps. Fixed anchors must be measured in both source and display coordinates (target <=1 display pixel where applicable, distinguish intended motion). No double contours/edge artifacts.
- Device 30 min (Motorola edge 40 or explicitly identified substitute): PSS/RSS, battery delta/energy where measurable, thermal status, frame timing. Report exact device/build, sample counts, method and whether metrics are real device vs emulator vs deterministic synthetic.
- Run existing regression tests and compare debug OFF to untouched legacy with deterministic event replay. All 53 IDs resolve, no changes to cognition/privacy/usage budget.
- Save raw logs, previews, manifests, patch, source attribution, test commands/status, hashes and a final REPORT.md. Use PROGRESS.md with DONE/IN_PROGRESS/BLOCKED labels. Never claim improvement without actual comparison.
- Stop and report with exact asset IDs and drift if anchor correction cannot be safely estimated. Stop before external image generation if permission or budget is unavailable. No paid API calls and no new GPU allocation without explicit user approval.
- Request decision before main merge, public APK/release, default-on or new asset licensing.

## Immediate next action for Neon
Fetch this branch in a separate worktree, read this document and baseline_manifest.json, verify pinned upstreams and source, execute Phase 1 and only then Phase 2 with actual evidence. Keep the existing GPU study separate. No Windows EXE is needed for Engawa.

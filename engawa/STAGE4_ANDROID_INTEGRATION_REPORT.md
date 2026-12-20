# Stage 4 + Character Animation Engine V2 Android Integration Report

Branch `feature/portable-character-animation` (worktree `portable-character-animation`, base `a30a2b8`
`fix/phase14-privacy-persistence`).

References (read-only, selective import — no research directory wholesale merge):

- Stage 4 Visual Consistency Method G: `4b6988a2e7729c2baf5d30d47ee335bb7a397134`
  (`research/character-visual-consistency-stage4/IMPROVED_RENDERER/engine_stage4.js`,
  `ANDROID_INTEGRATION_HANDOFF.md`, `PHASE15_ANIMATION_ADOPTION.md`, `PERFORMANCE_REPORT.md`,
  `FAILURE_CASES.json`, `android_bench/Stage4AndroidPerfBench.java`).
- Character Animation Engine V2: `90c312c0817293c8639f3531fbe79bbc617097be`
  (`character-animation-engine/` Java sources + 41 tests, `FINAL_ANIMATION_REPORT.md`, `ANIMATION_ARCHITECTURE.md`).
- Phase 14 integration reference: `9b9745e96f0a9539ba8987e569b0092eb11f888f`
  (`integration/phase14-unified-companion`, head used to verify no Phase 15 successor branch).

## 1. What was integrated

### 1.1 Imported V2 runtime (selective, Java only)

- `dev/engawa/anim/Action53Bridge.java` — 53 canonical legacy action IDs / 54 definitions (`sad_extra` alias).
- `dev/engawa/anim/CharacterRigState.java` — full V2 state/springs/emotion/action/routine/emergency/lip-sync engine
  (V2 14 tests), extended with Stage 4 features (below).
- `dev/engawa/anim/EmotionDynamics.java`, `HumorRoutines.java`, `MotionHash.java`,
  `EngawaCharacterRenderer.java`, `CanvasAdapter.java`, `dev/muse/plus/CharacterAnimationPhase14Adapter.java`.
- V2 tests imported: `CharacterRigStateTest` (14), `EmotionDynamicsTest` (6), `EngawaCharacterRendererTest` (5),
  `HumorRoutinesTest` (6), `CharacterAnimationPhase14AdapterTest` (10) = **41 tests**, all passing unchanged
  (except the adapter test gained default-off flag assertions).
- Legacy `EngawaCharacterRenderer` stays as rollback behavior and keeps its V2 expectations
  (`EngawaCharacterRendererTest` passes). The new Stage 4 path is a separate pack-driven renderer, so V2 renderer
  semantics are not broken.

### 1.2 Stage 4 Method G implemented in Java (pack-driven)

| Stage 4 measure | Java implementation | Verification |
| --- | --- | --- |
| Grounded torso mesh, foot anchor locked | `Stage4CharacterRenderer.drawTorsoMesh` from `rig.torsoMesh`/`rig.footAnchor`; `vSmooth` terms vanish at bottom row; exact 0 drift telemetry | max foot drift **0.000000 px** (≤1 px) across all 53 actions, extreme poses, long runs |
| Mesh inversion protection | `triArea2 <= 0` counted and skipped; cell only drawn when both triangles positive | **0 inversions** across all render tests, 53 actions, 30 min / 2 h virtual runs; area ratio 0.892..1.115 (Itako), 0.965..1.072 (Aurora) |
| Independent head/neck separation | head drawn clipped above `neckPivot.y + 0.012·h`, rotated around pack neck pivot | render tests + foot lock |
| Optional ear meshes | 2×2 cell per pack ear; clamp angle -18..16°, perk 0.92..1.08; no ears → 0 ear meshes | Itako 2 ears / Aurora 0 ears |
| Constrained acceleration/jerk springs | `ConstrainedSpring` + `CharacterRigState.setStage4Mode(true)` (max acc 260 / jerk 3800 defaults; per-channel limits); `applyPackSpringConfig` applies pack `springs` | 53×53 transitions: **0/2,809 high-jerk**; springs tests |
| Single bangs pass | `drawBangsOnce` clipped once to `face.bangsRegion` | `bangsPasses == 1` on every render; Legacy V2 had triple-draw ghosting |
| Original-art shadow/face quality | base art + clipped overlays; no flat skin `fillOval` repaint; pack iris-texture source, wing lash, lid shadow strokes, pack colors | render test asserts no `#FEE9DE` flat skin fill; ink/brow colors come from pack |
| Soft emotion clamp | `softClampPower(p) = 1 + 0.18·tanh((p-1)·2.2)` for p>1; raw `emotionPower` preserved for V2 | `emotionPower=1.5` → effective ≈1.144 (≤1.181), aperture ≤1.42 |
| Alpha defringe | `AlphaDefringe.defringeInPlace`: a 8..215 & rgb>215 blended toward (68,44,58) by `(215-a)/215·0.72`, alpha reduced; Android canvas applies to default texture | `AlphaDefringe` unit test (halo darkened, opaque/dark untouched) |
| Non-verbal humor | existing 10 humor routines + Stage 4 pack-colored accent (`drawHumorAccent`) for active routines | `HumorRoutinesTest` (6) + Stage 4 accent test (4 routines, 0 inversions, no accent at idle) |
| Loop continuity | `CharacterRigState.wrapLoopContinuously()` preserves spring position/velocity while resetting time/transients | loop continuity test (spring pos/vel preserved exactly, no post-wrap discontinuity) |
| Lip-sync protection | `mouthOpenEffective = max(rawH, speech·9.5)`; rendering uses `max(gap, speech·9.5)`; emergency cannot close mouth while speaking | **2,862 speech samples across 53 actions, 0 losses**; rendered mouth open while speaking, closes after idle |
| Optional full bitmap mesh boundary | `Stage4CharacterRenderer.drawUniformBitmapMesh` → `CanvasAdapter.drawBitmapMesh` → `Canvas.drawBitmapMesh` | adapter boundary test; mesh path currently uses per-triangle draws |
| Legacy rollback | Stage 4 behind debug-only `characterAnimationStage4` + `characterAnimationPortablePack`; release fails closed to LEGACY; `WebpMascot` legacy path untouched when controller null | `CharacterAnimationFlags` default-off/release tests; full 645-test privacy base still passes |

### 1.3 Pack portability (data-driven, no character-specific Java)

All geometry/colors/expression/motion/fallback data comes from `rig.json`/`expressions.json`/`motions.json`/
`manifest.json`. `itako` and `aurora_pixel` render through the same classes; Java only defaults to pack id
`"itako"` when a debug pref is absent, and tries `itako` if a requested id fails validation. Details:
`CHARACTER_RIG_ARCHITECTURE.md`, `CHARACTER_PACK_SPEC.md`, `ASSET_REPLACEMENT_TEST_REPORT.md`.

## 2. Measured results (JVM, deterministic)

### 2.1 Transition jerk / amplitude (`Stage4TransitionMetricsTest`)

Metric: 60 FPS pose vector of 19 channels (13 style springs + body sway/bob/tilt/turn/nod + ear×10); max third
finite-difference magnitude over the 30 frames after switching actions; "high jerk" defined as > 45,000 units/s³ for
this JVM vector.

```
stage4 53x53: pairs=2809 highJerk=0 medianJerk=4524.1 p95Jerk=8490.3 maxJerk=11626.6 meanAmp=5.132
legacy subset: pairs=144 highJerk=0 maxJerk=10357.3 meanAmp=4.588 | stage4 subset maxJerk=9387.2
```

- **High-jerk transitions: 0 / 2,809** (all 53×53 pairs).
- Mean pose amplitude 5.132 (dual-amplitude check: motion amplitude is preserved, not shrunk away).
- Unconstrained legacy reference on a 12×12 subset has higher peak jerk (10,357.3) than the constrained port on the
  same subset (9,387.2) while preserving comparable amplitude (4.588 vs stage4 subset).

### 2.2 Lip-sync (`Stage4CharacterRendererTest.lipSyncProtectedAcrossAll53ActionsWithZeroLosses`)

```
lipsync: samples=2862 losses=0 renderedSpeechFrames=53
```

Speech/emergency transitions across all 53 actions produced 0 lip-sync losses; every sampled speech action rendered
with an open mouth oval; after resetting emotion to idle and talk to 0 the mouth closes.

### 2.3 Renderer structural checks

- Itako pack: 32 torso triangles + 16 ear triangles = 48 textured triangles per frame, 2 ear meshes, 1 bangs pass,
  no flat skin fill, pack ink `#300E20` used, save/restore balanced, all coordinates finite.
- Aurora test pack: 32 torso triangles + 0 ear meshes, 1 bangs pass, round mouth drawn, pack ink `#1C2030` used and
  Itako ink absent, bubble anchors `(0.5, 0.085)`, save/restore balanced.
- `full_webp` mode: 0 mesh triangles, base drawn at pack foot anchor.
- Extreme actions/emotions (`win`, `dance_excited`, `head_shake`, `surprise`, `lose`, max tilt/sway/bob): 0
  inversions and foot drift 0 on every simulated frame.
- 30 min and 2 h virtual runs: see `PERFORMANCE_REPORT.md` (0 inversions, 0 drift, finite ops, save/restore balance 0,
  heap steady ~6.3 MB after GC under allocation-free counting adapter).

### 2.4 Test counts

- V2 equivalent tests: **41** (unchanged expectations, all pass).
- New pack/Stage 4 tests: **26** (`CharacterPackLoaderTest` 7, `ConstrainedSpringTest` 5,
  `Stage4CharacterRendererTest` 10, `Stage4TransitionMetricsTest` 1, `Stage4PerformanceSimulationTest` 3) →
  **67 tests** in the animation engine (`dev.engawa.anim.*` + `CharacterAnimationPhase14AdapterTest`).
- Full suite: **133 suites / 712 tests / 0 failures / 0 errors / 0 skipped** = 645 preserved privacy-fix base tests
  + 41 V2 tests + 26 new tests (exact final Gradle result recorded in `FINAL_REPORT.md`).

## 3. Android build, lint and verification levels

Filled from the final Gradle run (details in `FINAL_REPORT.md`):

| Check | Result |
| --- | --- |
| `gradlew.bat --offline testDebugUnitTest` | **133 suites / 712 tests / 0 failures / 0 errors / 0 skipped** (645 preserved privacy-fix base + 41 V2 + 26 new) |
| `gradlew.bat --offline lintDebug` | **0 errors / 41 warnings** |
| `gradlew.bat --offline assembleDebug` | `BUILD SUCCESSFUL` (combined run 4m 52s); APK **114,868,657 bytes**, SHA-256 `06f91bd9b4722d3e7ee6dcd7bbbe8fbe11af73535bf5045e8053573b45182764` |
| Android emulator instrumentation / visual smoke | **Not run** — no exclusive emulator session was taken; shared `emulator-5556` was not touched |
| Physical device | **Not run** — no real device attached/owned by this session |
| Paid API calls / GPU | 0 / none |

## 4. Scope and constraint compliance

- `main`, existing research branches/tags, other worktrees and in-progress UX/veranda branches were not modified.
- No force push; no new Gradle dependencies; no new permissions/services; no new user settings; no paid API calls;
  no GPU use.
- Existing artwork untouched; Itako pack uses byte-copies of `engawa/webp512`; Aurora pack is original synthetic
  Pillow art; no unauthorized third-party assets.
- Cognition/memory/personality/emotion-action selection contracts remain A/B/C/D/E separated as described in
  `CHARACTER_RIG_ARCHITECTURE.md`.
- New rendering path defaults OFF and is release-fail-closed.

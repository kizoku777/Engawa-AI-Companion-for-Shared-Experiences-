# Character Rig Architecture

Branch: `feature/portable-character-animation` (worktree `portable-character-animation`, base `a30a2b8`).
Scope: integrate Character Animation Engine V2 rendering pieces and Visual Consistency Stage 4 Method G into the
Android product **without** changing cognition, memory, personality or the default legacy rendering path.

## 1. Layer separation (A–E)

| Layer | Responsibility | Owns | Does **not** know about |
| --- | --- | --- | --- |
| **A. Personality / memory / cognition** | Persona, narrative/memory, Store rows, conversation, privacy gates, observation, life engine | existing `Store`, prompt builders, `MuseOverlay` service logic | character geometry, textures, mesh, renderer classes; pack swaps never call this layer |
| **B. Emotion / action selection** | Emotion dynamics (`EmotionDynamics`), humor routine selection (`HumorRoutines`), semantic action vocabulary (`Action53Bridge`) | emotion tokens, action IDs, selection timings | character files, texture paths, coordinates; actions are semantic IDs resolved by the pack |
| **C. Animation state / time** | Spring/body/head/eye/mouth/hair/ear state, actions, routines, emergency layer, lip-sync, constrained springs, loop continuity | `CharacterRigState`, `ConstrainedSpring` | which image or anchor a character uses; all geometry is requested from the renderer/report layer |
| **D. Character-specific materials / rigs** | Pack data: anchors, torso mesh grid, optional ears, face anchors/colors/regions, expressions, motion mappings, fallbacks, license, hashes | `app/src/main/assets/characters/<packId>/` JSON + PNG/WebP; `CharacterPack` model; `CharacterPackLoader`; `CharacterPackRegistry` | cognition/memory; renderer APIs; only declares data |
| **E. Android drawing** | Pure-Java Stage 4 renderer over a small `CanvasAdapter`, Android Canvas adapter, asset loading glue, debug flags, minimal `WebpMascot` / `MuseOverlay` hooks | `Stage4CharacterRenderer`, `CanvasAdapter`, `AndroidCharacterCanvas`, `AlphaDefringe`, `PortableCharacterController`, `CharacterAnimationFlags` | Store/cognition schema; no new preferences UI; release builds fail closed |

Rules kept:

- A and B are untouched except for the V2 selective import (`EmotionDynamics`, `HumorRoutines`, `Action53Bridge`,
  action-53 motion tables). No file in Store/memory/cognition was modified for the pack feature.
- C keeps the 53 action IDs and legacy fields. New fields (`stage4Mode`, `softClampPower`, `activeRoutineId`,
  `wrapLoopContinuously`, `effectiveEmotionPower`) default to legacy behavior (`stage4Mode = false`).
- D is data. Java contains no Itako-specific coordinates, colors, texture ids or mouth style; the only Itako
  references in product glue are the default pack id `"itako"` and fallback to it when an invalid pack is requested.
- E hooks are minimal and default-off. When flags are off, or pack load fails and no pack is active, `WebpMascot`
  executes the exact legacy path.

## 2. Data flow

```
MuseOverlay / life engine / speech gate            (A/B, unchanged)
        │ expression, stage, speaking, mouth, amplitude, semantic action ids
        ▼
WebpMascot (legacy Drawable) ──(debug flags only: Stage4 + portable + master V2)──► PortableCharacterController
        │                                                         │
        │ legacy path unchanged when controller null              ├─ CharacterPackRegistry (last-good, error code)
        ▼                                                         ├─ CharacterPackLoader ── CharacterPackSource (assets)
Legacy EngawaCharacterRenderer / MascotTrack                   ├─ CharacterRigState (Stage 4 springs, stage4Mode=true)
                                                                 ├─ Stage4CharacterRenderer(pack) ── CanvasAdapter
                                                                 └─ AndroidCharacterCanvas ── Canvas.drawBitmap/clipPath/Matrix/drawBitmapMesh
```

`PortableCharacterController.create(assets, store)` returns `null` unless
`Debug + V2 master + Stage4 + portable flags` are all true. Requested pack id comes from debug pref
`characterPackId` (default `itako`); on failure it tries `itako`, and if that fails returns `null` → legacy.

`update(expression, stage, speaking, mouth, amplitude, nowMs)` normalizes the expression token against the pack's
styles (unknown → pack `fallback`/`default`), maps it to a semantic style for `CharacterRigState`, sets speech/talk
level and steps the rig. `onAction(actionId, variation, nowMs)` resolves through the pack motion table
(`PortableActionResolver.apply`). `draw(canvas, bounds, nowMs)` steps and renders with the pack renderer inside
`canvas.save()/restoreToCount()`; runtime exceptions fail closed for the frame and increment `renderFailures()`.

## 3. Shared rig and Stage 4 physics/time

`CharacterRigState` (JDK-only, JVM-testable) holds:

- 13 style spring channels: aperture, lid angle, brow angle, brow lift, pupil scale, gaze x/y, mouth curve,
  mouth half-width, mouth gap, flush, tear, asymmetry.
- Body/head/hair springs: sway, bob, tilt, turn, nod, ear mood, hair sway/bounce, ribbon sway/bounce, stage x/y/scale.
- Layer composition: emotion baseline + Phase C dynamics posture + routine/humor + action envelope + emergency.
- **Stage 4 mode (`setStage4Mode(true)`)**: switches springs to `ConstrainedSpring` acceleration/jerk limiting
  (default per-channel stiffness 50/40/60, max acceleration 260, max jerk 3800; body/head springs configured at
  pack-independent Stage 4 bounds), tightens style channel clamps (aperture 0..1.42, brow lift -9.5..8.0, mouth gap
  0..16.5), applies `softClampPower(p) = 1 + 0.18*tanh((p-1)*2.2)` for p>1, and enforces lip-sync protection
  (`mouthOpenEffective = max(rawH, speech*9.5)`, `lipsyncProtected = speaking && speech > 0.02`).
- **Loop continuity (`wrapLoopContinuously()`)**: wraps `time` to 0, clears transients/dynamics/emergency/afterglow
  while preserving spring positions and velocities so loop boundaries do not jump.

`ConstrainedSpring` adds optional acceleration clamp, jerk clamp (`acceleration` slewed by `maxJerk*dt`), and
velocity clamp; unconstrained mode is bit-equivalent to the legacy `CharacterRigState.Spring` integration.

## 4. Stage 4 Method G renderer (`Stage4CharacterRenderer`)

Pure Java, draws only through `CanvasAdapter` (`save`, `restore`, `translate`, `rotate`, `scale`,
`drawBitmapRegion`, `fillOval`, `strokeQuad`, `clipRect`, `drawTexturedTriangle`, `drawBitmapMesh`). All values come
from `CharacterPack`:

1. **Canvas setup**: fits `baseResolution` into the target bounds (aspect preserved); optional stage transform.
2. **Grounded torso mesh**: uses pack `torsoMesh.columns × rows`, `xs[]`, `ys[]`, `footAnchor`.
   `v = (y_last - y) / (y_last - y_0)`, `vSmooth = v²(3-2v)`; chest breath term `sin(πv)·0.012·breath`; tilt applies
   `rot = tilt·vSmooth·0.35`; sway/bob apply `vSmooth·0.65`/`vSmooth·0.55`. On the bottom row `v=0`, all motion terms
   vanish, so foot-row vertices stay at rest. `maxFootDriftPx` telemetry is the max rest displacement of foot-row
   vertices (measured **before** any clamp; expected 0). Cells are split into two triangles; `triArea2 <= 0` counts
   an inversion and skips that cell's triangles. Vertices are not collapsed to a single anchor point.
3. **Optional ear meshes**: for each pack ear (0 for `aurora_pixel`), a 2×2 cell (3×3 vertex) mesh over the ear's
   normalized bounds/pivot; progressive bend angle `clamp(±earMood·9.5 + twitch, -18°, 16°)`, perk scale clamped
   0.92..1.08. Skipped entirely when the pack has no ears.
4. **Head region**: clipped above `neckPivot.y + 0.012·height` and drawn around the pack neck pivot with
   `headTilt = tilt·0.72 + turn·0.14`; draw order follows pack `drawOrder`.
5. **Single bangs pass**: if `face.bangsRegion` exists, exactly one clipped redraw of that region with hair sway
   offset (clamped ±2/±1.5 px). `bangsPasses` is 1 (V2 triple-draw ghosting is gone).
6. **Art-preserving face overlay**: no flat skin repaint; eyes use pack positions/iris texture source, blink/aperture,
   gaze offsets, wing lash and lid/lower-lash strokes; brows use pack positions/colors and optional brow clip region;
   mouth supports pack `mouthStyle` (`curved`/`round`) with `max(gap, speech*9.5)`, lip-sync protection and
   `smirk` skew for smug; pack ink/brow/sclera/mouth colors are used. Face parallax clamped by pack
   `faceShiftBounds`.
7. **Non-verbal humor accent**: when a humor routine is active (`rig.currentRoutineId()` + `humorPhase`), draws a
   pack-colored accent (sparkle, sweat drop, or curved marks) in pack coordinate space; no new artwork required.
8. **Telemetry** (`Telemetry`): `trianglesChecked`, `inversions`, `triangleDrawCalls`, `meshCells`, `earMeshes`,
   `bangsPasses`, `baseDraws`, `featurePasses`, `mouthDraws`, `humorAccents`, `minAreaRatio`, `maxAreaRatio`,
   `footAnchorX/Y`, `maxFootDriftPx`, `packId`, `stage4Mode`, `expression`. The perf test observed area ratios
   0.892..1.115 for Itako and 0.965..1.072 for Aurora across long runs.
9. **`full_webp` mode**: skips mesh/ear triangles and anchors the whole bitmap at the pack foot anchor with bounded
   sway/bob/tilt/breath; used as a data-only fallback mode.
10. **Uniform bitmap mesh boundary**: `drawUniformBitmapMesh(...)` validates vertex array bounds and delegates to
    `CanvasAdapter.drawBitmapMesh` (mapped on Android to `Canvas.drawBitmapMesh`) as the optional next-step whole
    bitmap candidate; the current mesh path uses per-triangle clipped affine draws.

`AndroidCharacterCanvas` decodes pack textures lazily from `characters/<packId>/<path>` into an `LruCache`
(16 MB budget), applies `AlphaDefringe.defringeInPlace` to the default expression texture when
`preserveOriginalFace` is true (near-white semi-transparent pixels `a 8..215, rgb>215` blend toward `(68,44,58)` by
`(215-a)/215 * 0.72`, alpha reduced slightly), and implements textured triangles with
`clipPath(triangle) + Matrix.setPolyToPoly(src, dst, 3) + drawBitmap`, with 0.35 px outward clip bleed to hide
seams.

## 5. Pack loading, swapping and last-good behavior

- `CharacterPackLoader` parses and validates the four JSON files and all hashed files (see `CHARACTER_PACK_SPEC.md`).
- `CharacterPackRegistry` wraps a source scoped to `characters/<packId>/`. `load(id)` updates `current` and
  `lastGood` only on success; failures keep last-good and record `lastError` / `lastErrorPackId`. `clear()` exists
  for tests.
- `PortableCharacterController.switchPack(id)` swaps `pack`, `renderer`, `canvasAdapter`, resets rig state, and on
  failure returns false without replacing a working renderer. `selectedPackId`/`packId()`/`lastError()` expose
  diagnostics for debug tests.
- No cognitive/memory state is referenced: `CharacterPackLoaderTest.registryKeepsLastGoodPackOnFailureAndPackSwapLeavesCognitiveStateUntouched`
  verifies a simulated cognitive map is unchanged across Itako → broken → last-good → Aurora → missing swaps.

## 6. File map (new / changed for this feature)

Java main (`engawa/app/src/main/java/`):

- `dev/engawa/anim/Action53Bridge.java` (V2 imported): 53 canonical legacy IDs / 54 definitions.
- `dev/engawa/anim/CharacterRigState.java`: V2 import + Stage 4 spring/mode/clamp/lip-sync/loop additions.
- `dev/engawa/anim/ConstrainedSpring.java`, `AlphaDefringe.java`: Stage 4 helpers.
- `dev/engawa/anim/CharacterPack.java`, `CharacterPackException.java`, `CharacterPackSource.java`,
  `CharacterPackLoader.java`, `CharacterPackRegistry.java`, `PortableActionResolver.java`: pack pipeline.
- `dev/engawa/anim/CanvasAdapter.java`: V2 contract + default `clipRect`/`drawTexturedTriangle`/`drawBitmapMesh`.
- `dev/engawa/anim/Stage4CharacterRenderer.java`: pack-driven Method G renderer.
- `dev/engawa/anim/AndroidCharacterCanvas.java`: Android Canvas implementation.
- `dev/engawa/anim/EngawaCharacterRenderer.java`, `EmotionDynamics.java`, `HumorRoutines.java`, `MotionHash.java`:
  V2 legacy/reference renderer and shared dynamics imported for rollback and tests.
- `dev/muse/plus/CharacterAnimationFlags.java`: V2 flags + default-off `characterAnimationStage4`,
  `characterAnimationPortablePack`, `characterPackId`, pure `resolveStage4`/`resolvePortable` resolvers.
- `dev/muse/plus/PortableCharacterController.java`: debug-only glue + `AssetPackSource`.
- `dev/muse/plus/WebpMascot.java`, `MuseOverlay.java`: minimal attach/update/draw hook points; legacy path unchanged
  when `portable == null`.
- `dev/muse/plus/CharacterAnimationPhase14Adapter.java` (V2 imported adapter).

Assets: `app/src/main/assets/characters/itako/**`, `app/src/main/assets/characters/aurora_pixel/**`.

Tests (`app/src/test/java/`): V2 41 tests (`CharacterRigStateTest` 14, `EmotionDynamicsTest` 6,
`EngawaCharacterRendererTest` 5, `HumorRoutinesTest` 6, `CharacterAnimationPhase14AdapterTest` 10) plus new
`CharacterPackLoaderTest` (7), `ConstrainedSpringTest` (5), `Stage4CharacterRendererTest` (10),
`Stage4TransitionMetricsTest` (1), `Stage4PerformanceSimulationTest` (3) — 67 animation-engine tests in total
(see `FINAL_REPORT.md` for full-suite totals).

Tools: `tools/character_pack/{build_packs.py, validate_pack.py, rehash_pack.py, generate_compat_matrix.py,
editor.html, comparison_demo.html, README.md}`.

## 7. Security, privacy and release posture

- No new permissions, services, settings screens, database tables/keys, or network calls.
- Packs are data only; no code execution; paths validated; sizes bounded; assets loaded only from bundled
  `characters/` or bounded dev sources.
- Debug flags default off; release builds resolve to LEGACY via `BuildConfig.DEBUG` guard. The default app renderer
  remains `WebpMascot` legacy track until a developer explicitly turns the debug preferences on.
- Existing artwork (`engawa/webp512`, `app/src/main/assets/engawa`) is untouched; pack textures are copies
  (Itako) or original project-generated test art (Aurora).

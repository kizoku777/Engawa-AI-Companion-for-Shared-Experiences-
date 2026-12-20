# Animation Android Integration Report (Phase 1 — Stage 4 + Engine V2)

## 1. Upstream Research Ported (Zero Re-Implementation)

This branch integrates proven research artifacts from:
- **`feature/character-animation-engine-v2` @ `90c312c`**: `CharacterRigState`, `EmotionDynamics`, `HumorRoutines`, `MotionHash`, `Action53Bridge`, `CanvasAdapter`, `CharacterAnimationFlags`, `CharacterAnimationPhase14Adapter` (41 JVM tests preserved).
- **`research/character-visual-consistency-stage4` @ `4b6988a`**: Stage 4 visual consistency fixes (`S4-FIX-01..07`) and residual investigation (`S4-RES-01` back-hair horizontal split seam at `y = 280`).

## 2. Android Canvas Port Architecture

| Component | Path | Responsibility |
|---|---|---|
| `ConstrainedSpring` | `dev/engawa/anim/ConstrainedSpring.java` | Critically damped spring with acceleration cap (`1,800 u/s²`), jerk cap (`38,000 u/s³ < 45,000` Stage 4 gate), and `softClampPower` (`tanh` compression above `1.0`, matching `S4-FIX-06`) |
| `MeshDeformer` | `dev/engawa/anim/MeshDeformer.java` | Grounded 4×4 torso mesh locked at normalized `footAnchor` (`0.0 px` foot drift), articulated 2×2 left/right ear meshes, behind-torso 3×3 back-hair mesh, and triangle-inversion validator (`hasInvertedTriangle`) |
| `CharacterRigState` | `dev/engawa/anim/CharacterRigState.java` | 8 independent animation channels (breath, blink, lip-sync protection, gaze leading head, brow, ear/ornament, hair/ribbon secondary spring, body/head/stage) + composite action/routine/emergency layers |
| `AndroidCanvasAdapter` | `dev/muse/plus/AndroidCanvasAdapter.java` | Hardware/software `android.graphics.Canvas` bridge implementing `Canvas.drawBitmapMesh`, non-destructive offscreen part slicing, zero per-frame allocations, and explicit `release()` bitmap cleanup |
| `PortableCharacterHost` | `dev/muse/plus/PortableCharacterHost.java` | `Drawable` host binding `CharacterRenderer`, `EmbodiedBody` action inputs, lip-sync audio levels, `NonverbalHumorContract` beat sequencing, `RuntimeBudget` throttling, and instant legacy rollback |

## 3. Investigation & Fix of Known Stage 4 Issue (`S4-RES-01`: Back-Hair Horizontal Seam)

- **Root Cause (Stage 4 `VISUAL_DEFECTS.json` / `FAILURE_CASES.json`)**: Hard horizontal slicing of `back_hair` at a fixed pixel line (`y = 280` on 512×512) created a visible step/seam on the left side behind the neck whenever torso sway or head tilt exceeded ~3°.
- **Android Fix Implemented**:
  1. **Normalized neck-line anchor**: Instead of hardcoding `y = 280`, slicing uses normalized `CharacterRig.neckPivot.y` and `parts["back_hair"]` bounds.
  2. **Feathered vertical alpha transition mask**: In `AndroidCanvasAdapter.slicePart`, the `back_hair` slice applies a smooth 28 px vertical feather band across the upper neck junction (`srcTop .. srcTop + 28px`) so the secondary behind-torso mesh blends seamlessly into the torso/head contour without any hard cut line.
  3. **Behind-torso 3×3 mesh deformation**: `MeshDeformer.buildBackHairMesh` locks the top row (`r = 0`) to the head/neck follow-through while allowing progressive trailing sway (`hairSway`, `hairBounce`) toward the hair tips (`r = 3`).
- **Verification**: Visually inspected on real Android 15 render `SCENARIO_SCREENSHOTS/sc07_humor_stage4_mesh_itako.png` — no horizontal cut or gap is visible at the neck/back-hair boundary; `MeshDeformer.hasInvertedTriangle` returns `false` across all tested tilt/sway angles (`-14° .. +14°`).
- **Recommendation for Future Packs**: For new characters authored from scratch, supplying a dedicated transparent `layers/back_hair.png` eliminates slicing completely (supported natively by `AndroidCanvasAdapter` and `CHARACTER_PACK_SCHEMA.json`).

## 4. Compatibility, Rollback, and Feature-Flag Safety

- **Default OFF**: `CharacterAnimationFlags.mode(store)` returns `Mode.LEGACY` unless **both** `BuildConfig.DEBUG == true` **and** the developer toggle `dev_anim_v2` is enabled in `MainActivity.developerSettings()`.
- **Instant Rollback**: Calling `Veranda.rollbackToLegacyArt()` immediately releases `PortableCharacterHost` bitmaps, stops spring stepping, and restores the original `WebpMascot` view with zero restart required. Verified live in Scenario 10 (`sc10_stop_interrupt_resume.png`).
- **All 53 Legacy Action IDs**: Every action ID in `Action53Bridge.LEGACY_53_IDS` (53 IDs + `sad_extra` alias) executes with peak jerk `< 45,000` (`PortableCharacterAndStage4Test.constrainedSpringLimitsPeakJerkBelow45000Across53Actions`).
- **EmbodiedBody Connection**: `PortableCharacterHost.applyEmbodiedAction(String actionId, double intensity, long nowMs)` strips `base/` and `extra/` prefixes transparently and resolves through `AnimationResolver`.

## 5. Measured Performance (Strictly Separated by Environment)

| Metric | Host JVM Benchmark (10,000 frames) | Android 15 Emulator (`Canvas.drawBitmapMesh`, SwiftShader) | Physical Motorola edge 40 |
|---|---|---|---|
| Frame compute / draw (normal) | **8.03 µs/frame** | **6.486 ms mean** (p95 **7.544 ms**) | **Not measured** |
| Frame compute (low-power) | **4.42 µs/frame** | Reduced cadence + 55% motion amplitude (verified in unit & host tests) | **Not measured** |
| Peak Spring Jerk (53 actions) | **< 45,000 u/s³** (0 violations) | Same deterministic physics kernel | Same deterministic physics kernel |
| Foot Anchor Drift | **0.00 px** (bottom mesh row pinned) | **0.00 px** | Same deterministic geometry |
| Inverted Mesh Triangles | **0** across `-14°..+14°` tilt & `-18°..+18°` ears | **0** | Same deterministic geometry |
| Offscreen Part Bitmap Footprint (Itako) | N/A (headless recording canvas) | **16,573 KB** (~16.2 MB; freed on `release()`) | **Not measured** |

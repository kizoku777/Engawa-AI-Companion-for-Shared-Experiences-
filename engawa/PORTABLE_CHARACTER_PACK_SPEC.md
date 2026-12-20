# Portable Character Pack Specification (Phase 2)

## 1. Design Goal: Zero Hardcoded Character Geometry

No Tohoku Itako–specific pixel coordinates, proportions, fox-ear positions, or hairstyle assumptions exist inside the animation engine (`dev.engawa.anim.*`, `dev.engawa.character.*`, `AndroidCanvasAdapter`, `PortableCharacterHost`). All character geometry, optional parts, motion limits, and renderer bindings are declared in a versioned `manifest.json` validated against [`CHARACTER_PACK_SCHEMA.json`](CHARACTER_PACK_SCHEMA.json).

Separating rendering from cognition ensures that adding or swapping a character **never requires modifying `MuseOverlay`, `CompanionPolicy`, `Store`, `NarrativeMemory`, `PrivacySanitizer`, or `Ai`**.

## 2. Core Abstractions

### 2.1 `PortableCharacterPack` (`dev.engawa.character.PortableCharacterPack`)
- **Versioned Manifest**: `schemaVersion` `"2.0"` (backward-compatible with `"1.0"`).
- **Identity & Licensing**: `packId`, `displayName`, `version`, `author`, `license`, `licenseUrl`, `commercialAllowed`, `attribution`.
- **Asset Maps**:
  - `expressions`: semantic expression ID → relative image path (must include `"idle"`).
  - `layers`: optional separated layer PNG/WebP paths (`body`, `head`, `eyes`, `blink`, `hair`, `back_hair`, `ears`, `talk_small`, `talk_large`, custom props).
  - `actionClips`: optional semantic action ID → WebP/PNG clip overrides.
- **Renderer Selection**: `RendererType` enum:
  - `WEBP_FRAMES` — existing WebP animation playback + subtle grounded sway.
  - `LAYERED_PNG` — multi-layer PNG/WebP sprite composition with independent gaze, blink, hair, optional ear, and lip-sync layers.
  - `MESH_RIG` — Stage 4 + V2 grounded mesh deformation (`torso`, optional `left_ear`/`right_ear`, optional `back_hair`) + procedural eye/brow/mouth overlays.
  - `CUSTOM` — extensible slot registered via `CharacterRenderer.Factory.register(...)`.

### 2.2 `CharacterRig` (`dev.engawa.character.CharacterRig`)
- **Canvas & Proportions**: `canvasWidth`, `canvasHeight`, `headToBodyRatio` (e.g., `2.2` for chibi Itako 512×512, `3.2` for Hikari 640×800).
- **Normalized Pivots `[0.0 .. 1.0]`**: `footAnchor`, `waistPivot`, `neckPivot`, `headCenter`, `leftEye`, `rightEye`, `mouthCenter`, `leftEarPivot`, `rightEarPivot`, `hairAnchor`.
- **Optional Part Regions (`Map<String, PartRegion>`)**: Normalized bounding boxes `(x, y, w, h)` with optional `zOrder` and `required` flag. Parts omitted by a character (e.g., `left_ear`, `right_ear`, `back_hair` on an ear-free short-haired character) are cleanly skipped by every renderer.
- **Mesh & Motion Limits**: `MeshConfig(torsoCols, torsoRows, earCols, earRows)` and `MotionLimits(maxTiltDeg, maxSwayNorm, maxBobNorm, maxEarDeg, maxHairSwayNorm)`.

### 2.3 `AnimationResolver` (`dev.engawa.character.AnimationResolver`)
Resolves any semantic action ID (53 legacy IDs + 10 Phase 6 humor IDs + unknown future IDs) via a deterministic **6-tier fallback chain**:
1. Explicit `pack.actionClips` exact match.
2. Pack's `expressions` direct semantic match.
3. Canonical action → expression mapping table (covers all 53 legacy IDs & 10 humor IDs).
4. Emotion family fallback (`laugh_big` → `laugh` → `happy`, `cry` → `sad`, `angry` → `surprise`, etc.).
5. Generic safe expression (`"idle"`).
6. Ear-cue redirection: when `!pack.rig.hasEars()`, `redirectEarToBrowHead = true` routes ear expressiveness smoothly into brow lift and gentle head tilt instead of discarding emotional nuance.

### 2.4 `PackValidator` & `SwapManager` (`dev.engawa.character.PackValidator`)
Security and atomic swap enforcement:
- **Path Traversal Prevention**: rejects `..`, leading `/`, `\`, Windows drive prefixes, null bytes.
- **Extension Allowlist**: `.json`, `.png`, `.webp` only (blocks `.dex`, `.so`, `.sh`, `.html`, `.svg`, etc.).
- **Resource Quotas**: max `256` ZIP entries, max `25 MB` uncompressed total, max `256 KB` manifest JSON, max `2048×2048` canvas dimensions.
- **Corrupt / Truncated ZIP Handling**: catches `ZipException` / `IOException` / malformed JSON without crashing.
- **Atomic `SwapManager.trySwapFromZip(...)`**: validates completely in memory before switching; on any error, **preserves the previous active pack untouched**; on success, invokes the old pack's `releaseCallback` to free bitmaps and stop drawing before mounting the new pack.

## 3. Proven Character Swap Proof

| Property | Built-in Tohoku Itako (`builtin_tohoku_itako`) | Swapped Sample Hikari (`hikari_minimal_cc0`) |
|---|---|---|
| License | SSS LLC (Tohoku Itako non-commercial) | **CC0-1.0** (original royalty-free test asset) |
| Canvas Dimensions | `512 × 512` (1:1) | `640 × 800` (4:5 portrait) |
| Head-to-Body Ratio | `1 : 2.2` | `1 : 3.2` |
| Fox Ears (`left_ear` / `right_ear`) | Present (articulated 2×2 meshes) | **Absent** (redirected to brow/head tilt) |
| Back Hair (`back_hair`) | Present (3×3 behind-torso mesh) | **Absent** (skipped cleanly) |
| Expressions Provided | Full Stage 4 expression & 53-action set | Minimal 4 expressions (`idle`, `happy`, `surprise`, `sad`) + `blink` |
| Live Android 15 Swap Result | Default / Restored cleanly (`sc07`, `sc10`) | Rendered & animated cleanly (`sc09_portable_swap_hikari.png`), `14,000 KB` bitmap footprint |

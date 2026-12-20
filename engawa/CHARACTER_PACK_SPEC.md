# Character Pack Specification (schema 1.0)

Status: implemented for the debug-only Stage 4 portable renderer (`feature/portable-character-animation`).
Machine-readable schema: [`CHARACTER_PACK_SCHEMA.json`](CHARACTER_PACK_SCHEMA.json). Loader:
`app/src/main/java/dev/engawa/anim/CharacterPackLoader.java`. Offline mirror:
`tools/character_pack/validate_pack.py`.

A character pack is a directory of **data only** (JSON + PNG/WebP). It never contains executable code, scripts,
DEX/JAR files, HTML or network URLs that the app loads. Swapping a pack replaces *visual materials, rig geometry,
expressions and motion mappings*; it does not touch personality, memory, cognition, dialogue or Store rows.

## 1. Directory layout

```
app/src/main/assets/characters/<packId>/
  manifest.json        required  identity, renderer, license, texture list, supported lists, fallback default, file hashes
  rig.json             required  anchors, torso mesh, optional ears, face anchors/colors/regions, draw order, limits, springs
  expressions.json     required  default/fallback styles, style -> texture id, aliases
  motions.json         required  semantic action id -> motion envelope, default action, fallback overrides
  LICENSE.md           required when manifest.license.file == "LICENSE.md" (must be listed in manifest.files)
  textures/...         PNG or WebP assets referenced by manifest.textures[].path
```

- `<packId>` must match `manifest.characterId` and `^[a-z0-9_]+$`.
- Bundled packs: `itako` (103 textures, 27 styles, 54 motions, 2 articulated ears, 512×512) and `aurora_pixel`
  (4 original 256×384 textures, 4 styles, 10 motions, no ears, round mouth, different anchors/colors; the
  second-pack replacement test fixture). Both have `renderer.primary = "mesh_webp"`.
- Adding a new pack directory does not require Java changes. Selecting a new id at runtime is a debug-only
  preference (section 8).

## 2. Safe loading rules (fail-closed)

`CharacterPackLoader.load(source, expectedId)` validates before exposing a pack. Any failure throws
`CharacterPackException` with a stable code; `CharacterPackRegistry` / `PortableCharacterController` keep the
last-good pack, and if no pack ever loaded the product stays on the legacy renderer (LEGACY).

| Rule | Limit / behavior | Error code |
| --- | --- | --- |
| File count | ≤ 128 files including `manifest.json` | `FILE_COUNT_LIMIT` |
| JSON size | ≤ 256 KiB per `.json` file (manifest and pack JSON) | `SIZE_LIMIT` |
| Texture size | ≤ 4 MiB per file; declared `bytes` ≤ 4 MiB | `SIZE_LIMIT` |
| Total pack size | ≤ 16 MiB declared and actual | `TOTAL_SIZE_LIMIT` |
| Paths | relative only, `[A-Za-z0-9_./-]+`, no leading/trailing `/`, no `\\`, no `//`, no `.`/`..` segments, ≤ 160 chars; `manifest.json` cannot list itself | `UNSAFE_PATH` |
| Source access | only bundled assets under `characters/<packId>/` (`AssetPackSource`) or in-memory/dev directory sources; path is re-checked before reading and reads are bounded | `MISSING_FILE`, `SIZE_LIMIT` |
| Schema | `manifest/rig/expressions/motions.schemaVersion == "1.0"` | `UNSUPPORTED_SCHEMA` |
| Renderer | `renderer.primary` and every `renderer.supported[]` in `{mesh_webp, full_webp}`; primary must be listed | `UNSUPPORTED_RENDERER` |
| Images | PNG or WebP header parse without decoding; width/height in 8..1024; declared `width`/`height` must match header | `INVALID_IMAGE`, `IMAGE_RESOLUTION_LIMIT`, `IMAGE_SIZE_MISMATCH` |
| Hashes | every `manifest.files[path]` entry is read and must match `bytes` and lowercase/uppercase SHA-256 hex | `HASH_MISMATCH`, `MISSING_FILE` |
| Required files | `rig.json`, `expressions.json`, `motions.json` in `manifest.files`; license file listed when declared | `MISSING_FILE`, `MISSING_LICENSE` |
| Textures | unique ids and unique paths, each path in `manifest.files`, non-empty `textures[]` | `DUPLICATE_TEXTURE`, `MISSING_TEXTURE`, `MISSING_TEXTURES` |
| Expressions | 1..64 styles; each texture id declared; `default` and `fallback` defined; aliases ≤ 64, unique keys not colliding with styles, targets defined | `MISSING_EXPRESSIONS`, `MISSING_DEFAULT_EXPRESSION`, `INVALID_EXPRESSION`, `STYLE_LIMIT`, `ALIAS_LIMIT` |
| Motions | 1..200 actions; ids `[a-z0-9_]+`; `mode ∈ {rig, passthrough}`; power 0..2, sway/bob/tilt/turn/nod -50..50, ear -3..3 | `MISSING_MOTIONS`, `MOTION_LIMIT`, `INVALID_MOTION`, `OUT_OF_RANGE` |
| Fallbacks | override lists and `manifest.fallbacks.default` max 8 entries used; every target must exist as a motion id or expression style id (expression-only/idle fallback); default fallback needs at least one motion target; `defaultAction` must exist | `INVALID_FALLBACK`, `INVALID_MOTION` |
| Ears | ≤ 8; `side ∈ {-1, 1}`; texture id declared; bounds within 0..1 and `x1>x0`, `y1>y0`; pivot 0..1 | `EAR_LIMIT`, `INVALID_EAR`, `MISSING_TEXTURE` |
| Rig | base resolution 16..1024; anchors and face points 0..1; mesh columns/rows 1..8, `xs`/`ys` strictly increasing length columns+1/rows+1; colors `#RRGGBB`/`#AARRGGBB`; drawOrder parts in allowed set; `requiredRigFeatures` known, `ears` requires ears, `torsoMesh` requires a mesh | `INVALID_RIG`, `OUT_OF_RANGE`, `INVALID_COLOR`, `UNSUPPORTED_RIG_FEATURE`, `MISSING_RIG_FEATURE` |
| Manifest lists | every `supportedExpressions[]` defined in styles; every `supportedMotions[]` defined in actions | `INVALID_EXPRESSION_LIST`, `INVALID_MOTION_LIST` |
| Code execution | none. Loader only reads bytes, parses JSON, hashes, parses image headers and reads fields. No reflection, class loading, script engine, URL fetch, or archive extraction. | — |

The loader parses `org.json` limited to the sizes above. On Android the pack comes from the APK asset directory
via `PortableCharacterController.AssetPackSource`; developer directory/memory sources exist only in the test
source set / tooling and never in the product path.

## 3. `manifest.json`

Required fields (also see schema):

| Field | Meaning |
| --- | --- |
| `schemaVersion` | `"1.0"` |
| `characterId` | lowercase id; must equal directory name |
| `displayName` | human-readable name |
| `packVersion` | author-managed version string |
| `renderer` | `{ "primary": "mesh_webp" \| "full_webp", "supported": [...] }` |
| `license` | `{ "name": "...", "file": "LICENSE.md", "spdx": "..." }`; `file` must be hashed in `files` |
| `textures` | array of `{ "id", "path", optional "width", "height", "bytes", "role", "description" }` |
| `supportedExpressions` | style ids the pack intends to support |
| `supportedMotions` | motion ids the pack intends to support |
| `requiredRigFeatures` | subset of `baseResolution, footAnchor, neckPivot, torsoMesh, ears, faceOverlay, bubbleAnchor, masks`; unknown entries reject the pack; `ears`/`torsoMesh` must be present when listed |
| `fallbacks.default` | ordered fallback ids for unknown actions (motion ids, then expression-only ids) |
| `fallbacks.expressionOnly` / `fallbacks.unknown` | optional metadata lists (the runtime uses `motions.fallbacks` + `fallbacks.default`) |
| `files` | map `relativePath -> { "sha256": 64-hex, "bytes": int }` for every pack file except `manifest.json` itself |
| `bubbleAnchor` | optional documentation copy; runtime uses `rig.json -> bubbleAnchor` |

Manifest itself is not self-hashed (impossible without a fixed point); it is bounded by size/schema validation.
`files` is the integrity root for all other files.

## 4. `rig.json` (normalized 0..1 coordinates)

| Field | Required | Notes |
| --- | --- | --- |
| `schemaVersion` | yes | `"1.0"` |
| `baseResolution` | yes | `{width,height}` of source textures / rig coordinates (16..1024) |
| `displaySize` | no | intended display size hints (16..2048) |
| `footAnchor` | yes | grounded foot anchor in base-resolution coordinates (normalized). Torso mesh row `v=0` stays at rest here (0 drift). |
| `neckPivot` | yes | independent head rotation pivot |
| `bubbleAnchor` | yes | speech-bubble anchor (fed to UI/overlay; pack-specific; no Java hard-coding) |
| `torsoMesh` | conditional | `{columns 1..8, rows 1..8, xs[columns+1], ys[rows+1]}` strictly increasing; required when `requiredRigFeatures` contains `torsoMesh` and renderer is `mesh_webp` |
| `ears` | no | up to 8 `{id, side(-1 left/+1 right), texture (texture id), bounds{x0,y0,x1,y1}, pivot{x,y}}`; empty/absent = no ears, safely skipped |
| `face` | yes | see below |
| `drawOrder` | no | parts from `torso, ears, head, bangs, brows, eyes, mouth`; default `["torso","ears","head","bangs","brows","eyes","mouth"]` |
| `limits` | no | per-channel clamp limits for sway/bob/tilt/turn/nod/ear; defaults 18/20/14/14/14/1.5 |
| `springs` | no | pack spring coefficients `{stiffness, damping, maxVelocity, maxAcceleration, maxJerk}`; defaults 74/17.5/36/260/3800 |
| `masks` | no | `browClipRegion{x,y,w,h}` optional clip region for brow strokes |

`face` fields:

- `eyeLeft`, `eyeRight`, `browLeft`, `browRight`, `mouth`: `{x,y}` normalized.
- `irisTexture`: texture **id** used for iris overlay; `irisSource`: `{x,y,w,h}` normalized source rectangle.
- `bangsRegion`: optional `{x,y,w,h}`; when present the renderer performs exactly **one** bangs pass clipped to this region.
- `mouthStyle`: `"curved"` (default) or `"round"` (pack-specific geometry; aurora uses `round`).
- `preserveOriginalFace`: default `true`; keeps original art shadows and only overlays features (no flat skin repaint).
- `faceShiftBounds`: `{x?, y?}` pixels (default 3.0 / 2.8) limiting parallax of face overlay.
- `colors`: `{ink, brow, sclera, mouth, skin, skinShadow}` hex colors used by overlay/humor accents.

### Pack-specific geometry examples

| Value | `itako` | `aurora_pixel` |
| --- | --- | --- |
| base resolution | 512×512 | 256×384 |
| foot anchor | (309/512, 487/512) ≈ (0.603516, 0.951172) | (0.5, 0.964) |
| neck pivot | (307/512, 274/512) ≈ (0.599609, 0.535156) | (0.5, 0.44) |
| mesh | 4×4, xs `[146,225,309,385,446]/512`, ys `[266,320,378,434,488]/512` | 4×4, xs `[.235,.398,.5,.602,.765]`, ys `[.49,.61,.73,.85,.955]` |
| ears | 2 (left box 182..272/56..162 pivot 242,134; right box 336..414/56..162 pivot 354,132, all /512) | 0 |
| mouth style | `curved` | `round` |
| ink color | `#300E20` | `#1C2030` |
| bubble anchor | (0.58, 0.26) | (0.5, 0.085) |

## 5. `expressions.json`

```json
{
  "schemaVersion": "1.0",
  "default": "idle",
  "fallback": "idle",
  "styles": { "idle": { "texture": "expressions/idle", "style": "idle" } },
  "aliases": { "neutral": "idle", "joy": "happy" }
}
```

- `styles` entries reference texture ids in `manifest.textures`.
- `default` and optional `fallback` must be defined styles.
- `aliases` map extra tokens to existing styles (loader rejects alias keys that duplicate a style or target unknown styles).
- Runtime resolution: direct style → alias → `fallback` → `default`. Unknown expression tokens never throw.

## 6. `motions.json`

```json
{
  "schemaVersion": "1.0",
  "defaultAction": "idle_alive",
  "actions": {
    "win": { "mode": "rig", "emotion": "happy", "power": 1.0, "sway": 2, "bob": -7 },
    "read": { "mode": "passthrough", "emotion": "focus", "power": 0.85, "nod": 5 }
  },
  "fallbacks": { "read": ["rest", "idle_alive"], "tea": ["rest", "idle_alive"] }
}
```

- `mode: "rig"` drives shared procedural motion; `mode: "passthrough"` keeps pack expression/layer semantics and
  signals passthrough (used by poses whose original art should remain intact).
- Action IDs are semantic. Legacy 53 IDs (`Action53Bridge.legacy53Ids()`) remain the product vocabulary; packs
  may define all 53 (`itako`) or a subset with fallback chains (`aurora_pixel`: 10 direct, 43 fallback, 0 unresolved).
- Resolver order (`PortableActionResolver.resolve`): direct motion → `motions.fallbacks[actionId]` (max 8) →
  `manifest.fallbacks.default` (max 8) → first motion target (full rig motion) → else first expression style
  target (expression-only stage, e.g. `"idle"`). Unknown ids never throw and always resolve when the pack has a
  valid default fallback.
- A fallback target must be a defined motion id or a defined expression style id; otherwise the pack is rejected
  (`INVALID_FALLBACK`).
- `emotion` is a semantic style/emotion token (e.g. `idle`, `happy`, `curious`, `surprise`, `sad`, `excited`,
  `laugh_big`); unknown emotion tokens are safely clamped/fallback by the rig's style table and the pack's
  expression resolver.
- Also preserved: `sad_extra` from the 54 legacy definitions is available as a motion alias; the canonical 53
  matrix excludes it (`ANIMATION_COMPATIBILITY_MATRIX.csv`).

## 7. Renderer modes and Stage 4 behavior

- `mesh_webp`: pack texture artwork + pack torso mesh/ear meshes/face overlay via the Stage 4 renderer. Textures
  may be WebP (Android decodes with `BitmapFactory`); PNG works identically (used by `aurora_pixel`).
- `full_webp`: whole-body bitmap path anchored at the pack foot anchor; skips torso/ear mesh triangles and uses
  the same expression/rig metadata. Useful for packs without deformable mesh parts.
- The legacy V2 renderer (`EngawaCharacterRenderer`) remains intact for rollback and default behavior. The Stage 4
  path is only invoked when the debug flags in section 8 are on.

## 8. Product integration and switching packs

- Flags (`dev.muse.plus.CharacterAnimationFlags`, default **OFF**):
  - `characterAnimationV2` (existing master; debug only)
  - `characterAnimationStage4` (Stage 4 Method G; requires V2; debug only)
  - `characterAnimationPortablePack` (pack-driven controller; requires Stage 4; debug only)
  - `characterPackId` (optional string, default `"itako"`, validated `[a-z0-9_]+`; invalid values fall back to `itako`)
- Release builds return LEGACY for all paths (`resolveStage4/resolvePortable` include `BuildConfig.DEBUG`).
- `CharacterAnimationFlags` reads existing debug preferences only; **no new user settings** are added.
- If the requested pack fails validation, `PortableCharacterController.create` tries the bundled default `itako`;
  if that also fails it returns null and `WebpMascot` keeps drawing the legacy track. On runtime `switchPack`
  failure, `CharacterPackRegistry` keeps the last-good pack and reports `lastError()` / `lastErrorPackId()`.
- Pack swaps change only `pack`, `renderer`, `canvasAdapter` and reset rig animation state. No Store row, memory,
  narrative, personality or conversation state is read or written by the pack layer.

## 9. Hash and packaging workflow

1. Edit pack copy (never the originals for replacement tests).
2. Validate JSON structure with `tools/character_pack/validate_pack.py <dir>`.
3. Rebuild `manifest.files` with `tools/character_pack/rehash_pack.py <dir>` or the editor's
   **Download manifest.json (rehash)** button.
4. Re-run `validate_pack.py` and the JVM tests. Invalid hashes reject the whole pack (`HASH_MISMATCH`).

## 10. Out of scope / explicit non-goals

- No runtime pack download, no third-party asset store, no user-facing pack manager or settings UI in this change.
- No arbitrary mesh topology or skinning weights in schema 1.0 (regular `columns × rows` grid; optional 2×2 ear
  boxes). Extending topology requires a new schema version (loader rejects unknown schema versions).
- No code, shaders, fonts, audio, GIF/video, SVG or HTML in packs.

# Character Pack Creation Guide

This guide creates a new character pack **without editing Java**, without touching existing artwork, and without
adding user settings. For the formal file contract see [`CHARACTER_PACK_SPEC.md`](CHARACTER_PACK_SPEC.md); for
tool details see [`tools/character_pack/README.md`](tools/character_pack/README.md).

## 0. Prerequisites

- JDK 17 (for tests) and Android SDK 35 (for builds/lint); Python 3 with Pillow only if you regenerate the bundled
  test pack with `build_packs.py`.
- A browser for `tools/character_pack/editor.html` and `comparison_demo.html` (Chromium/Edge recommended for the
  folder picker and WebP preview).
- Artwork you have the right to use. Record its terms in `LICENSE.md`.

## 1. Start from a copy

```powershell
cd engawa\app\src\main\assets\characters
Copy-Item -Recurse aurora_pixel my_character
```

`aurora_pixel` is the minimal template (256×384, PNG per expression, no ears, 10 motions). `itako` is the full
template (512×512, WebP, 2 articulated ears, 54 motions covering all 53 legacy actions). Never edit the bundled
packs to try a new look; work on the copy.

## 2. Identity and license (`manifest.json`)

- `characterId` must equal the folder name (`my_character`).
- Update `displayName`, `packVersion`, `license.name`, `license.file` (`LICENSE.md`, itself listed in `files`),
  optional `license.spdx`.
- Keep `schemaVersion: "1.0"` and `renderer.primary` in `mesh_webp` / `full_webp` (listed in `renderer.supported`).
- `supportedExpressions` / `supportedMotions` must list ids that actually exist; `requiredRigFeatures` may include
  `baseResolution, footAnchor, neckPivot, torsoMesh, ears, faceOverlay, bubbleAnchor, masks` only. Remove `ears`
  unless `rig.ears` has entries; keep `torsoMesh` only if `rig.torsoMesh` exists.

## 3. Materials (`textures/` + `manifest.textures`)

- Allowed: PNG or WebP, 8..1024 px per side, ≤ 4 MiB each, ≤ 16 MiB total, ≤ 128 files including `manifest.json`.
- Add/rename texture files under your pack and list each `{ "id": "...", "path": "textures/..." }` in
  `manifest.textures`. Ids are referenced by `expressions.json -> styles[*].texture`, `rig.json -> face.irisTexture`
  and `rig.json -> ears[*].texture`.
- Keep the same transparent margins and framing between expressions if they share one rig. If all textures share a
  new resolution, update `rig.json -> baseResolution` (and optionally `displaySize`).
- `itako` packs each legacy texture as its own texture id (`expressions/idle`, `idle`, `poses/...` etc.). You can
  simplify a new pack to one texture per expression as in `aurora_pixel`.
- Do not use unverified third-party assets. Do not modify `engawa/webp512` or `assets/engawa/` originals.

## 4. Expressions (`expressions.json`)

```json
{
  "schemaVersion": "1.0",
  "default": "idle",
  "fallback": "idle",
  "styles": {
    "idle": { "texture": "idle", "style": "idle" },
    "happy": { "texture": "happy", "style": "happy" },
    "surprise": { "texture": "surprise", "style": "surprise" },
    "sleep": { "texture": "sleep", "style": "sleep" }
  },
  "aliases": { "relaxed": "idle", "curious": "surprise", "laugh": "happy", "sad": "sleep", "worry": "surprise" }
}
```

Rules: `default` and `fallback` must exist; aliases cannot duplicate style keys and must target a style; unknown
expressions resolve direct → alias → fallback → default at runtime. Keeping the five common aliases lets packs with
fewer textures still respond to semantic expression names.

## 5. Geometry (`rig.json`)

Use the editor:

1. Open `tools/character_pack/editor.html` in a browser (works from `file://`).
2. **Load pack folder** → choose your pack folder (or load the synthetic sample first to learn the handles).
3. Drag handles; the panel shows normalized values you can also type:
   - red **foot anchor**: grounded contact point at the bottom of the torso; set `y` near the lowest opaque foot row;
   - blue **neck pivot**: head rotation center near the neck seam;
   - green **bubble anchor**: where the speech bubble points (pack-specific);
   - purple **torso mesh** grid: 4×4 default; columns/rows fixed in JSON, drag vertices to cover torso/kimono;
   - orange **ears** (if any): 4 box corners + pivot per ear; if your character has no ears leave `ears: []`;
   - blue **face** anchors (`eyeLeft/eyeRight/browLeft/browRight/mouth`), `irisSource` center;
   - purple **regions**: `bangsRegion` (single bangs redraw) and `masks.browClipRegion`.
4. Watch the **Validation** panel: fix all red errors; review amber warnings (e.g. `neckPivot.y` below
   `footAnchor.y`, mesh not increasing, unknown texture id, stale hash).
5. Press **Download rig.json**; copy the download over your pack copy's `rig.json`.
6. Press **Download manifest.json (rehash)** after all JSON/textures are in place and you loaded the complete folder;
   copy the download over `manifest.json`. This refreshes every `files[rel].sha256/bytes`. No file in your source
   folder is modified by the page.

Coordinate tips:

- All rig values are normalized 0..1 relative to `baseResolution`. `torsoMesh.xs` length = `columns + 1`,
  `torsoMesh.ys` length = `rows + 1`, strictly increasing; keep the last `ys` near the foot anchor so feet stay
  grounded.
- `face.preserveOriginalFace: true` keeps original art shading and only overlays eyes/brows/mouth; no flat skin
  rectangle is painted.
- `face.mouthStyle` is `curved` or `round`.
- Set `limits.ear: 0` and omit/empty `ears` for earless characters.

## 6. Motions (`motions.json`)

```json
{
  "schemaVersion": "1.0",
  "defaultAction": "idle_alive",
  "actions": {
    "idle_alive": { "mode": "rig", "emotion": "idle", "power": 0.9, "sway": 1.0, "bob": 0, "tilt": 0, "turn": 0, "nod": 0, "ear": 0 },
    "win": { "mode": "rig", "emotion": "happy", "power": 1.0, "sway": 2.0, "bob": -7.0 }
  },
  "fallbacks": { "read": ["rest", "idle_alive"], "tea": ["rest", "idle_alive"], "unknown": ["idle_alive"] }
}
```

- Define only the motions you want; missing IDs fall back through `fallbacks.<actionId>` then
  `manifest.fallbacks.default` (motion ids first, then expression-only ids like `"idle"`). Ensure
  `manifest.fallbacks.default` includes at least one motion id.
- `mode: "rig"` drives the shared procedural rig; `mode: "passthrough"` keeps the expression/art pose and signals
  passthrough semantics (used by `itako` for `tea`, `read`, `walk`, etc.).
- Bounds: `power 0..2`, `sway/bob/tilt/turn/nod -50..50`, `ear -3..3`.
- The 53 legacy semantic action IDs are unchanged (`Action53Bridge.legacy53Ids()`); verify coverage with
  `python tools/character_pack/generate_compat_matrix.py` and the loader/renderer tests.

## 7. Rehash, validate, test

CLI alternative to the editor's rehash button:

```powershell
python tools/character_pack/rehash_pack.py app/src/main/assets/characters/my_character
python tools/character_pack/validate_pack.py app/src/main/assets/characters/my_character
python tools/character_pack/generate_compat_matrix.py   # after adding your pack id to the script if desired
cd engawa
.\gradlew.bat --offline testDebugUnitTest
```

`validate_pack.py` mirrors the Java loader limits. Expected output for a valid pack ends with
`OK <path>: schema 1.0, ... files ... textures ... expressions ... motions ... ears`.

## 8. Optional debug preview on Android

The Stage 4 portable path is **debug-only and default OFF**; no user setting is added:

- `characterAnimationV2 = true` (existing master flag)
- `characterAnimationStage4 = true`
- `characterAnimationPortablePack = true`
- `characterPackId = "my_character"` (optional; default `itako`)

If the requested pack fails validation, the controller tries `itako`; if that also fails it stays on the legacy
`WebpMascot` path. A runtime failure keeps the last-good pack. Release builds always resolve to LEGACY. For visual
inspection without a device use `comparison_demo.html` (local server or folder picker).

## 9. Common errors and fixes

| Error code | Cause | Fix |
| --- | --- | --- |
| `ID_MISMATCH` | folder name ≠ `manifest.characterId` | rename folder or update id |
| `HASH_MISMATCH` | file edited/replaced without rehashing | run `rehash_pack.py` or editor rehash |
| `UNSAFE_PATH` | absolute path, `..`, backslash, `//`, unusual characters | use simple relative POSIX paths |
| `MISSING_TEXTURE` / `MISSING_EXPRESSION_TEXTURE` | texture path not in `files`/`textures`, or style references unknown id | add texture entry + file and rehash |
| `IMAGE_RESOLUTION_LIMIT` / `INVALID_IMAGE` | >1024 or <8 px side, non-PNG/WebP header | resize/convert; 8..1024 px |
| `IMAGE_SIZE_MISMATCH` | declared `width`/`height` differs from file header | remove declared dims or fix them |
| `SIZE_LIMIT` / `TOTAL_SIZE_LIMIT` / `FILE_COUNT_LIMIT` | over 256 KiB JSON, 4 MiB texture, 16 MiB total, 128 files | shrink/re-encode or reduce layers |
| `INVALID_JSON` | malformed JSON or wrong type | fix JSON; editor/validator shows details |
| `UNSUPPORTED_SCHEMA` / `UNSUPPORTED_RENDERER` | schema ≠ `1.0` or unknown renderer mode | use schema `1.0` and `mesh_webp`/`full_webp` |
| `INVALID_FALLBACK` | fallback target is neither a motion id nor an expression style | fix target list or add target |
| `UNSUPPORTED_RIG_FEATURE` / `MISSING_RIG_FEATURE` | unknown required feature or `ears`/`torsoMesh` declared without data | align `requiredRigFeatures` with `rig.json` |
| `INVALID_RIG` | mesh xs/ys wrong length or not strictly increasing, bad color/mouth style | fix in editor/JSON |

## 10. License and contribution checklist

- [ ] New pack folder under `app/src/main/assets/characters/<id>/`; originals untouched.
- [ ] `LICENSE.md` describes source/rights; `manifest.license.file` points to it and it is in `files`.
- [ ] No third-party assets without documented permission; no code/scripts in pack.
- [ ] `validate_pack.py` exits 0; `rehash_pack.py` run after the final edit.
- [ ] 53-action compatibility matrix has no unresolved action for the pack.
- [ ] JVM tests, `lintDebug`, `assembleDebug` pass; state clearly what was not tested on emulator/device.

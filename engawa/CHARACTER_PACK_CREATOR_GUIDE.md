# Engawa Character Pack Creator Guide (Phase 8)

This guide explains how to author, validate, and swap a new character pack into Engawa **without touching Android Java code, `MuseOverlay`, or `CompanionPolicy`**.

---

## 1. Pack Folder / ZIP Structure

Package your files as a standard `.zip` archive with `manifest.json` at the root (no parent wrapper directory):

```text
my_character_pack.zip
├── manifest.json          # Required (validated against CHARACTER_PACK_SCHEMA.json)
├── idle.png               # Required base expression (transparent PNG or WebP)
├── happy.png              # Optional additional expressions
├── surprise.png
├── sad.png
├── blink.png              # Optional eye-closed overlay
└── layers/                # Optional separated layers for LAYERED_PNG or MESH_RIG
    ├── body.png
    ├── head.png
    ├── eyes.png
    ├── hair.png
    ├── back_hair.png      # Recommended as separate transparent layer to prevent neck seams
    ├── ears.png
    ├── talk_small.png
    └── talk_large.png
```

---

## 2. Manifest Schema & Minimal Example

Full machine-readable schema: [`CHARACTER_PACK_SCHEMA.json`](CHARACTER_PACK_SCHEMA.json) (JSON Schema Draft 2020-12).

Working reference example (from `tools/portable_pack/sample_packs/hikari_minimal/manifest.json`):

```json
{
  "schemaVersion": "2.0",
  "packId": "hikari_minimal_cc0",
  "displayName": "Hikari Minimal (CC0 Sample)",
  "version": "1.0.0",
  "author": "Engawa Verification Sample",
  "license": "CC0-1.0",
  "licenseUrl": "https://creativecommons.org/publicdomain/zero/1.0/",
  "commercialAllowed": true,
  "attribution": "Original minimal verification character created for Engawa portable pack tests (CC0).",
  "renderer": "MESH_RIG",
  "expressions": {
    "idle": "idle.png",
    "happy": "happy.png",
    "surprise": "surprise.png",
    "sad": "sad.png"
  },
  "layers": {
    "blink": "blink.png"
  },
  "actionClips": {},
  "rig": {
    "canvasWidth": 640,
    "canvasHeight": 800,
    "headToBodyRatio": 3.2,
    "pivots": {
      "footAnchor": [0.50, 0.94],
      "waistPivot": [0.50, 0.64],
      "neckPivot": [0.50, 0.43],
      "headCenter": [0.50, 0.28],
      "leftEye": [0.42, 0.29],
      "rightEye": [0.58, 0.29],
      "mouthCenter": [0.50, 0.35],
      "hairAnchor": [0.50, 0.14]
    },
    "parts": {
      "torso": { "x": 0.18, "y": 0.06, "w": 0.64, "h": 0.89, "zOrder": 10, "required": true }
    },
    "mesh": { "torsoCols": 4, "torsoRows": 4, "earCols": 2, "earRows": 2 },
    "motionLimits": {
      "maxTiltDeg": 12.0,
      "maxSwayNorm": 0.05,
      "maxBobNorm": 0.04,
      "maxEarDeg": 0.0,
      "maxHairSwayNorm": 0.03
    }
  }
}
```

---

## 3. Required vs. Optional Assets

| Asset | Requirement | Behavior When Omitted |
|---|---|---|
| `manifest.json` | **Required** | Pack rejected; previous character preserved |
| `expressions.idle` | **Required** | Pack rejected; previous character preserved |
| `expressions.happy / sad / surprise / laugh / blush / angry / sleep / curious / worry / shy / relaxed` | Optional | Automatically mapped via `AnimationResolver` 6-tier fallback to closest family or `idle` |
| `layers.blink` | Optional | Renderer uses procedural eyelid draw or skips blink overlay cleanly |
| `layers.eyes` | Optional | Procedural gaze or base expression eyes |
| `layers.back_hair` & `parts.back_hair` | Optional | Skipped cleanly (no error; suitable for short-haired characters) |
| `layers.ears` & `parts.left_ear` / `right_ear` | Optional | Skipped cleanly; ear mood cues automatically redirect to brow lift & gentle head tilt |
| `layers.talk_small` / `talk_large` | Optional | Procedural lip-sync mouth or base expression |
| `actionClips.<actionId>` | Optional | Falls back to rig/expression animation |

---

## 4. Recommended Layer Split (For Best Quality)

1. **`back_hair.png`** (behind torso): draw full flowing hair behind neck/shoulders with clean alpha so no runtime neck slicing is needed.
2. **`body.png`** (torso + clothing + feet): feet aligned near `footAnchor.y` (~`0.92–0.96`).
3. **`head.png`** (face base without movable pupils/mouth if using layered eyes/lip-sync).
4. **`eyes.png` + `blink.png`**: aligned to `leftEye` / `rightEye` normalized coordinates.
5. **`hair.png`** (front bangs / side locks).
6. **`ears.png`** (only for animal-eared characters; leave out completely for human characters).
7. **`talk_small.png` + `talk_large.png`**: lip-sync mouth shapes aligned to `mouthCenter`.

All layers should share the **exact same canvas pixel dimensions** (`canvasWidth × canvasHeight`, recommended `512×512` to `1024×1024`, maximum `2048×2048`).

---

## 5. How to Measure Normalized Pivot Coordinates

Every pivot coordinate `(nx, ny)` is normalized to `[0.0, 1.0]`:

- `nx = pixelX / canvasWidth`
- `ny = pixelY / canvasHeight`

Example on a `640 × 800` canvas:
- Bottom center of shoes at `(320, 752)` → `footAnchor: [0.50, 0.94]`
- Neck joint at `(320, 344)` → `neckPivot: [0.50, 0.43]`
- Left pupil center at `(269, 232)` → `leftEye: [0.42, 0.29]`

Always keep `footAnchor.y > waistPivot.y > neckPivot.y > headCenter.y` so grounded torso sway pivots naturally at the feet (`0.0 px` foot drift).

---

## 6. Complete Catalog of All 53 Legacy Action IDs (+ 10 Humor IDs)

`AnimationResolver` guarantees every ID below resolves safely even on minimal packs:

### Base Pack (16 IDs)
`pet`, `win`, `surprise`, `sad`, `interesting`, `sleep`, `tea`, `read`, `rest`, `laugh`, `music`, `tense`, `lose`, `walk`, `stretch`, `idle_alive`

### Extra Pack (37 IDs; `sad_extra` supported as legacy alias)
`victory`, `victory_comeback`, `victory_double_jump`, `laugh_shoulder`, `laugh_hard`, `angry`, `angry_big`, `frustrated`, `head_shake`, `cry`, `moved`, `emotional_silence`, `startled`, `scared_watch`, `hide_peek`, `trembling`, `nervous`, `curious_lean`, `realization`, `explain`, `debate`, `nod`, `book_react`, `book_sad`, `dance`, `dance_excited`, `music_end`, `head_bob`, `walk_left`, `sit_down`, `stand_up`, `look_around`, `tea_hot`, `pet_shy`, `ticklish`, `lifted`, `clap`

### Phase 6 Non-Verbal Humor IDs (10 IDs)
`humor_exasperated`, `humor_half_eye`, `humor_wry_smile`, `humor_smug`, `humor_surprise_to_laugh`, `humor_silent_tsukkomi`, `humor_brief_silence`, `humor_shy_coverup`, `humor_expect_letdown`, `humor_victory_afterglow`

---

## 7. Step-by-Step Guide: Porting a Brand-New Character

1. Export transparent PNG/WebP artwork at a consistent canvas size (e.g., `640×800`).
2. Copy `tools/portable_pack/sample_packs/hikari_minimal/manifest.json` as a template.
3. Update `packId` (lowercase `a-z0-9_-`), `displayName`, `author`, `license`, `commercialAllowed`, and `attribution`.
4. Measure `pivots` and `parts` in normalized `[0..1]` coordinates; omit `left_ear`/`right_ear`/`back_hair` if your character does not have them.
5. Zip the directory contents (with `manifest.json` at archive root).
6. Run the official validator CLI before loading into Android:
   ```bash
   python engawa/tools/validate_character_pack.py path/to/my_character_pack.zip
   ```
7. Confirm `[PASS]` (0 errors). Warnings about omitted optional parts (`ears`, `back_hair`) are informational and safe.
8. Verify inside Android tests or developer preview (`Veranda.mountPortableHost(pack, rootDir)`), confirming `SwapManager` loads it cleanly and rollback restores the previous character.

---

## 8. Validation Errors & Fallback Reference

| Error / Condition | Validator Behavior | Runtime Behavior |
|---|---|---|
| Path traversal (`../evil.png`) or disallowed extension (`.sh`, `.dex`) | **FAIL (rejected)** | Swap aborted; previous character stays active |
| Archive > 25 MB uncompressed or > 256 entries | **FAIL (rejected)** | Swap aborted; OOM prevented |
| Missing `manifest.json` or missing `expressions.idle` | **FAIL (rejected)** | Swap aborted; previous character stays active |
| Corrupt / truncated ZIP or invalid JSON | **FAIL (rejected)** | Exception caught; previous character stays active |
| Canvas > `2048×2048` or pivot outside `[0, 1]` | **FAIL (rejected)** | Swap aborted |
| Missing optional expressions (e.g., `angry`, `cry`) | **PASS (with info)** | `AnimationResolver` maps to closest family → `idle` |
| Missing `ears` or `back_hair` | **PASS (with warning)** | Renderer skips missing parts; ear cues redirect to brow/head |

---

## 9. License Metadata Requirements

Every pack **must** declare:
- `license`: SPDX identifier (e.g., `CC0-1.0`, `CC-BY-4.0`, `MIT`) or explicit rights notice (e.g., `Custom-NonCommercial`).
- `licenseUrl`: Link to license terms (or empty string if embedded in `attribution`).
- `commercialAllowed`: Boolean (`true` or `false`) — **never** misrepresent non-commercial assets as commercial.
- `attribution`: Clear credit string for the creator/character rights holder.

**Never** bundle third-party copyrighted artwork without explicit permission and matching license metadata.

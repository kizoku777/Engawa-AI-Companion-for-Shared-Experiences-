# Character pack tools (local only)

Everything here runs on the developer workstation. No tool uploads a pack, calls a paid API, requires a GPU,
or executes code from a pack. Pack files are **data only** (JSON + PNG/WebP).

| Tool | Purpose | Network |
| --- | --- | --- |
| `build_packs.py` | Reproducibly (re)generates the two bundled packs under `app/src/main/assets/characters/` (`itako` from the existing 103 WebP textures and 53 legacy actions; `aurora_pixel` is an original Pillow-generated test pack). Does not modify `engawa/webp512`. | none |
| `validate_pack.py` | Offline validator mirroring the fail-closed Java loader: schema, paths, limits, hashes, PNG/WebP header dimensions, cross-references. Exit code 0 = valid. | none |
| `rehash_pack.py` | Rebuilds `manifest.json -> files` (SHA-256, bytes) and texture `width`/`height` for a pack **copy** after you replace materials. Explicit opt-in; refuses unsafe paths/limits. | none |
| `editor.html` | Local rig editor/validator. Open in a browser, pick a pack folder (or load the synthetic sample), drag joints, read warnings, download edited `rig.json` / rehashed `manifest.json`. | none; no `fetch`, no upload |
| `comparison_demo.html` | Side-by-side Legacy V2 vs Stage 4 Method G demo. Loads a bundled pack through a local HTTP server, a folder picker, or the built-in synthetic pack. | only same-origin relative pack files when you press **Load via local server** |
| `generate_compat_matrix.py` | Regenerates `engawa/ANIMATION_COMPATIBILITY_MATRIX.csv` for the 53 legacy action IDs. | none |

## Material replacement guide (non-destructive)

Goal: create a new character look without touching Java, cognition, memory or the existing `itako` artwork.

1. **Copy** a pack folder to a new id, e.g.
   `cp -r app/src/main/assets/characters/aurora_pixel app/src/main/assets/characters/my_character`.
   The folder name must equal `manifest.json -> characterId` (lowercase `[a-z0-9_]+`).
2. **Edit `manifest.json`** on the copy: new `characterId`, `displayName`, `packVersion`, and
   `license.name` / `license.file` / `license.spdx`. Keep `schemaVersion: "1.0"`.
3. **Replace textures** under the paths already listed in `manifest.textures` (or add/rename entries):
   - PNG or WebP, 8..1024 px per side, ≤ 4 MB per file, ≤ 16 MB total, ≤ 128 files, ≤ 256 KB per JSON.
   - Easiest: keep the existing resolution and transparent margins. If you change resolution, update
     `rig.json -> baseResolution` (and `displaySize` if desired); normalized 0..1 rig coordinates then keep working.
   - `expressions.json -> styles.<style>.texture` and `rig.json -> face.irisTexture`, `ears[].texture`
     reference texture **ids** from `manifest.textures`, not file paths.
   - `aurora_pixel` (256×384, one texture per expression id) is the smallest template; `itako` (512×512,
     103 textures, 2 articulated ears, `mesh_webp`) is the full example.
4. **Adjust geometry** with `editor.html`: open it, load the pack folder, drag foot anchor, neck pivot, torso
   mesh columns/rows, optional ears, face anchors, bangs/brow-clip regions and bubble anchor. Export
   `rig.json` into your pack copy. The editor never modifies the loaded folder.
5. **Expressions / motions**:
   - `expressions.json`: `default` and `fallback` must name defined styles; `aliases` map semantic names
     (e.g. `"curious": "surprise"`) to styles. Unknown expression tokens resolve to `fallback`, then `default`.
   - `motions.json`: define only the motions the character supports. Missing legacy action IDs fall back through
     `fallbacks.<actionId>` then `manifest.fallbacks.default` (motion ids first, expression-only ids last, e.g.
     `"idle"`). `mode: "rig"` uses the shared procedural rig; `mode: "passthrough"` keeps the pack's expression
     while signalling legacy passthrough semantics. Keep all 53 legacy action IDs in the compatibility matrix:
     direct, fallback or expression-only, never unresolved.
6. **Refresh hashes**: either press **Download manifest.json (rehash)** in `editor.html` and copy the downloaded
   file over your copy's `manifest.json`, or run
   `python tools/character_pack/rehash_pack.py path/to/your_pack_copy`.
7. **Validate**:
   `python tools/character_pack/validate_pack.py app/src/main/assets/characters/my_character`
   Fix every `ERROR`. Review `WARN`.
8. **Test**: add the pack under `app/src/main/assets/characters/` and run the JVM tests. New ids are handled by
   `CharacterPackLoader` + `CharacterPackRegistry` without Java changes; add a loader test if you change
   structure, and use `comparison_demo.html` with the folder picker for a quick visual check.
9. **Debug on device (optional)**: the Stage 4/portable path is debug-only and default **OFF**. In a debug build set
   the developer preferences `characterAnimationV2=true`, `characterAnimationStage4=true`,
   `characterAnimationPortablePack=true`, optionally `characterPackId=<your id>`; any failure keeps the
   last-good pack, then falls back to LEGACY. Release builds always resolve to LEGACY. There is no new user setting.
10. **License**: record the real license of every texture you add in `LICENSE.md` and `manifest.license`. Do not add
    third-party or AI-generated assets unless their terms are verified (see `engawa/LICENSE_AUDIT.md`).

## Running the tools

```powershell
# From engawa/
python tools/character_pack/validate_pack.py app/src/main/assets/characters/itako
python tools/character_pack/validate_pack.py app/src/main/assets/characters/aurora_pixel
python tools/character_pack/generate_compat_matrix.py

# Local comparison demo with real bundled pack textures (no internet needed)
python -m http.server 8765 --bind 127.0.0.1
# open http://127.0.0.1:8765/tools/character_pack/comparison_demo.html

# Local rig editor (works from file:// directly, no server needed)
start tools\character_pack\editor.html
```

## Notes and limits

- `editor.html` and `comparison_demo.html` are developer visual aids; the authoritative renderer, physics and
  validation are the Java classes in `app/src/main/java/dev/engawa/anim/` and `PortableCharacterController`.
- When you select individual files instead of a **folder**, browsers do not expose subdirectory names; texture
  previews then need the folder picker (JSON editing still works). The editor shows a placeholder silhouette if
  artwork is not available.
- `editor.html` uses `crypto.subtle` for SHA-256. If a browser blocks it in a `file://` context, hash status shows
  "skipped"; use `rehash_pack.py` / `validate_pack.py` from the command line instead.
- The comparison demo is an approximate JavaScript mirror (telemetry, mesh, ears, single bangs pass, face overlay,
  legible foot drift). It does not replace on-device verification.

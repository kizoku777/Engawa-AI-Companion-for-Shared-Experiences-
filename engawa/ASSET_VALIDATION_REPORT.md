# Asset Validation Report (Phase 2 & Phase 8)

## 1. Validators Implemented

1. **Android / JVM Runtime Validator**: `dev.engawa.character.PackValidator` + atomic `PackValidator.SwapManager`
2. **Creator CLI Validator**: `engawa/tools/validate_character_pack.py` (Python 3, zero third-party dependencies beyond stdlib; validates both `.zip` archives and unpacked pack directories against [`CHARACTER_PACK_SCHEMA.json`](CHARACTER_PACK_SCHEMA.json))

## 2. Valid Packs Tested

| Pack | Source | Canvas | Head:Body | Optional Parts | CLI Validator | JVM `PackValidator` | Android 15 Live Render |
|---|---|---|---|---|---|---|---|
| **Tohoku Itako (Built-in)** | `PortableCharacterPack.builtinItakoPack()` | `512 × 512` | `1 : 2.2` | `torso`, `left_ear`, `right_ear`, `back_hair` | Built-in descriptor | **PASS** | **PASS** (`sc07_humor_stage4_mesh_itako.png`, `16,573 KB` part cache) |
| **Hikari Minimal (CC0 Sample ZIP)** | `tools/portable_pack/hikari_minimal_cc0.zip` (`22,919 bytes`, 6 entries, `31,734 bytes` uncompressed) | `640 × 800` | `1 : 3.2` | `torso` only (**NO fox ears**, **NO back hair**); 4 expressions + `blink` | **PASS** (`0 errors`, 2 expected info warnings: ear-free & no back_hair) | **PASS** (`releaseCallback` invoked on swap; all 53 legacy actions resolved with `redirectEarToBrowHead=true`) | **PASS** (`sc09_portable_swap_hikari.png`, `14,000 KB` bitmap footprint) |
| **Hikari Minimal (Unpacked Dir)** | `tools/portable_pack/sample_packs/hikari_minimal/` | `640 × 800` | `1 : 3.2` | Same as ZIP | **PASS** (`0 errors`, 2 info warnings) | Covered via Android assets load | **PASS** |

## 3. Malicious, Corrupt, & Edge-Case Pack Rejection Suite

Verified in `PortableCharacterAndStage4Test.validatorRejectsTraversalCorruptOversizedAndPreservesPreviousPack`:

| Case ID | Attack / Fault Simulated | Expected Result | Actual Result | Previous Active Pack Preserved? |
|---|---|---|---|---|
| `SEC-01` | Path traversal entry (`../evil.png`) inside ZIP | Reject (`path traversal`) | **REJECTED** | **YES** (`builtin_tohoku_itako` intact) |
| `SEC-02` | Disallowed executable extension (`exploit.sh`) inside ZIP | Reject (`disallowed extension`) | **REJECTED** | **YES** (`builtin_tohoku_itako` intact) |
| `SEC-03` | Corrupt / truncated non-ZIP byte stream | Catch safely & reject | **REJECTED** (no crash) | **YES** (`builtin_tohoku_itako` intact) |
| `SEC-04` | Missing required `expressions.idle` in manifest | Reject (`idle expression required`) | **REJECTED** | **YES** (`builtin_tohoku_itako` intact) |
| `SEC-05` | Oversized uncompressed ZIP (> 25 MB limit, simulated 26 MB zero-fill) | Reject (`uncompressed size limit`) before full allocation | **REJECTED** | **YES** (`builtin_tohoku_itako` intact) |

## 4. Resource Lifecycle & Cleanup Verification

- **On valid swap**: `SwapManager.trySwapFromZip` invokes the previous pack's release callback before exposing the new pack.
- **On `renderer.release()` / `host.release()`**: all offscreen sliced `Bitmap` instances are recycled, `released = true`, `step()` immediately returns `false`, and `render()` becomes a zero-allocation no-op.
- **Original artwork protection**: `git status` confirms zero modifications to `assets/engawa/*` or `assets/veranda/*`.

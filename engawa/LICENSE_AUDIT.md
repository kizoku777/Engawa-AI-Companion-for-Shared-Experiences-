# License & Asset Provenance Audit

## 1. Summary

- **Unauthorized Third-Party Assets Added**: **0**
- **Existing Original Assets Overwritten / Modified**: **0** (`assets/engawa/*` and `assets/veranda/*` verified untouched via `git diff origin/main`)
- **New Assets Added**: 1 original programmatic verification sample character (`hikari_minimal_cc0`) authored specifically for this repository under **CC0-1.0**.

## 2. Asset Inventory & Rights Status

| Asset Set | Location | Author / Rights Holder | License | Commercial Allowed | Status |
|---|---|---|---|---|---|
| **Tohoku Itako WebP Pack (Existing)** | `app/src/main/assets/engawa/*` | SSS LLC (Tohoku Zunko / Tohoku Itako Character Guidelines) | Non-commercial character guideline | `false` | **Untouched**; metadata explicitly records `commercialAllowed: false` in `PortableCharacterPack.builtinItakoPack()` |
| **Veranda Background Artwork (Existing)** | `app/src/main/assets/veranda/*` | Existing Engawa project assets | Existing repository terms | Per repo license | **Untouched**; reused non-destructively |
| **Hikari Minimal Verification Sample (New)** | `app/src/main/assets/sample_packs/hikari_minimal/*`, `tools/portable_pack/sample_packs/hikari_minimal/*`, `tools/portable_pack/hikari_minimal_cc0.zip` | Engawa Verification Sample (original geometric illustration generated locally with Python Pillow) | **CC0-1.0** (`https://creativecommons.org/publicdomain/zero/1.0/`) | `true` | Original royalty-free verification pack; zero copyrighted likenesses |
| **Comparison Screenshots & Demo GIFs (New)** | `BEFORE_SCREENSHOTS/*`, `SCENARIO_SCREENSHOTS/*`, `DEMO_MEDIA/*` | Captured locally from Engawa Android 15 emulator | Subject to Tohoku Itako non-commercial terms where Itako appears | `false` (for captures containing Itako) | Internal verification & non-commercial demo use only; clearly labeled |
| **Validator CLI & Schema (New)** | `tools/validate_character_pack.py`, `CHARACTER_PACK_SCHEMA.json` | Project contribution | Same as repository | Same as repository | Python stdlib only (no third-party dependencies added) |

## 3. Existing Third-Party / OSS Dependencies

- `app/build.gradle` dependencies were **not** modified; zero new third-party libraries, SDKs, fonts, or image assets were added.
- All existing OSS license notices and Sherpa-ONNX / MLKit / AndroidX attributions remain intact.

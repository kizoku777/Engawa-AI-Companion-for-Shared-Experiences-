# Final Report — Character Animation Stage 4 + Portable Character Packs

Branch: `feature/portable-character-animation` (independent worktree `portable-character-animation`), based on
`a30a2b817def9eb6842e1ba6017395c5aeff7b8b` (`fix/phase14-privacy-persistence`). All work is committed on this branch;
no changes were made to `main`, research branches/tags, other worktrees, UX/veranda branches, existing artwork, or
third-party assets. No force push, no GPU, 0 paid API calls, no new user settings.

## 1. Outcome

- Character Animation Engine V2 rendering sources/tests were selectively imported (41 tests pass; legacy
  `EngawaCharacterRenderer` preserved for rollback).
- Visual Consistency Stage 4 **Method G** is implemented in pure Java over a pack-driven `CanvasAdapter`:
  grounded torso mesh (0 foot drift, 0 inversions), independent neck-pivot head, optional ear meshes, constrained
  acceleration/jerk springs, single bangs pass, original-art-preserving face overlay, soft emotion clamp, alpha
  defringe, non-verbal humor accents, loop continuity and lip-sync protection.
- Character data is portable: `itako` (formal pack: 103 copied WebP textures, 512×512, 27 styles, 54 motions, 2 ears)
  and `aurora_pixel` (original test pack: 4 generated PNGs, 256×384, 4 styles, 10 motions, no ears, round mouth,
  different colors/bubble anchor) render through the same Java. No character coordinates/colors live in Java.
- Pack pipeline validates schema/paths/limits/hashes/image headers/cross-references, never executes pack code, keeps
  last-good pack on failure and otherwise falls back to LEGACY. Pack swaps do not touch cognition/memory/history.
- New rendering path is default **OFF** (Debug + master V2 + Stage 4 + portable flags); release builds resolve to
  LEGACY. `WebpMascot` / `MuseOverlay` hooks are minimal and inert when flags are off.
- Local tooling: `editor.html` (drag-joint rig editor/validator, local folder load, non-destructive JSON downloads,
  no network), `comparison_demo.html` (Legacy vs Stage 4, local relative pack files or built-in synthetic pack),
  `validate_pack.py`, `rehash_pack.py`, `generate_compat_matrix.py`, `build_packs.py`, and tool README.

## 2. Verification levels (JVM vs emulator vs real device)

| Level | What was verified | Result |
| --- | --- | --- |
| **JVM unit tests** (`gradlew.bat --offline testDebugUnitTest`) | Full suite incl. privacy-fix base, 41 V2 tests, 26 new pack/Stage 4 tests, Stage 4 metrics and 30 min / 2 h virtual perf | **133 suites / 712 tests / 0 failures / 0 errors / 0 skipped** = 645 preserved base + 41 V2 + 26 new. `BUILD SUCCESSFUL in 4m 52s` for combined test+lint+assemble run. |
| **JVM Stage 4 metrics** | 53×53 transitions, 53 speech actions, foot drift, inversion, area ratios, long-horizon stability | `stage4 53x53: pairs=2809 highJerk=0 medianJerk=4524.1 p95Jerk=8490.3 maxJerk=11626.6 meanAmp=5.132`; `lipsync: samples=2862 losses=0 renderedSpeechFrames=53`; 0 inversions; foot drift 0.000000 px (≤1 px); perf lines in section 4 |
| **Android build/lint** (`gradlew.bat --offline lintDebug assembleDebug`) | Debug APK assembly and Android lint on latest sources | `BUILD SUCCESSFUL`; lint **0 errors / 41 warnings**; APK `app/build/outputs/apk/debug/app-debug.apk` **114,868,657 bytes**, SHA-256 `06f91bd9b4722d3e7ee6dcd7bbbe8fbe11af73535bf5045e8053573b45182764` |
| **Local Python/Node tools** | Validator on both packs; rehash on temp copy; editor/demo JS syntax + DOM/canvas stub harness on synthetic and real itako folder; compatibility matrix generation | Validator `OK` both packs; editor real itako: 108 files, 107 hashes checked / 0 mismatches, 0 errors / 0 warnings, 52 handles; demo stub: Stage 4 32 triangles / 0 inversions / 1 bangs pass / 0.00 px drift vs Legacy 3 bangs passes / 0.87 px drift |
| **Android emulator** | Instrumentation / visual smoke of `AndroidCharacterCanvas`, `PortableCharacterController`, `WebpMascot` hook | **Not run.** No exclusive emulator session used; shared `emulator-5556` left untouched. |
| **Physical device** | Real-device rendering, performance, lifecycle | **Not run.** No real device attached to this session. |
| **Release build runtime** | Release fail-closed behavior | Verified by pure-JVM flag resolvers/tests (`debugBuild=false` → false/LEGACY); release Gradle variant not built here. |

## 3. Key metrics

- **JVM tests:** 133 suites, **712 tests**, 0 failures/errors/skipped; 645 preserved privacy-fix
  base tests intact.
- **V2 equivalent tests:** 41 passing (`CharacterRigStateTest` 14, `EmotionDynamicsTest` 6,
  `EngawaCharacterRendererTest` 5, `HumorRoutinesTest` 6, `CharacterAnimationPhase14AdapterTest` 10).
- **New tests:** 26 (`CharacterPackLoaderTest` 7, `ConstrainedSpringTest` 5, `Stage4CharacterRendererTest` 10,
  `Stage4TransitionMetricsTest` 1, `Stage4PerformanceSimulationTest` 3).
- **High-jerk transitions:** `stage4 53x53: pairs=2809 highJerk=0 medianJerk=4524.1 p95Jerk=8490.3 maxJerk=11626.6 meanAmp=5.132`
  → **0 / 2,809** (53×53), mean pose amplitude 5.132 preserved.
- **Lip-sync:** `lipsync: samples=2862 losses=0 renderedSpeechFrames=53` → **0 losses** across 2,862 speech samples in all 53 actions + emergency override.
- **Mesh health:** 0 inversions; Itako area ratios 0.892..1.115 (2 h run) / Aurora 0.965..1.072 (30 min run); foot
  drift 0.000000 px Itako, 0.000004 px Aurora (both ≤1 px).
- **Bangs:** 1 pass per frame both packs (no V2 triple-ghost).
- **Ears:** Itako 2 articulated ear meshes; Aurora 0 meshes (earless pack handled).
- **Compatibility:** Itako 53/53 direct, 0 unresolved; Aurora 10 direct / 43 fallback / 0 unresolved
  (`ANIMATION_COMPATIBILITY_MATRIX.csv`).
- **Build:** lint **0 errors / 41 warnings**; debug APK **114,868,657 bytes**,
  SHA-256 `06f91bd9b4722d3e7ee6dcd7bbbe8fbe11af73535bf5045e8053573b45182764`.

## 4. Long-horizon JVM performance (`PERFORMANCE_REPORT.md`)

```
PERF 30m-small-pack pack=aurora_pixel frames=108000 virtualSec=1800 elapsedMs=946.8 msPerFrame=0.0088 triangles=3456000 inversions=0 maxFootDrift=0.000004 area=[0.965,1.072] finite=true saveBalance=0 finalTime=1800.000 heapAfterMB=6.5
PERF 30m pack=itako frames=108000 virtualSec=1800 elapsedMs=892.7 msPerFrame=0.0083 triangles=5184000 inversions=0 maxFootDrift=0.000000 area=[0.898,1.115] finite=true saveBalance=0 finalTime=1800.000 heapAfterMB=6.5
PERF 2h pack=itako frames=432000 virtualSec=7200 elapsedMs=3455.6 msPerFrame=0.0080 triangles=20736000 inversions=0 maxFootDrift=0.000000 area=[0.892,1.115] finite=true saveBalance=0 finalTime=7200.000 heapAfterMB=6.5
```

JVM/mock-adapter CPU simulation only (60 FPS, 108,000 frames / 30 min and 432,000 frames / 2 h), not Android
Canvas/Skia/device frame-rate measurement. All runs: 0 inversions, save/restore balance 0, finite coordinates,
heap ~6.5 MB after GC.

## 5. Failure-case coverage (`FAILURE_CASES.json`)

Covered on JVM: unknown/missing pack, invalid JSON, unsupported schema/renderer, ID mismatch, path traversal, hash
mismatch, missing files/textures, resolution/size/file-count limits, unknown required rig feature, invalid
fallback, unknown action, unknown expression, swap preserving cognition/memory, extreme-pose foot lock, bangs single
pass, earless pack, lip-sync under emergency/speech, soft emotion clamp, 53×53 jerk, loop wrap continuity, humor
accent, full-WebP mode, default-off/release-fail-closed flags. Android glue cases (decode failure, render exception,
runtime switch fallback) are compiled and code-reviewed but marked `compiled_only_not_run_on_device`.

## 6. Deliverables (all under `engawa/` unless noted)

Docs/specs/reports: `CHARACTER_PACK_SPEC.md`, `CHARACTER_PACK_SCHEMA.json`, `CHARACTER_RIG_ARCHITECTURE.md`,
`CHARACTER_PACK_CREATION_GUIDE.md`, `ASSET_REPLACEMENT_TEST_REPORT.md`, `STAGE4_ANDROID_INTEGRATION_REPORT.md`,
`ANIMATION_COMPATIBILITY_MATRIX.csv`, `PERFORMANCE_REPORT.md`, `UX_INTEGRATION_CONTRACT.md`, `FAILURE_CASES.json`,
`LICENSE_AUDIT.md`, `REPRODUCE.md` (new section prepended; prior Phase 10 content preserved), `FINAL_REPORT.md`,
`PROGRESS.md` (Phase 16 section appended), `RESEARCH_STATE.json` (new `character_animation_stage4` block added;
privacy phase data preserved), `README.md` (new character-pack/Stage 4 section).

Packs/assets: `app/src/main/assets/characters/itako/**` (103 textures + 4 JSON + LICENSE),
`app/src/main/assets/characters/aurora_pixel/**` (4 PNG + 4 JSON + LICENSE).

Code/tests: imported V2 sources + tests; new `CharacterPack*`, `PortableActionResolver`, `ConstrainedSpring`,
`AlphaDefringe`, `Stage4CharacterRenderer`, `AndroidCharacterCanvas`, `PortableCharacterController`; modified
`CharacterRigState`, `CanvasAdapter`, `CharacterAnimationFlags`, `WebpMascot`, `MuseOverlay`,
`CharacterAnimationPhase14AdapterTest`; new tests listed above.

Tools: `tools/character_pack/{build_packs.py, validate_pack.py, rehash_pack.py, generate_compat_matrix.py,
editor.html, comparison_demo.html, README.md}`.

## 7. Limitations / not run

- No emulator instrumentation or real-device visual/frame-pacing verification (see section 2). The local emulator
  `emulator-5556` is shared with other sessions and was deliberately not touched.
- HTML tools were validated headlessly (Node syntax + DOM/canvas stubs; editor loaded the real Itako folder and
  checked all 107 hashes) rather than in a real GPU browser; no browser screenshots were captured.
- Release Gradle variant / AndroidTest APK were not built; release fail-closed flag logic is unit-tested.
- `AndroidCharacterCanvas.drawUniformBitmapMesh` is only a boundary/contract (the active mesh path is per-triangle
  clipped affine draws).
- Court/character terms for Itako remain non-commercial derivative terms (`LICENSE_AUDIT.md`); this is not legal advice.

## 8. Branch / repository state

- Base commit: `a30a2b817def9eb6842e1ba6017395c5aeff7b8b`.
- References used read-only: Stage 4 `4b6988a2e7729c2baf5d30d47ee335bb7a397134`, V2
  `90c312c0817293c8639f3531fbe79bbc617097be`, Phase 14 `9b9745e96f0a9539ba8987e569b0092eb11f888f`.
- Commit/push: this branch is pushed to `origin/feature/portable-character-animation` (no force push).

# Integration Handoff — Character Experience & Portable Animation

## 1. Branch & Base State

- **Feature Branch**: `feature/character-experience-and-portable-animation`
- **Base Commit**: `origin/main` @ `0aef4e9a86efe85d05f08396be54f376dc359e9d`
- **Direct Changes to `main`**: None (prohibited and honored).
- **Protected Subsystems Untouched (Zero Conflict Guarantee with Phase 16 Memory Fix Owner)**:
  - `Store.java` — **0 lines changed**
  - `NarrativeMemory.java` — **0 lines changed**
  - `PrivacySanitizer.java` — **0 lines changed**
  - `Ai.java` — **0 lines changed**
  - `app/build.gradle` — **0 lines changed**
  - `assets/engawa/*` & `assets/veranda/*` — **0 files changed**

## 2. Module Map Added / Updated

| Package / Directory | Purpose | Default Runtime Impact |
|---|---|---|
| `dev.engawa.anim.*` | Stage 4 + V2 physics kernel (`ConstrainedSpring`, `MeshDeformer`, `CharacterRigState`, `EmotionDynamics`, `HumorRoutines`, `MotionHash`, `Action53Bridge`, `CanvasAdapter`) | **OFF by default** (developer opt-in only) |
| `dev.engawa.character.*` | Portable character foundation (`PortableCharacterPack`, `CharacterRig`, `AnimationResolver`, `CharacterRenderer`, `PackValidator`, `NonverbalHumorContract`) | **OFF by default** until V2 flag enabled or `mountPortableHost()` called |
| `dev.muse.plus.AndroidCanvasAdapter` & `PortableCharacterHost` | Android `Canvas.drawBitmapMesh` bridge + drawable host + feathered `S4-RES-01` back-hair mask | **OFF by default**; instant rollback via `Veranda.rollbackToLegacyArt()` |
| `dev.muse.plus.TimeTheme`, `VerandaEnvironment`, `OnboardingState/View`, `VerandaTutorial`, `SpeechBubbleStyle/View`, `SpeechExpressionDirector` | Issue #5 UX improvements (veranda environment, 5 time palettes, 6-step onboarding, contextual tutorial, accessible speech bubbles) | **Active** (inherits Issue #5 adopted UX design; 0 new normal user settings) |
| `dev.muse.plus.MainActivity` & `Veranda` | Developer-only V2 animation switches (`developerSettings()`) + optional `PortableCharacterHost` mount hook + theme sync | Release build fails closed to `LEGACY` animation engine |
| `tools/validate_character_pack.py` + `CHARACTER_PACK_SCHEMA.json` + `tools/portable_pack/hikari_minimal_cc0.zip` | Creator CLI validator, JSON Schema, and CC0 sample character pack | Offline tooling & verification assets |

## 3. Verification & Regression Status

- **JVM Unit Tests (`:app:testDebugUnitTest`)**: **708 / 708 PASSED** (`0` failures, `0` errors, `0` skipped; preserves all 645 baseline tests + 63 new/integrated tests).
- **Lint (`:app:lintDebug`)**: **0 errors**.
- **Builds**: `:app:assembleDebug`, `:app:assembleDebugAndroidTest`, `:app:compileReleaseJavaWithJavac` — **ALL PASS**.
- **Android 15 Emulator Device Tests**:
  - `CharacterExperienceTenScenariosDeviceTest`: **PASS** (10/10 scenarios + Stage 4 mesh + Hikari swap).
  - Core Regression Suite (`ActivityTest`, `OverlayTest`, `ConsentDeviceTest`, `CharacterPackTest`, `EmbodiedBodyDeviceTest`, `StopGateDeviceTest`, `Phase14DeviceTest`, `Phase15DeletionRestartDeviceTest`): **18 / 18 PASS (0 new regressions)**.
  - **Pre-existing Issue #21 Android CI Regressions (5 failures on `0aef4e9` in `StoreTest`, `NarrativeTest`, `Phase11MemoryStage2DeviceTest`)**: Strictly outside this task's scope and owned by the Phase 16 memory fix track. Because `Store.java` and `NarrativeMemory.java` were not touched, merging Phase 16 memory fixes and this branch will have **zero merge conflicts** in storage/memory layers.

## 4. Recommended Merge & Rollout Procedure

1. Merge Phase 16 memory fixes into `main` (or rebase this branch onto Phase 16 once merged — zero overlapping files in `Store` / `NarrativeMemory`).
2. Keep `CharacterAnimationFlags` **DEFAULT OFF** (`LEGACY`) during initial rollout; test Stage 4 Portable Mesh Rig on physical **Motorola edge 40** hardware via Debug developer settings (`設定` → 開発者設定).
3. Collect real human A/B scores using `HUMAN_AB_EVALUATION.html` and commission original artwork for the 3 flagged humor expressions (`SMUG_PROUD`, `SILENT_TSUKKOMI`, `SHY_COVERUP`) before promoting Stage 4 Mesh Rig to default-ON.
4. Any issue in the new engine can be mitigated in 1 step with `Veranda.rollbackToLegacyArt()` or disabling the developer flag.

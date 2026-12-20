# Performance, Memory, & Power Report (Phase 7)

## 1. Strict Environment Separation

Measurements below are separated into three distinct columns and **never conflated**:
1. **Host JVM Benchmark** — Windows x86_64 JDK 17 (`PortableCharacterAndStage4Test.hostJvmBenchmarkPortableMeshRig10000FramesNormalAndLowPower`, headless `RecordingCanvas`, 10,000 frames).
2. **Android 15 Emulator** — `MuseCI10` (`android-35` x86_64, `1080×2400 @ 420dpi`, software SwiftShader Vulkan/Canvas, measured in `CharacterExperienceTenScenariosDeviceTest` and `BEFORE_SCREENSHOTS/baseline_metrics.txt`).
3. **Physical Target Device (Motorola edge 40)** — **NOT MEASURED** in this workspace (hardware unavailable).

## 2. Rendering & Frame-Time Benchmarks

| Subsystem / Metric | Host JVM (10,000 frames) | Android 15 Emulator (SwiftShader Software Canvas) | Physical Motorola edge 40 |
|---|---|---|---|
| **Stage 4 Portable Mesh Rig (`MeshRigRenderer` + `AndroidCanvasAdapter`, 512×512 Itako)** | **8.03 µs/frame** (physics + mesh vertex build) | **6.486 ms mean** / **7.544 ms p95** (60 frames, real `Canvas.drawBitmapMesh` on ARGB_8888) | **Not measured** (expected faster on hardware GPU, must verify on device) |
| **Stage 4 Mesh Rig — Low-Power Mode** | **4.42 µs/frame** (-45% compute) | Cadence throttled + 55% amplitude via `CharacterRigState.lowPower` & `RuntimeBudget` | **Not measured** |
| **Baseline Veranda Scene Draw (`0aef4e9` before)** | N/A | **32.866 ms mean** / **36.986 ms p95** (1080×1920 software draw) | **Not measured** |
| **Frame Drop Analysis (Stage 4 Mesh @ 60 fps = 16.67 ms budget)** | `0 / 10,000` over budget | `0 / 60` over 16.67 ms (`p95 = 7.544 ms < 16.67 ms`) | **Not measured** |
| **Per-Frame Heap Allocation (Mesh Rig Loop)** | `0` vertex array allocations (reused `float[]` buffers) | `0` per-frame `Bitmap` or `Paint` allocations in `AndroidCanvasAdapter` | Same code path |

## 3. Memory & APK Size Footprint

| Metric | Value | Notes |
|---|---|---|
| **Debug APK Size (`app-debug.apk`)** | **109,197,224 bytes** (`104.14 MB`) | SHA-256: `E41F5A71D7E97D69231B1A1AB9B9845A07FE580BBDA855B1C5F1F27DBF5D89EE` |
| **APK Size Delta vs. Veranda-UX Build (`109,125,088 B`)** | **+72,136 bytes (+70.4 KB)** | Includes entire Stage 4 + Portable Character Engine + Hikari CC0 sample pack assets |
| **App Total PSS across all 10 Scenarios (Android 15 Emulator)** | **109,660 KB** (`107.09 MB`) | Measured via `Debug.getPss()` after running onboarding, all themes, Stage 4 mesh, and Hikari swap |
| **Stage 4 Itako Offscreen Part Bitmap Cache** | **16,573 KB** (`16.18 MB`) | Freed immediately upon `PortableCharacterHost.release()` or `Veranda.rollbackToLegacyArt()` |
| **Hikari CC0 (640×800) Swapped Bitmap Cache** | **14,000 KB** (`13.67 MB`) | Freed immediately upon swap/rollback |

## 4. Low-Power, Backgrounding, & RuntimeBudget Behavior

- **Screen-Off / Background Stop**: `VerandaScene` cancels its frame runnable in `onVisibilityChanged` and `onDetachedFromWindow`; `PortableCharacterHost.setPaused(true)` freezes spring integration and redraws cleanly until resumed.
- **Low-Power Mode**: Reduces veranda ambient particle count and frame rate, reduces `CharacterRigState` secondary oscillation amplitude (`powerScale = 0.55f`), and respects `RuntimeBudget` frame budgets so OCR, ASR, and companion policies are never starved.
- **Zero Background Network / API Cost**: `0` network calls triggered by veranda rendering, animation physics, or speech bubble presentation.

## 5. Unmeasured Hardware Verification Items (Honest Disclosure)

The following items **cannot** be claimed as verified without a physical Motorola edge 40:
- Real GPU-accelerated `HardwareCanvas` frame time & jank stats (`dumpsys gfxinfo framestats`) on MediaTek Dimensity 8020.
- 30+ minute continuous foreground/overlay thermal and battery-mAh drain.
- Real-game GPU contention alongside 3D mobile games.

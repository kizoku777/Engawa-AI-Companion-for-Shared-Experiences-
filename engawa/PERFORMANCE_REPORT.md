# Performance Report

**Measurement class: JVM CPU simulation with an allocation-free counting `CanvasAdapter`.** This is a proxy for
rig physics + Stage 4 Java geometry/telemetry only. It does **not** measure Android `BitmapFactory` decode,
`Canvas.drawBitmap`/`clipPath`/`Matrix` rasterization, GPU/Skia frame time, emulator timing or battery. No emulator or
real-device benchmark was run in this task.

## 1. Test setup

- Test: `Stage4PerformanceSimulationTest` (`engawa/app/src/test/java/dev/engawa/anim/Stage4PerformanceSimulationTest.java`).
- 60 FPS fixed step; every frame: `rig.step(1/60)` + `Stage4CharacterRenderer.render(countingCanvas, rig, expr, 512, 512)`.
- Workload mixes all 53 legacy actions (switching every 83 frames), 10 emotions (every 151 frames), 10 expressions
  (every 47 frames), periodic humor routine (`idea_spark`, every 227 frames), speech bursts (96 of every 240 frames
  with talk 0.35..0.90), blink enabled in rig.
- `CountingCanvas` implements the full `CanvasAdapter` contract (counts calls, checks every coordinate finite, no
  retained lists) so memory stays bounded.
- Environment: Windows, OpenJDK 17 (`C:\Program Files\Microsoft\jdk-17.0.20.101-hotspot`), Gradle `--offline`, JVM
  unit-test runner. Timings are single-run wall clock on this machine and vary with CPU load/JIT warm-up.

## 2. Results (measured run)

| Scenario | Pack | Frames | Virtual time | Elapsed (ms) | ms / frame | Triangles drawn | Inversions | Max foot drift (px) | Area ratio [min, max] | Heap after GC (MB) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: |
| 30 min | `itako` | 108,000 | 1,800 s | 892.7 | 0.0083 | 5,184,000 | 0 | 0.000000 | [0.898, 1.115] | 6.5 |
| 30 min | `aurora_pixel` | 108,000 | 1,800 s | 946.8 | 0.0088 | 3,456,000 | 0 | 0.000004 | [0.965, 1.072] | 6.5 |
| 2 h | `itako` | 432,000 | 7,200 s | 3,455.6 | 0.0080 | 20,736,000 | 0 | 0.000000 | [0.892, 1.115] | 6.5 |

These are the numbers from the final verification run (`final-gradle.log` / XML system-out). An earlier run of the
same tests gave 0.0052–0.0073 ms/frame (heap 6.3 MB); JVM wall-clock varies with machine load and JIT order. Raw log
lines from the final run:

```
PERF 30m-small-pack pack=aurora_pixel frames=108000 virtualSec=1800 elapsedMs=946.8 msPerFrame=0.0088 triangles=3456000 inversions=0 maxFootDrift=0.000004 area=[0.965,1.072] finite=true saveBalance=0 finalTime=1800.000 heapAfterMB=6.5
PERF 30m pack=itako frames=108000 virtualSec=1800 elapsedMs=892.7 msPerFrame=0.0083 triangles=5184000 inversions=0 maxFootDrift=0.000000 area=[0.898,1.115] finite=true saveBalance=0 finalTime=1800.000 heapAfterMB=6.5
PERF 2h pack=itako frames=432000 virtualSec=7200 elapsedMs=3455.6 msPerFrame=0.0080 triangles=20736000 inversions=0 maxFootDrift=0.000000 area=[0.892,1.115] finite=true saveBalance=0 finalTime=7200.000 heapAfterMB=6.5
```

Notes:

- Itako draws 48 textured triangles/frame (32 torso + 16 ear); Aurora draws 32/frame (no ears). 108,000 × 48 =
  5,184,000 and 432,000 × 48 = 20,736,000; 108,000 × 32 = 3,456,000.
- `saveBalance=0` means the adapter's save/restore count returned to zero at the end of every frame.
- `finite=true` means no NaN/Infinity reached any draw call; `finalTime` matches the virtual duration exactly.
- Area ratios stay inside the healthy band (0.892..1.115 Itako; 0.965..1.072 Aurora); 0 mesh inversions across
  648,000 total simulated frames.
- The 2 h run's lower ms/frame reflects JIT warm-up from the earlier 30 min run, not lower work per frame.

## 3. Interpretation

- JVM geometry/physics cost is ~0.008–0.009 ms per frame (on this machine), far below a 16.67 ms 60 FPS budget;
  the assertions only require `< 16.67 ms/frame` to catch pathological regressions. The dominant cost on a real
  Android device will be bitmap decode/cache, `clipPath + setPolyToPoly` rasterization per triangle
  (`AndroidCharacterCanvas.drawTexturedTriangle`, 48 triangles/frame for Itako), and UI compositing — none of these
  were measured on-device.
- `AndroidCharacterCanvas` bounds texture memory via an `LruCache` with a 16 MB budget and defringes the default
  texture once at load. `PortableCharacterController` runs at 60 or 33 ms intervals (`setMaxFps`, `setLowPower`);
  `WebpMascot` reschedules with `Math.max(16L, portable.frameIntervalMs())`.
- The optional `Canvas.drawBitmapMesh` whole-bitmap path (`drawUniformBitmapMesh`) was only boundary-tested, not
  benchmarked as a replacement for the per-triangle torso mesh.

## 4. Reproduce

```powershell
cd engawa
$env:JAVA_HOME = "C:\Program Files\Microsoft\jdk-17.0.20.101-hotspot"
$env:ANDROID_HOME = "C:\Users\junca\AppData\Local\Android\Sdk"
.\gradlew.bat --offline testDebugUnitTest --tests dev.engawa.anim.Stage4PerformanceSimulationTest
# read app\build\test-results\testDebugUnitTest\TEST-dev.engawa.anim.Stage4PerformanceSimulationTest.xml (system-out)
```

## 5. Not measured / future device work

- Emulator/real-device frame pacing, jank, thermals, battery, and hardware Canvas/Skia timing.
- Real `BitmapFactory` WebP decode time and first-frame latency for the 103-texture Itako pack.
- Memory of decoded bitmaps on device (LruCache 16 MB cap is a design bound, not a measured RSS result).

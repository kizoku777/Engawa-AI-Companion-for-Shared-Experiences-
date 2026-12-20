# Reproducibility Guide (`feature/character-experience-and-portable-animation`)

All verification runs require **0 paid API calls** and **0 Colab GPU usage**.

## 1. Environment Prerequisites

- **JDK**: 17 (verified on Microsoft OpenJDK 17.0.20.1 LTS)
- **Android SDK**: API 35 (`android-35`, build-tools `35.0.0`, `adb`, `emulator`)
- **Python**: 3.10+ (stdlib only for pack validation; Pillow optional for demo GIF regeneration)

Set environment variables (Windows PowerShell 5.1):
```powershell
$env:ANDROID_HOME = "C:\Users\junca\AppData\Local\Android\Sdk"
$env:ANDROID_SDK_ROOT = "C:\Users\junca\AppData\Local\Android\Sdk"
```

## 2. Build, 708 JVM Tests, Lint, and Release Compile

```powershell
Set-Location engawa
.\gradlew.bat --offline --no-daemon :app:testDebugUnitTest :app:lintDebug :app:assembleDebug :app:assembleDebugAndroidTest :app:compileReleaseJavaWithJavac
```

Expected results:
- `:app:testDebugUnitTest`: **708 tests, 0 failures, 0 errors, 0 skipped** (includes `HOST_JVM_MESH_BENCH` printout in `TEST-dev.engawa.character.PortableCharacterAndStage4Test.xml`).
- `:app:lintDebug`: **0 errors**.
- Outputs:
  - `app/build/outputs/apk/debug/app-debug.apk`
  - `app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk`

## 3. Validate Portable Character Pack via CLI

```powershell
python engawa\tools\validate_character_pack.py engawa\tools\portable_pack\hikari_minimal_cc0.zip
python engawa\tools\validate_character_pack.py engawa\tools\portable_pack\sample_packs\hikari_minimal
```

Expected output: `[PASS] ... entries=6, bytes=31734` (`0` errors; 2 informational warnings for ear-free / no `back_hair`).

## 4. Android 15 Emulator 10-Scenario Real-Render & Regression Verification

Start a dedicated Android 15 emulator on port `5584`:
```powershell
& "$env:ANDROID_HOME\emulator\emulator.exe" -avd MuseCI10 -port 5584 -no-window -no-audio -no-boot-anim -gpu swiftshader_indirect -no-snapshot-save
```

Once `sys.boot_completed` equals `1`:
```powershell
$adb = "$env:ANDROID_HOME\platform-tools\adb.exe"
& $adb -s emulator-5584 shell wm size 1080x2400
& $adb -s emulator-5584 shell wm density 420
& $adb -s emulator-5584 install -r -t engawa\app\build\outputs\apk\debug\app-debug.apk
& $adb -s emulator-5584 install -r -t engawa\app\build\outputs\apk\androidTest\debug\app-debug-androidTest.apk

# Run all 10 UX scenarios + Stage 4 Mesh benchmark + Hikari CC0 swap
& $adb -s emulator-5584 shell am instrument -w -e class dev.muse.plus.CharacterExperienceTenScenariosDeviceTest dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner

# Pull screenshots & metrics
& $adb -s emulator-5584 pull /sdcard/Android/data/dev.muse.plus/files/ux_scenarios10/. engawa\SCENARIO_SCREENSHOTS

# Run core Android regression suite (18 tests)
& $adb -s emulator-5584 shell am instrument -w -e class "dev.muse.plus.ActivityTest,dev.muse.plus.OverlayTest,dev.muse.plus.ConsentDeviceTest,dev.muse.plus.CharacterPackTest,dev.muse.plus.EmbodiedBodyDeviceTest,dev.muse.plus.StopGateDeviceTest,dev.muse.plus.Phase14DeviceTest,dev.muse.plus.Phase15DeletionRestartDeviceTest" dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner

# Shut down cleanly
& $adb -s emulator-5584 emu kill
```

## 5. Run Local Blind Human A/B Evaluation

Open `engawa/HUMAN_AB_EVALUATION.html` in any web browser (works fully offline), complete the 5 blind pairs, and export `engawa_human_ab_<evaluatorId>.json`.

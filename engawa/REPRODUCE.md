# Reproduce — Phase 17 Final Integration & Character Experience QA (2026-12-20)

Branch: `integration/unified-engawa-experience` (merged with `origin/main` `2c83d36`).
All commands below run offline on Windows PowerShell 5.1 with JDK 17 + Android SDK 35 + Gradle 8.10.2 (0 paid API calls, 0 GPU training).

## P17-1. Full JVM tests, Lint, Debug/AndroidTest APKs, Release Java compile

```powershell
$env:ANDROID_HOME = "$env:LOCALAPPDATA\Android\Sdk"
Set-Location engawa
.\gradlew.bat --offline --no-daemon --max-workers=2 :app:testDebugUnitTest :app:lintDebug :app:assembleDebug :app:assembleDebugAndroidTest :app:compileReleaseJavaWithJavac
```

Expected: **142 JVM suites / 763 tests / 0 failures / 0 errors / 0 skipped**, `lintDebug` **0 errors / 51 warnings**, `BUILD SUCCESSFUL`.

## P17-2. Build UTF-8 / API 35 Screen Fixture & Run Full Android 15 Regression

```powershell
Set-Location engawa\tests\screen-fixture
..\..\gradlew.bat --offline --no-daemon assembleDebug
$adb = "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe"
$serial = "emulator-5598"  # dedicated API 35 AVD (e.g. EngawaUnifiedQA)
& $adb -s $serial install -r "build\outputs\apk\debug\MuseFixture-debug.apk"
& $adb -s $serial install -r "..\..\app\build\outputs\apk\debug\app-debug.apk"
& $adb -s $serial install -r "..\..\app\build\outputs\apk\androidTest\debug\app-debug-androidTest.apk"
& $adb -s $serial shell "settings put global window_animation_scale 0; settings put global transition_animation_scale 0; settings put global animator_duration_scale 0"
& $adb -s $serial shell am instrument -w -e notClass dev.muse.plus.UpgradeFrom051Test -e rebindFixtureService true dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner
```

Expected: **`OK (81 tests)`** (0 failures, including `ScreenObservationTest` 4/4 and `Phase17AndroidCanvasVerificationDeviceTest`).

## P17-3. Real Android 15 Canvas Verification, 5 Co-Viewing Demos, UX Capture & Media Boards

```powershell
& $adb -s $serial shell am instrument -w -e class dev.muse.plus.Phase17AndroidCanvasVerificationDeviceTest -e engawaPhase17Demos true dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner
& $adb -s $serial shell am instrument -w -e class dev.muse.plus.UxAfterCaptureAndRegressionDeviceTest dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner
& $adb -s $serial pull /sdcard/Android/data/dev.muse.plus/files/phase17_android_canvas engawa\quality\phase17\raw_canvas
& $adb -s $serial pull /sdcard/Android/data/dev.muse.plus/files/phase17_demos engawa\quality\phase17\raw_demos
& $adb -s $serial pull /sdcard/Android/data/dev.muse.plus/files/ux_after engawa\quality\phase17\raw_ux
python engawa\quality\phase17\build_phase17_media.py
```

## P17-4. 30-Minute Real-Time Android 15 Canvas Stability Soak

```powershell
& $adb -s $serial shell am instrument -w -e class "dev.muse.plus.Phase17AndroidCanvasVerificationDeviceTest#soakRealAndroidCanvasStability" -e engawaPhase17Soak true -e engawaPhase17SoakMinutes 30 dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner
& $adb -s $serial pull /sdcard/Android/data/dev.muse.plus/files/phase17_soak/phase17_soak_metrics.json engawa\quality\phase17\phase17_soak_metrics.json
```

---

# Reproduce — Character Animation Stage 4 + Portable Character Packs (2026-12-20)

Branch: `feature/portable-character-animation` (worktree `portable-character-animation`, base
`a30a2b817def9eb6842e1ba6017395c5aeff7b8b` = `fix/phase14-privacy-persistence`). All commands below were run on
Windows/PowerShell unless marked optional. No paid API, GPU, force push, or new Gradle dependency is involved.

## 0. Environment

```powershell
$env:JAVA_HOME = "C:\Program Files\Microsoft\jdk-17.0.20.101-hotspot"
$env:ANDROID_HOME = "C:\Users\junca\AppData\Local\Android\Sdk"
$env:ANDROID_SDK_ROOT = $env:ANDROID_HOME
cd engawa
```

Optional: Python 3 + Pillow 13 only for regenerating packs with `build_packs.py`; Node 26 only if you want to rerun
the JS syntax checks of the local HTML tools. Android emulator and physical device are **not** required for the JVM/tool
steps below (and were not run for this branch; see section 6).

## 1. Rebuild packs (optional; deterministic)

```powershell
python -X utf8 tools/character_pack/build_packs.py
# itako: 103 textures, 53 legacy motions, 27 styles  (copies webp512 byte-for-byte; does not modify originals)
# aurora_pixel: 4 textures, 10 motions, no ears (original Pillow-generated PNGs)
```

`build_packs.py` rewrites `app/src/main/assets/characters/{itako,aurora_pixel}` and their hashes. Existing
`engawa/webp512` and `app/src/main/assets/engawa` are only read.

## 2. Validate packs, regenerate compatibility matrix

```powershell
python -X utf8 tools/character_pack/validate_pack.py app/src/main/assets/characters/itako
python -X utf8 tools/character_pack/validate_pack.py app/src/main/assets/characters/aurora_pixel
python -X utf8 tools/character_pack/generate_compat_matrix.py
```

Expected: both `validate_pack.py` calls print `OK ...` and exit 0; the matrix script reports
`itako: direct=53/53 fallback=0/53 unresolved=0` and `aurora_pixel: direct=10/53 fallback=43/53 unresolved=0`
(writes `ANIMATION_COMPATIBILITY_MATRIX.csv`).

Rehash a pack **copy** after material replacement: `python -X utf8 tools/character_pack/rehash_pack.py <copy_dir>`.

## 3. JVM tests

```powershell
Remove-Item -Recurse -Force app\build\test-results\testDebugUnitTest -ErrorAction SilentlyContinue
cmd /c "gradlew.bat --offline testDebugUnitTest > full-tests.log 2>&1"
# summarize XML results
python -X utf8 -c "from pathlib import Path; import xml.etree.ElementTree as ET; d=Path('app/build/test-results/testDebugUnitTest'); rs=[ET.parse(p).getroot() for p in d.glob('TEST-*.xml')]; print(len(rs),'suites',sum(int(r.get('tests')) for r in rs),'tests',sum(int(r.get('failures'))+int(r.get('errors')) for r in rs),'failures/errors')"
```

Expected: **133 suites / 712 tests / 0 failures / 0 errors / 0 skipped** (645 preserved privacy-fix base tests + 41 V2
tests + 26 new pack/Stage 4 tests = 67 animation tests; the 711 → 712 difference vs the earlier intermediate run is
`ConstrainedSpringTest.packSpringCoefficientsAreAppliedToConstrainedStage4Springs`). Targeted commands:

```powershell
cmd /c "gradlew.bat --offline testDebugUnitTest --tests dev.engawa.anim.* --tests dev.muse.plus.CharacterAnimationPhase14AdapterTest"
cmd /c "gradlew.bat --offline testDebugUnitTest --tests dev.engawa.anim.Stage4TransitionMetricsTest"
cmd /c "gradlew.bat --offline testDebugUnitTest --tests dev.engawa.anim.Stage4PerformanceSimulationTest"
```

Expected highlights in `app/build/test-results/testDebugUnitTest/TEST-dev.engawa.anim.*.xml` system-out:

- `stage4 53x53: pairs=2809 highJerk=0 medianJerk=4524.1 p95Jerk=8490.3 maxJerk=11626.6 meanAmp=5.132`
- `lipsync: samples=2862 losses=0 renderedSpeechFrames=53`
- three `PERF ...` lines (`30m`, `30m-small-pack`, `2h`; 0 inversions, 0 significant foot drift, area within bounds).

## 4. Lint and debug APK

```powershell
cmd /c "gradlew.bat --offline lintDebug assembleDebug > final-gradle.log 2>&1"
Get-Content final-gradle.log -Tail 25
Get-ChildItem app\build\outputs\apk\debug\*.apk | Select-Object Name,Length
```

Expected: `BUILD SUCCESSFUL`; lint/APK result recorded in `FINAL_REPORT.md` (exact lint warning counts and APK size
from the final run). Release Java compilation (`compileReleaseJavaWithJavac`) is optional and keeps flags
fail-closed via `BuildConfig.DEBUG`.

## 5. Local HTML tools

```powershell
# JS syntax check (optional; extract each <script> block to a .js file and run node --check)
# Editor: works directly from file://
start tools\character_pack\editor.html
#   -> Load pack folder (e.g. app\src\main\assets\characters\itako), drag joints, Download rig.json / manifest.json
# Comparison demo with real textures (same-origin relative files only):
python -m http.server 8765 --bind 127.0.0.1
#   -> open http://127.0.0.1:8765/tools/character_pack/comparison_demo.html
#   -> or open the HTML from file:// and use the built-in synthetic sample / folder picker
```

Editor validation on the real `itako` folder (run in this task via a Node DOM/canvas stub): 108 files loaded, 107
hashes checked / 0 mismatches, 0 errors / 0 warnings, 52 handles. Comparison demo synthetic smoke test: Stage 4 path
32 triangles / 0 inversions / 1 bangs pass / 0.00 px foot drift; Legacy path 3 bangs passes / 0.87 px foot drift at the
sampled pose.

## 6. Android emulator / physical device (NOT RUN in this task)

No exclusive emulator or physical device session was used; the shared `emulator-5556` from other work was not
touched. To verify manually later (debug build only):

1. Install `app/build/outputs/apk/debug/app-debug.apk` on an API 34+ emulator/device.
2. In a debug build only, set developer `SharedPreferences` (existing debug mechanism) on the app's store prefs:
   `characterAnimationV2=true`, `characterAnimationStage4=true`, `characterAnimationPortablePack=true`, optionally
   `characterPackId=aurora_pixel` (default `itako`). With all false/absent (the shipped default), verify the legacy
   mascot renders unchanged.
3. Start「一緒に過ごす」, check mascot renders, feet stay planted, ears (Itako) articulate, speech opens the mouth while
   talking, no crash when toggling a broken/missing `characterPackId` (should keep last-good or legacy).
4. Try `characterPackId=aurora_pixel`: expect 256×384 pixel-style art, no ears, round mouth, different bubble anchor.
5. Run `gradlew --offline connectedDebugAndroidTest` or a dedicated AVD for instrumentation if available, and record
   device model/API/locale/results. These steps were not executed here, so they are listed as unverified.

## 7. Constraints check

- Base/refs used read-only: `a30a2b8` base, `4b6988a` Stage 4, `90c312c` V2, `9b9745e` Phase 14 reference.
- No modifications to `main`, research branches/tags, other worktrees, or UX/veranda branches; no force push.
- 0 paid API calls, no GPU, 0 new user settings, 0 new external dependencies, existing artwork untouched.

---

# Phase 10 再現手順

ブランチ `feature/phase10-integrated-companion`、アプリコードの検証済みコミットは `10dacab`
（端末トライアル・追加テストは `828cc70`、文書コミットはその後）。以下のコマンドは Windows + PowerShell で
実行した実測手順に基づく。Linux/macOS（GitHub Actions）ではパス区切りと `gradlew` の `.bat` を除いて同じ。

## 0. 前提

- JDK 17（`JAVA_HOME`）、Android SDK（`ANDROID_HOME=C:\Users\junca\AppData\Local\Android\Sdk`、API 35、
  build-tools 35.0.0、platform-tools、emulator、system-image `system-images;android-35;default;x86_64`）。
- リポジトリのパスに非 ASCII 文字が含まれるため、ASCII のジャンクションを作って実行した:
  `cmd /c mklink /J C:\Users\junca\AppData\Local\Temp\opencode\engawa-phase10\engawa "<repo>\engawa"`。
  `engawa/local.properties` に `sdk.dir=C\:\\Users\\junca\\AppData\\Local\\Android\\Sdk`、
  `~/.gradle/gradle.properties` に `android.overridePathCheck=true`。
- 依存はオフラインキャッシュ済みのため Gradle は `--offline` で実行した（`sherpa-onnx-1.12.14.aar` と
  TFLite 2.16.1 AAR は Gradle キャッシュに固定 SHA-256 で検証済み）。
- 以下の作業ディレクトリは特に断りがない限り `engawa/`（ジャンクション先）。

## 1. JVM テスト（471 件）

```powershell
cd C:\Users\junca\AppData\Local\Temp\opencode\engawa-phase10\engawa
$env:ANDROID_HOME = "C:\Users\junca\AppData\Local\Android\Sdk"
.\gradlew.bat --stop
Remove-Item -Recurse -Force app\build\test-results\testDebugUnitTest -ErrorAction SilentlyContinue
.\gradlew.bat --offline :app:testDebugUnitTest --console=plain --no-daemon
# 結果集計（TEST-*.xml の tests / failures / errors）
Get-ChildItem app\build\test-results\testDebugUnitTest\TEST-*.xml | ForEach-Object {
  [xml]$x = Get-Content -Raw -Encoding UTF8 $_.FullName
  "{0}: tests={1} failures={2} errors={3}" -f $_.Name, $x.testsuite.tests, $x.testsuite.failures, $x.testsuite.errors
}
```

期待値: **93 スイート / 471 テスト / 失敗 0 / エラー 0**。Phase 10 追加分:
`Phase10RegressionTest`(14), `EpisodicEngineJVMTest`(11), `MemoryMigrationTest`(4), `PersonalityGuardTest`(7),
`Stage7JudgementHgbTest`(6), `TimelineProfileTest`(6), `Stage7AdoptionPolicyTest`(2), `RuntimeOptimizationTest`(4),
`Phase10E2ETest`(11), `Phase10CoViewingDiagnosticsTest`(1), `Phase10LongHorizonTest`(3)。

個別実行の例: `.\gradlew.bat --offline :app:testDebugUnitTest --tests dev.muse.plus.Phase10LongHorizonTest --console=plain --no-daemon`

### 1.1 Phase 9 の 31 分発言 1 回の原因診断（仮想時間・JVM）

```powershell
.\gradlew.bat --offline :app:testDebugUnitTest --tests dev.muse.plus.Phase10CoViewingDiagnosticsTest --console=plain --no-daemon
```

`app/build/test-results/testDebugUnitTest/TEST-dev.muse.plus.Phase10CoViewingDiagnosticsTest.xml` の
`system-out` に `coving_diag frames=620 ... speechCandidates=1 spoken=1 adjusted=0 audioEchoGuardUses=0 ...` と
唯一の発言フレーム（f=132 読書/第4章 灯台の秘密, `CHAT_DELIVERED`）が出力される。

## 2. Android 15 エミュレーターの準備

```powershell
$sdk = "C:\Users\junca\AppData\Local\Android\Sdk"
$adb = "$sdk\platform-tools\adb.exe"
# 新規 AVD（CI と同じ system-image・既定デバイス。解像度 320x640 / density 160）
"no" | & "$sdk\cmdline-tools\latest\bin\avdmanager.bat" create avd --name MuseCI10 `
  --package "system-images;android-35;default;x86_64" --force
& "$sdk\emulator\emulator.exe" -avd MuseCI10 -port 5556 -no-window -gpu swiftshader_indirect `
  -no-snapshot -no-audio -no-boot-anim -memory 2560
# 別シェルで起動待ち（sys.boot_completed=1）
& $adb -s emulator-5556 shell "settings put system screen_off_timeout 2147483647; settings put global stay_on_while_plugged_in 1; input keyevent KEYCODE_WAKEUP; wm dismiss-keyguard"
```

> 既存の `EngawaP7` AVD（1080x2400）ではフィクスチャの `controls` 画面がタイトルバーに隠れるため、
> CI と同じ新規 AVD（320x640）を使う。エミュレーターは x86_64（WHPX）。TFLite XNNPACK はエミュレーターで
> 無効化される（`YamNet.interpreterOptions()`）。

## 3. ビルド・インストール・端末テスト

```powershell
$base = "C:\Users\junca\AppData\Local\Temp\opencode\engawa-phase10\engawa"
.\gradlew.bat --offline :app:assembleDebug :app:assembleDebugAndroidTest :app:lintDebug --console=plain --no-daemon
# フィクスチャ（Reader）をビルド
.\gradlew.bat --offline -p tests\screen-fixture assembleDebug --console=plain --no-daemon
$adb install -r -t "$base\app\build\outputs\apk\debug\app-debug.apk"
$adb install -r -t "$base\app\build\outputs\apk\androidTest\debug\app-debug-androidTest.apk"
$adb install -r -t "$base\tests\screen-fixture\build\outputs\apk\debug\MuseFixture-debug.apk"
$adb shell settings put secure enabled_accessibility_services "dev.muse.plus/dev.muse.plus.ScreenAccess"
$adb shell settings put secure accessibility_enabled 1
# 全端末テスト（UpgradeFrom051Test は 0.5.1-preview APK が必要なため CI ジョブで実行）
$adb shell am instrument -w -r -e rebindFixtureService true -e notClass dev.muse.plus.UpgradeFrom051Test `
  dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner
```

期待値（新規 AVD・PCM なし）: **OK (54 tests)**（48 成功 + 引数/モデル依存 6 スキップ、失敗 0）。
`Phase10EndToEndTrialDeviceTest` は `engawaTrial=true` が無いためスキップされる。

Phase 10 だけを個別に回す例:

```powershell
$adb shell am instrument -w -r -e rebindFixtureService true -e class `
  "dev.muse.plus.Phase10LongHorizonDeviceTest,dev.muse.plus.Phase10MemoryDeviceTest,dev.muse.plus.Phase10PersonalityDeviceTest,dev.muse.plus.Phase10AutonomousDeviceTest" `
  dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner
```

### 3.1 PCM / Silero VAD / SenseVoice / YAMNet モデルテスト

`ci/pcm-fixture.sh` と同じ固定 URL・固定 SHA-256 のファイルをダウンロードし、`/data/local/tmp/engawa-pcm/` へ
`tokens.txt`, `model.int8.onnx`, `ja.wav`, `yamnet.tflite`, `silero_vad.onnx` を push する。

```powershell
$adb push <dir>\tokens.txt /data/local/tmp/engawa-pcm/tokens.txt   # 他の 4 ファイルも同様
# SHA-256 期待値:
# 4d8b4a53282dc83ef04e3e7dbc4fbc98082e34e44ed798e16c3a0cdd4c584faf  yamnet.tflite
# c71f0ce00bec95b07744e116345e33d8cbbe08cef896382cf907bf4b51a2cd51  model.int8.onnx
# f449eb28dc567533d7fa59be34e2abca8784f771850c78a47fb731a31429a1dc  tokens.txt
# 460bd8dccb0d2a5f4e29c628f837be4082d13defc64c3fc21dd1b6bb0e119095  ja.wav
# 9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6  silero_vad.onnx
$adb shell pm clear dev.muse.plus   # PlaybackTest は SoundModel フォルダが無いことを前提にする
$adb shell am instrument -w -r -e engawaPcm true -e engawaVad true -e engawaAsrReal true `
  -e class "dev.muse.plus.PlaybackTest,dev.muse.plus.SileroVadDeviceTest,dev.muse.plus.AsrRealDecodeDeviceTest" `
  dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner
```

期待値: 4 テスト成功（`jniLoads`, `japanesePcmWithoutMicrophone`, `realModelLoadsInfersAndSeparatesSpeechFromSilence`,
`realSenseVoiceDecodeLatencyAndDrops`）。`PlaybackTest` は XNNPACK 無効のエミュレーターオプションで実行され
SIGSEGV しない。

## 4. 実時間トライアル（15 / 31 / 61 分）と仮想長期試験

```powershell
# 実時間トライアル（分を変えて 15, 31, 61 を順に実行。各回の前に pm clear で分離）
$adb shell pm clear dev.muse.plus
$adb shell am instrument -w -r -e engawaTrial true -e engawaTrialMinutes 15 `
  -e class "dev.muse.plus.Phase10EndToEndTrialDeviceTest" dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner
# 結果は logcat（EngawaPhase10 trial_progress / trial_final）と
# /sdcard/Download/engawa-phase7/trial_progress-*.txt, trial_final-*.txt に出力
$adb pull /sdcard/Download/engawa-phase7 <保存先>

# 仮想 8 時間 + 365 日（端末 SQLite、数秒で完了）
$adb shell am instrument -w -r -e class "dev.muse.plus.Phase10LongHorizonDeviceTest" `
  dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner
```

- `Phase10EndToEndTrialDeviceTest` は v3 エンジン（`perception_hygiene=true` + `PersonalityLayer(true,true)`）、
  `NarrativeMemory`/`NarrativeLink`、`CoViewingDirector`、`PerceptionPacket`、`CompanionMemory`（episodic 検索モード、
  Android SQLite）、`EventTimeline`（gzip JSONL）、`AdaptiveTurbo`、`RuntimeBudget` を 3 秒ごとに実時間で回す。
  モデルはオフライン計数モデルで API 0 回・$0。
- 期待する最終行の形式（実測は `END_TO_END_TEST_REPORT.md`）:
  `EngawaPhase10 trial_final device=... minutes=... elapsedMs=... frames=... memoryWrites=... recallHits=...
  timelineEvents=... timelineReloaded=... actualApiCalls=0 actualCostUsd=0.0 ...`

## 5. APK・署名・ハッシュ検証

```powershell
# ローカルビルド
.\gradlew.bat --offline :app:assembleDebug --console=plain --no-daemon
(Get-Item app\build\outputs\apk\debug\app-debug.apk).Length
(Get-FileHash app\build\outputs\apk\debug\app-debug.apk -Algorithm SHA256).Hash.ToLower()
& "C:\Users\junca\AppData\Local\Android\Sdk\build-tools\35.0.0\apksigner.bat" verify --verbose --print-certs `
  app\build\outputs\apk\debug\app-debug.apk

# GitHub Actions の検証済み APK 取得（run ID / artifact 名は読み替え）
gh run download <run-id> --repo kizoku777/Engawa-AI-Companion-for-Shared-Experiences- `
  -n "Engawa-0.6.0-dev-<sha>-debug" -D <dir>
```

検証済み APK の記録は `PHASE10_ANDROID_REPORT.md` §5。`release-signed-apk` はリポジトリ secrets 未登録のため
`SIGNING.md` の手順で継続署名鍵を登録するまでデバッグ署名（CI 実行ごとの一時鍵）のみ。

## 6. 独立品質評価ラボの再実行

`Engawa-quality-lab` リポジトリの作業ツリーを変更しないため、`independent-quality-lab` 一式を**同一 Git リポジトリの
すぐ下**（例: `<Engawa-phase10>\quality-lab-copy\independent-quality-lab`）へコピーして実行し、終了後にコピーを削除した
（ランナーは `independent-quality-lab` の 2 階層上を対象 Git リポジトリとみなすため）。

```powershell
# worktree を汚さないようコピーして実行（<repo> は feature/phase10-integrated-companion をチェックアウトしたリポジトリ）
Copy-Item -Recurse "<Engawa-quality-lab>\research\independent-quality-lab" "<repo>\quality-lab-copy\independent-quality-lab"
cd "<repo>\quality-lab-copy\independent-quality-lab"
python BENCHMARK_RUNNER\run_benchmark.py --new-ref feature/phase10-integrated-companion `
  --phase10-ref feature/phase10-integrated-companion --workdir "$env:TEMP\qlab-p10-work"
# 自己テスト
python BENCHMARK_RUNNER\tests\run_tests.py
```

出力（`results/evaluation_results.json`, `FAILURE_CASES.json`, `REGRESSION_REPORT.md`, `PRIVACY_TEST_REPORT.md`,
`MODEL_COMPARISON.csv` 等）を確認後、`<repo>\quality-lab-copy` を削除する。結果の要約は
`END_TO_END_TEST_REPORT.md`。

## 7. CI（GitHub Actions）

- `.github/workflows/engawa-android.yml` が `feature/**` への push で `debug-apk`（JVM テスト + lint + assemble）、
  `android-tests`（Android 15 エミュレーター）、`upgrade-from-051`（0.5.1-preview からの上書き・アンインストール・
  インポート）、`release-signed-apk` を実行する。
- 検証済み実行: run `50445664649`（commit `10dacab`、2026-12-19T04:52:36Z〜04:58:12Z、全 4 ジョブ success）。
  テスト結果: JVM 467 件成功、Android 48 成功 + 6 スキップ（失敗 0）。
- workflow_dispatch（モデル付き全端末テスト）は `engawaPcm=true / engawaVad=true / engawaAsrReal=true` を付けて
  `ci/run-android-tests.sh` を実行する（Phase 8 の run `50283897445` と同条件。Phase 10 ではローカルで
  同等の PCM テストを実行済み）。


---

## 8. Phase 15 Immersive Veranda UX 再現手順（`feature/immersive-veranda-ux`）

基点コミット `a30a2b817def9eb6842e1ba6017395c5aeff7b8b` 上の独立 worktree で実行した手順。

### 8.1 JVM 単体テスト・Lint・ビルド（有料 API 0 回・オフライン）

```powershell
cd <worktree>\engawa
$env:ANDROID_HOME = "C:\Users\junca\AppData\Local\Android\Sdk"
$env:ANDROID_SDK_ROOT = "C:\Users\junca\AppData\Local\Android\Sdk"
.\gradlew.bat --offline --no-daemon :app:testDebugUnitTest :app:lintDebug :app:assembleDebug :app:assembleDebugAndroidTest :app:compileReleaseJavaWithJavac
```

期待値:
- JVM 単体テスト: **124 クラス / 660 テスト / 0 失敗 / 0 エラー / 0 スキップ**（既存 645 + 新規 `ImmersiveVerandaUxTest` 15）
- `lintDebug`: **0 エラー**
- `assembleDebug` / `assembleDebugAndroidTest` / `compileReleaseJavaWithJavac`: すべて成功

### 8.2 専用 Android 15 エミュレーター検証・改善後スクリーンショット撮影

```powershell
$sdk = "C:\Users\junca\AppData\Local\Android\Sdk"
$adb = "$sdk\platform-tools\adb.exe"
& "$sdk\emulator\emulator.exe" -avd MuseCI10 -port 5584 -no-window -no-audio -no-boot-anim -gpu swiftshader_indirect -no-snapshot-save
# 起動後（sys.boot_completed=1）
& $adb -s emulator-5584 shell wm size 1080x2400
& $adb -s emulator-5584 shell wm density 420
& $adb -s emulator-5584 install -r app\build\outputs\apk\debug\app-debug.apk
& $adb -s emulator-5584 install -r app\build\outputs\apk\androidTest\debug\app-debug-androidTest.apk

# 新規 UX 検証・29 枚スクリーンショット＆動画フレーム撮影
& $adb -s emulator-5584 shell am instrument -w -e class dev.muse.plus.UxAfterCaptureAndRegressionDeviceTest dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner

# 既存回帰テスト（Activity / Overlay / Consent / Store / Phase14）
& $adb -s emulator-5584 shell am instrument -w -e class "dev.muse.plus.ActivityTest,dev.muse.plus.OverlayTest,dev.muse.plus.ConsentDeviceTest,dev.muse.plus.StoreTest,dev.muse.plus.Phase14DeviceTest" dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner

# 結果取得
& $adb -s emulator-5584 pull /sdcard/Android/data/dev.muse.plus/files/ux_after/. AFTER_SCREENSHOTS\
& $adb -s emulator-5584 emu kill
```

期待値: `UxAfterCaptureAndRegressionDeviceTest` **1/1 PASS**、既存回帰 **11/11 PASS**（計 **12/12 PASS**）。

---

# Unified Engawa Experience — 再現手順（`integration/unified-engawa-experience`）

- 対象ブランチ: `integration/unified-engawa-experience`（基点 `origin/main` = `147f6db`、Phase 1 fix `3af672f` = `39e8cb0` の cherry-pick、統合コード `98c79a7`、採用 UX マージ `7a438dc`、視覚修復マージ `f2f5154`）
- 制約: **有料 API 呼び出し 0 回**、GPU 学習なし、新規 Gradle 依存なし、`main` への push / 公開リリースなし。すべてオフライン Gradle（`--offline`）で実行。
- **作業パスに関する注意:** OneDrive の日本語パス（`...\OneDrive\文档\...`）配下で Gradle テストを実行すると、テストワーカーが `ClassNotFoundException` で全滅する環境があった。**ASCII のみの worktree パス**（例: `C:\Users\junca\AppData\Local\Temp\opencode\unified-engawa-experience`）で実行すること。これはアプリの問題ではなく Windows/Gradle のテストワーカーのパス問題。

## U1. 環境

```powershell
$env:JAVA_HOME = "C:\Program Files\Microsoft\jdk-17.0.20.101-hotspot"   # 環境に合わせて JDK 17
$env:ANDROID_HOME = "$env:LOCALAPPDATA\Android\Sdk"
$env:ANDROID_SDK_ROOT = $env:ANDROID_HOME
Set-Location C:\Users\junca\AppData\Local\Temp\opencode\unified-engawa-experience\engawa
```

必要なもの: JDK 17、Android SDK platform 35 / build-tools、Gradle Wrapper（同梱）。エミュレーター検証には Android 15（API 35）x86_64 システムイメージと WHPX（Windows）または同等のアクセラレーション。

## U2. 全 JVM テスト・Lint・APK ビルド・Release Java コンパイル

```powershell
.\gradlew.bat --offline --no-daemon :app:testDebugUnitTest :app:lintDebug :app:assembleDebug :app:assembleDebugAndroidTest :app:compileReleaseJavaWithJavac --console=plain
```

- 結果の記録: `engawa/quality/unified/build-summary.txt`、`engawa/quality/unified/jvm-summary.json`、`engawa/quality/unified/jvm-xml/`、`engawa/quality/unified/lint-results-debug.txt`、`engawa/quality/unified/apk-audit.txt`。
- 正確なテスト数・警告数・APK サイズ/SHA-256 は `REGRESSION_REPORT.md` と `quality/unified/` を参照（このファイルの数値はビルド時点のスナップショット）。

### 統合テストだけを素早く回す

```powershell
.\gradlew.bat --offline :app:testDebugUnitTest `
  --tests "dev.muse.plus.UnifiedMemoryIntegrationTest" `
  --tests "dev.muse.plus.UnifiedCognitionIntegrationTest" `
  --tests "dev.muse.plus.UnifiedHumorIntegrationTest" `
  --tests "dev.muse.plus.UnifiedPerceptionIntegrationTest" `
  --tests "dev.muse.plus.UnifiedBudgetGuardTest" `
  --tests "dev.muse.plus.UnifiedExperienceEvaluationTest" `
  --tests "dev.muse.plus.Phase15PrivacyIntegrationTest" `
  --tests "dev.muse.plus.Phase15ApiReliabilityContractTest" `
  --tests "dev.muse.plus.ImmersiveVerandaUxTest" `
  --tests "dev.engawa.anim.VisualQualityRecoveryRegressionTest" `
  --tests "dev.muse.plus.PortableControllerRecoveryTest" `
  --tests "dev.muse.plus.StoreTest" --console=plain
```

## U3. Phase 9 合成評価ログの再生成

```powershell
.\gradlew.bat --offline :app:testDebugUnitTest --tests "dev.muse.plus.UnifiedExperienceEvaluationTest" --console=plain
# 生成物:
#   engawa/app/build/unified-eval/EXPERIENCE_EVALUATION.generated.md
#   engawa/app/build/unified-eval/unified-experience.json
Copy-Item app\build\unified-eval\EXPERIENCE_EVALUATION.generated.md,app\build\unified-eval\unified-experience.json quality\unified\ -Force
```

これは **JVM の合成ログ**であり、実 DeepSeek・実機・人間評価・実描画ではない。詳細と限界は `engawa/EXPERIENCE_EVALUATION.md` を参照。

## U4. 統合フラグ（すべて既定 OFF）

`UnifiedFeatureFlags` は `SharedPreferences`（既存 `Store.prefs`）の boolean キーを読む。通常設定 UI は追加していない。検証端末でオプトインする場合はアプリ専用 prefs（`muse`）に以下のキーを入れるか、テストコードから `UnifiedFeatureFlags.set(store, UnifiedFeatureFlags.MEMORY, true)` 等を呼ぶ。

| キー | 機能 | 既定 |
|---|---|---|
| `unifiedMemory` | 出典付き派生記憶台帳・tombstone インポートガード・削除連鎖 | `false` |
| `unifiedCognition` | 統合認知プロンプト・意見/嗜好/感情余韻/関係性 | `false` |
| `unifiedHumor` | 統一ユーモア安全ガード・永続状態・内輪ネタ・無言身体 | `false` |
| `unifiedPerception` | 5 ドメイン知覚ルーティング・Stage 11 音響ゲート | `false` |
| `unifiedBudgetGuard` | 60h/月・500 円/月の推定と優先度ガード | `false` |
| `unifiedExperience` | 予約のみ（ランタイム未使用） | `false` |

例（adb、debug ビルドのアプリ専用データ領域に対する検証用設定。通常ユーザー向け手順ではない）:

```powershell
# ルート化されていない通常端末では run-as は debuggable アプリでのみ動作する
adb shell run-as dev.muse.plus cat shared_prefs/muse.xml
# 検証ではテストコード/Instrumentation から UnifiedFeatureFlags.set(...) を使うのが確実。
```

## U5. Android 15 エミュレーターでの端末テスト（自前 AVD）

他作業の共有エミュレーター（例: `emulator-5554` / `-5580`）は使用せず、自前の AVD とポートを使う。

```powershell
$sdk = "$env:LOCALAPPDATA\Android\Sdk"
$adb = "$sdk\platform-tools\adb.exe"
$emu = "$sdk\emulator\emulator.exe"
"no" | & "$sdk\cmdline-tools\latest\bin\avdmanager.bat" create avd -n EngawaUnifiedQA `
  -k "system-images;android-35;default;x86_64" -d pixel_6 --force
& $emu -avd EngawaUnifiedQA -port 5592 -no-window -no-audio -no-boot-anim `
  -gpu swiftshader_indirect -no-snapshot -no-snapshot-save
# 別ターミナルで boot 完了を待つ
& $adb -s emulator-5592 wait-for-device
& $adb -s emulator-5592 shell 'while [ "$(getprop sys.boot_completed)" != "1" ]; do sleep 2; done; input keyevent 82'
& $adb -s emulator-5592 shell wm dismiss-keyguard

# APK インストール
& $adb -s emulator-5592 install -r app\build\outputs\apk\debug\app-debug.apk
& $adb -s emulator-5592 install -r app\build\outputs\apk\androidTest\debug\app-debug-androidTest.apk

# 統合の端末テスト（新規）
& $adb -s emulator-5592 shell am instrument -w -e class dev.muse.plus.UnifiedStoreDeviceTest `
  dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner

# 代表的な既存回帰（任意・時間がかかる）
& $adb -s emulator-5592 shell am instrument -w `
  -e class "dev.muse.plus.StoreTest,dev.muse.plus.NarrativeTest,dev.muse.plus.Phase11MemoryStage2DeviceTest,dev.muse.plus.ConsentDeviceTest" `
  dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner

& $adb -s emulator-5592 emu kill
```

- 実行結果と未実施項目は `REGRESSION_REPORT.md` に記録している（自前 AVD での実行成否を含む）。他エミュレーターや他 worktree の状態は変更しないこと。
- Phase 15.1 の専用エミュレーター証跡（kill/restart、31 分連続、0.5.1 移行、プライバシー/ fault プローブ）は `engawa/quality/phase15_1/after/` に同梱。再実行手順は `engawa/REPRODUCE_PHASE15_1.md` を参照。

## U6. 候補 APK と成果物の検証

```powershell
Get-FileHash engawa\quality\unified\candidate\engawa-0.6.0-dev-unified-debug.apk -Algorithm SHA256
Get-Content engawa\quality\unified\candidate\SHA256SUMS.txt
# APK 内容の監査（研究・テスト専用物が混入していないこと）
& "$env:LOCALAPPDATA\Android\Sdk\build-tools\35.0.0\aapt2.exe" dump badging engawa\quality\unified\candidate\engawa-0.6.0-dev-unified-debug.apk | Select-Object -First 5
```

- 候補 APK は **debug ビルド（テスト署名）**であり、公開用リリース署名 APK ではない。署名鍵はオーナー作業待ち（`SIGNING.md`, `FAILURE_CASES.json` `UNI-OPEN-09`）。
- 追加された研究成果・ライセンス・未同梱モデルの確認は `engawa/LICENSE_AUDIT.md`、ブランチ採否の全一覧は `engawa/MASTER_INTEGRATION_MATRIX.csv` を参照。

## U7. 既知の注意

- `--offline` で失敗する場合は Gradle キャッシュに依存物が揃っているか確認する（本ブランチは新規依存を追加していない）。
- 日本語パス問題（U1 冒頭）に当たった場合は、必ず ASCII パスの worktree で再実行する。
- 有料 API を呼ぶ手順はこのブランチには含まれない（`UnifiedBudgetGuard` は推定と予約拒否のみで、ネットワーク呼び出しを追加しない）。

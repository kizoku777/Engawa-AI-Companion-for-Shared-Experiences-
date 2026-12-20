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

# Phase 16 再現手順（統合検証）

対象ブランチ: `integration/phase16-unified-experience`（基点 `650a21b`、コード commit `b2f7e77`、文書・証跡は後続 commit）。  
全 Phase 16 フラグは既定 OFF・デバッグ限定。有料 API／GPU／署名鍵登録は使用しない。

## 1. JVM テスト（687 tests / 131 suites、既存+Phase16 40 tests）

```powershell
cd engawa
$env:ANDROID_HOME = "C:\Users\junca\AppData\Local\Android\Sdk"
$env:JAVA_HOME = "C:\Program Files\Microsoft\jdk-17.0.20.101-hotspot"
cmd /c "gradlew.bat --offline testDebugUnitTest"
# レポート: app/build/test-results/testDebugUnitTest/TEST-*.xml
```

Phase 16 単体: `cmd /c "gradlew.bat --offline testDebugUnitTest --tests dev.muse.plus.Phase16*"`（40 tests）。  
合成比較証跡は `Phase16EvaluationTest` が `engawa/quality/phase16/experience_comparison.{json,csv}` と `evaluation_summary.json` を再生成する（合成・オフラインであり人間/実機評価ではない）。

## 2. Lint / ビルド

```powershell
cmd /c "gradlew.bat --offline lintDebug compileReleaseJavaWithJavac assembleDebug assembleDebugAndroidTest"
# lint: app/build/reports/lint-results-debug.xml (0 errors / 40 warnings)
```

## 3. Android 15 専用エミュレーター

隔離 `ANDROID_AVD_HOME` の専用 AVD `Phase15QA`（API 35 x86_64、320x640、port 5580）のみを使用。他セッションのエミュレーター／AVDには触れない。

```powershell
$env:ANDROID_AVD_HOME = "$env:TEMP\opencode\avd-phase15-release"
& "$env:LOCALAPPDATA\Android\Sdk\emulator\emulator.exe" -avd Phase15QA -port 5580 -no-window `
  -no-audio -no-boot-anim -gpu swiftshader_indirect -no-snapshot -no-snapshot-save -memory 2560
$adb = "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe"
& $adb -s emulator-5580 install -r -t app\build\outputs\apk\debug\app-debug.apk
& $adb -s emulator-5580 install -r -t app\build\outputs\apk\androidTest\debug\app-debug-androidTest.apk
& $adb -s emulator-5580 shell am instrument -w -r -e notClass dev.muse.plus.UpgradeFrom051Test `
  -e rebindFixtureService true dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner
# 結果: 78 tests / 68 passed / 0 failed / 10 skipped（既存オプトインスキップ）; 生ログは quality/phase16/after/
```

新規 Phase 16 端末試験のみ: `-e class dev.muse.plus.Phase16UnifiedDeviceTest`（4 tests: 501件目以降検索、削除伝播＋再取込拒否、フラグ既定OFF/LEGACY、予算台帳の永続化と clearAll 消去）。

## 4. 独立プローブ・回帰

- Privacy probes（Robolectric 12 tests）: 一時展開スクリプト `run_privacy_probes.py` を commit `b2f7e77` に対して実行（成果物は `engawa/quality/phase16/after/audit-privacy-probes/`）。専用一時鍵は使用せず、リポジトリを変更しない読み取り専用展開。
- Runtime replay + fault injection（28 tests / FaultInjection 25 tests）: `run_replay_suite.py --ref 8deaef1`（`engawa/quality/phase16/after/runtime-replay/`）。
- 0.5.1 移行: `run_upgrade_check_phase16.py`。0.5.1-preview 公開 APK と同梱 0.5.1 テスト APK、新規ビルド APK を一時 lab の使い捨て鍵で署名し、別鍵拒否→同一鍵更新→強制停止再起動→新規インストール+0.5.1 JSON インポートを確認。lab 鍵は実行後に削除し、リポジトリには保存しない。ログは `quality/phase16/after/upgrade-check.log`。
- プロセス kill/再起動: `Phase15DeletionRestartDeviceTest` の phase1（clearAll 後 Runtime.halt）→ phase2（再起動回復、記憶非復活）を専用エミュレーターで実行（`quality/phase16/after/kill-restart-phase*.txt`）。
- 31分連続稼働: 専用エミュレーターで `CoViewingProductDeviceTest#thirtyMinuteCoViewingTrial`（`-e engawaCoViewing true -e engawaCoViewingMinutes 31`）を実行（`quality/phase16/after/soak-coving-31min-*.txt`）。

## 5. APK 証跡

`app/build/outputs/apk/debug/app-debug.apk` のサイズ・SHA-256・PSS/CPU は `quality/phase16/after/apk-audit.txt` と `quality/phase16/after/device-metrics.txt` に記録。検証済み APK のコピーは一時成果物ディレクトリ（リポジトリ外）に保存し、SHA-256 を同ファイルに記載する。リリース署名・公開・main マージは行わない。

---

# Phase 17 再現手順（main 統合基盤上・統合検証）

- **ブランチ:** `integration/phase17-shared-experience`（draft PR #25）。最新 `main` `11cde2a` をマージ済み（マージコミット `a760970`）。`main` は変更しない。
- **worktree 例:** `C:\Users\junca\AppData\Local\Temp\opencode\phase17-integration\engawa`
- **前提:** `gradlew.bat --offline`、`ANDROID_HOME` / `ANDROID_SDK_ROOT`（API 35）、JDK 21（Java 17 ソース互換）。**有料 API は一度も呼ばない。GPU も使わない。** 研究ブランチは読み取り専用。
- **エミュレーター:** 専用 AVD `EngawaP17`（`emulator-5596`）のみ使用。他セッションのエミュレーター（`emulator-5580` 等）にはインストール・操作しない。

## 1. ブランチ取得（再現する場合）

```powershell
$repo = "https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-.git"
git fetch origin
git worktree add <new-worktree> integration/phase17-shared-experience
# 既存の本 worktree を使う場合はそのまま。main 11cde2a は a760970 でマージ済み。
```

## 2. JVM テスト・lint・APK ビルド

```powershell
$env:ANDROID_HOME = "$env:LOCALAPPDATA\Android\Sdk"
$env:ANDROID_SDK_ROOT = $env:ANDROID_HOME
cd <worktree>\engawa
.\gradlew.bat --offline --no-daemon --console=plain `
  :app:testDebugUnitTest :app:lintDebug :app:assembleDebug :app:assembleDebugAndroidTest :app:compileReleaseJavaWithJavac
```

- 期待（統合コミット `a760970` + 最終検証）:
  - `:app:testDebugUnitTest`: 135 classes / 704 tests / 0 failures / 0 errors / 0 skipped
  - `:app:lintDebug`: 0 errors / 40 warnings（`app/build/reports/lint-results-debug.txt`）
  - APK: Debug 111,542,191 B / SHA-256 `0be197f3c21225c223f5722fb0d134e686bfb5a03a749a9754df461f81bfef77`、Test 2,405,039 B / SHA-256 `f188ed85f2c89bb2c720ad15a6ff5a1eee167d3cfd67b3c95450885508bea16a`
- Phase 17 単体のみ: `.\gradlew.bat --offline :app:testDebugUnitTest --tests "dev.muse.plus.Phase17*"`（12 tests）。
- 証跡: `phase17_evidence/jvm_full.log`, `phase17_evidence/jvm-summary.json`, `phase17_evidence/lint_debug.txt`。

### 2.1 経験比較・例の再生成

```powershell
Copy-Item app\build\phase17\experience_replay.json phase17_evidence\experience_replay.json -Force
Copy-Item app\build\phase17\experience_pairs.csv phase17_evidence\experience_pairs.csv -Force
python -X utf8 tools\phase17\build_phase17_reports.py
# => EXPERIENCE_COMPARISON.md の Phase 17 セクション、JAPANESE_CONVERSATION_EXAMPLES.md、phase17_evidence/experience_summary.json
# マスター行列 MASTER_INTEGRATION_MATRIX.csv は手動統合済み（スクリプトは上書きしない）
```

- すべて決定論的モック/ルール出力。`meta.mock_only=true`, `real_llm_calls=0`, `human_evaluation=false`。実 LLM 出力・人間評価ではない。

## 3. Android 15 専用エミュレーター（AVD `EngawaP17` / port 5596）

```powershell
$sdk = "$env:LOCALAPPDATA\Android\Sdk"
'no' | & "$sdk\cmdline-tools\latest\bin\avdmanager.bat" create avd -n EngawaP17 -k "system-images;android-35;default;x86_64" -d pixel_6 --force
Start-Process "$sdk\emulator\emulator.exe" -ArgumentList @("-avd","EngawaP17","-port","5596","-no-window","-no-audio","-no-boot-anim","-gpu","swiftshader_indirect","-no-snapshot-save","-no-snapshot-load")
$adb = "$sdk\platform-tools\adb.exe"
& $adb -s emulator-5596 wait-for-device
& $adb -s emulator-5596 shell 'while [ "$(getprop sys.boot_completed)" != "1" ]; do sleep 2; done'
& $adb -s emulator-5596 shell "input keyevent KEYCODE_WAKEUP; wm dismiss-keyguard"
```

### 3.1 フィクスチャと全端末テスト（CI と同条件）

```powershell
cd <worktree>\engawa
.\gradlew.bat --offline --no-daemon --console=plain -p tests\screen-fixture assembleDebug
& $adb -s emulator-5596 install -r -t tests\screen-fixture\build\outputs\apk\debug\MuseFixture-debug.apk
$env:ANDROID_SERIAL = "emulator-5596"
.\gradlew.bat --offline --no-daemon --console=plain :app:connectedDebugAndroidTest `
  "-Pandroid.testInstrumentationRunnerArguments.notClass=dev.muse.plus.UpgradeFrom051Test" `
  "-Pandroid.testInstrumentationRunnerArguments.rebindFixtureService=true"
# 期待: ローカル全端末スイート 115 tests / 14 skipped / 3 timing-sensitive failures（低速エミュレーターの既存タイミング試験。対象の autonomousEngineReactsOnTheDeviceWithoutAModel・Phase17DeviceTest は PASS）。修正後ターゲット実行 OK (20 tests)。
```

- `ScreenObservationTest.autonomousEngineReactsOnTheDeviceWithoutAModel` はフィクスチャサービスが必要（`rebindFixtureService=true`）。Phase 17 の device/soak テストは隔離 SharedPreferences サンドボックスを使うため、グローバル prefs に `narrativeMemory`/`history` を残さない。
- 個別実行例: `-Pandroid.testInstrumentationRunnerArguments.class=dev.muse.plus.Phase17DeviceTest`（7 tests）または `dev.muse.plus.ScreenObservationTest`（fixture 使用）。

### 3.2 Phase 16 schema・kill/restart

```powershell
& $adb -s emulator-5596 shell am instrument -w -e class "dev.muse.plus.Phase16MemorySchemaDeviceTest" dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner
# 期待: OK (8 tests)

& $adb -s emulator-5596 shell am instrument -w -e phase17Kill 1 -e class "dev.muse.plus.Phase17DeletionRestartDeviceTest#phase1_commitDeletionMarkersForSharedExperienceAndDerivedThenHalt" dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner
& $adb -s emulator-5596 shell am instrument -w -e phase17Kill 1 -e class "dev.muse.plus.Phase17DeletionRestartDeviceTest#phase2_restartRecoveryRemovesSharedMemoryDerivedJokesAndIndex" dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner
# 期待: Phase 1 Process crashed (Runtime.halt(0)) -> Phase 2 OK (1 test)

& $adb -s emulator-5596 shell am instrument -w -e phase16Kill 1 -e class "dev.muse.plus.Phase16DeletionRestartDeviceTest#phase1_commitMarkersBeforePhysicalDeleteThenHalt" dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner
& $adb -s emulator-5596 shell am instrument -w -e phase16Kill 1 -e class "dev.muse.plus.Phase16DeletionRestartDeviceTest#phase2_restartRecoveryRemovesRowsDerivedAndIndexEntries" dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner
# 期待: Phase 2 OK (1 test)
```

### 3.3 連続 soak（storage / derived / index 境界）

```powershell
& $adb -s emulator-5596 shell am instrument -w -e phase17Soak true -e phase17SoakMinutes 31 `
  -e class "dev.muse.plus.Phase17SoakDeviceTest" dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner
# 期待: OK (1 test), elapsed >= 31 min, entries <= 400, derived <= 250, db <= 32MB, unknownHits=0
# 実測（最終 APK `ec4b3ee`）: OK (1 test), 1862.1s, entries=9, derived=83, db=160KB, unknownHits=0
```

- 本ブランチの最終 soak 結果は `REGRESSION_REPORT.md` / `phase17_evidence/phase17_soak.log` を参照。

## 4. 独立プライバシー監査プローブ（12 tests）とランタイム障害プローブ（28 tests / 25 fault probes）

参照ブランチは変更しない。一時ディレクトリへ `git archive` で展開し、Phase 15 適応版テストを差し替える（スクリプトは `git show` / `git worktree` で対象 ref を読み取り専用展開する）。

```powershell
$w = "<worktree>"
$refs = "$env:LOCALAPPDATA\Temp\opencode\p17_probes"
$tmp = "$env:LOCALAPPDATA\Temp\opencode\p17_probes_tmp"
# 既存の展開がある場合は再利用可。無い場合:
# git -C $w archive --format=tar -o "$tmp\probes.tar" 505e3eb research/continuous-independent-audit/probes && tar -xf "$tmp\probes.tar" -C $refs
# git -C $w archive --format=tar -o "$tmp\runner.tar" 23bd0be research/runtime-reliability-replay/runner && tar -xf "$tmp\runner.tar" -C $refs
# git -C $w archive --format=tar -o "$tmp\eval.tar" 23bd0be research/runtime-reliability-replay/evaluation && tar -xf "$tmp\eval.tar" -C $refs
# git -C $w archive --format=tar -o "$tmp\fix.tar" 23bd0be research/runtime-reliability-replay/fixtures && tar -xf "$tmp\fix.tar" -C $refs
Copy-Item "$w\engawa\tools\phase15\AuditPrivacyProbeTest.java" "$refs\research\continuous-independent-audit\probes\AuditPrivacyProbeTest.java" -Force
$sha = git -C $w rev-parse HEAD
python -X utf8 "$refs\research\continuous-independent-audit\probes\run_privacy_probes.py" `
  --repo "$w" --ref "fix=$sha" --out "$w\engawa\phase17_evidence\privacy" --require fix=pass `
  --sdk "$env:LOCALAPPDATA\Android\Sdk"
# 期待: 12 tests, 0 failures, 0 errors

python "$w\engawa\tools\phase15\apply_runtime_flip.py" "$refs\research\runtime-reliability-replay\evaluation\java\dev\muse\plus\FaultInjectionTest.java"
python -X utf8 "$refs\research\runtime-reliability-replay\runner\run_replay_suite.py" `
  --repo "$w" --ref $sha --out "$w\engawa\phase17_evidence\runtime" --sdk "$env:LOCALAPPDATA\Android\Sdk"
# 期待: 28 tests / 0 failures, FAULT_INJECTION_RESULTS.json 25/25 pass
```

- 実行結果は `phase17_evidence/privacy/SUMMARY.json`、`phase17_evidence/runtime/SUMMARY.json` を参照。

## 5. 後片付け（自分の専用エミュレーターのみ）

```powershell
& $adb -s emulator-5596 emu kill
```

- 他担当のエミュレーター・セッション・ブランチは停止・変更しない。有料 API は一度も呼ばない。GPU も使わない。

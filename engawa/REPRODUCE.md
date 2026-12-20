# Phase 17 再現手順（REPRODUCE）

- **ブランチ:** `integration/phase17-shared-experience`
- **worktree:** `C:\Users\junca\AppData\Local\Temp\opencode\phase17-integration`（例。任意の新規 worktree で可）
- **前提:** `gradlew.bat --offline` を使用。`ANDROID_HOME` / `ANDROID_SDK_ROOT` を Android SDK（API 35）へ設定。JDK 21（Java 17 ソース互換）。研究ブランチは読み取り専用（`git archive` / `git show` のみ）。**有料 API は一度も呼ばない。GPU も使わない。**
- **エミュレーター:** 専用 AVD `EngawaP17`（`emulator-5596`）のみ使用。`adb devices` に他セッションのエミュレーターが見えていてもインストール・操作しない。

## 1. ブランチ準備（再現する場合）

```powershell
$repo = "https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-.git"
git fetch origin
git worktree add -b integration/phase17-shared-experience <new-worktree> origin/main
cd <new-worktree>
git merge --no-ff origin/fix/phase15-release-reliability   # Phase 15.1 650a21b
git merge --no-ff feature/phase16-memory-reliability        # Phase 16 1c6428e
# 競合: PrivacySanitizer は Phase15.1 の文脈判定版、CompanionMemory は Phase16 SQLite 版 + Phase15.1 の ABSTAIN/LEGACY 定数
```

- 統合済みの本ブランチを取得する場合は `git fetch origin integration/phase17-shared-experience`（push 済みの場合）または本 worktree の HEAD を使用。
- Phase 0 マージコミット: `b6c2e28`（Phase15.1）、`3ccf448`（Phase16）。

## 2. JVM テスト・lint・APK ビルド

```powershell
$env:ANDROID_HOME = "$env:LOCALAPPDATA\Android\Sdk"
$env:ANDROID_SDK_ROOT = $env:ANDROID_HOME
cd <worktree>\engawa
.\gradlew.bat --offline --no-daemon --console=plain `
  :app:testDebugUnitTest :app:lintDebug :app:assembleDebug :app:assembleDebugAndroidTest :app:compileReleaseJavaWithJavac
```

- 期待（最終実測 `f627f68`）:
  - `:app:testDebugUnitTest`: **127 classes / 670 tests / 0 failures / 0 errors / 0 skipped**（既存 652 + Phase17 17）。
    - 新規: `Phase17PureIntegrationTest`（17 tests）、`Phase17ExperienceReplayTest`（1 test）。
  - `:app:lintDebug`: **0 errors / 40 warnings**（`app/build/reports/lint-results-debug.txt`）。
  - APK: `app/build/outputs/apk/debug/app-debug.apk`（111,101,594 B / SHA-256 `a6239edabbb2c2c8881c194b1c2e21c95326bea5476b34965685a36f0527f093`）、`app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk`（2,395,030 B / SHA-256 `05a8a4bf44fa763d97d7966bffb0736870a419ee8630a7bea2c87a035e59540b`）。
- 証跡: `phase17_evidence/jvm_lint_build.log`, `phase17_evidence/lint_debug.txt`。

### 2.1 経験比較・例・マトリクスの再生成

```powershell
# JVM テストが app\build\phase17\experience_replay.json と experience_pairs.csv を出力
Copy-Item app\build\phase17\experience_replay.json phase17_evidence\experience_replay.json -Force
Copy-Item app\build\phase17\experience_pairs.csv phase17_evidence\experience_pairs.csv -Force
python -X utf8 tools\phase17\build_phase17_reports.py
# => EXPERIENCE_COMPARISON.md, JAPANESE_CONVERSATION_EXAMPLES.md, MASTER_INTEGRATION_MATRIX.csv, phase17_evidence/experience_summary.json
```

- すべて決定論的モック/ルール出力。`meta.mock_only=true`, `real_llm_calls=0`, `human_evaluation=false`。実 LLM 出力・人間評価ではない。

## 3. Android 15 専用エミュレーター（AVD `EngawaP17` / port 5596）

AVD 作成例:

```powershell
$sdk = "$env:LOCALAPPDATA\Android\Sdk"
'no' | & "$sdk\cmdline-tools\latest\bin\avdmanager.bat" create avd -n EngawaP17 -k "system-images;android-35;default;x86_64" -d pixel_6 --force
# config.ini: hw.ramSize=1536M, hw.cpu.ncore=2, hw.gpu.enabled=no, disk.dataPartition.size=3G
$emu = "$sdk\emulator\emulator.exe"
Start-Process $emu -ArgumentList @("-avd","EngawaP17","-port","5596","-no-window","-no-audio","-no-boot-anim","-gpu","swiftshader_indirect","-no-snapshot-save","-no-snapshot-load")
$adb = "$sdk\platform-tools\adb.exe"
& $adb -s emulator-5596 wait-for-device
& $adb -s emulator-5596 shell 'while [ "$(getprop sys.boot_completed)" != "1" ]; do sleep 2; done'
```

### 3.1 APK インストールと全端末テスト

```powershell
cd <worktree>\engawa
& $adb -s emulator-5596 install -r -t app\build\outputs\apk\debug\app-debug.apk
& $adb -s emulator-5596 install -r -t app\build\outputs\apk\androidTest\debug\app-debug-androidTest.apk
& $adb -s emulator-5596 shell pm clear dev.muse.plus
& $adb -s emulator-5596 shell am instrument -w dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner
# 期待: OK (97 tests)（通常実行では opt-in の kill/bench/soak と UpgradeFrom051Test は Assume スキップ）
```

### 3.2 Phase17 端末テスト・Phase16 schema・kill/restart

```powershell
& $adb -s emulator-5596 shell am instrument -w -e class "dev.muse.plus.Phase17DeviceTest" `
  dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner
# 期待: OK (6 tests)

& $adb -s emulator-5596 shell am instrument -w -e class "dev.muse.plus.Phase16MemorySchemaDeviceTest" `
  dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner
# 期待: OK (8 tests)

# Phase17 kill/restart（phase17Kill=1 が必要）
& $adb -s emulator-5596 shell am instrument -w -e phase17Kill 1 `
  -e class "dev.muse.plus.Phase17DeletionRestartDeviceTest#phase1_commitDeletionMarkersForSharedExperienceAndDerivedThenHalt" `
  dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner
# 期待: Process crashed（Runtime.halt(0)）
& $adb -s emulator-5596 shell am instrument -w -e phase17Kill 1 `
  -e class "dev.muse.plus.Phase17DeletionRestartDeviceTest#phase2_restartRecoveryRemovesSharedMemoryDerivedJokesAndIndex" `
  dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner
# 期待: OK (1 test)

# Phase16 kill/restart 再実行
& $adb -s emulator-5596 shell am instrument -w -e phase16Kill 1 `
  -e class "dev.muse.plus.Phase16DeletionRestartDeviceTest#phase1_commitMarkersBeforePhysicalDeleteThenHalt" `
  dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner
& $adb -s emulator-5596 shell am instrument -w -e phase16Kill 1 `
  -e class "dev.muse.plus.Phase16DeletionRestartDeviceTest#phase2_restartRecoveryRemovesRowsDerivedAndIndexEntries" `
  dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner
# 期待: OK (1 test)
```

### 3.3 31 分連続 soak（storage / derived / index 境界）

```powershell
& $adb -s emulator-5596 shell pm clear dev.muse.plus
& $adb -s emulator-5596 shell svc power stayon true
& $adb -s emulator-5596 shell am instrument -w -e phase17Soak true -e phase17SoakMinutes 31 `
  -e class "dev.muse.plus.Phase17SoakDeviceTest" dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner
# 期待: OK (1 test), elapsed >= 31 min, entries <= 400, derived <= 250, db <= 32MB, unknownHits=0
```

## 4. 独立プライバシー監査プローブ（12 tests）とランタイム障害プローブ（25 tests）

参照ブランチは変更しない。一時ディレクトリへ `git archive`（バイナリ破損を避けるため `-o file.tar` 経由）で展開し、Phase15 適応版テストを差し替える。

```powershell
$w = "<worktree>"
$refs = "$env:LOCALAPPDATA\Temp\opencode\p17_probes"
New-Item -ItemType Directory -Force $refs | Out-Null
$tmp = "$env:LOCALAPPDATA\Temp\opencode\p17_probes_tmp"
New-Item -ItemType Directory -Force $tmp | Out-Null
git -C $w archive --format=tar -o "$tmp\probes.tar" 505e3eb research/continuous-independent-audit/probes
tar -xf "$tmp\probes.tar" -C $refs
git -C $w archive --format=tar -o "$tmp\runner.tar" 23bd0be research/runtime-reliability-replay/runner
tar -xf "$tmp\runner.tar" -C $refs
git -C $w archive --format=tar -o "$tmp\eval.tar" 23bd0be research/runtime-reliability-replay/evaluation
tar -xf "$tmp\eval.tar" -C $refs
git -C $w archive --format=tar -o "$tmp\fix.tar" 23bd0be research/runtime-reliability-replay/fixtures
tar -xf "$tmp\fix.tar" -C $refs

Copy-Item "$w\engawa\tools\phase15\AuditPrivacyProbeTest.java" `
  "$refs\research\continuous-independent-audit\probes\AuditPrivacyProbeTest.java" -Force
$sha = git -C $w rev-parse HEAD
python -X utf8 "$refs\research\continuous-independent-audit\probes\run_privacy_probes.py" `
  --repo "$w" --ref "fix=$sha" --out "$w\engawa\phase17_evidence\privacy" --require fix=pass `
  --sdk "$env:LOCALAPPDATA\Android\Sdk"
# 期待: 12 tests, 0 failures, 0 errors

python "$w\engawa\tools\phase15\apply_runtime_flip.py" `
  "$refs\research\runtime-reliability-replay\evaluation\java\dev\muse\plus\FaultInjectionTest.java"
python -X utf8 "$refs\research\runtime-reliability-replay\runner\run_replay_suite.py" `
  --repo "$w" --ref $sha --out "$w\engawa\phase17_evidence\runtime" `
  --sdk "$env:LOCALAPPDATA\Android\Sdk"
# 期待: 28 tests / 0 failures, FAULT_INJECTION_RESULTS.json 25/25 pass, LONGRUN_RESULTS.json 24h/72h virtual pass
```

- 必要: オフライン Robolectric 4.14.1 キャッシュ（Phase16 と同じ）。
- 実行記録（`f627f68`）: `phase17_evidence/privacy/SUMMARY.json`（12/12）、`phase17_evidence/runtime/SUMMARY.json`（28 tests / 25 fault）。

## 5. 後片付け（自分の専用エミュレーターのみ）

```powershell
& $adb -s emulator-5596 emu kill
```

- 他担当のエミュレーター・セッション・ブランチは停止・変更しない。
- 有料 API は一度も呼ばない。GPU も使わない。
- 過去の Phase 16 手順は `git show feature/phase16-memory-reliability:engawa/REPRODUCE.md` を参照（読み取りのみ）。

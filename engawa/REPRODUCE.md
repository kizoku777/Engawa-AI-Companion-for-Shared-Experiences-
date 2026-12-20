# Phase 16 再現手順

- ブランチ: `feature/phase16-memory-reliability`（基点 `main` @ `0aef4e9`）
- 作業ディレクトリ: 任意の作業ツリー（以下 `<worktree>`、`engawa/` が製品モジュール）
- すべて CPU・ローカル。有料 API 呼び出し 0、GPU 0、個人データ/Astra 封印データ 0。参照研究ブランチは読み取り専用。

## 0. 前提

- Windows PowerShell 5.1 + JDK 17 + Python 3.10+ + オフライン Gradle キャッシュ + Android SDK（platform 35、専用エミュレーター AVD `EngawaP7` 等）。
- `gradlew.bat --offline` が使えること。`ANDROID_HOME`/`ANDROID_SDK_ROOT` を Android SDK に向けるか `engawa/local.properties` を置く。
- **端末テストは専用エミュレーターだけで実行する。** `connectedDebugAndroidTest` は接続中の全端末へインストールするため、他担当のエミュレーターが `adb devices` に見える場合は使わず、下記の `adb -s <serial> install` + `am instrument` を使う。

```powershell
$env:ANDROID_HOME = "$env:LOCALAPPDATA\Android\Sdk"
$env:ANDROID_SDK_ROOT = $env:ANDROID_HOME
$adb = "$env:ANDROID_HOME\platform-tools\adb.exe"
```

## 1. JVM テスト・lint・ビルド

```powershell
Set-Location <worktree>\engawa
.\gradlew.bat --offline --no-daemon --console=plain `
  :app:testDebugUnitTest :app:lintDebug :app:assembleDebug :app:assembleDebugAndroidTest :app:compileReleaseJavaWithJavac
```

期待値（最終検証）:

- `:app:testDebugUnitTest`: **125 classes / 650 tests / 0 failures / 0 errors / 0 skipped**（既存 645 + 新規 5）。
- `Phase16MemoryFoundationTest`: 12 桁タイムスタンプ境界・abstention 文字列・保持スコア・安定キー/出典検証の 4 テスト。
- `Phase16RetentionSimulationTest`: 30/90/365/1095 日 × 5 seed × A–E の合成忘却評価。`app/build/phase16/retention_results.json` を出力。
- `PrivacySanitizerTest`: 陽性 46/46、陰性 30 件 0 false positive（日本語+12 桁の 2 件を追加）。
- `lintDebug`: 0 errors。`assembleDebug` / `assembleDebugAndroidTest` / `compileReleaseJavaWithJavac`: 成功。
- 既存の Phase 15 テスト（`Phase15PrivacyIntegrationTest`, `Phase15ApiReliabilityContractTest`, `AppWipeTest`, `ShadowEvaluationLogTest`, `Phase14LongRunTest` 等）も全件 PASS。

CSV 再生成:

```powershell
Set-Location <worktree>\engawa
python tools\phase16\build_model_comparison.py          # MODEL_COMPARISON.csv
python tools\phase16\build_memory_search_benchmark.py   # MEMORY_SEARCH_BENCHMARK.csv
```

保持シミュレーションの生データは `phase16_evidence/retention_simulation_results.json`（JUnit が `app/build/phase16/retention_results.json` に書いたものを保存）。検索ベンチの生データは `phase16_evidence/memory_search_benchmark_{1k_10k,100k,300k}.json`。

## 2. Android 15 専用エミュレーター

```powershell
$emu = "$env:ANDROID_HOME\emulator\emulator.exe"
Start-Process $emu -ArgumentList @("-avd","EngawaP7","-port","5554","-no-window","-no-audio","-no-boot-anim","-gpu","swiftshader_indirect","-no-snapshot-save")
& $adb -s emulator-5554 wait-for-device
& $adb -s emulator-5554 shell 'while [ "$(getprop sys.boot_completed)" != "1" ]; do sleep 2; done'
```

### 2.1 APK インストールと全端末テスト

```powershell
Set-Location <worktree>\engawa
& $adb -s emulator-5554 install -r -t app\build\outputs\apk\debug\app-debug.apk
& $adb -s emulator-5554 install -r -t app\build\outputs\apk\androidTest\debug\app-debug-androidTest.apk
& $adb -s emulator-5554 shell pm clear dev.muse.plus
& $adb -s emulator-5554 shell am instrument -w dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner
```

`phase15Kill=1` / `phase16Kill=1` / `phase16Bench=1` が無い通常実行では、オプトイン試験（プロセス kill・300k ベンチ等）と CI 専用 `UpgradeFrom051Test` は `Assume` でスキップされる。既存 Phase 14/15・新規 Phase 16 の端末テストが実行される（最終実測 **OK (88 tests)**、266.220s）。

### 2.2 回帰 5 件の確認（Issue #21）

```powershell
& $adb -s emulator-5554 shell am instrument -w `
  -e class "dev.muse.plus.StoreTest,dev.muse.plus.NarrativeTest,dev.muse.plus.Phase11MemoryStage2DeviceTest" `
  dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner
# 期待: OK (12 tests)
```

修正前は `phase16_evidence/regression_before.log`（7 passed / 5 failed）、修正後は `regression_after.log`（12 passed）。

### 2.3 schema v6 / 削除 / 検索の新規端末テスト

```powershell
& $adb -s emulator-5554 shell am instrument -w `
  -e class dev.muse.plus.Phase16MemorySchemaDeviceTest `
  dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner
# 期待: OK (8 tests)（v3=0.5.1 相当 DB 移行・v5→v6 移行・失敗ロールバック・派生閉包・work 削除・同意/全削除・501+ 検索・保持）
```

### 2.4 プロセス kill/restart（専用エミュレーターのみ）

```powershell
# Phase 16: マーカーコミット後・物理削除前に halt
& $adb -s emulator-5554 shell am instrument -w -e phase16Kill 1 `
  -e class "dev.muse.plus.Phase16DeletionRestartDeviceTest#phase1_commitMarkersBeforePhysicalDeleteThenHalt" `
  dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner
# 期待: INSTRUMENTATION_RESULT: shortMsg=Process crashed. / pidof が空
& $adb -s emulator-5554 shell am instrument -w -e phase16Kill 1 `
  -e class "dev.muse.plus.Phase16DeletionRestartDeviceTest#phase2_restartRecoveryRemovesRowsDerivedAndIndexEntries" `
  dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner
# 期待: OK (1 test)

# Phase 15 全削除 kill/restart の再確認
& $adb -s emulator-5554 shell am instrument -w -e phase15Kill 1 `
  -e class "dev.muse.plus.Phase15DeletionRestartDeviceTest#phase1_deleteAllThenAbruptProcessKill" `
  dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner
& $adb -s emulator-5554 shell am instrument -w -e phase15Kill 1 `
  -e class "dev.muse.plus.Phase15DeletionRestartDeviceTest#phase2_restartRecoveryLeavesNoRecallableMemory" `
  dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner
# 期待: OK (1 test)
```

0.5.1 移行は 2 段階で確認した:

1. **公式 CI 相当の実 0.5.1-preview 更新試験**（`UpgradeFrom051Test` は通常実行では `ci/check-upgrade.sh` 専用引数が無いためスキップされる）: 既存の `engawa-upgrade\Engawa-0.5.1-preview.apk`（SHA-256 `09940282…e8879`）と 0.5.1 ソースの `SeedFrom051` テスト APK を disposable キーで署名し、専用エミュレーター `emulator-5554` 上で公式 `ci/check-upgrade.sh` の 6 検査を実行した。結果は `phase16_evidence/upgrade_from_051_check.log`:
   - 別キーでの更新拒否（published 0.5.1 → 0.6、および 0.5.1 データ作成後の別キー）
   - 同一キー更新（データ・設定・権限・予算・device-only・retired-model 質問）
   - force-stop 後の persona 状態一致
   - アンインストール後の新規インストール + 0.5.1 JSON インポート（重複なし）
   - すべて PASS（`UPGRADE_OK` 6 行）。
2. **Phase 16 端末テスト内の v3 DB 移行**: `Phase16MemorySchemaDeviceTest.migratesVersion3DatabaseLikePublished051WithoutLosingData` が 0.5.1 相当の schema v3 DB（entries + narrative、v3 データ）を v6 へ移行し、本文・設定・narrative・検索索引・インポート重複なしを検証（8 tests の 1 つ）。

`UpgradeFrom051Test` 単独実行（CI 用の `files/upgrade-051/*` が必要）:

```powershell
& $adb -s emulator-5554 shell am instrument -w -e upgradeStage updated `
  -e class dev.muse.plus.UpgradeFrom051Test#updatedOver051 `
  dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner
```

### 2.5 検索ベンチマーク（任意・合成データ）

```powershell
# 1k + 10k
& $adb -s emulator-5554 shell am instrument -w -e phase16Bench 1 -e phase16BenchScales "1000,10000" `
  -e class dev.muse.plus.Phase16MemorySearchBenchmarkDeviceTest `
  dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner
# 100k（約 3 分）
& $adb -s emulator-5554 shell am instrument -w -e phase16Bench 1 -e phase16BenchScales 100000 `
  -e class dev.muse.plus.Phase16MemorySearchBenchmarkDeviceTest `
  dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner
# 300k（約 11 分、任意目標）
& $adb -s emulator-5554 shell am instrument -w -e phase16Bench 1 -e phase16BenchScales 300000 `
  -e class dev.muse.plus.Phase16MemorySearchBenchmarkDeviceTest `
  dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner
```

結果はアプリ外部ファイル `files/phase16_search_benchmark_<elapsed>.json` に書かれる:

```powershell
$f = (& $adb -s emulator-5554 shell ls -t /sdcard/Android/data/dev.muse.plus/files/ | Select-Object -First 1).Trim()
& $adb -s emulator-5554 pull "/sdcard/Android/data/dev.muse.plus/files/$f" phase16_evidence\memory_search_benchmark.json
```

## 3. 既存プライバシー監査プローブ（12 tests）とランタイム障害プローブ（25 tests）

参照ブランチは変更しない。一時ディレクトリへ `git archive` で展開し、適応版テストだけを差し替える。

```powershell
$refs = "$env:TEMP\opencode\p16_probes"
New-Item -ItemType Directory -Force $refs | Out-Null
# 例: 監査プローブ
git -C <worktree> archive --format=tar 505e3eb research/continuous-independent-audit/probes | tar -xf - -C $refs
Copy-Item <worktree>\engawa\tools\phase15\AuditPrivacyProbeTest.java `
  "$refs\research\continuous-independent-audit\probes\AuditPrivacyProbeTest.java" -Force
python -X utf8 "$refs\research\continuous-independent-audit\probes\run_privacy_probes.py" `
  --repo "<worktree>" --ref "fix=<implementation-sha>" --out "<out>\privacy" --require fix=pass `
  --sdk "$env:LOCALAPPDATA\Android\Sdk"
# 期待: 12 tests, 0 failures, 0 errors

# ランタイム再現・障害プローブ
git -C <worktree> archive --format=tar 23bd0be research/runtime-reliability-replay/runner | tar -xf - -C $refs
git -C <worktree> archive --format=tar 23bd0be research/runtime-reliability-replay/evaluation | tar -xf - -C $refs
git -C <worktree> archive --format=tar 23bd0be research/runtime-reliability-replay/fixtures | tar -xf - -C $refs
python <worktree>\engawa\tools\phase15\apply_runtime_flip.py `
  "$refs\research\runtime-reliability-replay\evaluation\java\dev\muse\plus\FaultInjectionTest.java"
python -X utf8 "$refs\research\runtime-reliability-replay\runner\run_replay_suite.py" `
  --repo "<worktree>" --ref <implementation-sha> --out "<out>\runtime" `
  --sdk "$env:LOCALAPPDATA\Android\Sdk"
# 期待: 28 tests / 0 failures、FAULT_INJECTION_RESULTS.json 25/25 pass、LONGRUN_RESULTS.json 24h/72h virtual pass
```

- 必要: オフライン Robolectric 4.14.1 と `%USERPROFILE%\.m2\repository\org\robolectric\android-all-instrumented\15-robolectric-12650502-i7\...jar`。
- 実行記録: `phase16_evidence/privacy_probes_summary.json`、`phase16_evidence/runtime_replay_summary.json`。
- 最終実装コミット `fca78b5` で **12/12・28/28（25/25 fault）** を確認（`phase16_evidence/privacy_probes_final.log`, `runtime_replay_final_summary.log`）。

## 4. 24h / 72h 仮想連続運転・0.5.1 移行

- JVM 全件に既存の 24h/72h 仮想連続運転テスト（`SpontaneousSpeechGateContractTest` の 24h 仮想、`Phase14LongRunTest`、ランタイム `LongRunStressTest` の 24h/72h）を含む。
- Phase 16 独自の 30/90/365/1095 日忘却シミュレーションは `Phase16RetentionSimulationTest`。
- `UpgradeFrom051Test` は端末全件実行に含まれる。

## 5. 後片付け

```powershell
& $adb -s emulator-5554 emu kill
```

他担当のエミュレーター・セッション・ブランチは停止・変更しない。有料 API は一度も呼ばない。

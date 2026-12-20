# Phase 15.1 品質修復の再現手順（Issue #21 / Android 15 回帰5件）

対象ブランチ: `fix/phase15-release-reliability`（基点 `origin/main` = `147f6db`、修正コミット `39e8cb0`）。
独立 worktree: `C:\Users\junca\AppData\Local\Temp\opencode\phase15-release-reliability`。
有料 API 0 回・GPU なし・新機能/UI/研究統合なし。他セッションのエミュレーター/AVD/データは操作しない。

## 0. 環境（実測）

- Windows + PowerShell 5.1、JDK 17.0.20.1 (`C:\Program Files\Microsoft\jdk-17.0.20.101-hotspot`)
- Android SDK 35 (`C:\Users\junca\AppData\Local\Android\Sdk`)、Build Tools 35.0.0、
  system image `system-images;android-35;default;x86_64`、Windows Hypervisor Platform (WHPX)
- Gradle Wrapper 8.10.2（`--offline`、既存キャッシュ）
- 専用エミュレーター: 独立 `ANDROID_AVD_HOME` に作成した AVD `Phase15QA`、`-port 5580`（adb serial
  `emulator-5580`、API 35、uptime 795 秒時点 = 12 桁 `System.nanoTime()` 再現窓内で個別試験を実施）。
  共有・他担当の `emulator-5554` / `emulator-5584` には触れていない。

```powershell
$env:JAVA_HOME = "C:\Program Files\Microsoft\jdk-17.0.20.101-hotspot"
$env:ANDROID_HOME = "C:\Users\junca\AppData\Local\Android\Sdk"
$env:ANDROID_SDK_ROOT = $env:ANDROID_HOME
cd C:\Users\junca\AppData\Local\Temp\opencode\phase15-release-reliability\engawa
```

## 1. 修正前のベースライン（`147f6db`）

- CI run 50588679530 の成果物: `quality/phase15_1/before/ci-android/`（JUnit XML: 74 tests / 5 failures / 10 skipped、
  失敗ログ、Issue #21 スナップショット）。
- ローカル JVM ベースライン: `quality/phase15_1/before/jvm-xml/`（123 suites / 645 tests / 0 failures、既存 JVM は緑）。
- 決定的な sanitizer 再現: `quality/phase15_1/before/sanitizer-probe-before.txt`（`147f6db` の
  `PrivacySanitizer` に `"検証ガウス123456789012 の法則"` を渡すと `FLAG` + `[REDACTED_ID]`）。
- 文字化け証拠: `quality/phase15_1/before/companion-memory-mojibake.txt`（`CompanionMemory.java` の `????` 2 行）。

## 2. JVM テスト・lint・ビルド

```powershell
# 対象テスト（修正確認）
cmd /c "gradlew.bat --offline testDebugUnitTest --tests dev.engawa.policy.PrivacySanitizerTest --tests dev.muse.plus.Phase15PrivacyIntegrationTest --tests dev.muse.plus.Phase15ApiReliabilityContractTest --tests dev.muse.plus.AppWipeTest --tests dev.muse.plus.ShadowEvaluationLogTest"
# 全 JVM + lint + debug/AndroidTest APK + release Java compile
cmd /c "gradlew.bat --offline testDebugUnitTest lintDebug assembleDebug assembleDebugAndroidTest compileReleaseJavaWithJavac"
```

期待結果（実測は [PHASE15_1_QUALITY_RECOVERY_REPORT.md](PHASE15_1_QUALITY_RECOVERY_REPORT.md)）:

- JVM: **123 suites / 647 tests / 0 failures / 0 errors / 0 skipped**（既存 645 + 新規回帰 2。テスト削除・skip・
  既存期待値の緩和なし）。
- `lintDebug`: **0 errors**。
- `assembleDebug`, `assembleDebugAndroidTest`, `compileReleaseJavaWithJavac`: 成功。

## 3. 専用 Android 15 エミュレーター

### 3.1 作成と起動（独立 AVD ホーム・専用ポート）

```powershell
$sdk = $env:ANDROID_HOME
$avdHome = "$env:TEMP\opencode\avd-phase15-release"
New-Item -ItemType Directory -Force -Path $avdHome | Out-Null
$env:ANDROID_AVD_HOME = $avdHome
"no" | & "$sdk\cmdline-tools\latest\bin\avdmanager.bat" create avd --name Phase15QA `
  --path "$avdHome\Phase15QA.avd" --package "system-images;android-35;default;x86_64" --force
# config.ini: disk.dataPartition.size=6G, vm.heapSize=256M（メモリは起動引数 -memory 2560 で指定）
Start-Process "$sdk\emulator\emulator.exe" -ArgumentList @('-avd','Phase15QA','-port','5580','-no-window',
  '-gpu','swiftshader_indirect','-no-snapshot','-no-audio','-no-boot-anim','-memory','2560')
& "$sdk\platform-tools\adb.exe" -s emulator-5580 wait-for-device
& "$sdk\platform-tools\adb.exe" -s emulator-5580 shell getprop sys.boot_completed   # 1 になるまで待つ
```

### 3.2 ビルド・インストール（CI と同じ条件）

```powershell
cmd /c "gradlew.bat --offline -p tests\screen-fixture assembleDebug"
$adb = "$sdk\platform-tools\adb.exe"
& $adb -s emulator-5580 install -r -t tests\screen-fixture\build\outputs\apk\debug\MuseFixture-debug.apk
& $adb -s emulator-5580 install -r -t app\build\outputs\apk\debug\app-debug.apk
& $adb -s emulator-5580 install -r -t app\build\outputs\apk\androidTest\debug\app-debug-androidTest.apk
```

### 3.3 個別再現（QUALITY_FREEZE の3コマンド、各実行前に `pm clear dev.muse.plus`）

```powershell
& $adb -s emulator-5580 shell pm clear dev.muse.plus
& $adb -s emulator-5580 shell am instrument -w -r -e class `
  'dev.muse.plus.NarrativeTest#deletingAWorkRemovesDerivedRecordsAndTaggedMemories' `
  dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner
& $adb -s emulator-5580 shell pm clear dev.muse.plus
& $adb -s emulator-5580 shell am instrument -w -r -e class `
  'dev.muse.plus.Phase11MemoryStage2DeviceTest#companionMemoryGroundingAbstentionAndShadowMetrics' `
  dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner
& $adb -s emulator-5580 shell pm clear dev.muse.plus
& $adb -s emulator-5580 shell am instrument -w -r -e class dev.muse.plus.StoreTest `
  dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner
```

期待: それぞれ `OK (1 test)`, `OK (1 test)`, `OK (4 tests)`（成果物 `quality/phase15_1/after/individual-*.txt`）。

### 3.4 全 Android 15 回帰（CI と同じ 74 tests、`UpgradeFrom051Test` 除外・screen fixture 有効）

```powershell
& $adb -s emulator-5580 shell am instrument -w -r -e notClass dev.muse.plus.UpgradeFrom051Test `
  -e rebindFixtureService true dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner
```

期待: **64 passed / 0 failed / 10 skipped（既存のオプトイン試験スキップのまま）**、`OK (74 tests)`。
CI の 59 passed / 5 failed / 10 skipped から失敗5件のみ解消。成果物:
`quality/phase15_1/after/full-android-instrumentation-raw.txt` と派生 `full-android-test-results.xml`。

### 3.5 プロセスkill / 再起動回復（任意オプトイン `phase15Kill=1`、専用エミュレーターのみ）

```powershell
& $adb -s emulator-5580 shell pm clear dev.muse.plus
& $adb -s emulator-5580 shell am instrument -w -r -e phase15Kill 1 -e class `
  'dev.muse.plus.Phase15DeletionRestartDeviceTest#phase1_deleteAllThenAbruptProcessKill' `
  dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner
# 期待: Process crashed. / pid が空（Runtime.halt(0) による意図的終了）
& $adb -s emulator-5580 shell am instrument -w -r -e phase15Kill 1 -e class `
  'dev.muse.plus.Phase15DeletionRestartDeviceTest#phase2_restartRecoveryLeavesNoRecallableMemory' `
  dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner
# 期待: OK (1 test)
```

### 3.6 専用エミュレーター 31 分連続稼働

```powershell
& $adb -s emulator-5580 shell pm clear dev.muse.plus
& $adb -s emulator-5580 shell rm -rf /sdcard/Download/engawa-phase7
& $adb -s emulator-5580 shell am instrument -w -r -e engawaCoViewing true -e engawaCoViewingMinutes 31 `
  -e class 'dev.muse.plus.CoViewingProductDeviceTest#thirtyMinuteCoViewingTrial' `
  dev.muse.plus.test/androidx.test.runner.AndroidJUnitRunner
& $adb -s emulator-5580 pull /sdcard/Download/engawa-phase7 ...
```

オフライン計数モデルのみ（有料 API 0、`actualApiCalls=0`）。結果は
`quality/phase15_1/after/soak-coving-31min-*`。実機 Motorola edge 40 の 30/60/120 分とは別物。

## 4. 独立プライバシー・fault プローブ再実行

```powershell
# 12 privacy probes（research/continuous-independent-audit 505e3eb の probes を一時コピーし、
# engawa/tools/phase15/AuditPrivacyProbeTest.java に差し替え）
python -B -X utf8 "$env:TEMP\opencode\phase15_1-audit-adapted\run_privacy_probes.py" `
  --repo "C:\Users\junca\AppData\Local\Temp\opencode\phase15-release-reliability" --ref fix=39e8cb0 `
  --out "$env:TEMP\opencode\phase15_1-probe-out\privacy" --require fix=pass

# runtime reliability replay（research/runtime-reliability-replay 23bd0be を一時コピーし、
# engawa/tools/phase15/apply_runtime_flip.py を FaultInjectionTest.java に適用）
python -B -X utf8 "$env:TEMP\opencode\phase15_1-runtime\runner\run_replay_suite.py" `
  --repo "C:\Users\junca\AppData\Local\Temp\opencode\phase15-release-reliability" --ref 39e8cb0 `
  --out "$env:TEMP\opencode\phase15_1-probe-out\runtime"
```

期待: privacy **12/12**、runtime **28/28**（FaultInjectionTest 25/25、`MEM-02`/`MEM-03` PASS、24h/72h 仮想時間
違反 0）。成果物は `quality/phase15_1/after/audit-privacy-probes/` と `after/runtime-replay/`。

## 5. 旧 0.5.1 JSON 移行・同一署名更新（実測: 一時試験鍵で成功）

- 継続署名鍵は **未登録**（オーナーが GitHub Actions Secrets に登録するまで `release-signed-apk` は署名 APK を
  生成しない）。鍵・パスワードはリポジトリ・ログ・証跡へ保存しない。手順は [SIGNING.md](SIGNING.md) と
  `ci/new-signing-key.sh`、検証は `ci/check-upgrade.sh` のまま。
- 公開旧版 `v0.5.1-preview` は CI デバッグ鍵で署名されており上書き不可。今回、CI と同じ検証を専用
  エミュレーター `emulator-5580` で一時試験鍵を使って実施し、**全段階成功**した
  （`quality/phase15_1/after/upgrade-check.log`、合成データのみの `after/upgrade-051-seed/`）:
  1. 公開 APK `Engawa-0.5.1-preview.apk` を取得し SHA-256 が
     `09940282e8784df164e707b978ab6786fe6b62c86dd5de5bed3366c80e2e8879` に一致することを確認。
  2. 0.5.1 ソース `1bf2881` を一時取得し、`ci/prepare-upgrade.sh` と同じ方法で
     native build を除去して `ci/upgrade/SeedFrom051.java` を追加し、
     `gradlew --offline --no-daemon :app:assembleDebugAndroidTest` で旧側テスト APK をビルド
     （`old-test-build.log`、922,323 bytes）。
  3. 一時試験鍵（check/other）を一時ディレクトリで生成し、公開 APK・旧テスト APK・今回の debug APK・
     AndroidTest APK を `apksigner` で再署名。終了時に一時鍵を削除。
  4. 手順: 公開 0.5.1 に別鍵 0.6 → 拒否（`INSTALL_FAILED_UPDATE_INCOMPATIBLE`）。試験鍵 0.5.1 を入れ、
     `SeedFrom051#seedAsA051User` を実行して 0.5.1 自身のコードで記憶6件・設定・物語・日記・生活・予算を
     書き出し、`files/upgrade-051/{export,entries,narrative,prefs}.json` を取得（export 6件）。
     別鍵 0.6 → 拒否・DB 保持。同一試験鍵で 0.6.0-dev に上書き → `UpgradeFrom051Test#updatedOver051`
     （`upgradeStage=updated`）**OK (1 test)**。強制停止 → `restartedAfterForceStop` **OK (1 test)**。
     アンインストール → 0.6 新規インストール → 0.5.1 の `export.json` を取り込み →
     `reinstalledAndImported051Export` **OK (1 test)**（6件復元・二重取り込みなし）。
- 上記は **リリース用継続署名鍵での試験ではない**。オーナーが Secrets（`ENGAWA_KEYSTORE_B64` /
  `ENGAWA_KEYSTORE_PASSWORD`）を登録し `engawa/ci/release-signing-cert.sha256` を記録した後、
  `release-signed-apk` ジョブと [PHASE15_1_REAL_DEVICE_CHECKLIST.md](PHASE15_1_REAL_DEVICE_CHECKLIST.md) で
  署名 APK の証明書 SHA-256・APK SHA-256・同一鍵上書き更新を確認する。

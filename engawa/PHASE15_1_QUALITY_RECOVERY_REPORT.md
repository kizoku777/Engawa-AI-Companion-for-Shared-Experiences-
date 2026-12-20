# Phase 15.1 品質回復レポート（Issue #21 / Android 15 回帰5件）

実施日: 2026-12-20 / ブランチ: `fix/phase15-release-reliability`（基点 `origin/main` = `147f6db`）/
修正コミット: `39e8cb0`（本レポート等の文書・証跡は後続コミット）。
関連: [品質ゲート](../QUALITY_FREEZE.md) · [再現手順](REPRODUCE_PHASE15_1.md) ·
[失敗事例](FAILURE_CASES_PHASE15_1.json) · [回復マトリクス](QUALITY_RECOVERY_MATRIX.csv) ·
[実機チェックリスト](PHASE15_1_REAL_DEVICE_CHECKLIST.md) · [証跡](quality/phase15_1/README.md)

## 1. 結論（要約）

- Issue #21 の Android 15 回帰 **5件すべてを根本修正**した。テストの削除・skip 追加・既存期待値の緩和は行っていない。
- 原因は2つに集約された:
  1. **QR-01**: Phase 15 で追加した `PrivacySanitizer` の 12 桁 MyNumber 検出が、日本語の語に直接続く通常の
     12 桁 ID/マーカー（起動直後のエミュレーターでは `System.nanoTime()` が 12 桁になる）まで MyNumber と
     誤判定し、AI 由来の記憶を `Rules.confidential` で保存拒否、インポート本文を `Rules.redact` で
     `[REDACTED_ID]` に置換していた。NarrativeTest 1件・StoreTest 3件の失敗はすべてこの一因。
  2. **QR-02**: Phase 15 のコミット `2dc02ad` が `CompanionMemory.java` の日本語文字列（棄権メッセージと
     legacy ラベル）を `?` に文字化けさせていた。Phase11MemoryStage2DeviceTest の失敗原因。
- 専用 Android 15 エミュレーター（AVD `Phase15QA` / `emulator-5580`、API 35）で:
  - 個別再現3コマンド: `NarrativeTest` 1/1、`Phase11MemoryStage2DeviceTest` 1/1、`StoreTest` 4/4 すべて成功。
  - **全端末回帰: 74 tests / 64 passed / 0 failed / 10 skipped**（スキップは既存のオプトイン試験のみ、CI と同じ。
    CI の 59 passed / 5 failed / 10 skipped から失敗5件のみ解消）。
  - プロセス kill/再起動回復: phase1 `Runtime.halt(0)` による `Process crashed.`、phase2 再起動後 `OK (1 test)`。
  - 31 分連続稼働: **成功**（31分設定・実時間 1,860.529 秒、620 frames / decisions、`actualApiCalls=0`、PSS 35,539→37,342 kB、`OK (1 test)`）。
- ローカル検証: JVM **123 suites / 647 tests / 0 failures / 0 errors / 0 skipped**（既存645維持 + 新規回帰2）、
  `lintDebug` **0 errors / 40 warnings**、`assembleDebug` / `assembleDebugAndroidTest` /
  `compileReleaseJavaWithJavac` 成功。独立プライバシープローブ **12/12**、fault プローブ **25/25**
  （runtime replay 28/28、24h/72h 仮想時間違反0、有料/外部 API 呼び出し0）。
- **未完了のリリースゲート**: 継続署名鍵が Actions Secrets に未登録のため署名 APK・リリース鍵での同一署名更新は
  未実施（手順のみ整備、オーナー作業待ち）。Motorola edge 40 実機 30/60/120 分は **未実施**（チェックリスト更新済み）。
  0.5.1 移行・同一鍵更新経路: **成功**（一時試験鍵で公開 v0.5.1-preview → 0.6.0-dev の上書き更新、強制停止後の再起動、新規インストール + 0.5.1 JSON インポート6件・重複なしを確認。継続署名鍵は未登録のためリリース署名 APK・リリース鍵での更新は未実施）。
- 品質凍結の解除・`0.6.0-preview` 公開・タグ作成・main へのマージは **行っていない**（レビュー用 PR のみ）。

## 2. 根本原因と修正

### 2.1 QR-01: MyNumber 検出の誤爆（12 桁の通常データ消失）

Phase 15 (`2dc02ad`) の `PrivacySanitizer.MYNUMBER_CANDIDATE` は、境界条件が ASCII 英数字のみを除外していた:

```
(?<![0-9A-Za-z])(?<!\d[ \-])\d(?:[ \-]?\d){11}(?![0-9A-Za-z])(?![ \-]\d)
```

そのため `"検証ガウス" + System.nanoTime()` のように日本語語へ直接連結した 12 桁の通常 ID でも
`MY_NUMBER` に一致した。Android の `System.nanoTime()` は起動からの単調時間で、起動後およそ 100〜999 秒
（1.7〜16.7 分）の間は 12 桁になる。CI の Android 15 テストは起動約3〜4分後に走るため、テストが作る
`"検証ガウス" + System.nanoTime()`、`"思い出" + System.nanoTime()`、`"削除試験" + System.nanoTime()`、
`"再起動確認" + System.nanoTime()` がすべて 12 桁になり、次の連鎖で5件中4件が失敗していた:

- `Rules.confidential(body)` が true → `Store.write` が非 user 行（`ai`）を黙って拒否 (`return -1`)
  → Narrative のタグ付き行が入らず `deleteWorkEntries` が 0（NarrativeTest）。
  → StoreTest のランキング用2行が両方消え `related()` が空（`sharedExperienceFromSameAppRanksFirst`）。
  → 推測記憶（confidence 80）が入らず再オープン時の `orElseThrow`（`disabledAndInferred...`）。
- `Store.importMemories` は全ソースを `Rules.redact` するため、エクスポートした user 行の 12 桁が
  `[REDACTED_ID]` に化け、本文一致検索が失敗（`savesMergesSearchesEditsExportsImportsAndDeletes`）。

決定的な再現（`quality/phase15_1/before/sanitizer-probe-before.txt`）:
`PrivacySanitizer.redact("検証ガウス123456789012 の法則")` → `"検証ガウス[REDACTED_ID] の法則"`（誤爆）。

**修正** (`PrivacySanitizer.addMyNumberFindings`):

- 12 桁候補の直前・直後が Unicode の文字/数字（日本語を含む）または `_` に直接接している場合、それは通常の
  語に埋め込まれた ID/マーカーとして扱い、MyNumber と判定しない。
- ただし同一行の前後24文字以内に明示的な MyNumber ラベル（`マイナンバー` / `個人番号` / `my number` /
  `mynumber`）がある場合は、日本語に直接連結していても MyNumber として検出・伏字化する。
- 単独または空白・記号で区切られた12桁（既存合成ベクタ `"123456789012"`、`"1234 5678 9012"`、
  `"１２３４－５６７８－９０１２"`）は従来どおり検出する。カード/電話/メール/OTP/API キー/秘密割当の
  各検出器は変更していない。
- 結果: 通常の12桁マーカーは保存・インポート・検索で保持され、明示ラベル付き MyNumber と既存 46 正例/28 負例は
  維持される（`quality/phase15_1/after/sanitizer-probe-after.txt`）。トレードオフとして、ラベルも区切りもない
  12桁が日本語に直接連結しただけのテキスト（例: `"私の123456789012は秘密"`）は自動検出しない。誤爆による
  正常データ消失を避けるための境界仕様であり、明示ラベル・区切り・単独値は引き続き保護する。

### 2.2 QR-02: `CompanionMemory` の日本語文字列破損

Phase 15 の `2dc02ad` で `CompanionMemory.java` の2行が ASCII `?` の連続に置換されていた
（`quality/phase15_1/before/companion-memory-mojibake.txt`）:

- `promptContext()` の棄権文: 正 `"関連する記憶は見つからなかった（推測で補わない）"` → 誤 `"????????????????????????"`
- `legacyPrompt()` の出典ラベル: 正 `"利用者の記憶"` / `"Engawaの推測（未確認）"` → 誤 `"??????"` / `"Engawa????????"`

**修正**: 元の UTF-8 文字列を戻し、`CompanionMemory.ABSTAIN_MESSAGE` / `LEGACY_USER_LABEL` /
`LEGACY_AI_LABEL` の単一定数にして `promptContext()` / `legacyPrompt()` から参照。JVM テストで定数値を検証し、
再発時はエミュレーター不要で検出できるようにした。

### 2.3 回帰テスト（削除・skip・期待値緩和なし）

- `PrivacySanitizerTest.twelveDigitIdsGluedToOrdinaryTextAreNotTreatedAsMyNumber`:
  失敗した4種のマーカー形状 + 作品タグ形状 + `user_` + 全角混在を `containsSensitive=false` かつ `redact` 不変で検証。
  単独・空白区切り・全角・明示ラベル付き12桁は引き続き検出/伏字化。長い数字列・16桁スペース区切りは従来どおり非検出。
- `Phase15PrivacyIntegrationTest.normalTwelveDigitMarkersSurviveAndAbstentionMessagesStayEncoded`:
  `Rules.confidential` / `Rules.redact` の統合確認、`CompanionMemory` 3定数の文字列一致（`見つからなかった` を含む）。
- 既存645件の JVM テスト、既存の Android 15 テスト74件（スキップ10件を含む）は変更せず維持。

## 3. Issue #21 対象5件の結果

| # | テスト | CI（修正前） | 修正後の個別実行 | 修正後の全回帰 |
| --- | --- | --- | --- | --- |
| 1 | `NarrativeTest.deletingAWorkRemovesDerivedRecordsAndTaggedMemories` | FAIL expected 1 actual 0 | **OK (1 test)** | passed |
| 2 | `Phase11MemoryStage2DeviceTest.companionMemoryGroundingAbstentionAndShadowMetrics` | FAIL abstention is stated without fabrication | **OK (1 test)** | passed |
| 3 | `StoreTest.savesMergesSearchesEditsExportsImportsAndDeletes` | FAIL NoSuchElementException | **OK (4 tests: StoreTest)** | passed |
| 4 | `StoreTest.sharedExperienceFromSameAppRanksFirst` | FAIL AssertionError | OK (included above) | passed |
| 5 | `StoreTest.disabledAndInferredMemoriesSurviveReopeningTheDatabase` | FAIL NoSuchElementException | OK (included above) | passed |

- 修正前: CI run 50588679530（`quality/phase15_1/before/ci-android/`）**74 tests / 59 passed / 5 failed / 10 skipped**。
- 修正後: 専用エミュレーター（`emulator-5580`、AVD `Phase15QA`、API 35）**74 tests / 64 passed / 0 failed /
  10 skipped**、`Time: 255.017`、`OK (74 tests)`。スキップ10件は CI と同じ既存オプトイン試験
  （`AsrRealDecodeDeviceTest`, `CoViewingProductDeviceTest`, `ContinuousSoakTest`, `EmbodiedBodyDeviceTest`,
  `Phase10EndToEndTrialDeviceTest`, `Phase15DeletionRestartDeviceTest` 2件, `PlaybackTest`, `SileroVadDeviceTest`,
  `WalkTest`）。
- 個別実行時のエミュレーター uptime は **795 秒**（12 桁 `System.nanoTime()` 窓内）で、CI 失敗条件を再現できる
  状態だった。決定的な修正前後比較は `quality/phase15_1/before/sanitizer-probe-before.txt` と
  `after/sanitizer-probe-after.txt`。

## 4. 検証結果（JVM / ローカル / エミュレーター / 未実施）

### 4.1 JVM・ビルド

| 項目 | 結果 |
| --- | --- |
| JVM 全テスト (`testDebugUnitTest`) | **123 suites / 647 tests / 0 failures / 0 errors / 0 skipped**（既存645 + 新規2。`after/jvm-xml/`, `after/jvm-summary.json`） |
| 対象テスト | `PrivacySanitizerTest` 9/9、`Phase15PrivacyIntegrationTest` 6/6、`Phase15ApiReliabilityContractTest` 4/4、`AppWipeTest` 4/4、`ShadowEvaluationLogTest` 8/8（+ 全スイート内の既存645） |
| `lintDebug` | **0 errors / 40 warnings**（`after/lint-summary.txt`、ベースラインと同じ警告数） |
| `assembleDebug` | 成功、`app-debug.apk` **108,903,301 bytes**、SHA-256 `086cd46b2e720b9da4f7dc66a263f5ca94426a2621a01e73c719584a1e7b8ea4` |
| `assembleDebugAndroidTest` | 成功、`app-debug-androidTest.apk` **1,862,208 bytes**、SHA-256 `631a46fe199bfc920b2bdcf5d24b63192d1a3ae3c446b846a1e78df45d7fa92d` |
| `compileReleaseJavaWithJavac` | 成功（リリースビルドは LEGACY 既定・DISTILLED 封印のまま。署名・公開なし） |
| コマンド全体 | `BUILD SUCCESSFUL in 6m 30s`（`after/build-summary.txt`） |

### 4.2 プライバシー・fault プローブ（独立研究を一時コピーで再利用、研究ブランチは未変更）

- 適応版プライバシープローブ: **12 tests / 0 failures / 0 errors**（ref `39e8cb0`、118.7 秒、
  `after/audit-privacy-probes/SUMMARY.json`）。PS-01 構造化 PII、ワイルドカード遮断、自動 PII 拒否、
  kill/再起動回復、DB 書込/消去失敗の fail-closed、起動時回復、二重削除・照合、古い narrative save、
  `prepareForWipe`、同意撤回、インポート全ソースのサニタイズを含む。
- Runtime reliability replay: **28 tests / 0 failures / 0 errors**（121.3 秒、`after/runtime-replay/SUMMARY.json`）。
  `FAULT_INJECTION_RESULTS.json`: **total=25, pass=25, fail=0, desired_behavior_pass_rate=1.0**、
  `MEM-02 PASS`（`recalled_after_restart=false; store_rows_after_clear=0; queued_erase_lost_on_kill=false`）、
  `MEM-03 PASS`。`LONGRUN_RESULTS.json`: 24h 仮想 17,280 events / 72h 仮想 51,840 events、stop/resume 11回、
  safety_violations **0**。paid/external API calls **0**。
- PS-01 合成ベクタ: 46/46 正例検出・0/28 誤検出（`PrivacySanitizerTest` 内で継続確認）。
- 既定設定: `LEGACY` 既定、`DISTILLED` 封印、SHADOW はデバッグ限定のまま（`Phase15ApiReliabilityContractTest` 等）。
  新規ユーザー設定・新規フラグ・新機能・アニメーション統合は追加していない。

### 4.3 専用 Android 15 エミュレーター

- 専用 AVD `Phase15QA` を独立 `ANDROID_AVD_HOME`（`avd-phase15-release`）に作成し、`-port 5580`
  （adb serial `emulator-5580`、API 35、x86_64、WHPX、swiftshader_indirect、no-snapshot）で起動。
  他セッションの `emulator-5554`（EngawaP7）と `emulator-5584`（MuseCI10）には操作・wipe・インストールを
  行っていない。エミュレーター情報は `after/emulator-Phase15QA-info.txt`。
- screen-fixture `dev.muse.fixture` をビルド・インストールし、CI と同じ引数
  `notClass=dev.muse.plus.UpgradeFrom051Test`, `rebindFixtureService=true` で全回帰を実行。
  結果は `after/full-android-instrumentation-raw.txt`（UTF-8 変換）と派生 `full-android-test-results.xml`。
  screen fixture テスト `permittedReaderScreenReachesMockObservation` と周期キャプション
  `periodicViewingReadsBothQuietCaptionsWithoutAnExtraAiEvaluation` は全回帰内で passed。
- プロセス kill/再起動: `Phase15DeletionRestartDeviceTest` phase1 は `Runtime.halt(0)` により
  `INSTRUMENTATION_RESULT: shortMsg=Process crashed.`、`pidof dev.muse.plus` は空。phase2 は
  `OK (1 test)`（`after/kill-restart-phase1.txt`, `after/kill-restart-phase2.txt`）。
- 31 分連続稼働（`CoViewingProductDeviceTest#thirtyMinuteCoViewingTrial`、`engawaCoViewing=true`、
  `engawaCoViewingMinutes=31`、オフライン計数モデル）: **成功**。`Time: 1,860.529`、`OK (1 test)`、
  `elapsedMs=1860002`、`frames=620`、`engineSteps=620`、`decisions=620`、`spoken=1`、`speechCandidates=1`、
  `modelRequests=44`、`actualApiCalls=0`・`actualCostUsd=0.0`、`engineMeanMs=3.7371`、`engineMaxMs=83.071`、
  `engineBytes=43729`、PSS `35,539 → 37,342 kB`（+1,803 kB < 96 MiB 基準）、Java `2,776 → 3,720 kB`、
  native `6,213 → 6,751 kB`。1分ごとの `coving_progress` と最終 `coving_final` は
  `quality/phase15_1/after/soak-coving-31min/engawa-phase7/` に保存（`soak-coving-31min-raw.txt` は
  1 test の計測結果）。
- **実機（Motorola edge 40）: 未実施**。実機 30/60/120 分、電池・発熱・FPS・実画面/実音・人手評価は未検証であり、
  エミュレーター結果を実機検証として扱わない。チェックリストは
  [PHASE15_1_REAL_DEVICE_CHECKLIST.md](PHASE15_1_REAL_DEVICE_CHECKLIST.md) を参照。

### 4.4 旧 0.5.1 移行・同一署名更新

**結果: 成功（一時試験鍵、`quality/phase15_1/after/upgrade-check.log`）。** 手順は `ci/prepare-upgrade.sh` と
`ci/check-upgrade.sh` を専用エミュレーター `emulator-5580` 向けに Python で忠実に再実行した（スクリプト本体・
ワークフローは未変更）。公開 `v0.5.1-preview` APK の SHA-256 が `09940282…2e8879` に一致することを確認し、
0.5.1 ソース（`1bf2881`）に `SeedFrom051.java` だけを加えてビルドしたテスト APK で、0.5.1 自身のコードが
記憶6件・設定・物語・日記・生活・予算使用量を書き出した（`upgrade-051-seed/`、合成データのみ）。

1. 公開 0.5.1（CI デバッグ鍵）に別鍵の 0.6 を上書き → `INSTALL_FAILED_UPDATE_INCOMPATIBLE` で拒否、データ保持。
2. 試験鍵で署名した 0.5.1 が `SeedFrom051` を実行し、JSON 4種（export 981B、entries 1331B、narrative 260B、prefs 2054B）を書き出し、export は記憶6件。
3. 別鍵の 0.6 を上書き → 拒否、`databases/muse.db` 保持。
4. 同一試験鍵で 0.6.0-dev に上書き → `UpgradeFrom051Test#updatedOver051` **OK (1 test)**（設定・記憶・物語・日記・
   権限・予算・Qwen 削除確認・端末内のみ動作・ペルソナ保存を確認）、`done-updated` あり。
5. 強制停止（pid 消滅）後の新規プロセス → `restartedAfterForceStop` **OK (1 test)**、`done-restarted` あり。
6. アンインストール → 0.6 新規インストール → 0.5.1 の `export.json` を `files/upgrade-051/` に投入 →
   `reinstalledAndImported051Export` **OK (1 test)**（6件復元、2回取り込みでも重複なし、`done-reinstalled` あり）。

試験用の一時鍵・パスワードは一時ディレクトリのみで生成・使用し、終了時に削除した（リポジトリ・ログ・証跡に
含めない）。**継続署名鍵は GitHub Actions Secrets に未登録**のため、リリース用継続鍵での署名 APK 生成・同一鍵
上書き更新の確認は未実施であり、オーナーによる Secrets 登録後に `release-signed-apk` ジョブと
[PHASE15_1_REAL_DEVICE_CHECKLIST.md](PHASE15_1_REAL_DEVICE_CHECKLIST.md) の手順で実施する。

### 4.5 CI 再現性

- ワークフロー `.github/workflows/engawa-android.yml` は変更していない。`debug-apk`（JVM + lint +
  assembleDebug）、`android-tests`（`ci/setup-android.sh` → `ci/run-android-tests.sh`）、`upgrade-from-051`
  （`ci/prepare-upgrade.sh` + `UPGRADE_CHECK=1 ci/run-android-tests.sh`）、`release-signed-apk`
  （鍵未登録時は署名 APK なし）で構成される。
- ローカルで CI と同じ JVM/lint/assemble、Android 15 の 74 テスト（同じ除外・fixture 引数）、kill/restart、
  31 分 soak、独立プローブを実行し、CI 失敗の再現と解消を確認した。
- 修正前 CI: run 50588679530（main `a81a3cb`、JVM/lint/debug APK/upgrade-from-051 成功、Android 15 のみ 5 失敗、
  release-signed-apk は鍵未登録で署名なし）。
- このブランチは `fix/**` のため push 単独ではワークフローが起動しない（トリガーは main/feature/chore と
  pull_request）。レビュー PR 作成により `pull_request` の CI（debug-apk / android-tests / upgrade-from-051）が
  走る。PR の CI 結果は同 PR の Checks を参照（本レポートのローカル検証は同じコマンド・引数・テスト数で実施済み）。

## 5. APK 容量・同梱物監査

- 基準（CI run 50588679530 の debug APK）: 108,900,969 bytes。修正後ローカル debug APK:
  **108,903,301 bytes**（+2,332 bytes、コード修正と定数追加のみ。テスト・証跡・新しいアセットは APK 非同梱）。
- 内訳（`after/apk-audit.txt`、合計 704 entries）: 圧縮で大きい順に
  `lib/x86_64/libonnxruntime.so` 18.15 MB、`lib/arm64-v8a/libonnxruntime.so` 15.99 MB、
  ML Kit OCR native 2 本（x86_64 11.63 MB / arm64 11.06 MB）、`classes*.dex` 合計 11.53 MB、
  `libsherpa-onnx-*` / `libtensorflowlite_jni.so` / `onnxruntime4j` など既存ネイティブ、
  `assets/mlkit-google-ocr-models` 2.57 MB、`assets/engawa` 6.12 MB（163 ファイル、既存キャラクター素材）、
  `assets/veranda` 1.10 MB、`assets/models` 0.22 MB（2 JSON）、`assets/notices` 0.10 MB、
  `assets/personality` 0.012 MB、`kotlin/` 等。
- 不要物・研究物の混入チェック: エントリ名に `research`, `portable`, `character-animation`, `stage4`,
  `fixture`, `androidTest`, `qwen`, `llama`, `gguf`, `yamnet`, `sensevoice`, `pcm`, `soak` は **0 件**。
  `assets/engawa/expansion/poses/protest.webp` のみ名前が `test` を含むが既存キャラクター素材。
  screen-fixture APK・テスト APK・証跡ディレクトリ・研究スクリプトは APK に含まれない。
- 容量上の注意: APK の大部分は既存の OCR/ASR native と既存素材。品質凍結中のため削除・再構成は行っていない。
  将来の容量削減候補は、使われていない旧素材や ABI 別配布の検討だが、別タスク・オーナー判断とする。

## 6. リリース準備と残るゲート

| ゲート | 状態 |
| --- | --- |
| Issue #21 の5件修正・個別/全回帰 | **完了（専用 Android 15 エミュレーター）** |
| 既存 JVM 645 維持 + 新規回帰 | **完了（647/647）** |
| lint 0 errors / build / release compile | **完了** |
| 12 privacy probes / 25 fault probes / 24h・72h 仮想 | **完了** |
| kill/restart 回復 | **完了（専用エミュレーター）** |
| 31 分連続稼働（専用エミュレーター） | **完了（成功: 1,860.529 秒、620 frames、API 0回、PSS +1,803 kB）** |
| 旧 0.5.1 JSON 移行・同一鍵更新経路 | **完了（一時試験鍵で成功）。リリース鍵での署名・更新はオーナーの Secrets 登録待ち** |
| 継続署名鍵の登録・署名 APK・リリース鍵更新 | **未完了（オーナーの Secrets 登録待ち。鍵はリポジトリ/ログに保存しない）** |
| main へのレビュー後マージ・main のみから RC | **未実施（レビュー PR で判断）** |
| Motorola edge 40 実機 30/60/120 分 | **未実施（チェックリスト更新済み）** |
| 0.6.0-preview 公開・タグ・品質凍結解除 | **未実施（オーナーの明示承認待ち）** |

## 7. 制約遵守

- 有料 API 0 回、GPU 使用なし、新機能・UI・新モデル・アニメーションの製品統合なし。
- 既定 `LEGACY`、`DISTILLED` 封印、既存タグ・研究ブランチ・他 worktree・他エミュレーターは未変更。
- `main` への直接 push・強制 push・リリース公開なし。テスト削除・skip 追加・安易な期待値変更なし。
- 既存の変更は Issue #21 修正と必要最小限の回帰テスト・証跡・ドキュメントに限定。

## 8. 成果物

- コード: `app/src/main/java/dev/engawa/policy/PrivacySanitizer.java`,
  `app/src/main/java/dev/muse/plus/CompanionMemory.java`
- テスト: `app/src/test/java/dev/engawa/policy/PrivacySanitizerTest.java`,
  `app/src/test/java/dev/muse/plus/Phase15PrivacyIntegrationTest.java`
- 証跡: `quality/phase15_1/`（before/after の CI XML・失敗ログ、JVM XML、sanitizer プローブ、端末 full/個別、
  kill/restart、31 分 soak、privacy/fault プローブ、APK 監査、エミュレーター情報）
- 文書: 本レポート、`REPRODUCE_PHASE15_1.md`、`FAILURE_CASES_PHASE15_1.json`、`QUALITY_RECOVERY_MATRIX.csv`、
  `PHASE15_1_REAL_DEVICE_CHECKLIST.md`、`README.md`、`README.en.md`、`DEVELOPMENT_STATUS.md`、
  `ENGAWA_ROADMAP.md`、`REPOSITORY_INDEX.md`、`DEVICE_TEST_REPORT.md`、`PROGRESS.md`、`RESEARCH_STATE.json`

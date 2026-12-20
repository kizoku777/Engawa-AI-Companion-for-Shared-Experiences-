# REGRESSION_REPORT — Unified Engawa Experience integration（2026-12-20）

- **対象ブランチ:** `integration/unified-engawa-experience`（worktree: `C:\Users\junca\AppData\Local\Temp\opencode\unified-engawa-experience`）
- **基点:** `origin/main` = `147f6dbe146af69590203f709ef2468d5d0776e9`（品質凍結中）
- **このブランチの主なコミット:** `3af672f`（Phase 1 fix `39e8cb0` の cherry-pick）、`98c79a7`（統合コード・テスト・ユーモア資産）、`7a438dc`（採用 UX `21ebee4` マージ）、`f2f5154`（視覚修復 `f0780a3` マージ）、本文書等を含む最終ドキュメント/証跡コミット
- **制約:** 有料 API 呼び出し **0 回**、GPU 学習なし、新規 Gradle 依存なし、`main` への push なし、強制 push なし、公開リリース/タグなし、既定フラグはすべて OFF。品質凍結は解除していない。
- **環境:** Windows / JDK 17 / Android SDK platform 35 / Gradle Wrapper 8.10.2（`--offline --no-daemon`）、`ANDROID_HOME=C:\Users\junca\AppData\Local\Android\Sdk`。Gradle テストは ASCII パスの worktree で実行（日本語パスではテストワーカーが `ClassNotFoundException` になる環境があったため）。

## 1. サマリー（このブランチで実測）

| 検証 | コマンド / 条件 | 結果 |
|---|---|---|
| JVM 単体テスト | `.\gradlew.bat --offline --no-daemon :app:testDebugUnitTest ...` | **142 suites / 763 tests / failures 0 / errors 0 / skipped 0**（136.8 s、`quality/unified/jvm-summary.json`、142 XML） |
| Android Lint | 同上 `:app:lintDebug` | **0 errors / 51 warnings**（`quality/unified/lint-results-debug.txt`、`lint-summary.txt`） |
| Debug APK | 同上 `:app:assembleDebug` | 成功。`engawa-0.6.0-dev-unified-debug.apk` **113,405,285 bytes**, SHA-256 `04c8d50368450d2ae28046f70603fc15f40d1518203fd60e2908b4582e66b826` |
| AndroidTest APK | 同上 `:app:assembleDebugAndroidTest`（後に最終ソースで再ビルド） | 成功。`engawa-0.6.0-dev-unified-androidTest.apk` **2,346,399 bytes**, SHA-256 `8e3c6ea970151b7d990a265cd0af0442029a81a7a96d30e3f0edee9d86a602fd` |
| Release Java コンパイル | 同上 `:app:compileReleaseJavaWithJavac` | 成功（リリース署名 APK は未作成） |
| 全体ビルド | 上記 5 タスク一括 | **BUILD SUCCESSFUL in 3m 54s**（`quality/unified/build-summary.txt`） |
| APK 監査 | zip エントリ走査 | 823 entries。研究/テスト用**ソース**の混入 0。ライセンス/README アセット 5、ユーモア TSV 2、キャラクターアセット 117 |
| Android 15 端末テスト（自前 AVD） | `EngawaUnifiedQA`（API 35, `default/x86_64`）= `emulator-5592` | 下表のとおり。**全件一括は 78 tests = 67 passed / 1 failed / 10 skipped（既存 opt-in スキップ）**。失敗 1 件は既存 `ScreenObservationTest.oneTapSeesReaderAndConversationOperatesIt`（下記 §4、未解決） |
| Phase 15.1 証跡（保持） | `39e8cb0` / `650a21b` 由来、`engawa/quality/phase15_1/after/` | JVM 647、Android 15 74 tests（64 pass / 0 fail / 10 skip）、kill/restart、31 分連続、privacy 12/12、fault 25/25 等（§5） |
| 有料 API / GPU / 人間評価 | 全期間 | **0 回 / なし / 0 名** |

> 品質凍結のゲート判断はオーナーが行う。本レポートは「どこまで実測し、どこが未検証・失敗か」を分離して記録する。

## 2. JVM 単体テスト（142 suites / 763 tests / 0 failures / 0 errors / 0 skipped）

- 実行ログ要約: `engawa/quality/unified/jvm-summary.json`、JUnit XML 142 ファイル: `engawa/quality/unified/jvm-xml/TEST-*.xml`。
- 前回の全件実行（PrivacySanitizer 修正前の作業ツリー）では 763 tests 中 2 件失敗（`Phase15ApiReliabilityContractTest` / `Phase15PrivacyIntegrationTest` のカード検出）。`PrivacySanitizer.addCardFindings` の再走査修正後に全 763 件成功。詳細は `FAILURE_CASES.json` `UNI-FIX-02`。
- 新規統合テスト（計 **28**）:

| テストクラス | 件数 | 主な確認内容 |
|---|---:|---|
| `UnifiedMemoryIntegrationTest` | 6 | 出典付き派生記憶・出典欠落拒否、L6/重要記憶保持と低価値アーカイブ、想起回数で confidence 非上昇、削除/再読込連鎖、StoryGraph digest の出典と削除時 rebuild、opt-in tombstone インポート |
| `UnifiedCognitionIntegrationTest` | 6 | Truth 支持/反証/対立/予測訂正、意見の user_pressure 拒否・冪等・削除連鎖、経験嗜好の有界更新、感情 45 分半減と永続化、関係性の不在非減点、reflection 出典 |
| `UnifiedHumorIntegrationTest` | 6 | 凍結 360 ケースパリティ（360/360）、48 特徴パリティ（<1e-6）、MLP/linear パリティ、統一安全ガード、永続拒否/クールダウン/飽和、内輪ネタ削除連鎖と無言身体 ID |
| `UnifiedPerceptionIntegrationTest` | 5 | 5 ドメイン分類、同意/オフライン/deviceOnly/画面消灯/熱 fail-closed、ローカル OCR 優先、`toAiRequest` 上限/画像除去、音響状態機械・重複統合、カード境界修正回帰 |
| `UnifiedBudgetGuardTest` | 3 | 60 時間/月推定（peak/off-peak、0–90% キャッシュ）、優先度抑制、同意撤回/オフライン/画面消灯/熱 SEVERE の優先 |
| `UnifiedExperienceEvaluationTest` | 2 | 合成 5 活動比較ログの不変条件、LEGACY/SHADOW 保持とハイブリッド動作 |
| **合計** | **28** | |

- Phase 7 マージ分の関連テスト（このブランチで成功）: `VisualQualityRecoveryRegressionTest` 4、`PortableControllerRecoveryTest` 2、`ImmersiveVerandaUxTest` 15。既存 Phase 15 テストでは `Phase15PrivacyIntegrationTest` 6、`Phase15ApiReliabilityContractTest` 4 を含む。
- 既存テストの削除・スキップ・緩和は行っていない。

## 3. Lint・ビルド・候補 APK

- **Lint:** `lintDebug` **0 errors / 51 warnings**。Phase 15.1 時点（0 errors / 40 warnings）から警告が増えたのは、マージした UX/描画コード由来（内訳上位: `DefaultLocale` 13、`SetTextI18n` 12、`ClickableViewAccessibility` 5、`ViewConstructor` 4 ほか）。エラーはない。全文: `quality/unified/lint-results-debug.txt`。
- **ビルド:** `:app:testDebugUnitTest :app:lintDebug :app:assembleDebug :app:assembleDebugAndroidTest :app:compileReleaseJavaWithJavac` → `BUILD SUCCESSFUL in 3m 54s`（`quality/unified/build-summary.txt`）。
- **候補 APK（debug、テスト署名）:**
  - `engawa-0.6.0-dev-unified-debug.apk`: **113,405,285 bytes**（108.15 MiB）、SHA-256 `04c8d50368450d2ae28046f70603fc15f40d1518203fd60e2908b4582e66b826`
  - `engawa-0.6.0-dev-unified-androidTest.apk`: **2,346,399 bytes**、SHA-256 `8e3c6ea970151b7d990a265cd0af0442029a81a7a96d30e3f0edee9d86a602fd`
  - **保存場所と git 管理:** ローカル worktree の `engawa/quality/unified/candidate/` に保存。debug APK は GitHub の 1 ファイル 100 MiB 制限を超えるため **コミットせず `.gitignore`** している（`candidate/.gitignore`）。`candidate/SHA256SUMS.txt` と `quality/unified/apk-audit.txt` はコミット対象。リリース署名鍵は未設定であり、これは公開用 APK ではない。
  - **注意（診断による再ビルド）:** androidTest APK は一時的な診断用テスト編集（後に revert）の後に `assembleDebugAndroidTest` を再実行した最終版のハッシュ。main の debug APK は初回フルビルドから変更なし。`build-summary.txt` に注記済み。
- **APK 内容監査:** 823 entries。`research/`・`test` ソースの混入 0。含まれる `.md` はパッケージライセンス/README 5 件（`assets/characters/aurora_pixel/LICENSE.md`, `assets/characters/itako/LICENSE.md`, `assets/engawa/LICENSE.md`, `assets/engawa/expansion/LICENSE.md`, `assets/models/stage7/README.md`）のみ。`assets/humor/` は TSV 2 ファイル（計 12,204 bytes）。`assets/characters/` 117 entries。

## 4. Android 15 エミュレーター検証（自前 AVD `EngawaUnifiedQA` / `emulator-5592`）

- 他作業の共有エミュレーターには触れず、AVD を新規作成（`pixel_6`, API 35 `default/x86_64`）。`-no-window -no-audio -no-boot-anim -gpu swiftshader_indirect -no-snapshot -no-snapshot-save`。エビデンス: `engawa/quality/unified/device/`（詳細と生ログは同ディレクトリ `README.md`）。
- テスト用 screen fixture は `engawa/tests/screen-fixture` をオフラインでビルドしてインストール（`MuseFixture-debug.apk` 14,053 bytes, SHA-256 `a818568caca124f60bf9f4ace7d2cea827907ab4d72482bdc9be1336c5181b46`）。

### 4.1 個別実行（成功）

| スコープ | 結果 | ログ |
|---|---|---|
| `UnifiedStoreDeviceTest`（新規 3 件: 最新 500 件超の記憶検索、opt-in tombstone インポート、派生 digest の出典と削除連鎖） | **OK (3 tests)**, 10.595 s | `device/unified-device-unifiedstore.txt` |
| `StoreTest` / `NarrativeTest` / `Phase11MemoryStage2DeviceTest` / `ConsentDeviceTest` / `CharacterPackTest` / `ActivityTest` / `OverlayTest` | **OK (20 tests)**, 26.757 s | `device/unified-device-regression.txt` |
| `UxAfterCaptureAndRegressionDeviceTest` + `Phase14DeviceTest` | **OK (4 tests)**, 93.485 s | `device/unified-device-ux-phase14.txt` |

### 4.2 全件実行（Phase 15.1 CI と同じ条件: `-e notClass dev.muse.plus.UpgradeFrom051Test -e rebindFixtureService true`）

| 実行 | 結果 | 備考 |
|---|---|---|
| 1 回目（fixture 未インストール） | 78 tests / **6 failures** | 全 6 件が `ActivityNotFoundException {dev.muse.fixture/dev.muse.fixture.Reader}`。fixture 未導入の環境要因（`device/unified-device-full.txt`） |
| 2 回目（fixture 導入後） | 78 tests / **1 failure** | `ScreenObservationTest.oneTapSeesReaderAndConversationOperatesIt`（`device/unified-device-full-with-fixture.txt`） |
| 3 回目（再現確認） | 78 tests = **67 passed / 1 failed / 10 skipped** | 同じ 1 件。スキップ 10 件は Phase 15.1 ベースラインと同じ opt-in スキップ（`device/unified-device-full-run3.txt`） |

- ベースライン（Phase 15.1、`39e8cb0`、`emulator-5580`）の全件ログでは 74 tests = 64 passed / 0 failed / 10 skipped で、本ブランチの 78 tests は新規 `UnifiedStoreDeviceTest` 3 件 + `UxAfterCaptureAndRegressionDeviceTest` 1 件分多い。

### 4.3 未解決の失敗 1 件 — `ScreenObservationTest.oneTapSeesReaderAndConversationOperatesIt`

- **症状:** `rebindFixtureService=true` 指定時、`await("spontaneous bubble", field(overlay,"bubble").contains("ガウス"))` が 35 秒でタイムアウト（`ScreenObservationTest.java:218`、await ヘルパー :194）。単独メソッド実行（アプリ/フィクスチャを force-stop したクリーン状態）、クラス実行、アニメーションスケール 0、全件実行のすべてで**再現**した（`device/unified-device-onetap-alone.txt`, `unified-device-screenobs-rerun-fixture.txt`, `unified-device-screenobs-anim0.txt`, `unified-device-full-run3.txt`）。
- **切り分けの注意:** `rebindFixtureService` を付けない実行は opt-in テストが assumption でスキップされ `OK (N tests)` と表示されるため、成功証跡として採用していない（該当ログは削除済み）。
- **診断（一時的なテスト編集で確認し、元に戻し済み）:** 観察の DecisionTrace は `AI に相談 / 注目度 68 / 基準 19 / 重要度40・新規性100...`、AI 提案は `wait スコア0 感情- 活動0 理由 発言価値が不確実` だった。`Ai.mock` は `request.screen.contains("ガウス")` のときだけ質問文を返すため、**アプリ切替直後の最初のフレーム取得時に fixture の本文がまだ画面テキストに含まれておらず**、以降 STATIC のため 35 秒以内に再評価されなかった可能性が高い（タイミング競合の推定）。Phase 15.1 ベースラインのログでは同テストが成功しているため、マージした UX 変更のタイミング影響か AVD 環境差かを切り分ける必要がある。
- **状態:** **未修正・未解決**。`FAILURE_CASES.json` の `UNI-OPEN-13` に記録。Android 回帰を「全面合格」とは表現しない。原因調査（初回キャプチャのテキスト取得待ち/再評価条件）と修正後に全件再実行が必要。

## 5. Phase 15 / Issue #21 証跡（保持）

`39e8cb0`（本ブランチ `3af672f` として保持）の Phase 15.1 文書・証跡を `650a21b` から取り込み、`engawa/quality/phase15_1/after/` に同梱した。これは Phase 15.1 ブランチの専用 Android 15 エミュレーター（`emulator-5580` 等）と CI での実測であり、本ブランチで全件を再実行したものではない（本ブランチでは JVM 763 件と上記 Android 15 自前 AVD 検証を実施）。

| ゲート（`QUALITY_RECOVERY_MATRIX.csv`） | 結果 | 出典 |
|---|---|---|
| QR-01〜QR-05（Issue #21 Android 15 回帰 5 件） | **FIXED_VERIFIED**（`39e8cb0`） | `FAILURE_CASES_PHASE15_1.json`, `PHASE15_1_QUALITY_RECOVERY_REPORT.md` |
| GATE-JVM | 123 suites / 647 tests / 0 fail / 0 err / 0 skip | `after/jvm-summary.json`, `after/jvm-xml/` |
| GATE-BUILD | lint 0 errors / 40 warnings、debug APK 108,903,301 bytes（SHA-256 `086cd46b…`）、AndroidTest APK、release Java コンパイル成功 | `after/lint-summary.txt`, `after/build-summary.txt`, `after/apk-audit.txt` |
| GATE-PRIVACY-PROBES | 12 tests / 0 failures（adapted independent probes） | `after/audit-privacy-probes/SUMMARY.json` |
| GATE-FAULT-PROBES | 28 tests / 0 failures、FAULT_INJECTION 25/25 PASS | `after/runtime-replay/` |
| GATE-ANDROID15 | 74 tests = 64 passed / 0 failed / 10 skipped（`UpgradeFrom051Test` 除外、`emulator-5580`） | `after/full-android-instrumentation-raw.txt` |
| GATE-KILL-RESTART | phase1 `Process crashed.` → phase2 `OK (1 test)` | `after/kill-restart-phase*.txt` |
| GATE-SOAK31 | 31 分連続（1,860.529 s、620 frames、actualApiCalls=0、PSS 35,539→37,342 kB）OK | `after/soak-coving-31min*` |
| GATE-UPGRADE-051 | 一時試験鍵で 0.5.1-preview からの上書き更新・JSON 移行 6 件・別鍵拒否・強制停止再起動 OK。**永続リリース鍵は未設定** | `after/upgrade-check.log` |
| GATE-SIGNING | **BLOCKED_OWNER_SECRETS**（署名鍵・Secrets 未登録） | `SIGNING.md` |
| GATE-REAL-DEVICE | **NOT_RUN**（物理 Motorola edge 40 なし） | `PHASE15_1_REAL_DEVICE_CHECKLIST.md` |

## 6. 実ピクセル描画・UX 証跡の検証レベル

| 対象 | 証跡 | レベル / 注意 |
|---|---|---|
| Stage 4 / V2 ポータブル描画 + P0 6 件修復（`f0780a3`） | `research/portable-character-visual-recovery/VISUAL_RECOVERY_BOARDS/`（before/after PNG、18 感情ボード、36 秒 GIF/MP4）、`BEFORE_AFTER_REPORT.md`, `FINAL_REPORT.md` 等 | **Java2D 実ピクセル描画** + JVM 回帰（`VisualQualityRecoveryRegressionTest` 4、`PortableControllerRecoveryTest` 2）。**Android Canvas 実描画は未検証**。描画エンジンは Debug 開発者オプトインのみ、Release は LEGACY 固定 |
| 縁側・時間テーマ・オンボーディング・吹き出し UX（`21ebee4`） | `engawa/AFTER_SCREENSHOTS/*.png`（Android 15 エミュレーター撮影）、`UX_EVALUATION_MATRIX.csv`, `ACCESSIBILITY_REPORT.md`, `ImmersiveVerandaUxTest` 15 | ソースブランチの **Android 15 エミュレーター**実測 + JVM。本ブランチ自前 AVD で `UxAfterCaptureAndRegressionDeviceTest` 含む 4 テスト成功。**実機・人間評価・200% フォント/TalkBack は未検証** |
| f0780a3 Phase 6 品質改善（吹き出しトーン同期・54% 幅上限・接地影・昼コントラスト・予算ダイアログ） | 本ブランチへマージ・競合解消済み。`MuseOverlay`/`Veranda` の JVM テスト成功 | 実機での再撮影・主観確認は未実施 |

## 7. 有料 API・コスト・プライバシー

- **有料 API 呼び出し 0 回**。実 DeepSeek 出力 0 件。`UnifiedExperienceEvaluation` と `UnifiedBudgetGuardTest` はすべて記録済み価格表に基づく推定・合成データで、ネットワーク呼び出しを行わない。
- 60 時間/月（2h/日×30 日）の推定は **243.05 円/月（peak・キャッシュ 0% の最悪ケース）〜136.13 円/月（peak・90% キャッシュ）**、75% キャッシュで 153.95 円/月（詳細 `API_BUDGET_REPORT.md`）。500 円/月以内の推定だが実請求での検証は未実施。
- プライバシー: Phase 15.1 の独立プローブ 12/12、fault 25/25、本ブランチ JVM の Phase15 プライバシー/API 契約テストおよびカード境界回帰テスト成功。新規統合状態は `narrative` テーブルの JSON のみ（schema v5 のまま）で、削除・work 削除・全消去・同意撤回・起動時回復の連鎖を JVM と Android 端末テスト `UnifiedStoreDeviceTest` で確認。
- 研究由来の重み（Stage 11 student9/TinyTCN/CLAP/AST、Stage 13 DINOv2/蒸留学生、Social/Web 埋め込み等）は**非同梱**（`LICENSE_AUDIT.md`）。

## 8. 未検証・残存課題（オーナー向け）

1. **物理 Motorola edge 40 実機**: 起動・縦横・30/60/120 分連続、電池/熱/PSS/フレーム時間、実ゲーム/YouTube/DRM/IME でのオーバーレイ。
2. **Android Canvas 実描画**: Phase 7 ポータブル描画エンジン（Debug オプトイン）を実 Canvas/実機で表示確認していない。Java2D ボード/GIF/MP4 が唯一の実ピクセル証跡。
3. **未解決の端末テスト 1 件**: `ScreenObservationTest.oneTapSeesReaderAndConversationOperatesIt`（§4.3、`UNI-OPEN-13`）。
4. **実 DeepSeek API**: 統合プロンプト（記憶出典・認知・ユーモア方針・知覚ルーティング）の品質・JSON 準拠・レイテンシ・実課金は未検証。
5. **人間評価 / 実 15 分セッション比較**: 0 名・未実施（`EXPERIENCE_EVALUATION.md` は合成 JVM のみ）。
6. **署名・リリース**: 継続署名鍵/Secrets、リリース署名 APK、同一鍵更新はオーナー作業待ち。`main` マージ・公開・既定フラグ有効化は未実施。
7. **性能**: 10,000 行記憶走査の実機性能・電池・熱は未計測。
8. その他: `FAILURE_CASES.json` の `open_or_unverified`（`UNI-OPEN-01`〜`13`）、`ROADMAP.md`。

## 9. エビデンス索引

| パス | 内容 |
|---|---|
| `engawa/quality/unified/jvm-summary.json` | JVM 集計（142 suites / 763 tests / 0 failures） |
| `engawa/quality/unified/jvm-xml/` | JUnit XML 142 ファイル |
| `engawa/quality/unified/lint-results-debug.txt`, `lint-summary.txt` | Lint 全文・要約（0 errors / 51 warnings） |
| `engawa/quality/unified/build-summary.txt` | ビルド結果・APK ハッシュ・注意書き |
| `engawa/quality/unified/apk-audit.txt` | APK エントリ監査・候補 APK のローカル保存注記 |
| `engawa/quality/unified/candidate/SHA256SUMS.txt` | 候補 APK の SHA-256（APK 本体はローカル・gitignore） |
| `engawa/quality/unified/device/` | 自前 AVD の生ログ・集約 README（`UnifiedStoreDeviceTest`、既存回帰、全件実行、失敗診断） |
| `engawa/quality/unified/EXPERIENCE_EVALUATION.generated.md`, `unified-experience.json` | 合成 5 活動評価の生成物 |
| `engawa/quality/phase15_1/after/` | Phase 15.1 の JVM/Android/probe/移行/31 分連続などの証跡（`650a21b` から同梱） |
| `engawa/PHASE15_1_QUALITY_RECOVERY_REPORT.md`, `QUALITY_RECOVERY_MATRIX.csv`, `FAILURE_CASES_PHASE15_1.json`, `REPRODUCE_PHASE15_1.md` | Phase 15.1 文書 |
| `research/portable-character-visual-recovery/` | Java2D 実ピクセル before/after ボード・GIF/MP4・レポート |
| `engawa/AFTER_SCREENSHOTS/` | 採用 UX の Android 15 エミュレータースクリーンショット（`21ebee4` 由来） |
| `engawa/MASTER_INTEGRATION_MATRIX.csv` | 全 107 ブランチ（main + 106）の採否マトリクス |

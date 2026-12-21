# First Milestone チェックリスト（Issue #26 画面理解・統合基盤）

更新: 2026-12-21 / 担当: cycle 1 独立監査・品質検証（Agent 3）/ モデル: `opencode-go/deepseek-v4.1-flash` 固定
関連: [MAIN_MERGE_READINESS.md](MAIN_MERGE_READINESS.md) · [SCREEN_UNDERSTANDING_ACCEPTANCE.md](SCREEN_UNDERSTANDING_ACCEPTANCE.md) · [PHASE19_INTEGRATION_REPORT.md](PHASE19_INTEGRATION_REPORT.md) · [DEVELOPMENT_STATUS.md](DEVELOPMENT_STATUS.md) · [MASTER_INTEGRATION_MATRIX.csv](MASTER_INTEGRATION_MATRIX.csv)

> **現在地:** 実装・プロキシ評価・CI 緑化は PR #33 統合候補（head `470708d`、run `50695173604`）まで前進した。**プロキシ参考値は X 132/140=0.9429、YouTube 131/139=0.9424、Web 134/140=0.9571、棄権 32/32 各、再訪抑制 84/84** だが、これは固定オフライン JVM DOM-proxy fixture 上の値であり、**実画面・人間ラベル・人間評価・実 API・実機は未実施**。Issue #26 の正式受入は **未達/未判定**であり、公開リリースは **NO-GO 継続**。main マージはオーナー承認待ち。

## 1. 統合・実装チェック

- [x] **Phase 19 Method C 前方移植**: `SocialWebScreenEngine` / `SocialWebExperienceBridge` / `Phase19Flags` を main の Phase 18 schema v6 正本記憶・`AutonomyHost` 単一 v3 経路へ前方移植（PR #33 上。`t3/phase19-screen-understanding` `f769b0f` + `t3/fix-phase19-ci-regressions` `a19c841`）。
- [x] **既定 LEGACY / release fail-closed**: `Phase19Flags` は既定 `LEGACY`、`SHADOW` は数値/短コード診断のみ、`EXPLICIT_OPT_IN` は debug + 明示同意（`observe` + `narrativeMemory` + 許可アプリ + 非重複）時のみ。release は `LEGACY` へ fail-closed。
- [x] **schema v6 正本記憶の再利用**: main `3a5ba66`（PR #29）の schema v6 正本記憶をそのまま使用。`source=screen19`、`event_key=shared:<kind>:obs_*`。新規テーブル・列・schema 変更なし。`SharedExperienceMemory.java` / schema は不変。
- [x] **同意ゲート**: ランタイム episodic 記憶書き込み・画面理解の保存は `observe` + `narrativeMemory` + 許可アプリ + 非重複時のみ。ローカル保存 OFF 時は ChatPanel からの `AdaptiveProfile` 観測・自動保存を停止。画面理解同意 OFF は fail-closed。
- [x] **同意撤回時の削除**: `Store.applyConsentScope` が `source=screen19` / `shared:<kind>:obs_*` の画面観測・派生 closure・検索索引・episodic ミラー・削除対象 entry 由来の日記項目/本文・adaptation を出典単位で削除。手動日記・対象外記憶・履歴会話は保持。
- [x] **C2-F03 同意 UI ラベル限定**: `SocialWebScreenEngine.BOILER` から裸の `同意` を除去し、40 文字以下の全体一致ラベル（`CONSENT_UI_LABEL`）のみ chrome(NAV) 判定。同意含有本文・見出しは content として保持（`Phase19SocialWebTest` 15 tests、`Phase19SocialWebDeviceTest` fixture 更新）。
- [x] **Cycle 4 fixture 修正**: `Phase18ConsentWithdrawalDeviceTest` の generation 行を `INSERT OR REPLACE INTO deletion_state(key,value)` で新規 DB でも永続化。断言・skip・製品コード・スキーマは未変更。
- [x] **最新 CI 緑**: PR #33 head `470708d` の Engawa APK run `50695173604` で `debug-apk` / `upgrade-from-051` / `android-tests` success（`android-tests` 106 passed / 0 failed / 21 skipped、screen fixture passed、periodic captions passed）、`release-signed-apk` skipped、別 workflow `eval` run `50695169754` skipped。
- [x] **ローカル検証**: JDK17 全 JVM 153 suites / 852 tests / 0 failures / 0 errors / 0 skipped、`lintDebug` 0 errors / 51 warnings、`assembleDebug` success、`compileDebugAndroidTestJavaWithJavac` success（コンパイルのみ）。
- [ ] **main マージ**: PR #33 は Draft / MERGEABLE / CLEAN / main 未マージ。オーナー承認待ち。本作業では未実行。
- [ ] **PR タイトル・Draft 状態の整理**: PR #33 タイトルは Cycle 3 時点の古い表記。統合担当/オーナーが更新・Draft 解除を判断。

## 2. 精度・受入チェック（プロキシと実評価を区別）

| 受入項目 | 状態 | 根拠 / 注意 |
| --- | --- | --- |
| 固定プロキシ評価 3 分野 90% | **プロキシ達成（参考値）** | X 132/140 = 0.9429、YouTube 131/139 = 0.9424、Web 134/140 = 0.9571。固定 JVM DOM-proxy fixture のみ |
| 回答不能の棄権 ≥ 90% | **プロキシ達成（参考値）** | 3 分野とも 32/32 = 1.0000、誤回答 0 |
| 再訪重複抑制 ≥ 80% | **プロキシ達成（参考値）** | 84/84 = 1.0000（Phase 16 LEGACY 0/84） |
| key_point 改善 | **プロキシ改善** | X 0.6071→0.8750、YouTube 0.7455→0.8545、Web 0.8214→0.8929 |
| 実画面での Accessibility + ML Kit OCR 取得 | **未実施** | 実機の実画面・実 OCR・実ブラウザ URL 取得率は未計測 |
| 実データ + 人間ラベル評価 | **未実施（0件）** | プロキシ参照は DOM 由来の弱参照であり人間 GT ではない |
| 人間による面白さ・自然さ・総合評価 | **未実施（0件）** | 合成評価・JVM テストのみ。人間 A/B なし |
| 実機 Motorola edge 40 計装・性能・電力 | **未実施** | CI の Android 15 エミュレーター成功（106 passed / 0 failed / 21 skipped）は実機評価ではない |
| 実 DeepSeek API / 請求突合 | **未実施（有料 API 0 回）** | 費用・token は推定/シミュレーションのみで実請求ではない |
| Issue #26 正式受入 | **未達 / 未判定** | プロキシ 90% を正式受入・公開可の代替にしない |

## 3. 検証区分の明示

| 区分 | 実施内容 | 結果 |
| --- | --- | --- |
| ローカル JVM / コンパイル | JDK17 `--offline --no-daemon --rerun-tasks`、`:app:testDebugUnitTest`、`:app:compileDebugAndroidTestJavaWithJavac`、`:app:assembleDebug`、`:app:lintDebug` | JVM 153 suites / 852 tests / 0 failed / 0 errors / 0 skipped、compile success、APK 113,749,293 bytes、lint 0 errors / 51 warnings |
| ローカル Android 実行 | `connectedDebugAndroidTest` / `upgrade-from-051` | **未実行**（エミュレーター未使用、実機なし） |
| CI エミュレーター | Engawa APK run `50695173604`（head `470708d`） | `debug-apk` / `upgrade-from-051` / `android-tests` success、`android-tests` 106 passed / 0 failed / 21 skipped、`release-signed-apk` skipped、`eval` run `50695169754` skipped |
| 実機 | Motorola edge 40 30/60/120 分、発熱・電池・FPS・PSS・実画面/OCR/音声・停止/削除/再起動/移行 | **未実施**（[REAL_DEVICE_CHECKLIST.md](REAL_DEVICE_CHECKLIST.md) 全項目未チェック） |
| 実 API / 請求 | DeepSeek 実送信・課金突合 | **未実施（0回）** |
| 研究 GPU | Glimmer / Nemotron 蒸留 | **未実施**（`research/glimmer-nemotron-cognitive-distillation` `8752da6` は A100 HTTP 503 で凍結、CU 0.00、モデル重みなし） |

## 4. 残作業（オーナー承認・統合担当への申し送り）

- [ ] 本 docs-only 正本化（`t3/pr33-ci-integration-readiness`）を PR #33 に取り込むか別 docs PR とするかを判断し、取り込み後の head で CI を再確認する。
- [ ] PR #33 のオーナーレビュー・main マージ判断（Draft 解除・PR タイトル更新を含む）。
- [ ] 実機 Motorola edge 40 で `connectedDebugAndroidTest`、実画面 Accessibility/ML Kit OCR、同意撤回・削除・再起動・0.5.1 移行、性能/電力/発熱を評価する。
- [ ] 実データ・人間ラベルで X / YouTube / Web 各 90% を再測定し、人間評価（自然さ・面白さ・総合）を実施する。
- [ ] 実 DeepSeek API の承認済み少額試験で請求突合・予算ガード（165 円/USD、月 500 円）を確認する。
- [ ] 継続署名鍵の登録、署名 APK・同一鍵更新、タグ・公開リリースは公開凍結解除のオーナー判断後に行う（現時点 NO-GO）。
- [ ] 旧 PR #30 / #25 / #23 / #3 / #32 のクローズ/正本選択は PR #33 統合判断後にオーナーが決定する（本作業ではクローズしない）。

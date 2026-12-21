# Engawa Main 統合準備レポート（PR #36 / Main統合準備）

更新: 2026-12-21 JST  
モデル: `opencode-go/deepseek-v4.1-flash` 固定（切替・フォールバックなし）  
関連: [FIRST_MILESTONE_CHECKLIST.md](FIRST_MILESTONE_CHECKLIST.md) · [UNINTEGRATED_AND_RISK_REGISTER.md](UNINTEGRATED_AND_RISK_REGISTER.md) · [MASTER_INTEGRATION_MATRIX.csv](MASTER_INTEGRATION_MATRIX.csv) · [ACTIVE_EXECUTION_PATHS.md](ACTIVE_EXECUTION_PATHS.md) · [API_BUDGET_REPORT.md](API_BUDGET_REPORT.md) · [REAL_DEVICE_CHECKLIST.md](REAL_DEVICE_CHECKLIST.md) · [DEVELOPMENT_STATUS.md](DEVELOPMENT_STATUS.md) · [../QUALITY_FREEZE.md](../QUALITY_FREEZE.md)

## 結論（Executive Summary）

- **PR #33 は main に MERGED 済み**（merge commit `38c044baf6055791f667dd92d2d71b284ea43e3b`、2026-12-21T04:36:37Z、オーナー実施）。Phase 19 Method C、schema v6 正本記憶、同意ゲート、同意撤回削除、C2-F03、Cycle 4 fixture修正は main 上に存在する。
- **main 最新コミット**は `0c02739`（PR #37: README更新のマージ）。PR #34 (`c361391`)、PR #35 (`cf5f455`)、PR #37 (`0c02739`) は main 済み。
- **現在の統合候補は Draft PR #36**（`integration/engawa-auto-a9bf6034-c1`、head `cd367f245f96d7c592cf13b54e33cf7eb94314ea`、OPEN / Draft / MERGEABLE / main未マージ）。
  - PR #36 の CI run `50759799424` は **success**：`debug-apk` pass、`android-tests` pass、`upgrade-from-051` pass、`release-signed-apk` / `eval` skipped。
  - コード検証時の直前 run `50756399997` の Android 15 計装は **130 tests = 109 passed / 0 failed / 21 skipped**（既存条件付きskip、skip追加なし）。
  - ローカル検証（JDK17、Cycle 2統合時）: **154 suites / 868 tests / 0 failures / 0 errors / 0 skipped**、`lintDebug` 0 errors / 51 warnings、`compileDebugAndroidTestJavaWithJavac` 成功。
- **main の最新CIは要再確認**：確認できた最新の main 向け失敗は run `50734115746`（head `cf5f455`）で、Maven Central HTTP 429 による依存取得の外部要因。PR #37/`0c02739` は docs 変更。コード変更を伴う次回 main 統合時に CI 緑を再確認する。
- **公開判定は NO-GO 継続**：実機 Motorola edge 40、実画面 Accessibility/ML Kit OCR/ASR、実データ・人間ラベル100場面以上、人間評価、実DeepSeek API請求突合、継続署名鍵が未完了。既定は `LEGACY`、Phase 16/17/18/19 実験機能は debug 限定 opt-in・既定OFF、DISTILLED 未解禁、音声出力の新規開発は対象外。
- **main へのマージは行っていない**。PR #36 の main マージ、Draft解除、公開リリース、署名鍵変更、既定ONはオーナー承認待ち。

## 1. ブランチ・PRの現在状態

| 対象 | 状態 | 補足 |
| --- | --- | --- |
| `main` | `0c02739` | PR #33/#34/#35/#37 統合済み。製品統合基点は `38c044b` |
| PR #36 | OPEN / Draft / MERGEABLE / main未マージ | `integration/engawa-auto-a9bf6034-c1` @ `cd367f2`。CI run `50759799424` success |
| PR #33 | MERGED `38c044b` | 2026-12-21T04:36:37Z。旧Cycle 1-4統合候補 |
| PR #34 / #35 / #37 | MERGED | リポジトリ整理・研究集約・README更新（製品コード変更なし） |
| PR #30 / #25 / #23 / #32 | CLOSED（未マージ） | 旧基点・置換済み。ブランチは削除せず残置 |
| PR #3 | OPEN | 旧 narrative-memory。クローズ判断はオーナー待ち・未変更 |

## 2. PR #36 に含まれる変更

- `PrivacySanitizer` の非JPローカル電話（ハイフン/空白/括弧 3-3-4）・ドット区切り電話・ラベル付きコンパクト10桁検出と、小数・日付・IPv4・バージョン等の否定回帰（文末ピリオド対応含む）。
- Stage 15 時間文脈・根拠接地の PR #33/main Method C・schema v6 基準への限定再移植（5s/30s/2m/5m窓、5分超リセット、注入行隔離、grounded important points/claims、uncertain画面の反応・記憶抑止、offline/deviceOnly相談抑制とquota非消費、タイトル注入隔離）。
- Phase17 `chatPromptContext` の `workKey` スコープ想起配線（現在作品優先、残枠のみ作品跨ぎフォールバック、ID/本文重複排除、上限維持）。
- PR #36 の Android 計装 fixture 修正（`Reader.separateLines` と可視出典付き非uncertain Web記事fixture、`:525562c` を `3d19e4f` で取り込み）、統合ログ末尾空白除去、PR本文・文書の実測値修正。
- main `0c02739` への同期（docs/CSV/whitespace正本化、A-G行列更新）。
- 本ドキュメント群（`MAIN_MERGE_READINESS.md`、`FIRST_MILESTONE_CHECKLIST.md`、`UNINTEGRATED_AND_RISK_REGISTER.md`）。

詳細は [MASTER_INTEGRATION_MATRIX.csv](MASTER_INTEGRATION_MATRIX.csv) の R59〜R66、[ACTIVE_EXECUTION_PATHS.md](ACTIVE_EXECUTION_PATHS.md)、Cycle 1-3の `engawa/quality/autonomous/cycle-*/` 証跡を参照。

## 3. 検証結果（区別）

| 種別 | 結果 | 備考 |
| --- | --- | --- |
| PR #36 CI run `50759799424`（head `cd367f2`） | `debug-apk` success / `android-tests` success / `upgrade-from-051` success / `release-signed-apk`・`eval` skipped | GitHub Actions Android 15 emulator。実機評価ではない |
| PR #36 コード検証 run `50756399997`（head `5f73dba`） | `android-tests` 130 tests = **109 passed / 0 failed / 21 skipped** | 既存skip 21不変、skip追加なし |
| ローカル JVM（Cycle 2統合、JDK17） | **154 suites / 868 tests / 0 failures / 0 errors / 0 skipped** | JDK21対象5 suites / 71 tests も成功 |
| ローカル lint / build | `lintDebug` 0 errors / 51 warnings、`assembleDebug` 成功、AndroidTestコンパイル成功 | ローカル実機・エミュレーター計装は未実行 |
| プロキシ評価 | X 132/140 = **0.9429**、YouTube 131/139 = **0.9424**、Web 134/140 = **0.9571**、棄権 32/32、再訪抑制 84/84 | 固定オフライン JVM DOM-proxy fixture のみ。実画面・人間評価・Issue #26正式受入ではない |
| 実機 / 人間評価 | **未実施（0件）** | [REAL_DEVICE_CHECKLIST.md](REAL_DEVICE_CHECKLIST.md) 参照 |
| 実DeepSeek API / 請求突合 | **未実施（実API 0回、有料API 0）** | 予算はコード上の契約・推定のみ。請求は未検証 |
| GPU研究 | **未使用** | Glimmer/Nemotron研究は `8752da6` で凍結、A100 HTTP 503、CU 0.00、モデル重みなし |

## 4. 統合分類（A–G）

| 分類 | 意味 | 代表例 |
| --- | --- | --- |
| A | main上で実行可能（既定経路） | SQLite v6正本記憶、Phase 15削除回復・tombstone、既存PrivacySanitizer（JP/+国際番号）、同意ゲート・同意撤回削除の安全契約 |
| B | main実装済み・既定OFF | Phase 16/17/18/19のdebug限定opt-in（Phase19 Method C、記憶context、反省・ユーモア、内輪ネタ、embodied router）、LEGACY既定、release fail-closed |
| C | 統合候補PR #36上で実行可能 | 非JP/ドット電話検出、Stage15時間文脈・grounding、Phase17 workKeyスコープ想起、PR #36 fixture修正・docs正本化 |
| D | 他ブランチにのみ実装・未統合 | `t3/b9812ac9`（Phase16Reflection単独ON配線）、`t3/cde70336`（Stage15 duration UI解析）、`engawa/t3-backend` 残り（旧Stage15アダプタ等）、`engawa/t3-qa`（Phase20計画/QA資料） |
| E | 研究段階 | `research/glimmer-nemotron-cognitive-distillation` `8752da6`（凍結）、Stage15研究、その他研究ブランチ（製品未統合） |
| F | 不採用・非採用方針 | PR #30/#25/#23の旧基点直接マージ、精度不足・不採用モデルの製品組み込み、GPU教師蒸留の無条件採用、音声出力の新規開発 |
| G | 実装済みだがランタイム未接続 | Stage15 duration範囲隔離の製品接続（`cde70336` 未統合）、Phase19 `audioLabels`/ASRの本番call site、`DeepSeekContextBridge` prefix統一（既存`Ai`経路維持） |

詳細・証跡は [UNINTEGRATED_AND_RISK_REGISTER.md](UNINTEGRATED_AND_RISK_REGISTER.md) と [MASTER_INTEGRATION_MATRIX.csv](MASTER_INTEGRATION_MATRIX.csv)。

## 5. main統合前チェックリスト（オーナー判断用）

- [x] PR #33（Phase 19・記憶同意・削除修復）main統合済み
- [x] PR #36 Draft候補の全CI成功（run `50759799424`、`debug-apk`/`android-tests`/`upgrade-from-051`）
- [x] PR #36 コード・テスト・文書・A-G行列・残存リスク一覧の正本化
- [x] 既存テスト削除・skip追加・期待値緩和なし（追加回帰のみ）
- [x] 有料API 0回、GPU 0、新規依存0、スキーマ変更なし、既定ONなし、force pushなし
- [ ] PR #36の独立レビュー/オーナー承認、Draft解除、mainマージ
- [ ] マージ後 main CI（debug-apk / android-tests / upgrade-from-051）の緑再確認
- [ ] 実機Motorola edge 40・実画面/OCR/ASR・人間ラベル100場面以上・人間評価（Issue #26正式受入）
- [ ] 承認済み実DeepSeek API少額試験での請求突合・月500円/60時間契約の実測確認
- [ ] 継続署名鍵登録・署名APK・同一鍵更新・タグ/公開リリース（公開凍結解除はオーナー判断）
- [ ] 未統合ブランチ `t3/b9812ac9` / `t3/cde70336` 等のレビュー・選択統合判断
- [ ] 旧PR #3の扱い、旧ブランチ・研究成果の保持/整理方針（削除は禁止）

## 6. 本作業で行っていないこと

mainへのpush/マージ、force push、タグ/リリース、署名鍵操作、既定フラグON、破壊的DB移行、新規依存/外部サービス、有料Engawa API/外部API、GPU利用、既存ブランチ/PR/成果物の削除、実機/エミュレーター操作は行っていない（CIエミュレーター実行はGitHub Actions上）。

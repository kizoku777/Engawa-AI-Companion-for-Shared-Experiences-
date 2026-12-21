# 未統合・不採用・残存リスク一覧（Engawa）

更新: 2026-12-21 JST  
モデル: `opencode-go/deepseek-v4.1-flash` 固定  
関連: [MAIN_MERGE_READINESS.md](MAIN_MERGE_READINESS.md) · [FIRST_MILESTONE_CHECKLIST.md](FIRST_MILESTONE_CHECKLIST.md) · [MASTER_INTEGRATION_MATRIX.csv](MASTER_INTEGRATION_MATRIX.csv) · [ACTIVE_EXECUTION_PATHS.md](ACTIVE_EXECUTION_PATHS.md)

## 1. 未統合ブランチ・成果（削除しない）

| 対象 | 状態・内容 | 扱い |
| --- | --- | --- |
| `origin/t3/b9812ac9` @ `f1ad30e` | Phase16Reflection単独ON時のAutonomyHost配線修正、canonical source/evidence解決、二重保存防止、JVM回帰4件（全JVM 154 suites / 872 tests 成功、AndroidTestコンパイルのみ） | 未独立レビュー・未統合。Phase16Reflectionの既定OFF/同意/削除契約を確認後に選択統合 |
| `origin/t3/cde70336` @ `7b28932` | Stage15 duration範囲隔離をYouTube/ANIMEの画面上「現在/総時間」再生表示から厳密解析して製品接続。JVM回帰5件（全JVM 154 suites / 873 tests 成功） | 未独立レビュー・未統合。実機OCRでの表示揺れ・誤解析リスクを確認後に選択統合 |
| `origin/engawa/t3-backend` @ `1e79e0a` | JDK21 CJK cue修正（PR #33へ移植済み）、Stage15時間文脈・記憶検索アダプタ（旧PR #30/v5基点） | 有効修正の一部はPR #36へ限定再移植済み。旧v5アダプタをそのまま持ち込まず、残りをv6正本基準で精査 |
| `origin/engawa/t3-qa` @ `bdf18d1`、`origin/t3/pr33-ci-integration-readiness` @ `630781a` | Phase 20計画・QA証跡・旧docs正本化ブランチ | 文書は本書・PR #36 docsへ統合・参照。ブランチは削除せず残置 |
| 旧PR #30 / #25 / #23 / #32 | CLOSED（未マージ、旧基点・置換済み・競合） | 機械的マージ・ブランチ削除はしない。固有の有効修正は個別に監査 |
| PR #3 `feature/narrative-memory` | OPEN（旧narrative-memory） | クローズ判断はオーナー待ち。未変更 |

## 2. A–G分類（要約）

| 分類 | 意味 | 主な対象 |
| --- | --- | --- |
| A | main上で実行可能（既定経路） | schema v6正本記憶、Phase 15削除回復/tombstone、同意ゲート・同意撤回削除の安全契約、既存PrivacySanitizer（JP/+国際番号） |
| B | main実装済み・既定OFF | Phase 16/17/18/19のdebug限定opt-in（Phase19 Method C、記憶context、反省・ユーモア・内輪ネタ、embodied router等）、LEGACY既定、release fail-closed |
| C | 統合候補PR #36上で実行可能 | 非JP/ドット電話検出、Stage15時間文脈・grounding、Phase17 workKeyスコープ想起、PR #36 fixture修正・docs正本化 |
| D | 他ブランチにのみ実装 | `t3/b9812ac9`、`t3/cde70336`、`engawa/t3-backend` 残り、`engawa/t3-qa` の資料 |
| E | 研究段階 | `research/glimmer-nemotron-cognitive-distillation` `8752da6`（凍結）、Stage15研究、その他研究ブランチ |
| F | 不採用・非採用方針 | 旧基点PR #30/#25/#23の直接マージ、精度不足・不採用モデルの製品組み込み、GPU教師蒸留の無条件採用、音声出力の新規開発 |
| G | 実装済みだがランタイム未接続 | Stage15 duration製品接続（`cde70336`未統合）、Phase19 `audioLabels`/ASR本番call site、`DeepSeekContextBridge` prefix統一（既存`Ai`経路維持） |

## 3. 不採用・保留方針

- **旧基点PRの機械的マージは不採用**：PR #30（old Phase19）、#25（old Phase17）、#23（old unified）は競合・重複・旧記憶層を含むため直接マージしない。必要な修正は個別に前方移植する。
- **不採用モデル・精度不足モデルは組み込まない**：Stage 10〜15等で不採用になった技術は、新しいデータ・評価条件・改善根拠がある場合のみ再検証する。
- **GPU教師蒸留（Glimmer/Nemotron）**：`research/glimmer-nemotron-cognitive-distillation` の `8752da69` 以降で別途研究。評価基盤・教師実行・蒸留を重複実装しない。A100以上が必要で、A100 HTTP 503のためGPU未取得（CU 0.00、モデル重みなし）。他研究のGPUを停止しない。
- **音声出力**：新規開発は対象外。
- **未承認の新機能・新規外部サービス/依存・破壊的DB移行・プライバシー契約変更・署名鍵操作・mainマージ・公開**：オーナー承認まで行わない。

## 4. 残存リスク・未検証

| リスク/未検証 | 影響 | 対応・次アクション |
| --- | --- | --- |
| 実機Motorola edge 40・実画面Accessibility/ML Kit OCR/ASR・人間ラベル100場面以上・人間評価が0件 | Issue #26正式受入・公開判断不可 | REAL_DEVICE_CHECKLISTに沿って実機評価。プロキシ値を正式受入に代用しない |
| 実DeepSeek API請求突合なし（実API 0回） | 月60時間/500円契約の実請求確認不可 | オーナー承認後に少額実API試験で突合。現時点はコード契約・推定のみ |
| 継続署名鍵Secrets未登録 | 署名APK未生成、同一鍵更新・公開リリース不可 | オーナー承認後に署名鍵登録・署名APK検証。公開NO-GO継続 |
| main最新CI（run `50734115746`, `cf5f455`）がMaven Central 429で失敗 | mainの最新緑が未確認 | コード起因ではない外部要因。次回main統合時・再実行でCI緑を確認 |
| PR #36はDraft・main未マージ | PR #36の修正が製品mainに未反映 | 独立レビュー・オーナー承認・mainマージ後にCI緑確認 |
| Stage15 duration範囲隔離が製品未接続、Phase19 audioLabels/ASR本番call site未接続 | 範囲外時刻・音声ラベル活用が実運用で限定的 | `t3/cde70336`等のレビュー・選択統合、実行経路テスト追加 |
| Phase16Reflection単独ONの配線不整合（main上） | 単独ONで反省が発火しない | `t3/b9812ac9`のレビュー・選択統合、JVM/Android計装回帰 |
| プロキシ残存失敗22件・未知レイアウト/言語差/帰属/皮肉等の汎化 | 実データでの精度未確認 | 個別答えのハードコード禁止。独立評価データ追加と失敗分類で改善 |
| APIコンテキスト圧縮・相談回数30〜50%削減は研究目標 | 同等品質での削減は未検証 | 推定トークン/API回数/重要情報保持率/発話機会喪失率を改善前後で比較。実請求と区別 |
| 体験品質（自然さ・面白さ・内輪ネタ・自発発話・無言身体反応）が合成評価中心 | 実体験の妥当性未確認 | 改善前後の日本語会話例、モック/実LLM/人間評価の区別、実機・人間評価 |
| 旧ブランチ・旧PR・研究成果の整理方針未確定 | 誤削除・混乱リスク | 既存ブランチ/研究成果は削除しない。包含関係とクローズ候補はオーナー判断 |
| GPU研究待ち（A100 503、教師モデル未完成） | 蒸留研究成果なし | CPUで可能な統合作業を継続。GPU成果到着後に独立評価・容量・ライセンス・Android互換性確認 |

## 5. オーナー承認待ち

1. PR #36のDraft解除・mainマージ
2. 公開リリース、タグ、署名鍵の登録・変更、既定フラグON
3. 実DeepSeek APIの少額試験・課金突合（実API利用）
4. 新規外部サービス・依存の採用、破壊的DB移行、プライバシー契約変更
5. 既存ブランチ・PR・研究成果の削除、旧PR #3等のクローズ判断

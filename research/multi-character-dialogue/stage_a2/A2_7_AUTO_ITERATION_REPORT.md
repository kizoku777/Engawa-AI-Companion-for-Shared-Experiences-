# A2-7 自動反復改善レポート

- スクリプト: `stage_a2/scripts/auto_iterate.py`
- 入力: `stage_a2/data/a2_dataset/{train,dev}.jsonl`（test は**読み込み・使用しない**）
- 出力: `stage_a2/results/auto_iterate/iteration_log.json`, `failures_cycle{0,1,2}.json`, `results/quality_full/dev_failures.json`
- 日付: 2026-12-22 JST

## 1. 自動サイクル
1. データ検査（parse成功・exact/near重複除去・group split は `prepare_dataset.py` の記録）
2. train で2モデル（21表面特徴 HistGradientBoosting `feature_mlp`、TF-IDF+ルールの logistic）を学習
3. dev を context_id で `dev_iter`（疎結合70%）と `fresh_dev`（30%）に分割して評価
4. dev_iter の失敗例（false positive bad / false negative good）と不確実例（p≈0.5）を抽出
5. 抽出例を hard example として train に追加（sample weight 2.0）して再学習
6. fresh_dev で一般化を比較。fresh_dev 改善が 0.2pp 未満なら飽和停止

## 2. 結果（dev/fresh-devのみ。test非使用）

| cycle | train_n（追加後） | 選択モデル | dev_iter acc | dev_iter pairwise | fresh_dev acc | fresh_dev pairwise |
|---:|---:|---|---:|---:|---:|---:|
| 0 | 3,134 | feature_mlp | 0.9690 | 0.9938 | 0.9462 | 1.0000 |
| 1 | +8 hard/uncertain | feature_mlp | 0.9922 | 1.0000 | **0.9538** (+0.76pp) | 1.0000 |
| 2 | +追加 hard | feature_mlp | 0.9961 | 1.0000 | 0.9538 (0.00pp) | 1.0000 |
| 停止 | - | - | - | - | - | 飽和（fresh_dev delta < 0.2pp） |

- cycle 1 で dev_iter が見かけ上 0.969→0.992 に改善したが、fresh_dev の改善は +0.76pp に留まり、cycle 2 では dev_iter 0.996 でも fresh_dev は 0.9538 のまま**飽和**。dev_iter への過適合が確認されたため停止。
- 失敗カテゴリ（dev_iter cycle0）: `false_negatives_good` / `false_positives_bad` を `failures_cycle0.json` に保存。bad_style別の件数は `iteration_log.json` の `failure_categories` に記録。
- fresh_dev の残エラーは主に「平板/場面無関係」系の good に近い bad と、自然な good の一部。ラベル自体が教師条件由来であり、fresh_dev も同じ分布である点に注意。

## 3. サイクル全体の所見
- データ生成→フィルタ→学習→評価→失敗抽出→データ追加→再学習→比較のループは自動化・実行できた。
- GPU を追加投入して大規模再生成するほどの改善余地は、このタスク（bad条件検出）では cycle2 時点で飽和した。一方、**good同士の面白さ・掛け合い品質の選好**では人間データ・独立Judgeデータが不足しており、こちらは未改善。目的関数の変更（good同士の選好、hardなbadスタイル）なしに同じ学習を繰り返さない方針を守った。
- 最終 test set（quality_full）は反復後に別スクリプトで1回だけ評価済み（`DIALOGUE_EVALUATION_REPORT.md`）。auto_iterate 自体は test を参照していない。

## 4. 未実施・Neon引継ぎ
- 新規開発データ（fresh dev の新規教師生成）による外部検証、能動学習のラウンドトリップ（失敗領域→教師生成プロンプト自動更新→再生成）は未実装。
- タスク別能動学習（replan/turn/relationship）や GPU を使った新規データ追加の自動ループは未実装。テスト封印は維持。

# results/

現時点（2026-12-21 06:23 JST、A100 未取得・HTTP 503）では、教師推論・評価・蒸留を実行していないため、教師出力・評価 JSON・評価ベクトルは存在しません。捏造した結果は置いていません。

A100/H100/H200 確保後に `REPRODUCE.md` §4–§6 を実行すると、以下が保存されます:

- `results/nemotron/accuracy_predictions.jsonl`, `accuracy_predictions_meta.json`, `throughput_predictions.jsonl`, `throughput_predictions_meta.json`
- `results/nemotron/eval_summary.json`, `predictions_eval.csv`
- `results/glimmer/screen_predictions.jsonl`, `screen_predictions_meta.json`
- `results/glimmer/screen_vision_only_predictions.jsonl`, `screen_vision_only_predictions_meta.json`
- `results/glimmer/screen_eval.json`
- `results/glimmer/video_core_predictions.jsonl`, `video_core_predictions_meta.json`
- `results/glimmer/video_eval.json`

評価参照（正解扱いしない弱参照）は `data/pilot/*_references.json` に分離して保存済みです。

# results/

2026-12-21 の L4 pilot 実行結果（教師出力・評価・ログ）。

- `nemotron/`
  - `accuracy_predictions.jsonl` / `accuracy_predictions_meta.json`（538/538、0 error、BF16、L4 peak 17.12GB、load 67.17s、mean 0.251s）
  - `throughput_predictions.jsonl` / `throughput_predictions_meta.json`（538/538、0 error、load 14.02s キャッシュ、mean 0.264s、speedup .951x）
  - `eval_summary.json`（軸別 accuracy/F1/ECE/Brier/logloss、calib/test 分離、Stage12 対応比較、安全ガード集計、mode 比較、蒸留可否）
  - `predictions_eval.csv`（538 行の item 別予測・確率・ラベル）
- `glimmer/`
  - `screen_predictions.jsonl` / `screen_predictions_meta.json`（test79、79/79 parsed、0 error、mean 13.63s、L4 INT4 Q4_K、ctx8192/image768）
  - `screen_eval.json`（Stage2 弱参照、既存 C/Qwen3-VL-2B 対応比較、分野/言語別）
  - `video_core_predictions.jsonl` / `video_core_predictions_meta.json`（unique 36、parsed 33、parse_error 3、再開分 34 の meta）
  - `video_core_retry_attempts.jsonl`（初回 max_tokens140 の失敗 8 件試行。評価は canonical 36 のみ）
  - `video_eval.json`（Stage15 弱参照、同一 qid の E 比較、タスク/動画別）
- vision_only 20 件 ablation は実行開始後に session 停止までに出力未回収のため **結果ファイルなし**（`logs/l4_pilot/glimmer_vision_only.log` に部分ログ）。数値は主張しない。
- 教師重み・生画像・動画本体は含まない。参考: `ABLATION_RESULTS.csv`, `FAILURE_CASES.json`, `TEACHER_COMPARISON.csv`。

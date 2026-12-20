# models/ — Stage 15 蒸留モデル重み

**採用した蒸留モデル重みはありません（0 件・0 bytes）**。

- 選択的蒸留の基準: cross-encoder 教師（BAAI/bge-reranker-v2-m3）が校正分割で既存 C を >1pp 上回り、小型学生（≤10MB）が calib/test で C を上回る場合のみ採用。
- 結果: 7 課題すべてで教師が C を上回らず（教師 top-1 calib .585 vs C .915）、不採用。学生の学習・重み保存は行っていない（`results/distillation_stage15.json` / `DISTILLATION_REPORT.md`）。
- したがって Android 追加モデル重みは 0MB。Qwen3-Embedding-0.6B / BGE reranker / Qwen3-VL-2B はセッション参照のみで端末常駐させない。

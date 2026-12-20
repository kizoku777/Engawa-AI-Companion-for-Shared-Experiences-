# Candidate small models

現時点（2026-12-21 06:20 JST、A100 取得待ち）では、教師モデルの優位が未確認のため新規蒸留学生は学習していません。

- 教師が既存方式を上回らない課題は蒸留しない（事前基準）。
- 採用候補が存在しないため、新規重みファイルは 0 bytes。
- 既存研究の参考重み（Stage 12 の `decision_tree_authored` 1,945 B / `linear_authored` 3,029 B / `mlp_authored` 7,465 B）は `inputs/prior/stage12/models/` に凍結のみで、本研究の新規候補ではない。
- 教師重み（Muse Glimmer 30B / Nemotron 8B）は GitHub に保存しない。

A100 確保後に教師優位が確認された場合のみ、1MB / 5MB / 10MB / 20MB の容量別学生を学習し、`CAPACITY_ACCURACY_TRADEOFF.csv` と本ディレクトリへ更新する。

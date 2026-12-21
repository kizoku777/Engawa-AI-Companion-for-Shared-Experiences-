# Candidate small models

L4 pilot 実行後の結論: **新規採用・学習した学生モデルは 0 件・0 bytes**。

- Glimmer 画面（test79）は既存 Stage 2 C ルールに劣後（category .8861 vs .9747、attr .7848 vs 1.000、title .6329 vs .8987、coverage .4177 vs .6013）。
- Glimmer 動画 core36 は同一 qid の Stage15 E に劣後（answer .6667 vs .9167、coverage .698 vs .917）。
- Nemotron humor 4class test .9167 は fixed_rules .8833 を +3.33pp だが McNemar p=.185 非有意、既存 small_mlp 1.000（authored eval）に劣後。body は test .30 vs .25 だが calib .25 vs .40 で逆転、ECE .444。他軸は authored/weak probes で raw ガード逸脱各 1 あり、既存決定論ポリシーを上回る証拠なし。
- 事前登録基準（教師が既存を calib/test 双方で明確に上回る）を満たす軸が 0 のため、**1/5/10/20MB 容量の学生は未学習**（`CAPACITY_ACCURACY_TRADEOFF.csv` に記録）。
- 教師重み（Glimmer INT4 GGUF + mmproj、Nemotron BF16）は GitHub に保存しない。既存 Stage12 の参照モデルは `inputs/prior/stage12/models/` に凍結のみ（本研究の新規候補ではない）。

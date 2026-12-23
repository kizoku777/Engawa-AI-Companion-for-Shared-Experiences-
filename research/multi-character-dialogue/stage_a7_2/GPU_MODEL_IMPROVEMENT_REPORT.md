# GPU_MODEL_IMPROVEMENT_REPORT — Stage A7.2 Phase 6

- 参照: Stage A7 `mlp_h64`（7,633 params、29.82KB float32、合成弱ラベルOOD 88.3%、前回T4学習0.07 CU）。
- 本A7.2 GPU実行: 所有Colab T4セッション `engawa-a72-gpu`、**0.08 CU**（balance 240.75→240.67 CU）、wall **65.43s**、peak **85.45MB**、PyTorch 2.14.1+cu130、停止確認・active 0。累積GPU台帳 **30.4/80 CU**（残49.6）、有料API 0/$0。

## 1. A7モデルの監査（問題点）
- 教師と評価の循環: A7ラベルは特徴量に直接依存する決定論的ルールで、モデルはほぼ同じ特徴からルールを再現できた。88.3%は「ルール近似精度」であり会話品質予測ではない。
- テンプレート/ラベルリーク: 直接式に入る特徴（例: repetition_similarity→R11）で過学習しやすい。A7.2は**潜在変数→ノイズ付き観測特徴→非線形ラベル+ノイズ**に変更し、全特徴がラベルの直接コピーにならないようにした。
- 実端末特徴: `comm_delay_norm`, `ocr_new_token_ratio`, `prefetch_lines_norm`, `recent_context_tokens_norm` はAndroidで常時取得可能とは限らない → on-device feature subsetで除去比較。
- 時系列・クラス不均衡・確信度未較正・重大判断ミス未計測・タスク干渉未計測 → GRU比較、ECE/温度校正、フォールバック、critical FN率、per-task MLP比較を追加。
- データ: 合成潜在弱ラベル（50,000 train、dev 5,000、iid 5,000、OOD 5,000を固定seedで凍結）。**DeepSeek出力・A6人手データは学習に未使用**（利用条件/権利確認まで保留）。実会話品質ラベルではない。

## 2. スケーリング（shared MLP h64、train 5k→100k）
| n_train | n | train_s | best epoch | dev loss | IID acc | IID F1 | OOD acc | OOD F1 |
|---|---|---|---|---|---|---|---|---|
| 5000 | 5000 | 0.76 | 10 | 0.4569 | 78.8% | 0.7516 | 77.0% | 0.7237 |
| 20000 | 20000 | 3.28 | 10 | 0.3741 | 82.5% | 0.7903 | 82.7% | 0.7909 |
| 50000 | 50000 | 8.13 | 10 | 0.3618 | 83.2% | 0.8039 | 83.1% | 0.7979 |
| 100000 | 100000 | 14.53 | 10 | 0.3595 | 83.4% | 0.8054 | 83.1% | 0.7953 |
- 20k→50kでOOD +0.4pp、50k→100kで+0.02ppと飽和。**50kで十分**（件数だけ増やす意味は小さい）。ラベル品質/特徴改善の方が優先。

## 3. モデル比較（50k train、T4学習、OOD固定）
| model | params | float32 KB | IID acc | IID F1 | OOD acc | OOD F1 | train s | note |
|---|---|---|---|---|---|---|---|---|
| shared_mlp_h64_50k | 7889 | 30.82 | 83.2% | 0.8039 | 83.1% | 0.7979 | 8.13 | A7 architecture baseline retrained on A7.2 latent synthetic 50k |
| per_task_mlp_h32 | 26049 | 101.75 | 83.3% | 0.8029 | 83.4% | 0.8021 | 12.46 | 14 separate MLPs |
| shared_trunk_adapter | 59473 | 232.32 | 83.3% | 0.8020 | 83.5% | 0.7943 | 13.42 | shared trunk h96 + per-task bottleneck adapters |
| on_device_subset_mlp_h64 | 7633 | 29.82 | 83.1% | 0.8025 | 83.0% | 0.7982 | 7.74 | only 36 on-device-available features; dropped ['ocr_new_token_ratio', 'comm_delay_norm', 'prefetch_lines_norm', 'recent_context_tokens_norm'] |
| gru_temporal_7tasks | 13450 | 52.54 | 84.0% | 0.7938 | 84.2% | 0.8232 | 2.2 | 7 temporal tasks on T=4 synthetic sequences; compare MLP-last baseline below |
| mlp_last_timestep_7tasks | 7889 | 30.82 | 82.1% | 0.7697 | 82.3% | 0.8043 | None | MLP baseline using only final timestep for same 7 temporal tasks |
| gbdt_per_task_hist_gbdt (CPU,10k subset) | trees | 1.27MB | 82.8% | - | 82.7% | 0.7944 | 4.93 | HistGradientBoosting 10k subset; non-compact pickle size; fallback OOD 81.8% |
- 共有MLP h64 50k: params 7889、OOD 83.1%。
- per-task / adapter は共有MLP比 +0.3〜0.4ppだがパラメータ/サイズが3〜7.5倍。**mlp_h64 (約31KB) が容量・精度バランスの最良候補**。
- on-device feature subset（36特徴、4除去）: OOD 83.0% でフル比 -0.06pp。**除去4特徴は落としてもほぼ影響なし**。
- GRU時系列（7タスク、T=4合成系列、20k train、52.5KB）: OOD平均 84.2% vs 最終時刻のみMLP 82.3%（+1.83pp）。R5 lookahead/R4 timing/R12 API判断は時系列文脈が有効。AndroidではGRUを別途量子化/移植するか、MLPに履歴集約特徴を入れる折衷を検討。
- GBDT（CPU、10kサブセット）：OOD 82.7% は同じ10kでのMLP（5k/20kの間）より高いが、14タスク合計 pickle 1.27MB でAndroid向けには大きすぎる。圧縮・量子化・蒸留なしでは不採用。
- 事前学習小型日本語Encoder（BERT/Ruri等）は**ライセンス・取得条件・実機容量・時系列ラベル整備の確認前に学習しない方針**とし、本サイクルでは未実行（UNVERIFIED、次段の承認後比較）。代わりにGRU/簡易系列とon-device特徴を検証した。

## 4. 校正・フォールバック・重大ミス
- 温度スケーリング: ECE（binary平均OOD） raw 0.0357 → calibrated 0.0355。既に小さく改善は限定的。global T median 0.95。
- confidence<0.65で単純ルールへフォールバック: OOD平均精度 81.9%（モデル単体 83.1% より低下）。**単純ルールは弱く、一律フォールバックは逆効果**。タスク別に校正済み閾値/ルール改善をしてから限定フォールバックするか、低確信度はAPI呼び出し回避ではなく短い再評価に回す。
- タスク別詳細は `results/gpu/gpu_metrics.json`（R12 false negative、R5/R6/R13 recall等を含む）。全タスクで弱ラベル近似であり、実会話の重大ミス率の保証ではない。

## 5. 推奨と保存物
- 候補: **shared_mlp_h64（50k、on-device 36特徴、約31KB float32 / 推定INT8約8KB）** をベースライン更新候補とする。時系列が必要なR3/R4/R5/R6/R12/R13/R14のみGRU（52.5KB）を比較候補にする。GBDT/大規模adapterは容量過大で保留。
- 保存: `results/gpu/models/shared_mlp_h64_50k.pt`, `per_task_mlp.pt`, `shared_adapter.pt`, `gru_temporal.pt`, `feature_schema.json`, `gpu_metrics.json`, `MODEL_COMPARISON.csv`, `gbdt_metrics.json`, `gbdt_dataset.npz`。
- 次の検証: (1) 利用条件確認後の実DeepSeek/人手ラベルでの再学習・独立評価、(2) Android純Java/ONNX等への移植と実機レイテンシ・メモリ計測（現状Colab CPUホストのみ）、(3) 事前学習小型日本語Encoderのライセンス確認と比較、(4) ルール+MLPのタスク別ハイブリッド閾値設計。

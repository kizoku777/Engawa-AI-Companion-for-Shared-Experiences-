# GPU_EXPERIMENT_LOG — Multi-character Stage A pilot

## ガード確認（実行前）
- 2026-12-22 01:40 JST: `wsl -d Ubuntu -- /home/sou/.local/bin/colab --auth adc usage` → **Current balance: 271.46 compute units**, Usage rate 0.00/hr, Active assignments 0.
- `sessions` → `[colab] No active sessions found on server.`（他担当セッションなし）。
- 予備30CU維持条件: 残高271.46 > 30、pilot上限3〜5CUを設定。大型モデル同時常駐なし（本学習は小型MLPのみ）。
- GPU選択: 優先順に従い `--gpu A100` を1回試行（01:44:05 JST）→ **HTTP 503 capacity unavailable**。A100割当不能・L4はユーザー許可済みで前回Glimmer研究実績あり → 01:45:45 JST `--gpu L4` を1回試行し **Session READY**（`engawa-multidialogue | gpu-l4-s-ut-ass1a1-3ufra0lt36et9 | Hardware: L4 | Shape: Standard | Variant: GPU`）。

## 実行
- セッション名: `engawa-multidialogue`、開始 01:45:45 JST、停止 01:54:14 JST。
- 実行環境: **NVIDIA L4 / VRAM 22.03GB**（torch total_memory）、torch 2.14.1+cu130、CUDA available True。
- 実行内容: `/content/mcd/scripts/train_eval.py --device cuda`（自作合成pilot 2,400件、4中核モデル群の小型MLP 3 seeds、CPUベースライン比較、wall time **32.0秒**、rc=0）。
- ピークVRAM: `torch.cuda.max_memory_allocated()` = **0.023GB**（小型MLPのため。GPUはほぼ遊休）。
- 学習ログ: `TRAIN_EVAL_DONE device cuda`、turn 0.659→0.917、quality 0.659→0.856(MLP)/0.962(ridge)、replan 0.614→0.940、memory_f1 0.773→0.891、emotion A 0→0.857、emotion B 0.152→0.883。
- 結果・重み回収: `results/model_metrics.{json,csv}`, `models/*.pt` 13点をダウンロード後、`scripts/export_models.py` をローカルCPUで実行し ONNX 13点・量子化・採否レポートを生成。

## 停止・CU
- 停止コマンド: `colab stop -s engawa-multidialogue` → `Session terminated.`
- 停止後確認 01:54:14 JST: `sessions` → `No active sessions found on server.`、`usage` → **Current balance: 271.29 compute units**, Usage rate **0.00/hr**, Active assignments **0**。
- 消費CU: 271.46 − 271.29 = **0.17 CU**。pilot上限3CU以内、予備30CU以上を維持。
- 有料API: **0回・$0**。追加購入・外部GPUなし。他担当セッションへの干渉なし。

## 注意
- 本ログのCUは残高差の実測。GPU学習は自作合成データの小型モデルのみで、外部教師モデル・大規模LLMの学習は行っていない。
- 端末推論レイテンシ・実機性能は未計測（L4学習値はAndroid性能ではない）。

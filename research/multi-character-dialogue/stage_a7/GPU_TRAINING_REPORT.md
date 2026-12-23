# GPU_TRAINING_REPORT — Stage A7 軽量判断・制御モデル（M1〜M9 / R1〜R14）

- 実行GPU: **Tesla T4**（cuda、VRAM 14.56GB、PyTorch 2.14.1+cu130、CUDA 13.0）。所有Colabセッション `engawa-a7-gpu-m1m9` を作成し、学習完了・成果物ダウンロード後に停止、`No active sessions found` を確認。
- 実消費: **0.07 CU**（balance 240.82 → 240.75 CU、rate 1.32 CU/hr相当の短時間T4）。累積GPU台帳: 30.32 / 80 CU、残 49.68 CU、現在残高 240.75 CU（予備30 CU以上）。有料API 0/$0、追加CU購入なし。
- 学習時間: 21.02秒（データ生成・5モデル学習・評価・レイテンシ計測含む）、ピークGPU割当 33.11 MB（T4 16GBのごく一部）。
- タスク: R1 Dialogue Quality / R2 Banter / R3 Turn Taking / R4 Speech Timing / R5 Lookahead Validity / R6 Semantic Replan / R7 Memory Relevance / R8 Persona Consistency / R9 Relationship Context / R10 Grounding / R11 Repetition / R12 API Invocation / R13 Nonverbal Reaction / R14 Dynamic Batch Size の14ヘッド（M1〜M9の判断・制御能力を含む）。
- データ: 合成した実行時観測可能特徴36次元、train 24,000 / dev 4,000 / test_iid 4,000 / test_ood 4,000（分布シフト: 画面変化・ユーザー発言・反復・意味変化を増加）。ラベルは**決定論的ルール＋ガウスノイズの合成弱ラベル**。**DeepSeek生成物は学習に未使用（OpenCode Go/DeepSeek学習条件確認まで保留）**、A6人手データも権利確認まで未使用。
- モデル: 共有エンコーダ（linear比較 / MLP hidden 32,64,128,256）+ 14ヘッド。`AdamW`、batch 512、14 epochs、mixed precisionはT4でfloat16安全原則に従いFP32安定学習（T4はbf16禁止）。学習曲線・重み保存済み。

## モデル比較（実測、T4学習）
| model | params | float32 KB | est INT8 KB | train s | best epoch | IID acc | IID F1 | OOD acc | OOD F1 | fallback OOD acc | fallback coverage | GPU b1 P50 ms | CPU host b1 P50 ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| linear_multihead | 629 | 2.46 | 0.72 | 2.99 | 12 | 83.4% | 80.2% | 84.7% | 81.5% | 85.4% | 84.8% | 509.968 | 0.1109 |
| mlp_h32 | 2801 | 10.94 | 2.86 | 4.58 | 14 | 86.8% | 85.7% | 88.1% | 86.7% | 88.1% | 90.7% | 826.32 | 0.2094 |
| mlp_h64 | 7633 | 29.82 | 7.58 | 4.15 | 14 | 86.9% | 86.1% | 88.3% | 87.0% | 88.3% | 89.8% | 581.552 | 0.1421 |
| mlp_h128 | 23441 | 91.57 | 23.02 | 4.0 | 14 | 87.2% | 86.8% | 88.4% | 87.3% | 88.5% | 90.9% | 640.992 | 0.1572 |
| mlp_h256 | 79633 | 311.07 | 77.89 | 4.04 | 11 | 87.3% | 86.8% | 88.6% | 87.5% | 88.4% | 91.1% | 652.224 | 0.1703 |
- ルールベースライン単体: IID 60.3% / OOD 63.1%。
- 推奨候補: **mlp_h64（29.82KB float32、7,633 params、推定INT8約7.6KB）**。最小のlinear/MLP h32よりOOD精度が高く、h128/h256への容量増は精度改善が小さい（飽和）。不確実時はルールへフォールバックする運用が妥当（confidence<0.6でフォールバックした場合のOOD平均精度は上表）。
- 学習履歴: - linear_multihead: epochs=12, first_train_loss=0.593, final_train_loss=0.385, best_dev_loss=0.3799 (best_epoch=12)
- mlp_h32: epochs=14, first_train_loss=0.5789, final_train_loss=0.2998, best_dev_loss=0.2959 (best_epoch=14)
- mlp_h64: epochs=14, first_train_loss=0.5698, final_train_loss=0.2911, best_dev_loss=0.2881 (best_epoch=14)
- mlp_h128: epochs=14, first_train_loss=0.5331, final_train_loss=0.2883, best_dev_loss=0.2844 (best_epoch=14)
- mlp_h256: epochs=12, first_train_loss=0.5033, final_train_loss=0.2859, best_dev_loss=0.2842 (best_epoch=11)
- レイテンシ注意: GPU/CPU数値はColabホスト（batch=1）であり、Android実機計測ではない。Androidでは純Java/ONNX等への移植・実機計測が必要（UNVERIFIED）。
- 保存: `results/gpu/gpu_metrics.json`, `MODEL_COMPARISON.csv`, `TASK_COMPARISON.csv`, `feature_schema.json`, `models/*.pt`（linear_multihead / mlp_h32 / mlp_h64 / mlp_h128 / mlp_h256）。再現: `python gpu_train_m1_m9.py`（Colab T4、about 21s、`results/gpu/`へ出力）。

## タスク別 OOD（mlp_h64 + ルールフォールバック）
| task | kind | rule acc | mlp_h64 acc | mlp_h64 F1 | fallback acc | fallback coverage |
|---|---|---:|---:|---:|---:|---:|
| R1_dialogue_quality | binary | 67.3% | 81.7% | 82.2% | 81.1% | 87.4% |
| R2_banter_quality | binary | 47.0% | 94.6% | 97.1% | 93.8% | 96.3% |
| R3_turn_taking | binary | 32.0% | 83.9% | 89.1% | 84.3% | 84.7% |
| R4_speech_timing | binary | 71.4% | 87.1% | 89.4% | 86.6% | 91.0% |
| R5_lookahead_validity | binary | 82.7% | 95.7% | 49.9% | 95.4% | 98.2% |
| R6_semantic_replan | binary | 84.2% | 94.6% | 97.1% | 94.5% | 95.8% |
| R7_memory_relevance | binary | 50.1% | 88.5% | 92.9% | 88.0% | 92.0% |
| R8_persona_consistency | binary | 74.9% | 86.1% | 88.9% | 86.0% | 91.8% |
| R9_relationship_context | binary | 54.3% | 88.6% | 93.3% | 88.0% | 93.0% |
| R10_grounding | binary | 50.4% | 96.4% | 98.1% | 96.6% | 98.8% |
| R11_repetition | binary | 57.1% | 84.5% | 84.0% | 84.1% | 90.2% |
| R12_api_invocation | binary | 86.4% | 91.7% | 94.9% | 91.8% | 94.0% |
| R13_nonverbal_reaction | binary | 57.9% | 97.2% | 98.6% | 97.4% | 98.9% |
| R14_dynamic_batch | 4class | 68.4% | 65.5% | 62.2% | 68.9% | 45.6% |

## 限界
- 弱ラベルがルール生成のため、高精度は「ルール方針の近似」を示すものであり、実DeepSeek会話の面白さ・自然さ・実ユーザー満足度を学習・保証しない。実ラベル学習は利用条件確認＋独立評価後。
- M8 Vision Necessity は実画像/OCR特徴が未収集のため、本実験では画面HUD/変化量の代理特徴のみ。直接API承認・実機ログ収集後に再学習が必要。

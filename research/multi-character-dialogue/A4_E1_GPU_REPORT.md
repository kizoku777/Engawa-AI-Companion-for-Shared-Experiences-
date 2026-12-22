# A4-E1 GPU実験レポート（実測・T4 float16）

- 日付: 2026-12-22 20:30–21:32 JST
- GPU: NVIDIA T4 14.56GiB（session `engawa-gpu-t4`）、Colab L4/A100は80秒以内にREADYにならず未使用
- 実行: `Qwen/Qwen3-8B` 4bit teacher（float16 compute, batch4, n_ctx=8, offset200, max_new_tokens460）→ `Qwen2.5-14B-Instruct` 4bit judge（24 dialogue）
- 成果: `stage_a4/data/e1_teacher.jsonl` (72 records), `e1_judge.jsonl` (24), `results/a4_e1_metrics.json`
- 予算: T4消費 **1.29 CU**（258.17→256.88）、累積 **14.19 / 80 CU**、残 **65.81 CU**、残高256.88（予備30以上）。トークン teacher 76,119/23,364 + judge 22,815/2,100 = **124,398**、累積measured **4,099,547 / 1B**。終了後 `colab stop` 済み、active 0・sessionsなし。

## 実測結果
| 方式 | strict JSON | 可視発話 | example mimicry | user既知応答率 | Judge overall | joke_fresh | interaction | persona |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| C_normal | 24/24 | 96 | 0 | 0.50 | **3.50** | 2.50 | **3.625** | 4.875 |
| D_A3 | 7/24 | 43 | 0 | 0.50 | 3.25 | 2.125 | 3.25 | 4.75 |
| D_A4 | 18/24 | 46 | 0 | 0.167 | 3.25 | **2.50** | 3.50 | 4.625 |

- 速度/VRAM: 生成1692.1秒、teacher出力23,364tok → 約 **13.8 tok/s**（T4 float16）。load teacher 245.8s / judge 1376.3s。VRAM実測は未記録(UNKNOWN)。T4でOOM/bf16問題なし（ただし低速）。
- 注意: D_A3/D_A4はmax_new_tokens=460によるfragment_objects回収が多く、strict JSON率が低い（C=24/24, D_A3=7/24, D_A4=18/24）。D_A4のuser explicit reply率が低く（0.167）、Judge overallはC_normalが依然優位。**D_A4が既存を上回った証拠はない（負の結果）**。
- Judgeの `user_reply` はn=1/2/1のみ非nullで統計不足。n_ctx=8・24dialogueのpilotであり、統計的結論は出さない。
- 次: (1) A4-E2実モデルでstreaming/キャンセル/先読みを検証、(2) D_A4プロンプト/schemaとmax_new_tokensを修正し、strict JSON≥99.5%を目標に再実験、(3) 30分ごとGPU scoutでA100/G4/L4空き確認、移行時は生成済みID/シード/予算台帳を保存して重複なし引継ぎ、(4) 大規模生成→選好学習→SFT/LoRA/DPO→蒸留。

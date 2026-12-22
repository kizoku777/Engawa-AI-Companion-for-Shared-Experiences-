# TRAINING_REPORT — Stage A6 Phase 5/6

- GPU: Tesla T4 / VRAM 15.64 GB / torch 2.14.1+cu130 / CUDA 13.0
- ベースモデル: Qwen/Qwen3-1.7B（未量子化 fp16、LoRA r=16/alpha=32。追加学習重みのみ保存）
- eval contexts: 36（未知ゲーム test split）

| 条件 | 種別 | steps | train tokens | loss平均 | eval秒 | peak VRAM GB |
|---|---|---|---|---|---|---|
| A | base_prompt_only | None |  | None | None | 3.5 |
| B | lora_sft | 120 | 108269 | 2.5494 | 27.2 | 4.5 |
| C | lora_sft | 120 | 120578 | 4.7775 | 18.3 | 4.5 |
| D | lora_sft | 120 | 116559 | 3.7736 | 28.7 | 4.5 |
| E | lora_sft_plus_dpo | 60 |  | 0.7777 | 47.0 | 4.5 |

- A=base prompt only, B=synthetic SFT, C=human SFT, D=human+synthetic SFT, E=D+DPO（humanをchosen、不一致候補をrejected）。
- DPO の rejected はランダム不一致文（弱い選好ペア）であり、人間の選好ラベルではない。
- SFT 用バンドル作成が HUD OCR 完了前だったため、学習・評価生成のプロンプトでは画面HUDが空（画面整合は別途 Phase 4 GAME_GROUNDING_REPORT で評価）。
- LoRAアダプタ本体(各約69.8MB)はリポジトリ肥大を避け未コミット。再現スクリプト・seed・ハイパーパラメータ・メタデータは保存済み。

## 再現性・コスト
- GPU: Colab T4（他研究のセッションが空いた枠で取得; G4/A100/L4は75秒以内にREADYにならずT4へ）。
- 生成本文・評価は `results/generations/`, `results/gpu_train_summary.json` に保存。LoRA safetensors はリポジトリ外保管（各69.8MB）。
- 実DeepSeek API 0回・有料API $0。エンドツーエンド2-3秒の主張はしない（本実験はColab T4のOSSモデル、実API未検証）。
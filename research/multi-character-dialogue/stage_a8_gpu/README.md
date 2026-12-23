# Stage A8-GPU — Gemma 3 270M中心・オンデバイス会話知能研究

- ブランチ: `research/a8-gpu-companion-intelligence`（`research/multi-character-dialogue` `645c6ce5` から分離、main未統合）。別スレッドの直接API研究・worktreeとは分離。
- 保存先: `research/multi-character-dialogue/stage_a8_gpu/`
- 方針: 本番会話生成はDeepSeek APIのまま。小型OSSモデル（**Gemma 3 270M Base/IT**中心、Qwen3.5-0.8B比較、日本語tiny encoder、MLP）で端末内の判断・制御・補助知能を研究。Antigravity/Geminiは不使用・待機なし。
- 実施内容（実測とシミュレーションを分離）:
  - 自作合成20タスク日本語データセット（Pilot 2,000→Stage4 300,000。OOD=未見ジャンル/テンプレート、PII・第三者素材・DeepSeek/A6データなし）
  - T4 GPU実走: Gemma3-270M Base/IT zero-shot/few-shot、frozen linear probe、LoRA 2k/10k、短時間full-FT、Qwen3.5-0.8B、DeBERTa-v2-tiny-ja multi-task、banter reward cross-encoder、screen grounding、量子化、host-JVM Java MLP parity
  - 失敗と再学習: 初回LoRA/full-FTはfp16 logsumexpオーバーフローでNaN → 回答位置gather+float32 CEへ修正、再学習でfree生成format 0→100%、10k LoRAでzero-shot比改善
  - API/常駐シミュレーション: encoder予測+実測token回帰で呼び出し/token削減と明示質問カバレッジを試算、スケジュール/階層L0-L4比較
- 主要成果物: `GEMMA_270M_RESEARCH_REPORT.md`, `GEMMA_FINETUNING_REPORT.md`, `QWEN_08B_COMPARISON.md`, `JAPANESE_ENCODER_REPORT.md`, `DATASET_MANIFEST.json`, `DATA_LICENSE_AUDIT.md`, `BANTER_REWARD_MODEL_REPORT.md`, `SCREEN_GROUNDING_REPORT.md`, `API_INVOCATION_POLICY_REPORT.md`, `CONTINUOUS_COGNITION_REPORT.md`, `QUANTIZATION_REPORT.md`, `ANDROID_RUNTIME_REPORT.md`, `MODEL_COMPARISON.csv`, `TRAINING_CURVES/`, `FAILURE_CASES.json`, `GPU_RESOURCE_LEDGER.json`, `EXPERIMENT_REGISTRY.json`, `LIVE_STATUS.json`, `PROGRESS.md`, `FINAL_REPORT.md`。
- 予算: GPU累積 **30.85/80 CU**（A8消費 0.45 CU、残 49.15）、Colab残高 **240.22 CU**（予備30以上）、研究トークン 9,103,688/1B（A8追加0、追加課金API $0）。
- 検証区分: 実測=Gemma/Qwen/DeBERTa/MLP GPU学習・推論、量子化、host JVM。シミュレーション=API policy・常駐スケジュール。未検証=Android実機/エミュレータAPK実行、人間/独立評価、直接DeepSeek API、実会話ラベル学習、量子化Android実推論。
- 再現: `scripts/a8_data.py`, `build_dataset_a8.py`, `a8_gpu_part1a.py`, `a8_gpu_part1b2_train.py`, `a8_gpu_part1c_qwen.py`, `a8_gpu_part2.py`, `a8_gpu_part3_quant.py`, `a8_local_analysis.py`, `export_android_mlp_a8.py`, `a8_reconcile_ledgers.py`, `build_a8_reports.py`。`tests/`。

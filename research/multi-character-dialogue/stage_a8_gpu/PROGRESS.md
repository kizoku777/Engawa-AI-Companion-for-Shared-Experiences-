# PROGRESS — Stage A8-GPU

- 更新: 2026-12-23 JST / ブランチ `research/a8-gpu-companion-intelligence`（base `645c6ce5`）
- 前回（A7.2）から実際に進んだ内容:
  1. 別worktree/branchへ分離（`research/a7-gpu-companion-intelligence` 専用作業、main未統合、製品コード未変更）。A7.1/A7.2の既存GPU研究と重複しないことを `stage_a7_1/EXPERIMENT_REGISTRY.json`・セッション確認で確認。
  2. A8自作合成日本語データセットを構築: 20タスク、Pilot 2,000 / Stage1 10,000 / Stage2 50,000 / Stage3 100,000 / Stage4 300,000 task samples、OOD未見ジャンル/テンプレート、リーク検査0。`DATASET_MANIFEST.json`。
  3. GPU研究をT4で実施（0.03〜0.45 CU、所有セッション停止）:
     - Gemma3-270M Base/IT zero-shot/2-shot/linear probe/freegen、MLP baseline
     - LoRA 2k/10k + 短時間full-FT（初回NaN失敗→float32 masked CEで再学習成功）
     - Qwen3.5-0.8B zero-shot/freegen比較
     - DeBERTa-v2-tiny-ja multi-task encoder、banter reward cross-encoder（難負例9種）、screen grounding T08
     - Gemma INT8/INT4 bnbまたはCPU int8、encoder dynamic int8
     - 純Java MLP runtime host JVM parity 1000/1000
  4. CPU/シミュレーション: API invocation policy（T10/T11/T04 encoder予測）、常駐スケジュール（event/1s/3s/5s/10s/dynamic）と階層L0-L4、モデル比較CSV、学習曲線、失敗事例JSON。
  5. ドキュメント: 必須レポート全て、DATA_LICENSE_AUDIT、EXPERIMENT_REGISTRY、GPU_RESOURCE_LEDGER、LIVE_STATUS。
- 実測サマリ: Gemma3-270M IT zero-shot constrained acc 44.2%（IID 44.5%/OOD 44.0%）、Base 41.0%、2-shot IID 52.0%/OOD 35.0%、probe 41.5%、LoRA10k fixed IID 47.0%/OOD 48.5%/freevalid 100.0%、Qwen3.5-0.8B constrained 34.5%/freevalid 95.0%、MLP OOD 57.5%、DeBERTa OOD 51.4%、Reward hard OOD 99.6%。
- 予算: GPU累積 **30.85/80 CU**（残 49.15、A8消費 0.45）、Colab残高 **240.22 CU**（予備30以上）、有料API 0/$0、追加CU購入なし。研究トークン 9,103,688（A8追加0）。
- 未検証/次: Android実機・エミュレータAPK実行と発熱/電池/速度、量子化GemmaのAndroid推論、100kフルエポックLoRA再学習、人間/独立評価、DeepSeek実API（別承認待ち）、実会話ラベル（利用条件確認後）、Gemma公式重みとミラーのハッシュ一致。

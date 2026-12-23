# GPU_DISTILLATION_REPORT — Stage A7

- 方針: 本番会話はDeepSeek。GPUは軽量な判断・制御モデル（M1〜M9）の学習・蒸留へ限定。ローカルQwen会話生成器の速度改善・大規模静的データ生成・Qwen SFT/DPOは優先外。
- 現在のGPU/予算（実測・台帳統合）:
  - Colab残高 240.82 CU（予備30以上）、rate 0.00/hr、active 0、sessionsなし。
  - 累積（同時利用込み保守値） **30.25 / 80 CU**、残 **49.75 CU**（所有分 23.51 CU）。
  - 夜間のA4-LAT-002再実行（06:09〜09:56の7回、worker/scout再開後に完了停止せず同一プランを反復）で **6.49 CU / 1,244,586 tokens** を浪費。scout/workerは停止中、再発防止の完了時自動pause/plan変更が必要。既存成果・負の結果は保持。
  - 計測トークン累積（A7以前）5,732,724 / 1,000,000,000。有料API 0/$0。
- 既存のベースライン資産（M1〜M9へ対応付け、新規学習なし）:
  - M1 Speech Necessity / M7 Turn Timing: `SpontaneousSpeechGate`, `HybridSpontaneousSpeechPolicy`, `SpontaneousSpeechGateWeights`（Java、既存テストあり）。
  - M2 Lookahead Validity / M4 Dynamic Batch Size: `models/lookahead_replanning_mlp.onnx/.pt`、A3/A4 replay/streaming結果。
  - M5 Dialogue Quality / M6 Memory Selection: Stage A6軽量ONNXヘッド（humor/topic/grounding/banter/timing）、A3関係性/記憶実験。
  - M9 Nonverbal Response / 表情: PSD感情表出研究 Method F（122.51KB EPM1 int8、gold fit96.0%/abstain recall100%/破綻0% n=200、p50 0.359ms/p95 1.237ms JVM設計）。C/FはSHADOW候補・未採用。
  - M3 Semantic Delta / M8 Vision Necessity: A4-E2イベント/CV必要性の既存設計・未学習。
- 今回のGPU学習: **追加学習なし（0 CU）**。理由: DeepSeek-first品質検証を先行し、必要性のないモデル追加・無駄なGPU消費を避ける。GPU予算は確保済み残49.75 CU。
- 次のM1〜M9実験（優先順）: 実DeepSeek生成ログから教師ラベルを作らず独立ラベル/ルール検証で、既存ルール vs Logistic/決定木/GBDT/MLP/GRU/小型日本語Encoder/ルール+小型モデルを比較。追加APIゼロ、P95≤5ms目標、不確実時ルール復帰。重要イベント無視モデルは不採用。GPUは所有セッション確保時のみ短時間使用し、完了即停止。M8画像必要性は直接API承認後。

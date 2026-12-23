# CURRENT_EXPERIMENT — Stage A7 DeepSeek-first（2026-12-23T12:01:21+09:00）

## 完了した研究
- 実DeepSeek会話生成: `stage_a7/scripts/generate_deepseek.py` が隔離OpenCode Goセッション（clean temp workspace, tools deny, fresh session, agent `engawa-dialogue`）で100シーン×A〜H + 30シーン×I〜Lを生成。ユニーク 920 行、計測トークン 1653888。失敗・再試行も保存。
- 評価・分析: ルール評価（strict JSON/文末/画面接地/ユーザー応答/反復/メタ漏れ/ルールスコア）、自然さ・掛け合い代理、1人/2人共通エンジン、API節約シミュレーション、レイテンシ分離、長時間加速リプレイ（102.67仮想時間）。**人間ブラインド評価・独立Judgeは未実施（UNVERIFIED）**。
- GPU: Tesla T4所有セッション `engawa-a7-gpu-m1m9` で共有MLP 14ヘッド5モデル（linear / h32 / h64 / h128 / h256）を実学習。21.02s、peak 33.11MB、消費0.07 CU、停止確認。mlp_h64=7,633 params / 29.82KB float32。ラベルは合成弱ラベルで、DeepSeek出力・A6データは学習未使用（保留）。
- Android統合候補: `stage_a7/android/` に純Java厳格パーサ・表示スケジューラ・host-JVMテスト。実DeepSeek生成ベクトルと100%一致（host JVMのみ、実機E2EはUNVERIFIED）。
- 自動報告ワークフロー: `~/.t3/workflows/engawa-auto-report.ts` と `engawa-autonomous-research.ts` を修正し、LIVE_STATUS/HEARTBEAT/AUTO_PROGRESS/Issue #31が台帳（GPU_RESOURCE_LEDGER / TOKEN_USAGE_LEDGER）から最新値を再計算。古いcycle/runId/14.19CU/3.97M tokensコピーを廃止。

## 予算（台帳実測）
- GPU累積: **30.32 / 80 CU**（残 49.68、予備30以上、balance 240.75 CU）。有料API 0 calls/$0、追加CU購入なし。
- 研究トークン: **7386612 / 1,000,000,000**（残 992613388）。A7内訳: 1653888（pilot含む、二重計上なし）。
- Colab: active 0、sessionsなし（所有T4停止済み）。

## 未検証・遮断
- 直接有料DeepSeek API（TTFT/full/usage/cache/請求/実E2E）: **0 calls / $0 / BLOCKED**（別途実費承認待ち）。
- 人間ブラインド評価・Antigravity Neon独立評価: 未実施（UNVALIDATED）。ルール評価を人間評価として扱わない。
- Android実機/エミュレータE2E・PSD18表情/T3ExpressionBridge回帰: 未実施。
- OpenCode Go/DeepSeek出力の学習利用（蒸留/SFT/DPO）: 契約条件確認まで保留。
- A6人手実況データ: 権利・由来確認まで保留。
- T3/OpenCode wall timeは直接API速度ではない。仮想時間シミュレーション・host JVMは実機/API実測ではない。

## 主要成果物
`research/multi-character-dialogue/stage_a7/`: `A7_RESEARCH_PLAN.md`, `DEEPSEEK_GENERATION_REPORT.md`, `PROMPT_OPTIMIZATION_REPORT.md`, `NATURAL_DIALOGUE_REPORT.md`, `BANTER_EVALUATION_REPORT.md`, `SINGLE_DUO_ENGINE_REPORT.md`, `API_OPTIMIZATION_REPORT.md`, `LATENCY_REPORT.md`, `GPU_TRAINING_REPORT.md`, `DISTILLATION_REPORT.md`, `MODEL_COMPARISON.csv`, `LONG_SESSION_REPORT.md`, `FAILURE_CASES.json`, `ANDROID_INTEGRATION_HANDOFF.md`, `ANTIGRAVITY_HANDOFF.md`, `FINAL_REPORT.md`, `PROGRESS.md`, `RESEARCH_STATE.json`。

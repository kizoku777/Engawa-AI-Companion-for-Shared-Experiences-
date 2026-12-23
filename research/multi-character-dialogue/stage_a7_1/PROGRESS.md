# PROGRESS — Stage A7.1（2026-12-23 JST）

## 完了（証拠あり）
- [x] GPU重複根因分析+registry/guard実装、障害注入18 tests PASS、runnable experiment 0、scout no-pending確認、GPU active 0（`GPU_DUPLICATION_ROOT_CAUSE.md`, `GPU_EXECUTION_GUARD_REPORT.md`, `EXPERIMENT_REGISTRY.json`）
- [x] 既存研究の重複排除クロスウォーク（`PRIOR_RESEARCH_CROSSWALK_A7_1.md`）
- [x] DeepSeekプロンプトM–R追加（`stage_a7/scripts/prompts_a7.py`）と100シーン×6=600行の実生成（`data/deepseek_mr_full.jsonl`、全1520ユニーク行A–Rをルール評価）
- [x] 入力/出力/API費用レポート（`INPUT_TOKEN_OPTIMIZATION.md`, `OUTPUT_FORMAT_OPTIMIZATION.md`, `API_COST_OPTIMIZATION.md`, `DEEPSEEK_PROMPT_COMPARISON.md`, `MODEL_COMPARISON.csv`, `FAILURE_CASES.json`）
- [x] 会話復帰状態機械（10状態、単体8/8 PASS、実データリプレイ 7946/7946 PASS）とターンテイキング分析（`CONVERSATION_RECOVERY_REPORT.md`, `TURN_TAKING_REPORT.md`）
- [x] 画面接地のデコイ差分監査と合成サニティ（`SCREEN_GROUNDING_REPORT.md`, `results/screen_grounding.json`）
- [x] Judgeメタ評価（決定論性/摂動/重み感度/CI、`JUDGE_META_EVALUATION.md`）
- [x] 動的発言数/API呼び出し/GPUポリシーのシミュレーション（`DYNAMIC_BATCH_POLICY_REPORT.md`）
- [x] ホストCPUでの軽量モデル再現（weak-label、`ON_DEVICE_MICRO_MODEL_REPORT.md`, `results/on_device_micro.json`）とGPU_TRAINING_REPORT
- [x] OSS/ライセンス一次情報監査（`OSS_TECHNOLOGY_AUDIT.md`、未確認事項列挙）
- [x] Android/Antigravityハンドオフ（`ANDROID_INTEGRATION_HANDOFF.md`, `ANTIGRAVITY_HANDOFF.md`）と人間評価パケット（`HUMAN_REVIEW/`、スコア空欄）
- [x] 台帳再計算（`TOKEN_USAGE_LEDGER.json` 総計 9,103,688、`GPU_RESOURCE_LEDGER.json` 30.4/80 CU/balance 240.67、`GOAL_REGISTRY.json` G19更新、`EXPERIMENT_LEDGER.json`追加、`RESEARCH_STATE.json`更新）
- [x] 破損pilotの負の結果保全とトークン計上

## 未実施・未検証（正直な状態）
- [ ] 人間ブラインド評価（0名/0スコア、`HUMAN_REVIEW/STATUS.json`）
- [ ] Antigravity Neon独立評価/独立Judge
- [ ] 直接有料DeepSeek API（0 calls/$0、TTFT/full/usage/cache/請求/E2Eは別途承認待ち）
- [ ] Android実機/エミュレータE2E、instrumented test、PSD/T3ExpressionBridge回帰、割込み/表示/電池/温度
- [ ] 端末内軽量モデル（Gemma-3-270M / Qwen3.5-0.8B / encoder tiers）の実機計測・ライセンス追加確認
- [ ] OpenCode Go/DeepSeek学習利用条件の契約確認、A6人手データ権利確認
- [ ] 2〜3秒製品目標・実API費用・実機性能の確定（UNVERIFIEDのまま）

## 次の一手
1. 人間評価パケットを評価者に配布し、非公開キーで集計・評価者一致度を報告。
2. 別途承認後に直接DeepSeek APIのusage/cache/latency/請求を実測。
3. Android担当が状態機械を移植し、ホストJVM→instrumented→Motorola edge 40実機の順で検証。
4. 新規GPU学習はPENDING experiment登録→prereg→scout/worker resume→自動停止の手順でのみ実施。

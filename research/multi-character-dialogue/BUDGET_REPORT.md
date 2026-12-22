# BUDGET_REPORT — 2026-12-22 16:32 JST

- ブランチ: `research/multi-character-dialogue`
- 台帳: `GPU_RESOURCE_LEDGER.json` / `TOKEN_USAGE_LEDGER.json`（ルート集計）、`stage_a3/GPU_RESOURCE_LEDGER.json` 等（ステージ別詳細）、`stage_a4/logs/cu_usage_log.jsonl`。
- GPU予算: 総上限 **80 CU**。Stage A2 7.89 + Stage A3 4.21 + A4試行0.36 + 本番cycle1 0.44 = **12.90 CU使用**、**残67.10 CU**（台帳値; 最新Colab実残高で再計算）。
- Colab実状態（16:31 JST WSL確認）: **残高258.17 CU**、rate 0.00/hr、active 0、sessionsなし（予備30 CU以上を維持）。追加CU購入なし。
- 研究トークン: 上限 **1,000,000,000**。measured **3,975,149**（Stage A2 3,414,744 + Stage A3 560,405）。残 measured **996,024,851**。A4エージェント実トークンは未計測のため予約保守保持（storeに750,000予約、台帳measuredには未加算）。Judge未計測分も別管理。
- 有料API: **0回/$0**。DeepSeek実API検証は未承認のため未実施。Irodori TTS不使用。
- 予算研究配分（推奨・実績に応じ変更）: 大規模会話生成22%、選好/自然さ/面白さ18%、人格/関係/記憶15%、ターン制御/蒸留12%、画面同期/実況15%、長時間評価12%、予備6%。
- 停止ガード: Colab残高<30 CUでGPU停止、残研究CU<0.5で新規GPU停止、使用量照合不能時は消費0扱いせず予約額保持＋GPU停止、トークン予約は実測不能時保持。全目標達成・予算上限・人間判断必須まで継続。
- 注: ルートGPU_RESOURCE_LEDGERはworkflow cycle1で12.90/67.10/258.17に更新された（未コミット差分をコミット予定）。最新実測は必ず `wsl ... colab usage` で確認してからGPUを使う。

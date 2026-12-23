# GPU_RESEARCH_HANDOFF — Stage A8-GPUへの実測データ引継ぎ

- 目的: 別スレッドのStage A8-GPUへ、直接DeepSeek APIの実測速度・トークン・キャッシュ・失敗・費用データを渡す。**APIキー・認証情報・残高画面・個人情報は含めない**。DeepSeek生成本文の学習利用は契約条件確認まで保留（ラベル学習には使用しない）。
- 実測ファイル: `data/raw_calls.jsonl`（全176コール）, `REAL_TOKEN_USAGE.csv`, `results/analysis.json`, `API_BUDGET_LEDGER.json`, `results/realtime_sim_run.json`。
- 実行条件: `deepseek-flash`, non-thinking, stream=true（Xのみ非stream）, temperature 0.7, max_tokens 180–320（thinking比較のみ400）, PC Windows、off-peak中心。実測日時 2026-12-23 JST。

## 1. 実測分布（要点）
- 初回有意味発言（T5−T2）V共有8: P50 797.67ms / P95 1134.99ms。Y共有8: P50 667.29ms / P95 1052.71ms。
- 全生成（T7−T2）V: P50 969.1ms / P95 1364.11ms。Y: P50 995.37ms / P95 1226.88ms。
- 発言数別の全生成・行ごとの完成時間: `results/analysis.json` の `line_count`（1/2/3/4/6/dynamic、`line_completion_p50_ms`/`p95_ms`）。
- 入出力トークン分布: `REAL_TOKEN_USAGE.csv` の input_tokens/cache_hit/cache_miss/completion/reasoning。代表平均は `REAL_API_COST_REPORT.md`。
- キャッシュ: stable/changed条件の実測 hit/miss は `results/analysis.json` の `cache` と `CACHE_HIT_REPORT.md`（実測のみ、推測補完なし）。
- リクエスト失敗率: 全176コールで timeout 0 / error 0 / parse_error 1 / budget_stopped 0。詳細 `FAILURE_CASES.json`。
- 費用計算式: `cost_usd = (cache_hit*p_hit + cache_miss*p_miss + completion_tokens*p_out)/1e6`（completion_tokensはreasoning込み、二重計上なし）。off-peak $0.003/$0.15/$0.60、peak倍。USD/JPYは会計161.6、ガード170。実測合計は `API_BUDGET_LEDGER.json`。

## 2. 先読み制御への示唆（実測ベース）
- 直接APIではTTFT/初回発言が数百msで、OpenCode Goの十数秒wallとは別物。先読みバッチ（2〜4発言）をstreamingで受けて1発言目から表示する構成が現実的。
- pipe/NDJSON/JSONいずれも増分パーサで最初の完成発言を早く出せる（形式比較参照）。JSON fullでもオブジェクト単位の増分抽出は可能だったが、pipeが最速・最小。
- 入力圧縮（Y）でinputトークン・費用を削減可能（V→Y）。キャッシュヒットは実測usageに基づき、ヒットする環境ではさらなる入力費用削減が期待できるが、ヒット率を推測で仮定しない。
- 動的発言数・ユーザー優先・画面変化時の先読み破棄・未表示非記憶の制御は、A7.1状態機械＋A8実測レイテンシで再評価可能。6発言は遅延・費用増のため常用非推奨。
- 注意: 単一PC・小標本・off-peak中心。Android実機・モバイル回線・ピーク時間・画像入力は未検証。


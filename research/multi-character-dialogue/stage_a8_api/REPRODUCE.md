# REPRODUCE — Stage A8-API 再現手順

## 0. 重要な注意（費用）
- 本Stage A8-APIはオーナー承認済みの**直接DeepSeek API**を、絶対上限 **¥10**（実行枠は安全余裕込み¥8.5）で使用した。**台帳 `API_BUDGET_LEDGER.json` は累積・再起動引継ぎ用であり、リセット・削除・再初期化しない**。再実行すると追加課金が発生し、残枠を超える場合はガードが自動停止する。デフォルトでは再実行しない。
- APIキーはリポジトリに書かない。安全な設定方法:
  - 環境変数 `DEEPSEEK_API_KEY` を実行プロセスのみに設定する、または
  - 既存のローカル secrets JSON（`~/.cline/data/secrets.json` の `deepSeekApiKey`）を利用する、または
  - 環境変数 `A8_DEEPSEEK_API_KEY_FILE` でローカルJSONファイルを指定する。
  - **チャットへの貼り付け・Gitへのcommit・ログ出力は禁止**。スクリプトはキーを表示しない。
- 入力は自作合成シナリオのみ（`scripts/scenarios_a8.py` が13テーマ×2モード=26件を生成）。実ユーザーの画面/会話/個人情報を送信しない。

## 1. モックテスト（無課金・必須）
```powershell
python -X utf8 -m unittest discover -s tests -p "test_budget_guard.py"
python -X utf8 -m unittest discover -s tests -p "test_direct_api_a8.py"
```
- 12+7=19 tests PASS（予算上限・並行reserve・再起動・緊急停止・タイムアウト保守計上・APIエラー・SSE/増分パーサ・キー非ログ）。

## 2. 事前確認（無課金GETのみ）
```powershell
python -X utf8 scripts/precheck_api.py
```
- `/models` で `deepseek-flash`/`deepseek-v4-pro` を確認、`/user/balance` で利用可否を確認（残高画面・キーは保存しない）。公式価格は `data/pricing_20261223.json` に記録。

## 3. 実API実行順（当時実行済み・再実行は追加課金）
1. `python -X utf8 scripts/run_smoke.py`（2 calls）
2. `python -X utf8 scripts/run_prompt_comparison.py`（108 calls）
3. `python -X utf8 scripts/run_line_count_experiment.py`（24 calls）
4. `python -X utf8 scripts/run_format_experiment.py`（16 calls）
5. `python -X utf8 scripts/run_cache_experiment.py`（12 calls）
6. `python -X utf8 scripts/run_thinking_comparison.py`（2 calls）
7. `python -X utf8 scripts/run_realtime_sim.py`（6 calls）
- 各スクリプトは既存 `request_id` を `data/raw_calls.jsonl` から検出してスキップ（再実行時の二重課金防止）。ガードが上限超過を予測した場合は送信前に `budget_stopped` で停止。
- 緊急停止: `stage_a8_api/EMERGENCY_STOP` ファイルを作成、または環境変数 `A8_EMERGENCY_STOP=1`。次の予約で拒否される。

## 4. 分析・レポート生成（無課金）
```powershell
python -X utf8 scripts/analyze_a8.py
python -X utf8 scripts/build_reports_a8.py
python -X utf8 scripts/check_a8.py
```
- 出力: `REAL_TOKEN_USAGE.csv`, `MONTHLY_COST_SIMULATION.csv`, `FAILURE_CASES.json`, `results/analysis.json`, 各レポート。
- モック/シミュレーションと実測の区別: 実測は `data/raw_calls.jsonl` の直接API呼び出しのみ。月額CSV・一部推定は外挿。PC実測はAndroid実機ではない。

## 5. 既存資産の再利用
- プロンプトA/D/G/U: `stage_a7_2/scripts/prompts_a72.py`（A–Lは `stage_a7/scripts/prompts_a7.py`）。
- ルール代理評価: `stage_a7/scripts/evaluate_a7.py`（人間評価ではない）。
- 状態機械: `stage_a7_1/scripts/dialogue_state_machine.py`。
- 直接APIガードの着想元: `stage_a7_2/scripts/direct_api_adapter.py`（乾式候補）をA8用に強化し、絶対¥10上限・予約/確定・並行/再起動・保守計上を追加。


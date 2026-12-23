# DIRECT_API_APPROVAL_PLAN — Stage A7.2 Phase 10（実行準備完了 / 有料API未実行）

- 状態: **直接有料DeepSeek APIは0 calls / $0**。オーナーの明示承認と実費枠設定まで、いかなる従量課金APIも呼び出さない。本計画は準備・計算・ドライラン検証のみ。
- アダプター候補: `scripts/direct_api_adapter.py`（dry-run既定、`allow_paid=True`と環境変数キーが必要）。実装機能: OpenAI互換SSE streaming、TTFT/first-complete-utterance/full計測、usage（cache hit/miss/output/reasoning）取得、公式価格計算、call上限・USD/JPY上限・kill-switchファイル・タイムアウト/APIエラー安全復帰、キー非ログ出力。モックテスト **10/10 PASS**（`tests/test_a72_direct_api_adapter.py`）。実ネットワーク/実キーは未使用。
- 公式価格（2026-12-23取得、https://api-docs.deepseek.com/quick_start/pricing、deepseek-flash / DeepSeek-V4.1-Flash-1214）: off-peak hit $0.003/1M・miss $0.15/1M・output $0.6/1M、peak hit $0.006/1M・miss $0.3/1M・output $1.2/1M。Peak=01:00-04:00/06:00-10:00 UTC 月〜金（中国祝日除く）。価格改定あり得るため実行時に再取得。
- 換算仮定: 1 USD = 150.0 JPY（計画用仮定、実際の請求はUSD）。A7実測1コール平均: input 1368.6、output 113.6、reasoning 315.5 tokens（reasoningをoutput課金と保守仮定）。固定prefix率 49.1%、cache hit率50%を仮定ケースとして提示。

## パイロット別 理論最大コール数と推奨上限（80%）
| 予算上限 | 条件 | 推定$/call | 理論最大calls | 推奨call上限(80%) | 想定input tokens | 想定output tokens |
|---|---|---|---|---|---|---|
| 10 | off-peak/cache0 | 0.4627 | 144 | 115 | 0.20M | 0.06M |
| 10 | off-peak/cache50 | 0.4134 | 161 | 128 | 0.22M | 0.07M |
| 10 | peak/cache0 | 0.9255 | 72 | 57 | 0.10M | 0.03M |
| 10 | peak/cache50 | 0.8267 | 80 | 64 | 0.11M | 0.03M |
| 30 | off-peak/cache0 | 0.4627 | 432 | 345 | 0.59M | 0.19M |
| 30 | off-peak/cache50 | 0.4134 | 483 | 386 | 0.66M | 0.21M |
| 30 | peak/cache0 | 0.9255 | 216 | 172 | 0.30M | 0.09M |
| 30 | peak/cache50 | 0.8267 | 241 | 192 | 0.33M | 0.10M |
| 100 | off-peak/cache0 | 0.4627 | 1440 | 1152 | 1.97M | 0.62M |
| 100 | off-peak/cache50 | 0.4134 | 1612 | 1289 | 2.21M | 0.69M |
| 100 | peak/cache0 | 0.9255 | 720 | 576 | 0.99M | 0.31M |
| 100 | peak/cache50 | 0.8267 | 806 | 644 | 1.10M | 0.35M |
- **Pilot 1（≤10円）**: 例) off-peak/cache0で理論約144 calls、推奨80%上限 115 calls。内容: 形式比較(pipe/ndjson/json_full)の実API TTFT/first-utterance/full/usage/cache実測、同一8シーン程度、ストリーミング安全表示、リトライ1回、請求/usage照合。成功率・品質の確定は行わない探索。
- **Pilot 2（≤30円）**: 例) 理論約483 calls（off-peak/cache50）、推奨 386 calls。内容: U/S1/T1/T2プロンプトの直接API検証、ユーザー優先/掛け合い/1人の小規模比較、キャッシュヒット実測、API節約方式の実測置換。
- **Pilot 3（≤100円）**: 例) 理論約1612 calls（off-peak/cache50）、推奨 1289 calls。内容: 100シーンA〜L再比較または最終候補の反復評価、usage/cache/請求の再現性確認、独立/人間評価用サンプル。
- 上記は**理論最大値**で、実モデルのinput長・reasoning量・失敗再試行・peak時間・キャッシュヒットで変動する。必ず予算上限をadapterの`BudgetGuard(jpy_allocated=...)`に設定し、80%推奨上限とkill-switchで停止する。1 callあたり最大出力トークン上限（例220）も設定。

## 承認チェックリスト（オーナー）
1. 実費上限（Pilot 1: 10円 / Pilot 2: 30円 / Pilot 3: 100円）と、どのPilotから実施するか。
2. 使用モデル名・エンドポイント・APIキーの安全な注入方法（リポジトリに書かない）。
3. 実行時刻（peak/off-peak）、最大コール数、最大出力トークン、kill-switch手順、ログ保存先。
4. 出力の研究利用範囲（評価・学習利用条件）とキャッシュ利用の確認。
- 承認後も有料APIは自動で呼ばない。明示承認されたPilotのみ、adapterのdry_run=False + 環境変数で実行し、usage/請求を`results/`へ実測保存する。緊急停止はkill-switchファイル作成で即時BudgetExceeded。タイムアウト30秒・APIエラー時は安全に戻り再試行上限を設ける。

## 事前準備の検証結果
- ストリーミングSSEパーサ: chunk単位で完全発言だけをemit、部分文非表示、usage/cache計上、TTFT/first-utterance/fullを記録。ユニットテストPASS。
- CLI到着プローブ（参考、直接APIではない）: first text event ms = FMT_pipe=16341.8 | FMT_pipe=15746.83 | FMT_json_full=30261.5。CLI経由ではtoken-level streamingが観測できず、直接APIでのTTFT検証が必要であることを確認。
- 本計画は**有料APIを一切実行していない**（tx ledger paid_api.calls=0, usd_spent=0）。

## A4-E2??????SSE???Pilot1?????
- `scripts/a4_e2_mock_sse_a72.py`: ????127.0.0.1 mock SSE?adapter??HTTP???**11/11 PASS**?request-start/TTFT/first-utterance/full/usage/cache/cost/timeout/kill-switch/budget guard/dry-run?????`MOCK_ONLY_NOT_LIVE_EVIDENCE`???API 0 calls/$0???????????????EOF???????????Python/Java?????
- `scripts/plan_api_pilot1_a72.py`: ??Pilot1???8????pipe/ndjson/json_full?cap48/96=48 calls?off-peak??10??kill-switch?retry1??`results/a4_e2/A4_E2_API_01_PLAN.json`????????1.89??A7???????cache0?150?/USD???????`--execute-approved-pilot1`???env?????API???off-peak???**????????0 calls/$0?**?

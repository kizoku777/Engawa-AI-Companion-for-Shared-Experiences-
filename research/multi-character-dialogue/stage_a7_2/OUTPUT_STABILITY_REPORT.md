# OUTPUT_STABILITY_REPORT — Stage A7.2 Phase 3

- 目的: 実DeepSeek出力形式の生成功率・非破壊正規化後成功率・有効発言取得・出力トークン・途中到着時の利用可能性を比較。対象は8シーン（single4/duo4、ジャンル・ユーザー有無を分散）×6形式=48実生成（OpenCode Go隔離、同一ベースG指示、形式のみ変更）。A7 920行のJSON full（70.0% strict）も参考値。
- 注意: 形式成功率と日本語の自然さ・会話品質は別評価。短い相槌に句点がないことを形式失敗にしない。**99.5%目標は今回のraw実測では未達**。固定台本・直接APIは使用していない。

## 形式別 実測
| format | n | raw strict | normalized | 正規化gain | mean valid lines | output tok平均 | output tok/有効行 | timeout | 空出力 | parse error内訳 |
|---|---|---|---|---|---|---|---|---|---|---|
| json_full | 8 | 75.0% | 87.5% | 0.12 | 2.12 | 143.6 | 67.6 | 0.0% | 12.5% | {'empty_output': 1, 'json_error:JSONDecodeError': 1} |
| json_compact | 8 | 62.5% | 62.5% | 0.00 | 1.75 | 51.8 | 29.6 | 0.0% | 25.0% | {'empty_output': 2, 'parse_error:JSONDecodeError': 1} |
| ndjson | 8 | 62.5% | 0.0% | -0.62 | 1.88 | 34.8 | 18.5 | 12.5% | 37.5% | {'empty_output': 3} |
| pipe | 8 | 75.0% | 0.0% | -0.75 | 2.00 | 51.1 | 25.6 | 0.0% | 0.0% | {'pipe_line_format': 2} |
| quote | 8 | 75.0% | 0.0% | -0.75 | 2.00 | 40.0 | 20.0 | 0.0% | 12.5% | {'quote_line_format': 1, 'empty_output': 1} |
| stream_end | 8 | 75.0% | 0.0% | -0.75 | 2.50 | 60.2 | 24.1 | 0.0% | 0.0% | {'stream_line_format': 2} |

- raw strict 最大: **json_full = 75.0%**（8件中6件）。全形式で空出力または形式逸脱が発生し、99.5%には遠い。
- 2回試行の独立仮定推定 `1-(1-p)^2`: json_full=93.8%, json_compact=85.9%, ndjson=85.9%, pipe=93.8%, quote=93.8%, stream_end=93.8%。最大でも約94%で、確率推定にすぎないが**1回再試行だけでは99.5%に届かない**。空出力の根本原因（CLI/エージェント/負荷）対策と形式+リトライ+場合により3回上限が必要。
- **非破壊正規化**: JSON fullのみ1件回復（75%→87.5%）。行形式は正常出力なら既にstrict、失敗は空出力/行形式違反で正規化対象外。壊れたJSON・途中出力の強制修復は行わず、誤修復0。
- **出力トークン削減効果（実測）**: 有効発言あたりoutput tokensは JSON full 67.6 に対し、quote 20.0、ndjson 18.5、stream_end 24.1、pipe 25.6、json_compact 29.6。メタ・括弧・キー反復の削減が効く。発言の自然さは別途人間評価が必要。
- **途中到着**: 行形式（ndjson/pipe/quote/stream_end）は改行単位で完全発言のみを順次パース可能（増分パーサでpartial未表示をテスト、Android候補 `A72IncrementalParser` も45/45制御ケース・増分テストPASS）。JSON full/compactの素朴パーサは全体到着まで1発言も確定できない。ただしOpenCode CLIのイベント到着実測（下記）ではテキストが終盤にまとめて来ており、真のTTFT/部分到着は**直接API Streamingでしか検証できない（未承認）**。
- `results/format_analysis.json`, `format_by_format.csv` に全数値。

## CLIイベント到着プローブ（参考・T3/OpenCode、直接API TTFTではない）
- 4コール（2シーン×pipe/json_full）をstdout行で時刻計測。OpenCode CLI `--format json` のテキストイベントは最初のJSONイベント到着より遅く、pipeで約15.7〜16.3秒、json_fullで約30.3秒またはnull（イベント構造差）。wall 18.6〜32.0秒。
| scenario | method | format | wall ms | first JSON event ms | first text event ms | last event ms | events |
|---|---|---|---|---|---|---|---|
| a7_c0001 | FMT_pipe | pipe | 21478.21 | 15724.57 | 16341.8 | 19396.15 | 3 |
| a7_c0001 | FMT_json_full | json_full | 22017.09 | 15517.97 | None | 21110.76 | 7 |
| a7_c0026 | FMT_pipe | pipe | 18639.29 | 12288.69 | 15746.83 | 17910.37 | 3 |
| a7_c0026 | FMT_json_full | json_full | 31974.1 | 19649.12 | 30261.5 | 30713.72 | 3 |
- この結果はCLI起動・エージェント実行・セッションを含み、モデルのtoken stream速度ではない。直接APIのTTFT/first-utterance/fullは adapter で計測準備済みだが**0 calls/$0でUNVERIFIED**。

## 推奨と次の実験
- 候補形式: `pipe`/`quote`/`ndjson`系は出力トークンが少なくAndroid増分表示と相性が良いが、raw strictは75%前後。まず **jsonフル/行形式のどちらでも「空出力対策のプロンプト先頭固定＋失敗1回再試行＋CLI負荷低減」** を反復し、形式成功率と発言あたりトークンの両方を再測定する。
- 形式パターンごとに出力品質（自然さ）が変わらないか人間評価UI/独立Judgeで確認し、見た目が変わらないpipe/quoteを第一候補にする。JSON fullは互換性が高いがトークンが約2.5〜3.5倍。

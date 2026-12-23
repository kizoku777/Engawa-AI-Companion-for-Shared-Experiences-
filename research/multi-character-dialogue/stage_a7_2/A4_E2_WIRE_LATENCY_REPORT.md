# A4-E2 WIRE LATENCY / G18 REPORT — Stage A7.2 (CPU-only, no paid API, no GPU)

- 目的: G18「会話生成全体の2〜3秒以内高速化」を、ローカルQwenの serving 速度ではなく**本番DeepSeekのwire-time予算**として分解する。まずCPUのみでクライアント側オーバーヘッド（parse/増分emit/表示スケジューラ/Arbiter）を凍結データ上で実測し、直接APIは承認まで0 callsを維持する。
- **結論（達成判定）: G18は未達成（achieved=false / UNVERIFIED）。** 直接有料DeepSeek APIの実測は0 calls/$0のため、T3→T7（request-start→all-utterance）の2〜3秒達成は依然として検証不能。CPU replay値は**生成速度ではなく**クライアント側CPUオーバーヘッドのみ。T3/OpenCode wallは非API証拠。
- 予算: GPU 30.4/80 CU（本サイクル0 CU追加、GPU無効）、研究トークン 9,103,688/1,000,000,000（本サイクル新規生成0）、有料API 0 calls/$0、追加CU購入なし。
- 成果物: `results/a4_e2/A4_E2_WIRE_MATRIX.json`, `A4_E2_WIRE_CONFIGS.csv`, `A4_E2_REPLAY_01.json`, `A4_E2_REPLAY_01_METHOD_CAP.csv`, `A4_E2_MOCK_02.json`, `A4_E2_API_01_PLAN.json`, `A4_E2_QUAL_03.json`; scripts `a4_e2_wire_matrix_a72.py`, `a4_e2_replay_a72.py`, `a4_e2_mock_sse_a72.py`, `plan_api_pilot1_a72.py`, `build_speed_qual_a72.py`; tests `test_a72_mock_sse_e2.py`。

## 1. A4-E2-WIRE-00 — 凍結マトリクス（生成なし）
- 方式 A–G（+参照 H–L）、cap 24/48/64/96/128、format family json_min(=json_compact)/ndjson/custom(=pipe) + 比較用json_full、batch 1/2/4、single/duo → 一次設定 **840通り**（7×5×4×3×2）を凍結（`A4_E2_WIRE_CONFIGS.csv`）。No new generation。
- T0–T7 タイムスタンプ定義を明文化: T0イベント、T1 Arbiter優先度判断、T2コンテキスト構築、T3 request_start、T4 first token(TTFT)、T5 first complete utterance、T6 first display due、T7 full generation complete。生成目標はT3→T7（P95≤3s, aim≤2s）とT3→T5（P50≤1s）。T3/T4/T5/T7の直接API値は**UNVERIFIED**（mockはMOCK_ONLY_NOT_LIVE_EVIDENCE）。
- 失敗基準: timeout / unresponded / filler・backchannel-only / hit-cap / forced JSON closure / truncation / parse failure / priority violation。
- 凍結データ: A7 unique 920行（A–H各100 + I–L各30、single 460/duo 460）、A7.2 format 48行、Android parser vector 145、user case 45。SHA-256を`provenance_sha256`に記録。

## 2. A4-E2-REPLAY-01 — CPUクライアント側リプレイ
**注意: 以下は全てホストPython CPU上で凍結テキストを処理した時間。モデル生成・prefill/decode・ネットワーク・実機表示時間を含まない。「2〜3秒生成」の証拠として使用禁止。**

- 等価性検証: strict parse **968/968 (100%)**（A7 920 + format 48）、Android vector **145/145**、user-priority 45ケース分類 **45/45**・決定 **45/45**、増分行形式 vs 全文パーサ **23/23 (100%)**、vector増分等価 **100%**。
- A7 920行（json_full）クライアントCPU:
  | 項目 | P50 ms | P95 ms | P99 ms |
  |---|---|---|---|
  | parse | 0.0078 | 0.0137 | 0.0203 |
  | incremental feed CPU | 0.0074 | 0.0130 | 0.0203 |
  | first-emit CPU | 0.0084 | 0.0144 | 0.0229 |
  | display scheduler plan | 0.0011 | 0.0021 | 0.0028 |
  | user Arbiter decide+validate | 0.0103 | 0.0200 | 0.0283 |
  | client total (parse+inc+sched+arb) | 0.0202 | 0.0428 | 0.0656 |
  | display window（式による予定間隔） | 564.0 | 1008.0 | 1092.0 |
- 形式別（A7.2 format 48行、各形式n=8の小規模）クライアントCPU total P50/P95/P99 ms:
  custom(pipe) 0.0183/0.0333/0.0352、json_min 0.0216/0.0344/0.0370、ndjson 0.0228/0.0597/0.0658、json_full 0.0195/0.0565/0.0640、quote 0.0221/0.0802/0.0942、stream_end 0.0219/0.0346/0.0356。parse/emit/スケジューラはいずれも1ms未満。
- 増分emit開始チャンク（8文字固定の合成チャンク、n=8）: custom 中央値2/6チャンク、stream_end 2/8、quote 2.5/5.5、ndjson 4/10.5、json_min 11/10（全文パースのみ）、json_full 13.5/13.5。**行形式はストリーム途中で完全発言をクライアント側で先にemit可能**（実APIの到着タイミングは未計測）。
- 145 Android vector host CPU: parse P50/P95/P99 0.0063/0.0124/0.0226 ms、増分行形式 0.0052/0.0130/0.0149 ms、scheduler 0.0009/0.0021/0.0036 ms。user Arbiter decide P50/P95/P99 0.0064/0.0141/0.0153 ms（P0 0.0019ms、P1 0.0065ms、P2 0.0090ms）。
- **cap推論（生成なし・凍結usageに基づく仮定）**: `hit_cap` は凍結実測 output+reasoning ≥ cap と定義。A7 920行では cap48で882行、cap96で769行、cap128で696行がhit-cap推論。outputのみ診断では cap48 682行、cap96 137行、cap128 63行。strict_success（parse成功かつtimeout/truncation/forced closure/hit-capなし）は cap24 0%、48 0.33%、64 1.2%、96 6.09%、128 10.33%。format 48行は cap96で6.25%、cap128で8.33%。OpenCode Go実測はreasoningが大きく、低capは実質的に出力を切る危険が高い。**直接APIのnon-thinking/実reasoning量と実cap挙動はPilotで検証必須**。
- format48の主な失敗（cap非依存）: parse failure 14/48、truncation 3、forced closure 1、timeout 1、unresponded 3（strict行基準のproxy）。

## 3. A4-E2-MOCK-02 — ローカルmock SSEサーバ検証（MOCK_ONLY_NOT_LIVE_EVIDENCE）
- 127.0.0.1のみのOpenAI互換SSE mockに対して`direct_api_adapter.py`を実HTTPで検証。**11/11 PASS**、mock受信8リクエスト、**有料API 0 calls/$0・外部ネットワークなし**。
- 検証項目: request_start（UTC/epoch/サーバ到着差）、response headers、TTFT、first-complete-utterance、full、usage/cache/reasoning、公式価格コスト、タイムアウト（初トークン前/初発言後）、SSE error / HTTP 500、kill-switch（要求0）、budget超過（記録後例外＋次回ブロック）、max_calls、dry-runブロック。
- 参考loopback値（**live証拠ではない**）: pipe TTFT/first-utt 64.2ms、full 109.9ms、headers 42.8ms、request-start→server到着 42.4ms、usage 1200入力(cache hit 800/miss 400)/出力30(reasoning10)、推定コスト $0.0000804（150円/USD仮定で0.0121円）。slow_after_firstはTTFT 22.6ms観測後にtimeoutし部分計測を保持。
- 実装改善: (1) ストリーム末尾に改行がない最終行が増分パーサで落ちるバグを発見し、Python/Java両方に`flush()`を追加（テスト・host JVM PASS）。 (2) timeout時にそれまでのTTFT/first-utteranceを失わないよう修正。 (3) HTTPErrorの安全処理とclose。 (4) adapterに`base_url`注入（mock専用、既定は公式URL）。有料APIの呼び出し条件は従来どおりdry_run=False+キー+明示承認。

## 4. A4-E2-API-01 — 直接API Pilot 1（GATED / 未実行）
- 状態: **GATED_NOT_EXECUTED_OWNER_APPROVAL_REQUIRED**。有料API **0 calls/$0**。
- 固定設計（`A4_E2_API_01_PLAN.json`）: 凍結8シーン（single 4/duo 4）× pipe/ndjson/json_full × cap48/96 = **48 calls**、off-peak必須、上限10円、max_tokens≤96、timeout30s、retry最大1、kill-switchファイル、使用量/請求照合必須。
- 予算試算（A7実測平均 input 1368.6、output+reasoning 429.1、公式価格off-peak・150円/USD仮定）: cache0/cap96で **$0.01262 ≒ 1.89円**、cache50で **1.17円**。10円上限内だが推定にすぎず、実usage/請求記録まで主張しない。
- 実行ゲート: `--execute-approved-pilot1` + env `ENGAWA_PILOT1_APPROVED=I_UNDERSTAND_PAID_API_MAX_10JPY` + `DEEPSEEK_API_KEY` + off-peak + kill-switch不在。未承認のため未実行。

## 5. A4-E2-QUAL-03 — 人間/独立Judgeゲート（UNVALIDATED）
- 既存ブラインドUI（`HUMAN_BLIND_EVALUATION/index.html`）に厳格な速度候補ペア **13組を追加**（60→73ペア、匿名IDのみ、方式/形式名はblind_keyのみ）。内訳: pipe/ndjson/json_compact 各 vs json_full の同一シーン比較。
- 48件ブラインドシート `HUMAN_BLIND_EVALUATION/SPEED_CANDIDATES/speed_candidates_sheet_48.csv` を作成（凍結format 48出力、シャッフル、採点欄空欄、表示可能34/解析失敗14を含む）。キーは`blind_key_48.json`（評価者非公開）。
- 独立非DeepSeek Judgeプロトコル `HUMAN_BLIND_EVALUATION/SPEED_CANDIDATES/JUDGE_PROTOCOL.md` を作成。**人間評価者0名、Judge calls 0、スコア0**、`acceptability_claim=false`。速い形式は品質評価完了まで不採用。

## 6. Android候補/handoff
- host JVM（OpenJDK17、実機ではない）で再検証: parser **145/145**、strict 97/97、user classify/decision **45/45**、scheduler境界/plan/cancel PASS、増分EOF flush（pipe最終行・stream_end END改行なし）PASS。host-JVM parser P50 0.0229ms / P95 0.0705ms。
- 実機E2E（割込み≤100ms、表示間隔150–600ms、T0–T7、メモリ/電池/温度）は依然UNVERIFIED。`ANDROID_INTEGRATION_HANDOFF.md`参照。

## 7. 次の一手
1. オーナー承認後にPilot 1（48 calls、≤10円、off-peak）を実行し、T3→T4/T5/T7、usage/cache/実請求、cap挙動（特にreasoning/non-thinking）を実測する。承認なしなら追加生成・GPU・有料APIは行わない。
2. 48件シート＋拡張UIを人間が評価し、独立非DeepSeek Judgeを利用可能なら実施。品質未評価の形式を採用しない。
3. Android実機で実測（host値は実機値を代替しない）。

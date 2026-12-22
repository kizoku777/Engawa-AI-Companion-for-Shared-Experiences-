# A4-LAT-001 / A4-E2 追加候補 GPU実測レポート（NVIDIA L4, 2026-12-23 04:09–05:12 JST）

- Run ID: `lat_20261223_040930`（session `engawa-scout-l4-040306`、所有scoutセッション）
- GPU: **NVIDIA L4**、torch 2.14.1+cu130 / transformers 5.24.1 / accelerate 1.16.0 / bitsandbytes 0.51.0、4bit NF4、dtype bfloat16（L4はAmpere以降）
- 実行: `a4_gpu_worker.py` が scout 所有 L4 を claim し、`a4_remote_driver.py` が9コマンドを順次実行。全9コマンド **returncode=0**、リモート完了 **04:42:09 JST**（合計 1907.4s = 31.8分）。
- 成果物: `stage_a4/data/a4_latency_lat_20261223_040930/`（`A4_LATENCY_REPORT.md`, 各サブディレクトリの `results.jsonl`/`summary.json`/`meta.json`/`progress.log`）
- **運用不備（記録）**: workerのprobeが `DONE.json` を12,000文字に切り詰めて返したため（実体20,849bytes）、workerが04:42の完了を検知できず05:12の55分ハードタイムアウトまでL4を保持し続けた。05:12に成果物回収・所有セッション停止（`Session terminated`, active 0, sessionsなし）。probe切り詰めとダウンロード対象（`judge_results.jsonl`, `speculative_probe.json`）を修正済み。この待機で約30分・約1.37 CUを浪費した（CUに計上）。

## 1. 予算・台帳（実測）
- L4所有セッション消費: **2.83 CU**（balance 250.14→247.31、worker実測。うち実実験31.8分≒1.45 CU、検知遅れ待機30分≒1.37 CU、scout確保〜claimは別途）。
- 所有分累積: **17.02 / 80 CU**（旧所有14.19 + L4 2.83）。残（所有基準）62.98 CU。
- 同時利用分を含む保守的累積: 旧account-side 16.01 + 待機中他セッション消費4.92（255.06→250.14）+ 本L4 2.83 = **23.76 / 80 CU**、残 **56.24 CU**。
- Colab残高: **247.31 CU**（予備30 CU以上）、rate 0.00/hr、active 0、sessionsなし。
- 計測トークン: 本run **388,591**（入力359,769＋出力28,822、judge 30,504含む。prefix-cache runはプロンプト全トークンで保守計上）。累積 **4,488,138 / 1,000,000,000**。
- 有料API: **0回/$0**、追加CU購入なし、Irodori TTSなし、mainマージなし。

## 2. 実測サマリ（G18速度目標: first P50≤1s / full P95≤3s（可能なら≤2s）/ gap 0.15–0.60s / interrupt≤100ms）

### 2.1 Latency main sweep（5 scenarios × single/duo × 3 formats × caps 24/48/64/96/128 = 150 req/model）
| model | n | strict success | parse valid | first P50 / P95 (ms) | full P50 / P95 (ms) | ≤2s / ≤3s | decode tok/s (P50) | prefill P50 | 主な失敗 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Qwen/Qwen3-4B 4bit | 150 | **59/150 (39.3%)** | 94/150 (62.7%) | **1185 / 2471** | **3178 / 3916** | 20.0% / 35.3% | **14.5** | 129ms | hit_cap 45 (truncated 43), strict_parse_invalid 56, incomplete 31, <2発言 29, single非A 9 |
| Qwen/Qwen3-1.7B 4bit | 150 | **19/150 (12.7%)** | 33/150 (22.0%) | **1094 / 2245** | **2142 / 3494** | 46.7% / 82.0% | **18.8** | 69ms | strict_parse_invalid 117 (malformed JSON/NDJSON, code fence), hit_cap 46, incomplete 49, <2発言 43, single非A 3 |

- **目標未達（negative result）**: 両モデルとも first meaningful P50 >1s（全体）、full P95 >3s、strict success <40%。ただし **Qwen3-1.7Bの成功例のみ**は first P50 573ms / full P95 2247ms と目標内だが、成功は19/150のみで母集団として不成立。
- **形式別**:
  - Qwen3-4B: custom 26/50成功（parse 36/50）、json_min 15/50（27/50）、ndjson 18/50（31/50）。customが最良だが full P95 3787ms。
  - Qwen3-1.7B: custom 19/50成功（parse 31/50）が唯一実用。json_min 0/50（parse 1/50）、ndjson 0/50（parse 1/50）— JSON/NDJSONを閉じられずcode fence/破損が多い。
- **cap別**: cap 24/48は本文生成途中でhit_cap（強制閉鎖せず失敗扱い）。cap 64/96/128で改善するが、full完了が2–4秒に伸びる。4B custom cap64/96/128 success 60–80%/群、1.7B custom cap64/96 success 40–60%。
- **thinking leak**: 0/150（両モデル、non_thinking=True）。
- **成分分離（P50）**: 4B prefill 129ms / decode 3050ms / parse 0.37ms / preprocess 1.6ms。1.7B prefill 69ms / decode 2070ms / parse 0.31ms。**decodeが支配的（90%以上）**で、parse・表示スケジュールは無視できる。
- **品質ヒューリスティック（全リクエスト）**: 4B screen_grounded 65.3% / user_reply 65.6% / repetition 0% / mean 11.6字。1.7B screen 60.7% / user_reply 27.8% / repetition 11.3% / mean 11.1字。自然さ・面白さの証明にはならない。

### 2.2 Prefix KV cache 比較（同一model/scenario/format/mode/cap の36ペア、ウォーム後）
| model | prefill P50 main→prefix | full P50 main→prefix | ペアfull中央値差 | strict success main→prefix |
|---|---|---|---|---|
| Qwen3-4B | 131.9→114.5ms (−17.4ms) | 3331.9→3382.1ms | +32.3ms | 38.9→47.2% |
| Qwen3-1.7B | 69.0→76.2ms (+8.0ms) | 2538.3→2598.5ms | +81.4ms | 13.9→11.1% |

- prefix cache hitは全件True（suffix 318–347 tok / full 451–480 tok）。prefillは最大約17msしか短縮されず、decode支配のため**end-to-end短縮は確認されず**（ばらつき内）。プロンプトが短くprefix削減効果が小さい。cold prefix build 390.6ms。厳密なpaired seed/順序の反復計測が必要。

## 3. A4-E2 方式別（A–J、cap64、4 scenarios × single/duo = 80 experiments/model、event 600ms、playback boundary 1500ms）
### Qwen3-4B
| method | method_ok | strict_ok | first P50 | first visible P50 | full P95 | interrupt P50/max | user resp P50/P95 | calls | tokens | gap target | screen | repeat |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|
| A_serial | 8/8 | 8/8 | 1144ms | 1144ms | 3384ms | - | - | 2.0 | 33.8 | 0% | 87.5% | 12.5% |
| B_batch | 6/8 | 6/8 | 1229ms | 3601ms | 4358ms | - | - | 1.0 | 49.2 | 100% | 87.5% | 0% |
| C_prefetch | 5/8 | 5/8 | 1191ms | 1191ms | 4462ms | - | - | 2.5 | 107.9 | 25% | 100% | 12.5% |
| D_stream | 6/8 | 6/8 | 1173ms | 1173ms | 3699ms | - | - | 1.0 | 43.8 | 6% | 87.5% | 12.5% |
| E_stream_cancel | 8/8 | 0/8 | 629ms | 629ms | 647ms | 29.9 / 48.8ms | 1233 / 1396ms | 1.5 | 15.6 | 0% | 25% | 0% |
| F_stream_selective | 7/8 | 0/8 | 613ms | 613ms | 643ms | 16.2 / 44.5ms | 1078 / 1123ms | 1.5 | 15.0 | 0% | 25% | 0% |
| G_variable_prefetch | 7/8 | 0/8 | 628ms | 628ms | 662ms | 17.1 / 63.7ms | 1133 / 1385ms | 1.5 | 15.4 | 0% | 25% | 0% |
| H_parallel_latest | 6/8 | 6/8 | 1340ms | 6156ms | 7173ms | - | - | 2.0 | 85.2 | 88% | 100% | 0% |
| I_parallel_oldest | 0/8 | 6/8 | 1275ms | 3393ms | 7389ms | - | - | 2.0 | 90.9 | 100% | 87.5% | 0% |
| J_parallel_random | 0/8 | 6/8 | 1268ms | 3399ms | 7102ms | - | - | 2.0 | 87.4 | 100% | 100% | 0% |

### Qwen3-1.7B
| method | method_ok | strict_ok | first P50 | first visible P50 | full P95 | interrupt P50/max | user resp P50/P95 | calls | tokens | gap target | screen | repeat |
|---|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|
| A_serial | 8/8 | 8/8 | 687ms | 687ms | **1762ms** | - | - | 2.0 | 21.2 | 25% | 50% | 50% |
| B_batch | 5/8 | 5/8 | 643ms | 1691ms | 2958ms | - | - | 1.0 | 34.4 | 100% | 62.5% | 0% |
| C_prefetch | 4/8 | 4/8 | 649ms | 606ms | 2529ms | - | - | 2.5 | 85.8 | 58% | 62.5% | 0% |
| D_stream | 5/8 | 5/8 | 634ms | 634ms | 2299ms | - | - | 1.0 | 34.1 | 62.5% | 62.5% | 0% |
| E_stream_cancel | 7/8 | 0/8 | 600ms | 598ms | 651ms | 26.5 / 51.4ms | 650 / 693ms | 1.5 | 16.4 | 0% | 37.5% | 0% |
| F_stream_selective | 7/8 | 0/8 | 598ms | 583ms | 652ms | 34.9 / 52.1ms | 648 / 885ms | 1.5 | 16.6 | 0% | 50% | 0% |
| G_variable_prefetch | 6/8 | 1/8 | 602ms | 549ms | 633ms | 1.7 / 49.3ms | 600 / 601ms | 1.5 | 15.5 | 12.5% | 12.5% | 0% |
| H_parallel_latest | 3/8 | 3/8 | 669ms | 3680ms | 4633ms | - | - | 2.0 | 68.8 | 100% | 62.5% | 0% |
| I_parallel_oldest | 0/8 | 4/8 | 997ms | 1789ms | 5269ms | - | - | 2.0 | 72.6 | 100% | 75% | 0% |
| J_parallel_random | 0/8 | 2/8 | 1176ms | 2172ms | 5240ms | - | - | 2.0 | 76.9 | 100% | 62.5% | 0% |

### E2の読み取り
- **割込み処理**: E/F/Gのイベント検知→キャンセルackは **P50 1.7–34.9ms、最大 63.7ms** で、全件 **≤100ms目標を達成**（合成イベントトレース、L4実測）。割込み後の優先応答は1.7Bで **P50 600–650ms / P95 601–885ms**（≤1s目標内）、4Bで **P50 1078–1233ms / P95 1123–1396ms**（>1s）。
- **ただしE/F/Gのstrict_success=0/8**（キャンセル時点で0〜1発言しか確定せず、2発言以上・完結性を満たさない）。method_okは「キャンセル処理と優先応答の成功」であり会話全体の成功ではない。screen_groundedも25–50%と低い。**速度だけを達成扱いにしない**。
- **有望**: Qwen3-1.7Bの **A_serial**（1発言ずつ直列、calls=2）は first P50 687ms / full P95 1762ms / strict 8/8 と速度・完結性を満たしたが、2回呼び出しでトークン21.2と短く、**repetition 50%**・screen 50%と品質に難。**D_stream**も first 634ms / full P95 2299ms / strict 5/8 / repeat 0 / screen 62.5%で次点。4Bではfull P95が3.4–3.7sで未達。
- **H/I/J（arXiv:2606.13322型のLatest/Oldest/Random）**: 単一GPUでは候補A/B生成が直列化されるため、Latestは新しい候補B待ちで **silence平均 2.36s（1.7B）/4.69s（4B）**、Oldestは全件stale selection（画面不一致）でmethod_ok 0、Randomもstale。リモート実装（vLLM/SGLang等の真の並列・バッチ生成）なしでは論文の恩恵が出ないことを実測で確認。silence/遅延の負の結果として保存。

## 4. 制約付きデコーディング実パッケージ（Colab L4、Qwen3-4B、最小schema、caps48/64 × single/duo × lat_001/002 = 8 req/backend）
- **実パッケージ導入成功**: `xgrammar`（pip install rc=0、import成功）、`llguidance` 1.11.0（pip install rc=0）。Colab上で実動作。
| backend | parse failure | strict success | tokens mean | first P50 | full P50 / P95（全件） | warm(excl初回) mask P50/req | warm full P50 / P95 |
|---|---:|---:|---:|---:|---:|---:|---:|
| unconstrained | **3/8 (37.5%)** | 1/8 | 45.25 | 1218.7ms | 3417ms / 3570ms | 0ms | 3417ms / 3491ms |
| xgrammar | **0/8 (0%)** | 2/8 | 46.12 | 1224.3ms | 3481ms / 6069ms | **18.0ms** | 3481ms / 3536ms |
| llguidance | **0/8 (0%)** | 2/8 | 46.12 | 1231.0ms | 3495ms / 5296ms | **34.6ms** | 3495ms / 3570ms |
- **parse failure 0%を両パッケージで実証**（unconstrained 37.5%）。トークン数は同等（+0.9 tok）。mask overheadは定常状態でxgrammar 18ms/req < llguidance 34.6ms/req（1リクエストあたり約44–47トークンなので0.4–0.8ms/token程度）だが、初回リクエストに文法precomputeが乗り xgrammar **4067.6ms** / llguidance **2891.8ms** のコールドスパイク（full P95を押し上げた）。次回はウォームアップ後に計測すべき。
- strict successは25%に留まり、失敗理由は本文末尾が句点なし（`last_incomplete`）等の意味的完結性ヒューリスティック。**構文100%と会話品質は別問題**であり、プロンプトで句点終了・2発言行を強制する改善が必要。自作SchemaFsm参照値（A4-G10-REPAIR-001: strict schema 24/24、natural completion 7/24、CPU 0.5B、別schema）は同条件比較ではない。

## 5. EAGLE-3 / Suffix Speculation（L4 probe）
- `speculative_probe`: **status=PROBE_ONLY**（NVIDIA L4）。`vllm`/`sglang` は未導入（インストールは行わず）。HF APIライブ確認で利用可候補は `thoughtworks/Qwen3-8B-Eagle3`（apache-2.0）と `RedHatAI/Qwen3-8B-speculator.eagle3`（apache-2.0）。`AngelSlim` 4B/8Bはlicense Noneのため除外。実際のEAGLE-3/SuffixベンチマークはvLLM/SGLang導入・ライセンス確認後にL4/A100で実施予定（T4では実行しない）。

## 6. 補助OSS Judge（Qwen2.5-3B-Instruct 4bit、50 samples）
- parse rate **68.0%**（16/50 parse error）、4Bの全項目平均が **1.000**、1.7Bが約1.56と退化。プロンプト/スコア解釈が機能していないと判断し、**品質評価として無効（採用しない）**。judge_results.jsonlはworkerのダウンロード対象漏れで未回収。次回はJudgeプロンプトの出力形式修正・別モデル（より大規模/別系列）・生出力の目視監査を行う。人間評価は未実施（0名）。ヒューリスティック品質も参考値に留める。

## 7. 結論と次の実験（優先順）
- **G18は未達成（achieved=false）**。L4実測で、現在のHF transformers手動ストリーミング + 4bit では全体2–3秒・高品質を満たさない。E2割込みack ≤100msと制約付きデコーディングparse failure 0%は確認できたが、会話完結性・品質・full完了が未達。
- 次:
  1. **高速化**: vLLM/SGLang（L4/A100優先）でQwen3-1.7B/4B/0.6Bのnon-thinking、prefix cache、AWQ/GPTQ/FP8等を比較。特にQwen3-1.7BはD_streamでfull P95 2299ms、A_serialで1762msと目標圏内なので、decode高速化とformat指示修正で strict successを上げる。EAGLE-3（ライセンス許可済みQwen3-8B head）またはSuffixDecodingをL4/A100で実測。
  2. **形式/長さ**: customが最良。本文を「句点（。！？）で終える」「2〜4行、各20字以内」に明示し、cap 64/96/128でhit_cap/truncationを減らす。JSON/NDJSONはQwen3-1.7Bでは実用外なので、customまたは制約付きcustom（EBNF）を検討。
  3. **制約付き**: xgrammar/llguidanceをウォームアップ後計測、schemaのtに句点必須パターンや短い最大長を検証。xgrammarは定常mask18ms/reqでllguidanceより優位。
  4. **E2**: E/F/Gは割込みack≤100msだが品質/完結性不足のため、割込み後に2発言以上を返す優先応答の設計が必要。H/I/Jは真の並列推論（vLLM/SGLang）で再検証。単一GPU直列では負の結果。
  5. **品質**: Judge修正、人間盲検シートへ今回の高速候補出力を投入、screen fit/repetitionの改善。高速＋高品質が確認できるまで大規模静的生成/学習には進まない。
- 次のowner: GPU worker updated（probe切り詰め・judge_results/ speculative_probeダウンロード修正）。scout/workerは再び待機中。

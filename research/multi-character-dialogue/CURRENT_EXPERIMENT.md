# CURRENT_EXPERIMENT — 2026-12-23 05:20 JST

## 直近の実測結果: A4-LAT-001（所有L4 GPU, run `lat_20261223_040930`）
- **結果: 目標未達（negative result, achieved=false, G18はRESEARCHING維持）**
- 環境: NVIDIA L4, torch 2.14.1+cu130, transformers 5.24.1, bitsandbytes 0.51.0, 4bit NF4 bfloat16, Qwen3-4B / Qwen3-1.7B 手動トークンストリーミング。
- 全9コマンド完了（remote DONE 04:42:09 JST、driver合計1907.4s）、workerのprobe切り詰めバグで完了検知が遅れ05:12にハードタイムアウト停止（active 0、sessionsなし）。待機浪費約30分・約1.37 CUを計上、バグ修正済み。
- 予算: L4消費 **2.83 CU**、所有分累積 **17.02/80 CU**、同時利用込み保守的累積 **23.76/80 CU**（残56.24）、Colab残高 **247.31 CU**、rate 0.00/hr、active 0。本runトークン **388,591**、累積measured **4,488,138/1B**。有料API 0/$0、追加CU購入なし、Irodori TTSなし、mainマージなし。
- 詳細: `A4_LATENCY_GPU_REPORT.md`、成果物 `stage_a4/data/a4_latency_lat_20261223_040930/`、`A4_LATENCY_REPORT.md`。

### 速度・品質サマリ
| 項目 | Qwen3-4B | Qwen3-1.7B |
|---|---|---|
| strict success | 59/150 (39.3%) | 19/150 (12.7%; customのみ19/50) |
| parse valid | 94/150 (62.7%) | 33/150 (22.0%) |
| first meaningful P50 / P95 | 1185 / 2471 ms | 1094 / 2245 ms |
| full generation P50 / P95 | 3178 / 3916 ms | 2142 / 3494 ms |
| ≤3s率 | 35.3% | 82.0% |
| decode tok/s P50 | 14.5 | 18.8 |
| 主な失敗 | strict_parse_invalid 56, hit_cap45, incomplete31, <2発言29, single非A9 | strict_parse_invalid117（JSON/NDJSON破損・code fence）, hit_cap46, incomplete49 |
- customが最良形式。1.7Bのjson_min/ndjsonは0/50成功（parse 1/50ずつ）で実用外。cap24/48はhit_cap多発（強制閉鎖せず失敗扱い）。
- Prefix KV cache: prefill -17.4ms(4B)/+8.0ms(1.7B)、full中央値差 +32/+81msでend-to-end効果なし（decode支配、prompt短い）。
- E2 A–J:
  - E/F/G割込みack: **P50 1.7–34.9ms、最大63.7ms（全件≤100ms達成）**。割込み後優先応答: 1.7B P50 600–650ms/P95 601–885ms、4B P50 1078–1233ms/P95 1123–1396ms。ただしstrict_success 0/8（キャンセルで0–1発言）、screen fit 25–50%で会話品質は未達。
  - 1.7B **A_serial** strict 8/8, first P50 687ms, full P95 **1762ms**（ただしcalls=2、repeat 50%、screen 50%）。1.7B **D_stream** strict 5/8, first 634ms, full P95 **2299ms**, repeat 0%, screen 62.5%。4Bはfull P95 3.4–3.7sで未達。
  - H/I/J（arXiv:2606.13322型 Latest/Oldest/Random）: 単一GPU直列ではLatest silence 2.36s(1.7B)/4.69s(4B)、Oldest stale 100%でmethod_ok 0。真の並列はvLLM/SGLangで再検証。
- 制約付きデコーディング実パッケージ: **xgrammar / llguidance 1.11.0 がColab L4で導入・動作成功**。parse failure **0/8 vs unconstrained 3/8**、tokens 46.1 vs 45.25。strict success 2/8（本文末尾句点なし等）。warm mask P50 **18.0ms/req (xgrammar) / 34.6ms (llguidance)**、初回cold spike 4068ms/2892ms。次回はウォームアップ後計測と句点強制prompt。
- 補助Judge（Qwen2.5-3B-Instruct, 50 samples）: parse 68%、スコア退化（4B全項目1.0）で**無効**。人間評価0。参考ヒューリスティックは4B screen65.3%/user_reply65.6%/repetition0%、1.7B screen60.7%/user_reply27.8%/repetition11.3%。
- speculative probe（L4）: status=PROBE_ONLY、vllm/sglang未導入。EAGLE-3候補は `thoughtworks/Qwen3-8B-Eagle3`・`RedHatAI/Qwen3-8B-speculator.eagle3`（apache-2.0）、`AngelSlim`はlicense None除外。SuffixDecodingはarXiv:2411.04975/ArcticInference/vLLM Apache-2.0。実測はL4/A100でvLLM/SGLang導入後。

## 次の実験（優先）
1. vLLM/SGLang導入（L4/A100）で Qwen3-1.7B/4B/0.6B non-thinking、AWQ/GPTQ/FP8、prefix、EAGLE-3（許諾headのみ）/SuffixDecodingを比較。decodeボトルネック解消を最優先。
2. custom形式のprompt修正（句点終了・2〜4短句・cap64/96）でstrict success改善。1.7BはJSON/NDJSONを使わない。
3. xgrammar/llguidanceをwarmup後に計測、句点/短文化grammar。E/F/Gは割込み後に2発言以上返す優先応答へ再設計。H/I/Jは真の並列で検証。
4. Judge修正（有効JSON/別モデル）と人間盲検評価。高速＋品質確認まで大規模生成・選好学習・蒸留には進まない。

## 既存・候補
- 旧run `45f1ac9e5be23fdff60b12888d0d2f30` はcancel済み、v5 run `79ddad7923f7ceda76e87f89b30306d2` はGPU結果統合のためcancelし、結果を本台帳へ反映済み。
- 追加候補: `A4_E2_ADDITIONAL_CANDIDATES.md`（xgrammar/llguidance、E2 H/I/J、L4/A100限定EAGLE-3/Suffix）。除外: Proact-VL(404)、LiveCC(license None)、AngelSlim draft heads(license None)。
- 実装/統合: commit `f2f79b1b` までpush、C1–C5 correctness修正統合済み（テスト60件PASS）。worker修正（DONE.json切り詰め・judge_results/speculative_probeダウンロード）を本コミットに含める。
- 統合候補IC-001: `research/psd-emotional-expression-integration` `ac9f888`、main未マージ・承認待ち。

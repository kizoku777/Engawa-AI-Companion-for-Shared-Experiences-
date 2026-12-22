# G18 CPU-Only Fallback Retry: Token-Budget & Latency Feasibility Audit

Date: 2026-12-22 (JST)
Goal: **G18** (whole conversation generation 2-3s target)
Experiment ID: `A4-G18-CPU-FEASIBILITY-001`
Status: **CPU-only feasibility evidence, NOT G18 achievement** (`achievedClaim=false`, `research_evidence=false`, `gpuUsed=false`, paid API $0).

## 1. Primary failure record and alternative method

### Primary failure reason
The primary research agent's turn was stopped because it was **not done after 15m** (orchestration timeout). Its branch `t3/g18-latency-microscreen` left commit `b75f3700ca0c066d306bb47e3a7f28947b6a33ee` with a staged G18 preregistration/runner and a local CPU smoke attempt using cached `Qwen2.5-0.5B-Instruct`:
- load `11.69s`, wall `47.70s`
- prefill `11,845.45ms` and `13,191.12ms`
- both smoke requests hit `timeout>8.0s` with `tokens_out=0`
- verdict `SMOKE_FAILED`, `research_evidence=false`

### Alternative method used by this retry
A smaller **CPU-only deterministic token-budget and latency-feasibility audit**:
- read-only A4-E1 T4 measured teacher records (`stage_a4/data/e1_teacher.jsonl`: 72 records, 23,364 output tokens, official 1692.1s -> **13.81 tok/s** baseline),
- local-only Qwen3-8B and Qwen2.5-0.5B-Instruct **tokenizers** (no model weights loaded, no inference, no network),
- existing `a4_latency_core.py` scenarios, prompt/format builders and display scheduler.

No GPU, Colab call, model download, model inference, or paid API was used. The pre-registered thresholds are frozen in `stage_a4/results/g18_cpu_feasibility_prereg.json` (`sha256` recorded in results).

## 2. Files

- `stage_a4/scripts/a4_g18_cpu_feasibility.py` — deterministic audit script
- `stage_a4/scripts/test_g18_cpu_feasibility.py` — 7 CPU tests
- `stage_a4/results/g18_cpu_feasibility_prereg.json` — pre-registration (written before run)
- `stage_a4/results/g18_cpu_feasibility_results.json` — full results, predictions, metrics
- `stage_a4/G18_CPU_RETRY_REPORT.md` — this report

Canonical ledgers were not modified by this feature branch; workflow owns ledger updates.

## 3. Results

### 3.1 Provenance and baseline (P1, P4, P5 PASS)
- `e1_teacher.jsonl` SHA-256 `54aef6f950d937fb63eeaddd433fc014541ebc0b1c2fb6dbd68549722b0717f7`
- `e1_teacher.summary.json` SHA-256 `48601dd0c8d19a239cb45df8377e1b2a129138bddd5c04a814f3d0df9b834715`
- 72 records, 76,119 input tokens, 23,364 output tokens; official total seconds `1692.1` -> `13.8077 tok/s` (sum of per-record seconds is `1445.852s` -> `16.1593 tok/s`; both reported, official baseline retained).
- At 13.81 tok/s, decode-only capacity is **41 output tokens in 3.0s** and **13 tokens in 1.0s**.
- All 72 A4-E1 teacher outputs are **136-460 tokens** (P50 `335.5`, P95 `460`); **0/72** fit the 41-token 3s budget.
- Projected decode-only full-generation time at baseline: P50 `24,298.05ms`, P95 `33,314.76ms`, min `9,849.58ms`; **0% <=3000ms** and **0% <=2000ms**.
- Caps at baseline (decode-only floor, all truncate 100% of actual E1 outputs because min is 136 tokens):
  - cap 24: `1,738.16ms` (but forced truncation failure)
  - cap 48: `3,476.32ms`
  - cap 64: `4,635.10ms`
  - cap 96: `6,952.65ms`
  - cap 128: `9,270.19ms`

### 3.2 Token matrix (2 tokenizers x 12 scenarios x 2 modes x 3 formats x n=2/3/4 x 3 profiles = 1,296 rows)
Aggregated across all scenarios/modes/profiles/n per tokenizer:
| format | mean output tokens | P50 | P95 | mean prompt tokens (Qwen3-8B / Qwen2.5-0.5B) |
|---|---:|---:|---:|---:|
| custom | 40.111 | 35 | 76 | 606.5 / 602.5 |
| ndjson | 56.556 | 52 | 97 | 594.5 / 590.5 |
| json_min | 57.556 | 53 | 97 | 493.5 / 489.5 |

- `custom` has the smallest output token count.
- **Pre-registered P3 FAILED honestly**: `custom < ndjson < json_min` held for n=2/3 (12/18 groups), but at **n=4 all 6 groups have `ndjson == json_min`** (e.g., 56, 70, 97 tokens). This failure is retained in `predictions.P3_format_order.passed=false`; no threshold was changed post-hoc.
- `json_min` has roughly 100 fewer **prompt** tokens than ndjson/custom, so its total prompt+output cost can be lower despite its output wrapper.

### 3.3 Required throughput (P6 PASS, reported not a success claim)
Decode-only required throughput for synthetic concise outputs:
- Full generation P95 <= 3s: **min 5.67, P50 17.0, max 32.33 tok/s** across 54 configs (`0.41x`, `1.23x`, `2.34x` vs 13.81 baseline).
- First utterance P50 <= 1s: **min 8.0, P50 19.0, max 29.0 tok/s**.
- For actual A4-E1 outputs (136-460 tokens), meeting 3s needs **45.3-153.3 tok/s** decode-only (`3.28x-11.1x` baseline), before prefill/client/parse/display overhead.
- Cap fit analysis shows cap 24 fits only 11.1% of synthetic custom outputs and 0% of json_min/ndjson outputs; cap 48 fits 77.8% custom, 33.3% json_min/ndjson. Truncation counts as failure.

### 3.4 Display pacing (P7 PASS, scheduler-only simulation)
Medium-length custom duo utterances, cumulative event-close tokens `[13, 25, 35, 47]`:
- at **13.81 tok/s**: actual gaps `724-869ms`, `gap_within_150_600_rate = 0.0` for n=2..4.
- at **30 tok/s**: gaps `400-530ms`, rate `1.0`.
- at **100 tok/s**: scheduler paces gaps to target `304-530ms`, rate `1.0`.

Thus the 150-600ms pacing band is achievable only when events arrive fast enough; at the measured T4 baseline the decoder, not the display scheduler, causes >600ms gaps.

## 4. Verification

```bash
python research/multi-character-dialogue/stage_a4/scripts/a4_g18_cpu_feasibility.py
python research/multi-character-dialogue/stage_a4/scripts/test_g18_cpu_feasibility.py
python research/multi-character-dialogue/stage_a4/scripts/test_a4_latency.py
```

- `test_g18_cpu_feasibility.py`: **7/7 PASS** (includes deterministic rebuild hash check).
- `test_a4_latency.py`: **16/16 PASS**.
- Predictions: P1/P2/P4/P5/P6/P7 PASS; **P3 FAIL retained**; `achievedClaim=false`.

## 5. Evidence boundary and next step

This is **not real GPU latency or quality evidence**. G18 achievement criteria still require an owned-GPU OSS run measuring first meaningful P50 <=1s, full generation P95 <=3s, interrupt <=100ms, pacing, failures and quality/human review. G18 remains **RESEARCHING**.

Next step: when an owned GPU slot is available, run the staged `A4-LAT-GPU-SCREEN-001` micro-screen starting with caps 24/48 and lightweight Qwen3-1.7B/Qwen2.5-1.5B 4bit streaming + prefix KV cache, and compare measured decode tok/s to the required-throughput table above before any 150-request sweep or bulk generation.

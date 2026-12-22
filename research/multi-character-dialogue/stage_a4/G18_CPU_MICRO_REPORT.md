# G18 CPU-Only Micro-Pilot Retry Report

- **Goal:** G18 (whole conversation generation 2-3s target)
- **Experiment ID:** `A4-G18-CPU-MICRO-001`
- **Date:** 2026-12-23 (JST)
- **Status:** CPU-only pipeline validation after primary agent timeout; **NOT G18 achievement**
- **Claim boundary:** `achievedClaim=false`, `research_evidence=false`, `gpuUsed=false`, paid API `$0`
- **Agent model:** `opencode-go/deepseek-v4.1-flash`
- **Experiment model:** `Qwen/Qwen2.5-0.5B-Instruct` (local cache, snapshot `7ae557604adf67be50417f59c2c2f167def9a775`), CPU float32, greedy (`temperature=0.0`, `top_p=1.0`), non-thinking, no 4-bit, no prefix KV cache, offline (`HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`). No GPU, no model download, no paid API.

## 1. Primary failure recorded

The primary research agent's turn was stopped because it was **not done after 15m** (orchestration timeout). Its branch `t3/g18-latency-microscreen` at commit `b75f3700ca0c066d306bb47e3a7f28947b6a33ee` left a CPU smoke attempt in `stage_a4/data/g18_cpu_pipeline_validation_20261222/attempt_0_7ae557604adf67be50417f59c2c2f167def9a775`:

- Model: `Qwen/Qwen2.5-0.5B-Instruct`, CPU float32, load `11.69s`, wall `47.70s`
- 2 smoke requests, both `timeout_s=8.0`, `tokens_out=0`, `raw=""`
- Measured prefill: `11,845.45ms` and `13,191.12ms`
- Verdict: `SMOKE_FAILED`, `research_evidence=false`

**Diagnosis:** the 8s per-request timeout expired during CPU prefill (11.8-13.2s measured) before the first token could be emitted. The runner then aborted before the planned 32-row screen.

## 2. Alternative method (smaller CPU-only scope)

Pre-registered 8-row bounded CPU micro-pilot (`stage_a4/results/g18_cpu_micro_prereg.json`, SHA-256 `61294afc57d688770a5bd89b63982481e0ba681bdb3f0a3b5e977f1053ca5f9c`):

- 2 frozen scenarios from `a4_latency_core.SCENARIOS`: `lat_001` (duo, no user question) and `lat_002` (single, user question present)
- 3 strict formats: `custom`, `ndjson`, `json_min` at cap `48` for both scenarios (6 rows)
- 1 `custom` cap `24` row per scenario (2 rows, truncation/failure accounting)
- Realistic `timeout_s=120` and `wall_budget_s=420`
- Existing token-by-token `HFStreamEngine` streaming path, strict parsers, local metadata inference, 150-600ms display scheduler and quality heuristics from `a4_latency_core.py`
- No fake JSON closure; truncated or invalid payloads remain failures

The script explicitly refuses to claim research evidence or G18 achievement and records `gpuUsed=false`.

## 3. Results (`stage_a4/results/g18_cpu_micro_results.json`)

Run completed all **8/8** frozen rows within the wall budget:

- Load: `50.88s`; wall: `416.27s`; unhandled errors: `0`; timeouts: `0`
- Total output tokens: `269` (mean `33.62` per row)
- Prefill: P50 `13,560.49ms`, P95 `20,382.22ms`, range `8,192.02-21,624.59ms`
- Decode compute P50: `28,048.11ms`; decode throughput range `0.57-1.62 tok/s` (P50 `1.16 tok/s`)
- Strict success: **1/8 (12.5%)**; failures: **7/8 (87.5%)**
- Hit cap / truncated: **5/8**; EOS hit: `3/8`; early stop: `0/8`
- Meaningful >=2 utterances: `1/8`; first meaningful utterance present: `1/8` at `52,746.55ms`
- Full generation: P50 `41,112.05ms`, P95 `71,251.70ms`
- G18 speed checks on CPU: first meaningful P50 <= 1s **FAIL**; full generation P95 <= 3s **FAIL**; 0/8 rows met either threshold

| Row | Scenario / mode | Format | Cap | Tokens | Prefill ms | Decode ms | tok/s | First meaningful ms | Full gen ms | Strict success | Hit cap | Main failure/notes |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| r01 | lat_001 duo | custom | 48 | 35 | 15,305.57 | 20,959.21 | 1.62 | - | 37,821.16 | false | false | Wrong format (used `A: ... / B: ...`), EOS but strict parse invalid |
| r02 | lat_001 duo | ndjson | 48 | 48 | 8,192.02 | 35,137.01 | 1.34 | - | 43,654.22 | false | true | Truncated invalid JSON tail |
| r03 | lat_001 duo | json_min | 48 | 48 | 21,624.59 | 53,065.66 | 0.89 | - | 75,119.70 | false | true | Truncated invalid JSON, explanation text |
| r04 | lat_002 single | custom | 48 | 48 | 10,336.06 | 40,340.93 | 1.17 | - | 50,971.37 | false | true | Prompt instruction leaked as output |
| r05 | lat_002 single | ndjson | 48 | 14 | 10,195.09 | 13,476.47 | 0.96 | - | 23,965.70 | false | false | Valid one-event echo only (`{"s":"A","t":"今って何位？"}`), fails >=2 meaningful |
| r06 | lat_002 single | json_min | 48 | 28 | 16,179.84 | 47,561.70 | 0.57 | 52,746.55 | 64,068.26 | true | false | Only strict success; both A/B repeat user question (repetition flag true) |
| r07 | lat_001 duo | custom | 24 | 24 | 18,074.96 | 20,116.97 | 1.14 | - | 38,569.88 | false | true | Truncated |
| r08 | lat_002 single | custom | 24 | 24 | 11,815.42 | 18,351.07 | 1.25 | - | 30,778.84 | false | true | Truncated, prompt instruction leaked |

By-format summary:

| Format | n | Strict success | Failures | Hit cap | Mean tokens | Prefill P50 ms | Decode P50 tok/s | Full gen P50 ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| custom | 4 | 0 | 4 | 3 | 32.75 | 13,560.49 | 1.21 | 38,195.52 |
| ndjson | 2 | 0 | 2 | 1 | 31.00 | 9,193.56 | 1.15 | 33,809.96 |
| json_min | 2 | 1 | 1 | 1 | 38.00 | 18,902.22 | 0.73 | 69,593.98 |

**Quality note:** the single strict success (`r06`) is a repeated echo of the user's question (`repetition_pair_overlap=1.0`), so heuristic naturalness/quality success is effectively **0/8**. This is a heuristic observation only; no independent/human judge was run.

## 4. Pre-registered predictions

| ID | Prediction | Outcome |
|---|---|---|
| P1 | With timeout 120s, all 8 rows emit >0 tokens and no timeouts | **PASS** (8/8 tokens >0, 0 timeouts) |
| P2a | 0 rows meet G18 first meaningful <=1000ms on CPU | **PASS** (0/8) |
| P2b | 0 rows meet G18 full generation <=3000ms on CPU | **PASS** (0/8) |
| P3 | Every non-error row has prefill >8000ms, explaining primary 8s timeout | **PASS** (min `8,192.02ms`, max `21,624.59ms`) |
| P4 | No fake JSON closure: truncated/invalid rows remain strict_success=false | **PASS** (5 capped/truncated rows, 0 fake-closure violations) |

## 5. Verification

```bash
python research/multi-character-dialogue/stage_a4/scripts/a4_g18_cpu_micro.py --validate-only
python -m unittest discover -s research/multi-character-dialogue/stage_a4/scripts -p "test_g18_cpu_micro.py" -v
python -m unittest discover -s research/multi-character-dialogue/stage_a4/scripts -p "test_a4_latency.py" -v
python research/multi-character-dialogue/stage_a4/scripts/a4_g18_cpu_micro.py
```

- `test_g18_cpu_micro.py`: **5/5 PASS** (prereg contract, model hash/size validation, fake-engine execution, prediction failure detection, CPU claim boundary)
- `test_a4_latency.py`: **16/16 PASS**
- Pre-registration SHA-256 recomputed: `61294afc57d688770a5bd89b63982481e0ba681bdb3f0a3b5e977f1053ca5f9c`

## 6. Evidence boundary and next step

This run is **real OSS-model CPU execution** but only pipeline/feasibility validation. CPU float32 `Qwen2.5-0.5B-Instruct` is not the target GPU model/device: prefill alone is 8-22s and decode is 0.57-1.62 tok/s, so it cannot establish the G18 2-3s or <=1s targets. G18 remains **RESEARCHING** with `achievedClaim=false`.

The primary timeout is resolved as a **budget/timeout configuration issue** (8s timeout shorter than CPU prefill), not evidence that the parser or engine fails. When an owned GPU slot is available, run the pre-registered GPU micro-screen with realistic timeouts, lightweight 4-bit Qwen3-1.7B/Qwen2.5-1.5B streaming, prefix KV cache and quality evaluation. Do not treat this CPU run as GPU latency or quality evidence.

# G18 CPU-Only Contract/Stress Audit (retry-2)

- **Goal:** G18 (whole conversation generation 2-3s target)
- **Experiment ID:** `A4-G18-CPU-CONTRACT-002`
- **Date:** 2026-12-23 (JST)
- **Status:** CPU-only deterministic contract audit after primary research-agent timeout; **NOT G18 achievement**
- **Claim boundary:** `achievedClaim=false`, `research_evidence=false`, `gpuUsed=false`, `gpuSession=none`, paid API `$0`
- **Agent/runner model:** `opencode-go/deepseek-v4.1-flash`
- **Experiment model:** none — no LLM weights loaded, no inference, no model download. Synthetic payloads only. The future owned-GPU primary target remains `Qwen/Qwen3-1.7B` from the frozen v2 prereg on its separate branch.

## 1. Primary failure recorded

The primary research agent's turn was stopped because it was **not done after 15m** (orchestration timeout). Prior G18 working branches already record that the frozen owned-GPU screen `A4-LAT-GPU-SCREEN-001` has not run and that the primary CPU smoke with locally cached `Qwen2.5-0.5B-Instruct` failed because the pre-registered 8s timeout expired during CPU prefill (measured 11.8-13.2s prefill; 0 output tokens; verdict `SMOKE_FAILED`). Earlier retry artifacts (`G18_CPU_RETRY_REPORT.md` feasibility audit and `G18_CPU_MICRO_REPORT.md` 8-row CPU micro-pilot) remain on their own branches and were not modified or duplicated here.

## 2. Alternative method (smaller CPU-only scope)

Instead of loading an LLM again or waiting on a GPU slot, this retry-2 runs a **bounded deterministic CPU-only contract and stress audit** of canonical `stage_a4/scripts/a4_latency_core.py` on the current research branch:

- strict streaming parsers for `json_min`, `ndjson`, `custom` across 12 frozen scenarios x 2 modes x 3 formats (72 configs), fed in 7-character chunks;
- failure accounting for truncated-at-cap, forced-closure with an incomplete last text, filler-only responses, and single-mode disallowed speaker B (C1/C4 behaviour);
- quality/failure heuristics for user-question echo rejection (C2) and duplicate-pair repetition flagging;
- local metadata inference (`local_rules_v1_no_llm`) and display scheduler invariants across 4 deterministic arrival profiles (`fast`, `moderate`, `slow_cpu`, `irregular`) for 288 scheduler rows.

No GPU, Colab call, network model fetch, weight load, inference, or paid API was used. Pre-registration was written before the audit and its SHA-256 is recorded in the results.

## 3. Files

- `stage_a4/scripts/a4_g18_cpu_contract.py` — deterministic audit script
- `stage_a4/scripts/test_g18_cpu_contract.py` — 5 CPU tests
- `stage_a4/results/g18_cpu_contract_prereg.json` — pre-registration (SHA-256 `d1e397f6ffc7a11a95f1b342cd30e76f2bcec77eeb857a3caed8ea09434ae088`)
- `stage_a4/results/g18_cpu_contract_results.json` — full results and per-row scheduler traces
- `stage_a4/G18_CPU_CONTRACT_REPORT.md` — this report

Canonical ledgers (`GOAL_REGISTRY.json`, `CURRENT_EXPERIMENT.md`, `EXPERIMENT_LEDGER.json`, GPU/token ledgers) were not modified by this branch.

## 4. Results (`stage_a4/results/g18_cpu_contract_results.json`)

Runtime: **70.5 ms** (deterministic CPU; repeated runs give identical records/profile summaries).

| Check | Result |
|---|---|
| Valid synthetic payloads strictly parse and succeed | **72/72** |
| Truncated-at-cap payloads rejected (no repair/forced closure) | **72/72** |
| Forced-closure payload with incomplete last utterance rejected | **72/72** |
| Filler-only payloads rejected | **72/72** |
| Single-mode speaker-B violation rejected (`disallowed_speakers` contains B) | **36/36** |
| User-question echo flagged `user_question_echo=true` and `user_reply_heuristic=false` | **30/30** |
| Duplicate pair flagged `repetition_flag=true` | **72/72** |
| Display scheduler invariants (`gap >= target_gap >= 150`, display >= arrival, local metadata source) | **288/288** |

Display scheduler by arrival profile (72 configs each):

| Profile | Arrivals (ms) | Gap-within-150-600 rate | First display max ms | Last display max ms |
|---|---|---:|---:|---:|
| `fast` | 100, 250, 450 | **1.0** | 100.0 | 1110.0 |
| `moderate` | 500, 1100, 1700 | **1.0** | 500.0 | 1700.0 |
| `slow_cpu` | 13560, 15000, 17000 | **0.0** | 13560.0 | 17000.0 |
| `irregular` | 0, 120, 2000 | **0.5** | 0.0 | 2000.0 |

Interpretation: the scheduler never emits a gap shorter than the 150-600ms target band and paces fast/moderate arrivals inside 150-600ms, while slow CPU-like arrivals (13.56-17s, matching the prior measured CPU prefill/decode scale) necessarily produce >600ms gaps and a `gap_within_150_600_rate` of 0.0. This confirms the G18 pacing failure is caused by decoder arrival cadence, not by scheduler policy, and that the canonical strict parsers fail closed on malformed/truncated/forced/filler/speaker-violation payloads.

## 5. Pre-registered predictions

All 5 predictions passed as frozen:

| ID | Prediction | Outcome |
|---|---|---|
| P1 | 72/72 valid synthetic payloads parse `strict_success=true` | **PASS** |
| P2 | 72/72 truncated, 72/72 forced-closure, 72/72 filler-only rejected | **PASS** |
| P3 | 36/36 single-mode speaker-B violations rejected | **PASS** |
| P4 | 30/30 echoes flagged not-reply; 72/72 duplicate pairs flagged repetition | **PASS** |
| P5 | 288/288 scheduler invariants; fast gap rate 1.0; slow_cpu gap rate 0.0 | **PASS** |

## 6. Verification

```bash
python research/multi-character-dialogue/stage_a4/scripts/a4_g18_cpu_contract.py --write-prereg
python research/multi-character-dialogue/stage_a4/scripts/a4_g18_cpu_contract.py
python -m unittest discover -s research/multi-character-dialogue/stage_a4/scripts -p "test_g18_cpu_contract.py" -v
python -m unittest discover -s research/multi-character-dialogue/stage_a4/scripts -p "test_*.py" -v
```

- `test_g18_cpu_contract.py`: **5/5 PASS**
- Full `stage_a4/scripts` suite: **65/65 PASS** (60 prior + 5 new; 0.727s)
- Pre-registration SHA-256 recomputed: `d1e397f6ffc7a11a95f1b342cd30e76f2bcec77eeb857a3caed8ea09434ae088`

## 7. Evidence boundary and next step

This audit only verifies deterministic CPU-side parser/failure/scheduler contracts using synthetic payloads. It contains **zero real OSS model latency or quality measurements**, no GPU run, no human/independent review, and cannot support G18 achieved. G18 remains **RESEARCHING / NOT ACHIEVED** (`achievedClaim=false`).

Next step: when an owned GPU slot and GPU-enabled cycle are available, run the frozen v2 screen `A4-LAT-GPU-SCREEN-001` (2 smoke + 32 gate requests, `Qwen/Qwen3-1.7B` NF4 non-thinking streaming) after verifying its pinned SHA-256, then only on PASS/NEAR_MISS proceed to Expand/E2 and blind human review. Until then, do not spend GPU on bulk static dialogue generation or record CPU/mock runs as G18 evidence.

# CONTRACT_REPORT — Stage A7.2 metric-contract repair (A7-CONTRACT-001)

- Goal: **G19** (DeepSeek-first real-time companion conversation research, Stage A7/A7.2).
- Scope: CPU-only recomputation of the frozen 920 latest-wins Stage A7 rows; **0 new generations, 0 GPU CU, 0 paid API calls/$0, 0 new tokens**.
- Status: **G19 remains RESEARCHING / achieved=false**. This repairs the measurement contract and ledgers on existing data only.

## 1. Contract adopted

- Primary per-attempt outcome enum: `strict_success`, `parse_failure`, `timeout`, `empty_output`, `contamination/meta_leak`, `hit_cap`, `other`.
- Detailed sub-outcomes retained for diagnostics (`timeout_empty`, `timeout_nonempty`, `schema_rejection`, `system_prompt_leak`, `tool_dsml_leak`, `meta_or_dev_prose`, `code_fence_wrapped_json`, `prefixed_or_wrapped_json`, `malformed_or_non_json`, `hit_cap_explicit`, `other`).
- `intended_silence` is counted **only** when a raw row explicitly declares `intended_silence`/`explicit_silence`/`silence_declared=true` AND outcome is `strict_success` AND line_count == 0. Zero parsed lines without declaration is never silence.
- Metrics are reported with **all-attempt** and **strict-conditional** denominators side by side.
- Removed misleading interpretations: `empty_silence_rate` (conflated failures with silence) and parsed-only `meta_leak_rate` (hid 82 raw leak/meta rows).

## 2. Frozen input reproduction

- Inputs: `stage_a7/data/deepseek_raw.jsonl`, `stage_a7/data/deepseek_extension.jsonl`, `stage_a7/data/scenarios_a7.jsonl`, `stage_a7/results/a7_metrics.json` (SHA-256 in `data_freeze_manifest.json`).
- Raw lines 961 → duplicates ignored (latest-wins) 41 → evaluated rows **920**; scenarios 100; measured existing tokens **1,653,888**.
- Reproduction against stored `a7_metrics.json`: **True** (rows, duplicates, scenarios, failure counts, tokens, `overall_by_method` match).

## 3. Attempt outcomes (n=920)

| primary outcome | rows | rate of all attempts |
|---|---:|---:|
| strict_success | 644 | 70.00% |
| parse_failure | 38 | 4.13% |
| timeout | 5 | 0.54% |
| empty_output | 151 | 16.41% |
| contamination/meta_leak | 82 | 8.91% |
| hit_cap | 0 | 0.00% |
| other | 0 | 0.00% |

- Strict success: **644/920 = 70.00%**; non-strict failures: **276**.
- Intended silence (explicit/validated): **0**; strict zero-line rows: **0**; zero-line non-strict failures: **276**.
- Raw-text contamination/meta-leak diagnostic: **82 rows = 8.91% of all attempts / 29.71% of non-strict attempts** ({'meta_or_dev_prose': 62, 'system_prompt_leak': 17, 'tool_dsml_leak': 3}). **Adjudication: deterministic heuristic, NON-HUMAN-ADJUDICATED.**
- `hit_cap`: 0 rows in Stage A7 because raw rows carry no explicit finish_reason/truncation indicator; explicit indicators are required by the contract.

## 4. All-attempt vs strict-conditional quality (n=920, strict n=644)

| metric | all attempts | strict-conditional |
|---|---:|---:|
| screen grounded | 63.04% | 90.06% |
| user reply (rows with user utterance) | 43.75% | 60.87% |
| duo both speakers | 69.35% | 100.00% |
| mean rule score /100 | 65.26 | 93.08 |

### By method (all-attempt / strict-conditional)

| method | n | strict n | strict rate | screen all→strict | rule all→strict |
|---|---:|---:|---:|---:|---:|
| A | 100 | 69 | 69.0% | 62.0% → 89.9% | 64.38 → 93.13 |
| B | 100 | 72 | 72.0% | 65.0% → 90.3% | 67.25 → 93.29 |
| C | 100 | 65 | 65.0% | 60.0% → 92.3% | 60.94 → 93.51 |
| D | 100 | 74 | 74.0% | 70.0% → 94.6% | 70.25 → 94.77 |
| E | 100 | 73 | 73.0% | 65.0% → 89.0% | 67.91 → 92.81 |
| F | 100 | 68 | 68.0% | 65.0% → 95.6% | 64.10 → 94.15 |
| G | 100 | 75 | 75.0% | 64.0% → 85.3% | 69.16 → 92.11 |
| H | 100 | 66 | 66.0% | 57.0% → 86.4% | 60.52 → 91.58 |
| I | 30 | 23 | 76.7% | 60.0% → 78.3% | 69.27 → 90.17 |
| J | 30 | 19 | 63.3% | 60.0% → 94.7% | 59.03 → 93.00 |
| K | 30 | 20 | 66.7% | 56.7% → 85.0% | 62.73 → 94.10 |
| L | 30 | 20 | 66.7% | 63.3% → 95.0% | 61.83 → 92.75 |

## 5. Limitations and G19 decision

- These are deterministic rule/heuristic metrics over OpenCode Go DeepSeek generations, **not human evaluation and not independent judge evaluation**.
- T3/OpenCode wall time (P50 14,356 ms / P95 24,147 ms) includes CLI/agent/session overhead and is **not** direct DeepSeek API latency; the 2–3s target remains UNVERIFIED.
- Direct paid DeepSeek API: **0 calls / $0**; human blind eval: **0 ratings**; independent judge: **0 ratings**; Android device E2E: **UNVERIFIED**.
- **G19 stays RESEARCHING / achieved=false.** The next gated steps are frozen in `DIRECT_API_PREREG.md` and `EVALUATION_PACKAGE_REPORT.md`.

## 6. Reproduction

```powershell
python -X utf8 research/multi-character-dialogue/stage_a7_2/scripts/contract_eval_a7_2.py
python -X utf8 -m unittest discover -s research/multi-character-dialogue/stage_a7_2/scripts -p "test_contract_a7_2.py" -v
```

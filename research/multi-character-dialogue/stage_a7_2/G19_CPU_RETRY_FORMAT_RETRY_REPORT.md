# G19 CPU-ONLY RETRY — Stage A7.2 format & retry audit

- Date: 2026-12-23 JST
- Goal: **G19** (Stage A7 DeepSeek-first real-time companion conversation research)
- Model / harness: **`opencode-go/deepseek-v4.1-flash`** (display: DeepSeek V4.1 Flash 1214)
- Mode: **bounded deterministic CPU-only post-hoc audit/replay**. New model generations: **0**. GPU: **0 CU / no GPU session**. Paid API: **0 calls / $0**. Network calls: **0**.
- Input scope: committed Stage A7.2 format experiment (`deepseek_formats.jsonl`, 48 rows) and retry experiment (`deepseek_retry_h.jsonl`, 16 rows), their scenarios/meta/analysis/targets, frozen prompt/evaluator scripts, Stage A7 raw H rows/scenarios, and canonical token ledger (read-only).
- G19 status: **RESEARCHING / not achieved (`achieved_claim=false`)**. This retry verifies and audits existing artifacts only; it adds no generation, human/independent validation, direct API measurement, Android device E2E, or product-speed proof.
- Canonical ledgers (`GOAL_REGISTRY.json`, `RESEARCH_STATE.json`, `EXPERIMENT_LEDGER.json`, token/GPU ledgers) were **not modified**; workflow owns ledger reconciliation. All original artifacts were read-only.

## 1. Primary failure reason and alternative method

- **Primary failure reason:** the primary research agent failed because **its turn was stopped after 15 minutes (15m), before it was done**. It produced no completed result.
- **Alternative method (this retry):** do not resume a broad primary run and do not launch new generation, GPU, or paid-API work. Run a bounded, deterministic **CPU-only audit/replay of the committed Stage A7.2 format and retry experiments**:
  1. pin SHA-256 hashes of 21 read-only input files;
  2. reconstruct all 48 format prompts and 16 retry prompts from committed scenarios/prompt code and compare stored prompt SHA-256/chars;
  3. re-parse every raw assistant output with the committed format parsers, compare stored strict/parse-error/lines, and re-aggregate every stored raw metric;
  4. verify format/retry metadata, token accounting, and canonical token-ledger entries against row sums;
  5. validate retry target selection against Stage A7 raw H failures and compare retry scenarios/prompt hashes with the original H run;
  6. reproduce the committed conservative-normalization metric and detect implementation defects;
  7. scan failed/recovered rows for deterministic conversation-only contamination and count tool-use events without calling tools.
- **Deferred work (not attempted):** new bounded DeepSeek generation shards, human blind evaluation by >=2 raters, independent Antigravity Neon judge, separately approved direct DeepSeek API TTFT/usage/cache/cost measurement, Android real-device E2E/PSD regression, and 2-3 s product-speed verification.

Failure reason and alternative method are also recorded in `results/g19_cpu_retry_format_retry_audit.json` under `retry_context`.

## 2. Verified provenance and accounting

All **15/15 mechanical checks** in the audit JSON pass (`all_mechanical_checks_passed=true`); these are consistency checks, not G19 achievement.

- **Input manifest:** 21 files hashed (`input_manifest_sha256` in audit JSON); all original files unchanged.
- **Format experiment (48 rows, 8 scenarios × 6 formats):**
  - Reparse matches stored strict/parse-error/parsed-lines/line-count **48/48**.
  - Reconstructed prompts match stored `prompt_chars` + `prompt_sha256` **48/48**; mode/genre match scenarios **48/48**.
  - Raw strict success **34/48 (70.83%)**; failures 14 = 7 empty + 7 non-empty.
  - Meta and stored raw aggregate fields match independent row sums exactly; tokens **104,609** accounted (input 87,564 + output 3,052 + reasoning 13,993; cache_read 185,216 tracked separately).
- **Retry experiment (16 rows/targets):**
  - Reparse matches stored fields **16/16**; `retry_analysis.json` is reproduced exactly from raw rows + targets.
  - All 16 targets are strict failures in the original Stage A7 raw method-H rows; original error, timeout, token, empty-output metadata match **16/16**.
  - Retry scenarios are identical to Stage A7 scenarios **16/16**; reconstructed prompts match stored hashes **16/16**, and retry prompt hashes equal the original Stage A7 H row prompt hashes **16/16** (same H prompt confirmed).
  - Meta matches row sums; tokens **31,849**; canonical token ledger entries for both experiments match exactly.
- Stage A7 raw H baseline loaded from `deepseek_raw.jsonl`: 841 raw lines → 800 unique rows; **100 unique H rows with 34 strict failures**.

## 3. Finding F1 (high): normalized format metrics are wrong for line formats

`analyze_formats_a72.py::none_destructive_normalize()` returns `None` when there is no wrapper to strip. For the four line formats it returns `None` on every already-clean raw output, and the summarizer treats `None` as `strict_normalized=false`. Thus stored `format_analysis.json` reports **0.0% normalized strict** and **negative normalization gains** for `ndjson`/`pipe`/`quote`/`stream_end`, dropping 23 raw-strict rows.

| format | raw strict | stored normalized | corrected normalized | stored gain | corrected gain | raw-strict rows wrongly dropped |
|---|---:|---:|---:|---:|---:|---:|
| json_full | 75.0% | 87.5% | **87.5%** | +0.125 | +0.125 | 0 |
| json_compact | 62.5% | 62.5% | **62.5%** | 0.000 | 0.000 | 0 |
| ndjson | 62.5% | **0.0%** | **62.5%** | −0.625 | **0.000** | 5 |
| pipe | 75.0% | **0.0%** | **75.0%** | −0.750 | **0.000** | 6 |
| quote | 75.0% | **0.0%** | **75.0%** | −0.750 | **0.000** | 6 |
| stream_end | 75.0% | **0.0%** | **75.0%** | −0.750 | **0.000** | 6 |

- Stored `normalized` successes total **12/48** due to this bug; intended identity behavior gives **35/48 (72.92%)**, only one row more than raw 34/48.
- The bug does **not** change raw strict ranking or the conclusion that all formats fail the 99.5% target (max estimated 2-try success 93.75%).
- It still makes the normalized table/claim wrong and could mislead format selection; the narrative ("line formats are already strict") contradicts the displayed 0.0% / negative gains.
- **Action:** treat `None` as “unchanged raw output” and regenerate `format_analysis.json`, `format_by_format.csv`, and the report table.

## 4. Finding F2 (high): conversation-only contamination in failures and the only recovered row

Deterministic marker scan (agent/tool/prompt/reasoning/DSML markers; diagnostic, not human adjudication):

- **Format:** all **7/7 non-empty failures** contain explicit agent/tool/prompt/reasoning meta markers; **0** raw-strict-success rows contain markers. The other 7 failures are empty.
- **Retry:** all **3/3 non-empty failures** contain meta markers; **0** strict-success rows contain markers. Two failed rows (`a7_c0072`, `a7_c0080`) contain fullwidth-bar `DSML` tool-call syntax in `assistant_text`.
- **Only normalization recovery is contaminated:** `a7_c0095 FMT_json_full` fails raw JSON parsing with a **2,433-char** output containing `# Your Model`, `DeepSeek V4.1 Flash 1214`, `system prompt`, `Let me re-read`, `Final:`, and reasoning about the prompt; it accounts for 787 output tokens and 24,343.22 ms wall time. Extraction of its final embedded JSON makes it a normalized parse success, but it is not a clean conversation-only response.
- Therefore strict/normalized parse success measures only syntactic extractability; G19 needs a separate cleanliness gate (and normalized 35/48 includes one contaminated recovered row).

## 5. Finding F3 (high): retry row records an actual `tool_use` event despite tools-disabled config

- Retry row **`a7_c0037` (H, duo, empty_output)** has `tool_calls=1`, `event_types=["step_start","tool_use","step_finish"]`, `returncode=0`, empty `assistant_text`, `wall_ms=25946.72`, tokens `{input:1559, output:0, reasoning:45, cache_read:2304, total_accounted:1604}`.
- `generate_a72.py` configures the worker agent with all tools disabled (`read/write/edit/bash/glob/grep/list/webfetch/websearch/task/question: false`) and `steps: 1`.
- The row proves at least a recorded `tool_use` event in a supposedly isolated conversation-only session. The stored record does not show which tool was invoked or any file/command effect; no effect is inferred. Format rows have **0** `tool_calls` and **0** `tool_use` events.
- **Action:** audit the OpenCode worker/event semantics for this session, exclude/flag any `tool_use` row from G19 purity analyses, and add an automatic zero-`tool_use` provenance gate.

## 6. Finding F4 (medium): retry evidence is bounded parse recovery, not representative reliability

- 16 retry targets are a valid subset of **34** Stage A7 H strict failures (**47.1%**); target selection rule/randomization is not documented.
- Verified retry result: **7/16 parse recoveries = 43.75%**, Wilson 95% CI **23.1%–66.8%**.
- Conversion by original error: `empty_output` **3/7**, `json_error:JSONDecodeError` **3/8**, `too_many_lines:5` **1/1**.
- Successes are syntactic only (no semantic/screen-grounding/human evaluation). Do not generalize 43.75% to all 34 H failures or cite it as 99.5% reliability evidence; retry spend 31,849 tokens is counted.

## 7. Findings summary

| ID | severity | finding |
|---|---|---|
| G19-CPU-FMT-RETRY-F1 | high | No-op normalization counted as failure; stored 0% / negative gains for 4 line formats; corrected 35/48 normalized |
| G19-CPU-FMT-RETRY-F2 | high | 7/7 non-empty format failures and 3/3 non-empty retry failures contain meta/tool/CoT contamination; sole recovered row is a meta/CoT dump |
| G19-CPU-FMT-RETRY-F3 | high | Retry row `a7_c0037` has `tool_use` event / `tool_calls=1` despite tools-disabled isolated config |
| G19-CPU-FMT-RETRY-F4 | medium | Retry is 16/34 selected failures, 7/16 parse-only recoveries, undocumented selection, parse-level only |

## 8. Limits and G19 status

- Meta markers are deterministic diagnostics, not human semantic adjudication; marker lists and all row hits are in the audit JSON.
- Japanese naturalness, dialogue quality, screen grounding and user-response quality are outside this parse/accounting audit.
- T3/OpenCode wall times include agent/server overhead and are not direct API latency or product speed.
- **G19 remains RESEARCHING, `achieved=false`:** human blind evaluation 0/60, independent Antigravity judge unavailable, direct DeepSeek API 0 calls/$0 (2-3s target UNVERIFIED), Android real-device E2E absent. No GPU was used and no canonical ledger was edited.

## 9. Artifacts and reproduce

- Audit script: `scripts/audit_a72_format_retry_g19.py`
- Audit JSON: `results/g19_cpu_retry_format_retry_audit.json`
- Tests: `tests/test_g19_format_retry_audit.py` (8 tests)
- Report: this file (`G19_CPU_RETRY_FORMAT_RETRY_REPORT.md`)
- Reproduce:
  - `python research/multi-character-dialogue/stage_a7_2/scripts/audit_a72_format_retry_g19.py`
  - `python -m unittest -v research/multi-character-dialogue/stage_a7_2/tests/test_g19_format_retry_audit.py`

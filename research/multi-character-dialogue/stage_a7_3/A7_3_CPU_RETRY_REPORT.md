# Stage A7.3 — G19 CPU-only retry: attempt-outcome contract and combined-config ceiling audit

- Date: 2026-12-23 JST
- Goal: **G19** (DeepSeek-first real-time companion conversation research, Stage A7)
- Model: **`opencode-go/deepseek-v4.1-flash`** (display: DeepSeek V4.1 Flash 1214)
- Branch/worktree: `t3/c9ed1de9` at base `13e9df5f` (research branch tip with committed Stage A7.2)
- Scope: **CPU-only deterministic post-hoc analysis**. No GPU, no paid API, no new model generations, no network, no canonical-ledger edits.

## 1. Primary failure reason and alternative method

- **Primary failure reason:** `Primary research agent failed: the agent's turn was stopped because it was not done after 15 minutes.` No result was produced by that primary turn.
- **Alternative method (this retry):** deterministic CPU-only audit of the committed Stage A7.2 actual DeepSeek generation artifacts (161 rows across U/user-priority, formats, single, banter, retry), implementing a fail-closed `attempt_outcome` + intended-silence split contract and computing pre-registered-style combined-configuration feasibility ceilings from measured rates.
- **What is genuinely new here:** (a) all 161 A7.2 rows re-parsed independently with 35/35 stored aggregate checks matching and 161/161 stored `strict_parse` fields matching; (b) the split contract is applied across all A7.2 experiments so parse failures are never reported as silence; (c) a quantitative ceiling analysis shows the recommended "U prompt + line format + one retry" combination cannot reach the G19 99.5% format / 98% user-reply targets under measured component rates.
- **What is not claimed:** no new DeepSeek dialogue outputs, no human evaluation, no independent judge, no direct API measurement, no Android device E2E. **G19 remains `RESEARCHING`, `achievedClaim=false`.**

## 2. Metric contract

Attempt outcomes are mutually exclusive and ordered:

1. `timeout` — row `timed_out` is true.
2. `empty_output` — raw `assistant_text` is empty/whitespace.
3. `strict_empty_intended_silence` — strict schema parser succeeds with zero lines (`{"lines":[]}`).
4. `strict_nonempty` — strict schema parser succeeds with at least one line.
5. `parse_failed_nonempty` — non-empty raw text fails the fail-closed strict parser.

A non-empty parse failure is never counted as intended silence. A separate **non-destructive extraction diagnostic** scans `parse_failed_nonempty` rows for an embedded JSON object that independently passes the strict schema parser; this is reported as a recovery candidate only, never as strict success. Raw meta/tool markers (`やったこと`, `残っていること`, `次にやること`, `作った出力`, `ツールを実行`, `実行でき`, `承知しました`, `アシスタント`, `DSML`, `tool_use`, `function_call`, `<|`, ```` ``` ````, `ご質問`, `お手伝い`) are a deterministic heuristic, not human adjudication.

## 3. Measured results (Stage A7.2 actual rows, recomputed)

| Experiment | rows | strict | intended silence | empty | timeout | non-empty parse fail | embedded exact JSON in non-empty parse fails |
|---|---:|---:|---:|---:|---:|---:|---:|
| U_user_priority | 61 | 37 (0.6066) | 0 | 9 | 0 | 15 | 9 |
| formats | 48 | 34 (0.7083) | 0 | 6 | 1 | 7 | 1 |
| single | 12 | 6 (0.5000) | 0 | 1 | 4 | 1 | 0 |
| banter | 24 | 20 (0.8333) | 0 | 1 | 0 | 3 | 0 |
| retry (H) | 16 | 7 (0.4375) | 0 | 6 | 0 | 3 | 1 |
| **Total** | **161** | **104** | **0** | **23** | **5** | **29** | **11** |

- **Zero intended-silence rows** were observed in any A7.2 experiment; every non-strict row is a parse/empty/timeout failure, not an explicit silence choice.
- **U_user_priority:** strict 37/61 = 0.6066; strict-conditional refined reply 36/37 = 0.9730; all-attempt refined reply 36/61 = 0.5902; stop requests acknowledged 2/2. P1 existing-52 subset: n=34, strict 21/34 = 0.6176, strict-conditional refined 20/21 = 0.9524, all-attempt refined 20/34 = 0.5882.
- **U parse failures:** 9 empty outputs + 15 non-empty `JSONDecodeError` rows (14 non-object-start/prelude shape, 1 code-fence shape). **9 of the 15 non-empty failures embed an exact-schema JSON object** (non-destructive scan), and 8 of those 9 are refined replies; 4 rows match raw meta/tool markers (all in non-empty parse failures).
- **Formats:** raw strict 0.625–0.750; best raw 0.750 (`json_full`, `pipe`, `quote`, `stream_end`); best normalized 0.875 (`json_full`: 6/8 raw → 7/8 after conservative wrapper extraction of 1 preamble row). Format failures are 6 empty, 1 timeout, 5 format-strict violations, 2 JSON preamble; no intended silence.
- **Retry:** 7/16 = 0.4375 on previously failed H rows; retry cost 31,849 accounted tokens. Recovered: `a7_c0023`, `a7_c0024`, `a7_c0033`, `a7_c0040`, `a7_c0050`, `a7_c0058`, `a7_c0069`.
- **Cross-checks:** 5/5 meta files match recomputed unique row and token totals; 161/161 stored `strict_parse` fields match recomputation; 35/35 stored analysis aggregates (`user_response_analysis.json`, `format_analysis.json`, `retry_analysis.json`) match recomputation.

## 4. Combined-configuration feasibility (projection, not new generation)

All projections are deterministic arithmetic using the measured retry recovery rate 7/16 = 0.4375 and measured base rates. They assume a retry independently recovers a failed attempt at that rate and that successful attempts retain the measured conditional quality; they are **hypotheses**, not measured future generations.

| Quantity | Value | Target | Verdict |
|---|---:|---:|---|
| Best raw format base strict | 0.750 | 0.995 | fail |
| Best raw format + 1 retry | 0.8594 | 0.995 | fail |
| Best raw format + 2 retries | 0.9209 | 0.995 | fail |
| Best raw, 2 independent base attempts (`1-(1-p)^2`) | 0.9375 | 0.995 | fail |
| Best raw, extra retries needed at measured rate | 7 (8 attempts) | — | impractical |
| Best normalized format (`json_full`) | 0.875 | 0.995 | fail |
| Best normalized + 1 retry | 0.9297 | 0.995 | fail |
| Best normalized + 2 retries | 0.9604 | 0.995 | fail |
| Best normalized, 2 independent base attempts | 0.9844 | 0.995 | fail |
| Best normalized, extra retries needed | 6 (7 attempts) | — | impractical |
| Required base strict before 1 retry at measured rate | 0.9911 | 0.995 | far above 0.75–0.875 |
| Required base strict before 2 retries at measured rate | 0.9842 | 0.995 | far above 0.75–0.875 |
| U all-attempt refined reply (base) | 0.5902 | 0.98 | fail |
| U + 1 retry projected all-attempt refined | 0.7576 | 0.98 | fail |
| U + 2 retries projected all-attempt refined | 0.8519 | 0.98 | fail |
| U unlimited-retry ceiling if conditional quality stays 0.9730 | 0.9730 | 0.98 | fail |
| U after non-destructive extraction (9 recoverable) refined | 0.7213 | 0.98 | diagnostic only |
| U after extraction + 1 more retry projected refined | 0.8384 | 0.98 | fail |

**Key finding:** the earlier recommendation to combine U/user-priority + line format + one retry cannot meet the targets. Best raw format 75.0% reaches 85.9% with one measured-rate retry; best normalized 87.5% reaches 93.0%. User-priority all-attempt refined reply 59.0% reaches only about 75.8% with one retry, and even unlimited retries cap at the measured strict-conditional quality **97.3% < 98%** unless conditional reply quality itself improves. Format 99.5% would need base strict ≥99.11% before one retry, versus measured 75–87.5%. More same-prompt retries alone are not a practical path.

Actionable follow-up implied by the failure decomposition (not executed here):
1. Investigate the dominant U parse-failure shape: 14/15 non-empty failures have a non-object preamble (agent meta/reasoning before JSON); 9 contain an exact-schema JSON object. If production uses an isolated plain model completion, remove wrapper/prelude prompting; if an agent wrapper is unavoidable, add a deterministic exact-payload extraction step (tested fail-closed) or structured output/constrained decoding.
2. Improve strict-conditional user-reply quality from 97.3% toward ≥98% before expecting the 98% all-attempt target; parse recovery alone cannot cross it.
3. Use a much stronger format mechanism (constrained decoding or a format with near-zero empty/format violations) rather than retry-only tuning; 6/48 format rows were empty and 5 were format-strict violations.
4. Keep human blind evaluation, independent judge, direct paid API measurement, and Android real-device E2E as separately gated work; none were performed here.

## 5. Budget and scope

- GPU: **0 CU** (no Colab/GPU access or provisioning).
- Paid API: **0 calls / $0** (adapter not invoked; no network).
- New DeepSeek/OpenCode Go generation calls: **0**; new research tokens: **0** (existing A7.2 data read-only; prior committed totals unchanged: 9,103,688 / 1,000,000,000 research tokens, GPU 30.4/80 CU, paid API $0).
- Canonical ledgers (`GOAL_REGISTRY.json`, `EXPERIMENT_LEDGER.json`, `RESEARCH_STATE.json`, `GPU_RESOURCE_LEDGER.json`, `TOKEN_USAGE_LEDGER.json`): **0 edits**. This stage only adds `stage_a7_3/`; workflow owns canonical ledger updates.
- Files written: only under `research/multi-character-dialogue/stage_a7_3/`.

## 6. Reproducibility and tests

From repo root:

```powershell
python research/multi-character-dialogue/stage_a7_3/scripts/run_a73_analysis.py
python -m unittest discover -s research/multi-character-dialogue/stage_a7_3/tests -v
```

- Analysis script is deterministic stdlib + existing read-only A7.2 parser modules; rerun produced **identical SHA-256 hashes** for all three result JSONs.
- Tests: **27/27 PASS** (0.051s), covering attempt classification priority, intended-silence separation, parse-error shapes, embedded-JSON scan, projection/inverse formulas, artifact scope flags, manifest hash verification, and cross-output consistency.
- Results:
  - `results/a73_input_sha256.json` — SHA-256 and size of 19 read-only input files.
  - `results/a73_metric_contract_audit.json` — full per-experiment contract aggregates, failure shapes, quality metrics, cross-checks, findings.
  - `results/a73_combined_feasibility.json` — measured inputs, projection/required-rate tables, conclusion.

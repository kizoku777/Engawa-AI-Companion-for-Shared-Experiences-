# A4-G10-REPAIR-001 Report — Single-API Multi-Utterance Generation (G10 repair)

**Status: NEGATIVE RESULT on pre-registered natural-completion / multi-event gates; `achieved_claim=false`.**
**Scope: CPU-only structural mechanism test on cached Qwen2.5-0.5B-Instruct. No GPU, $0 API, no human rating, no device. Not evaluated under G1.**

## 1. Provenance

- Branch: `t3/g10-cpu-repair-experiment` (worktree based on `1b3f60f`, G10 checkpoint artifacts restored from the prior cycle checkpoint).
- Repair commit (code + pre-registration + prompt manifest): `e5e0a00`.
- Canonical ledgers (`GOAL_REGISTRY.json`, `RESEARCH_STATE.json`, `EXPERIMENT_LEDGER.json`, `GPU_RESOURCE_LEDGER.json`, `TOKEN_USAGE_LEDGER.json`) and `stage_a3/` were not edited (verified by `git diff 1b3f60f` in the independent audit).
- Model: `Qwen/Qwen2.5-0.5B-Instruct` revision `7ae557604adf67be50417f59c2c2f167def9a775`, local cache only (`local_files_only=True`), CPU float32, `CUDA_VISIBLE_DEVICES=""`, 8 threads. No GPU session used; `gpuUsed=false`, `paid_api_usd=0`.

## 2. Protocol and harness repairs applied before any model call

1. **Prompt/hash repair**: `stage_a4/scripts/g10_contexts.py` now applies the registered 5–25-character text-length guidance (`5〜25字目安、最大160字`); schema `maxLength` remains 160. Final prompt text, SHA-256 hashes, and token counts were written to `results/a4_g10_repair_prompt_manifest.json` before execution. Manifest SHA-256 `ea713672377843826ab72611323fb975f0e49c5183407a7f36d0e6215738ebfe` matches the pre-registration.
2. **Truncation accounting**: `a4_g10_constrained.py` records `ended_with_eos`, `hit_max_new_tokens`, `grammar_final_state_done`, `budget_forced_truncation` (plus `budget_forced_details`) per call. `natural_completion = strict_schema_pass AND ended_with_eos AND grammar_final_state_done (constrained arm; baseline grammar is N/A) AND NOT budget_forced_truncation`. Budget-forced closure or mid-word cuts closed by JSON are never natural success.
3. **Achieved-claim guard**: automatic `achieved_claim=True` was removed; the runner always writes `achieved_claim=false` and requires pre-registered gates plus independent audit. Independent audit did not override it because gates failed.
4. **`_token_next_state` fix**: `a4_g10_schema.py` now advances the full token text through the FSM, so a single-character text token appends that character instead of closing the JSON string. Regression test added (`test_token_next_state_single_char_appends_instead_of_closing`).
5. **Unit tests**: all 47 `stage_a4` tests pass, including fail-closed truncation, mid-word-cut, natural-completion, and regression tests.

## 3. Pre-registered design (A4-G10-REPAIR-001)

- Registered before model execution at `2026-12-22T20:46:42+09:00` in `results/a4_g10_repair_prereg.json`.
- 12 pre-declared held-out contexts disjoint from the development pilot (`g10_h001`): `g10_h002`–`g10_h013` (6 with viewer question, 6 screen-only).
- 2 fixed seeds: `[101, 202]`; 2 paired arms: unconstrained compact-schema prompt baseline vs constrained `SchemaFsm`; 12 × 2 × 2 = **48 calls**.
- `max_new_tokens=160` (validated feasibility: compact 2-event sample = 70 tokens; decoder feasibility passed all checks, including budget-feasible arbitrary constrained paths at 160).
- Hard stop: 30 minutes. Run completed all 48 calls in **1472.94 s** (`complete_run=true`, `pairing_ok=true`, no timebox stop).

## 4. Primary results (from raw JSONL, independently recomputed)

| Endpoint | Baseline (n=24) | Constrained (n=24) |
|---|---:|---:|
| Strict schema pass rate | 0/24 = 0.0% | **24/24 = 100.0%** |
| Natural completion rate | 0/24 = 0.0% | **7/24 = 29.17%** |
| >=2 naturally completed events rate | 0/24 = 0.0% | **4/24 = 16.67%** |
| Zero-event rate | 24/24 = 100.0% | 0/24 = 0.0% |
| Malformed or truncation rate | 24/24 = 100.0% | 0/24 = 0.0% |
| `hit_max_new_tokens` rate | 13/24 = 54.17% | 9/24 = 37.5% |
| `ended_with_eos=false` rate | 13/24 = 54.17% | 9/24 = 37.5% |
| `budget_forced_truncation` rate | 13/24 = 54.17% | 17/24 = 70.83% |
| `grammar_final_state_done=true` rate | N/A | 15/24 = 62.5% |
| Misclassified truncation as natural success | 0 | 0 |

Strict-schema × natural-completion confusion matrix:

- Baseline: strict_fail_not_natural = 24; all other cells 0.
- Constrained: strict_pass_natural = 7; strict_pass_not_natural = 17; strict_fail cells 0.

Constrained arm emitted 40/40 valid events (per-event validity 100%); event-count histogram 1 event: 12, 2 events: 8, 3 events: 4. Strict schema conformance was achieved by the FSM, but 17/24 constrained calls were flagged `budget_forced_truncation` (including 9 that hit the 160-token cap without EOS and 8 that closed early/at the cap due to budget masking). Only 7/24 constrained calls were natural completions, and only 4/24 naturally completed ≥2 events.

## 5. Pre-registered gates and outcome

| Gate | Threshold | Observed | Passed |
|---|---|---:|---|
| A strict schema validity (constrained) | >= 1.00 | 1.00 | yes |
| B natural completion (constrained) | >= 0.90 | 0.2917 | **no** |
| C >=2 natural events (constrained) | >= 0.90 | 0.1667 | **no** |
| D malformed/truncation (constrained) | <= 0.02 | 0.00 | yes |
| E zero-event (constrained) | <= 0.02 | 0.00 | yes |
| F zero misclassified truncations (constrained) | == 0 | 0 | yes |

**Result: negative.** Gates B and C failed; `all_primary_gates_passed=false`; `achieved_claim=false`. Per the pre-registered stop rule, no escalation to more 0.5B runs or prompt variants was performed.

## 6. Truncation-vs-validity diagnostic and FAILCLOSED-002 replay

- `a4_g10_failclosed.py` replayed **60 raw outputs** (12 A4-G3-CPU-REAL + 48 A4-G10-REPAIR-001) plus targeted synthetic token-limit, mid-word-cut, cancel, malformed, trailing-garbage, wrong-container and over-cap streams.
- `malformed_emitted_events_total = 0`; incremental parser complete-event counts match independent whole-text re-parsing (`complete_event_counts_match_reparse=true`); `all_failclosed_checks_passed=true`; failures = 0.
- Truncation-vs-validity diagnostic over the 48 repair rows: **30 flagged truncations**, **17 hidden by JSON closure** (syntactically closed JSON whose event text was cut/truncated), **0 misclassified as natural success**. Per-event text endings are reported for every flagged row (e.g., constrained `g10_h002` seed 101 event 0 length 160 tail `前を横切た`; `g10_h002` seed 202 tail `子を追いか`; `g10_h004` seed 101 event 2 tail `ないかドキ`). Mid-word cuts cannot be hidden by JSON closure in the metrics.

## 7. Independent read-only audit

`results/a4_g10_repair_audit.json` (`independent_audit_passed=true`, failures=[]):

- Recomputed prompt text/hash/token counts for all 12 contexts across both arms from raw JSONL and manifest; all matched.
- Recomputed all rates, gate booleans, and strict-schema-vs-natural-completion confusion matrices from raw JSONL; all matched stored results.
- Verified `achieved_claim=false` in runner results, no GPU flags, $0 paid API, zero canonical-ledger edits, zero `stage_a3` edits.
- Unit tests: 47 tests, returncode 0, OK.
- Failclosed/diagnostic artifacts: passed, no truncated call reported as natural success.

## 8. Honest interpretation

This repair cycle fixed the protocol defects: the 5–25 character prompt amendment is actually applied and hash-recorded, budget-forced closures are tracked and excluded from natural completion, `_token_next_state` is fixed and tested, and the runner cannot auto-claim achievement. The constrained FSM reliably produced exact-schema JSON (24/24), but on this 0.5B CPU model with `max_new_tokens=160`, natural closure remained poor: 29.17% natural completion, 16.67% with ≥2 naturally completed events, and 70.83% of constrained calls were flagged as budget-forced truncations. The baseline produced 0/24 strict-schema passes (mostly markdown fences/malformed output). This is a negative result for the pre-registered G10 repair gates; no G10 achievement or G1 quality claim is made.

## 9. Artifacts

- `results/a4_g10_repair_prereg.json`
- `results/a4_g10_repair_prompt_manifest.json`
- `results/a4_g10_repair_feasibility.json`
- `results/a4_g10_repair_raw.jsonl` (48 calls)
- `results/a4_g10_repair_results.json`
- `results/a4_g10_repair_failclosed_results.json`
- `results/a4_g10_repair_truncation_diagnostic.json`
- `results/a4_g10_repair_audit.json`
- `scripts/a4_g10_repair_prompt_manifest.py`, `scripts/a4_g10_repair_independent_audit.py`

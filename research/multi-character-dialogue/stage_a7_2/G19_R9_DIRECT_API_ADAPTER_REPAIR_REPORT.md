# G19-R9 — Stage A7.2 direct-API adapter repair and regression report

- Date: 2026-12-23 JST
- Goal: **G19** (DeepSeek-first real-time companion conversation research, Stage A7)
- Model: **`opencode-go/deepseek-v4.1-flash`** (DeepSeek V4.1 Flash 1214; this cycle is deterministic CPU-only code/test work and calls no model)
- Experiments:
  - `G19-R9-DIRECT-API-ADAPTER-REPAIR-001` — repair `scripts/direct_api_adapter.py` against audit findings R8-F1..R8-F5
  - `G19-R9-DIRECT-API-REGRESSION-002` — mock-transport/temp-ledger regression tests and suite rerun
- Scope: only `research/multi-character-dialogue/stage_a7_2/` in isolated worktree `t3/repair-direct-api-adapter`.
- Budget / safety: **paid_api_calls=0, paid_api_usd=$0, network_calls=0, model_generations=0, GPU CU=0 / no GPU session**. No stage_a7_1 or stage_a7 M-R files touched; no main merge; canonical ledgers untouched.

## 1. Repairs made (R8-F1..R8-F5, plus R8-F6 regression coverage)

- **R8-F1 (all-cache-hit overcharge)**: `compute_cost_usd()` now preserves an explicit `cache_miss_input_tokens=0` rather than falling back to `input_tokens`; missing miss key falls back to `max(0, input_tokens - cache_hit)`. `normalize_usage()` likewise preserves explicit `prompt_cache_miss_tokens=0`. Measured: 1M all-hit prompt off-peak = **$0.003** (was $0.153), peak = **$0.006**; 10 JPY guard (`max_usd=0.066667`) records $0.003 with **no false BudgetExceeded**.
- **R8-F2 (uncapped no-usage attempts)**: `BudgetGuard` now has `begin_attempt()` (pre-transport reservation + `attempt_start` ledger entry) and `end_attempt()` (`attempt_end` ledger entry with outcome, usage flag, cost, tokens), while `record()` remains for direct usage booking. `stream_chat()` reserves before transport and closes every attempt on ok / parse_error / api_error / timeout / error. `max_calls=1` now allows **1 transport call, 1 guard call, and records 1 attempt_start + 1 attempt_end** for all five mock kinds (`with_usage`, `finish_no_usage`, `empty_stream`, `api_error`, `timeout`); 4 subsequent attempts are blocked before transport. The legacy timeout test assertion (`g.calls == 0`) was updated to the repaired behavior (`g.calls == 1`).
- **R8-F3 (dropped EOF line / missing END)**: `IncrementalLineParser` gained idempotent `finish()`/`flush()`, resolves the trailing buffer at EOF, and enforces `stream_end` END. On the 32 committed line-format rows, strict-success line rows are now **23/23 exact line matches** (previously 6/23); all EOF cases finalize (pipe/quote/ndjson/stream_end 2/2 lines). `stream_end` with missing/partial END returns `parse_error` / `missing_END_marker` with no utterance lines.
- **R8-F4 (fail-closed / chunk invariance / ndjson schema)**: `error` and `done` are latched; no lines are emitted after either, lines are retracted on fatal parse error, post-END non-whitespace content is rejected independent of chunking, and `ndjson` requires exact `{s,t}` keys with string-only values. Committed 32 line-format rows match strict `prompts_a72.parse_output` error strings **32/32** and lines **23/23**, including 4-char chunked feeding **32/32** exact. NDJSON extra-key/type-mismatch cases return `ndjson_item_schema_mismatch` / `line_0_type` and `stream_chat` returns `parse_error`.
- **R8-F5 (documented gate / kill-switch semantics)**: `DIRECT_API_APPROVAL_PLAN.md` (and the report template in `build_reports_a72.py`) now documents the real constructor gate **`dry_run=True` default / `dry_run=False` for approved execution** instead of a non-existent `allow_paid` flag, and clarifies the kill-switch as a **pre-call gate** (checked before each request; an **in-flight** request is not interrupted). Adapter docstrings updated; regression tests enforce constructor/docs agreement and pre-call behavior.

## 2. Measured test results (CPU-only, mock transports)

| Suite | Run | Passed | Failures | Errors | Skipped |
|---|---:|---:|---:|---:|---:|
| Existing adapter suite `test_a72_direct_api_adapter.py` | 10 | 10 | 0 | 0 | 0 |
| New G19 regression suite `test_g19_direct_api_adapter_regression.py` | 20 | 20 | 0 | 0 | 0 |
| User arbiter suite `test_a72_user_arbiter.py` | 10 | 10 | 0 | 0 | 0 |
| **Full stage_a7_2 test suite** | **40** | **40** | **0** | **0** | **0** |

- Existing deliverables check: `A72_CHECK_OK` (`paid_api_calls=0`, GPU used 30.4 CU unchanged, token total unchanged; canonical ledgers not edited).
- Verification script: `scripts/verify_g19_direct_api_adapter_repair.py`; measured JSON: `results/g19_direct_api_adapter_repair.json`.

## 3. Remaining limitations / G19 status

- G19 remains **RESEARCHING**; `achievedClaim=false`. This cycle closes the identified adapter repair gate only.
- Paid direct DeepSeek API remains **0 calls / $0** (separate owner approval required). Real `urllib` network/TLS/HTTP path, provider billing, in-flight interruption, TTFT/full timing, and usage/cache behavior are still unverified.
- Human blind evaluation: 60 pairs prepared, **0 raters** (UNVALIDATED). Independent Antigravity Neon judge not run. Android real-device E2E still unverified. 2–3 s product-speed target and 99.5% format / 98% user-response targets remain unmet.
- Next step after this gate: owner-approved bounded direct-API pilot (Pilot 1 ≤10 JPY) using the repaired adapter for real TTFT/usage/cache/billing measurement; or a separate bounded OpenCode Go combined prompt/format/retry experiment.

## 4. Reproduction

```powershell
python -X utf8 -m unittest discover -s research/multi-character-dialogue/stage_a7_2/tests -v
python -X utf8 research/multi-character-dialogue/stage_a7_2/scripts/verify_g19_direct_api_adapter_repair.py
```

# G18 Pre-GPU Correctness Re-freeze Audit (A4-G18-PRE-GPU-HARDEN-002)

Date: 2026-12-23 (JST), CPU-only cycle. GPU not used, no model weights loaded, no paid API.

## Scope

Independent audit of the uncommitted pre-GPU correctness re-freeze from worktree
`t3-ee31fcf6` (`t3/g18-latency-hardening-screen`, base `d330d11b`) merged onto
`t3/g18-conversation-latency-1`. Audited files:

- `stage_a4/scripts/a4_latency_core.py`
- `stage_a4/scripts/run_a4_latency_bench.py`
- `stage_a4/scripts/g18_staged.py`
- `stage_a4/scripts/run_a4_g18_staged.py`
- `stage_a4/scripts/a4_gpu_worker.py`
- `stage_a4/scripts/test_a4_latency.py`
- `stage_a4/scripts/test_g18_staged.py`
- `stage_a4/results/g18_staged_preregistration_v2.json` (and v1 retained)

## Verified invariant (thresholds/splits unchanged)

`g18_staged_preregistration_v2.json` keeps `hypothesis`, `evidence_rules`,
`scenarios`, `models`, `generation`, `budget`, `screen`, `fallback`, `expand`,
`e2`, `human_review`, `achieved_rule` byte-for-value identical to v1
(`sha256 3f0556773a81c0d8b55000e932c559bcb969be48bd800f56cd17f9cf866e2a66`,
retained queryable). v2 adds only correctness amendments C1–C5 and keeps
`version=2`, `status=REFROZEN_CORRECTNESS_ONLY_BEFORE_GPU_RUN`.
v2 sha256: `7a68784b8c0b4cba2bd58c3c61333307a303839f6b59c3cb6f8d818dfabc0e4c`.

## Findings and fixes during audit

1. **Blocking test defect (uncommitted v2 test suite did not actually pass).**
   `test_a4_latency.py::_stub_stream_engine` returned a Python list for
   `out.logits`; the real `HFStreamEngine.generate_request` indexes it as
   `logits[0, -1, :]`, raising `TypeError` inside prefill and turning both
   runner tests into `_error_record` paths. The tests failed (2 failures,
   3 errors) before the fix. Replaced with a tiny `_StubLogits` look-alike;
   the tests now exercise the real finalize/single-mode runner path.

2. **C4 — strict parser soundness hole (custom / json_min / ndjson).**
   - `custom`: a document containing a rejected line (e.g. `A|・...` or a
     placeholder) still returned `strict_parse_valid=true` when two other
     lines were valid, because `_parse_line_count_ok` did not share
     `_parse_line`'s rules; an unterminated incomplete tail also stayed
     strict-valid. Fixed: strict validity now requires every non-empty line to
     produce exactly one accepted event, no `parse_errors`, and no disallowed
     speakers (shared `_strict_line_valid`).
   - `json_min`: malformed `e` items (missing keys, extra keys, non-string
     `t` coerced via `str`) and extra top-level keys still returned strict
     success. Fixed: top-level keys must be exactly `{"e"}` and each item
     must be exactly `{"s","t"}` with non-empty string values.
   - `ndjson`: shared the same utterance schema in feed/finalize.
   Malformed documents now record `strict_parse_valid=false` /
   `strict_success=false` (never repaired or force-closed).

3. **C5 — E2 single-mode defense-in-depth.**
   `run_e2` persisted raw E2 rows without applying the single-mode speaker
   violation at row level (only `summarize_e2_methods` excluded them from the
   evaluated rate, so `results.jsonl`/progress could show `method_success=true`
   for a single-mode row containing speaker B). `run_e2` now forces
   `method_success=false`, `method_failure/failure=true`,
   `strict_success=false` and appends `single_mode_speaker_violation`.

4. **Re-verified C1/C2/C3 implementation.**
   Parser-level speaker filtering, runner failure reasons, `annotate_row`
   defense-in-depth, evaluator gating, verbatim question-echo rejection, and
   finalize-only NDJSON/custom first-timing alignment all behave as described.

## Tests executed (all CPU-only, deterministic, no model/API)

- `python -m unittest test_g18_staged.py` — 30 tests OK
- `python -m unittest test_a4_latency.py` — 27 tests OK
- `python -m unittest discover -p "test_*.py"` in `stage_a4/scripts` — 94 tests OK
- `python -m unittest test_mcd.py` in `research/multi-character-dialogue/tests` — 14 tests OK
- `python run_a4_g18_staged.py --stage plan` — screen 34 (2 smoke + 32 gate),
  expand 150, e2 56, points at v2 sha256 above.
- `python a4_latency_core.py` self-check OK.

## Status / next action

G18 remains RESEARCHING / achieved=false. No latency/quality claim is made from
CPU work. Next: when the unowned Colab session frees the slot and GPU work is
enabled, run the frozen Stage-1 owned-GPU screen `A4-LAT-GPU-SCREEN-001`
(Qwen/Qwen3-1.7B NF4 non-thinking streaming, 2 smoke + 32 gate requests,
wall<=420s, stage CU<=1.0) via `a4_gpu_worker.py` (now pointing at v2).
Do not run further CPU fallback sweeps or bulk static dialogue generation.

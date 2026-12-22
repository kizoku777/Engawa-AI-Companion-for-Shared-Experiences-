# G18 Pre-GPU Correctness Audit 003 (CPU-Only, 2026-12-23)

Status: **CPU-only fix; NO GPU run, NO Colab call, NO paid API, 0 CU spent.**
G18 remains unachieved (`achieved=false`). No latency or quality measurement was
produced in this cycle.

## Scope

Follow-up audit of the frozen G18 staged evaluator/runner after
`A4-G18-PRE-GPU-HARDEN-002` (commit `b9d3cee4` / merged `1b0304be` / `3af5b5ef`).
Frozen preregistration `stage_a4/results/g18_staged_preregistration_v2.json` was
**not edited**; its pinned SHA-256 remains
`7a68784b8c0b4cba2bd58c3c61333307a303839f6b59c3cb6f8d818dfabc0e4c`.

## Findings and fixes

1. **E2 eligibility contradicted the frozen preregistration (blocking false-FAIL).**
   `g18_staged.evaluate_e2` required `interrupt_samples > 0` for every method,
   so non-event methods A-D could never be eligible even when they had 8/8 rows
   and passed all method gates. The frozen `e2.winner_selection` and
   `e2.verdict_rule` say: eligible methods must have 8/8 rows and pass all
   method gates; only **event methods** must pass interrupt gates, and
   non-event methods are ranked with `interrupt=inf` / `response=inf`.
   Fixed: non-event methods may be eligible; event methods still need actual
   interrupt samples and their interrupt gates. No thresholds changed.
   Consequence: when E/F/G fail interrupt or quality gates but A-D pass, the
   evaluator now reports PASS with the best eligible non-event method instead
   of a spurious FAIL. It cannot create a false PASS or ACHIEVED claim.

2. **E2 thinking-leak defense in depth.**
   `summarize_e2_methods` now excludes `row_has_thinking_leak` rows from
   `method_success_count` (the runner already forced `method_success=false`).
   This matches the screen evaluator and prevents a crafted/legacy raw row with
   a thinking tag from being counted as a method success.

3. **Expand diagnostic `best_config` honored the frozen failure-rate condition.**
   Frozen `expand.winner_selection` says: if no config passes, choose the lowest
   full-P95 diagnostic config **satisfying failure_rate <= 0.10**; otherwise
   verdict FAIL. The evaluator previously chose the lowest-P95 config even when
   its failure rate exceeded 0.10. Fixed; verdict logic is unchanged (still FAIL),
   and the E2/human-review sample no longer follows a high-failure config.

4. **Screen metrics expose the requested failure breakdown (derived, no new gates).**
   `compute_metrics` now reports counts/rates for:
   `filler_or_meaningless` (`meaningless_filler_or_empty` / `<2` meaningful),
   `strict_parse_invalid`, `incomplete_last_utterance`, and
   `forced_json_closure_required` (json_min rows that are invalid/unclosed or
   cap-truncated). Forced JSON closure is never performed by any parser; these
   rows are failures/truncations by strict parsing. Gate thresholds are unchanged.

## Scope note for the top-priority directive

The frozen Stage-1 screen `A4-LAT-GPU-SCREEN-001` measures request-start to
first meaningful utterance, request-start to all-utterance completion, split
timings (preprocess/prefill/decode/parse), timeouts/truncations/filler/invalid
or unclosed JSON, display gaps, and quality heuristics. Direct user-interrupt
acknowledgment latency (P95 <= 100 ms, max <= 250 ms tail guard) and
interrupt-to-user-response P50 <= 1500 ms are measured in Stage-3
`A4-E2-FAST-AG-001` methods E/F/G, not in the Stage-1 screen. This matches the
frozen preregistration; Stage-1 remains the launch gate.

## Verification (CPU-only, no model/API)

- `python -m unittest test_g18_staged.py` — 35 tests OK (includes new tests:
  non-event E2 eligibility / event interrupt failure, all-methods-fail E2,
  thinking-leak exclusion, expand diagnostic failure-rate condition, screen
  filler/forced-JSON-closure metric breakdown).
- `python -m unittest discover -p "test_*.py"` in `stage_a4/scripts` — 113 tests OK.
- `python run_a4_g18_staged.py --stage plan` — screen 34 (2 smoke + 32 gate),
  expand 150, e2 56, `preregistration_sha256_verified=true`,
  SHA-256 `7a68784b8c0b4cba2bd58c3c61333307a303839f6b59c3cb6f8d818dfabc0e4c`.

## Next action

When an owned Colab GPU slot is available and GPU work is enabled, run the
frozen Stage-1 screen only, via `a4_gpu_worker.py` (v2 SHA pinned before upload),
wall <= 420 s including load+smoke+requests, stage CU <= 1.0. Do not launch
Expand/E2 or bulk static dialogue generation until Stage-1 is PASS or NEAR_MISS.

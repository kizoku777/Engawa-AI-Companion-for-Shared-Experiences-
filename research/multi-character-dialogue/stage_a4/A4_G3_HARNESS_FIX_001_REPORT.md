# A4-G3-HARNESS-FIX-001: fixes to `a4_g3_cpu_real.py`

- Goal: G3 軽快な発話テンポ
- Scope: CPU-only harness correctness; no GPU, no paid API, no model run in this fix.
- Base: `A4-G3-CPU-REAL-001` artifacts (commit `62611a3` on this branch).
- Status: **G3 remains RESEARCHING (achieved=false).**

## Defects fixed

1. **P95 below P50/min (percentile floor bug).**
   - Replaced `sorted(xs)[int(0.95 * (n - 1))]` with `percentile_nearest_rank(values, pct)` using
     `rank = ceil(pct/100 * n)` and clamping the index.
   - Added `p99` for user-reply latency and display gaps.
   - Guarantees `p95 >= median >= min` and `p99 >= p95` for all sample sizes; e.g. for `[100, 200]`,
     p95 is now `200.0` instead of the old `100.0` (which was below the median `150.0`).

2. **Hardcoded `malformed_emitted_events = 0`.**
   - Event receive path in `_process_queue` now validates every emitted object with `schema_valid`:
     malformed emitted objects increment `malformed_emitted_events`, are fail-closed (not enqueued),
     and up to 10 samples are recorded.
   - Display path in `_display_tick` validates every line before display: malformed displayed lines
     increment `malformed_displayed_events` and are not displayed.
   - `evaluate_gates` G5 now fails if any policy has malformed emitted or displayed events.

3. **Pending `user_reply` overwritten by lower-priority `screen_commentary`.**
   - Added `PolicyRun._set_desired()` used by both `A4_PREFETCH` and `A4_STREAM_CANCEL_REPLAN`.
   - If the current pending desired job is a `user_reply` for the current user epoch, a screen event
     cannot replace it. This covers both normal pending state and the cancel-ack window where the old
     active job is still finishing after a user interrupt.
   - Added `pending_user_overwrite_blocked_count` telemetry so protection exercise is observable.
   - Added `_start_desired_if_idle()` so starting from the desired slot is consistent.

## Regression tests (`scripts/test_a4_g3_cpu_real.py`, 13 tests pass)

New tests that fail on the old code:

- `test_p95_p99_never_below_median_or_min` (p95 floor bug)
- `test_gate_g5_fails_on_malformed_emitted_or_displayed_event` (G5 can actually fail)
- `test_forced_malformed_emitted_event_is_counted_and_fail_closed`
- `test_forced_malformed_displayed_event_is_counted_and_not_displayed`
- `test_pending_user_reply_not_overwritten_by_screen_commentary` (both A4 policies, including cancel-ack state)

All stage_a4 tests pass (44 tests).

## Artifacts

- Modified: `scripts/a4_g3_cpu_real.py`
- Modified tests: `scripts/test_a4_g3_cpu_real.py`
- No canonical ledger files were edited.
- No GPU CU or paid API calls were used.

# A4-RT: CPU-only deterministic runtime replay + incremental streaming prototype (G3)

- 日付: 2026-12-22
- Goal: G3 軽快な発話テンポ
- Evidence label: **simulated / controller-only / CPU-only / no GPU / no paid API**
- Budget: GPU 0 CU used this cycle, paid API $0, measured model tokens 0. A4-E1 prior CU 0.36 remains unchanged.
- Scope: runtime-architecture only (controller latency, TTFT, display pacing, stale-line behavior, fail-closed parsing).
  Semantic naturalness and screen-fit are out of scope. This CPU work **cannot** prove real-model latency and
  **must not** mark G3 achieved.

## 1. Experiments

| ID | Status | Files |
|---|---|---|
| A4-RT-GATE-001 | Pre-registered before replay, then evaluated | `results/a4_rt_gate_preregistration.json`, `scripts/a4_rt_gate.py`, `results/a4_rt_gate_results.json` |
| A4-RT-REPLAY-001 | Executed on recorded A3 trace (read-only provenance-checked) | `scripts/a4_rt_replay.py`, `scripts/a4_prefetch_controller.py`, `results/a4_rt_replay_results.json` |
| A4-RT-STREAM-001 | Executed on synthetic timed token-chunk traces | `scripts/a4_rt_stream.py`, `results/a4_rt_stream_results.json` |
| A4-RT-REAL-002 | NOT executed (conditional GPU follow-up) | — |

Trace provenance (`stage_a3/data/realtime/realtime.jsonl`, read-only):
- sha256 `747ba8166ea5745e87a892246b21999492fe48b2a00c9271aa851be431bcb6e2`
- verified: 43 generation calls, mean 38.28s (min 28.4s, max 42.81s), 1645.83s generation,
  wall 1820.99s (~90.4%), 90 displayed events, 106 generated accepted, 14 user interrupts, 59 screen events;
  abort-on-mismatch in `check_provenance()`. Metrics sha256 cross-checked against
  `stage_a3/results/realtime_metrics.json`.

Controller extension (`a4_prefetch_controller.py`):
- Optional injected virtual scheduler + latency provider for deterministic clock-driven replay (no threads/sleeps).
- Optional `cancel_inflight=True` policy: interrupt/screen change cancels pending in-flight generation callback,
  releases the in-flight slot, records cancel ack latency (0 ms in-process/virtual synchronous ack).
- Default A4-E2 behaviour preserved; existing `test_a4_prefetch.py` remains 6/6 pass.

## 2. A4-RT-REPLAY-001 results (virtual time, scale 1.00)

Identical A3 timing trace replayed through three policies with shared pacing scheduler band [250, 3200] ms.
Fake engine replays observed call durations and user/perception arrival times; simulated semantic overlay marks
the first spoken event of the next fresh generation after an unresolved user message as `reply_to_user`
(model semantics not measured). Screen/revision changes conservatively discard queued pre-revision events and
invalidate in-flight epoch (A4 policies). Baseline A3 blocking reproduces no immediate user-interrupt replan.

| Policy | Displayed | Gen calls | Explicit reply n / mean / median / max | Unreplied | Stale displayed | Stale before reply mean/max | Non-stall gap mean (out of band) | Stall gap median | Fresh gen start mean after interrupt | Cancel ack |
|---|---:|---:|---|---:|---:|---|---:|---:|---:|---|
| A3_BLOCKING | 87 | 44 | 13 / 84.17s / 78.03s / 224.34s | 1 | 41 | 1.571 / 4 | 2512.0 ms (0) | 40006.5 ms | 25449.4 ms | n/a |
| A4_E2_PREFETCH | 46 | 47 | 10 / 148.25s / 68.65s / 474.29s | 4 | 0 | 0 / 0 | 2211.6 ms (0) | 39070.0 ms | 14580.3 ms | no cancel (31 stale batches discarded at completion) |
| A4_RT_IMMEDIATE_CANCEL_REPLAN | 93 | 105 | 14 / 59.57s / 53.93s / 113.62s | 0 | 0 | 0 / 0 | 2429.8 ms (0) | 44325.0 ms | 0.0 ms | 69/69 cancelled, ack 0 ms |

Phase split of explicit user-reply mean latency (scale 1.00):
- Casual `<600s`: A3 54.86s (n=5), E2 45.54s (n=5), cancel 46.86s (n=5). Prefetch helps slightly in casual chat.
- Game `>=600s` (59 screen/revision events): A3 102.49s (n=8), E2 250.95s (n=5, 4 unreplied),
  cancel 66.64s (n=9). **Prefetch without in-flight cancellation thrashes under frequent screen invalidation**
  (stale generation occupies the single in-flight slot until completion, then is discarded). Immediate cancel
  removes that wasted slot and beats A3; E2 does not.

Realized replay note: A3 replay baseline is not numerically identical to the recorded A3 diagnostics
(36.89s mean explicit reply, stale max 4) because the replay applies a conservative screen discard-all policy
and a simulated reply overlay; the recorded stale maximum 4 is reproduced, but replay absolute means are
simulated comparisons across policies on one identical trace, not a re-measurement of the recorded run.

Determinism: identical canonical metric hashes across seeds 0/1/2 at scales 0.75/1.00/1.25 (3/3 true).
Sensitivity scales 0.75 / 1.00 / 1.25: zero stale and fresh-generation-start ordering hold at all scales;
cancel beats A3 reply latency at all scales; E2 < A3 reply ordering fails at 0.75/1.00 and at 1.25 E2 leaves
9/14 user events unreplied, so the preregistered ordering gate fails overall.

## 3. A4-RT-STREAM-001 results (scale 1.00, synthetic chunk traces)

Incremental parser/emitter emits only complete validated JSON event objects; display scheduler is decoupled
from generation (streaming display occurs while generation continues). Policies: blocking batch (parse/display
only after full generation), non-streaming prefetch (batch result at generation end + prefetch when queue low),
streaming prefetch (incremental emit + immediate cancel/replan + prefetch).

| Scenario | Policy | TTFT first gen | First displayed line | User reply delay | Screen-change ack display | Stale displayed | Stale burst | Non-stall gap out of band | Stall gap mean |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| normal | BLOCKING | 38000 | 38000 | — | — | 0 | 0 | 0 | 38000 |
| normal | NONSTREAM_PREFETCH | 38000 | 38000 | — | — | 0 | 0 | 0 | 37620 |
| normal | STREAMING_PREFETCH | 3500 | 3500 | — | — | 0 | 0 | 0 | 10285.7 |
| burst | BLOCKING | 2500 | 2500 | — | — | 0 | 0 | 0 | 2500 |
| burst | NONSTREAM_PREFETCH | 2500 | 2500 | — | — | 0 | 0 | 0 | 2120 |
| burst | STREAMING_PREFETCH | 1200 | 1200 | — | — | 0 | 0 | 0 | 2134 |
| slow_tail | BLOCKING | 38250 | 38250 | — | — | 0 | 0 | 0 | 38250 |
| slow_tail | NONSTREAM_PREFETCH | 38250 | 38250 | — | — | 0 | 0 | 0 | 37870 |
| slow_tail | STREAMING_PREFETCH | 2500 | 2500 | — | — | 0 | 0 | 0 | 10535.7 |
| user_interrupt | BLOCKING | 38000 | 38000 | 73110 | — | 4 | 0 | 0 | 38000 |
| user_interrupt | NONSTREAM_PREFETCH | 38000 | 76000 | 68000 | — | 0 | 0 | 0 | null |
| user_interrupt | STREAMING_PREFETCH | 3500 | 3500 | 3500 | — | 0 | 0 | 0 | 6166.7 |
| screen_change | BLOCKING | 38000 | 38000 | — | 73110 | 4 | 0 | 0 | 38000 |
| screen_change | NONSTREAM_PREFETCH | 38000 | 76000 | — | 68000 | 0 | 0 | 0 | null |
| screen_change | STREAMING_PREFETCH | 3500 | 3500 | — | 3500 | 0 | 0 | 0 | 6166.7 |

- Burst scenario non-stall display gaps: mean 1703 (blocking), 1703 (nonstream), 1660 (streaming) ms;
  out-of-band 0, so queued burst events are paced, not burst-displayed.
- User interrupt / screen change streaming: 1 active stream cancelled with 0ms virtual ack, partial buffer
  discarded (166 chars at seed 0; seed jitter changes only internal buffered char count, not displayed metrics),
  queued events cleared, no stale line displayed. Non-stream prefetch waits for the stale in-flight batch to
  finish (in-flight slot occupied) before starting fresh generation (reply/ack 68000 ms), whereas streaming
  cancel starts fresh immediately (3500 ms to first complete displayed reply/fresh event).
- Fail-closed parser probes: valid chunked input emits 4/4 complete events and no failure; malformed first
  object emits 0 and fails; truncated first object emits 0 and fails; truncated second object emits only the
  complete first event (1) and fails without emitting the partial second; cancelled partial buffer emits 0.
- Determinism across seeds 0/1/2 at scales 0.75/1.00/1.25: all 15 policy/scenario metric hashes identical
  per scale (canonical hash excludes seed metadata and seed-sensitive internal partial buffer char count).
- Streaming TTFT < blocking TTFT and streaming user reply < blocking and non-streaming prefetch hold across
  all scenarios and all three duration scales.

## 4. A4-RT-GATE-001 evaluation (pre-registered, honest outcome)

| Gate | Result | Notes |
|---|---|---|
| G1 zero stale lines | PASS | A4 policies 0 stale / 0 stale burst in all replay & stream runs/scales; A3 blocking expected failures reproduced (replay 41, stream user/screen 4 each). |
| G2 fail-closed parse | PASS | malformed/truncated emit 0 partial objects; all valid stream runs parse_failure_count 0. |
| G3 latency improvement | **FAIL** | Streaming TTFT subgate PASS all scenarios/scales; streaming reply subgate PASS; fresh-generation-start cancel<E2 PASS; replay ordering `cancel < E2 < A3` FAIL (E2 148.25s > A3 84.17s at scale 1.00; E2 also leaves 4 unreplied). |
| G4 display pacing band | PASS | 0 non-stall gaps outside [250, 3200] ms in all replay & stream runs/scales; burst spacing >=250 ms. |
| G5 determinism | PASS | seeds 0/1/2 identical canonical metric hashes across scales. |
| G6 sensitivity | **FAIL** | G1/G3-TTFT/G3-streaming-reply/G4/cancel<A3 hold at 0.75/1.0/1.25; preregistered replay E2<A3 ordering fails (shared with G3). |

Overall: `all_cpu_gates_passed = false` (G3 and G6 failed; both share the pre-registered E2-without-cancel
ordering assumption). The chosen A4-RT architecture (streaming + immediate cancel/replan + prefetch) passes
zero-stale, fail-closed, TTFT, user-reply, pacing, determinism and cancel-latency checks, but the preregistered
gate as a whole did not pass.

## 5. Interpretation & next action

- Architectural conclusion from CPU simulation: streaming incremental emit is the dominant TTFT lever
  (e.g. normal 3.5s vs 38.0s, slow_tail 2.5s vs 38.25s); immediate in-flight cancel is required when
  screen/revision changes occur frequently, because prefetch alone can occupy the single generation slot with
  stale work and worsen user-reply latency; decoupled display pacing keeps queued burst events inside the
  declared 250-3200ms band with zero stale lines.
- A4-RT-REAL-002 is a conditional follow-up and was **not executed**: CPU gates did not all pass and no L4
  trial was requested this cycle (GPU untouched). Per prereg and task rules, CPU simulation alone cannot mark
  G3 achieved.
- Recommended G3 status: `RESEARCHING` — controller-verified for streaming+cancel design,
  GPU-validation-blocked; `achievedClaim: false`.
- If a future L4 run is available: instrument realtime harness with the same timestamp schema (generation
  start, first emitted complete event, first displayed line, user interrupt/replan ack, screen revision,
  stale-line epoch tag), run bounded fresh-context trial, and measure TTFT / end-to-end reply / display gaps /
  stale count from one log. Also re-evaluate whether E2 prefetch should be removed or forced to cancel.

## 6. Verification

- `python stage_a4/scripts/test_a4_prefetch.py`: 6/6 pass (existing A4-E2 tests preserved).
- `python -m unittest discover -s stage_a4/scripts -p "test_a4_*.py" -v`: 24/24 pass
  (`test_a4_prefetch.py` 6 + `test_a4_rt.py` 18).
- Result files:
  - `stage_a4/results/a4_rt_gate_preregistration.json`
  - `stage_a4/results/a4_rt_replay_results.json`
  - `stage_a4/results/a4_rt_stream_results.json`
  - `stage_a4/results/a4_rt_gate_results.json`

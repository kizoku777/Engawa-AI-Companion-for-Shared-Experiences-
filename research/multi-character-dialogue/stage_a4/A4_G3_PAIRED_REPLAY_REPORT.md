# A4-G3-PAIRED-REPLAY-001: pre-registered paired multi-seed pacing benchmark

- Goal: G3 軽快な発話テンポ
- Evidence: **CPU-only deterministic controller replay**. No model, no GPU, no network, no paid API.
  NOT naturalness/quality evidence and NOT G3 achievement.
- Pre-registration: `results/a4_g3_paired_replay_prereg.json` (written before execution;
  SHA-256 recorded in results and audit).
- Result: **FAILED_GATES_NEGATIVE_RESULT** (3 of 6 pre-registered gates passed).
- Status: **G3 remains RESEARCHING (achieved=false).**

## Method

- 24 paired seeds (`SEED_BASE=20261222 + seed`, seeds 1..24), each with a deterministic event/token
  schedule of 12 screen events + 5 user events: screen bursts 350–500 ms apart, user interrupts,
  screen revisions 20–80 ms after user messages (inside the deterministic cancel-ack window), and two
  scheduled silence gaps ≥ 4.5 s.
- All three policies run on the identical schedule/token timings:
  - `A3_BLOCKING`: FIFO, no incremental event release, no cancel, stale lines displayed.
  - `A4_PREFETCH`: one active generation, no cancel, pending user reply protected from screen overwrite.
  - `A4_STREAM_CANCEL_REPLAN`: incremental complete-event release, deterministic cancel-ack window,
    user interrupt cancels active gen, screen change cancels speculative screen commentary but not
    in-flight user reply, pending user reply protected from screen overwrite.
- Deterministic timing: tick 20 ms, display step 700 ms, horizon 120 s, drain 15 s, token schedule
  per job 32–52 tokens, first token 250–750 ms, 95–170 ms/token, cancel-ack 40–140 ms.
- Bootstrap 95% CIs: B=2000 resamples over paired seeds (seed 987654321).

## Aggregate results (24 seeds; 120 user events per policy)

| Metric | A3_BLOCKING | A4_PREFETCH | A4_STREAM_CANCEL_REPLAN |
|---|---:|---:|---:|
| User-reply latency P50 ms (CI95) | 60153.10 (57782.88–62666.59) | 9319.89 (7048.12–11377.15) | **2946.08** (2752.50–3096.03) |
| User-reply latency P95 ms (CI95) | 82783.24 (80327.75–87878.40) | 13447.75 (12428.88–15531.72) | **4339.74** (3746.15–4515.48) |
| User-reply latency P99 ms (CI95) | 89429.51 (86387.51–90303.61) | 15531.72 (13003.61–15531.72) | **4581.16** (4411.72–4581.16) |
| Unreplied user rate (CI95) | 0.000 (0.000–0.000) | 0.758 (0.720–0.790) | 0.217 (0.200–0.240) |
| Stale user displayed total | 768 | 0 | 0 |
| Stale screen displayed total | 720 | 0 | 0 |
| Display gap P50 ms | 700.00 | 700.00 | 3720.00 |
| Display gap P95 ms (CI95) | 6880.00 (6700–7020) | 13300.00 (700–13300) | 7220.00 (6380–7600) |
| Display gap P99 ms (CI95) | 7880.00 (7460–8120) | 13300.00 (12980–13300) | 7840.00 (7340–8160) |
| Display gap max ms | 8320.00 | 13300.00 | 8160.00 |
| Stalls > 3200 ms total | 376 | 5 | 85 |
| Gaps < 250 ms total | 0 | 0 | 0 |
| Screen-commentary displayed lines | 576 | 0 | 4 |
| Settled screen revisions | 60 | 60 | 60 |
| Settled screen starved / rate | 36 / 0.60 | 60 / 1.00 | 56 / 0.9333 |
| Cancel requests / acks | 0 / 0 | 0 / 0 | 231 / 231 |
| Cancel-ack P95 ms (CI95) | n/a | n/a | 133.37 (128.07–135.10) |
| User-interrupt pause-to-start P95 ms | n/a | n/a | 128.07 (123.98–135.11) |
| Blocked pending-user overwrite attempts | 0 | 116 | 65 |
| Actual pending-user overwrites / orphaned latest replies | 0 / 0 | 0 / 0 | 0 / 0 |
| Screen cancels of in-flight user replies | 0 | 0 | 0 |
| Protected in-flight user replies | 0 | 0 | 79 |

Paired bootstrap differences confirm the latency effect: stream minus prefetch P50 CI95
[-8305.59, -4004.68] ms, P95 [-11471.01, -8001.36] ms, P99 [-11120.00, -8422.45] ms; stream minus
blocking P50 [-59697.70, -54797.12] ms.

## Pre-registered gates

| Gate | Result | Evidence |
|---|---|---|
| G1 zero stale tags | **PASS** | Stream stale user/screen/total = 0; blocking stale user = 768. |
| G2 no user-reply overwrite | **PASS** | Actual overwrite = 0, orphaned latest replies = 0 for all policies; protection blocked 65 stream / 116 prefetch screen overwrite attempts. |
| G3 bounded reply latency | **FAIL** | Latency bounds passed (P50 2946 <= prefetch/blocking; P95 4340 <= 12000; P99 4581 <= 15000), but stream unreplied rate 0.2167 > blocking 0.0000 because blocking eventually drained all 120 user turns inside the 120 s horizon while stream drops superseded user replies. |
| G4 bounded display stalls | **FAIL** | Stream gap P95 7220 ms > 5000 ms threshold (P99 7840 <= 9000, max 8160 <= 15000, zero gaps < 250 pass). Silence gaps plus generation waits produce stalls; 85 gaps > 3200 ms. |
| G5 no screen-commentary starvation | **FAIL** | 56 of 60 settled screen revisions starved (rate 0.9333); only 4 fresh screen-commentary lines displayed across 24 seeds. Stream prioritizes user replies and cancels/overwrites screen jobs before first complete event. |
| G6 bounded cancel overhead and protection | **PASS** | 231 real modeled cancel acks, P95 133.37 <= 500 ms, pause P95 128.07 <= 1000 ms, 79 protected user replies, 0 screen cancels of user replies. |

## Interpretation and next direction

- Fixing pending-user protection removed overwrite/stale defects: zero stale tags, no orphaned user
  replies, bounded cancel overhead, and much lower user-reply latency than both baselines.
- However, the controller presents a real pacing trade-off captured by the negative gates:
  1. **Screen-commentary starvation**: with a single desired slot and aggressive user-interrupt
     priority, screen-focused commentary is cancelled/overwritten before it can complete; screen-heavy
     traces display almost no fresh commentary.
  2. **Stall/silence response**: display-gap P95 exceeds the 5 s gate even though max stall is bounded,
     because silence gaps and generation waits are not bridged.
  3. **Unreplied supersession trade-off**: blocking eventually answers every scheduled user turn
     (at 60–89 s latency and heavily stale tags), while stream drops superseded user turns.
- This is a controlled simulation, not proof of human-quality pacing; **G3 is not achieved**.
- Next idea: add an explicit screen-commentary reservation/dual-slot or deadline policy (and pre-first
  event fallback cadence) to preserve screen commentary without breaking zero-stale/user latency, then
  rerun the same pre-registered paired replay gates before any representative-model/device trial.

## Audit and verification

- Raw trace: `results/a4_g3_paired_replay_trace.jsonl` (7,309 rows).
- Results: `results/a4_g3_paired_replay_results.json`.
- Independent audit: `results/a4_g3_paired_replay_audit.json` — read-only recomputation from raw JSONL
  over 24 seeds x 3 policies = 72 seed-policy pairs; 0 metric mismatches; gate booleans match;
  benchmark has no forbidden model/network imports; GPU CU = 0; paid API = 0; canonical ledgers
  untouched; all stage_a4 unit tests pass.
- No canonical ledger files were edited. All artifacts are committed and pushed on branch
  `t3/g3-paired-replay-benchmark`.

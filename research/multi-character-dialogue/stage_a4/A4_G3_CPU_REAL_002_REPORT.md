# A4-G3-CPU-REAL-002: bounded real CPU validation (Qwen2.5-0.5B-Instruct)

- Goal: G3 軽快な発話テンポ
- Evidence: **REAL local CPU execution of Qwen2.5-0.5B-Instruct**, bounded single fixed seed,
  CPU-only (`CUDA_VISIBLE_DEVICES=''`, `HF_HUB_OFFLINE=1`, `local_files_only=True`, greedy,
  fixed seed 20261222), 10 user turns + 10 screen events, horizon 75 s + drain 15 s.
- NOT representative of Qwen3-8B/L4 or a device; NOT a Japanese naturalness or screen-fit quality
  claim; **G3 NOT ACHIEVED (RESEARCHING)**.
- Pre-registration: `results/a4_g3_cpu_real_002_prereg.json` (written before execution, SHA-256 in
  results/audit).
- Run window: 2026-12-22 20:18:45–20:22:40 JST. Budget: 0 GPU CU, $0 paid API, no network.

## Results (real wall-clock CPU)

| Metric | A3_BLOCKING | A4_PREFETCH | A4_STREAM_CANCEL_REPLAN |
|---|---:|---:|---:|
| Generation jobs | 6 | 5 | 11 |
| Displayed lines | 9 | 2 | 3 |
| Screen-commentary jobs started | 4 | 1 | 1 |
| Screen-commentary events emitted | 5 | 1 | 1 |
| Screen-commentary displayed (fresh) | 5 (0) | 0 (0) | **1 (1)** |
| Screen-commentary pacing evaluable | false | false | true (n=1 line, weak) |
| Replied user turns | 2 / 10 | 1 / 10 | 1 / 10 |
| Unreplied user turns | 8 | 9 | 9 |
| User-reply latency ms | 17680.76, 50887.91 | 16041.28 | 12831.50 |
| User-reply latency P50 / P95 / P99 ms | 34284.33 / 50887.91 / 50887.91 | 16041.28 / 16041.28 / 16041.28 | 12831.50 / 12831.50 / 12831.50 |
| Prefill+first-token proxy median / P95 ms | 1191.02 / 1560.42 | 1217.67 / 1451.12 | 1229.85 / 2709.65 |
| Decode after first token median / P95 ms | 11964.54 / 13609.32 | 11490.29 / 14997.11 | 3843.50 / 12746.25 |
| Decode ms/token median / P95 | 191.68 / 226.13 | 193.45 / 211.23 | 192.18 / 262.44 |
| TTFT first complete event median / P95 ms | 13264.74 / 14954.04 | 12707.96 / 16117.62 | 11851.18 / 12669.77 |
| Stale user displayed lines | 9 | 0 | **0** |
| Stale screen displayed lines | 9 | 0 | **0** |
| Parse failures (non-cancel / cancel-truncated) | 1 / 0 | 1 / 0 | **0 / 10** |
| Malformed emitted / displayed events | 0 / 0 | 0 / 0 | 0 / 0 |
| Cancel acks (median / max ms) | 0 | 0 | 10 (77.95 / 147.79) |
| Protected in-flight user replies | 0 | 0 | 9 |
| Screen events cancelling in-flight user reply | 0 | 0 | 0 |
| Blocked pending-user overwrite attempts | 0 | 7 | 0 |
| Display gap P50 / P95 / P99 / max ms | 8169.93 / 14692.35 / 14692.35 / 14692.35 | 714.50 / 714.50 / 714.50 / 714.50 | 30384.85 / 57981.36 / 57981.36 / 57981.36 |
| Gaps < 250 ms | 0 | 0 | 0 |
| Stalls > 3200 ms | 5 | 0 | 1 |
| Strict schema rate | 0% | 0% | 0% |

Notes on measurement:
- `prefill_plus_first_token_proxy_ms` is the streamer's measured first-token latency (prompt prefill
  plus first-token decode step), not a separately instrumented prefill kernel; `decode_ms_after_first_token`
  = job duration minus first-token time, and `decode_ms_per_token` uses `output_tokens - 1`.
- The fixed harness now reports correct nearest-rank P95/P99, per-emitted/per-displayed malformed
  counters, and pending-user overwrite protection. All malformed counters are zero.
- Screen-commentary pacing is technically evaluable only for `A4_STREAM_CANCEL_REPLAN` (one fresh
  displayed line from the initial screen job), but n=1 line is far too small for a pacing claim.
  A3 displays 5 screen lines but all are stale; prefetch displays 0 screen lines.
- Strict schema compliance is 0% for the 0.5B model; its output uses non-whitelisted
  speakers/kinds/reply_to tags. Parse failures are truncation/JSON-structure failures, not semantic
  quality measurements.

## Gate evaluation (honest negative result)

| Gate | Result | Evidence |
|---|---|---|
| G1 zero stale user | PASS | Stream 0 stale user vs blocking 9. |
| G2 user-reply latency | **FAIL** | Stream median 12831.5 < blocking 34284.3 and prefetch 16041.3, but stream unreplied 9 > blocking unreplied 8 (dense single-seed schedule; most user turns superseded). |
| G3 real cancel ack | PASS | 10 acks, median 77.95 ms, max 147.79 ms <= 1000 ms. |
| G4 user-reply protection | PASS | 9 protected in-flight user replies; 0 screen cancels of user replies. |
| G5 fail-closed parse | PASS | 0 malformed emitted/displayed; 10 cancel-truncated streams recorded separately. |
| G6 display pacing | PASS | Zero gaps < 250 ms; stalls reported (blocking 5, prefetch 0, stream 1). |

`all_controller_gates_passed = false`.

## Interpretation and limits

- The real CPU run confirms the corrected harness works end-to-end: zero stale streamed lines,
  bounded real cancel ack (median 78 ms), protection of in-flight user replies, and fail-closed
  malformed counting.
- It also shows the same screen-commentary starvation risk as the paired replay: only 1 fresh screen
  line displayed and most user turns superseded on this dense schedule; A3 eventually answers 2/10
  turns with 60+ s latency and stale tags.
- Single seed, 0.5B CPU model, ~5 tokens/s, 72-token cap, 10/10 event schedule: not statistically
  powered and not representative. G3 remains RESEARCHING (achieved=false); no merge/release.

## Artifacts and audit

- Scripts: `scripts/a4_g3_cpu_real_002.py`, reused fixed `scripts/a4_g3_cpu_real.py`.
- Tests: `scripts/test_a4_g3_cpu_real_002.py` (2 setup tests); full stage_a4 suite passes (44 tests).
- Pre-registration: `results/a4_g3_cpu_real_002_prereg.json`.
- Results: `results/a4_g3_cpu_real_002_results.json`.
- Raw trace: `results/a4_g3_cpu_real_002_trace.jsonl` (110 rows).
- Independent audit: `results/a4_g3_cpu_real_002_audit.json` — 85/85 trace-recomputation checks pass
  (latency/percentile/stale/gap/screen-commentary/parse/cancel metrics); GPU CU = 0, paid API = 0,
  canonical ledgers untouched, all tests pass.

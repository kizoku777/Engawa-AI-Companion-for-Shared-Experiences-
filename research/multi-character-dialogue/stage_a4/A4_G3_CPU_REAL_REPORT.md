# A4-G3-CPU-REAL-001: bounded real CPU streaming/cancel/user-protection trial (G3)

- Date: 2026-12-22 19:16–19:23 JST
- Goal: G3 軽快な発話テンポ
- Evidence label: **REAL local CPU execution of a small 0.5B instruct model; bounded smoke trial; NOT representative of Qwen3-8B/L4 or a device; G3 NOT ACHIEVED**
- Budget: **0 GPU CU, $0 paid API, 0 GPU session**. The 0.5B weights (~0.99 GB) were fetched once into the local Hugging Face cache before the trial; the trial itself ran offline on CPU. No Colab/GPU call was made.

## 1. Failure record and alternative method

- **Primary research-4 failure (cycle 4):** the agent's turn was stopped because it was not done after 1h 30m (`workflow:9f83c8307e359d346dc3389da82958c3c5592bf638815bd57d168f917e635331`, result `null`, no experiment output).
- **Retry scope:** a smaller bounded CPU-only trial — 3 policies x 1 run x 7 scheduled events (3 user messages, 4 screen changes), 28 s event horizon + 12 s drain, one real local model.
- **Alternative method:** replaced further virtual-time trace replay with a real local CPU runtime: real token streaming (`TextIteratorStreamer`), real cooperative in-flight cancellation (`StoppingCriteria` + `threading.Event`), real display-pacing ticks, real wall-clock timestamps, and separate user-epoch / screen-epoch stale tags. User-reply generations are protected from screen-change cancellation; only a newer user message may supersede them. No assumed TTFT, no assumed 0 ms cancel ack, and no synthetic reply overlay.

## 2. Model, environment and provenance

| Item | Value |
|---|---|
| Model | `Qwen/Qwen2.5-0.5B-Instruct` |
| Revision | `7ae557604adf67be50417f59c2c2f167def9a775` |
| License | `apache-2.0` |
| Weights | `model.safetensors`, 988,097,824 bytes, SHA-256 `fdf756fa7fcbe7404d5c60e26bff1a0c8b8aa1f72ced49e7dd0210fe288fb7fe` |
| Device / dtype | CPU, `float32`, CUDA unavailable, 4 torch threads |
| Decoding | greedy (`do_sample=false`), `max_new_tokens=72` |
| Stack | Python 3.15.2, torch 2.16.0+cpu, transformers 5.27.1, Windows 11 |
| RAM | 14.83 GB total; 3.52 GB available pre-run, 1.20 GB post-run |
| Run | 2026-12-22T19:21:12+09:00 to 19:23:07+09:00 (115 s including model load) |

## 3. Protocol

Schedule (seconds): 0 screen (raccoon approaches chest), 5 user, 9 screen (chest opens), 13 screen (slime appears), 17 user, 21 screen (slime blocks doorway), 25 user. Display pacing step 700 ms, min 250 ms, stall threshold 3200 ms; 20 ms scheduler tick.

Policies:
- `A3_BLOCKING`: FIFO jobs, one blocking generation, no incremental emit, no cancel, old queued results still displayed after newer events.
- `A4_PREFETCH`: one background generation, no in-flight cancel; stale in-flight work completes then is discarded; pending work is replaced by the latest event.
- `A4_STREAM_CANCEL_REPLAN`: incremental complete-JSON-event emission while generating; user interrupt cancels in-flight and starts a fresh user-reply generation; screen change cancels speculative commentary but **not** an in-flight user-reply generation; stale queued lines are dropped by separate user/screen epochs.

Pre-registration was saved before execution: `results/a4_g3_cpu_real_prereg.json`.

## 4. Real measured results

| Metric | A3_BLOCKING | A4_PREFETCH | A4_STREAM_CANCEL_REPLAN |
|---|---:|---:|---:|
| Generation jobs | 3 | 4 | 5 |
| Displayed lines | 5 | 2 | 4 |
| Replied user messages | 1/3 | 1/3 | 2/3 |
| Unreplied user messages | 2 | 2 | 1 |
| User-reply latency (ms) | 17729.85 | 11593.63 | 7821.02, 7594.83; **median 7707.93** |
| TTFT to first complete event, median ms | 10019.91 (blocking = full gen) | 9559.44 (non-stream = full gen) | **7700.01** (first-token median 1069.41) |
| Generation duration median ms | 10019.91 | 9559.44 | 8019.74 |
| Real cancel acks (ms) | none | none | 96.49, 17.74, 41.75; **median 41.75**, max 96.49 |
| Stale user-interrupt displayed lines | 5 | 0 | **0** |
| Stale screen-only displayed lines | 5 | 0 | 0 |
| Max consecutive stale-user lines | 5 | 0 | 0 |
| Discarded stale events | 0 | 4 | 1 |
| Pending jobs dropped at horizon | 4 | 0 | 0 |
| Screen events protected while user reply in flight | n/a | n/a | 3 |
| Screen events cancelling in-flight user reply | n/a | n/a | **0** |
| Display gaps (ms) | 10025.88, 713.13, 9138.71, 713.31 | 713.69 | 2056.4, 17712.96, 2099.75 |
| Gaps < 250 ms | 0 | 0 | 0 |
| Stall gaps > 3200 ms | 2 | 0 | 1 |
| Parse failures (non-cancel / cancel-truncated) | 1 / 0 | 1 / 0 | 0 / 3 |
| Strict speaker/kind/reply_to schema rate | 0% | 0% | 0% |

Notes:
- `A4_STREAM_CANCEL_REPLAN` answered user 1 in 7.82 s and user 3 in 7.59 s; user 2 was superseded by the user-3 interrupt just as its first event was being produced, so its event was discarded as stale and it counts as unreplied. This is honest stale-prevention, not a claimed reply.
- Real cooperative cancellation stopped the model at the next decode step; measured ack latency was 17.7–96.5 ms, never 0 ms. There were 3 user-interrupt cancels.
- Three parse failures in streaming were all cancel-truncated partial arrays; non-cancel parse failures were 0. For blocking/prefetch, one job per policy hit the 72-token limit and was truncated after a complete first event; the partial second event was never emitted.
- **Strict schema compliance was 0%**: the 0.5B model emitted valid JSON event objects but used speakers such as `Engawa`/`Viewer` or non-whitelisted `kind`/`reply_to` values. The parser accepts any JSON object with non-empty string `speaker`, `kind`, `text` and optional string/null `reply_to`, and reports strict compliance separately. This is a small-model quality limitation, not a latency measurement.
- A real 17.7 s display stall remains in streaming (between the user-1 reply and user-3 reply, after user-2 was superseded). Streaming/cancel removes stale lines and cuts reply latency but does not eliminate display stalls on a 0.5B CPU model generating ~6 tokens/s.

## 5. Pre-registered gates (honest outcome)

| Gate | Result | Evidence |
|---|---|---|
| G1 zero stale user | PASS | stream 0 stale-user lines vs blocking 5 |
| G2 user-reply latency | PASS | stream median 7707.93 ms < blocking 17729.85 ms and prefetch 11593.63 ms; unreplied 1 < blocking 2 |
| G3 real cancel ack | PASS | 3 real acks, median 41.75 ms, max 96.49 ms (threshold 1000 ms) |
| G4 user-reply protection | PASS | 3 screen events protected in-flight user replies; 0 screen cancels of user replies |
| G5 fail-closed parse | PASS | 0 malformed/partial events emitted; 3 cancel-truncated streams recorded |
| G6 display pacing | PASS | 0 consecutive display gaps < 250 ms in all policies; stalls reported above |

`all_controller_gates_passed = true` for this bounded real CPU smoke trial.

## 6. Interpretation and limits (G3 not achieved)

- This trial upgrades G3 evidence from **virtual-time simulation** to **real wall-clock execution with a real local model**, and confirms the architecture direction: real token streaming + real in-flight cancel + user-reply protection produced zero stale user lines, 7.71 s median user-reply latency versus 17.73 s blocking and 11.59 s non-cancelling prefetch, and 41.75 ms median real cancel ack.
- It does **not** establish G3 achievement: n = 3 user messages and 4 screen changes per policy, one run, greedy 0.5B model, single 28 s horizon, synthetic screen descriptions/prompts, 0% strict schema compliance, one unresolved 17.7 s stall, and no representative Qwen3-8B/L4, quantized runtime, real device, or naturalness/screen-fit evaluation.
- Recommended status: **G3 remains RESEARCHING (not ACHIEVED, not IMPLEMENTED as a quality win)**. Do not merge this feature branch into main and do not edit canonical ledgers from the research branch; workflow updates ledgers from the submitted result.

## 7. Next experiment

If L4/device access becomes available, run a bounded **A4-RT-REAL-002** with a representative model (Qwen3-8B/L4 or provisioned quantized CPU) using this same timestamp schema, 10–12 user messages / 10–15 screen changes and repeated seeds, plus grammar/constrained JSON decoding to fix strict schema compliance and a priority rule to avoid user-2-like near-miss supersession and long display stalls. If only CPU remains, add schema-constrained decoding and rerun 3 seeds before considering any further architecture changes; do not substitute more trace simulation for real-model validation.

## 8. Artifacts and verification

- Script: `scripts/a4_g3_cpu_real.py`
- Unit tests: `scripts/test_a4_g3_cpu_real.py` (7 tests; full stage_a4 suite 32/32 pass, 0.456 s)
- Pre-registration: `results/a4_g3_cpu_real_prereg.json`
- Results: `results/a4_g3_cpu_real_results.json`
- Event trace: `results/a4_g3_cpu_real_trace.jsonl` (55 rows)
- No canonical ledger or stage_a3 file was modified.

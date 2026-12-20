# Stage 10.6 — Compute Unit (CU) Usage & GPU Session Log

- Branch `research/stage10.6-semantic-game-distillation`. **Paid external APIs: 0.** GPU provider: Google Colab via `colab --auth adc` (account compute units, not a paid API).
- Rules followed: Stage 10.6 cap **30 CU**, keep account reserve **≥ 30 CU**; A100 preferred then L4/T4; check `colab sessions` / `usage` before acquiring; never stop or touch other sessions (concurrent `engawa-s11-lead` L4 and later `engawa-sw-cpu` CPU session were left untouched); stop own session after collecting results; if GPU unavailable do not mark teacher comparison complete (checkpoint/report instead).
- Times below are session wall-clock observations (WSL clock where `date` was used; Windows clock noted where relevant). Balances are account-level readings from `colab --auth adc usage` (update granularity ~0.05–0.23 CU).

## Timeline

| Time (2026-12-20) | Event | Active sessions / assignments | Balance (CU) | Rate (CU/h) | Stage 10.6 CU used |
|---|---|---|---|---|---|
| 14:00 | Session start; `engawa-s11-lead` holds L4 `gpu-l4-s-ut-ass1a1-9ixbx1c2inxr` | s11-lead L4 (1) | 88.13 | 2.73 | 0 |
| 15:14–15:18 | `colab new -s engawa-s10.6-lead --gpu A100`, then L4, then T4 → all `Allocation refused (precondition failed)`; s11 still active | s11-lead L4 (1) | 84.72 | 2.73 | 0 |
| 15:35:58 | s11 still active; Stage 10.6 CPU work only | s11-lead L4 (1) | 83.82 | 2.73 | 0 |
| 15:38:53 | s11 session ended (`No active sessions found on server`) | 0 | 83.82 | 0.00 | 0 |
| ~15:40–15:43 | A100 retry → `HTTP 503` capacity unavailable; L4 retry → **Session READY** `engawa-s10.6-lead` (`gpu-l4-s-ut-ass1a0-1hhveiwam6574`, L4 23.66 GB) | s10.6-lead L4 (1) | **83.59** (session start) | 2.73 | 0.00 |
| 15:45 | Probe OK (torch 2.14.1+cu130, CUDA True, L4 23.66 GB); uploads in progress | s10.6-lead L4 | 83.38 | 2.73 | ~0.21 |
| 15:50–15:55 | Upload quoting issue fixed; fixture/scripts/subsets uploaded | s10.6-lead L4 | 82.93 (15:59:38) | 2.73 | ~0.66 |
| 15:58–16:01 | Qwen3-VL-2B pilot (8 windows, 240 tokens): 0/8 valid JSON; prompt compacted + 520 tokens → pilot2 4/4 valid JSON | s10.6-lead L4 | 82.93 | 2.73 | ~0.66 |
| 16:04/16:05–16:56:22 | Qwen3-VL-2B modes C,A,B,D,E,F,G on `mode42` (42 windows; 294 generations; RUN_2B_MODES_DONE 3059.7 s) | s10.6-lead L4 | 82.70 (16:06) → 80.40 (16:56:54) | 2.73 | ~3.19 |
| 16:56:54 | Download 2B JSONs; a new **`engawa-sw-cpu`** CPU session appeared (not ours; not touched) | s10.6-lead L4 + engawa-sw-cpu CPU (2) | 80.40 | 2.81 (combined) | ~3.19 |
| 16:57–17:02 | 4B/8B/InternVL model comparison run launched on `model30` (mode C); Qwen3-VL-4B finished 30/30 (mean 8.48 s) | s10.6-lead L4 + sw-cpu | 80.17 (17:00) → 79.93 (17:04) | 2.81 | ~3.66 |
| 17:03:38–17:10:21 | Qwen3-VL-8B mode C on `model30`: 30/30 (mean 13.19 s, VRAM 17.93 GB); InternVL3-2B via generic runner: **load failed** (`Unrecognized configuration class InternVLChatConfig`); downloads (8B JSON, error JSON) | s10.6-lead L4 + sw-cpu | 79.93 (17:04) → 79.69 (17:12:49) | 2.81 | ~3.90 |
| 17:10:21–17:12:00 | Dedicated InternVL3-2B pilot (`AutoModel`, trust_remote_code, with/without `device_map`): **load failed** (`'InternVLChatModel' object has no attribute 'all_tied_weights_keys'` in transformers 5.24.1); no records | s10.6-lead L4 + sw-cpu | 79.69 | 2.81 | ~3.90 |
| **17:12:39** | **Stopped own session** `colab --auth adc stop -s engawa-s10.6-lead` → `Session terminated.`; verified sessions/usage at 17:12:49 | only `engawa-sw-cpu` (CPU, not ours; untouched) | **79.69** | 0.08 | **3.90** |

## Final accounting

- **Stage 10.6 GPU sessions created: 1** (L4 `engawa-s10.6-lead`; 0 A100/T4 sessions). No other session was stopped or modified.
- **Session start balance:** 83.59 CU (L4 READY ~15:41). **Final account balance:** **79.69 CU** at 17:12:49 after stopping our session (reserve ≥ 30 CU respected by a wide margin: 79.69 CU).
- **Stage 10.6 CU used (account delta from session READY to final reading):** **83.59 − 79.69 = 3.90 CU** — far below the **30 CU cap** (L4 list rate 2.73 CU/h × ~1.53 h active ≈ 4.1 CU nominal; `colab usage` balances update in ~0.05–0.25 CU steps, so the account delta is the measured figure). The account delta includes small usage from the concurrent non-Stage-10.6 `engawa-sw-cpu` CPU session (appeared ~16:56; combined rate 2.81 vs 2.73 CU/h ≈ +0.08 CU/h; over ~0.3 h ≈ 0.02 CU). Even attributing the entire delta to Stage 10.6 gives 3.90 CU ≪ 30 CU.
- **Session stop verified:** `colab --auth adc sessions` after stop listed only `engawa-sw-cpu` (CPU; not ours, untouched); our L4 session `engawa-s10.6-lead` / `gpu-l4-s-ut-ass1a0-1hhveiwam6574` no longer active. `colab --auth adc stop --all` was never used.
- **Earlier Stage 10.6 usage before L4 READY:** 0 CU (no session existed; all A100/L4/T4 requests were refused while `engawa-s11-lead` was active).
- **Colab JSONL checkpoints** (`/content/s106/ckpt/<tag>_<mode>.jsonl`) lived in the session VM only; consolidated per-(model, mode) JSONs were downloaded into `results/teacher_v2_*.json` before stopping. If a rerun is needed, the runner resumes from those JSONL checkpoints (re-upload not required for completed consolidated files).
- **No paid external API was called at any point (0 calls, $0).**

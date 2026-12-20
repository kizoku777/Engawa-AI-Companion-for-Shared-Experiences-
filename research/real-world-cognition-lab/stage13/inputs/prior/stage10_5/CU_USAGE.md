# Stage 10.5 — Compute Unit (CU) Usage & GPU Acquisition Report

- Branch: `research/stage10.5-game-teacher-distillation`; worktree `C:\Users\junca\AppData\Local\Temp\opencode\stage10.5-game-teacher-distillation`.
- Budget brief: GPU max **24 CU**, shared reserve **min 20 CU**, **A100 preferred** (L4 fallback); if Stage 11 ran concurrently, do not interfere with the existing session and proceed on CPU; stop own GPU session after commit/push; no paid API.

## 1. GPU acquired

**None — no GPU session was created or acquired.**

| Local time (2026-12-20) | Action | Result |
|---|---|---|
| 14:00:40 | `colab --auth adc sessions` / `usage` | Concurrent session `engawa-s11-lead` active (`gpu-l4-s-ut-ass1a1-9ixbx1c2inxr`, L4, Standard/GPU); balance **88.13 CU**, rate 2.73 CU/hr, active assignments 1. Stage 10.5 did not stop or touch it. |
| ~14:31–14:36 | status checks | `engawa-s11-lead` still active; balance 86.31 CU (14:39) / 86.08 CU (14:45). |
| **14:45** | **`colab --auth adc new -s engawa-s10.5-lead --gpu A100`** | **`Allocation refused (precondition failed)`** — existing L4 session active; no session created. |
| 14:49 | `sessions` / `usage` | Only `engawa-s11-lead` active; balance 86.08 CU; Stage 10.5 sessions: none. |
| 14:53:21 (final check) | `sessions` / `usage` | Only `engawa-s11-lead` active (`gpu-l4-s-ut-ass1a1-9ixbx1c2inxr`, L4); balance **85.85 CU** (decreasing solely from the other session at 2.73 CU/hr); Stage 10.5 own sessions: **0** — nothing to stop. |

- The Stage 10 experience (same day) was that A100/L4/T4 requests all returned `Allocation refused (precondition failed)` while `engawa-s11-lead` was active; Stage 10.5 confirmed A100 refusal again and did not interfere with the other session.
- **CU consumed by Stage 10.5: 0.00 CU.** Shared balance stayed far above the 20 CU reserve (≈86 CU); no GPU rate applied to Stage 10.5.
- **Own GPU sessions to stop: none.**

## 2. Work performed locally on CPU (0 CU)

- Windows 11, Python 3.15.2: `torch 2.16.0+cpu`, `scikit-learn`, `numpy`, `scipy`, `opencv-python-headless`, `Pillow`, `imageio-ffmpeg`, `winocr` (Windows OCR English only), plus temporary WSL2 native Python 3.14 venv `/home/sou/s105env` with `onnxruntime 1.32.0`, `numpy`, `onnx`, `rapidocr_onnxruntime`, `opencv-python-headless`, `pillow` for RapidOCR HUD/kill-feed timelines on four FPS videos. No Colab/cloud GPU or paid API involved.
- Phase 1 resolution/FPS ablation: 16 raw videos, 4 resolutions × 1/2/5/10 fps feature streams (from 10 fps 960×540 decode), 1,245-frame × 5-setting OCR sweep; elapsed ~358 s on final run (feature checkpoints reused).
- Phase 2: RapidOCR timelines (openarena 179 s, xonotic 250 s, redeclipse 387 s, anarch 152 s; also Red Eclipse HUD-crop health timeline 181 s), sheet generation, semantic dataset build, 146 evidence thumbnails (90 s), low-res 2 fps sequence extraction (9 videos, ~80 s).
- Phase 3/4/5 CPU work: semantic feature/eval (~2 min + cached), ROI/consult probes (<30 s), teacher fixture build (258 windows, ~30 s), tests, docs.
- Teacher GPU runs (Qwen3-VL-2B/4B/8B, DINOv2) were **not executed** due to no GPU session; local RAM (14.8 GB) / CPU (6 cores) could not run 4B/8B CPU comparisons within any reasonable time, and 2B CPU inference would not provide a representative GPU/VRAM/latency comparison.

## 3. Consequences of no GPU (disclosed, not hidden)

| Planned GPU item | Status |
|---|---|
| Qwen3-VL-2B/4B/8B teacher comparison (latency, VRAM, JSON schema, detection/event-type/abstention/win-loss errors) | **NOT_EXECUTED_GPU_BLOCKED** (`TEACHER_COMPARISON.csv`; fixture `fixtures/teacher_windows.npz` ready). |
| Optional DINOv2-small / larger VLM comparison | NOT_EXECUTED. |
| Selective teacher distillation & student adoption | **Not performed** (teacher superiority never established; CPU probes also below baselines and rejected). |
| A100/L4 pilot CU accounting | Not applicable (0 CU). |

## 4. Compliance statement

- GPU cap 24 CU / reserve 20 CU: respected trivially (0 CU spent).
- Existing `engawa-s11-lead` session never stopped, paused, modified, or used.
- Paid external LLM/VLM API calls: **0**.
- No own GPU session running at end; **no GPU acquired to report except refusal evidence above**.

# Stage 10 Compute Unit (CU) Usage

- Branch: `research/stage10-game-understanding` (worktree `C:\Users\junca\AppData\Local\Temp\opencode\stage10-game-understanding`).
- Budget brief: **max 24 CU**, keep **min 20 CU shared reserve**, A100 preferred / L4 fallback, first pilot **≤3 CU**, judge the main experiment after the pilot, **no paid external LLM API**.
- Result: **0.00 CU consumed by Stage 10; no GPU session was ever created by Stage 10; no paid API was called.**

## 1. Allocation attempts (all refused before creation)

| Time (local, 2026-12-20) | Command | Result |
|---|---|---|
| ~13:15 | `colab --auth adc new -s engawa-s10-lead --gpu A100` | `Allocation refused (precondition failed)` |
| ~13:16 | `colab --auth adc new -s engawa-s10-lead --gpu L4` | `Allocation refused (precondition failed)` |
| ~13:17 | `colab --auth adc new -s engawa-s10-lead --gpu T4` | `Allocation refused (precondition failed)` |
| 13:24, 13:29, 13:34, 13:39, 13:48 | `colab --auth adc sessions` / `usage` | One concurrent session is active: `engawa-s11-lead` (`gpu-l4-s-ut-ass1a1-9ixbx1c2inxr`, L4, Standard/GPU). Stage 10 did **not** stop, modify or use that session. |

Observed shared balance while the other session ran:

| Check | Balance (CU) | Usage rate | Active assignments |
|---|---|---|---|
| initial check | 90.09 | — | 1 |
| mid | 89.72 | 2.73 CU/hr | 1 |
| 13:24 | 89.27 | 2.73 CU/hr | 1 |
| 13:34 | 89.27 | 2.73 CU/hr | 1 |
| 13:39 | 89.27 | 2.73 CU/hr | 1 |
| 13:48 (final check) | 88.82 | 2.73 CU/hr | 1 (only `engawa-s11-lead`, L4) |

The balance decreases only because of the pre-existing `engawa-s11-lead` session (L4 ≈ 2.73 CU/hr). Stage 10 has no session to stop at handoff. (Balance deltas are caused by the other session, not by Stage 10; Stage 10 created no session.)

## 2. What was therefore run on local CPU (0 CU)

- Windows 11, Python 3.15.2, `torch 2.16.0+cpu`, `onnx 1.24.0`, `onnxconverter-common`, `opencv-python-headless`, `scikit-learn`, `scipy`, `Pillow`, `pytesseract` (no binary), `winocr` (Windows OCR, English pack).
- WSL2 Linux Python 3.14.4 with a locally created venv (`/tmp/ortenv`, **not** a Colab GPU session) holding `onnxruntime 1.32.0` + `numpy 2.5.5` for Phase 6 CPU ONNX Runtime quantization and latency measurement.
- Local CPU core run: GameUI-Net 5 epochs (~4.3 min training + ~2.5 min feature/model/export work); temporal/importance/async/long-run pipeline also on CPU.
- Wall-clock only; no compute units billed.

## 3. Consequences of the GPU allocation block (disclosed, not hidden)

| Planned item | Status | Where recorded |
|---|---|---|
| Qwen3-VL-4B / 2B (and optional 8B) teacher comparison | **Not executed** — needs GPU VRAM; no session could be created; local env also lacks `transformers` (core log records `ModuleNotFoundError` on the default teacher ids). Teacher subset fixture (54 synthetic + 16 natural windows) saved for reproducible GPU runs; Stage 9's Qwen3-VL numbers are cited separately and not relabelled as Stage 10 measurements. | `TEACHER_COMPARISON.csv`, `FINAL_REPORT.md` |
| DINOv2-small teacher comparison (`S10_DINO=1`) | **Not executed** (`transformers`/weights unavailable locally; `S10_DINO=0`). | `TEACHER_COMPARISON.csv` |
| Teacher distillation (only if teacher beats lightweight/rules) | **Not run** — precondition not established; consistent with "distill only where teacher beats rules". | `FINAL_REPORT.md`, `PHASE14_FEATURE_MAPPING.md` |
| GPU FP16 training / latency | Not run; GameUI-Net trained FP32 on CPU; ONNX FP32/FP16/dynamic-INT8/static-INT8 produced locally and benchmarked with CPU ORT. | `results/ort_bench.json`, `MODEL_COMPARISON.csv` |
| Emulator/real-device Motorola edge 40 validation | **Not executed** (no device/emulator run in Stage 10; CPU proxy only). | `ANDROID_INTEGRATION_HANDOFF.md`, `FAILURE_ANALYSIS.md` |

## 4. Compliance statement

- Own GPU sessions created: **0**; own GPU sessions running at end: **0** (nothing to stop).
- Other session `engawa-s11-lead` left untouched.
- Paid external LLM/VLM API calls: **0**; no image/video/text sent to any paid service.
- Stage 10 stayed within the 24 CU cap and 20 CU reserve trivially (0 CU spent; shared balance remained ≥ 89 CU).

# Stage 10 — Android Integration Handoff (Motorola edge 40 target; Phase 6–7)

- Status: **research handoff only**. No product code was changed; no Android device/emulator/APK was built or run in Stage 10. All latency numbers below are **local CPU proxies**, not Motorola edge 40 measurements.
- Branch: `research/stage10-game-understanding` @ base `a30a2b8`; outputs under `research/real-world-cognition-lab/stage10/`.

## 1. Candidate models and sizes (budget: ideally ≤10 MB total)

| Artifact | Format / variant | Params | Bytes (≈MB) | Notes |
|---|---|---|---|---|
| `weights/gameui_net_fp32.pt` | PyTorch FP32 | 484,366 | 1,967,641 (1.97 MB) | trained 5 epochs CPU on synthetic clips only |
| `weights/gameui_net_fp32.onnx` | ONNX FP32 opset 17 | 484,366 | 1,937,588 (1.94 MB) | ONNX checker OK; exact parity with torch |
| `weights/gameui_net_fp16.onnx` | ONNX FP16 (I/O kept FP32) | 484,366 | 972,113 (0.97 MB) | parity cls 0.00396 / imp 0.00631 logits |
| `weights/gameui_net_dyn_int8.onnx` | ONNX dynamic INT8 weights (QInt8) | 484,366 | 508,154 (0.51 MB) | logits parity cls .1462 / imp .2633; probability shifts small (below) |
| `weights/gameui_net_static_int8.onnx` | ONNX static QDQ INT8 (48-window calibration) | 484,366 | 521,239 (0.52 MB) | **recommended device candidate** size/perf; logits parity cls .1231 / imp 1.9535 but post-sigmoid metrics identical on fixture |
| `weights/temporal_tcn.pt` | PyTorch TCN (FP32) | 39,514 | 163,613 (0.16 MB) | not yet exported to ONNX/TFLite |
| `weights/temporal_gru.pt` | PyTorch GRU (FP32) | 12,746 | 55,317 (0.05 MB) | not yet exported |
| **Combined candidate (G static INT8 + TCN)** | ONNX/PT | ~524k | **≈0.68 MB** | well under 10 MB; all G variants + both temporal ≈ 4.3 MB |

TFLite conversion / LiteRT / NNAPI / XNNPACK / pure-Java inference were **not executed** (no Android toolchain/device run); ONNX Runtime is the tested CPU runtime path. `onnxruntime` mobile package or a later TFLite conversion should be benchmarked on the device before choosing the final runtime.

## 2. Measured CPU latency proxies (single-thread)

**ONNX Runtime 1.32.0 CPUExecutionProvider** on WSL2 Linux x86_64, `intra_op_num_threads=1`, 300 timed single-sample runs on 96 fixture windows (`results/ort_bench.json`):

| Variant | p50 ms | p95 ms | Mean ms | Parity vs torch FP32 (logits, max abs) | Post-t=8 fixture predictions (54 windows) |
|---|---|---|---|---|---|
| ONNX FP32 | 2.910 | **3.284** | 2.958 | cls 0.0 / imp 0.0 / aux 0.0 | argmax acc .9444, macro-F1 .9259, imp-head acc 1.0, AUROC 1.0, pre-frame positive rate 0.0 |
| ONNX FP16 | 2.937 | **3.245** | 2.977 | cls .00396 / imp .00631 / aux .00613 | same metrics; argmax agreement with FP32 1.0 |
| ONNX dynamic INT8 | 2.644 | **3.221** | 2.724 | cls .1462 / imp .2633 / aux .1750 | same metrics; argmax agreement 1.0; prob mean abs diff .00333 |
| ONNX static INT8 | 2.404 | **2.891** | 2.478 | cls .1231 / imp 1.9535 / aux .4896 | same metrics; argmax agreement 1.0; prob mean abs diff .00325; imp prob max abs diff .00054 |

- All four variants stay under the **10 ms CPU-proxy p95 target** on x86_64 with 1 thread. Quantization did not change predictions on the 54-window synthetic fixture (logits parity looks large only for static INT8 importance logit 1.95 because sigmoid saturates at the extremes; the probability difference is ≤0.00054).
- PyTorch CPU FP32 single-thread p95: **6.429 ms** (`results/export_bench.json`) — 7.877 ms in the core run's quant block (different load/thread state). Feature extractor (A/B/F numpy+cv2) **6.684 ms/frame** on real frames. Windows OCR (`winocr`, English) **15.41 ms/frame** on synthetic frames (Tesseract/RapidOCR/Paddle/ML Kit not timed on device).
- **Do not claim device p95 ≤10 ms until measured on Motorola edge 40**; x86_64 desktop-class CPU is not a phone. Expected risks: ARM big.LITTLE scheduling, thermal throttling, MediaProjection frame copy, Android bitmap conversion, Kotlin/Java bridge overhead, ORT mobile NNAPI/XNNPACK behavior, background restrictions.

## 3. Fixed vs change-driven / adaptive ROI / async OCR

`results/async_results.json` (virtual 60 s stream arithmetic using measured local components; NOT real-time Android):

| Policy | Frames/s | CNN calls/s | OCR calls/min | Compute ms/min (static INT8) | Fraction of wall |
|---|---|---|---|---|---|
| fixed 2 fps + all OCR | 2.0 | 2.0 | 30 | 1,611.3 | 2.69% |
| fixed 5 fps scaled | 5.0 | 5.0 | 60 | 3,797.1 | 6.33% |
| change-driven 2 fps | 2.0 | 0.5 | 12 | 1,073.7 | 1.79% |
| **change-driven + adaptive ROI + async OCR** | 2.0 | 0.25 | 4 | **907.1** | **1.51%** |

Recommended cascade:
1. **Frame source:** MediaProjection virtual display (existing product privacy/consent gate), downscale to ≤160×90 for cheap features; keep native-resolution HUD ROI crop only for OCR when triggered. Observe/react only — **no Accessibility/input injection, no autoplay, no game control**.
2. **Tier 0 (every captured frame, 2–5 fps):** A frame diff + B ScreenChangeAnalyzer port + F relative HUD-region features (numpy/Java; ~6.7 ms/frame local proxy).
3. **Tier 1 (change-triggered, ~0.25–0.5 calls/s):** GameUI-Net static INT8 ONNX (or converted TFLite) on the 7-channel (cur, prev, diff) input → event/important/aux probabilities; ring buffer for temporal features.
4. **Tier 2 (temporal, every 0.5–1 s or on event onset):** state machine or 5 s window/TCN over last 5–60 s; cooldown/dedup in runtime; per-label thresholds calibrated.
5. **Tier 3 (async OCR, 4–12 calls/min on HUD ROI or after visual change):** **one OCR engine only.** If product keeps ML Kit Text Recognition, feed its text into the Stage 10 `ocr_rule_features` adapter and do **not** bundle Tesseract/Paddle/RapidOCR as a second always-on engine. If switching, use a single Apache-2.0 multi-script engine (e.g., RapidOCR/PP-OCR or PaddleOCR mobile models) with JP/ZH/EN models. Avoid duplicate constant ML Kit + new OCR.
6. **Importance + Phase 14:** score with `importance.score_event`-equivalent Kotlin logic (9 signals + evidence/unknown); map to `SpontaneousSpeechGate.Features` (22 floats), `EmbodiedReactionScheduler` hint proposal, `OccAppraisal.Input`. Phase 14 runtime owns final gate decision, 5 s game cooldown, dedup, speaker/user-speaking flags, budgets.

## 4. Android integration contract (feature/response)

- Input: opaque frame buffer only; no raw screenshot persistence by default; privacy filtering before scoring; do not log OCR text or raw HUD numbers.
- Output per event: `{event_type, state: observed|inferred|unknown, evidence[], confidence, importance, novelty, urgency, surprise, uncertainty, success, failure, comeback, repeated_attempt}` plus 22-float gate vector (schema in `PHASE14_FEATURE_MAPPING.md`).
- Rejection: if `unknown` or confidence below calibrated threshold or temporal persistence fails → emit `IGNORE` / `NONE` hint, `outcome_known=false`; never assert win/loss/comeback without explicit event evidence; keep severe-state claims extremely conservative (in synthetic tests G/H had 0 terminal misses/flips, but real-game accuracy is unverified).
- Flags: Stage 10 integration must sit behind the existing opt-in companion features; no default-on or release-behavior change.

## 5. What remains before product adoption (blocking gaps)

1. **Real-device benchmark** on Motorola edge 40 (CPU/GPU/NNAPI/XNNPACK, thermal, memory, p95 latency, battery) — not done.
2. **TFLite/LiteRT conversion and pure-Java option comparison** — not done; ONNX path only was benchmarked on x86_64.
3. **Human-labelled real-game validation** for AUROC/recall/precision/severe-state errors; current natural labels are OCR-number-change proxies and held-out AUROC is .64 (H) / .68 (A) vs .80 target. Do not enable user-visible event claims based on synthetic results.
4. **Multi-script OCR** (JP/ZH/EN) at device resolution; local run had English-only `winocr` with 4.5% non-empty text.
5. **Temporal uncertainty/abstention calibration** (OOD uncertain rate 0–2.2% on synthetic OOD is too weak) and TCN/GRU ONNX export if chosen over state machine.
6. **GPU teacher comparison/distillation** (Qwen3-VL/DINOv2) — blocked by concurrent GPU session; fixture and scripts ready.
7. **QA across games/titles with fixed coordinates forbidden:** any future HUD ROI uses relative regions; keep game-title holdout evaluation.

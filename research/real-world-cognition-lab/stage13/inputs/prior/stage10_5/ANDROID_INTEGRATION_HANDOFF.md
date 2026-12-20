# Stage 10.5 — Android Integration Handoff (Motorola edge 40 target)

- Branch `research/stage10.5-game-teacher-distillation` (base `49ce508`). **Research handoff only**: no Android device/emulator, APK, TFLite/LiteRT, or instrumentation was run; no product code was modified. No new model was adopted in Stage 10.5 (see `DISTILLATION_REPORT.md`, `FAILURE_ANALYSIS.md`).
- Target remains Motorola edge 40; candidate total budget ideally **≤10 MB**.

## 1. What Stage 10.5 adds to the integration design

### 1.1 Resolution / FPS split (Phase 1 measured)

`RESOLUTION_FPS_ABLATION.csv` (16 public videos; 13 videos / 1,037 one-second proxy windows; automatic OCR-number proxy labels, not human GT; WinOCR English-only):

| Role | Setting | Evidence | Latency proxy (local CPU) |
|---|---|---|---|
| **Low-res visual features (A/B/F)** | **160×90 or 320×180, 2–5 fps** | AUROC vs proxy at 160×90: A .687@1fps → .701@5fps → .709@10fps; F .574 → .653 → .669; 320×180 nearly identical; 640×360/960×540 give ≤ .01 AUROC gain but 10.1/25.8 ms p50 vs 1.7/2.8 ms. B (SCA) degrades with higher FPS (.587→.534). | p50 1.73 ms / 2.81 ms (p95 3.82 / 5.26 ms); 160×90@2fps uncompressed 5.2 MB/min (vs 960×540@10fps 933 MB/min) |
| **HUD/OCR ROI** | **Native-resolution relative ROI (top 28% + bottom 36%, capped ~1920 wide) or 960×540**, only when triggered/async | WinOCR non-empty text 5.7% (160×90) → 52.0% (960×540) → **64.4%** (native ROI); digit frames 2.25% → 30.3% → **50.9%**; numeric-change proxy AUROC .489 → **.706** (960×540) / .683 (native ROI, positive detect .718 vs .571, false-alarm .363 vs .166). | OCR p50 140 ms (960×540) / 155 ms (native ROI), p95 332 / 448 ms under 6-way loaded local CPU (winocr; not ML Kit/device) |

**Recommended pipeline:** cheap low-res feature loop at 2–5 fps on downscaled frames (no full-res CNN over all frames) → change/HUD-gated or periodic async OCR on a high-resolution relative HUD ROI crop; keep game-specific coordinates out; use OCR text/digit changes as features for the Phase 14 evidence layer. Do not run a second OCR engine in parallel with ML Kit.

### 1.2 OCR engine policy (one engine per cadence)

- Stage 10.5 measured **WinOCR** only because Tesseract could not be installed locally (admin) and it is built into Windows; results prove resolution matters, not that WinOCR is the device engine. **WinOCR is not an Android component.**
- If the product keeps **Google ML Kit Text Recognition** (existing path): feed its recognized text/blocks on the native-resolution HUD ROI into the `ocr_rule_features`-style adapter; do **not** bundle Tesseract/RapidOCR/PaddleOCR simultaneously at constant cadence. ML Kit script coverage (Latin/Japanese/Chinese etc.) must be verified on the target device.
- If switching to an Apache-2.0 engine: use a **single** ONNX/mobile multi-script engine (RapidOCR/PP-OCR or PaddleOCR mobile models; Tesseract with jpn/chi_sim/eng traineddata). Stage 10.5 used RapidOCR in a WSL CPU venv only for offline annotation timelines; it was **not** benchmarked for device size/latency.
- **Do not claim JP/ZH OCR is solved**: Stage 10.5's OCR sweeps are English-only WinOCR; CJK recognition is unverified.

## 2. Model budget (unchanged candidates; no new model adopted)

| Candidate | Params | Size | CPU proxy p95 | Status |
|---|---|---|---|---|
| GameUI-Net G (ONNX FP32) | 484,366 | 1,937,588 B (1.94 MB) | 3.284 ms (ORT 1.32, x86_64, 1 thread; Stage 10) | not production-ready on real semantic windows (held-out AUROC .536; event-type 0%) |
| GameUI-Net G (ONNX FP16) | 484,366 | 972,113 B (0.97 MB) | 3.245 ms | same accuracy caveat |
| GameUI-Net G (dynamic INT8) | 484,366 | 508,154 B (0.51 MB) | 3.221 ms | same |
| GameUI-Net G (static INT8) | 484,366 | 521,239 B (0.52 MB) | 2.891 ms | same; quantization preserved FP32 predictions on Stage 10 fixture |
| Temporal TCN / GRU | 39,514 / 12,746 | 0.164 MB / 0.055 MB | not benchmarked | synthetic only; TCN/GRU severe false-assertion issues (Stage 10) |
| **Combined G static INT8 + TCN** | — | **≈0.68 MB** | — | well below 10 MB; accuracy not sufficient to enable user-facing claims |
| Any Stage 10.5 student | — | — | — | **none adopted** (LR probe .582 AUROC, ROI selector .621, gate .485–.719; see `DISTILLATION_REPORT.md`) |

No TFLite/LiteRT conversion, NNAPI/XNNPACK, or pure-Java option was benchmarked in Stage 10 or 10.5; ORT CPU numbers are desktop x86_64 proxies, **not Motorola edge 40 measurements**.

## 3. Recommended on-device cascade (research-grade, gated)

1. **Frame source:** MediaProjection virtual display under existing consent/privacy controls; downscale to 160×90 for features; keep native frame/ROI only transiently in memory; no screenshot persistence by default; no input-control APIs.
2. **Tier 0 (2–5 fps):** A frame-diff + B ScreenChangeAnalyzer port + F relative HUD-region features. Trigger Tier 1/2 on change or at a slow heartbeat. Measured proxy: 160×90 1.73 ms p50, 320×180 2.81 ms p50 per feature pass (local CPU).
3. **Tier 1 (change-triggered / event candidates):** existing lightweight GameUI-Net static INT8 (or future validated student) on 160×90 7-ch input; records probabilities/entropy.
4. **Tier 2 (async OCR):** crop relative HUD bands from the current native/high-res frame (top 28% + bottom 36% or equivalent border regions, **no game-specific coordinates**); run **one** OCR engine (ML Kit adapter or single Apache-2.0 engine) asynchronously; use digit-token changes + EN/JA/ZH cue keywords; do not block the feature loop.
5. **Important fixtures to avoid over-trusting OCR skipping:** low-res features predict high-res OCR informativeness with only AUROC .621 (HGB); at 10% OCR calls they miss ~65–70% of informative frames. Keep OCR cadence at a modest floor (e.g., 4–12 calls/min) or trigger on both visual change and periodic schedule; do not prune OCR to top-10% frames in production.
6. **Event/importance layer:** continue Stage 10's 9-signal importance + evidence/unknown gating → Phase 14 `SpontaneousSpeechGate.Features` (22 floats), `EmbodiedReactionScheduler` hints, `OccAppraisal.Input`. **Since Stage 10.5 semantic event detection/event-type models miss all targets, keep user-visible event assertions OFF / SHADOW-only** until human-labelled validation; `unknown`/low confidence must yield no assertion.
7. **Cloud consultation:** no automatic paid DeepSeek call; consultation-necessity proxy was not validated (best AUROC .719 from raw frame-diff, G .485). If ever wired, require explicit user opt-in/budget caps and use evidence bundles (no raw frames/text logs beyond minimal opaque evidence IDs).

## 4. Open items before product adoption

- GPU teacher comparison + selective distillation (blocked; no GPU session); teacher fixture and runner ready.
- Human-adjudicated semantic real-game dataset (current 146 events below 200–500 target, analyst/OCR-assisted, not human GT).
- Multi-script OCR engine evaluation on native HUD ROI + ML Kit adapter integration.
- Motorola edge 40 device benchmark (ORT/TFLite/LiteRT/NNAPI, thermal, battery, MediaProjection overhead) and TFLite/pure-Java comparison.
- Per-title threshold calibration/abstention; event-type classification (currently 0–10% accuracy); severe/important-event precision.
- Real-time Android integration tests (15/30/60 min) with live screen capture (Stage 10 only ran virtual synthetic time).

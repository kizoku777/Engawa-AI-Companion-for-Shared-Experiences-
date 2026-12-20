# Stage 10.6 — Android Integration Handoff (Motorola edge 40 target)

- Branch `research/stage10.6-semantic-game-distillation` (base `cef05dd`). **Research handoff only**: no APK/product integration, no Android emulator/device run, no TFLite/LiteRT/Java benchmark. No product code modified; no new Stage 10.6 model adopted (see `DISTILLATION_REPORT.md`, `FINAL_REPORT.md`).
- Budget goals: **new models total ≤ 5 MB**, normal-inference **p95 ≤ 10 ms host proxy** (distinct from real device), bounded memory, RuntimeBudget-compatible, new inference stops on SEVERE, no duplicate OCR/event emission, fallback to existing recognition, FP32/FP16/INT8 comparison.

## 1. Candidate inventory & size budget (no new adopted model)

| Candidate | Format | Params | Size | Host CPU proxy p95 | Status |
|---|---|---|---|---|---|
| GameUI-Net G | ONNX FP32 | 484,366 | 1,937,588 B (1.94 MB) | 3.284 ms (ORT 1.32, x86_64 WSL, 1 thread, Stage 10) | existing baseline; semantic accuracy below target; not approved for claims |
| GameUI-Net G | ONNX FP16 | 484,366 | 972,113 B (0.97 MB) | 3.245 ms | same caveat |
| GameUI-Net G | dynamic INT8 | 484,366 | 508,154 B (0.51 MB) | 3.221 ms | same |
| GameUI-Net G | static QDQ INT8 (48-window calib) | 484,366 | 521,239 B (0.52 MB) | **2.891 ms** | recommended smallest G if ever enabled; post-sigmoid predictions unchanged on Stage 10 fixture |
| Temporal TCN / GRU | PyTorch FP32 | 39,514 / 12,746 | 0.164 / 0.055 MB | not benchmarked | Stage 10 synthetic-only; severe false-assertion rates .56/.90; not adopted |
| **Combined G static INT8 + TCN** | — | ~524k | **≈0.68 MB** | — | fits ≤5 MB, but accuracy insufficient |
| Stage 10.6 tabular students (in `MODEL_COMPARISON.csv`) | sklearn decision tree / HGB / MLP(32,16) / logistic | ≤~1k | <0.1 MB | not benchmarked (feature pipeline is microseconds–ms) | **rejected** (do not beat A/OCR baselines on val; see `DISTILLATION_REPORT.md`) |
| DINOv2-small feature teacher | PyTorch ViT-S | 22.06M | ~88 MB fp32 conceptual | 228.8 ms/image CPU | teacher only, **not shippable** (>5 MB; CPU slow); weights not committed |
| SigLIP2-base feature teacher | PyTorch ViT + text tower | 375.19M | ~1.5 GB safetensors fp32 | 319.2 ms/image CPU | teacher only, **not shippable** |
| DINOv3 / InternVideo2 / VideoMAE | — | — | — | — | gated/custom or non-commercial; not used |

**VLM teachers (Qwen3-VL-2B/4B/8B, InternVL3 2B/8B) are server/GPU teachers only** — never on device; any distilled student must be small (<5 MB total) and validated on human-labelled real semantic data before adoption. Current Stage 10.6 has **no new model meeting that bar**.

## 2. FP32 / FP16 / INT8 comparison (measured where available)

- Stage 10 ORT CPU proxy (single thread, 96 fixture windows): FP32 3.284 ms p95 / 1.94 MB; FP16 3.245 ms / 0.97 MB; dynamic INT8 3.221 ms / 0.51 MB; static INT8 2.891 ms / 0.52 MB. Post-sigmoid outputs on the 54 synthetic windows identical to FP32 (argmax agreement 1.0; prob mean abs diff .0033; imp head diff max 0.00054). **These are x86_64 CPU proxies, not Motorola edge 40 measurements; real FP16 may be slower on CPU without FP16 SIMD.**
- No new Stage 10.6 model was trained/adopted, so no new FP32/FP16/INT8 benchmark exists; TFLite/LiteRT/NNAPI/XNNPACK/pure-Java remain unmeasured.
- If a future student is approved: export ONNX/TFLite, quantize static INT8 with representative calibration windows, verify pre/post sigmoid parity on held-out titles, and benchmark on Motorola edge 40 (thermal, battery, MediaProjection overhead) before enabling.

## 3. Recommended 5-layer on-device cascade (research-grade, gated)

1. **Layer 1 — low-res constant observation:** 160×90 RGB (or 320×180 if budget allows) at 2–5 fps; compute A frame diff, B ScreenChangeAnalyzer port, F relative HUD-region score (Stage 10.5 p50 1.73 ms / 2.81 ms; p95 3.82 / 5.26 ms on host CPU). No full-res CNN on every frame (960×540 features cost 25.8 ms p50 with no AUROC gain).
2. **Layer 2 — change/HUD/ROI candidate trigger:** relative HUD bands (top 28% + bottom 36%, no game-specific coordinates) + motion/change scores. Stage 10.6 shows aggressive triggering budgets are unreliable (top-20% trigger catches only 12.8% of final_test positives / 34.8% analyst positives; negative leak 6.7%), so use a **conservative floor** rather than aggressive skipping.
3. **Layer 3 — async OCR on triggered candidates:** one OCR engine only (existing ML Kit Text Recognition adapter, or a single Apache-2.0 engine such as RapidOCR/PaddleOCR mobile models with JP/ZH/EN, or Tesseract with jpn/chi_sim/eng). Native-resolution relative HUD ROI; cadence floor ~4–12 calls/min. Stage 10.5/10.6 measured: WinOCR EN-only non-empty 5.7% (160×90) → 64.4% (native ROI), digits 2.25% → 50.9%; RapidOCR synthetic ZH 87.3% contains, EN 77.8%, **JA only 17.8% (JA model missing — must add/verify)**. Do not duplicate ML Kit + second OCR engine at constant cadence.
4. **Layer 4 — lightweight temporal/state machine + abstention:** structured event state (time, type, subject, observed/inferred, confidence, uncertainty, importance, causal candidates, relation to previous ≤20 s, evidence IDs). Stage 10.6 cascade layer4 (2-of-3 persistence + abstain) reduced FP/min vs Stage 10 baseline in virtual synthetic streams (0.175–0.183 vs 0.20–0.267) but **recall fell to .237–.242 vs .650–.653** and missed speak-worthy events 88–680; abstention calibration failed to find val precision≥.8 threshold. Therefore keep Stage 10 state machine/5 s window model as baseline until better labels/teacher win; do not adopt strict cascade for user-facing claims. Event dedup: `(event_type, time bucket, evidence hash)` + cooldown (2–5 s) suppresses duplicate OCR/visual firings.
5. **Layer 5 — mock cloud consultation proposal:** rule-based proposals only when high-confidence/important AND uncertain/terminal; Stage 10.6 cascade mock proposed 0.67/min (80 proposals/120 min), 0 unnecessary detected by rule, mock token reduction ~180× vs naive 2fps VLM polling (116,000 vs 20,880,000 tokens/120 min proxy), **0 real API calls**. On real semantic windows, rule proposed 6/93 final_test windows (1/6 on a negative → 16.7% unnecessary) with 15.5× token reduction. Any real cloud call requires explicit user consent, budget cap, privacy filtering and opt-in; none implemented.

## 4. RuntimeBudget / safety / fallback contract

- **RuntimeBudget (`dev.muse.plus.RuntimeBudget`)**: `Tier {FULL, LIGHT, MODERATE, SEVERE}`, `Outputs(tier, observationPaused, ocrStaticReuse, yamnetIntervalMs, asrMode, ...)`. Stage 10.6 integration must:
  - On `Tier.SEVERE` or `observationPaused` (screen off / thermal severe / critical): **stop all new Stage 10.6 feature/CNN/OCR/consultation inference immediately**; cancel pending OCR/VLM proposals; release buffers; keep only existing product fallback.
  - On `LIGHT/MODERATE`: reduce FPS/ROI cadence, reuse static OCR (`ocrStaticReuse`), skip expensive layers; recovery de-escalation honors RuntimeBudget's 60 s hold.
  - Keep bounded memory: ring buffer ≤10 s of 160×90 frames (~0.43 MB), ≤16 JPEG-free ROI crops, event memory capped (e.g., 64 events/work) with work-scoped deletion; no raw screenshots persisted; no raw OCR text in logs/memory.
- **Fallback:** if model/OCR missing/corrupt/OOM/backpressure → fall back to existing ScreenChangeAnalyzer/HUD baseline or no game inference; never crash; log aggregate reason only. `ocrStaticReuse`/duplicate guard prevents OCR + semantic model double-emitting the same event (e.g., OCR "Victory" + visual candidate merged into one event with evidence list).
- **Gate coupling:** importance signals map via Stage 10.5 adapter to `SpontaneousSpeechGate.Features` (22 floats), `EmbodiedReactionScheduler` hints, `OccAppraisal.Input`; Phase 14 runtime owns final SPEAK/SILENT_EMBODIED/IGNORE decision, 5 s game cooldown, dedup, budget, user-speaking checks. Stage 10.6 remains **SHADOW/opt-in only** until human-labelled validation.

## 5. Open items before device adoption

1. Human-labelled real semantic dataset (current 147 analyst/OCR-assisted events + 718 OCR-proxy; not human GT) and **VLM teacher comparison** — executed on L4 in bounded scope (2B A–G on 42 windows; 4B/8B mode C on 30 windows; InternVL3-2B failed to load); 2B over-claims, 4B over-abstains, 8B intermediate, none beats baselines on validation (`FINAL_REPORT.md` §4, `TEACHER_FAILURE_ANALYSIS.md`).
2. Distillation only of tasks where teacher beats A/F/OCR baselines on val (not final test); current feature teachers/tabular students rejected.
3. Multi-script OCR single-engine decision (ML Kit adapter vs Apache-2.0 engine) with JA/ZH/EN verification; current JA unverified.
4. Motorola edge 40 benchmark of ORT/TFLite/LiteRT/NNAPI/XNNPACK/pure Java, thermal/battery/MediaProjection; FP32/FP16/INT8 parity on device.
5. Real-time (not virtual) 15/30/60/120 min tests; Stage 10.6 long-run is synthetic virtual time on CPU.

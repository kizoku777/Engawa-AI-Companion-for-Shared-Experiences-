# Stage 10.6 — Active Perception, ROI Selection, Abstention & Mock Cloud Consultation (Phase 3)

- Branch `research/stage10.6-semantic-game-distillation`. CPU analysis (0 CU); no paid API; no product integration.
- Sources: `results/cascade_eval.json`, `results/longrun_cascade_results.json`, `results/ocr_multilingual.json`, `results/roi_selector.json` & `RESOLUTION_FPS_ABLATION.csv` (Stage 10.5), `scripts/cascade_eval.py`, `scripts/phase7_longrun.py`.

## 1. Five-layer cascade design and measured behavior

| Layer | Role | Implementation | Measured evidence |
|---|---|---|---|
| **L1** Constant low-res observation | Always-on cheap frame features | 160×90 RGB (or 320×180) @ 2–5 fps: A frame-diff + B ScreenChangeAnalyzer port + F relative HUD-region features | Stage 10.5 Phase 1: feature p50 1.73 ms (160×90) / 2.81 ms (320×180), p95 3.82 / 5.26 ms local CPU; higher res (640×360 10.1 ms, 960×540 25.8 ms p50) gave ≤.01 AUROC gain for A/B/F on OCR-number proxy |
| **L2** Change/HUD/ROI candidate trigger | Gate expensive layers | Score = normalized `max(A_max, F_max, G_imp_max)` (train q95); budgets calibrated on val | Final-test windows: top-10% / 20% / 30% / 50% budgets capture **6.4% / 12.8% / 12.8% / 25.6%** of all positives (analyst subset 13.0% / 34.8% / 34.8% / 52.2%), negative leak 6.7%; on virtual 15–120 min streams mean trigger rate was **~0.70** (too permissive at imp_p≥.30 rule) |
| **L3** High-res OCR only when triggered | Native-resolution HUD ROI OCR, async, single engine | Relative bands top 25–28% + bottom 36–38% (no game-specific coordinates); WinOCR EN / RapidOCR ch+en measured | WinOCR EN real: non-empty 5.7% (160×90) → 52.0% (960×540) → **64.4%** (native ROI); digit frames 2.25% → 50.9%; numeric-change proxy AUROC .706/.683; synthetic: WinOCR EN 65.3% GT-contains, JA/ZH 0%; RapidOCR EN 77.8%, **ZH 87.3%**, JA 17.8% (JA model missing). Latency: WinOCR p50 140/155 ms (960/native ROI), RapidOCR ~0.7–0.8 s/frame CPU |
| **L4** Lightweight temporal/state machine + abstention | Event proposals, importance, unknown, dedup, structured memory | Rule max(A,F,G_imp) on v2 windows; in long-run: 2-of-3 persistence `imp_p≥.45 & class≥.45`, 2 s cooldown, `importance.score_event`, Phase14 hints, structured memory | v2 final_test_all AUROC **.685**, P .839 / R 1.0 (threshold .0028 collapses to all-positive; see below); virtual streams: precision .891–.917, recall **.224–.242** (Stage 10 baseline .650–.653), FP/min .133–.183 (baseline .20–.267), missed speak-worthy truth 88/169/340/680; latest-event retrieval accuracy .625–.688; no unfounded severe claims (0) |
| **L5** Mock cloud consultation proposal | Suggest cloud AI only when needed; **0 API calls** | Rule: non-unknown + (event type critical OR importance≥.80 OR uncertainty≥.45) + 8 s spacing; on v2 windows: score≥val threshold with precision≥.8 (none found → val q90 fallback) | v2 final_test: 6/93 windows proposed (6.5%), 1 on negative (16.7% unnecessary), mock token reduction 15.5×; virtual 120-min: 80 proposals (~0.67/min), 0 duplicate-type, mock tokens 116,000 vs 20,880,000 naive all-frame (180×), no real API |

## 2. ROI / OCR selection probe (Stage 10.5 and 10.6)

- Low-res features (160×90/320×180 A/B/F) predicting high-res OCR yield (WinOCR 960×540 on 1,245 real frames, train/heldout title split):
  - HGB held-out AUROC **.621** for digit-bearing frames, **.5225** for non-empty OCR, **.6236** for cue-or-digit.
  - At 10% OCR call budget, top-10% predicts catch 30.8% digit / 62.8% non-empty / 34.6% cue-or-digit frames; relative positive yield 1.24–1.36× vs always-OCR.
  - **Interpretation:** low-res features can enrich OCR candidates modestly but cannot safely skip 90% of calls (miss ~65–70% informative frames). Reject aggressive ROI pruning; use conservative trigger + cadence floor.
- High-res ROI vs 960×540 full frame: native ROI non-empty 64.4% vs 52.0%, digit 50.9% vs 30.3%, positive detect 71.8% vs 57.1% (higher false-alarm .363 vs .166); 960×540 gives best numeric-change AUROC (.706 vs .683). Recommend 960-class HUD ROI for precision-sensitive text cues and native ROI for recall, both only in L3 async.

## 3. Abstention / selective prediction findings

- On teacher windows v2 (final_test 93 windows: 78 pos / 15 neg), threshold-tuned rules collapse to predicting all positives (A_max/A_last/F_max/G_imp/MLP/DT/HGB/LR thresholds ≈0): precision .8387 = base rate, recall 1.0; AUROC .62–.73. Thresholded ablation did **not** find a validation threshold with precision ≥ .80 and ≥3 predictions, so the planned high-confidence abstention band is **undefined / failed calibration**.
- On Stage 10.5 semantic eval (held-out semantic titles), baselines gave AUROC ≤.662 and continuous stream recall 2.5–17.5% with 0.375–3.754 unmatched detections/min; several thresholds predicted all-positive or near-zero. Therefore abstention cannot be calibrated from current small validation set; over/under-abstention both likely.
- Unknown/OOD rejection in Stage 10 temporal TCN/GRU was weak (OOD uncertain 2.19% / 0.00% on synthetic unknown_pattern). No evidence a new abstention head works; keep `unknown` hard-gated by evidence/confidence rules in product spec and **do not enable user-facing claims**.
- **VLM teacher abstention (`results/teacher_v2_analysis.json`):** Qwen3-VL-2B single-frame modes A/B abstain on 38.1% / 33.3% of `mode42` windows (including 34.4% / 28.1% of important windows and 50% of negatives) while multi-frame/OCR modes C–G abstain on 0–2.4% and mark 97.6–100% of windows important. On `model30` mode C, Qwen3-VL-4B over-abstains (90% overall; 83.3% of important windows, 100% of negatives; `consult_cloud_llm` 60%) and Qwen3-VL-8B is intermediate (46.7% overall; 30.4% of important, 100% of negatives; `consult_cloud_llm` 26.7%). Abstention is therefore mode- and scale-dependent and not calibrated (single-frame/4B miss positives; multi-frame 2B never abstains). `unknown` rates mirror abstention. No teacher can serve as an abstention supervisor without calibration and human labels; 4B's high `consult_cloud_llm` rate (60%) is a useful signal that uncertainty flags exist, but not validated as a cloud-consultation gate (0 real API calls).
- Conformal/guaranteed coverage not implemented; active perception survey (Co-GLANCE etc.) flags that stopping/abstaining is not success and needs calibrated risk—future work.

## 4. Decision rules recommended for the product (research-grade, shadow)

1. Always run L1 low-res features when screen/game activity is observed and RuntimeBudget tier allows; never run full-res CNN/OCR continuously.
2. Trigger L3 OCR on change/HUD-trigger **plus** a modest periodic floor (e.g., 4–12 calls/min); do not use top-10% thinning. Use one OCR engine; crop relative HUD ROI at native resolution.
3. L4 emits structured events with evidence/uncertainty; treat any `unknown` or low-confidence result as abstain (no speech, no memory fact, no humor, no cloud consultation).
4. **No learned policy yet passes validation**: keep Stage 10/10.5 state machine baseline in shadow while accumulating human-adjudicated labels; do not adopt Stage 10.6 cascade as replacement (recall loss 65%→24%).
5. L5 proposes cloud consultation only as a mock/opt-in suggestion; zero real paid calls; token savings estimates (15.5× windows; ~180× naive long-run) are unvalidated.
6. RuntimeBudget SEVERE / screen-off stops all new inference; LIGHT/MODERATE reduce cadence and reuse static OCR; bounded buffers; fallback to existing ScreenChangeAnalyzer/no-claim.
7. Active stop rule: if evidence is insufficient or conflicting (e.g., OCR-only win cue vs visual candidate), abstain/ask later rather than assert; cross-check terminal claims over ≥2 frames/explicit overlays.

## 5. Open gaps

- VLM teacher comparison (Qwen3-VL 2B/4B/8B, InternVL 2B/8B) execution status: see `FINAL_REPORT.md` / `CU_USAGE.md`; only DINOv2/SigLIP feature teachers executed on CPU (both failed validation/synthetic; no distillation/adoption). Any teacher-mode ablation A–G remains pending unless GPU results exist.
- No real-time device or wall-clock Android cascade measurement; long-run is synthetic virtual time.
- No real JP/ZH OCR validation; no real human-negative windows; no conformal guarantees.
- Teacher/active perception budget cannot be tuned until validation dataset has more titles/events; current val semantic positives = 12–13 only.

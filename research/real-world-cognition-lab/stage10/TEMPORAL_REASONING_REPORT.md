# Stage 10 — Temporal Reasoning, Importance, Async Simulation & Long-run Report (Phases 4–5, 7)

- Branch `research/stage10-game-understanding`; local CPU only (0 CU). Runtime **234.6 s** (`results/temporal_results.json`), train 72 / val 16 / test 48 sequences (known 24 + unknown 36).
- Sources: `scripts/stage10_gpu_temporal.py`, `scripts/importance.py`, `scripts/phase14_adapter.py`, `scripts/recompute_async.py`, `results/temporal_results.json`, `results/importance_results.json`, `results/async_results.json`, `results/longrun_results.json`, `ABLATION_RESULTS.csv`.

## 1. Protocol (synthetic, exact labels)

- 120 frames @ 2 fps = 60 s sessions, 160×90; frame labels (10): `advantage, danger, healing, win, loss, repeated_failure, improvement, sudden_change, comeback, calm`.
- Scenarios: `comeback_win`, `defeat_repeat` (train); `boss_win`, `heal_clutch` (val); test uses `comeback_win`, `defeat_repeat`, `boss_win` on 8 test_known templates and 12 test_unknown templates; plus 8 OOD `unknown_pattern` sequences (test_unknown templates) for uncertainty checks.
- **Features (D = 29 per frame):** GameUI-Net outputs (18 class probs + important prob + 3 auxiliary sigmoids) + 7 handcrafted features (mean diff, border, border−center, top diff, bottom diff, edge delta, color delta). All normalized with train statistics.
- Thresholds tuned on synthetic validation sequences only; test = held-out-template sequences. This is a controlled synthetic benchmark; **not real-game validation**.

## 2. Window-length comparison (Phase 4)

Trailing-window statistics (last value, window mean, max, std) → `HistGradientBoostingClassifier` (60 iters, 15 leaves, lr .1, L2 1.0; class-balanced sample weights; per-label thresholds on val). Test macro-F1 over 10 labels:

| Trailing window | Frames | Macro-F1 | Notable per-label F1 (danger / loss / win / comeback / repeated_failure / calm) |
|---|---|---|---|
| 0.5 s | 1 | .5900 | .828 / .678 / .592 / .769 / .651 / .844 |
| 2 s | 4 | .6707 | .835 / .918 / .638 / .704 / .826 / .767 |
| **5 s** | 10 | **.7320** | .859 / .943 / .652 / .652 / .667 / .896 |
| 15 s | 30 | .6096 | .845 / .857 / .426 / .516 / .376 / 1.000 |
| 60 s | 60 | .5561 | .847 / .928 / .825 / .082 / .131 / .360 |

- **5 s is the best window** on this benchmark. Short windows lack context (`improvement` F1 = 0 at 0.5 s / 2 s, .729 at 5 s); 15–60 s windows smooth over transitions and lose rare events (comeback F1 .082, repeated_failure .131 at 60 s) though they help `win` (.825) and long calm detection. No single window is best for every label — a multi-scale (5 s + 60 s) feature set or state machine is preferable to a 60 s-only window.

## 3. Temporal model family comparison (Phase 4)

| Model | Params | Macro-F1 | Severe false assertion rate | Severe predictions | OOD uncertain rate | High-conf coverage | Covered binary error | Notes |
|---|---|---|---|---|---|---|---|---|
| **State machine** (rules over G event probs + handcrafted) | rules | **.7362** | n/a (not computed) | n/a | n/a | n/a | n/a | simple threshold logic; best macro-F1 |
| **TCN** (6 dilated Conv1d layers, ch 48, dilations 1..32) | 39,514 | .6506 | .5552 | not stored | .0219 | .9727 | .0698 | highest AUROC across labels; thresholds at .05 cause many low-confidence severe positives |
| **GRU** (bidirectional, hidden 32) | 12,746 | .5668 | .8992 | not stored | .0000 | .9486 | .2433 | worst F1 / severe precision; OOD never uncertain |
| **HMM** (6 states, diagonal Gaussian, PCA-8 on 14 dims, 6 EM iters; linear state→label map) | 6 states | .0000 | n/a | n/a | n/a | n/a | n/a | collapsed: AUROC .32–.52, no useful ranking |
| Window HGB 5 s (for reference) | sklearn model | .7320 | n/a | n/a | n/a | n/a | n/a | close to state machine |

Per-label F1 (TCN / GRU / state machine):
- advantage .744 / .790 / .421; danger .926 / .917 / .880; healing .551 / .553 / .822; win .610 / .937 / .860; loss .698 / .149 / .701; repeated_failure .613 / .108 / .668; improvement .691 / .784 / .885; sudden_change .259 / .436 / .560; comeback .494 / .103 / .718; calm .921 / .890 / .846.

TCN AUROC is high on every label (.939–1.000; e.g., comeback .9995, win .9715, loss 1.0) but at validation-tuned thresholds its F1 and severe false-assertion rate are much worse — **ranking ≠ calibrated decisions**. GRU fails on `loss`/`repeated_failure`/`comeback` F1 at its chosen thresholds. The simple **state machine / 5 s window HGB** is recommended for a prototype; do not deploy TCN/GRU thresholds without per-label calibration and an abstain mechanism.

## 4. Uncertainty / rejection and OOD

- TCN: only **2.19%** of OOD `unknown_pattern` sequences were flagged uncertain (`max prob < 0.5`); GRU: **0.00%**. High-confidence coverage is ~95–97% on synthetic test, with covered binary error 6.98% (TCN) and 24.33% (GRU). This is **poor uncertainty rejection** on synthetic OOD; no claim is made for real games.
- The Phase 5 importance layer has explicit unknown/insufficient-evidence gating (below), but the temporal models themselves need better abstention before user-facing reliance. State machine and window classifiers have no rejection head at all.

## 5. Phase 5 importance + Phase 14 mapping (summary)

- Same `attack` event under six contexts produces importance **.3953 → .5016 → .7714 → 1.0000 (repeat failure / near-victory / fatal)**; Spearman ρ = **.9411** vs the designed severity order (ties at ceiling); fixed prior ρ = 0. Unknown event returns importance 0, uncertainty 1, no outcome claims; low-evidence comeback (`comeback_evidence=0.2`) returns comeback 0, success 0, importance .5749.
- All 9 required signals are emitted and bounded; Phase 14 adapter produces 22-dim gate features with `gate_dim_ok=true`, all finite, all in [0,1], unknown → `NONE` embodied hint and `outcome_known=false`. Full mapping and caveats in `PHASE14_FEATURE_MAPPING.md`.

## 6. 15 / 30 / 60-minute integration runs — **virtual time** (Phase 7)

- Streams: synthetic 60 s sequences concatenated (alternating test_known/test_unknown templates and scenarios `comeback_win, defeat_repeat, boss_win, heal_clutch, comeback_win, calm_long`), 2 fps; rising-edge detector with `imp_p ≥ .35` and max class prob among important events `≥ .35`, 2 s cooldown (4 frames). Duration is **virtual stream time**, not wall clock; `wall_ms` is actual local CPU time including rendering/inference.

| Virtual duration | Frames | Truth events | TP / FP / FN | Precision | Recall | F1 | Raw onsets | Duplicate firings (rate) | Unmatched detections / min | Wall time |
|---|---|---|---|---|---|---|---|---|---|---|
| 15 min | 1,800 | 98 | 64 / 4 / 34 | .9412 | .6531 | .7711 | 68 | 0 (0.0%) | 0.2667 | 12.4 s |
| 30 min | 3,600 | 190 | 124 / 6 / 66 | .9538 | .6526 | .7750 | 130 | 0 (0.0%) | 0.2000 | 25.5 s |
| 60 min | 7,200 | 380 | 247 / 16 / 133 | .9392 | .6500 | .7683 | 263 | 0 (0.0%) | 0.2667 | 46.4 s |

- **Results:** duplicate event rate **0%** (<5% target met on virtual synthetic streams), unmatched/false detection rate **.20–.27/min** (<0.5/min target met on virtual synthetic streams, but note this is *all* unmatched detections, not verified non-important-UI-only triggers), precision .94–.95, **recall .65 (<.85 target, missed ~35% of important events)**. F1 ≈ .77. Real-time behavior, Android thermal/scheduling, and real-game event recall are **not measured**; these numbers only test pipeline integration and cooldown/dedup over multi-minute virtual streams.

## 7. Async / cadence simulation (Phase 6, virtual)

Measured local CPU components (not Android): feature extractor (A/B/F numpy+cv2, real frames) **6.684 ms/frame**; `winocr` on synthetic frames **15.41 ms/frame**; ONNX Runtime 1.32 CPU single-thread p95: FP32 3.284 ms, FP16 3.245 ms, dynamic INT8 3.221 ms, static INT8 **2.891 ms** (see `MODEL_COMPARISON.csv`, `results/ort_bench.json`).

| Policy (per 60 s virtual stream) | Frames/s | G calls/s | OCR calls/min | Static-INT8 compute ms / 60 s | Fraction of wall | FP32 compute ms / 60 s |
|---|---|---|---|---|---|---|
| fixed_2fps_all_ocr | 2.0 | 2.0 | 30 | 1,611.3 | 2.69% | 1,658.5 |
| fixed_5fps_scaled | 5.0 | 5.0 | 60 | 3,797.1 | 6.33% | 3,915.0 |
| change_driven_2fps | 2.0 | 0.5 | 12 | 1,073.7 | 1.79% | 1,085.5 |
| change_driven_adaptive_roi_async_ocr | 2.0 | 0.25 | 4 | **907.1** | **1.51%** | 913.0 |

- Change-driven/adaptive ROI/async OCR reduces simulated compute vs fixed 2 fps all-OCR by ~44% (static INT8) and vs fixed 5 fps by ~76%, while preserving the same cascade ordering (cheap frame features gate expensive CNN/OCR). This is an **arithmetic simulation from measured component latencies**, not a real-time Android scheduler measurement.
- Android cadence recommendation: cheap features every 2–5 fps, CNN only on change/ROI triggers (~0.25–0.5/s), OCR asynchronously 4–12 calls/min on HUD text regions, single OCR engine; use state machine/5 s window features for decisions.

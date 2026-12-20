# Stage 10.5 — Failure Analysis & Disclosed Gaps

Branch `research/stage10.5-game-teacher-distillation` (base `49ce508`). Local CPU preparation, 0 CU, no paid API, no GPU session acquired (`CU_USAGE.md`). This file lists what failed, what was not executed, and what Stage 10.5 does **not** demonstrate.

## 1. Blocking failure: no GPU → no teacher comparison, no VLM distillation

- `colab --auth adc new -s engawa-s10.5-lead --gpu A100` returned `Allocation refused (precondition failed)` at 14:45 because concurrent session `engawa-s11-lead` (L4) was active throughout; Stage 10 had the same refusal for A100/L4/T4. The existing session was not touched.
- **Qwen3-VL-2B/4B/8B and DINOv2-small were never run.** No Stage 10.5 measurements exist for teacher JSON-schema validity, detection/event-type accuracy, abstention, unfounded win/loss claims, latency, or VRAM. `TEACHER_COMPARISON.csv` contains explicit `NOT_EXECUTED_GPU_BLOCKED` rows plus clearly-labelled Stage 9 reference rows; **no values were fabricated**.
- **No teacher-beats-baseline task was identified because teacher outputs do not exist.** No distillation from a teacher was attempted, and no adapted model was adopted. The six planned distillation tasks remain blocked/precondition-unverified (`DISTILLATION_REPORT.md` §3).
- Local CPU (6 physical cores, 14.8 GB RAM) is unsuitable for representative Qwen3-VL-4B/8B comparisons and VRAM/latency measurement; 2B CPU inference was not attempted as a substitute for the requested GPU comparison.

## 2. Semantic real-game dataset is small, non-human, and incomplete

- **146 events**, below the requested 200–500+ target; only 9 titles/videos have events (4 titles dominate: Red Eclipse 57, Xonotic 31, OpenArena 31, Anarch 11 = 130/146). 0 A.D., Minetest, SuperTuxKart, Tux Racer (Ingo's Speedway), Gigalomania, Piano Tiles had no events added (Gigalomania/0ad sheet review showed low event readability; WinOCR produced almost no event text).
- **Not human ground truth.** Annotations were made by an AI analyst reading contact sheets/HUD strips and OCR timelines; 59/146 rows are medium confidence (32 kill-feed OCR clusters, 20 coarse 0.5 fps sheet events, 7 WinOCR keyword hits), 37 rows have subject=`feed_reported` (visible feed entries that may refer to other players/entities, not necessarily the camera player). No inter-annotator agreement, no crowd/expert validation.
- **No game-state logs.** Public recordings have no HP/score telemetry; on-screen HUD/overlays were the only observable state. "Observed vs inferred" is coarse; `comeback` (3 rows) is an operational proxy definition.
- **Class sparsity/leakage-safe split consequences:** train_title lacks `defeat` and `retry`; test_title lacks `defeat`; unseen_extra has only 10 events (2 defeat, 1 victory, 6 damage, 1 reward). `revive` (3), `retry` (2), `defeat` (2), `comeback` (3) are too few for stable per-class metrics.
- **Negatives:** 98 event-free windows sampled by schedule (50 usable in feature eval: 19 train / 31 held-out), not verified negative ground truth. Held-out window set is imbalanced (80 positive / 31 negative, 72% positive), inflating precision-recall interpretation.
- **Timestamps coarse:** 1 s grid for sheet/OCR events, 2 s grid for SuperTux/Junk Runner sheet-only events; evaluation windows use ±2.5 s matching, so closely spaced events can merge or cross-match.
- **Evidence thumbnails** are single frames at event time for human traceability, not full clips; some events need pre/post frames to verify (health transitions require adjacent-second comparison).

## 3. Semantic evaluation failures (Phase 5 targets missed)

- **Held-out semantic windows (111: 80 events + 31 negatives):** best AUROC is F HUD-region **.6621** [.5485, .7734]; A .6444, C .6565, B .6147, G .5363, OCR cue .5141, OCR numeric-change .5341, supervised LR probe .5819. **AUROC ≥ .80 not met.**
- **Split instability:** test_title AUROC .7486 (A) / .7333 (F) / .6905 (C) / .620 (G) / .598 (B) / .1457 (D); unseen_extra_title (Junk Runner crashes/Tux Racer/Bob's game) A collapses to .2562 while B .7219 / F .5813 / C .5500 / D .5813 / G .5437. Only 26 unseen-extra windows; CIs are very wide (e.g., A [.522, .752] overall).
- **Stage 9 CNN D remains anti-correlated** (held-out .3395, test-title .1457) — Stage 10's finding that D fails on real games is replicated on semantic events. Stage 10 G (synthetic-trained) is .536 and its threshold from train titles produces all-positive predictions on held-out windows (precision = base rate .72, recall 1.0).
- **Event-type classification is unsolved:** Stage 10 G mapped to semantic types has **0.0% accuracy** on 80 held-out events; a 10-class LR trained on 66 train-title events gets **10.0% accuracy / .0495 macro-F1** (chance ≈ 10%). A few classes are never predicted; tiny per-class data and domain gap.
- **Supervised LR probe not adopted:** using train-title semantic labels (not teacher labels) gives held-out AUROC .5819 [.4588, .7049], below A/F/C; with tiny train data it overfits (public-style split: test_title .5267; unseen .6125). Demonstrates that naive supervised feature stacking is not a fix.
- **Continuous-stream detection:** thresholds tuned on train-title windows transfer poorly. On 13.32 min held-out video with 80 annotated events: recall A .025, B .050, F .100, C .000, D .125, G .013, LR .175; unmatched detections/min .375–3.754. **No model reaches recall .85 or precision .85; only G meets ≤.5 FP/min but with 1 TP (recall .013).** False-positive counts treat unannotated detections as FP (incomplete annotation bias), but recall is so low that this does not rescue any method.
- **Duplicate rate 0%** is produced by a hard 2 s cooldown; with 2.5–17.5% recall it does not demonstrate reliable deduplication.
- **Unfounded important-event assertions:** no tested detector meets precision; binary thresholds at train-title settings label many negatives positive. No generative assertion model was evaluated against human raters; teacher win/loss-claim rate was not measured.

## 4. Phase 1 resolution / FPS failure modes

- **Resolution does not help pixel features:** A/B/F proxy AUROC is flat 160×90→960×540 (differences ≤ .01); 960×540 costs ~15× the feature latency of 160×90 (p50 25.8 vs 1.7 ms) and 36× the uncompressed bytes. Using high-resolution CNN input indiscriminately is not justified by these measurements.
- **Higher FPS helps only modestly and hurts B:** A mean .687→.726 (+.039), F max .574→.669 at 160×90, but B max .587→.534 (and FPS-filtered B uses same analyzer whose pan compensation is tuned for sparse change); 10 fps processing is 5× the bytes of 2 fps.
- **OCR remains weak even at high resolution:** WinOCR English-only; native ROI yields text on 64.4% of frames, but still misses 35.6% and produces garbage/duplicate tokens; numeric-change AUROC .683 with 36% false-alarm rate on proxy negatives. **JP/ZH OCR unverified** (WinOCR has no CJK language pack on this machine). Tesseract could not be installed (admin required); PaddleOCR/RapidOCR multilingual was not integrated into Phase 1 (RapidOCR was used only for FPS HUD/kill feed). OCR latency 140–155 ms p50 on loaded local CPU, far above feature latency; device ML Kit latency is unknown.
- **Proxy labels in Phase 1 are Stage 8/9 OCR-number-change labels (not semantic GT);** higher FPS aggregation against 1 fps proxy labels gives only approximate credit (max/mean over seconds); per-title mix remains skewed (e.g., Xonotic 89/89 positive). Resolution/FPS conclusions are about this proxy, not semantic events.
- **Latency measurements are local CPU proxies** (feature bench in main process with OpenCV default threading; OCR workers run 6-way concurrent and include contention). Not Motorola edge 40 / not single-thread pinned for all measurements.

## 5. Phase 4 probe failures / non-adoption

- **ROI selector:** HGB on 160×90/320×180 A/B/F predicts whether 960×540 OCR has digits with held-out AUROC only **.621**; at 10% OCR call rate it catches 30.8% of digit frames / 62.8% of non-empty frames / 34.6% of cue-or-digit frames. Skipping 90% of OCR calls loses ~65–70% of informative frames → **not adopted**. Non-empty OCR is nearly unpredictable from low-res features (AUROC .5225). Native ROI OCR yield target has no verified feature predictor here.
- **Consult-cloud gate proxy:** high-stakes proxy (victory/defeat/comeback/retry/death vs rest) AUROC is best for raw frame diff .719; G .485, D .342, OCR ~.52–.53. No learned gate adopted; no DeepSeek API calls; consultation benefit/proxy validity not verified.
- **Semantic eval feature cache skips** videos without 2 fps low-res caches (0 A.D., Minetest, SuperTuxKart, Gigalomania, Piano Tiles, Tux Racer Ingo, plus 12 negative windows), slightly changing negative composition.
- **Teacher fixture limitations:** for non-FPS titles, semantic teacher windows use 160×90 low-res frames upscaled to 480×270 (only four FPS titles have 960 px 1 fps caches); a future GPU teacher run should re-extract native-resolution frames. Synthetic windows use frames t=5..8 (no future after onset 8); natural proxy uses Stage 10 fixture.
- **No actual teacher outputs means "teacher errors" section is empty by necessity**, not because teachers were error-free.

## 6. Bugs found and fixed during Stage 10.5

| Issue | Resolution |
|---|---|
| Phase 1 first full run crashed at AUROC aggregation (`KeyError: 'hedgewars'` — loop variable treated video key as method name) after all features had been computed without checkpoints | Fixed aggregation to iterate resolutions; added per-video feature + OCR checkpoints so reruns skip completed work |
| Phase 1 latency bench decoded 0 frames (`select='gte(n,60)'`/`-vsync` filter issue) | Removed select/vsync, decode first 40 frames directly |
| Phase 1 JSON checkpoint converted integer FPS keys to strings (`KeyError: 1`) | Normalized keys back to int on checkpoint load |
| `eval_semantic.py`/`build_teacher_windows.py` called `frame_feature_row(..., text=None)` (actual kwarg `ocr_text`) | Fixed keyword name |
| `eval_semantic.py` expected `precision_ci95` in `binary_metrics` dict (not present) | Computed Wilson CIs explicitly |
| JSON serialization failed on numpy arrays (`classifier_G` confusion matrix) | Converted arrays via `.tolist()` + default serializer; rerun with feature cache (12.5 s) |
| `build_teacher_windows.py` ProcessPool hung/long on AV1 random seeks; reused stale partial run output | Killed, switched to local frame caches (960 px 1 fps JPEGs for FPS titles, 160×90 2 fps upscale otherwise), rebuilt deterministically in 30 s |
| `probe_roi_and_gate.py` referenced non-existent feature key `X_G_max` | Guarded with `if col not in z.files: continue`; rerun |
| `tests/test_stage10_5.py` expected 20 full-frame rows (actual 4×4=16) and assumed all windows had `t_s` | Corrected test; 4/4 pass |

## 7. What would most change the conclusions

1. **A GPU session (A100 preferred) to actually run Qwen3-VL-2B/4B/8B on the 258-window fixture** and measure teacher errors/latency/VRAM; then selective distillation only if a teacher wins on held-out semantic titles. Re-extract native-resolution frames for non-FPS teacher windows.
2. **Human-adjudicated semantic dataset ≥200–500 events** across ≥8–10 titles with inter-annotator agreement and exhaustive negative labeling; include 0 A.D., SuperTuxKart, Gigalomania, Minetest, Tux Racer variants, Piano Tiles.
3. **Game-state telemetry from an open-source executable game/emulator** for exact event timing/state (HP, score, win/loss) used as a separate reference rather than screen-only annotations.
4. **Multi-script OCR at native HUD ROI** (existing ML Kit adapter or Apache-2.0 RapidOCR/PaddleOCR with JP/ZH/EN) plus device simulation; re-test ROI selection and OCR features.
5. **Real event-type supervision** (or teacher pseudo-labels with human audit) — current event-type models are at 0–10% accuracy, far from usable.
6. **Per-title calibration / abstention** to prevent all-positive threshold collapse and to measure unfounded important-event assertions with human raters.

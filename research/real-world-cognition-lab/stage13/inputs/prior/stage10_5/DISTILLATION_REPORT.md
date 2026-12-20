# Stage 10.5 — Teacher Comparison & Selective Distillation Report (Phases 3–4)

- Branch `research/stage10.5-game-teacher-distillation` (base `49ce508`). Local CPU only (0 CU); no paid API.
- **Bottom line:** The VLM teacher comparison (Qwen3-VL-2B/4B/8B, optional DINOv2) was **not executed** because no GPU session could be acquired (`engawa-s11-lead` held an L4 for the entire window; `colab new --gpu A100` returned `Allocation refused (precondition failed)` at 14:45). Therefore teacher-vs-baseline superiority on real semantic events is unknown, **no VLM-teacher distillation was performed**, and no teacher-derived model is claimed. Teacher window fixture (`fixtures/teacher_windows.npz`, 258 windows) and runner/scorer are ready for an immediate GPU rerun. The CPU-only probes below are explicitly **not teacher distillation**.

## 1. Phase 3 teacher comparison status

| Item | Status |
|---|---|
| Qwen3-VL-2B-Instruct (Apache-2.0) | **NOT_EXECUTED_GPU_BLOCKED** — no GPU session; local env has no `transformers`/VRAM. |
| Qwen3-VL-4B-Instruct (Apache-2.0) | **NOT_EXECUTED_GPU_BLOCKED** — same. |
| Qwen3-VL-8B-Instruct (Apache-2.0) | **NOT_EXECUTED_GPU_BLOCKED** — same. |
| DINOv2-small (Apache-2.0) | **NOT_EXECUTED_GPU_BLOCKED** (`S10_DINO=0`; no transformers). |
| Teacher error/latency/VRAM/JSON-schema measures | **Not measured in Stage 10.5.** `TEACHER_COMPARISON.csv` has `NOT_EXECUTED_GPU_BLOCKED` rows and separate Stage 9 reference rows only; no values fabricated. |

**Teacher fixture prepared (`fixtures/teacher_windows.npz`, ≈30 MB, 258 windows × 4 JPEG frames):**
- `synthetic_onset` 54 windows: regenerated with the Stage 10 simulator (`test_unknown` templates, 3 clips/event) using frames at t=5,6,7,8 only (onset frame 8 is included; **no future frame after 8**, fixing the Stage 10 fixture that also stored t=10).
- `semantic_event` 120 windows (all held-out test/unseen + train semantic events capped at 120, shuffled with seed 20251221), frames at t−4, t−2, t−1, t (clamped ≥0; **no future frames**), with OCR texts from Phase 1 WinOCR 960×540 cache, HUD-change context from low-res sequences, genre/coarse group (game title is in meta but **not** included in the prompt), and labels kept outside the prompt.
- `semantic_negative` 68 event-free windows (25 per split requested; 68 available) across train/test/unseen splits.
- `natural_proxy` 16 Stage 10 windows (OCR numeric-change proxy labels, not human GT).
- Frame source note: for the four FPS titles (openarena, xonotic, redeclipse, anarch) the 4 frames come from the 960 px 1 fps JPEG cache; for the remaining titles they are 160×90 2 fps cache frames upscaled to 480×270 (lower visual detail — a retry on GPU should extract native-resolution frames for those titles; documented limitation).

**Teacher runner (`scripts/teacher_vlm_run.py`) and scorer (`scripts/score_teacher.py`) implemented:**
- Runner composes a 2×2 timestamped composite (oldest top-left → NOW bottom-right), prompt requires strict JSON with `observed_facts, current_state, important_events, change_since_previous, win_loss_evidence, importance, uncertainty, abstain, unknown, primary_event_type, is_important, win_loss, consult_cloud_llm`; greedy decoding; records latency mean/p95, JSON validity, VRAM peak allocated/reserved, load time; supports Qwen3-VL / Qwen2.5-VL class fallback.
- Scorer produces detection accuracy/precision/recall/specificity, event-type accuracy (with semantic-equivalent mapping damage←damage/attack/hp_low, retry←retry/repeated_failure), abstain/unknown rates by class, unfounded win/loss claim rate on non-terminal windows, terminal win/loss accuracy, per-subset breakdowns.
- Rerun command on GPU: see `REPRODUCE.md` §5.

## 2. Phase 4 CPU-only probes (no teacher; results do NOT justify adoption)

### 2.1 Semantic-window baselines and a small supervised student (`results/semantic_eval.json`)

Held-out title windows: n=111 (80 semantic events + 31 event-free negatives; test titles 70 events + 15 negatives; unseen extra titles 10 events + 16 negatives). Thresholds tuned on train-title windows (n=85: 66 events + 19 negatives). All labels are analyst/OCR-assisted annotations, not human GT.

| Method | Held-out AUROC [95% CI] | Precision | Recall | F1 | Test-title AUROC | Unseen-extra AUROC |
|---|---|---|---|---|---|---|
| A frame-diff max | .6444 [.5215, .7523] | .7404 | .9625 | .8370 | .7486 | .2562 |
| B ScreenChangeAnalyzer | .6147 [.5005, .7154] | .7196 | .9625 | .8235 | .5981 | .7219 |
| F HUD-region | **.6621** [.5485, .7734] | **.7549** | .9625 | **.8462** | .7333 | .5813 |
| C Stage8-CNN | .6565 [.5149, .7955] | .7273 | 1.000 | .8421 | .6905 | .5500 |
| D Stage9-CNN | .3395 [.2047, .5033] | .7326 | .7875 | .7590 | .1457 | .5813 |
| G GameUI-Net imp head | .5363 [.4078, .6579] | .7207 | 1.000 | .8377 | .6200 | .5437 |
| E OCR cue (WinOCR) | .5141 [.4470, .5785] | .7207 | 1.000 | .8377 | .5500 | .5563 |
| E OCR numeric-change | .5341 [.4309, .6359] | .7207 | 1.000 | .8377 | .3976 | .5375 |
| `student_LR_8feat` (train-title semantic labels; **not teacher**) | .5819 [.4588, .7049] | .7579 | .9000 | .8229 | .5267 | .6125 |

- No method reaches AUROC ≥ .80; best is F .662 (95% CI upper .773). **F does not beat A meaningfully** (CIs overlap; F test-title .733 vs A .749, unseen A collapses to .256 due to Junk Runner crashes/Tux Racer/Bob's game windows). D is anti-correlated on held-out/test windows (.340/.146) — Stage 9 model failure persists.
- The supervised LR probe trained on 66 train-title events **does not beat simple baselines** (AUROC .582; worse than A/F/C) and is **not adopted**. Threshold transfer gives high recall (.96–1.0) with precision ≈ base rate (~.72) for several methods because train-title thresholds are low on the negative-rare train set; held-out negatives are only 31 windows.
- Event-type classification is **not solved**: Stage 10 G's 18-class model maps to **0.0%** accuracy on 80 held-out semantic events (semantic-equivalent mapping); the 10-class LR probe (66 train events) reaches **10.0% accuracy / .0495 macro-F1** (chance ≈ 10%). Small data and domain gap dominate.
- Per-event-type recall at the chosen thresholds is ~.93–1.0 for F on every type, but this is driven by the high recall mode; it is not evidence of event-type correctness.

### 2.2 Continuous-stream detection on held-out titles (`results/semantic_eval.json`)

Rolling 4 s max score at 2 fps, train-title threshold, rising-edge with 2 s cooldown, matching ±2.5 s, evaluated over 13.32 min of held-out video (80 annotated events; Red Eclipse, Anarch, SuperTux, Tux Racer, Bob's game, Junk Runner 64 prefix):

| Method | TP / FP / FN | Precision | Recall | F1 | Unmatched detections/min | Duplicates |
|---|---|---|---|---|---|---|
| A frame-diff | 2 / 15 / 78 | .118 | .025 | .041 | 1.126 | 0 |
| B ScreenChangeAnalyzer | 4 / 19 / 76 | .174 | .050 | .078 | 1.426 | 0 |
| F HUD-region | 8 / 25 / 72 | .242 | .100 | .142 | 1.877 | 0 |
| C Stage8-CNN | 0 / 9 / 80 | .000 | .000 | .000 | .676 | 0 |
| D Stage9-CNN | 10 / 32 / 70 | .238 | .125 | .164 | 2.402 | 0 |
| G GameUI-Net imp | 1 / 5 / 79 | .167 | .013 | .024 | .375 | 0 |
| `student_LR_8feat` | 14 / 50 / 66 | .219 | .175 | .194 | 3.754 | 0 |

- Recall is **2.5–17.5%** (target ≥ .85) and unmatched detections/min exceed 0.5/min for every method except G (0.375/min with only 1 TP). **No model is adopted.** Low recall reflects threshold/distribution mismatch, subtle HUD-only events with small pixel change, and sparse/incomplete annotations.
- Duplicate rate 0% by cooldown construction; this is not evidence of good temporal precision when recall is near zero.

### 2.3 High-resolution ROI / OCR selector probe (`results/roi_selector.json`)

Target labels = WinOCR outputs at high resolution (automatic OCR yield, not human GT); features = 160×90 and 320×180 A/B/F scores at 1 fps (472 train-title frames; 773 held-out frames).

| Target | HGB selector AUROC (held-out) | Low-res F-only AUROC | Top-10% OCR calls: call fraction / catch rate / yield vs always-OCR |
|---|---|---|---|
| High-res OCR has digits (digit960) | **.6210** | .5703 | .101 / .308 / 1.31× |
| High-res OCR non-empty (nonempty960) | .5225 | .5316 | .101 / .628 / 1.24× |
| High-res OCR has rule cue or digits | **.6236** | .5907 | .101 / .346 / 1.36× |

- A low-res HGB selector moderately enriches informative OCR frames (top 10% of frames capture 31–35% of informative frames, 1.3× yield) but **misses ~65–70% of informative frames** when OCR calls are cut to 10%; non-empty OCR is essentially unpredictable from low-res features (AUROC .52). 
- **Decision: do not adopt aggressive OCR skipping/ROI-pruning** based on this probe. Use high-resolution native HUD ROI at a fixed/async modest cadence (4–12 calls/min) and reserve skipping for known static/low-change periods; ROI selection remains a distillation candidate only if a future teacher/telemetry signal proves better.

### 2.4 DeepSeek consultation necessity probe (`results/consult_gate_probe.json`)

Proxy target: held-out windows of high-stakes types (victory/defeat/comeback/retry/death: 44 windows) vs other held-out windows (67). No DeepSeek API call was made (paid API prohibited), so this is **not validated against actual consultation benefit**.

| Score | AUROC high-stakes vs other (held-out) |
|---|---|
| A frame-diff | **.7191** |
| C Stage8-CNN | .6572 |
| F HUD-region | .6196 |
| D Stage9-CNN | .3416 |
| G GameUI-Net imp | .4854 |
| OCR cue / numeric-change | .5348 / .5073 |

- No learned score discriminates high-stakes events better than raw frame difference (.719). A conservative rule-based consultation gate (high importance + low confidence + abnormal change) is recommended in the handoff, **not** a distilled gate model. Any automatic paid-cloud consultation requires product/user consent and budget controls outside Stage 10.5.

## 3. Planned selective distillation (blocked on teacher evidence)

Per the stage rule "distill only where the teacher beats existing frame-diff, S8-CNN, S9-CNN, HUD rules", we list the intended task-by-task plan; **none is executed/adopted** because teacher outputs do not exist yet:

| Candidate task | Precondition to check on GPU | Student/cost plan | Status |
|---|---|---|---|
| High-resolution ROI selection for OCR | Teacher ROI/OCR evidence beats low-res HGB selector (AUROC > .62 / catch > .4 at ≤20% calls) | tiny MLP/HGB on 160×90 A/B/F + OCR cadence, no extra CNN | Blocked (teacher) |
| HUD state-change classification (HP/ammo/score) | Teacher beats HUD rules/B (.585/.615 held-out semantic) | reuse 484k GameUI-Net head or tiny CNN on ROI; ≤1 MB | Blocked; current probes below baseline |
| Important semantic event classification | Teacher precision/recall > best baseline (F .755/.963 window; stream recall ~.1) and > A/F on held-out titles | GameUI-Net fine-tune on train-title teacher labels + analyst labels; title-held-out eval | Blocked (teacher) |
| Temporal state estimation (windows/TCN) | Teacher beats state machine/window baseline on real windows | existing temporal TCN/GRU or 5 s HGB; keep state machine if not | Blocked (teacher) |
| Unknown-state abstention | Teacher abstain calibration beats confidence thresholds; measure selective risk | uncertainty head/temperature/threshold; evaluate on event-free negatives + OOD titles | Pending teacher; current OOD/abstain results weak (Stage 10 TCN 2.19% OOD uncertain) |
| DeepSeek consultation gate | Teacher/human high-stakes labels show learnable gap over A (.719 proxy) | lightweight gate on importance/uncertainty/frame-diff; no auto paid API | Blocked; proxy only |

## 4. Conclusions

1. Stage 10.5 produced **no teacher measurements and no distillation adoption**. Any claim of VLM-teacher benefit remains unverified.
2. The semantic evaluation shows all existing lightweight baselines (A/B/C/D/F/G, OCR rules) and a small supervised LR probe are far from the Phase 5 targets on held-out real games (AUROC ≤ .662, stream recall ≤ .175, event-type accuracy ≤ .10). The best simple signals remain frame-diff/HUD-region heuristics; Stage 9 CNN D remains anti-correlated on held-out semantic windows.
3. High-resolution ROI OCR and input-information ablation (Phase 1) are the clearest actionable findings (see `RESOLUTION_FPS_ABLATION.csv`, `FINAL_REPORT.md`): resolution buys OCR legibility, not pixel-feature accuracy; 2–5 fps low-res features plus triggered high-res ROI OCR is the sane device design.
4. Recommended next GPU run: upload `fixtures/teacher_windows.npz` and `scripts/teacher_vlm_run.py`; run Qwen3-VL-2B → 4B → 8B on one A100/L4 session; score with `score_teacher.py`; only if a teacher beats baselines on semantic held-out titles, proceed to the selective distillation table above.

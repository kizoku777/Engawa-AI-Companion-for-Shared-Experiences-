# Stage 10.5 — Real-Game Grounding and Teacher Distillation: Final Report

- **Branch / worktree:** `research/stage10.5-game-teacher-distillation` in independent worktree `C:\Users\junca\AppData\Local\Temp\opencode\stage10.5-game-teacher-distillation`, base `research/stage10-game-understanding @ 49ce508fc8160b7fcc71752c81117032ec36a24e`.
- **Output folder:** `research/real-world-cognition-lab/stage10_5/`.
- **GPU acquired:** **none.** Requests were refused: `colab --auth adc new -s engawa-s10.5-lead --gpu A100` → `Allocation refused (precondition failed)` (14:45). The concurrent session `engawa-s11-lead` (L4) was active throughout (14:00–end) and was not touched. **Stage 10.5 created no GPU session, used 0 CU, and has no own session to stop.** Work proceeded on local CPU as instructed.
- **No paid external API calls.** Observe/react only; no game control/input takeover; product body, `main`, existing research branches/worktrees untouched.
- **Date:** 2026-12-20.

## 1. Executive summary

Stage 10.5 targeted Stage 10's unmet real-game grounding and teacher-distillation goals. CPU-only preparation and evaluation were completed; **the VLM teacher comparison and VLM distillation could not be executed because no GPU was obtainable**. No results are fabricated and no teacher benefit is claimed.

Key measured findings:

1. **Input information (Phase 1, `RESOLUTION_FPS_ABLATION.csv`):** higher resolution does **not** improve cheap visual features (frame-diff/ScreenChangeAnalyzer/HUD-region AUROC is essentially flat from 160×90 to 960×540 at 1 fps), but **dramatically improves OCR legibility**: WinOCR non-empty text rose 5.7% → 16.7% → 40.0% → 52.0% across 160×90/320×180/640×360/960×540, and **64.4%** with native-resolution HUD ROI (top 28% + bottom 36%); digit-frame rate 2.25% → 50.9%; OCR numeric-change proxy AUROC .489 → **.7058** (960×540) / .683 (native ROI, higher recall .718 vs .571). Higher FPS gives modest proxy AUROC gain for frame-diff (max .688→.709, mean .687→.726) and HUD-region (.574→.649–.669), while ScreenChangeAnalyzer degrades (.587→.534); 640/960 visual features cost 10.1/25.8 ms p50 vs 1.7/2.8 ms for 160×90/320×180. **Design conclusion: low-resolution visual features at 2–5 fps + triggered high-resolution/native HUD-ROI OCR, not high-res CNN over all frames.**
2. **Real-game semantic dataset (Phase 2, `REAL_GAME_DATASET_REPORT.md`):** **146 evidence-grounded real-game events** were annotated across 9 games / 9 video keys, covering all 10 required event types (damage 36, death 37, reward 34, heal 14, warning 8, victory 7, comeback 3, revive 3, defeat 2, retry 2), split by game title: 66 train-title / 70 held-out test-title / 10 unseen-extra-title events, plus 98 event-free negative windows. **This is below the 200–500 stretch target** and is an analyst/OCR-assisted frame-inspection dataset with timestamps + visible evidence thumbnails (`fixtures/semantic_evidence.npz`), **not human ground truth and not teacher-VLM labels**. No game-state logs exist for these public recordings; on-screen HUD/overlays were the observed state.
3. **Teacher comparison (Phase 3):** **not executed** — Qwen3-VL-2B/4B/8B and DINOv2-small rows in `TEACHER_COMPARISON.csv` are explicit `NOT_EXECUTED_GPU_BLOCKED`. A 258-window teacher fixture (`fixtures/teacher_windows.npz`: 54 synthetic onset + 120 semantic events + 68 semantic negatives + 16 natural proxy windows, 4 timestamped frames each, no future frames in synthetic/semantic windows) and runner/scorer are ready for a GPU rerun.
4. **Selective distillation (Phase 4, `DISTILLATION_REPORT.md`):** not attempted from a VLM teacher (no teacher evidence). CPU-only probes show (a) held-out semantic-window AUROC is at most **.662** (F HUD-region; A .644, C .657, B .615, G .536, D .340 anti-correlated); a supervised LR probe trained on train-title semantic events reaches only .582 and is **not adopted**; (b) continuous stream detection on held-out videos (13.32 min, 80 events) reaches recall **2.5–17.5%** with 0.375–3.754 unmatched detections/min — **no model adopted**; (c) event-type accuracy is 0% for Stage 10 GameUI-Net and 10% for a small LR on 10 classes — unsolved; (d) an HGB high-res OCR selector using low-res features gets AUROC .621 for digit-bearing frames, catching 31–35% of informative frames at 10% call rate — useful enrichment but misses too many to adopt aggressive OCR skipping; (e) high-stakes/DeepSeek-consultation proxy AUROC is best for raw frame-diff (.719), G .485 — no gate model adopted, no DeepSeek API call made.
5. **Phase 5 acceptance targets were not met by any tested method** on held-out semantic titles: AUROC ≥ .80 (best .662), Precision ≥ .85 (best .755 at window level; recall high only because thresholds are loose), stream Recall ≥ .85 (best .175), false triggers ≤ .5/min (best G .375/min but recall .013; all others 0.68–3.75/min). Duplicate rate is 0% by cooldown construction but meaningless at near-zero recall. The Android size budget (≤10 MB) is satisfied by existing Stage 10 candidates (G 484k params, 0.52 MB INT8; TCN 0.16 MB; ~0.68 MB combined) and no new model is adopted.
6. **Stage 10's failure persists on semantic real-game events.** D (Stage 9 CNN) is anti-correlated (AUROC .340 held-out / .146 test-title); G (Stage 10 GameUI-Net) is .536; synthetic strength still does not transfer. The honest verdict is that real-game grounding remains unsolved at the target level, and the missing teacher comparison is the largest unexecuted item.

## 2. Phase-by-phase status

| Phase | Deliverable / result | Status |
|---|---|---|
| 1 Input info | `RESOLUTION_FPS_ABLATION.csv`, `results/phase1_resolution_fps.json`, `scripts/phase1_resolution_fps.py`: 4 resolutions × 1/2/5/10 fps on 16 videos (13 labeled, 1,037 one-second proxy windows), HUD/native ROI OCR separated; features vs OCR yield/latency/bandwidth. | **Done (measured, CPU proxy)** |
| 2 Real-game data | `REAL_GAME_DATASET_REPORT.md`, `inputs/semantic_events.json`, `fixtures/semantic_evidence.npz`, `results/semantic_dataset_stats.json`: 146 events + 98 negatives, title-separated splits, evidence/confidence/subject fields. | **Done but short of 200–500; not human GT; no game telemetry** |
| 3 VLM teachers | `scripts/teacher_vlm_run.py`, `scripts/score_teacher.py`, `fixtures/teacher_windows.npz`, `TEACHER_COMPARISON.csv`: Qwen3-VL-2B/4B/8B + DINOv2 NOT_EXECUTED; fixture/runner/scorer ready. | **Blocked (GPU refused)** |
| 4 Selective distillation | `DISTILLATION_REPORT.md`, `scripts/eval_semantic.py`, `scripts/probe_roi_and_gate.py`, `results/semantic_eval.json`, `results/roi_selector.json`, `results/consult_gate_probe.json`: no VLM distillation (no teacher); CPU probes tested and rejected for adoption. | **Blocked for VLM part; CPU probes done/rejected** |
| 5 Acceptance eval | `MODEL_COMPARISON.csv`, `FAILURE_ANALYSIS.md`: held-out window AUROC/P/R/F1/CIs, per-split, event-type, continuous-stream recall/FP per min/duplicate, ROI/gate proxies; all targets missed; no model adopted; Android budget/handoff documented. | **Done (targets missed)** |
| Constraints | `CU_USAGE.md`: 0 CU, no own session, A100/L4/T4 unavailable due to concurrent `engawa-s11-lead`; no paid API; branch isolated. | **Compliant** |

## 3. Phase 1 — resolution / FPS ablation (key numbers)

Full table in `RESOLUTION_FPS_ABLATION.csv` (16 full-frame resolution × FPS rows + 4 native-ROI OCR rows; AUROC vs Stage 8 OCR numeric-token-change proxy labels on 13 labeled videos, 1,037 one-second windows, 687 positives — automatic proxy labels, **not human GT**).

**Visual features (max over 1 s window; mean aggregation in CSV):**

| Resolution | Feature latency p50/p95 (ms) | A @1fps → @10fps | B @1fps → @10fps | F @1fps → @10fps | Uncompressed MB/min @2 fps / @10 fps |
|---|---|---|---|---|---|
| 160×90 | 1.73 / 3.82 | .6875 → .7087 | .5865 → .5407 | .5740 → .6693 | 5.18 / 25.92 |
| 320×180 | 2.81 / 5.26 | .6869 → .7086 | .5792 → .5331 | .5688 → .6588 | 20.74 / 103.68 |
| 640×360 | 10.06 / 12.08 | .6870 → .7093 | .5794 → .5327 | .5660 → .6531 | 82.94 / 414.72 |
| 960×540 | 25.82 / 29.62 | .6872 → .7100 | .5789 → .5338 | .5644 → .6489 | 186.62 / 933.12 |

- Resolution effect on A/B/F is ≤ .01 AUROC at every FPS: **no evidence high-resolution pixel features are needed** for these baselines. FPS 1→10 adds ~+0.02–0.04 (A, mean aggregation) and ~+0.08–0.10 (F max); 2–5 fps capture most of the gain at 2–5× lower compute than 10 fps. B (ScreenChangeAnalyzer) actually degrades at higher FPS because per-frame motion looks less like a HUD/subtitle event; its fixed-grid pan compensation is less stable on dense frames.
- Latency measured on local CPU single process (OpenCV default threads; not Android). Feature pipeline = frame diff + SCA port + HUD region features (same definitions as Stage 10 A/B/F), not the full CNN.

**OCR / HUD ROI (WinOCR, English-only; 1,245 frames / 16 videos; 1,037 proxy windows):**

| Setting | OCR input fed | Non-empty rate | Digit-frame rate | Numeric-change AUROC vs proxy (AP) | Proxy-positive detect / negative false-alarm | OCR latency p50 / p95 (ms) |
|---|---|---|---|---|---|---|
| 160×90 | upscaled to 480×270 | 5.70% | 2.25% | .4888 (.658) | .032 / .054 | 42.8 / 122.0 |
| 320×180 | upscaled to 480×270 | 16.71% | 8.11% | .5394 (.684) | .165 / .086 | 43.0 / 149.2 |
| 640×360 | native | 40.00% | 23.05% | .6434 (.744) | .445 / .157 | 70.5 / 206.9 |
| 960×540 | native | 51.97% | 30.28% | **.7058** (.786) | .571 / .166 | 140.1 / 331.7 |
| native ROI (top 28% + bottom 36%, ≤1920 wide) | native ROI (1920×~690 typical) | **64.42%** | **50.92%** | .6830 (.763) | **.718** / .363 | 155.0 / 448.1 |

- **High-resolution/native HUD ROI is the single biggest OCR lever** (digits 2.25%→50.9%, non-empty 5.7%→64.4%, positive detection 3.2%→71.8%). 960×540 full has the best AUROC/false-alarm trade-off; native ROI maximizes recall at higher false-alarm rate. Latencies were measured with 6 OCR worker processes running concurrently, so absolute values are inflated local-CPU proxies; relative ordering (42→140–155 ms) is meaningful. **JP/ZH OCR remains unverified (WinOCR English only); ML Kit integration is a design premise, not measured here.**

## 4. Phase 2 — semantic real-game dataset (summary; full detail `REAL_GAME_DATASET_REPORT.md`)

- 16 raw videos SHA256-verified against Stage 10 manifest; annotations from 1 fps full/HUD-strip contact sheets, RapidOCR timelines (openarena/xonotic/redeclipse/anarch), WinOCR keyword hits; evidence thumbnails for all 146 events.
- 146 events: train-title 66, held-out test-title 70, unseen-extra 10; by type damage 36, death 37, reward 34, heal 14, warning 8, victory 7, comeback 3, revive 3, defeat 2, retry 2; subject player 103 / feed-reported 37 / team 6; confidence high 87 / medium 59.
- Not human GT, not teacher labels; no game-state logs; incomplete negatives (98), sparse classes, 1 s temporal precision; below 200–500 goal. Evidence thumbnails included for traceability.

## 5. Phase 3/4 — teacher, distillation, and CPU probes

- Teacher comparison **not executed** (GPU blocked). `fixtures/teacher_windows.npz` (258 windows) + `teacher_vlm_run.py`/`score_teacher.py` ready; `TEACHER_COMPARISON.csv` contains explicit unexecuted rows and separated Stage 9 reference rows. No teacher-derived model, no distillation claim.
- CPU probes (details `DISTILLATION_REPORT.md`, data `results/semantic_eval.json`, `results/roi_selector.json`, `results/consult_gate_probe.json`):
  - Held-out semantic windows (111 = 80 events + 31 negatives): AUROC A .644, B .615, F **.662**, C .657, D .340, G .536, OCR cue .514, OCR numeric-change .534, supervised LR .582. **None reach .80**; F/A/C/D/G not adopted.
  - Continuous held-out streams (13.32 min, 80 events): recall A .025, B .050, F .100, C .000, D .125, G .013, LR .175; unmatched detections/min 0.375–3.754; **no model meets recall or false-trigger targets**.
  - Event type: G 0%, LR 10% accuracy on held-out events; **not solved**.
  - ROI/OCR selector: HGB held-out AUROC .621 for digit frames; top-10% OCR calls catch 30.8% (digit) / 62.8% (non-empty) / 34.6% (cue or digit); not sufficient for skipping, not adopted.
  - Consult-cloud gate proxy: frame-diff .719 > C .657 > F .620 > OCR ~.52 > G .485 > D .342; too weak for a learned gate; no DeepSeek API call.

## 6. Phase 5 target scorecard

| Target | Stage 10.5 measured | Verdict |
|---|---|---|
| Unknown-game AUROC ≥ .80 | Held-out semantic windows: best F .6621 [.5485, .7734]; test-title A .7486, F .7333; unseen A .2562. (Proxy-AUROC ablation in Phase 1 is on automatic OCR-number labels, not semantic events.) | **Not met** |
| Important-event Recall ≥ .85 & Precision ≥ .85 | Window-level (train threshold, loose): F P .755/R .963; C P .727/R 1.0; A P .740/R .963. Continuous stream recall .025–.175. Event-type accuracy 0–10%. | **Not met** (precision < .85; precision on real events unsolved) |
| False triggers ≤ .5/min | Continuous held-out streams: G .375/min (but 1 TP, recall .013); F 1.877/min; A 1.126/min; D 2.402/min; LR 3.754/min. | **Not met** (only trivial low-recall G) |
| Duplicate rate < 5% | 0% with 2 s cooldown, but near-zero recall makes this non-informative. | Not meaningfully demonstrated |
| Minimize unfounded important-event assertions | No generative assertion model in 10.5; semantic detectors produce many FP at loose thresholds; G event-type 0% correct; Phase14 evidence gating remains required; teacher unfounded win/loss not measured. | **Not met / unvalidated** |
| Android model total ≤10 MB (target) | Existing candidates: GameUI-Net 484,366 params (FP32 .pt 1.97 MB / ONNX 1.94 MB / static INT8 0.52 MB) + TCN 0.16 MB ≈ 0.68 MB; no new model adopted. | Size budget met; accuracy not |
| CPU load & async design report | Phase 1 latencies + Stage 10 ORT CPU p95 (2.89–3.28 ms) + async recomputation in Stage 10 reports; no device measurement. | Reported as CPU proxy |
| GPU acquisition / teacher comparison | 0 GPU sessions acquired; A100 request refused; Qwen3-VL 2B/4B/8B + DINOv2 not executed. | **Not executed (blocked)** |

## 7. Constraints, reuse, and files

- **Branch/worktree isolation:** all changes confined to `research/real-world-cognition-lab/stage10_5/` in the new worktree/branch; product code, `main`, and existing research branches/worktrees untouched.
- **CU:** 0 CU spent (cap 24, reserve 20 intact; shared balance 88.13→~86 CU decreasing solely from concurrent `engawa-s11-lead` L4 at 2.73 CU/hr). No own GPU session existed at any point; nothing for Stage 10.5 to stop. Full timeline in `CU_USAGE.md`.
- **No paid API:** 0 calls; no data sent externally.
- **Reuse:** raw videos, proxy labels, Stage 10 models/weights/fixtures referenced read-only from sibling `../stage10/`; Stage 8/9 raw videos read from local temp; new code/annotations/eval/teacher fixture live in `stage10_5/`. No product edits.

**Deliverables (under `research/real-world-cognition-lab/stage10_5/`):** `FINAL_REPORT.md`, `REAL_GAME_DATASET_REPORT.md`, `RESOLUTION_FPS_ABLATION.csv`, `TEACHER_COMPARISON.csv`, `DISTILLATION_REPORT.md`, `MODEL_COMPARISON.csv`, `FAILURE_ANALYSIS.md`, `ANDROID_INTEGRATION_HANDOFF.md`, `CU_USAGE.md`, `REPRODUCE.md`, `RESEARCH_STATE.json`, plus `SHA256SUMS.txt`, `scripts/`, `tests/test_stage10_5.py`, `inputs/semantic_events.json`, `fixtures/semantic_evidence.npz`, `fixtures/teacher_windows.npz`, `results/*.json` and raw CSV/JSON outputs.

## 8. Next steps (priority order)

1. **Acquire one GPU session** (A100 preferred / L4 fallback) once `engawa-s11-lead` finishes; upload `fixtures/teacher_windows.npz` and run Qwen3-VL-2B/4B/8B (+ optional DINOv2) via `teacher_vlm_run.py`; score teacher errors (`score_teacher.py`). For non-FPS semantic windows, re-extract native-resolution frames (current fixture uses upscaled 160×90 for those titles).
2. If and only if a teacher beats A/F/C on held-out semantic titles: distill the specific winning task(s) per `DISTILLATION_REPORT.md` §3, evaluate title-held-out with the same criteria.
3. Grow the semantic dataset toward 200–500+ events with human adjudication and multi-script OCR / game-state telemetry; add held-out titles beyond three dominant FPS/action recordings.
4. Replace/augment WinOCR with a single production OCR engine (existing ML Kit adapter or Apache-2.0 RapidOCR/PaddleOCR with JP/ZH/EN) at native HUD ROI; measure on Motorola edge 40 with async cadence.
5. Do not enable user-visible important-event assertions from current models; keep Phase 14 adapters opt-in and evidence-gated.

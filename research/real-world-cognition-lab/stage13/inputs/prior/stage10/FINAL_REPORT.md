# Stage 10 — Generalizable Game Screen Understanding: Final Report

- **Branch / worktree:** `research/stage10-game-understanding` in independent worktree `C:\Users\junca\AppData\Local\Temp\opencode\stage10-game-understanding`, base `fix/phase14-privacy-persistence @ a30a2b8` (product body, `main`, existing research branches and other worktrees untouched).
- **Output folder:** `research/real-world-cognition-lab/stage10/` (scripts, inputs, fixtures, weights, results, tests, 18 required deliverables + this report).
- **Compute:** **local CPU only, 0 CU**; no GPU session was created (A100/L4/T4 allocation refused while concurrent `engawa-s11-lead` held an L4; see `CU_USAGE.md`). No paid external LLM/VLM API. No own session exists to stop.
- **Scope:** observe / react only. No game control, autoplay, input injection or input takeover. No product code modified.
- **Date:** 2026-12-20.

## 1. Executive summary (honest verdict)

Stage 10 built and evaluated a complete game-screen-understanding research pipeline: a 16-video / 14-title public game corpus (11 titles labeled with an automatic OCR-number-change proxy), a deterministic 64-template / 18-event / JP-EN-ZH synthetic simulator with 60 s battle-state sessions, eight frame-level methods (A–H), a 484k-parameter lightweight CNN (GameUI-Net), fusion and feature ablations, title-held-out natural evaluation, temporal windows 0.5–60 s, TCN/GRU/HMM/state-machine models, a context-dependent 9-signal importance model with Phase 14 adapters, ONNX FP32/FP16/dynamic-INT8/static-INT8 export and CPU benchmarking, and virtual 15/30/60-minute integration streams.

**However, the central generalization goal was not met, and Stage 10 must not be presented as having solved real-game understanding:**

1. **Synthetic results are saturated and do not transfer.** G/H reach binary F1/AUROC 1.000 and event-type accuracy .9444 on held-out synthetic templates, yet zero-shot G drops to natural-proxy AUROC **.4736** (all labeled) / **.4606** (held-out titles). Stage 9's real-game failure is not fixed by synthetic-only training.
2. **Real open-source game proxy performance stays below target and below simple frame difference.** On 5 held-out game titles (n=578, OCR-proxy positive=368), AUROC is A frame-diff **.6846**, H fusion **.6390**, C Stage8-CNN .6228, B ScreenChangeAnalyzer .5856, F HUD tracking .5567, E OCR+rules .4891, G .4606, D Stage9-CNN .4496. Target AUROC ≥ .80: **not met** (no CI upper bound reaches .80). H fusion (natural-domain LR trained on 6 train titles) improves over C/D/B/F/E/G but **does not beat A** and is best in no held-out genre.
3. **The natural label is a proxy, not human ground truth.** `y_proxy` = OCR numeric-token-change on 1-fps frames; it marks routine score/timer/ammo ticks positive, has 65.4% positive base rate, extreme recording imbalance (Xonotic 89/89), no severity/HP/boss/comeback labels, and 195 frames from 3 extra videos are unlabeled. Thresholds tuned on synthetic val degenerate on natural games (C/E all-positive; G recall .266).
4. **OCR was effectively unavailable locally.** Tesseract binary could not be installed (admin rights); fallback `winocr` is English-only and returned non-empty text on only 56/1,245 real frames (4.5%; 9 frames with digits). JP/ZH OCR recognition is **unverified**. E's near-chance natural AUROC .4977 reflects this backend failure.
5. **Temporal models are mixed.** On synthetic 60 s sequences, simple state-machine rules (.7362 macro-F1) and 5 s window HGB (.7320) beat TCN (.6506) and GRU (.5668); HMM collapsed (macro-F1 0.0, AUROC ~chance). TCN has high AUROC (.939–1.000) but severe false-assertion rate .5552 (GRU .8992) at validation thresholds. OOD uncertainty rejection is poor (2.19% / 0.00% uncertain on synthetic OOD).
6. **Virtual 15/30/60 min integration** met duplicate-rate (<5%: 0.0%) and unmatched-detection-rate (<0.5/min: .20–.27/min) on synthetic virtual streams with precision .94–.95, but **recall .65 < .85 target**; these are virtual-time synthetic runs, not real-time Android tests.
7. **Phase 6 CPU proxy target met, device not tested.** GameUI-Net is 484,366 params: ONNX FP32 1.94 MB / FP16 0.97 MB / dynamic INT8 0.51 MB / static INT8 0.52 MB; ORT 1.32 CPU single-thread p95 3.28 / 3.25 / 3.22 / **2.89 ms** (≤10 ms proxy target met), with post-sigmoid quantization predictions identical to FP32 on the 54-window fixture. No Motorola edge 40 / Android / TFLite / NNAPI measurement exists.
8. **Teacher comparison (Qwen3-VL-4B/2B/8B, DINOv2) was not executed** because no GPU session could be created (`Allocation refused (precondition failed)`; concurrent `engawa-s11-lead` untouched; local env lacks `transformers`). No distillation attempted (precondition not demonstrated). Rows are explicit `NOT_EXECUTED_GPU_BLOCKED` in `TEACHER_COMPARISON.csv`; Stage 9 reference numbers are labelled separately.

## 2. Phase-by-phase status

| Phase | What was delivered | Status / caveat |
|---|---|---|
| 0 Survey | `OSS_TECHNOLOGY_SURVEY.md` covers Project AIRI, OpenAI VPT, MineRL (CC BY-NC-SA → rejected), MineDojo, Voyager, VideoGameBench, Gym Retro, YOLO/YOLOX, ByteTrack/SORT, MobileNetV3/EfficientNet, DINOv2, Qwen3-VL 2B/4B/8B, Tesseract/PaddleOCR/RapidOCR/WinOCR/ML Kit, template matching, Q3Vision HUD research, TCN/GRU/HMM/sktime/aeon/MiniRocket; verified licenses; observe/react only. | Done |
| 1 Corpus | 16 Commons videos → 14 titles, 10 fine-grained genres (6 coarse groups), 1,245 frames @ 1 fps 160×90; 1,050 labeled (13 videos, 11 titles, 7 genres) via inherited Stage-8 OCR-number proxy; 3 extra videos licenses verified (CC BY-SA 4.0, CC BY-SA 4.0, MIT) but unlabeled. Synthetic: 64 templates, 18 events (14 important), 432/72/108/144/72 clips, 72/16/24/36 sequences, JP/EN/ZH, exact labels with evidence/observed-vs-inferred. No human event GT; no fixed game-specific coordinates. | Partial (proxy labels only; 3 extra genres unlabeled) |
| 2 Methods A–H | A frame diff, B ScreenChangeAnalyzer port (unit-tested), C S8-CNN, D S9-CNN, E OCR+rules, F relative HUD-region tracking, G GameUI-Net (484k, synthetic-only), H fusion; game-title split (6 train / 5 held-out), per-title and per-genre breakdown, fusion ablation. | Done; targets not met on natural proxy |
| 3 Teachers | Qwen3-VL-4B/2B (8B optional) + DINOv2-small prompts with strict 8-key JSON schema and no future frames/labels; 54-window synthetic + natural teacher fixture saved (`fixtures/stage10_teacher_subset_frames.npz`). G/H subset results recorded. | **VLM/DINOv2 NOT executed (GPU blocked)**; no distillation |
| 4 Temporal | Windows 0.5/2/5/15/60 s (best 5 s .7320), TCN (39,514 params), GRU (12,746), Gaussian HMM (6 states), state machine; per-label F1/AUROC, severe assertion rates, confidence/OOD rejection; virtual 15/30/60 min streams. | Done on synthetic; poor OOD rejection; HMM collapsed |
| 5 Importance + Phase 14 | 9 required signals (`importance, novelty, urgency, surprise, uncertainty, success, failure, comeback, repeated_attempt`), context variants same `attack` .395→.502→.771→1.0 (Spearman .941; ceiling ties), evidence-gated success/failure/comeback, unknown handling, 22-float `SpontaneousSpeechGate.Features` adapter, `EmbodiedReactionScheduler` hints, `OccAppraisal.Input`; tests pass. | Done (designed synthetic scenarios; no product edits) |
| 6 Android candidate | Sizes (G 484k params; 0.51–0.52 MB INT8; TCN 0.16 MB; combined ≈0.68 MB), ONNX FP32/FP16/dyn-INT8/static-INT8, ORT CPU p95 2.89–3.28 ms, quantization accuracy check, fixed vs change-driven/adaptive ROI/async simulation (compute −44% vs fixed 2 fps all-OCR). Single-OCR-engine policy against duplicate ML Kit + new OCR. | CPU proxy only; no device/TFLite/pure-Java run |
| 7 Evaluation & targets | Known vs unknown, title-held-out, per-genre CIs/confusion matrices, virtual long-run, disclosures. | Several targets unmet; see §3 |

## 3. Phase 7 target scorecard

| Target | Measured Stage 10 result | Verdict |
|---|---|---|
| Unknown-game AUROC ≥ .80 | Held-out 5 titles: best A .6846 [.6391, .7284]; H .6390 [.5907, .6860]; no method/CI reaches .80. Natural-proxy labels are automatic (not human GT). | **Not met** |
| Important event Recall/Precision ≥ .85 | Synthetic held-out templates G/H 1.00/1.00 (controlled only). Natural held-out titles at thresholds: A P .732 / R .853 / F1 .788; H P .714 / R .698 / F1 .706; others lower/degenerate. | **Not met on real proxy**; met only on synthetic |
| Duplicate event rate **< 5%** | Virtual 15/30/60 min synthetic streams: 0.0% (0/68, 0/130, 0/263). | Met on synthetic virtual only |
| Non-important UI false triggers < .5/min | Virtual streams: .2667 / .2000 / .2667 unmatched detections per virtual min (not verified non-important-UI-only). | Met on synthetic virtual only; real unmeasured |
| Device-candidate CPU proxy p95 ≤ 10 ms | ORT CPU 1-thread: FP32 3.284 ms, FP16 3.245, dyn INT8 3.221, static INT8 2.891; torch CPU 6.429 ms; feature extractor 6.684 ms/frame. No Android device measurement. | Met as CPU proxy; device unverified |
| Minimal severe-state false assertions | Synthetic G/H: terminal missed 0/42, opposite flip 0/42, non-important called terminal 0. Temporal TCN severe false-assertion .5552, GRU .8992 at tuned thresholds. Natural severe-state error not estimable (no human labels). | Synthetic OK for G/H; temporal risky; real unvalidated |
| 15/30/60 min integration tests distinguishing real vs virtual time | Virtual synthetic streams (1,800/3,600/7,200 frames): P .941/.954/.939, R .653/.653/.650, F1 .771/.775/.768, duplicate 0%, wall 12.4/25.5/46.4 s. Real-time Android test not run. | Virtual done; real not done |
| BY GAME / GENRE / KNOWN-VS-UNKNOWN with CIs, n, confusion matrices | Per-title table (13 recordings) and per-genre pooled AUROC with 95% bootstrap CI in `GAME_UNDERSTANDING_REPORT.md` / `results/natural_genre_breakdown.json`; held-out confusion matrices in §4.4 there; synthetic known/unknown metrics in `MODEL_COMPARISON.csv`. | Done (with small-n/label caveats) |

## 4. What improved vs Stage 9 and what did not

- **Reproduced Stage 9 baselines exactly** under the masked Stage 10 protocol: A .7074, C .6674, D .5194 (all labeled), validating the protocol change to exclude unlabeled frames.
- **Improved:** H fusion (natural-domain LR on train titles) reaches .6892 overall / .6390 held-out vs D .5194/.4496 and C .6674/.6228; F1 on held-out at thresholds H .706 vs D .674 / B .485; duplicate rate 0% and decent precision (.94–.95) on synthetic virtual streams. F/HUD-tracking and B beats D on held-out titles. GameUI-Net is 484k params / 1.94 MB and exports cleanly to ONNX FP32/FP16/INT8 with sub-10 ms CPU-proxy latency; all variants agree with FP32 on the 54-window fixture.
- **Not improved / still failing:** unknown-game AUROC (best .685 vs .80 target); H does not beat A frame-diff; D still fails on real games; G trained on synthetic does not transfer; OCR backend unusable on real frames and JP/ZH unmeasured; temporal recall .65 misses 35% events; temporal severe false-assertion rates high; HMM collapsed; OOD uncertainty rejection near zero; teacher/E2E device validation absent.
- **Biggest methodological lesson:** controlled synthetic injection cannot be used as evidence of general game understanding. Stage 10 reports synthetic and real-proxy results side by side and never merges them.

## 5. Reuse vs re-research classification (prior branches)

- **A — reused directly/read-only:** 13 Stage-8/9 game videos + Stage-8 proxy labels; frozen S8/S9 CNN weights for C/D; Stage 8 `ScreenChangeAnalyzer` logic ported read-only; Stage 9 A/C/D numbers matched; Phase 14 interfaces (`SpontaneousSpeechGate.Features` 22 floats, `EmbodiedReactionScheduler`, `OccAppraisal`) and product classes read only; Stage 4–9, personality conversation/shared-memory labs, Astra Phase 15 independent review, continuous-independent-audit, and Phase 14 unified-companion reference reports consulted for context. Stage 11 acoustic branch/session not touched.
- **B — adapted/re-wrapped:** SCA Java→numpy; Stage-8 OCR proxy rule → E rule features; S8/S9 models re-evaluated under Stage 10 title split/fusion; Stage 9 teacher lessons encoded as constraints (Qwen3-VL-4B latency ~2.74 s/9.0 GB VRAM, type acc .375; Qwen3-VL-2B specificity 0; DINOv2/CLIP/SigLIP change scores .17–.41) without claiming Stage 10 measurements.
- **C — new research:** title-held-out protocol + 3 new verified Commons videos; deterministic 64-template/18-event JP-EN-ZH simulator + 60 s state sessions; GameUI-Net; clip fusion H and natural-domain H; per-genre/genre-group breakdown with CIs/confusion; fusion feature ablation; 9-signal importance + Phase 14 adapter; window/TCN/GRU/HMM/state-machine study; async/adaptive cadence simulation; virtual long-run; ONNX quantization bench; full docs/manifest/SHA.

## 6. Compliance & constraints

- **Branch/worktree:** all Stage 10 changes are confined to `research/real-world-cognition-lab/stage10/` on `research/stage10-game-understanding`; product code, `main`, other research branches and other worktrees untouched.
- **GPU budget:** 0 CU spent (cap 24, reserve 20 kept intact; shared balance 88.82 CU at final check, decreasing only due to concurrent `engawa-s11-lead`). No own GPU session created/left running; `engawa-s11-lead` not stopped/modified.
- **No paid API:** 0 calls; no data sent to external services.
- **Observe/react only:** no game control, autoplay, input injection, or input takeover code.
- **Privacy/licensing:** raw videos and teacher weights not committed; extra videos verified CC BY-SA 4.0/MIT; stage artifacts marked research-only (CC BY-SA/CC BY/GPL/PD-derived frame corpus + reused Stage 9 research-only weights); Noto CJK font (OFL-1.1) used only for synthetic rendering; AGPL/GPL/NC tools not bundled.
- **Tests:** 11/11 CPU tests pass (`python -m unittest discover -s tests -p "test_stage10_*.py" -v`); all required CSV/JSON/MD files and `SHA256SUMS.txt` generated and verified.

## 7. Deliverables index

| File | Content |
|---|---|
| `FINAL_REPORT.md` | this report |
| `OSS_TECHNOLOGY_SURVEY.md` | Phase 0 survey with verified licenses and adopt/reject decisions |
| `DATASET_MANIFEST.json` | corpus, splits, taxonomy, leakage controls, hashes, fixtures, reuse provenance |
| `GAME_UNDERSTANDING_REPORT.md` | Phases 1–2 corpus, A–H methods, synthetic/natural/title/genre/confusion results, reuse A/B/C |
| `HUD_RECOGNITION_REPORT.md` | HUD-region/SCA/OCR/GameUI-Net/fusion/template/tracking findings |
| `TEMPORAL_REASONING_REPORT.md` | windows, TCN/GRU/HMM/state machine, OOD, virtual long-run, async simulation, importance summary |
| `TEACHER_COMPARISON.csv` | G/H subset results + explicit NOT_EXECUTED_GPU_BLOCKED rows + separated Stage 9 references |
| `MODEL_COMPARISON.csv` | 54 rows: A–H synthetic/known/unknown/natural/held-out, runtime/quant variants, temporal models/windows |
| `ABLATION_RESULTS.csv` | 20 rows: H feature subsets, temporal windows, temporal model families, virtual long-run durations |
| `FAILURE_ANALYSIS.md` | detailed failures, bugs fixed, unexecuted items, what would change conclusions |
| `ANDROID_INTEGRATION_HANDOFF.md` | Motorola edge 40 target, sizes, latency/quantization, cadence/OCR policy, contract and gaps |
| `PHASE14_FEATURE_MAPPING.md` | 9 signals, context results, 22-float gate mapping, scheduler/OCC hints |
| `LICENSE_AUDIT.md` | data/model/code licenses, extra-video verification, constraints |
| `CU_USAGE.md` | GPU refusals, balances, 0 CU, consequences |
| `REPRODUCE.md` | environment, data inputs, commands, seeds, optional GPU path |
| `PROGRESS.md` / `RESEARCH_STATE.json` | execution timeline, phase status, machine-readable state |
| `SHA256SUMS.txt` | checksums of all committed Stage 10 artifacts |
| `scripts/`, `tests/`, `inputs/`, `fixtures/`, `weights/`, `results/` | code, tests, compact data, fixtures, own weights, raw result JSONs |

## 8. Next steps (priority order)

1. Obtain a GPU window (after `engawa-s11-lead` ends) to run `S10_TEACHERS="Qwen/Qwen3-VL-4B-Instruct,Qwen/Qwen3-VL-2B-Instruct"` (+ optional 8B) and `S10_DINO=1` on the saved fixture; measure schema validity, event/type accuracy, latency, VRAM; only distill if teacher clearly beats A/C/H.
2. Build a human-labelled real-game held-out set (event types, severity, benign changes) across ≥6 genres and run the same title-held-out protocol; include the 3 extra genres.
3. Fix OCR (single multi-script engine, native-resolution HUD crops, JP/ZH/EN), and re-run E/H; add per-title threshold calibration.
4. Improve temporal abstention/calibration and re-evaluate TCN/state machine on real sequences; run real-time Android/emulator tests on Motorola edge 40 including TFLite/LiteRT/NNAPI/XNNPACK and thermal/battery.
5. Keep Phase 14 integration opt-in and evidence-gated; do not enable user-visible game-event assertions from synthetic-only evidence.

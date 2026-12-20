# Stage 10 — Game Screen Understanding Report (Phases 1–2)

- Date: 2026-12-20. Branch `research/stage10-game-understanding`. Device used: local CPU only (0 CU; see `CU_USAGE.md`).
- All code: `scripts/s10_common.py`, `scripts/simulator.py`, `scripts/stage10_gpu_core.py`, `scripts/ablation_fusion.py`, `scripts/natural_breakdown.py`.
- Raw measurements: `results/core_results.json` (elapsed **442.3 s** on CPU), `results/real_ocr_proxy.json`, `results/real_ocr_text.json`, `results/fusion_ablation.json`, `results/natural_genre_breakdown.json`, and derived `MODEL_COMPARISON.csv`, `ABLATION_RESULTS.csv`.

## 1. What was built (Phase 1)

### 1.1 Real open-source game corpus (proxy labels only)

- **16 public Wikimedia Commons gameplay videos → 14 game titles**, sampled at **1 fps, 160×90 RGB**, first 90 s per video → **1,245 frames** committed as `inputs/games_s10_frames.npz`.
- **13 videos / 11 titles** are reused from Stage 8/9 (`inputs/reused_stage9/`), with their existing **Stage-8 OCR numeric-token-change proxy labels** (`y_proxy`): **1,050 labeled frames**, 687 positive (65.4%), 363 negative.
- **3 extra videos / 3 titles** (Bob's game, Piano Tiles, Junk Runner 64; 195 frames, licenses verified on Commons: CC BY-SA 4.0 / CC BY-SA 4.0 / MIT) were added to widen genre coverage. They are **unlabeled** (`y_proxy = -1`) and excluded from all natural-proxy metrics (local `winocr` English-only OCR and the `fill_extra_proxy_labels` gate restricted labeling to Tesseract; no Tesseract binary was installable locally).
- **Genres:** 10 fine-grained labels — `fps`, `racing`, `rts_strategy`, `strategy_artillery`, `platformer_action`, `action_runner`, `platformer_puzzle`, `puzzle`, `puzzle_rhythm`, `sandbox_survival` — grouped into 6 coarse groups (`fps`, `racing`, `strategy`, `action_platformer`, `puzzle`, `sandbox_survival`). Meets "≥6 genres / ≥12 titles" on paper, but **only 11 titles have labels and all labels are machine proxies**.
- **What the real label is and is not:** `y_proxy = 1` when OCR numeric tokens on a frame differ from the previous 1 fps frame. This is an *automatic UI-number-change proxy*, **not human event ground truth**; it marks benign score/timer/ammo changes as positive and cannot distinguish victory from a routine score tick. It is inherited from Stage 8 for the 13 videos, not newly human-annotated.
- **Game-title split used for natural-domain evaluation:** 6 train titles (Hedgewars, Minetest/Luanti, OpenArena, SuperTux, SuperTuxKart, Xonotic) vs **5 held-out test titles** (0 A.D., Tux Racer, Red Eclipse, Anarch, Gigalomania). Recordings of the same game stay in the same split. Natural held-out test frames: **n = 578, positive = 368** (includes first frames of videos; per-recording tables exclude the first frame, n = 571).
- **Languages:** synthetic UI text covers **JP / EN / ZH**; real game videos are mostly EN/JA UI at 160×90. Local OCR (`winocr`) recognized English only and often returned empty text on CJK synthetic frames, so **JP/ZH OCR recognition was not effectively measured** (see `HUD_RECOGNITION_REPORT.md`).

### 1.2 Synthetic testbed (explicitly synthetic − not real-game evidence)

- Deterministic simulator: **64 held-out-safe templates** (train 36 / val 8 / test_known 8 / test_unknown 12; templates disjoint by style/palette/HUD side, JP/EN/ZH strings), **18 event types** (14 important: `hp_low, heal, warning, attack, enemy_spawn, boss_spawn, death, revive, victory, defeat, comeback, reward, mission_progress, repeated_failure`; 4 non-important: `normal_play, benign_change, menu, loading`).
- **Clips:** 20 frames @ 2 fps (10 s), 160×90, onset at frame 8 (4 s); 432 train (24/event on train templates), 72 val (4/event), 108 test_known (6/event), 144 test_unknown (8/event), 72 calibration (train templates, separate seeds). Clip-level binary label = event ∈ important set; all 14 important events count positive, all 4 benign/normal count negative.
- **Temporal sessions:** 120 frames @ 2 fps (60 s) with 10 frame-state labels (`advantage, danger, healing, win, loss, repeated_failure, improvement, sudden_change, comeback, calm`), scenarios `comeback_win, defeat_repeat, boss_win, calm_long, heal_clutch, unknown_pattern`; train 72 / val 16 / test_known 24 / test_unknown 36 sequences + 8 OOD `unknown_pattern` sequences.
- Exact synthetic labels come from the generator (`meta` includes `observed` vs `inferred`, evidence string, timestamp). They test **pipeline mechanics**, not real-game generalization.

## 2. Methods compared (Phase 2)

| ID | Method | Notes |
|---|---|---|
| A | Frame difference | mean absolute pixel difference between consecutive frames |
| B | Existing `ScreenChangeAnalyzer` logic | numpy port of product Java analyzer (`s10_common.screen_change_analyze`): HUD/subtitle/scene-cut classification + scores, verified by unit tests |
| C | Stage 8 CNN | frozen `inputs/reused_stage9/s8_vis_cnn.pt` |
| D | Stage 9 CNN | frozen `inputs/reused_stage9/s9_vis_cnn.pt` (the Stage 9 model with real-game AUROC .5194 in Stage 9) |
| E | OCR + rules | OCR numeric-token change + JP/EN/ZH keyword cues (`s10_common.ocr_rule_features`) |
| F | HUD region tracking heuristic | border vs center luma difference, HUD edge/gap delta; **no game-specific fixed coordinates**, works on relative screen regions |
| G | GameUI-Net (lightweight CNN) | 7-ch input (cur RGB 3 + prev RGB 3 + abs-diff 1), 160×90, 5 conv blocks base 24 (484,366 params, 1.97 MB fp32, 1.94 MB ONNX fp32), 18-class head + important head + 3 aux heads; trained on synthetic train templates only (5 epochs CPU) |
| H | Fusion | clip-level logistic regression on 11 features (G imp prob/max class prob/class entropy + A/B/F/E features), trained on synthetic calibration clips; **natural-domain variant** refits the same 11-feature LR on train-title labeled frames only (title-held-out test) |

Important: all thresholds are tuned on synthetic `val`, never on test clips or held-out titles.

## 3. Synthetic held-out-template results (controlled, NOT real-game evidence)

252 test clips (known+unknown; 196 important / 56 non-important):

| Method | Precision | Recall | F1 | AUROC | F1 known | F1 unknown | AUROC known | AUROC unknown |
|---|---|---|---|---|---|---|---|---|
| A frame diff | .8291 | .9898 | .9023 | .3943 | .9032 | .9016 | .3631 | .4182 |
| B ScreenChangeAnalyzer port | .8381 | .8980 | .8670 | .8044 | .8471 | .8814 | .7438 | .8523 |
| F HUD region tracking | .8414 | .9745 | .9031 | .7526 | .9121 | .8963 | .7063 | .7893 |
| E OCR+rules | .7778 | 1.0000 | .8750 | .5405 | .8750 | .8750 | .5409 | .5431 |
| C Stage8-CNN | .7742 | .9796 | .8649 | .3410 | .8632 | .8661 | .3299 | .3499 |
| D Stage9-CNN | .7895 | .9949 | .8804 | .7074 | .8783 | .8819 | .6815 | .7299 |
| G GameUI-Net | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 |
| H fusion | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 |

- **G / H event type:** accuracy .9444, macro-F1 .9259 on combined known+unknown (identical for known-only and unknown-only). The *only* error is **`benign_change` → `normal_play` (0/14 correct)** — benign UI changes have no distinguishing cue and are indistinguishable from normal play, though both are non-important. Binary important-event P/R = 1.0/1.0.
- **Severe-state checks (synthetic):** G and H both have 42 terminal clips (death/defeat/victory), terminal missed rate 0.0, opposite-terminal flip rate 0.0, non-important clips called terminal = 0. These are synthetic, exact-label numbers and do **not** estimate natural severe-state error.
- **Why G is perfect here:** test_unknown holds out template styles, but all splits share the same renderer, overlay semantics and noise process. This near-ceiling result is a **red flag for benchmark realism**, not a deployment claim. The natural proxy below shows the opposite extreme.

### 3.1 H fusion feature-subset ablation (synthetic, `results/fusion_ablation.json`)

Same calibration/val protocol, evaluated on 252 synthetic test clips (108 known + 144 unknown):

| Variant | Features | Precision | Recall | F1 | AUROC |
|---|---|---|---|---|---|
| G_only | G imp, max class prob, class entropy (3) | 1.000 | 1.000 | 1.000 | 1.000 |
| G+A_frame_diff | + frame diff (4) | 1.000 | 1.000 | 1.000 | 1.000 |
| G+B_screen_change | + sc_conf, sc_hud (5) | 1.000 | 1.000 | 1.000 | 1.000 |
| G+F_hud_tracking | + 3 HUD features (6) | 1.000 | 1.000 | 1.000 | 1.000 |
| G+E_ocr | + OCR cue/num features (5) | 1.000 | 1.000 | 1.000 | 1.000 |
| G+A+B+F | G + A/B/F features (9) | 1.000 | 1.000 | 1.000 | 1.000 |
| G+A+B+F+E_full_H | all 11 features | 1.000 | 1.000 | 1.000 | 1.000 |
| no_G_A+B+F+E | rule/OCR features only (8) | .861 | .9796 | .9165 | .6989 |

The ablation is **saturated by design**: any G-containing subset is perfect on synthetic data, so it cannot tell which auxiliary features help. It does show that non-learned rules+OCR reach F1 .9165 / AUROC .6989 without G on synthetic. A natural-domain ablation was **not run** (only the full natural H was fitted); this is a limitation.

## 4. Real open-source game proxy results (automatic labels, NOT human GT)

### 4.1 Overall labeled frames (13 videos / 11 titles; n = 1,050 frames, 687 positive)

| Method | AUROC (95% bootstrap CI) | AP | Δ vs Stage 9 protocol |
|---|---|---|---|
| A frame diff | **.7074** [.6746, .7397] | .7957 | reproduces Stage 9 .7074 |
| C Stage8-CNN | .6674 [.6355, .6992] | .7870 | reproduces Stage 9 .6674 |
| D Stage9-CNN | **.5194** [.4875, .5568] | .6707 | reproduces Stage 9 .5194 (failure replicated) |
| B ScreenChangeAnalyzer port | .5992 [.5611, .6338] | .7098 | new Stage 10 comparison |
| F HUD region tracking | .5771 [.5411, .6090] | .7097 | new |
| E OCR+rules (winocr EN, 160×90) | .4977 [.4897, .5073] | .6535 | new; near chance |
| G GameUI-Net (zero-shot from synthetic) | .4736 [.4347, .5109] | .6352 | new; **fails to transfer** |
| H fusion (natural-domain LR, train-title fit) | **.6892** [.6533, .7208] | .7880 | new; improves over D/C/B/F/E/G but **below A** |

### 4.2 Held-out game titles (5 titles, n = 578, 368 positive)

| Method | AUROC (95% bootstrap CI) | AP |
|---|---|---|
| A frame diff | **.6846** [.6391, .7284] | .7555 |
| H fusion (natural LR trained on 6 other titles) | .6390 [.5907, .6860] | .7293 |
| C Stage8-CNN | .6228 [.5762, .6647] | .7537 |
| B ScreenChangeAnalyzer port | .5856 [.5273, .6317] | .6759 |
| F HUD region tracking | .5567 [.5076, .6051] | .6680 |
| E OCR+rules | .4891 [.4745, .5034] | .6331 |
| G GameUI-Net | .4606 [.4193, .5093] | .6180 |
| D Stage9-CNN | .4496 [.4082, .4943] | .6158 |

### 4.3 Per-recording proxy AUROC (by game; first frames excluded per recording)

| Key | Game (split) | n / pos | A | B | C | D | E | F | G | H |
|---|---|---|---|---|---|---|---|---|---|---|
| hedgewars | Hedgewars (train) | 89 / 34 | .574 | .542 | .627 | .518 | .500 | .398 | .677 | .496 |
| minetest | Minetest/Luanti (train) | 40 / 5 | .663 | .600 | .726 | .817 | .500 | .223 | .480 | .691 |
| stk | SuperTuxKart (train) | 70 / 57 | .628 | .633 | .614 | .651 | .500 | .683 | .378 | .679 |
| openarena | OpenArena (train) | 89 / 88 | .693 | .114 | 1.000 | .705 | .534 | .886 | .023 | .761 |
| xonotic | Xonotic (train) | 89 / 89 | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a |
| supertux | SuperTux (train) | 89 / 46 | .448 | .517 | .497 | .462 | .500 | .492 | .494 | .570 |
| 0ad_alpha12 | 0 A.D. (test) | 89 / 70 | .490 | .433 | .437 | .468 | .488 | .411 | .572 | .480 |
| tuxracer_ingo | Tux Racer (test) | 64 / 34 | .531 | .531 | .562 | .684 | .492 | .570 | .533 | .475 |
| tuxracer_path | Tux Racer (test) | 62 / 48 | .411 | .530 | .569 | .414 | .500 | .595 | .445 | .448 |
| 0ad_test | 0 A.D. (test) | 89 / 65 | .503 | .558 | .563 | .605 | .500 | .422 | .562 | .514 |
| redeclipse | Red Eclipse (test) | 89 / 80 | .751 | .544 | .789 | .529 | .500 | .661 | .435 | .704 |
| anarch | Anarch (test) | 89 / 44 | .720 | .581 | .600 | .422 | .478 | .465 | .536 | .704 |
| gigalomania | Gigalomania (test) | 89 / 27 | .710 | .650 | .622 | .525 | .500 | .446 | .520 | .605 |

- `xonotic` has **89/89 positive frames** (every transition changed numbers) → AUROC undefined; this also inflates E's trivial "predict positive always" behavior. `openarena` 88/89 positive → heavily imbalanced and unstable AUROCs.
- **H (natural LR) beats A on only 2 of 7 held-out test recordings** (0 A.D. test recording .514 vs .503; Tux Racer Path .448 vs .411) and loses on the other five. There is **no evidence that H reaches the AUROC ≥ .80 target**; held-out AUROC .639 (95% CI .591–.686) is below A's .685.
- Natural-proxy binary confusion matrices at synthetic-val thresholds (A–G) and train-title-tuned threshold (H), by fine-grained genre and coarse group, with n and bootstrap CIs, are in `results/natural_genre_breakdown.json` and summarised below (filled by `natural_breakdown.py`).

### 4.4 Genre-level natural proxy AUROC (pooled frames; 95% bootstrap CI in JSON; `results/natural_genre_breakdown.json`)

Only 7 fine-grained genres have labeled videos; the 3 extra genres (`puzzle`, `puzzle_rhythm`, `action_runner`) are **unlabeled** and have no AUROC. n = labeled frames / proxy positives.

**All labeled titles (11 titles):**

| Genre (coarse group) | n / pos | A | B | C | D | E | F | G | H |
|---|---|---|---|---|---|---|---|---|---|
| fps | 270 / 257 | **.7734** | .4490 | .7749 | .6184 | .5117 | .6678 | .3041 | .7351 |
| platformer_action (action_platformer) | 180 / 90 | .6351 | .5521 | .5598 | .4577 | .4889 | .4547 | .5072 | **.6295** |
| platformer_puzzle (puzzle) | 90 / 27 | **.7143** | .6420 | .6161 | .5273 | .5000 | .4421 | .5168 | .5991 |
| racing | 199 / 139 | .5309 | .5132 | .6146 | .5053 | .4730 | .5673 | .4297 | **.5248** (best of weak) |
| rts_strategy (strategy) | 180 / 135 | .5409 | .5111 | .4632 | .5412 | .4962 | .4133 | .5669 | .5317 |
| sandbox_survival | 41 / 5 | .6722 | .5944 | .7278 | **.8000** | .5000 | .2278 | .4722 | .6889 |
| strategy_artillery (strategy) | 90 / 34 | .5814 | .5341 | .6334 | .5189 | .5000 | .3965 | **.6791** | .4958 |

**Held-out titles only (5 titles: 0 A.D., Tux Racer, Red Eclipse, Anarch, Gigalomania):**

| Genre | n / pos | A | B | C | D | E | F | G | H |
|---|---|---|---|---|---|---|---|---|---|
| fps (Red Eclipse) | 90 / 80 | .7762 | .4994 | **.7975** | .4825 | .5000 | .6750 | .3975 | .7100 |
| platformer_action (Anarch) | 90 / 44 | .7263 | .5729 | .6087 | .4150 | .4783 | .4684 | .5247 | **.7100** |
| platformer_puzzle (Gigalomania) | 90 / 27 | **.7143** | .6420 | .6161 | .5273 | .5000 | .4421 | .5168 | .5991 |
| racing (Tux Racer ×2) | 128 / 82 | .5292 | .5012 | **.5880** | .5620 | .4706 | .5557 | .4557 | .4981 |
| rts_strategy (0 A.D. ×2) | 180 / 135 | .5409 | .5111 | .4632 | **.5412** | .4962 | .4133 | .5669 | .5317 |

- No genre reaches .80 on held-out titles for any method; most genres sit at .50–.71 for all methods. Racing and RTS strategy are near chance for every method. A is the best/tied-best of the fusion-and-baseline set in platformer_action (.726), platformer_puzzle (.714), racing (.529; C .588 is best there) and rts_strategy (.5409 vs D .5412); C is best on FPS (.7975). **H is not the best method in any held-out genre** (best placements: .710 FPS, .710 platformer_action, both below A/C in those genres).
- **Held-out binary confusion at thresholds** (A–G threshold tuned on synthetic val; H threshold tuned on train-title natural frames; n = 578, pos = 368; from `natural_genre_breakdown.json`):

| Method | Threshold | TP / FP / FN / TN | Precision | Recall | F1 |
|---|---|---|---|---|---|
| A frame diff | .0070 | 314 / 115 / 54 / 95 | .7319 | .8533 | .7880 |
| B ScreenChangeAnalyzer | .1913 | 141 / 72 / 227 / 138 | .6620 | .3832 | .4854 |
| C Stage8-CNN | .0000 | 368 / 210 / 0 / 0 | .6367 | 1.0000 | .7780 (degenerate all-positive) |
| D Stage9-CNN | .0022 | 279 / 181 / 89 / 29 | .6065 | .7582 | .6739 |
| E OCR+rules | .0000 | 368 / 210 / 0 / 0 | .6367 | 1.0000 | .7780 (degenerate all-positive) |
| F HUD tracking | .0046 | 253 / 108 / 115 / 102 | .7008 | .6875 | .6941 |
| G GameUI-Net | .6252 | 98 / 53 / 270 / 157 | .6490 | .2663 | .3776 |
| H fusion (natural LR) | .4358 | 257 / 103 / 111 / 107 | .7139 | .6984 | .7060 |

Thresholds tuned on synthetic val do not transfer to natural base rates (C/E predict everything positive; G recall collapses to .266). No method meets precision and recall ≥ .85 on held-out real-game titles.

## 5. Teacher-subset cross-check (G/H only; VLM teachers not executed)

On the saved 54-window synthetic unknown-template fixture (42 important / 12 non-important), G and H reach detection accuracy 1.00, important recall 1.00, specificity 1.00, event-type accuracy on important 1.00. G predicts `unknown` on the 12 non-important clips (unknown rate .2222, unknown correct rate 1.00); H never predicts unknown (unknown correct rate .7778). On the 16-window natural proxy fixture (12 positive / 4 negative proxy labels), G detection accuracy .5625 (recall .50, specificity .75, Brier .243) and H .6250 (recall .50, specificity 1.00, Brier .181). **n = 16 is far too small** for a conclusion. Qwen3-VL / DINOv2 teacher rows were **not executed** (GPU blocked, see `CU_USAGE.md` and `TEACHER_COMPARISON.csv`).

## 6. Genre / game / known-vs-unknown findings and target status

- **Known vs unknown (synthetic templates):** G/H hold at 1.00 binary F1/AUROC for both; baselines vary (D .878/.882 F1; B .847/.881; F .912/.896). Held-out template style does not break G/H on synthetic clips.
- **Known vs unknown (real titles):** every method loses AUROC when restricted to the 5 held-out game titles (A .707→.685; C .667→.623; B .599→.586; F .577→.557; D .519→.450; G .474→.461; H .689→.639). H's train-title fit drops from .689 overall to .639 held-out (the overall figure includes train titles and is optimistic for unseen games).
- **Phase 7 target check (natural open-source proxy):**
  - Unknown-game AUROC ≥ .80: **not met** (best held-out A = .6846; H = .6390; 95% CI upper bounds .728/.686).
  - Important-event Recall/Precision ≥ .85: **not met** on natural proxy; on synthetic **met** (G/H 1.00/1.00) but that is a controlled test, not real-game evidence.
  - Duplicate event rate <5% / non-important UI false triggers <0.5/min: only measured on synthetic virtual streams (see `TEMPORAL_REASONING_REPORT.md` / `ABLATION_RESULTS.csv`); **no real-game event-level measurement** exists because the real corpus has no human event timestamps.
  - CPU proxy p95 ≤ 10 ms: **met on local CPU proxy** (ORT single-thread fp32 3.28 ms p95; static INT8 2.89 ms; torch CPU 6.43 ms in export bench / 7.88 ms in core run) — **not Android-device validated**.
  - Minimal severe-state false assertions: synthetic terminal flip/miss = 0, but natural severe-state claims are **not validated** (no human severity labels; only proxy). H/G do not emit ungrounded win/loss on real frames by design of the real pipeline (the natural proxy checks only OCR-number change).

## 7. Reuse vs re-research classification (A/B/C)

- **A (reused directly, read-only / copied unmodified):** Stage-8/9 real-game corpus frames and Stage-8 proxy labels (`inputs/reused_stage9/games_s9_frames.npz`, `games_meta.json`, `game_proxy_frames.csv`); frozen S8/S9 CNN weights for baselines C/D; Stage-8/9 results as reference numbers (A .7074, C .6674, D .5194 reproduced exactly under the masked Stage 10 protocol); product `ScreenChangeAnalyzer` logic ported read-only (unit-tested); Phase 14 interfaces (`SpontaneousSpeechGate.Features` 22 floats, `EmbodiedReactionScheduler`, `OccAppraisal`) referenced without modification.
- **B (adapted / reused component with new wrapper):** ScreenChangeAnalyzer Java→numpy port; Stage 8 proxy label rule extended conceptually as E OCR rules (not re-labelled on extra videos because Tesseract unavailable); Stage 9 S8/S9 CNNs re-evaluated under the Stage 10 title split and natural fusion; Stage 9 teacher-comparison lessons (Qwen3-VL-4B latency/accuracy, Qwen3-VL-2B specificity 0, DINOv2/CLIP/SigLIP change failure) encoded as Stage 10 prompts/cautions without rerunning them.
- **C (new Stage 10 research):** game-title split protocol with 3 new Commons videos and verified licenses; deterministic 64-template / 18-event / JP-EN-ZH simulator and 60 s temporal sessions; GameUI-Net (484k params); clip-level fusion H and natural-domain H; per-genre/genre-group natural breakdown and held-out-title reporting; fusion feature ablation; context-dependent 9-signal importance model; temporal windows 0.5–60 s, TCN/GRU/HMM/state-machine comparisons; Phase 14 adapters; CPU ONNX/quantization benchmark; 15/30/60-min virtual long-run and async cadence simulation.
- **Prior branches consulted read-only:** Stage 4–9 (continuous cognition → Stage 9 integrated perception), personality-conversation-lab, personality-shared-memory-lab/GPU lab, Astra Phase 15 independent review, Phase 14 unified companion / privacy-fix, continuous-independent-audit, Stage 11 acoustic branch exists on origin but was **not touched** (its concurrent GPU session blocked Stage 10 allocation).

# Stage 10.6 — Semantic Game Understanding Report

- Branch `research/stage10.6-semantic-game-distillation` (base `cef05dd`). Outputs: `results/dataset_v2_stats.json`, `results/v2_window_eval.json`, `results/v2_window_rows.json`, `results/feature_teacher_eval.json`, `TEACHER_COMPARISON.csv`, `MODEL_COMPARISON.csv`, `ABLATION_RESULTS.csv`.
- **Status:** Phase 1 dataset v2 expanded and evaluated on available baselines/feature teachers; **VLM teacher comparison (Qwen3-VL/InternVL) was pending at report drafting** (L4 session later acquired; see `FINAL_REPORT.md`/`TEACHER_FAILURE_ANALYSIS.md` for final execution status). Synthetic/test splits are kept separate; no synthetic success is called real-game understanding.

## 1. Evaluation dataset v2 (title-level train / val / final_test)

| Dimension | Counts |
|---|---|
| **Total events** | **865** = **147 analyst semantic events** (Tier 1) + **718 OCR-proxy HUD-change events** (Tier 2) + 164 negative windows |
| Semantic tier by type | damage 36, death 37, reward 34, heal 14, warning 9, victory 7, comeback 3, revive 3, defeat 2, retry 2 |
| Semantic tier by split | train 63 / **val 13** / **final_test 71** |
| OCR-proxy tier by split | train 216 / val 134 / final_test 368 |
| Total events by split | train 279 / val 147 / final_test 439 |
| Title-level split | **train:** Xonotic, OpenArena, Hedgewars, Minetest/Luanti • **val:** SuperTux, SuperTuxKart, Junk Runner 64, Bob's game, Piano Tiles • **final_test:** 0 A.D., Tux Racer, Red Eclipse, Anarch, Gigalomania |
| New in 10.6 | Re-split to 3 title-level splits; +1 Red Eclipse low-time warning (t=64 "one minute remains" RapidOCR) → 147 semantic; added 718 OCR-proxy events; 164 negatives |
| Label tiers | `analyst_semantic` = Stage 10.5 analyst/OCR-assisted frame-inspection + 1 new warning (**NOT human crowd/expert GT, NOT teacher labels**); `ocr_proxy` = automatic Stage 10 `y_proxy` positives (687) + Phase 1 WinOCR numeric changes on 3 extra videos (**automatic proxy, NOT human/teacher GT**) |
| Leakage controls | game-title disjoint splits; final_test never used for fit/selection/tuning; teacher/eval windows spaced ≥6 s and non-overlapping within video; windows use only frames ≤ t; OCR/past context automatic (no labels/future); evidence thumbnails separate from prompts |

Coverage gaps: no real semantic events in 0 A.D., Minetest, SuperTuxKart, Tux Racer (Ingo), Gigalomania, Piano Tiles; `defeat/retry/revive/comeback` ≤3 each; 147 semantic events below 500–2,000 if counting semantic tier alone — the 865 total relies on 718 OCR-proxy HUD-change events, which are a different label tier and must not be called semantic GT. No real RPG/grand-strategy/simulation gameplay video was added in Stage 10.6 (survey only); genre coverage remains FPS/action-platformer/racing/RTS/strategy-artillery/puzzle/sandbox/rhythm.

### 1.1 Teacher windows v2 (`fixtures/teacher_windows_v2.npz`, 294 windows, 19.4 MB)

Sources: 66 semantic events + 125 proxy events + 33 semantic negatives + 54 synthetic onset + 16 Stage 10 natural proxy. Splits: final_test 93, val 58, train 73, synthetic 54, natural_proxy 16. 245 important / 49 non-important. Each window: 4 JPEG frames (oldest→NOW, 480 px) + 1 high-res NOW JPEG + automatic OCR text + noisy HUD context + prior automatic OCR-event list. Prompts never include labels/title/future frames. Synthetic windows regenerated with frames t=5,6,7,8 (no future after onset 8). For non-FPS titles frames are upscaled 160×90 caches (documented limitation).

## 2. Same-window baseline & CPU student evaluation (`results/v2_window_eval.json`)

Protocol: all 294 windows; features computed uniformly from 4 stored JPEG frames resized to 160×90: A (frame diff), B (ScreenChangeAnalyzer port), F (HUD-region), C (Stage8 CNN), D (Stage9 CNN), G (Stage10 GameUI-Net imp head), OCR cue/numbers from automatic text; max/last over 3 transitions. Train (73) fits, **val (58) selects thresholds**, **final_test (93) report-only**. Labels analyst semantic or OCR-proxy, NOT human GT. `final_test_all` = 93 windows (78 pos / 15 neg); `final_test_analyst` = 38 windows (23 pos / 15 neg); `val_analyst` = 25 windows (12 pos / 13 neg); `final_test_proxy` = 70 windows (55 pos / 15 neg).

| Method | Final-test all AUROC | Final-test analyst AUROC | Val analyst AUROC | Synthetic AUROC |
|---|---|---|---|---|
| A_max frame diff | .7158 | .9507 | .4167 | — |
| A_last frame diff | **.7252** | **.9681** | .4615 | — |
| B_max ScreenChangeAnalyzer | .5085 | .4101 | **.7532** | — |
| F_max HUD-region | .6269 | .8145 | .5705 | — |
| C_max Stage8 CNN | .6833 | .9014 | .5385 | — |
| D_max Stage9 CNN | .6021 | .7362 | .6474 | — |
| G_imp_max GameUI-Net | .6944 | .9014 | .5128 | — |
| G_imp_last | .6739 | .8986 | .5962 | — |
| ocr_cue / ocr_nnum | .5192 / .5090 | .5217 / .5333 | .5064 / .5417 | — |
| state_machine_maxAFG | .6850 | .9043 | .4103 | — |
| decision_tree | .6615 | .8667 | .5000 | — |
| hist_gbdt | .6205 | .8145 | .4423 | — |
| mlp_32_16 | .6709 | .9072 | .4231 | — |
| logistic_l2 | .6821 | .9159 | .5321 | — |
| tiny CNN 64×36 (12,297 params; CPU torch) | .6970 | .9087 | **.8141** | .5337 |
| tiny TCN 16-d (9,485 params; CPU torch) | **.7244** | .9072 | **.8333** | .5536 |
| tiny GRU 16-d (10,061 params; CPU torch) | .7038 | .9246 | **.8590** | .6488 |
| DINOv2-small dist_last (CPU) | proxy .6103 | .9420 (n38) | .4038 (n25) | .4643 (n54) |
| SigLIP2-base dist_last (CPU) | proxy .6127 | .9623 | .3782 | .5000 |

### 2.1 Why validation collapses: per-event-type cheap-signal analysis (`results/v2_window_rows.json`)

Mean features of `semantic_event` windows by true event type (all splits; A_max = frame diff, F_max = relative HUD-region score, G_imp_max = GameUI-Net importance head) versus 33 `semantic_negative` windows (A_max .0797, F_max .140, G_imp .306):

| Event type | n windows | Mean A_max | Mean F_max | Mean G_imp_max | Splits present |
|---|---|---|---|---|---|
| victory | 6 | **.0993** | **.141** | .300 | val, final_test |
| defeat | 1 | .0982 | .550 | .911 | val |
| comeback | 3 | .1388 | .272 | .632 | train, final_test |
| warning | 2 | .1502 | .112 | .462 | train, final_test |
| heal | 8 | .1578 | .366 | **.280** | train |
| reward | 18 | .1579 | .351 | .566 | train, val, final_test |
| death | 11 | .1806 | .344 | .731 | train, final_test |
| damage | 17 | .1893 | .310 | .605 | train, val, final_test |
| semantic_negative | 33 | .0797 | .140 | .306 | train, val, final_test |

- Validation titles contain subtle events: three **SuperTux victory** windows have A_max .0037–.0075, F_max −.006–.023, G_imp .019–.318, and three **Junk Runner** damage windows have A_max .11–.24 / varying F; Bob's game win/defeat have OCR cue = 1 (text visible in low-res). Final-test analyst windows (Anarch/Red Eclipse) are dominated by larger HUD/overlay changes (death mean G_imp .731, A_max ~.18–.19) versus 15 negatives.
- Types that matter most for companion talk — `victory`, `heal`, `victory`-adjacent `comeback`/`warning` — have cheap-signal means close to or below negatives; tiny resolution (160×90 features; frames stored 480 px upscaled from low-res caches for non-FPS titles) loses HUD text/icons. This is the mechanism behind val analyst AUROC .42 (A) / .51 (G) / .40 (DINOv2) despite final-test analyst .90–.97.

**Critical findings:**
1. **No method is consistently good across titles.** Final-test analyst AUROC is high for nearly all visual methods (.81–.97), but **val analyst AUROC collapses** (A .42, G .51, F .57, feature teachers .38–.40), and B reverses (val .75, final-test analyst .41). Final-test analyst events are dominated by large-overlay Red Eclipse death/loadout events against 15 negatives, whereas validation titles (SuperTux/Junk/Bob) contain subtle events. AUROC differences across splits reflect title/event composition more than generalizable semantics.
2. **Thresholds collapse to all-positive on several methods** (A_max/A_last/F_max/G/MLP/DT/HGB/LR threshold ≈0 or tuned very low): final_test_all precision .8387 = base rate 78/93, recall 1.0, F1 .9123. **Do not interpret this F1 as good event detection**; AUROC and precision on negatives reveal no real discrimination. B_max is the only one with non-degenerate threshold (precision .8116, recall .7179, F1 .7619, AUROC .5085).
3. **No CPU student beats simple baselines** on final_test_all (best A_last .725; logistic .682, MLP .671, state machine .685, HGB .621, DT .662) or val_analyst (A .462; LR .532 slightly above A but below B .753); **none adopted**.
4. **DINOv2/SigLIP feature teachers do not fix generalization**: proxy final AUROC .610/.613, val analyst .404/.378, synthetic .464/.500; their high final-test analyst AUROC (.942/.962) matches A_last .968 and does not establish semantic understanding. Full details in `TEACHER_FAILURE_ANALYSIS.md`.
5. **VLM teachers executed on L4 in bounded scope fail semantically:** Qwen3-VL-2B modes A–G on `mode42` (42 windows) give 100% valid JSON but strict event recall .219–.375, event-type accuracy 9.4–12.5%, 71–79% `normal_play` + `is_important=true` self-contradiction in multi-frame/OCR modes, and 8.1–10.8% unfounded win/loss claims on non-terminal windows. On nested `model30` (30 windows, mode C), Qwen3-VL-4B over-abstains (90% abstain; P 1.000/R .130/F1 .231) and Qwen3-VL-8B is intermediate (46.7% abstain; P 1.000/R .435/F1 .606; strict R .348; type accuracy 17.4%); InternVL3-2B failed to load (transformers 5.24.1 custom-code incompatibility). None beats same-window baselines on validation (`model30_val_analyst` B_max F1 .923 vs 2B .800 declared / 4B .286 / 8B .286). Event type, importance, temporal/causal, evidence and abstention remain unsolved; no synthetic results are used as real-game evidence.
6. **Tiny torch CNN/TCN/GRU (`results/student_arch_extra.json`) are the strongest val_analyst result** (.8141/.8333/.8590, CIs [.628,.967]/[.641,.987]/[.654,1.0]) despite training on only 73 windows (68 pos/5 neg). They do **not** beat baselines overall: val_all AUROC .5419/.5897/.5436 (B_max .7581), final_test_all .6970/.7244/.7038 (A_last .7252), synthetic .5337/.5536/.6488, and thresholds tuned on val_all collapse to all-positive. At a post-hoc val_analyst-tuned threshold, final_test_analyst precision is .889–.952 but recall only .348–.696 (all .256–.462). Not adopted; kept as best lead for human-labelled follow-up.

## 3. Multilingual / OCR signals

See `OCR_MULTILINGUAL_REPORT.md`: synthetic 180-frame benchmark — WinOCR EN GT-contains 65.3%, JA/ZH 0%; RapidOCR ch+en EN 77.8%, ZH 87.3%, JA 17.8% (no JA model). Real-game WinOCR EN non-empty rises 5.7% (160×90) → 52.0% (960×540) → 64.4% (native ROI); numeric-change proxy AUROC .706/.683. JP/ZH real-game OCR remains unverified.

## 4. VLM teacher comparison (executed on L4 in bounded scope)

- **Runs (GPU L4, greedy, bf16, JSON-schema prompt; teacher outputs are pseudo-labels, never human GT):**
  - **Qwen3-VL-2B-Instruct modes A–G on `mode42`** (42 windows: 32 important / 10 non-important; 294 generations, 51 min): 100% valid JSON; latency 8.9 s (single image A/B) to 11.4 s (OCR/past E/F/G) per window; VRAM 4.53–4.59 GB. Declared detection P/R/F1 on mode42: A .808/.656/.724, B .821/.719/.767, C/D/E/G .762/1.000/.865 (all-positive: precision = base rate 32/42), F .756/.969/.849. **Strict event recall** (non-`normal_play`/`none` primary type) is only **.219–.375**; event-type accuracy **9.4–12.5%**; self-contradiction (`normal_play` + `is_important=true`) **71–79%** in C–G; unfounded win/loss claims **8.1–10.8%** of non-terminal windows; terminal win/loss accuracy 0–20%; abstention 38%/33% in A/B vs 0–2.4% in C–G. On 17 semantic_event windows: victory 0/4 in six modes (E 1/4), reward 0/4 all modes, damage 1/6 all modes, defeat/death/comeback 0/1. No mode is usable; full integration G does not beat C/D/E.
  - **Multi-model comparison on nested `model30` (30 windows: 23 important / 7 non-important; mode C):** Qwen3-VL-4B (8.48 s mean, 9.23 GB VRAM, 100% valid JSON) **over-abstains**: abstain/unknown 90% (100% of negatives, 83% of important windows), `is_important=true` only 16.7%, declared P 1.000 / R .130 / F1 .231, strict R .087, type accuracy 17.4%, `consult_cloud_llm` 60%, `observed_facts` present only 6.7%; commits on only 3/30 windows (val reward correct, synthetic boss_spawn correct, synthetic comeback → menu wrong). Qwen3-VL-8B (13.19 s mean / 16.20 s p95, 17.93 GB VRAM, 100% valid JSON) is intermediate: abstain 46.7% (30.4% of important, 100% of negatives), declared P 1.000 / R .435 / F1 .606, strict R .348, type accuracy 17.4%, consult 26.7%, unfounded WL 1/27; on `model30_final_test_analyst` (10 windows) P 1.000 / R .714 / F1 .833 (abstains on all 3 negatives) but on `model30_val_analyst` (9 windows) only 1/6 positives (F1 .286). **OpenGVLab/InternVL3-2B failed to load** (AutoModelForImageTextToText: unrecognized InternVLChatConfig; AutoModel trust_remote_code: `'InternVLChatModel' object has no attribute 'all_tied_weights_keys'` under transformers 5.24.1); no InternVL records; error in `results/teacher_v2_InternVL3_2B_error.json`.
  - **Same-window baselines beat all executed teachers on validation** (`results/baseline_subset_metrics.json`): `mode42_val_analyst` (12 windows) B_max AUROC .875 / F1 .889 vs 2B best declared val F1 .800 (strict R .125–.375); `model30_val_analyst` (9 windows) B_max AUROC .889 / P .857 / R 1.000 / F1 .923 vs 2B declared .800 (strict .333), 4B .286, 8B .286; `model30_all` baseline F1 .78–.88 vs 2B declared .868 (= base rate), 4B .231, 8B .606. `model30_final_test_analyst` (10 windows): 8B declared F1 .833 vs C_max/G_imp F1 1.000 (tiny n) / A_max .824.
- **Failure taxonomy:** schema-valid JSON is prompt-sensitive (0/8 valid at verbose 240 tokens → 100% after compaction) and does not imply semantics; 2B over-claims and self-contradicts; 4B over-abstains; 8B is intermediate; event typing is 9–17% accurate; unfounded win/loss claims occur; abstention is uncalibrated. Full details, examples and window IDs: `TEACHER_FAILURE_ANALYSIS.md`, `FAILURE_CASES.json`, `FINAL_REPORT.md` §4.

## 5. What would most improve semantic understanding

1. Human-adjudicated semantic dataset (500–2,000 events) across ≥9 genres incl. RPG/grand strategy/simulation; current semantic tier 147 is analyst/OCR-assisted and class-sparse.
2. Completed VLM teacher evaluation on held-out titles with native-resolution frames + event-type/abstention/causal checks; mode selection on val/synthetic only.
3. Train-level/event-level calibration (thresholds that do not collapse to all-positive), cost-sensitive precision targets, and selective abstention.
4. Separate subtle HUD-change detection from large-overlay event detection: large frame-diff dominates current final-test analyst AUROC; subtle HP/ammo/objective events need high-res HUD ROI features and OCR.
5. Human-verified negative windows (current negatives only 15 in final_test, automatic proxy negatives dominate elsewhere).

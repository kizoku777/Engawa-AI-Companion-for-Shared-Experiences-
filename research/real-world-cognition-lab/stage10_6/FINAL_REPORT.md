# Stage 10.6 — Large-Scale Visual Teacher Models for Game Understanding & Selective Knowledge Distillation: Final Report

- **Branch / worktree:** `research/stage10.6-semantic-game-distillation` in `C:\Users\junca\AppData\Local\Temp\opencode\stage10.6-semantic-game-distillation`, base `cef05dd1ad78044e6cbfd86e3f44c5fe0549f2c1` (Stage 10.5). Repo `https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-`.
- **Date:** 2026-12-20. **Paid external API calls: 0.** Product code/APK untouched; `main`, Stage 8/9/10/10.5/11/12 branches and other worktrees not modified (Stage 11 session `engawa-s11-lead` never touched or stopped).
- **GPU:** one L4 session `engawa-s10.6-lead` (`gpu-l4-s-ut-ass1a0-1hhveiwam6574`, 2.73 CU/hr) acquired at ~15:40 after A100/L4/T4 refusals during `engawa-s11-lead`; stopped after downloads. Stage 10.6 usage and final balance: see §11 / `CU_USAGE.md`.
- **Status in one line:** CPU phases completed; VLM teacher comparison **actually executed on GPU in bounded scope** (Qwen3-VL-2B modes A–G on 42 windows; Qwen3-VL-4B/8B and InternVL3-2B mode C on 30 windows; DINOv2-small/SigLIP2-base feature teachers on all 294 windows CPU); **no new student model adopted** (no teacher win over cheap baselines on validation; strongest student lead still fails overall); full 294-window × 7-mode VLM evaluation not run (documented).

## 1. Executive summary

1. **Dataset v2 (Phase 1, partial):** 865 events = **147 analyst/OCR-assisted semantic events** + **718 automatic OCR-proxy events**, plus 164 negatives, split by game title into train (279 events: 63 semantic/216 proxy) / val (147: 13/134) / final_test (439: 71/368). Semantic tier is far below the 500–2,000 goal; the 865 total relies on OCR-proxy labels that are **not human GT**. 294-window teacher fixture v2 (`fixtures/teacher_windows_v2.npz`, 19.4 MB) with title-disjoint splits and ≥6 s window spacing.
2. **Cheap baselines on the 294-window fixture (`results/v2_window_eval.json`):** frame diff A_last reaches final_test_all AUROC **.7252** and final_test_analyst **.9681**, but val_analyst only **.4615**; ScreenChangeAnalyzer B is inverse (val_analyst .7532, final_test_analyst .4101); HUD-region F .5705 val / .6269 final_all; Stage 10 GameUI-Net G_imp .5128 val / .6944 final_all. **No method is consistent across titles**; validation titles contain subtle events (SuperTux victory A_max .0037–.0075), final-test analyst windows are dominated by large overlays.
3. **VLM teacher comparison actually executed (Phase 2, bounded scope):**
   - **Qwen3-VL-2B-Instruct, modes A–G, `mode42` (42 windows: 32 pos / 10 neg):** 100% valid JSON in every mode, latency 8.9–11.4 s/window, VRAM 4.53–4.59 GB on L4. But modes C–G mark **97.6–100%** of windows important (declared P .762 = base rate, R 1.0, F1 .849–.865) while **71–79%** of predictions are `normal_play` (self-contradiction); **strict event recall .219–.375**, event-type accuracy **9.4–12.5%**, unfounded win/loss claim rate **8.1–10.8%** of non-terminal windows, terminal win/loss accuracy 0–20%. Single-frame modes A/B are more cautious (abstain 38%/33%, importance-true .619/.667) but declared F1 only .724/.767. OCR/past context (E/F/G) gives only small strict-recall gain (E .375) and no type-accuracy gain. **2B does not beat same-window baselines** (B_max val_analyst AUROC .875/F1 .889 vs 2B best declared val F1 .80).
   - **Qwen3-VL-4B / 8B and InternVL3-2B, mode C on nested `model30` (30 windows: 23 pos / 7 neg):** Qwen3-VL-4B-Instruct (8.48 s mean, 9.23 GB VRAM, 100% valid JSON) **over-abstains**: 90% abstain/unknown, declared P 1.000 / R .130 / F1 .231, strict R .087, type accuracy 17.4%, `consult_cloud_llm` 60%, commits on only 3/30 windows (2 correct, 1 wrong). Qwen3-VL-8B-Instruct (13.19 s mean / 16.20 s p95, 17.93 GB VRAM, 100% valid JSON) is intermediate: 46.7% abstain, declared P 1.000 / R .435 / F1 .606, strict R .348, type accuracy 17.4%, unfounded WL 1/27; on `model30_final_test_analyst` (10 windows) P 1.000 / R .714 / F1 .833 (abstains on all 3 negatives), on `model30_val_analyst` (9 windows) F1 .286 (1/6 positives). **OpenGVLab/InternVL3-2B failed to load** (transformers 5.24.1 custom-code incompatibility; no records). Same-window baselines beat all executed teachers on validation (`model30_val_analyst` B_max F1 .923 vs 2B .800 declared / 4B .286 / 8B .286; `model30_all` baseline F1 .78–.88 vs 2B .868 = base rate, 4B .231, 8B .606).
   - **Feature teachers on CPU (all 294 windows):** DINOv2-small (22.06M params, 228.8 ms/img) dist_last val_analyst .4038, final_test_analyst .9420, proxy-final .6103, synthetic .4643; SigLIP2-base (375.19M params, 319.2 ms/img) .3782 / .9623 / .6127 / .5000. Both fail validation and are not better than frame-diff; **no teacher win**.
4. **Selective distillation (Phase 4):** **no new Stage 10.6 student adopted.** Decision tree (.6615 final_all / .5000 val), HGB (.6205/.4423), MLP 32×16 (.6709/.4231), logistic L2 (.6821/.5321), rule state machine (.6850/.4103) all fail; thresholds collapse to all-positive. Three tiny torch students trained on the 73-window train split (68 pos / 5 neg) are the strongest lead on val_analyst (CNN .8141, TCN .8333, GRU .8590; CIs wide) but fail val_all (.5419/.5897/.5436 vs B_max .7581), final_test_all (.6970/.7244/.7038 vs A_last .7252), and synthetic (.5337/.5536/.6488); threshold tuning on val_analyst gives high final-test precision (.889–.952) but low recall (.348–.696 analyst; .256–.462 all). Rejected for adoption.
5. **Active perception / 5-layer cascade (Phase 3):** L2 low-res trigger budgets capture only 6.4%/12.8%/12.8%/25.6% of final_test positives at top-10/20/30/50% budgets (negative leak 6.7%); L4 state machine final_test_all AUROC .685, P .8387/R 1.0 (threshold collapse); abstention calibration failed (no val threshold with precision ≥ .80); L5 mock cloud proposals 6/93 windows (6.5%, 1 unnecessary = 16.7%), 8,700 vs 134,850 tokens → **15.5× reduction estimate, 0 real API calls**.
6. **Multilingual OCR (Phase 3):** synthetic 180 frames (72 EN/45 JA/63 ZH): WinOCR (English pack) EN contains 65.3%, JA/ZH 0%; RapidOCR (ch+en) EN 77.8%, ZH 87.3%, **JA 17.8% (no Japanese model — unverified)**. Real-game Stage 10.5: WinOCR EN non-empty 5.7% (160×90) → 52.0% (960×540) → 64.4% (native HUD ROI), digits 2.25% → 50.9%.
7. **Phase 7 long-run (15/30/60/120 min virtual synthetic streams):** Stage 10.6 cascade vs Stage 10 baseline: precision .89–.92 vs .94–.95, recall **.224–.242 vs .650–.653** (severe recall loss), FP/min .133–.183 vs .200–.267, missed speak-worthy truth 88/169/340/680, 0 unfounded severe claims, mock cloud proposals 10/21/40/80 (~0.67/min), token reduction estimate 171–180× vs naive 2 fps VLM, memory events 12/26/51/101 monotonic (retrieval accuracy .625–.688), inappropriate embodied hints 2/5/11/21. **Virtual synthetic time, not real-time Android or real-game proof.**
8. **Specs/handoff:** `MEMORY_INTEGRATION_SPEC.md`, `HUMOR_INTEGRATION_SPEC.md`, `ANDROID_INTEGRATION_HANDOFF.md` written (no product integration). Android: no new model adopted; existing Stage 10 GameUI-Net G static INT8 0.52 MB / 2.891 ms host-CPU p95 remains the only ≤5 MB candidate but semantic accuracy is below target; DINOv2/SigLIP/tiny torch students not adopted.
9. **Compliance:** 0 paid API; no raw videos or teacher weights committed; licenses audited (`LICENSE_AUDIT.md`); sibling stages read-only; SHA256 + tests + commit + push + remote HEAD + GPU stop/CU final in §11.

## 2. Scope, constraints and compliance

- New worktree/branch only; base Stage 10.5 `cef05dd`. Read-only refs checked: Stage 8 `7b54684`, Stage 9 `5f157e6`, Stage 10 `49ce508`, Stage 10.5 `cef05dd`, Phase 15 `a30a2b8`, `origin/main` (observed `0aef4e9`), Stage 12 humor branch, Stage 11 worktree/session (never modified or stopped).
- GPU policy: A100 preferred then L4/T4; cap 30 CU and keep ≥30 CU account reserve. During 14:00–15:38 the concurrent `engawa-s11-lead` held an L4 and all A100/L4/T4 requests were refused (`Allocation refused (precondition failed)`); Stage 10.6 used 0 CU then. After Stage 11 ended, an L4 session was acquired (~15:40, balance 83.59 CU, rate 2.73 CU/hr); teacher runs were bounded to stratified subsets and checkpointed per (model, mode, window). Session was stopped after downloads (final CU in `CU_USAGE.md`).
- Paid APIs: 0. Layer 5 consultation is mock only (no network/API). No raw screenshots/OCR text stored in memory specs; no product code changed.
- Label provenance: `analyst_semantic` (Stage 10.5 146 evidence-grounded + 1 new Red Eclipse t=64 warning) = analyst/OCR-assisted, **not human crowd/expert GT, not teacher labels**; `ocr_proxy` (718) = automatic OCR numeric-token-change proxy, **not human/teacher GT**; VLM outputs are pseudo-labels.

## 3. Phase 1 — Dataset v2 and teacher fixture

| Item | Result |
|---|---|
| Events | **865** = 147 analyst semantic + 718 OCR proxy (+164 negatives) |
| Semantic types | damage 36, death 37, reward 34, heal 14, warning 9, victory 7, comeback 3, revive 3, defeat 2, retry 2 |
| Splits (title unit) | **train:** Xonotic, OpenArena, Hedgewars, Minetest/Luanti (279 events: 63 sem + 216 proxy; 29 neg) • **val:** SuperTux, SuperTuxKart, Junk Runner 64, Bob's game, Piano Tiles (147: 13 + 134; 65 neg) • **final_test:** 0 A.D., Tux Racer, Red Eclipse, Anarch, Gigalomania (439: 71 + 368; 70 neg) |
| Final-test policy | never used for fit/threshold/teacher selection/distillation tuning; report-only |
| Leakage controls | game-title disjoint splits; windows ≥6 s apart/non-overlapping; only frames ≤ NOW; labels/title never in prompts; OCR/past context automatic only |
| Teacher fixture v2 | `fixtures/teacher_windows_v2.npz`: **294 windows** (66 semantic_event, 125 proxy_event, 33 semantic_negative, 54 synthetic_onset, 16 natural_proxy); splits final_test 93 / val 58 / train 73 / synthetic 54 / natural 16; 245 pos / 49 neg; 4 JPEG frames + 1 high-res NOW frame per window (19.4 MB) |
| GPU subsets | `fixtures/teacher_subsets_v2.json`: **mode42** (42 windows; 32 pos/10 neg) for 2B A–G; **model30** (30 nested; 23 pos/7 neg) for 4B/8B/InternVL |
| Gaps | semantic tier 147 (<500–2,000); no real RPG/grand-strategy/simulation titles added; sparse classes (defeat/retry/revive/comeback ≤3); only 5 train negatives among teacher windows; no real JP/ZH OCR GT |

## 4. Phase 2 — Teacher comparison (actually executed)

### 4.1 Execution scope
- GPU L4: Qwen3-VL-2B-Instruct modes **C, A, B, D, E, F, G** on `mode42` (294 generations; 100% JSON valid after compact prompt; pilot at 240 tokens had 0/8 valid due to truncation). Qwen3-VL-4B-Instruct, Qwen3-VL-8B-Instruct, InternVL3-2B mode **C** on `model30` (see §4.3). All raw generations/parsed/normalized records/latency saved in `results/teacher_v2_*.json`; JSONL checkpoints in Colab only.
- CPU feature teachers DINOv2-small and SigLIP2-base on all 294 windows (1,176 images each).
- Full 294-window × 7-mode VLM evaluation was not run (2B alone ≈ 6 h / ~16.4 CU; bounded subsets used).

### 4.2 Qwen3-VL-2B input-mode ablation (`mode42`, 42 windows, 32 pos / 10 neg)

| Mode | Valid JSON | Latency mean/p95 (s) | VRAM (GB) | `is_important=true` | Declared P/R/F1 | Strict P/R | Type acc | Unfounded WL rate | Abstain | Self-contradiction |
|---|---|---|---|---|---|---|---|---|---|---|
| A single NOW | 1.0 | 8.86 / 10.11 | 4.53 | .619 | .808/.656/.724 | .875/.219 | .094 | .081 (3/37) | .381 | .429 |
| B high-res NOW | 1.0 | 8.91 / 10.03 | 4.53 | .667 | .821/.719/.767 | .889/.250 | .094 | .081 (3/37) | .333 | .452 |
| C 4-frame composite | 1.0 | 11.06 / 13.05 | 4.53 | 1.000 | .762/1.000/.865 | 1.000/.281 | .094 | .108 (4/37) | .000 | .786 |
| D HUD-ROI composite | 1.0 | 11.01 / 14.21 | 4.53 | 1.000 | .762/1.000/.865 | 1.000/.313 | .125 | .081 (3/37) | .000 | .762 |
| E C + OCR text | 1.0 | 11.27 / 13.38 | 4.55 | 1.000 | .762/1.000/.865 | 1.000/.375 | .125 | .081 (3/37) | .000 | .714 |
| F E + past OCR | 1.0 | 11.35 / 13.42 | 4.57 | .976 | .756/.969/.849 | 1.000/.281 | .094 | .081 (3/37) | .024 | .762 |
| G full integration | 1.0 | 11.35 / 13.95 | 4.59 | 1.000 | .762/1.000/.865 | 1.000/.344 | .094 | .081 (3/37) | .000 | .738 |

- Declared P/R/F1 count `is_important=true ∧ ¬abstain ∧ ¬unknown`; strict P/R additionally require primary type not in `{normal_play, none, benign_change, menu, loading}`.
- **Conclusion:** no mode is usable. Multi-frame/OCR modes over-claim importance and collapse into `normal_play`; single-frame modes abstain more and miss positives; event typing is 9–12.5% accurate; win/loss claims are frequently unfounded. Details and examples: `TEACHER_FAILURE_ANALYSIS.md`.

### 4.3 Multi-model comparison on `model30` (mode C, 30 windows, 23 pos / 7 neg)

Executed on L4: Qwen3-VL-4B-Instruct (30/30), Qwen3-VL-8B-Instruct (30/30); OpenGVLab/InternVL3-2B load failed. `model30` = 30 windows (final_test semantic_event 7, final_test semantic_negative 3, val semantic_event 6, val semantic_negative 3, final_test proxy_event 4, val proxy_event 3, synthetic 4; 23 important / 7 non-important).

| Model (mode C, `model30`) | VRAM peak (GB) | Valid JSON | Latency mean / p95 (s) | `is_important=true` | Declared P / R / F1 | Strict P / R | Type acc | Abstain pos / neg | Self-contradiction | Unfounded WL | Terminal WL acc | `consult_cloud_llm` |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Qwen3-VL-2B-Instruct | 4.53 | 1.0 | 11.06 / 13.05 | 1.000 | .767 / 1.000 / .868 | 1.000 / .304 | .087 | .000 / .000 | .767 | 3/27 = .111 | 0/3 | 0% |
| Qwen3-VL-4B-Instruct | 9.23 | 1.0 | 8.48 / 10.42 | .167 | 1.000 / .130 / .231 | 1.000 / .087 | .174 | .870 / 1.000 | .033 | 0/27 | 0/3 | 60.0% |
| Qwen3-VL-8B-Instruct | 17.93 | 1.0 | 13.19 / 16.20 | .333 | 1.000 / .435 / .606 | 1.000 / .348 | .174 | .304 / 1.000 | .067 | 1/27 = .037 | 0/3 | 26.7% |
| OpenGVLab/InternVL3-2B | — | — | — | — | — | — | — | — | — | — | — | load failed |

| Run (mode C) | `model30_val_analyst` (n=9; 6 pos/3 neg): declared P/R/F1; strict R; type acc; abstain pos/neg | `model30_final_test_analyst` (n=10; 7/3): declared P/R/F1; strict R; type acc; abstain pos/neg | `synthetic` (n=4; 3/1): declared P/R/F1; unfounded WL |
|---|---|---|---|
| Qwen3-VL-2B-Instruct | .667/1.000/.800; sR .333; type 0; abst 0/0 | .700/1.000/.824; sR .286; type .143; abst 0/0 | .800/1.000/.889; unfounded WL 3/5 (mode42 synthetic slice) |
| Qwen3-VL-4B-Instruct | 1.000/.167/.286; sR .167; type .167; abst .833/1.0 | .000/.000/.000; sR 0; type .143 (abstained guesses); abst 1.0/1.0 | 1.000/.667/.800; unfounded WL 0/4 |
| Qwen3-VL-8B-Instruct | 1.000/.167/.286; sR .167; type .167; abst .167/1.0 | 1.000/.714/.833; sR .571; type .143; abst 0/1.0 | 1.000/1.000/1.000; unfounded WL 1/4 |
| InternVL3-2B | — | — | — |

- **Scale changes failure mode, not competence:** 2B over-claims (100% important, 76.7% `normal_play` conflict, 0% abstain, 0% consult); 4B over-abstains (90% abstain/unknown, `observed_facts` present only 6.7%, consult 60%, commits on 3/30: val reward correct, synthetic `boss_spawn` correct, synthetic `comeback` → `menu` wrong); 8B is intermediate (46.7% abstain, consult 26.7%; catches 10/23 important on `model30`, 5/7 positives on `model30_final_test_analyst` while abstaining on all 3 negatives, but only 1/6 positives on `model30_val_analyst`).
- **Event typing remains near chance for every model:** 8.7% (2B) / 17.4% (4B/8B) on important `model30` windows. On the 13 `semantic_event` windows in `model30`: victory 0/2 for all three, defeat 0/1, death 0/1, comeback 0/1, damage 1/5 each, reward 1/3 (4B/8B) vs 0/3 (2B).
- **Same-window baselines** (`results/baseline_subset_metrics.json`): `model30_val_analyst` B_max AUROC .889 / P .857 / R 1.000 / F1 .923 at val threshold vs 2B declared F1 .800 (strict .333), 4B .286 (abstains 5/6 positives), 8B .286 (abstains 1/6 positives, 0/3 negatives); `model30_all` baseline F1 .78–.88 vs 2B declared .868 (= base rate), 4B .231, 8B .606; `model30_final_test_analyst` 8B declared .833 vs C_max/G_imp F1 1.000 (tiny n=10) / A_max .824.
- **InternVL3-2B load failure:** `AutoModelForImageTextToText` → `ValueError: Unrecognized configuration class InternVLChatConfig`; `AutoModel(..., trust_remote_code=True)` with `device_map="cuda"` and without `device_map` then `.to("cuda")` → `AttributeError: 'InternVLChatModel' object has no attribute 'all_tied_weights_keys'` inside transformers 5.24.1 loading. No records generated; error in `results/teacher_v2_InternVL3_2B_error.json`, pilot script `scripts/internvl_pilot_attempt.py`. InternVL3-8B / 3.5 variants not attempted.

### 4.4 CPU feature teachers (DINOv2-small, SigLIP2-base; all 294 windows)

| Model (params) | CPU ms/img | Score | Train analyst AUROC | Val analyst AUROC | Final-test analyst AUROC | Proxy final AUROC | Synthetic AUROC |
|---|---|---|---|---|---|---|---|
| DINOv2-small (22.06M) | 228.8 | dist_last | .9935 | **.4038** | .9420 | .6103 | .4643 |
| SigLIP2-base (375.19M) | 319.2 | dist_last | .9290 | **.3782** | .9623 | .6127 | .5000 |

- Both fail validation (.40/.38 < A_last .4615 << B_max .7532), are near chance on synthetic/proxy, and their high final-test analyst AUROC matches frame diff A_last .9681. Not better than cheap baselines; no distillation. Full score variants (`dist_max`, `dist_41`, `dispersion`) in `TEACHER_COMPARISON.csv` / `TEACHER_FAILURE_ANALYSIS.md`.

### 4.5 Teacher failure analysis summary
- 100% JSON validity is prompt-sensitive (0/8 at verbose 240 tokens → 100% after compact prompt), not semantic competence.
- Self-contradiction (`normal_play` + `is_important=true`, importance .86–.92) 71–79% in multi-frame/OCR modes; event-type accuracy 9.4–12.5%; strict recall .219–.375; unfounded win/loss 8.1–10.8%; abstention uncalibrated; trivial causal fields; misread pixelated HUD/low-res frames; non-enum labels (`repair`, `repair_complete`, `flag_taken`, `flag_taked`).
- See `TEACHER_FAILURE_ANALYSIS.md` §2 and `FAILURE_CASES.json` for concrete window IDs and quotes.

## 5. Same-window baselines and Phase 4 selective distillation

Protocol: 294 windows; features from 4 stored JPEG frames resized 160×90; train 73 fits, val 58 selects thresholds, final_test 93 report-only. Labels analyst/OCR-proxy, not human GT.

| Method | Val analyst AUROC (n25) | Val all AUROC (n58) | Final-test all AUROC (n93) | Final-test analyst AUROC (n38) | Final-test proxy AUROC (n70) | Synthetic AUROC (n54) | Verdict |
|---|---|---|---|---|---|---|---|
| A_max frame diff | .4167 | .2684 | .7158 | .9507 | .6176 | — | baseline |
| A_last frame diff | .4615 | .3231 | **.7252** | **.9681** | .6236 | — | baseline to beat |
| B_max ScreenChangeAnalyzer | **.7532** | **.7581** | .5085 | .4101 | .5497 | — | mixed / split-dependent |
| F_max HUD region | .5705 | .4256 | .6269 | .8145 | .5485 | — | weak |
| C_max Stage 8 CNN (frozen) | .5385 | .3043 | .6833 | .9014 | .5921 | — | not better than A |
| D_max Stage 9 CNN (frozen) | .6474 | .4684 | .6021 | .7362 | .5461 | — | weak |
| G_imp_max GameUI-Net (Stage 10) | .5128 | .4137 | .6944 | .9014 | .6079 | — | existing, below target |
| ocr_cue / ocr_nnum | .5064 / .5417 | .4564 / .6444 | .5192 / .5090 | .5217 / .5333 | — | — | weak |
| Rule state_machine_maxAFG | .4103 | — | .6850 | .9043 | .5933 | 1.000 | rejected |
| Decision tree | .5000 | — | .6615 | .8667 | .5758 | .875 | rejected |
| HistGradientBoosting (LightGBM-like) | .4423 | — | .6205 | .8145 | .5394 | .876 | rejected |
| MLP (32,16), 912 params | .4231 | — | .6709 | .9072 | .5721 | 1.000 | rejected |
| Logistic L2 | .5321 | — | .6821 | .9159 | .5842 | .986 | rejected |
| Tiny CNN 64×36 (12,297 params) | **.8141** | .5419 | .6970 | .9087 | .6085 | .5337 | rejected (see below) |
| Tiny TCN 16-d (9,485 params) | **.8333** | .5897 | .7244 | .9072 | .6479 | .5536 | rejected (see below) |
| Tiny GRU 16-d (10,061 params) | **.8590** | .5436 | .7038 | .9246 | .6115 | .6488 | rejected (see below) |
| DINOv2-small dist_last | .4038 | — | n/a | .9420 | .6103 | .4643 | rejected teacher |
| SigLIP2-base dist_last | .3782 | — | n/a | .9623 | .6127 | .5000 | rejected teacher |

- **Threshold collapse:** almost all baselines/candidates tune to threshold ≈0 on final_test → all-positive (tp=78, fp=15, fn=0, tn=0; P .8387 = base rate, R 1.0, F1 .9123). Only B_max is non-degenerate (.8116/.7179/.7619) with AUROC .5085. F1 .9123 is not detection evidence.
- **Tiny torch students (`results/student_arch_extra.json`):** trained on 73 train windows (68 pos / 5 neg; pos_weight 5/68; fixed 40 epochs; 64×36 frames). Best val_analyst AUROC (.814–.859; CIs [.628,.967]/[.641,.987]/[.654,1.0]) but val_all .54–.59, final_test_all .70–.72 (TCN .7244 ≤ A_last .7252), synthetic near chance, thresholds collapse on val_all; post-hoc val_analyst-tuned thresholds give final_test_analyst P .889–.952 with R .348–.696 (GRU R .348). **Rejected for adoption; best lead for future human-labelled work.**
- **Same-window teacher-vs-baseline check (`results/baseline_subset_metrics.json`):** on `mode42_val_analyst` (12 windows) B_max AUROC .875/F1 .889 beats the 2B teacher's best declared val F1 .80; on `mode42_final_test_analyst` (13) C_max/D_max/G_imp_max AUROC 1.000 vs 2B declared F1 .818. No teacher win on validation → **no selective distillation performed; no new model adopted.**
- Targets not distilled: event type, importance calibration, HUD ROI (Stage 10.5 HGB .621 rejected), temporal state, semantic change/causal, abstention, cloud consultation need (mock rule only). Full details: `DISTILLATION_REPORT.md`, `MODEL_COMPARISON.csv`, `ABLATION_RESULTS.csv`.

## 6. Phase 3 — Active perception, five-layer cascade, OCR

- **L1/L2:** 160×90 features (Stage 10.5 p50 1.73 ms; p95 3.82 ms host CPU); trigger budgets on final_test: top-10/20/30/50% call fractions .0645/.1183/.1183/.2258, positive capture .0641/.1282/.1282/.2564, analyst capture .1304/.3478/.3478/.5217, negative leak .0667 → aggressive skipping rejected; virtual long-run mean trigger rate ~.70 (mock OCR ~21.7–22.4 calls/min).
- **L3 OCR:** synthetic EN/ZH/JA table in `OCR_MULTILINGUAL_REPORT.md`; real-game Stage 10.5 resolution sweep 5.7%→64.4% non-empty, digits 2.25%→50.9%; JA unverified, ZH synthetic-only, WinOCR EN-only. Use one multi-script engine; no duplicate OCR.
- **L4:** rule state machine final_test_all AUROC .685 (P .8387/R 1.0), val_analyst .4103; abstention calibration found no val threshold with precision ≥ .80 → undefined/failed. Teacher 2B abstention also uncalibrated (A/B .33–.38 vs C–G 0–.024).
- **L5 mock consultation:** 6/93 final_test windows proposed (6.5%), 1 on a negative (16.7% unnecessary), 8,700 vs 134,850 tokens → 15.5× reduction estimate; **0 real API calls** (`API_COST_ESTIMATION.md`).
- Details: `ACTIVE_PERCEPTION_REPORT.md`, `results/cascade_eval.json`.

## 7. Phase 7 — Long-run experience equivalents (virtual synthetic streams, 15/30/60/120 min)

Synthetic 2 fps streams on CPU (virtual time; NOT real-time Android, NOT real-game proof). Stage 10 baseline rule vs Stage 10.6 cascade (Layer 2 trigger + mock OCR cadence + Layer 4 2-of-3 persistence/abstain + memory/hints/cloud mock).

| Virtual min | Baseline P/R/F1 | Cascade P/R/F1 | Baseline FP/min | Cascade FP/min | Missed speak-worthy truth | Unfounded severe claims | Cloud proposals | Token reduction est. vs naive 2 fps | Memory events (monotonic) | Latest-event retrieval acc | Inappropriate embodied hints |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 15 | .941 / .653 / .771 | .917 / .224 / .361 | .267 | .133 | 88 | 0 | 10 (0.67/min) | 180.0× | 12 (True) | .625 | 2 |
| 30 | .954 / .653 / .775 | .902 / .242 / .382 | .200 | .167 | 169 | 0 | 21 (0.70/min) | 171.4× | 26 (True) | .688 | 5 |
| 60 | .939 / .650 / .768 | .891 / .237 / .374 | .267 | .183 | 340 | 0 | 40 (0.67/min) | 180.0× | 51 (True) | .667 | 11 |
| 120 | .939 / .651 / .769 | .896 / .237 / .375 | .267 | .175 | 680 | 0 | 80 (0.67/min) | 180.0× | 101 (True) | .667 | 21 |

- Duplicate rate: 0, .0196, .0099, .0050 (baseline = cascade); severe claims 5/11/20/40, all founded (unfounded 0); tokens 14,500/30,450/58,000/116,000 vs naive 2.61M/5.22M/10.44M/20.88M.
- **Trade-off:** cascade cuts FP/min and keeps 0 unfounded severe claims but **loses ~65% of recall** and misses most speak-worthy moments; 21.7 mock OCR calls/min shows trigger savings are weak. Not adopted; keep Stage 10 baseline in shadow.
- Details: `results/longrun_cascade_results.json`, `API_COST_ESTIMATION.md`.

## 8. Phase 5/6 — Integration specs and Android handoff

- `MEMORY_INTEGRATION_SPEC.md`: canonical structured `GameEvent` (time/evidence/confidence/causal candidates/importance/past relations/provenance), observed vs inferred, no future leakage, deletion cascade via `work_id`/opaque evidence IDs; mapping to `WorldModelSession.recordState/recordFact/recordPrediction/forgetWork`, `NarrativeUnderstanding.ingest`, `TruthMaintenanceLayer`, `CompanionMemory`, `OccAppraisal`, `SpontaneousSpeechGate.Features`, `EmbodiedBody`.
- `HUMOR_INTEGRATION_SPEC.md`: Stage 12 Humor Engine / inside-joke candidates only from accepted evidence-grounded events; safety vetoes, prediction-miss/callback/comeback rules, deletion closure, no joke on unknown/speculative events; no generation enabled.
- `ANDROID_INTEGRATION_HANDOFF.md`: Motorola edge 40 target; **no new model adopted**. Existing Stage 10 GameUI-Net G static INT8 0.52 MB / 2.891 ms host-CPU p95 (FP32 3.284 ms/1.94 MB; FP16 3.245 ms/0.97 MB; dynamic INT8 3.221 ms/0.51 MB) fits size budget but semantic accuracy below target. DINOv2/SigLIP far exceed 5 MB; tiny torch students ~38–49 KB fp32 but rejected. RuntimeBudget: SEVERE stops new inference; LIGHT/MODERATE reduce cadence/reuse static OCR; fallback to existing recognition; dedup; no duplicate OCR/event; host proxy ≠ device; no APK/product integration.

## 9. Comparison with Stage 10 and Stage 10.5

| Area | Stage 10 / 10.5 | Stage 10.6 | Direction |
|---|---|---|---|
| Semantic dataset | 146 semantic events + 98 negatives (10.5) | 147 semantic + 718 OCR proxy (865 total) + 164 negatives; title-disjoint 3-way splits | **Improved coverage / splits**, semantic tier only +1, proxy tier not human GT → target 500–2,000 semantic still unmet |
| Teacher comparison | 10.5: NOT_EXECUTED (0 CU); Stage 9 reference only | DINOv2/SigLIP CPU on 294 windows; **Qwen3-VL-2B A–G on 42 windows, 4B/8B/InternVL on 30 windows GPU** (bounded; 2B 294 generations 100% JSON valid) | **Improved (actually executed)**; still partial vs full fixture |
| Cheap baselines | 10.5 held-out AUROC F .662, A .644, B .615, C .657, D .340, G .536 | New 294-window fixture: final_all A_last .725; final_analyst .968; val_analyst .40–.75; B_max val_all .758 | Different window set/labels; **split confounding documented**; no method meets target |
| Students | 10.5 LR .582; Stage 10 TCN/GRU synthetic-only | DT/HGB/MLP/LR .62–.68 final_all; tiny CNN/TCN/GRU val_analyst .81–.86 but val_all .54–.59 & final_all .70–.72; **none adopted** | No adoption; new best lead identified |
| Teacher wins for distillation | Not evaluated (10.5) | 2B teacher does not beat baselines on val; 4B/8B also fail validation vs baselines (B_max F1 .923 vs 4B/8B .286; 8B model30_all F1 .606 vs baseline .78–.88); InternVL3-2B load failed; DINOv2/SigLIP fail val | **No distillation justified** |
| OCR multilingual | 10.5 EN resolution sweep 5.7%→64.4% non-empty | Adds 180-frame EN/JA/ZH synthetic benchmark: RapidOCR EN 77.8%, ZH 87.3%, JA 17.8% (no JA model); WinOCR EN 65.3%, JA/ZH 0% | **Improved measurement**, JA still unverified/unmet; ZH synthetic only |
| Active perception / cascade | 10.5 ROI selector .621 rejected | L2 trigger capture 6.4–25.6%; L4 AUROC .685; abstention calibration failed; L5 mock 6/93, 15.5× token reduction estimate | Deeper negative evidence; no learned gate adopted |
| Long-run 15–120 min | Stage 10 synthetic baseline only | Virtual synthetic baseline vs cascade: FP/min lower, recall .24 vs .65, 0 unfounded severe, mock token reduction ~180×, retrieval .625–.688 | **New trade-off evidence**; not real-time/device |
| Integration | 10.5 Phase 14 mapping | Adds memory/truth + humor specs, Android handoff; no product code | Specs only |
| CU / GPU | 10.5: 0 CU, no GPU | L4 session ~1.5 h (15:40–17:12); account delta **3.90 CU** (83.59 → 79.69 CU); 0 paid API | Within 30 CU cap and ≥30 CU reserve (final 79.69 CU) |

## 10. Unmet goals, failures, disclosures

1. **Semantic dataset < 500:** only 147 analyst semantic events; 865 total includes 718 OCR-proxy events; no RPG/grand-strategy/simulation titles added; classes comeback/revive/defeat/retry ≤3; only 5 train negatives in teacher windows; labels analyst/OCR-assisted, not human GT.
2. **Teacher comparison scope bounded:** 2B A–G on 42 windows; 4B/8B on 30 windows mode C only; InternVL3-2B failed to load (transformers 5.24.1 custom-code incompatibility); InternVL3-8B / 3.5 and Qwen3-VL-4B/8B modes A/B/D–G not run; not the full 294-window fixture. Small subsets give wide CIs and unstable slices (e.g., G_imp val_analyst .063 vs final_test_analyst 1.000).
3. **No teacher win / no distillation:** 2B, 4B, 8B and feature teachers all fail validation vs cheap baselines; no student model adopted; event type/importance/causal/abstention/cloud targets undistilled.
4. **Cascade not deployable:** aggressive triggers lose events; L4 threshold collapses; abstention calibration failed; long-run cascade recall collapses (.24 vs .65); memory retrieval .625–.688; long-run is virtual synthetic, not real-time Android.
5. **OCR:** Japanese unverified (no JA model; 17.8% shared kanji); Chinese synthetic-only; WinOCR English-only; no real-game JP/ZH GT.
6. **Android:** no device/emulator run, no TFLite/Java benchmark, no APK integration; all latency numbers are host CPU proxies; FP32/FP16/INT8 parity only from Stage 10 reference.
7. **Paid APIs:** none called; cloud consultation numbers are mock token estimates only.
8. **Other:** DINOv3 (gated/custom license) and VideoMAE (CC-BY-NC) not used; Tesseract not installed; no human evaluation of companion experience.

## 11. Deliverables, verification and CU

- Deliverables (all under `research/real-world-cognition-lab/stage10_6/`): `FINAL_REPORT.md`, `OSS_TECHNOLOGY_SURVEY.md`, `DATASET_MANIFEST.json`, `TEACHER_COMPARISON.csv`, `TEACHER_FAILURE_ANALYSIS.md`, `SEMANTIC_GAME_UNDERSTANDING_REPORT.md`, `ACTIVE_PERCEPTION_REPORT.md`, `OCR_MULTILINGUAL_REPORT.md`, `DISTILLATION_REPORT.md`, `MODEL_COMPARISON.csv`, `ABLATION_RESULTS.csv`, `MEMORY_INTEGRATION_SPEC.md`, `HUMOR_INTEGRATION_SPEC.md`, `ANDROID_INTEGRATION_HANDOFF.md`, `API_COST_ESTIMATION.md`, `FAILURE_CASES.json`, `LICENSE_AUDIT.md`, `CU_USAGE.md`, `REPRODUCE.md`, `PROGRESS.md`, `RESEARCH_STATE.json`, `SHA256SUMS.txt`; plus `scripts/`, `tests/`, `inputs/`, `fixtures/`, `results/`.
- Verification: `SHA256SUMS.txt` regenerated after all files; `python -X utf8 -m unittest discover -s tests -p "test_stage10_6.py" -v`; commit/push/remote HEAD and GPU stop/final balance recorded in `CU_USAGE.md` and `PROGRESS.md`. Final GPU accounting: own L4 session stopped at 17:12:39 (`colab stop -s engawa-s10.6-lead`), final balance 79.69 CU, rate 0.08 CU/h (only the unrelated `engawa-sw-cpu` CPU session remains, untouched), Stage 10.6 account delta 3.90 CU. Commit, push and remote-HEAD match are verified operationally after SHA generation (see branch git log).

## 12. Reproduce

See `REPRODUCE.md` for CPU steps (dataset v2, fixture v2, subsets, baselines, feature teachers, OCR benchmark, cascade, long-run, tiny students, tables, manifest, SHA, tests) and GPU steps (session, upload, `teacher_vlm_run_v2.py` commands, downloads, scoring, stop).

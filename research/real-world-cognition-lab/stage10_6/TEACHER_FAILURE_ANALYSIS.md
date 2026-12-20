# Stage 10.6 — Teacher Comparison, Failure Analysis & Execution Status (Phase 2)

- Branch `research/stage10.6-semantic-game-distillation`. No paid API calls. **Teacher comparison was executed on an L4 GPU session in bounded scope** (after earlier A100/L4/T4 refusals during concurrent `engawa-s11-lead`; see `CU_USAGE.md`): Qwen3-VL-2B-Instruct modes A–G on a 42-window stratified subset (`mode42`), Qwen3-VL-4B-Instruct and Qwen3-VL-8B-Instruct mode C on the nested 30-window subset (`model30`), InternVL3-2B attempted on `model30` (load failed: transformers 5.24.1 incompatibility with its custom remote code), plus DINOv2-small and SigLIP2-base feature teachers on all 294 windows on CPU. Full-fixture (294-window) VLM evaluation was **not** run; results below state exact n and coverage.
- All teacher outputs are **pseudo-labels**, never human GT. Labels in the fixture are analyst/OCR-proxy (not human crowd/expert GT).

## 1. Executed VLM teacher comparison (GPU L4)

### 1.1 Scope and operations

- Session `engawa-s10.6-lead` (`gpu-l4-s-ut-ass1a0-1hhveiwam6574`, NVIDIA L4 23.66 GB, torch 2.14.1+cu130, transformers 5.24.1, bf16, greedy decoding, no sampling). Model weights stayed in the Colab cache; **no weights committed**.
- Fixture: `fixtures/teacher_windows_v2.npz` (294 windows: 4 JPEG frames oldest→NOW + 1 high-res NOW JPEG per window; no labels/title/future in prompts; automatic OCR/past-OCR context only). Subsets (`fixtures/teacher_subsets_v2.json`):
  - **mode42** (42 windows): final_test semantic_event 9, final_test semantic_negative 4, val semantic_event 8, val semantic_negative 4, final_test proxy_event 5, val proxy_event 4, synthetic 5, natural proxy 3; labels: **32 important / 10 non-important** (negatives are `semantic_negative` + non-event synthetic/natural proxy windows).
  - **model30** (30 windows, nested in mode42): final_test semantic_event 7, final_test semantic_negative 3, val semantic_event 6, val semantic_negative 3, final_test proxy_event 4, val proxy_event 3, synthetic 4; **23 important / 7 non-important**.
- Runs: **Qwen3-VL-2B-Instruct** modes C, A, B, D, E, F, G on `mode42` (7 × 42 = 294 generations; the first 4 final_test semantic windows of mode C were also the pilot). **Qwen3-VL-4B-Instruct, Qwen3-VL-8B-Instruct, InternVL3-2B** mode C on `model30` (see §1.3). Every generation saved per record (raw text, parsed JSON, normalized fields, latency) in `results/teacher_v2_<tag>_<mode>.json`; per-window JSONL checkpoints existed only in the Colab session (`/content/s106/ckpt`) and are not committed.
- Prompt: compact 15-key JSON schema (`observed_facts`, `current_state`, `important_events`, `change_since_previous`, `causal_candidates`, `relation_to_past`, `win_loss_evidence`, `importance`, `uncertainty`, `abstain`, `unknown`, `primary_event_type`, `is_important`, `win_loss`, `consult_cloud_llm`), allowed event enum, explicit speculation flag, and no future/label/title leakage. `max_new_tokens` 420 for 2B (520 for the 4-window pilot), 480 for other models.
- **Pilot lesson (JSON validity is prompt-sensitive):** an initial verbose prompt with `max_new_tokens=240` produced **0/8 valid JSON** parses (outputs truncated mid-field, e.g. ending at `"confidence": `). Adding compactness rules and raising the token budget produced **4/4 valid JSON** in pilot2 and **294/294 (100%) valid JSON** for 2B across A–G. JSON validity alone therefore says nothing about semantic quality.

### 1.2 Qwen3-VL-2B-Instruct input-mode ablation (`mode42`: 42 windows, 32 important / 10 non-important)

Metrics from `results/teacher_v2_scored.json` / `results/teacher_v2_analysis.json` (`scripts/score_teacher_v2.py`, `scripts/analyze_teacher_outputs.py`). Declared P/R/F1 count `is_important=true AND not abstain AND not unknown` as positive. **Strict P/R** additionally requires `primary_event_type` not in `{normal_play, none, benign_change, menu, loading}` (exposes self-contradiction). Event-type accuracy is exact-match (with `damage`↔`attack/hp_low`, `retry`↔`repeated_failure`, `hud_change`↔`hud_number_change_proxy`) on important windows.

| Mode | Visual input | Valid JSON | Latency mean / p95 (s) | VRAM peak (GB) | `is_important=true` rate | Declared P / R / F1 | Strict P / R | Event-type acc (n) | Unfounded win/loss rate | Abstain rate | Self-contradiction rate | Top predicted `primary_event_type` |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **A** | single NOW frame | 1.0 | 8.86 / 10.11 | 4.527 | .619 | .808 / .656 / .724 | .875 / .219 | .094 (3/32) | 3/37 = .081 | .381 | .429 | normal_play 24, none 10, attack 3 |
| **B** | high-res NOW frame | 1.0 | 8.91 / 10.03 | 4.533 | .667 | .821 / .719 / .767 | .889 / .250 | .094 (3/32) | 3/37 = .081 | .333 | .452 | normal_play 24, none 9, attack 3 |
| **C** | 2×2 composite, 4 frames | 1.0 | 11.06 / 13.05 | 4.527 | **1.000** | .762 / 1.000 / .865 | 1.000 / .281 | .094 (3/32) | 4/37 = .108 | .000 | .786 | normal_play 32, damage 3 |
| **D** | 2×2 HUD-ROI crops | 1.0 | 11.01 / 14.21 | 4.533 | **1.000** | .762 / 1.000 / .865 | 1.000 / .313 | .125 (4/32) | 3/37 = .081 | .000 | .762 | normal_play 32, damage 4 |
| **E** | C + automatic OCR text | 1.0 | 11.27 / 13.38 | 4.545 | **1.000** | .762 / 1.000 / .865 | 1.000 / **.375** | .125 (4/32) | 3/37 = .081 | .000 | .714 | normal_play 29, enemy_spawn 4 |
| **F** | E + past OCR events | 1.0 | 11.35 / 13.42 | 4.572 | .976 | .756 / .969 / .849 | 1.000 / .281 | .094 (3/32) | 3/37 = .081 | .024 | .762 | normal_play 33, damage 2 |
| **G** | F + genre + HUD context | 1.0 | 11.35 / 13.95 | 4.589 | **1.000** | .762 / 1.000 / .865 | 1.000 / .344 | .094 (3/32) | 3/37 = .081 | .000 | .738 | normal_play 30, enemy_spawn 3 |

Split slices (recorded coverage; wide CIs due to tiny n): `mode42_val_analyst` (12 windows: 8 pos / 4 neg) declared F1: A .625, B .778, C–G .800 (all-positive threshold for C–G); strict recall .125 (A/B), .250–.375 (C–G); event-type accuracy 0–.125. `mode42_final_test_analyst` (13 windows: 9 pos / 4 neg) declared F1: A .941, B 1.000, C–G .818; B's 1.000 comes with abstaining on all 4 negatives and 0% abstention on positives; strict recall A .333, B .444, C .333, D .556, E .444, F .333, G .444. Synthetic slice (5 windows: 4 pos / 1 neg) declared F1 .75–.889; synthetic terminal claims were frequently wrong (3/5 unfounded win/loss claims in mode C).

**Findings from the 2B mode ablation:**
1. **Multi-frame/OCR modes over-claim:** C–G mark 97.6–100% of windows important (importance mean .86–.92) with 71–79% of primary types `normal_play` — the declared precision .762 equals the base rate (32/42) and recall 1.0 is an artifact of predicting everything important. Strict event recall stays .281–.375; the mode with most context (G) does not beat C/D/E.
2. **Single-frame modes are more cautious but weak:** A/B abstain on 33–38% of windows and mark fewer important (.619/.667), yielding lower recall (.656/.719) and better precision (.808/.821). Mode B has the best declared val_analyst F1 (.778) and final_test_analyst F1 (1.0 via abstaining on all 4 negatives), yet strict event recall is only .125/.444 and type accuracy 9–11%.
3. **OCR/past context (E/F/G) gives only a small strict-recall gain** (E .375 vs C .281; G .344) and no type-accuracy gain over D/E (.125); extra latency is +0.3 s vs C. On this fixture automatic OCR text is sparse/empty for many windows (e.g. Anarch/SuperTux windows have empty OCR), limiting its effect.
4. **Latency/VRAM:** single image A/B ≈ 8.9 s/window; 4-frame composites C/D ≈ 11.0 s; OCR/past E/F/G ≈ 11.3 s. VRAM 4.53–4.59 GB on L4. Running 2B on the full 294-window fixture × 7 modes would need ≈ 294×7×~10.5 s ≈ 6.0 h (~16.4 CU at 2.73 CU/h) — the reason for bounded subsets under the 30 CU cap and session time.

### 1.3 Multi-model comparison on nested `model30` (mode C; 30 windows, 23 important / 7 non-important)

| Model (mode C, `model30`) | VRAM peak (GB) | Valid JSON | Latency mean / p95 (s) | `is_important=true` | Declared P / R / F1 | Strict P / R | Type acc | Abstain pos / neg | Self-contradiction | Unfounded WL | Terminal WL acc | `consult_cloud_llm` |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **Qwen3-VL-2B-Instruct** | 4.53 | 1.0 | 11.06 / 13.05 | 1.000 | .767 / 1.000 / .868 | 1.000 / .304 | .087 | .000 / .000 | .767 | 3/27 = .111 | 0/3 | 0% |
| **Qwen3-VL-4B-Instruct** | 9.23 | 1.0 | 8.48 / 10.42 | .167 | 1.000 / .130 / .231 | 1.000 / .087 | .174 | .870 / 1.000 | .033 | 0/27 | 0/3 | 60.0% |
| **Qwen3-VL-8B-Instruct** | 17.93 | 1.0 | 13.19 / 16.20 | .333 | 1.000 / .435 / .606 | 1.000 / .348 | .174 | .304 / 1.000 | .067 | 1/27 = .037 | 0/3 | 26.7% |
| **OpenGVLab/InternVL3-2B** | — | — | — | — | — | — | — | — | — | — | — | — (load failed) |

Sub-slices restricted to the same 30 windows (wide CIs; n = 4–10):

| Run (mode C) | `model30_val_analyst` (n=9; 6 pos/3 neg): declared P/R/F1; strict R; type acc; abstain pos/neg | `model30_final_test_analyst` (n=10; 7/3): declared P/R/F1; strict R; type acc; abstain pos/neg | `synthetic` (n=4; 3/1): declared P/R/F1; unfounded WL |
|---|---|---|---|
| Qwen3-VL-2B-Instruct | .667/1.000/.800; sR .333; type 0; abst 0/0 | .700/1.000/.824; sR .286; type .143; abst 0/0 | .800/1.000/.889; unfounded WL 3/5 (mode42 synthetic slice) |
| Qwen3-VL-4B-Instruct | 1.000/.167/.286; sR .167; type .167; abst .833/1.0 | .000/.000/.000; sR 0; type .143 (abstained guesses); abst 1.0/1.0 | 1.000/.667/.800; unfounded WL 0/4 |
| Qwen3-VL-8B-Instruct | 1.000/.167/.286; sR .167; type .167; abst .167/1.0 | 1.000/.714/.833; sR .571; type .143; abst 0/1.0 | 1.000/1.000/1.000; unfounded WL 1/4 |
| InternVL3-2B | — | — | — |

**Findings from the multi-model comparison:**
1. **Model scale shifts the failure mode from over-claiming to over-abstaining, not to competence.** 2B marks 100% of windows important with 0% abstention and 0% cloud consultation; 4B abstains on **90%** of windows (83.3% of important windows, 100% of negatives), marks `unknown` 90%, asks for cloud consultation on 60%, leaves `observed_facts` empty on most records (facts present 6.7%), and commits on only 3/30 windows (val reward correct; synthetic `boss_spawn` correct; synthetic `comeback` → `menu` wrong). 8B is intermediate: abstain 46.7% overall (30.4% of important windows, 100% of negatives), importance-true 33.3%, consult 26.7%; on `model30` it declares 10/23 important (P 1.000 / R .435 / F1 .606; strict R .348), on `final_test_analyst` 5/7 positives with 0/3 negatives (P 1.000 / R .714 / F1 .833), but on `val_analyst` only 1/6 positives (F1 .286).
2. **Event typing remains near chance for every model:** event-type field accuracy on important `model30` windows is 8.7% (2B) and 17.4% (4B/8B). Across the 13 semantic_event windows in `model30`, victory is 0/2 for all three, defeat 0/1, death 0/1, comeback 0/1 (2B/8B predict `attack`; 4B `normal_play`), damage 1/5 each, reward 1/3 (4B/8B) vs 0/3 (2B). 4B's 2 correct types occur on records it abstains on or commits; 8B's correct types: 1 damage, 1 reward (plus synthetic hits). No model produces a usable event-type teacher.
3. **None beats same-window baselines on validation** (see §1.4): on `model30_val_analyst` B_max reaches AUROC .889, P .857 / R 1.000 / F1 .923 at its val threshold, vs 2B declared F1 .800 (strict R .333), 4B F1 .286 (abstain 83% of positives), 8B F1 .286 (abstain 17% of positives). On `model30_all`, baseline F1 .78–.88 vs 2B declared .868 (= base rate, all-positive), 4B .231, 8B .606. On the 10-window `model30_final_test_analyst` slice, 8B declared F1 .833 (abstaining on all 3 negatives) vs C_max/G_imp F1 1.000 (tiny n) and A_max .824.
4. **Cost:** 4B is faster than 2B in wall time (8.48 s vs 11.06 s mean) because it emits short abstentions; 8B is slowest (13.19 s mean, 16.20 s p95) and needs **17.93 GB VRAM** (fits 24 GB L4, not a 16 GB T4 safely), 4B 9.23 GB, 2B 4.53 GB. All 100% valid JSON.
5. **InternVL3-2B could not be loaded** in the Colab environment (torch 2.14.1+cu130, transformers 5.24.1): (a) `AutoModelForImageTextToText` → `ValueError: Unrecognized configuration class InternVLChatConfig`; (b) `AutoModel(..., trust_remote_code=True)` with `device_map="cuda"` and (c) without `device_map` then `.to("cuda")` → `AttributeError: 'InternVLChatModel' object has no attribute 'all_tied_weights_keys'` inside the transformers 5.24.1 loading path. No records generated; `results/teacher_v2_InternVL3_2B_error.json`, pilot script `scripts/internvl_pilot_attempt.py`. Would require pinning an older transformers (e.g., 4.49–4.52) or an updated integration. InternVL3-8B / InternVL3.5 variants were not attempted.

### 1.4 Same-window baseline comparison on the GPU subsets (`results/baseline_subset_metrics.json`)

Baselines were computed from the same 4 stored JPEG frames per window (`results/v2_window_rows.json`) and restricted to the teacher subsets; thresholds are the Stage 10.6 val-tuned thresholds from `results/v2_window_eval.json`; AUROC is threshold-free. Small n makes CIs wide, but the comparison uses identical windows.

| Subset | n (pos/neg) | A_max AUROC | A_last AUROC | B_max AUROC | F_max AUROC | C_max AUROC | D_max AUROC | G_imp_max AUROC | OCR cue AUROC |
|---|---|---|---|---|---|---|---|---|---|
| mode42 all | 42 (32/10) | **.756** | .706 | .609 | .728 | .728 | .538 | .669 | .531 |
| mode42 val_analyst | 12 (8/4) | .531 | .406 | **.875** | .750 | .438 | .344 | .063 | .625 |
| mode42 final_test_analyst | 13 (9/4) | **1.000** | 1.000 | .500 | .889 | 1.000 | 1.000 | 1.000 | .500 |
| mode42 synthetic | 5 (4/1) | 1.000 | 1.000 | 1.000 | .500 | .750 | .250 | 1.000 | .500 |
| model30 all | 30 (23/7) | .727 | .714 | .643 | **.776** | .702 | .640 | .658 | .544 |
| model30 val_analyst | 9 (6/3) | .556 | .500 | **.889** | **.889** | .500 | .444 | .111 | .667 |
| model30 final_test_analyst | 10 (7/3) | **1.000** | 1.000 | .500 | .857 | 1.000 | 1.000 | 1.000 | .500 |

- On `mode42_val_analyst` (12 windows), **B_max (ScreenChangeAnalyzer) reaches AUROC .875 and P .80 / R 1.0 / F1 .889** at its val threshold, while the 2B teacher's best declared val_analyst F1 is .800 (strict recall .125–.375). On `mode42_final_test_analyst` (13 windows) C_max/D_max/G_imp_max reach AUROC 1.000 at val thresholds (trivial all-positive A_max also .818 F1), while the 2B teacher declared F1 is .818 (strict recall .333–.556).
- **Conclusion: no executed VLM teacher beats cheap baselines on validation** for detection, event type, abstention or win/loss. On `model30_val_analyst` (9 windows: 6 pos / 3 neg) B_max reaches AUROC .889 and P .857 / R 1.000 / F1 .923 at its val threshold, vs 2B declared F1 .800 (strict R .333), 4B F1 .286 (abstains on 5/6 positives), 8B F1 .286 (abstains on 1/6 positives, 0/3 negatives); on `model30_all` baseline F1 .78–.88 vs 2B declared .868 (= base rate), 4B .231, 8B .606. There is **no teacher-win basis for distillation from any executed VLM**; InternVL3-2B did not load.

## 2. Teacher failure taxonomy (with concrete evidence)

### 2.1 Schema compliance ≠ semantic compliance
- 100% JSON validity after prompt compaction, and 100% of records contain non-empty `observed_facts` and `causal_candidates`; but contents are trivial/incorrect: causal candidates like `"frame progression"`, `"game loop"`; `relation_to_past` like `"frames show sequential gameplay"` when no past was given; observations such as `"character with a white sail-like object"` for Anarch's weapon/HUD, or `"pixelated 2D game"` for a 3D voxel-style FPS view.
- Enum violations occur despite the allowed list: `repair`, `repair_complete`, `flag_taken`, `flag_taked` appear as `primary_event_type` (not in the enum or not the expected canonical type).

### 2.2 Importance over-claiming and self-contradiction
- Modes C–G set `is_important=true` on 41–42/42 windows (97.6–100%), with importance mean .86–.92 and uncertainty near 0, while 71–79% of `primary_event_type` values are `normal_play`. The model lists `normal_play` in `important_events` with confidence ~0.9–0.95 and still sets `is_important=true`, contradicting the prompt rule ("ordinary play → is_important=false, importance low").
- Strict event recall on important windows is only **.219–.375** across all modes (i.e., 62–78% of important windows receive a non-event primary type). The Stage 10/10.5 problem (all-positive thresholds and unsupported importance) persists in the 2B teacher.

### 2.3 Event-type confusion (mode42 semantic_event windows, n=17: damage 6, reward 4, victory 4, comeback 1, death 1, defeat 1)
- **victory:** 0/4 correct in A, B, C, D, F, G; only mode E got 1/4 (`victory`), others predicted `normal_play` (or `heal`/`benign_change`).
- **reward:** 0/4 correct in every mode (predicted `normal_play`, `damage`, `enemy_spawn`, `repair`, `repair_complete`).
- **damage:** 1/6 correct in every mode (predicted `normal_play` 4–5/6, `attack`, `enemy_spawn`).
- **defeat:** 0/1 in every mode (`normal_play`). **death:** 0/1 (`normal_play`, `flag_taken`, `flag_taked`). **comeback:** 0/1 (`attack`/`damage`).
- Overall event-type accuracy on important windows: **9.4–12.5%** (3–4/32), far from usable; Macro-F1 is not computed because most classes have zero correct predictions in the subset.

### 2.4 Abstention is uncalibrated
- A/B abstain on 38.1%/33.3% of all windows (positive abstain .344/.281; negative abstain .50/.50), while C–G abstain on 0–2.4%. `unknown` rates mirror this (A .310, B .286, C–G 0–.024).
- Consequence: single-frame modes miss positives via abstention; multi-frame/OCR modes never abstain and over-claim. The teacher cannot supervise an abstention/unknown target.

### 2.5 False win/loss claims and terminal evidence
- Unfounded win/loss claims occur on **3–4 of 37 non-terminal windows per mode (8.1–10.8%)**. Concrete 2B examples: reward window `s106_sema_0010_junk_runner_64_083` predicted `repair_complete` with `win_loss="win"` and evidence `"Repair complete"`; synthetic attack window `s106_syn_021` predicted `damage` with `win_loss="loss"`; synthetic death window `s106_syn_030` predicted `death` with `win_loss="loss"`; synthetic comeback window `s106_syn_042` predicted `revive` with `win_loss="win"` from `"score changed from 85 to 149"`.
- Terminal win/loss accuracy is **0/5 (A, B, C, D, G)** and **1/5 (E, F)** — the teacher essentially never emits a correct terminal win/loss claim on the actual victory/defeat windows.

### 2.6 Grounding / role / temporal errors
- Role attribution: synthetic damage/death windows are reported as `loss`, conflating character death/damage with match loss; rewards are reported as `repair_complete`/win.
- OCR reliance: in mode G (full context) automatic OCR/past events did not fix type accuracy (9.4%); on windows with empty OCR the model still emits confident types (normal_play) rather than abstaining.
- Resolution/visual limits: fixture frames for non-FPS titles are upscaled from 160×90 caches and stored at 480 px; the 2B model misreads small HUD text/overlays (e.g., SuperTux level-complete text, Junk Runner damage indicator) — high-res NOW frames are 960-class only for original sources; this limits all VLM teachers on subtle events.

### 2.7 Cost/latency/VRAM
- 2B: 8.9–11.4 s/window, peak VRAM 4.53–4.59 GB, 100% JSON valid. Not real-time (even 1 window/6 s > 6 s window spacing; 0.09–0.11 windows/s); teacher-only use. 4B/8B/InternVL numbers in §1.3.

## 3. Executed feature teachers (CPU): DINOv2-small and SigLIP2-base

Executed with `scripts/feature_teacher_eval.py` (transformers 5.27.1 + torch 2.16.0+cpu; CPU proxy — no GPU latency/VRAM; weights not committed). 294 windows × 4 frames = 1,176 images per model, 480 px JPEG, batch 16. Score variants: cosine distance between consecutive embeddings (last step / max over 3 steps / frame1→frame4) and mean pairwise dispersion.

| Model (params) | License | CPU embedding time / latency | Score | Analyst train AUROC (n36, pos31) | **Val AUROC (n25, pos12)** | Final-test analyst AUROC (n38, pos23) | Proxy final AUROC (n70, pos55) | Synthetic AUROC (n54, pos42) |
|---|---|---|---|---|---|---|---|---|
| **DINOv2-small** (22.06M) | Apache-2.0 | 269.1 s / 1,176 imgs = 228.8 ms/img | `dist_last` | .9935 | **.4038** [.180, .656] | .9420 [.827, 1.0] | .6103 [.490, .717] | .4643 [.215, .741] |
| DINOv2-small | | | `dist_max` | .9871 | **.3077** | .8638 | .5848 | .4603 |
| DINOv2-small | | | `dist_41` | .9097 | .4038 | .8812 | .5885 | .4643 |
| DINOv2-small | | | `dispersion` | .9871 | .3910 | .9130 | .5909 | .4643 |
| **SigLIP2-base** (375.19M total; vision+text loaded) | Apache-2.0 | 375.3 s / 1,176 imgs = 319.2 ms/img | `dist_last` | .9290 | **.3782** | .9623 | .6127 | .5000 |
| SigLIP2-base | | | `dist_max` | .9806 | **.2628** | .8609 | .5848 | .4980 |
| SigLIP2-base | | | `dist_41` | .9613 | .3718 | .8638 | .5848 | .4980 |
| SigLIP2-base | | | `dispersion` | .9871 | .2821 | .8667 | .5897 | .4960 |

Thresholded dist_last at train-tuned threshold .0074 (DINOv2): final-test analyst precision .8519, recall 1.0, F1 .92 (n=38) — **do not generalize from this subset**.

### Observed failure modes of the feature teachers
1. **Split/title confounding:** DINOv2/SigLIP2 score very high on the final-test analyst subset (.942/.962) and training titles (.99/.93) but **below chance on validation titles (.404/.378; dist_max .263–.308)** and near chance on synthetic overlays (.464/.500) and proxy labels (.585–.613). Final-test analyst windows are dominated by large-overlay Red Eclipse/Anarch events; validation titles contain subtle events (SuperTux victory A_max .0037–.0075, Junk Runner damage).
2. **Not better than cheap frame-difference:** on the same windows A_max/A_last reach final-test analyst .951/.968, final-test all .716/.725, val analyst .417/.462; DINOv2/SigLIP2 do not show a consistent advantage and cannot support selective distillation.
3. **No semantic interpretation:** appearance-change scores cannot distinguish victory from death, damage from cutscene, reward from HUD score tick, and provide no event type, importance calibration, causal candidates, or abstention.
4. **False positives on large benign changes / missed subtle HUD events:** embedding distance reacts to camera cuts/loadout screens and misses small HUD-number/icon changes.
5. **Cost/size:** DINOv2-small 22.06M params (~88 MB fp32 conceptual), SigLIP2-base 375M params (1.5 GB safetensors), CPU latency 229–319 ms/image — far above the ≤5 MB Android budget; not shipped.
6. **DINOv3 gated/custom license and VideoMAE non-commercial** were not executed (see `LICENSE_AUDIT.md`).

## 4. Lessons for a future GPU teacher run

1. **Prompt and budget first:** verbose schema + 240 tokens truncated 8/8; compact prompt fixed JSON validity. Report JSON validity alongside strict semantics; add a few-shot example or schema-constrained decoding and test whether `normal_play` self-contradiction disappears.
2. **Do not treat declared `is_important` as detection:** require consistency between `primary_event_type` and `is_important` (strict metric), and score event type, abstention, unfounded win/loss, and causal evidence separately.
3. **Validation titles matter:** with only 12–13 semantic validation windows (and 25–30 windows per GPU subset), CIs are wide and subset AUROCs swing wildly (e.g., G_imp val_analyst .063 vs final_test_analyst 1.000). Use val/synthetic for selection; keep final_test report-only; expand validation titles/negatives.
4. **Same-window baselines are the floor:** B_max .875 AUROC on mode42_val_analyst, C_max/D_max/G_imp 1.0 on the 13-window final_test_analyst slice, trivial A_max all-positive .865 F1 on mode42. Any teacher distillation requires a clear validation win over these floors.
5. **Latency/VRAM cost of VLM teachers:** 2B ≈ 9–11 s/window, 4.5 GB; 4B/8B/InternVL numbers in §1.3; full-fixture 7-mode 2B alone ≈ 6 h. Use bounded stratified subsets for exploration and reserve full-fixture runs for the best model/mode.
6. **Check 20–30 raw outputs per mode manually:** JSON errors, enum violations, hallucinated HUD values, role attribution (player vs feed), temporal confusion, causal overclaim, false comeback/win claims (examples in §2).

# Stage 10.6 Phase 0 — OSS & Technology Survey (Semantic Game Understanding + Selective Distillation)

- Survey date: 2026-12-20, branch `research/stage10.6-semantic-game-distillation` (base `research/stage10.5-game-teacher-distillation @ cef05dd`).
- Scope: observe / understand / react only; no game control or input injection. No paid external API calls. Licenses below were read from GitHub/Hugging Face APIs, repository `LICENSE` files, model cards, and papers on the survey date. They are research notes, not legal advice. **Code license, model-weight license, and training-data license are listed separately** because they differ (e.g., InternVL3 cards vs repo; DINOv3 custom license; VideoMAE non-commercial).
- Context checked read-only: `origin/main` (latest `0aef4e9`), Stage 8 `7b54684`, Stage 9 `5f157e6`, Stage 10 `49ce508`, Stage 10.5 `cef05dd`, Phase 15 `a30a2b8`, Stage 11 worktree progress (L4 session `engawa-s11-lead` active; Stage 11 was left untouched), Stage 12 humor branch `origin/research/stage12-japanese-humor` (referenced for integration spec only).

## 1. Companion / environment context

| Technology | Code / weights license | What it does | Stage 10.6 decision |
|---|---|---|---|
| **Project AIRI** (`moeru-ai/airi`, docs `airi.moeru.ai`) | Code: MIT. Character assets/Live2D/VRM: user-supplied; own terms. | Self-hosted AI companion (Live2D/VRM, STT/TTS, memory, vision/screen awareness, experimental Minecraft/Factorio integrations). Game agents use Mineflayer/RCON (control); screen awareness is VLM description. | Design context only (observe/react companion, opt-in screen awareness); no code reused. |

## 2. Vision-language teacher models

| Model family | Code / weights license (verified) | Key facts | Stage 10.6 use |
|---|---|---|---|
| **Qwen3-VL-2B / 4B / 8B Instruct** (`QwenLM/Qwen3-VL`; arXiv:2511.21631; HF `Qwen/Qwen3-VL-{2B,4B,8B}-Instruct`) | Code Apache-2.0; HF model cards `license:apache-2.0` (all three; verified 2026-12-20). Training data: Qwen public multimodal corpora (not redistributed; terms per Qwen license). | Dense 2B/4B/8B (plus 32B/MoE), interleaved image/video input, OCR across many languages, video timestamps, strong GUI/agent ability. | **Executed on L4 GPU in bounded scope**: 2B modes A–G on `mode42` (42 windows, 294 generations, 100% valid JSON but severe semantic/over-claim failures); 4B/8B mode C on `model30` (30 windows). Full 294-window fixture not evaluated. Results/failures: `FINAL_REPORT.md` §4, `TEACHER_FAILURE_ANALYSIS.md`, `CU_USAGE.md`. |
| **InternVL3-2B / 8B** and **InternVL3.5-4B / 8B** (`OpenGVLab/InternVL`; arXiv:2504.10479) | Repo code MIT; **HF model cards for `InternVL3-2B`, `InternVL3-8B`, `InternVL3_5-4B`, `InternVL3_5-8B` = `license:apache-2.0`** (verified via HF API 2026-12-20). Repo README says project MIT; parts from other sources carry their own licenses. Poster notes `-hf`/`-AWQ` re-publications sometimes declare different `license:other` — exact repo must be checked. Training data: InternVL multimodal corpora (not redistributed). | 2B/8B and 3.5 family; custom code / trust_remote_code historically; native multimodal pretraining, GUI/3D/OCR strengths. | Secondary teacher candidate; `OpenGVLab/InternVL3-2B` attempted on L4 (mode C, `model30`, AutoProcessor/AutoModel fallback) — see `FINAL_REPORT.md` §4.3 for load/run outcome; InternVL3-8B / 3.5 variants not executed. |
| Qwen2.5-VL-3B (prior Stage 9 reference) | qwen-research (research-only per Stage 9 audit) | Non-commercial terms. | Not used. |

## 3. Vision feature extractors / embedding teachers

| Model | Code / weights license | Key facts | Stage 10.6 use |
|---|---|---|---|
| **DINOv2-small** (`facebook/dinov2-small`; arXiv:2304.07193) | Code Apache-2.0 (repo LICENSE); HF card `license:apache-2.0`. Data: LVD-142M (public images, not released). | 22M ViT-S/14 self-supervised features. | **Executed on CPU** in Stage 10.6 (`feature_teacher_eval.py`) over 294 teacher windows ×4 frames; CPU proxy, no GPU VRAM. Results in `results/feature_teacher_eval.json` / `TEACHER_COMPARISON.csv`. |
| **DINOv3** (`facebookresearch/dinov3`; arXiv:2508.10104) | **Custom DINOv3 License** (not OSI; code + weights; gated manual HF access; commercial use allowed with conditions: include license + "Built with DINOv3" when redistributing weights/derivatives, acknowledge in publications, trade-control/use exclusions; Meta may amend). Training data: LVD-1689M/SAT (not released). | Stronger dense features; 12 gated checkpoints. | Not used: gated weights + custom license not needed for Stage 10.6; DINOv2-small sufficient as an open Apache-2.0 feature-teacher baseline. |
| **SigLIP2 base** (`google/siglip2-base-patch16-224`) / SigLIP | Code/weights Apache-2.0 (HF API verified for both `siglip-base-patch16-224` and `siglip2-base-patch16-224`/`so400m`). Data: WebLI (not released). | 86M ViT + text tower; strong semantic features. | **Executed on CPU** via vision tower (`feature_teacher_eval.py`) over the same windows; compared to DINOv2/low-res baselines. |
| **VideoMAE-base** (`MCG-NJU/videomae-base`) | **CC-BY-NC-4.0 (non-commercial)** (HF API verified). Data: Kinetics-400 etc. | Masked video pretraining; video classification features. | Rejected for product/distillation due to non-commercial license; cited only (Stage 9 also rejected). |
| **InternVideo2** (`OpenGVLab/InternVideo2-*`) | HF tags Apache-2.0 (exact repo gated/auto; verified tag on `InternVideo2-Stage2_1B-224p-f4`). Data: internal video corpora. | Large video foundation model. | Surveyed only; heavy for Stage 10.6 and gated; not used. |

## 4. Gameplay understanding, HUD/UI & video-event benchmarks

These are **benchmarks/evaluation frameworks**, not permissively reusable game-state teachers or training data; none were downloaded or used to train/deploy.

| Work / resource | License / access notes | Relevance | Stage 10.6 decision |
|---|---|---|---|
| **VideoGameBench** (`alexzhang13/videogamebench`, arXiv:2505.18134) | Repo MIT; paper CC BY 4.0; games/ROM-like assets separate. | VLM agents playing real games; measures task success, not HUD-state calibration. | Cited prior art from Stage 10; no data reuse. |
| **GameplayQA** (ACL 2026; HF dataset `wangyz1999/GameplayQA`) | Dataset on HF with its own terms (not verified for redistribution); commercial game recordings. | Dense POV-synced multi-video gameplay annotations (9 games, 2.4K QA, 1.22 labels/s; Self–Other–World taxonomy); frontier MLLMs show temporal/role-attribution gaps. | Surveyed as taxonomy/benchmark design reference (Self–Other–World, diagnostic distractors); **not downloaded**; our event schema separates subject (player/feed/team). |
| **LMGame-Bench** (ICLR 2026) | Benchmark code/data terms per repo (not verified); 6 games via Gym-style API. | Shows VLMs struggle to extract board-game states from images; textual state from backend greatly helps. | Supports separation of screen-only vs game-backend state; not reused. |
| **LVLM-Playground** (ICLR 2025; `xinke-wang/LVLM-Playground`) | Repo terms not verified; no data copied. | Evaluates LVLMs on game perceiving/QA/rules/playing. | Cited only. |
| **V-MAGE** (ACL Findings 2026) | Benchmark paper; assets not reused. | Vision-centric MLLM game evaluation; complex scenarios remain hard. | Cited only. |
| **LUDOBENCH** (ICLR 2026) | Benchmark paper; tabletop games. | Multimodal game comprehension (perception > rules integration > planning). | Cited only (analog tabletop, not digital HUD). |
| **GameVerse / AtariBench** (PMLR/NeurIPS 2026) | Benchmarks; assets not reused. | Reflection-and-retry, spatiotemporal reasoning in Atari; VLMs struggle with fast state changes. | Cited as context for temporal evaluation needs. |
| **Lost in the Interface** (SIGGRAPH Asia 2025; `XiangLiSky/Lost-in-the-interface`) | Repo terms not verified; screenshots of 4 games. | Structured UI complexity benchmark for LVLMs; UI elements vs informational elements. | Cited for HUD/UI complexity awareness; no data copied. |
| **Q3Vision** (ACM DOI 10.1145/3793811.3793821, 2026) | Paper; no code/data license verified. | YOLO detection + OCR on Quake III Arena HUD for state reconstruction. | Cited prior art; our corpus has no Quake III video and we avoid fixed game coordinates. |
| **Stage 10/10.5 own corpus** | Public Commons recordings (GPL/CC BY/CC BY-SA/PD/MIT; manifest in `../stage10/` & `../stage10_5/`); raw videos not committed. | 16 videos / 14 titles / 10 genres, first 90 s @1 fps 160×90 + local raw access. | Reused read-only; Stage 10.6 expands annotations to 865 events (147 analyst semantic + 718 OCR proxy) across title-level train/val/final_test splits. |

## 5. Temporal image understanding & selective knowledge distillation

| Topic / tool | License / nature | Relevant finding | Stage 10.6 use |
|---|---|---|---|
| Temporal models: TCN, GRU, HMM, state machine, window GBDT | Own code; PyTorch BSD-3; scikit-learn BSD-3; hmmlearn BSD-3 (reference) | Stage 10 synthetic results: state machine .736 macro-F1 > 5 s window .732 > TCN .651 > GRU .567 > HMM 0; TCN/GRU severe false-assertion rates high (.56/.90); OOD uncertain rates ~0–2%. | Reuse Stage 10 temporal results as baselines; Stage 10.6 Phase 7 uses cascade state machine/dedup; no new complex temporal model without evidence. |
| Knowledge distillation (KD) for multimodal / event models | Methods (response/feature/relation distillation; selective KD) are public research, not copied code. | Distilling a whole VLM into a tiny model is unnecessary and brittle; teacher superiority per task must be measured first. | Stage 10.6 selective policy: only distill tasks where a teacher beats frame-diff/OCR/Stage10 baselines on validation titles, evaluated on untouched final_test titles. Feature teachers and bounded-scope VLM teachers executed; **no teacher win** on validation → no distillation. |
| LightGBM / gradient boosting | LightGBM MIT (not installed in this environment); scikit-learn HGB BSD-3 | Strong tabular baseline; HGB used as GBDT proxy. | Student candidates: decision tree, HGB, MLP, logistic, state machine/hybrid (`eval_v2_windows.py`); no adoption without beating baselines. |
| Temporal video encoders (VideoMAE, InternVideo2) | See §3 (NC / gated). | Heavy; Stage 9 showed frozen video/image embeddings weak for game UI proxy. | Not adopted; DINOv2-small & SigLIP2-base feature-change baselines executed instead. |

## 6. Active perception, ROI selection, abstention & cloud consultation

| Topic / work | Source / license | Idea | Stage 10.6 application |
|---|---|---|---|
| Active Visual Perception survey | Sensors 2026 (MDPI, open access review); no code | Observation selection (what/where/when) must justify acquisition cost; stopping ≠ success; abstain/ask for help when uncertainty unresolvable. | `ACTIVE_PERCEPTION_REPORT.md`: 5-layer cascade, ROI OCR gating, explicit abstention, mock cloud consultation (no real API). |
| **ActiView** (ACL 2025) | Benchmark paper; no assets reused | MLLMs poor at active zooming/shifting; multi-image interleaved helps. | Supports high-res ROI crops and multi-time frames as teacher input modes D/C. |
| **Co-GLANCE** (arXiv 2606.09919) | Paper; no code reused | Conformal prediction + selective abstention drives active perception and conservative fallback. | Design basis for uncertainty thresholds / conservative fallback on abstain; no conformal guarantee claimed in Stage 10.6. |
| **ReCoVERR** (ACL Findings 2024) | Paper; code GitHub (not copied) | Over-abstention wastes correct predictions; gathering reliable evidence can recover coverage without increasing risk. | Justifies ablation of multi-frame/OCR context (modes E/F/G) vs single frame (A); not implemented as LLM loop. |
| **FOVEA / S-BOED** (PMLR 2026) | Paper | Active high-res crop proposal under perceptual bandwidth limits. | Context for ROI hierarchy (top 28% + bottom 36% relative HUD bands); no fixed game coordinates. |
| **ASPEST** (arXiv 2304.03870) | Paper | Active selective prediction under distribution shift. | Context for title-level validation/final separation and uncertainty-aware selection; not reused as code. |
| Our prior Stage 10.5 probes | Own results | Low-res HGB predicts high-res OCR informativeness with AUROC .621; at 10% calls catches 31–35% informative frames (misses ~65–70%) → aggressive skipping rejected. Frame-diff .719 AUROC for high-stakes proxy; G .485 → no learned cloud gate adopted. | Retained as baseline in `ACTIVE_PERCEPTION_REPORT.md` and cascade design. |

## 7. Reuse vs re-research (summary)

- **Reused directly (read-only):** Stage 10.5 semantic events (146), negatives, teacher windows v1 (54 synthetic + 16 natural proxy), Phase 1 OCR cache & runtime ablations, Stage 10.5 RapidOCR timelines; Stage 10 simulator/models (GameUI-Net, S8/S9 CNNs, ScreenChangeAnalyzer port, importance + Phase14 adapter); Stage 10/8/9 raw videos (SHA256 verified) and licenses; product classes read-only for Phase 5 mapping.
- **Adapted in Stage 10.6:** title-level splits (train / val / final_test), dataset v2 with 147 semantic + 718 OCR-proxy events (865 total), 294-window teacher fixture v2 with A–G input modes, 7-output teacher prompt schema (adds `causal_candidates`, `relation_to_past`), DINOv2/SigLIP2 CPU feature-teacher evaluation, multi-lingual OCR synthetic benchmark, cascade/Android specs.
- **New Stage 10.6 research:** VLM teacher runner/checkpointing (Qwen3-VL-2B/4B/8B, InternVL3-2B attempted), input-mode ablation A–G on `mode42` (42 windows), model comparison on `model30` (30 windows), DINOv2/SigLIP CPU feature teachers on 294 windows, tiny CNN/TCN/GRU students, selective-distillation decision (no teacher win → no adoption), 5-layer cascade with mock cloud consultation, API cost/token estimates, long-run virtual 15/30/60/120 min cascade evaluation. **GPU: one L4 session acquired after earlier refusals (see `CU_USAGE.md`); evaluation is bounded-scope, not full-fixture.**

# Stage 10 — Failure Analysis & Disclosed Gaps

This file deliberately foregrounds what failed, what was not executed, and which claims Stage 10 does **not** support. Branch `research/stage10-game-understanding`, local CPU run, 0 CU, no paid API.

## 1. The headline failure: no method reaches the real-game target

- On the 5 **held-out game titles** (n=578 frames, 368 OCR-proxy positive), natural-proxy AUROC is **A frame-diff .6846** [95% CI .6391, .7284], **H fusion .6390** [.5907, .6860], C .6228, B .5856, F .5567, E .4891, G .4606, D .4496. Target **≥.80 is not met by any method**.
- The Stage 9 real-game failure is **replicated**: D (frozen Stage 9 CNN) gets .5194 overall / .4496 held-out under the Stage 10 protocol (overall .5194 matches the Stage 9 report exactly once metrics are restricted to the 1,050 labeled frames). Reusing D is not a path forward.
- Natural-domain H improves on the frozen S9-CNN and all non-trivial baselines except simple frame-diff, and on held-out titles it is below A (.639 vs .685). Per-title H beats A on only 2 of 7 held-out test recordings (0 A.D. test recording, Tux Racer Path). No held-out genre has H as best method; 4/5 genres are ≤ .60 for H.
- Per-genre held-out AUROC: FPS .71–.80 (C best .7975), platformer_action .71 (A .726), platformer_puzzle .599 (A .714), racing .498–.588, RTS strategy .532–.541. Racing and RTS are near chance for every method.
- Threshold transfer is broken: thresholds tuned on synthetic val produce degenerate all-positive predictions on natural titles for C and E (threshold 0.0) and G recall collapses to .266. Only A (P .732, R .853, F1 .788) and H (P .714, R .698, F1 .706) are non-degenerate on held-out titles; neither meets P/R ≥ .85.

## 2. Synthetic success does not transfer (the core methodological warning)

- G and H achieve **perfect binary F1/AUROC 1.000** on held-out synthetic templates (252 clips), event-type accuracy .9444 / macro-F1 .9259; severe terminal misses/flips zero. Yet zero-shot on real games G gets AUROC .4736 overall / .4606 held-out, and its 54-window teacher-subset detection accuracy drops from 1.00 (synthetic) to .5625 (natural proxy, recall .50, n=16).
- Why: all synthetic splits share one renderer, HUD layout grammar, overlay semantics, fonts and noise model. Held-out templates vary style/palette/language but not the causal rendering process. Natural games have 3D scene motion, tiny/low-contrast HUDs, anti-aliasing, video compression, camera cuts, different aspect ratios and live text.
- The only synthetic event-type error — **`benign_change` never distinguished from `normal_play` (0/14)** — shows subtle UI changes are hard even in the simulator; both classes are non-important so binary scores hide this error.
- **Do not cite synthetic 1.00/0.94 numbers as general game understanding.** They only verify that the simulator/pipeline/labels are wired correctly.

## 3. Real corpus and label weaknesses

- `y_proxy` is the Stage-8 **OCR numeric-token-change** rule, **not human ground truth**. It counts routine score/timer/ammo ticks as positive, cannot distinguish victory from a score change, and contains no labels for HP-low/boss/comeback/severe states.
- Positive base rate is **65.4%** (687/1,050). Recording-level imbalance is extreme: Xonotic is 89/89 positive (AUROC undefined), OpenArena 88/89; Minetest 5/40; Gigalomania 27/89. AUROC and threshold metrics are unstable under these priors.
- The three extra videos (Bob's game, Piano Tiles, Junk Runner 64; 195 frames; 3 extra genres) are **unlabeled**, so natural metrics cover 11 titles / 7 genres, not 14 titles / 10 genres. Their licenses were verified (CC BY-SA 4.0, CC BY-SA 4.0, MIT) but they contribute no natural-proxy evidence.
- 160×90 @ 1 fps downsample loses HUD legibility and temporal resolution; real games were recorded by different authors at different conditions; videos are not a controlled benchmark.
- Natural held-out title count is only 5 (578 frames); confidence intervals span ~.09–.15 AUROC. Small-n warnings apply to all per-title/per-genre rows.
- `natural_metrics` test-title mask includes first frames of videos (prev=self), so test-title n=578 while per-recording tables exclude first frames (sum 571). First frames have proxy label 0 and are near-zero scores; impact is minor but the two tables differ by 7 frames.

## 4. OCR / HUD failures

- Tesseract was not installed (installer required administrator; `choco`/`winget` unavailable). Backend fell back to **`winocr` (Windows.Media.Ocr, English only)**. On 1,245 real frames, **only 56 (4.5%) had non-empty text and 9 (0.7%) had digits**; outputs were largely garbage (`"i•.ia"`, `"dynarnt"`). E's natural AUROC .4977 is therefore uninformative about OCR potential; it reflects a failed local OCR backend.
- **JP/ZH OCR recognition was not measured**; `winocr` returned empty strings on CJK synthetic templates. The simulator does contain JP/EN/ZH strings, and the rule vocabulary covers them, but no multilingual OCR engine was run.
- F (border/center HUD tracking) is confounded by full-screen motion: inverted performance on Minetest (.223) and weak in FPS/racing; no explicit HUD bounding-box detector or tracker was implemented or evaluated.
- Template matching, ByteTrack/SORT tracking, and lightweight YOLO were surveyed only; no entity/HUD box detection accuracy exists in Stage 10.

## 5. Temporal / importance failures

- HMM baseline **collapsed** (macro-F1 0.0; AUROC .32–.52); its 6-state Gaussian model on 14 PCA features did not capture the 10 event states, and validation-tuned thresholds predicted no positives. Reported as a failed baseline, not tuned away.
- TCN has high per-label AUROC (.939–1.000) but poor calibration: validation-tuned thresholds include .05 for several rare severe labels, producing **severe false-assertion rate .5552** (GRU .8992). TCN/GRU high-confidence coverage is 95–97% with covered binary error 6.98%/24.33%. Simple state machine (.7362 macro-F1) and 5 s window HGB (.7320) beat both (TCN .6506, GRU .5668) on F1 and are simpler.
- OOD uncertainty rejection is **weak**: only 2.19% (TCN) and 0.00% (GRU) of `unknown_pattern` sequences have max prob < .5; state machine/HMM/window classifiers have no rejection mechanism. The synthetic OOD set is small (8 sequences) and not a real-game unknown test.
- Window lengths: 60 s hides rare transitions (comeback F1 .082, repeated_failure .131) while helping `calm`/`win`; 0.5–2 s misses `improvement` (F1 0). No single window is best for all labels.
- Virtual 15/30/60 min integration: recall **.650–.653** (< .85 target; 35% of important events missed), precision .939–.954, duplicate rate 0.0%, unmatched detections .20–.267/min. The "non_important_false_trigger_per_min" key actually counts *all unmatched detections*, not verified non-important-UI triggers; and the stream is synthetic virtual time, not wall-clock real-time. The detector uses a hand-set `imp_p ≥ .35 & class ≥ .35` rule and 2 s cooldown validated on synthetic val sequences.
- Importance scenarios are **designed synthetic**, not human ratings; three of six context variants hit the 1.0 ceiling (Spearman ρ .9411 with ties). Fixed prior ρ 0 is by construction.
- Fatal-hit variant uses event `"attack"` with `hp_after=0`, so `failure` remains 0.0 (conservative; only death/defeat/hp_low/repeated_failure set failure=1). Downstream OCC desirability stays neutral until a death/defeat event is emitted — a known semantic gap.
- `seen_count`/`repeated_failures` state is an input assumption, not estimated from real gameplay in Stage 10.

## 6. Teacher / Phase 3 failures (not executed)

- No GPU session could be created: `colab new` for A100/L4/T4 returned `Allocation refused (precondition failed)` while concurrent session **`engawa-s11-lead`** held an L4 (not touched). Local environment lacks `transformers` and model weights; `stage10_gpu_core.py` attempted default teacher IDs and recorded `ModuleNotFoundError: No module named 'transformers'` for `Qwen/Qwen3-VL-4B-Instruct` and `Qwen/Qwen3-VL-2B-Instruct`; DINOv2 was disabled (`S10_DINO=0`).
- Therefore `TEACHER_COMPARISON.csv` has **no Stage 10 VLM/DINOv2 measurements**; only G/H subset results and clearly-labelled Stage 9 reference numbers. Teacher errors, teacher latencies, teacher VRAM, JSON-schema failure rate on real VLM outputs, and teacher-vs-student win rates are unknown for Stage 10.
- Distillation was **not attempted** — correct per "distill only where teacher beats lightweight/rules", since that precondition was not demonstrated in Stage 10.

## 7. On-device / quantization risks

- ONNX Runtime CPU proxy (WSL2 x86_64, 1 thread) p95 2.89–3.28 ms meets the ≤10 ms proxy target, but **no Motorola edge 40 / Android / emulator measurement** exists. TFLite/LiteRT/NNAPI/XNNPACK/pure-Java alternatives were not benchmarked; no APK/instrumentation was built.
- Quantization was evaluated only on 54 synthetic teacher-fixture windows at t=7/t=8. Static INT8 logits parity for the importance head is large (max abs 1.9535) though probabilities differ ≤0.00054 and all post-onset predictions agree; accuracy on natural games after quantization is unknown.
- Async cadence numbers are arithmetic simulations from measured desktop proxies, not scheduler/thermal behavior. `g_ms` fallback 12 ms in the first temporal run was corrected via `scripts/recompute_async.py` using measured ORT p95; old value is not used in reports.

## 8. Process / tooling bugs found and handled

| Issue | Handling |
|---|---|
| ONNX export failed: `adaptive_avg_pool2d((2,3))` on a 6×10 feature map is non-divisible | Replaced GameUI-Net grid pooling with ONNX-safe `avg_pool2d(kernel=(2,5), stride=(2,5))` (3×2 grid × 96 = same 768-d head input); retrained 5 epochs and exported FP32/FP16/INT8 successfully |
| First natural-proxy metrics didn't match Stage 9 (A .644, D .601, C .602) because unlabeled `-1` frames were included | Masked metrics to labeled frames (y≥0); A .7074, C .6674, D .5194 now match Stage 9 exactly |
| H natural fusion originally used synthetic-calibrated LR on real frames (leakage/mismatch risk) | Refit natural-domain LR on train-title labeled frames only; added held-out-title metrics; documented as a separate domain head |
| State-machine baseline initially read normalized features instead of raw probabilities | Fixed to use raw `vaX` / `knX+unX`; rerun in recorded temporal results |
| ORT parity loop fed batch 16 to a fixed batch-1 ONNX | Patched to single-sample inference; rerun recorded |
| `winocr` exported fixture shape mismatch in quant eval (`.mean(1)` vs `.mean(-1)`) | Fixed; rerun recorded in `results/ort_quant_eval.json` |
| Windows PowerShell `$env:S10_TEACHERS=""` removed the variable, so default Qwen ids were attempted; local env lacked transformers | Failure captured in `core_results.json` and `TEACHER_COMPARISON.csv`; no fake teacher numbers |

## 9. What would most change the conclusions

1. Human event timestamps/labels on the 5 held-out titles (low HP, heal, boss, death, victory, defeat, comeback, repeated failure, benign UI change) — especially for severe-state error rates.
2. A multi-script OCR run (Tesseract jpn/chi_sim/eng, PaddleOCR or RapidOCR) at native resolution on HUD crops plus per-title calibration.
3. Real-domain training/adaptation with stronger augmentation and label noise handling, evaluated leave-one-title-out; or a validated VLM teacher (Qwen3-VL-4B/8B) whose output beats A/C/H before any distillation.
4. Temporal abstention/calibration (entropy/energy thresholds, label-wise calibration, explicit unknown class) and real-time Android benchmarking.
5. More labeled titles/genres (the 3 extra genres remain unlabeled) and more held-out titles for tighter CIs.

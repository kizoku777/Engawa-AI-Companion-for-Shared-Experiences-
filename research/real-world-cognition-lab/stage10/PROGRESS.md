# Stage 10 — Progress Log

- Branch: `research/stage10-game-understanding` (worktree `C:\Users\junca\AppData\Local\Temp\opencode\stage10-game-understanding`, base `a30a2b8`).
- Date: 2026-12-20. Compute: local CPU only (0 CU); concurrent `engawa-s11-lead` L4 session not touched.

## Timeline (local time, 2026-12-20)

| Time | Event |
|---|---|
| ~13:10–13:20 | Recon: Stage 9/8 reports, Stage 9 weights/teacher numbers, product ScreenChangeAnalyzer/Phase14 interfaces, prior branches (Stage 4–9, personality labs, Astra, audit); created branch/worktree. |
| ~13:15–13:17 | `colab new -s engawa-s10-lead --gpu A100/L4/T4` all refused `Allocation refused (precondition failed)`; `engawa-s11-lead` (L4) active. Decided CPU fallback. Balance 90.09 CU. |
| ~13:18–13:24 | Local env: torch 2.16.0+cpu, onnx, opencv-headless, winocr (English only; pytesseract no Tesseract binary). WSL2 venv `/tmp/ortenv` later with onnxruntime 1.32.0 + numpy + onnx. |
| ~13:20–13:27 | Real corpus assembled: 13 reused videos + 3 downloaded Commons videos → 16 videos / 14 titles / 1,245 frames (`inputs/games_s10_frames.npz`). Extra videos licenses verified via Commons API. Simulator/core/importance/adapter scripts written; 6 unit tests pass. |
| ~13:27–13:34 | First CPU core run (3 epochs, no teachers): completed 354.5 s except ONNX export failed (`adaptive_avg_pool2d(2,3)` non-divisible). |
| ~13:34–13:41 | Patched ONNX-safe pooling, labeled-frame masking, title split, natural-domain fusion; `S10_TRAIN_EPOCHS=5` core run completed **442.3 s** (5 epochs, loss 1.5908→0.3639; GameUI-Net 484,366 params). Recorded metrics (G/H synthetic 1.0; natural held-out A .6846 > H .6390 > C .6228 > B .5856 > F .5567 > E .4891 > G .4606 > D .4496). |
| ~13:41–13:42 | `export_ort_bench.py` (ONNX fp32 1,937,588 B; fp16 972,113 B; torch CPU p95 6.429 ms) and WSL `ort_wsl_bench.py` (fp32 3.284 / fp16 3.245 / dyn INT8 3.221 / static INT8 2.891 ms p95) + `ort_quant_eval.py` (54-window fixture: post-onset metrics identical across variants). |
| ~13:42–13:46 | Temporal pipeline completed **234.6 s**: windows macro-F1 .590/.671/**.732**/.610/.556; TCN .6506, GRU .5668, state machine **.7362**, HMM 0.0; OOD uncertain 2.19%/0.00%; long-run 15/30/60 virtual min P .941/.954/.939, R .653/.653/.650, dup 0%, false/min .267/.200/.267. |
| ~13:46–13:47 | `recompute_async.py` using measured ORT p95 (static INT8): compute 1,611→907 ms/60 s virtual; importance context Spearman .941. |
| ~13:47–13:48 | `natural_breakdown.py` (per-genre pooled AUROC + CIs + confusion matrices) and `ablation_fusion.py` (H subsets saturated on synthetic; no_G rules F1 .9165/AUROC .6989). |
| ~13:49 | Final GPU check: only `engawa-s11-lead` active, balance 88.82 CU, own sessions none. |
| ~13:49–13:55 | Report tables/state/manifest/SHA generated; 11/11 tests pass; docs finalized; commit and push to `origin/research/stage10-game-understanding`. |

## Phase status

| Phase | Status | Notes |
|---|---|---|
| 0 OSS survey + reuse A/B/C | Done | `OSS_TECHNOLOGY_SURVEY.md`, `GAME_UNDERSTANDING_REPORT.md` §7 |
| 1 Corpus | Partial → done with proxy caveat | 16 videos/14 titles/10 genres (7 labeled genres/11 titles); synthetic 64 templates/18 events; no human real labels |
| 2 Methods A–H | Done | Natural held-out AUROC .6846 (A) / .6390 (H) / .6228 (C) / .5856 (B) / .5567 (F) / .4891 (E) / .4606 (G) / .4496 (D) |
| 3 Teachers | **Blocked** | GPU allocation refused; transformers absent; fixture saved; no distillation |
| 4 Temporal | Done (synthetic) | state machine .7362 > window-5s .7320 > TCN .6506 > GRU .5668 > HMM 0.0; poor OOD rejection |
| 5 Importance/Phase14 | Done | 9 signals; 22-float gate adapter; unknown/NONE; synthetic context ranking |
| 6 Android candidate | Partial | ONNX CPU proxy + INT8; no device/TFLite/Java benchmark |
| 7 Evaluation/targets | Done with unmet targets | AUROC ≥.80 and natural P/R ≥.85 not met; virtual dup/false targets met only on synthetic virtual streams; 15/30/60 virtual done, real-time/device not |
| Deliverables/commit | Done after final table/SHA/test | see `FINAL_REPORT.md` §7 |

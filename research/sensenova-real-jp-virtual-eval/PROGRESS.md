# Progress Log — Student S-Hybrid Realistic Japanese Virtual-Space Evaluation

- **Branch:** `research/sensenova-real-jp-virtual-eval`
- **Base Commit:** `3471edf1578bc203fe7c7b27f66cbdd9d1bb19a7` (`research/sensenova-decision-distillation`)
- **Isolated Worktree:** `C:\Users\junca\.gemini\antigravity\scratch\engawa-sensenova-jp-eval`
- **Date:** 2026-12-26 JST
- **Resources Used:** Local 12-core CPU (`torch 2.16.0+cpu`) + Local Headless Microsoft Edge (CDP). **Paid API calls: 0 (\$0)**, **Colab CU used: 0.00 CU**, **Product code (`engawa/**`) & `main` modified: 0**.

## Execution Steps Completed
1. Created isolated worktree on `research/sensenova-real-jp-virtual-eval` from `3471edf1578bc203fe7c7b27f66cbdd9d1bb19a7`.
2. Extracted 15 real Japanese Wikipedia CC BY-SA 4.0 screenshots (`s0064_web_ja.jpg`–`s0078_web_ja.jpg`) + `ATTRIBUTION.md` from `origin/research/social-web-understanding-stage2` into local scratch (outside Git) as an unseen real-world OOD evaluation set.
3. Built realistic Japanese HTML/CSS virtual dataset (`600` frames, 10 categories × 20 sources × 3 frames, 0 source leaks) rendered via Headless Microsoft Edge CDP in 60.2s; visually inspected `data/jp_virtual_contact_sheet.jpg`; verified `tests/test_jp_virtual_dataset.py` (5/5 PASS).
4. Executed fair 5-way training & evaluation (`scripts/eval_jp_virtual.py`, 18 epochs, identical labels/splits, no asymmetric `--filter-pan` trick):
   - Exp 0 (EN→JP Zero-Shot): F1 collapsed 0.9677→0.5577, scene 1.000→0.7067, IoU 0.9523→0.2558, Real Wiki JA pos recall 0.0% / scene_web 0.0%.
   - Exp 1 (Pure-Java `VisionEscalationFilter`, 0 MB): JP virtual F1 0.6000, Real Wiki JA pos recall **100.0%**, static abstain **100.0%**, scroll abstain 40.0%.
   - Exp 2 (`NumericOnly` 13-feature HGB/MLP, <0.2 MB, 0.25ms): matched S-Hybrid in-domain (`F1 0.9865–0.9868 / scene 0.9933–1.000`) and HGB beat S-Hybrid on Real Wiki JA (`pos_rec 33.3% / scene_web 100.0%`).
   - Exp 3 (`S-Img`, 266,196 params, 9.76ms): JP virtual `F1 0.9865 / scene 1.000 / IoU 0.8116`; Real Wiki JA **`scene_web_acc 100.0%`** but `pos_rec 6.7%`.
   - Exp 4 (`S-Hybrid`, 273,358 params, 10.12ms): JP virtual `F1 0.9865 / scene 1.000 / IoU 0.8278`; Real Wiki JA **`pos_rec 0.0%` / `scene_web_acc 13.3%`** (numeric feature shift degraded both heads).
5. Authored `REAL_JP_VIRTUAL_EVAL_REPORT.md` and validated lightweight Git footprint before commit & push.
6. Re-ran `tests/test_jp_virtual_dataset.py` (5/5 OK), committed on `research/sensenova-real-jp-virtual-eval`, and pushed to `origin` with Local HEAD == Remote HEAD verified.

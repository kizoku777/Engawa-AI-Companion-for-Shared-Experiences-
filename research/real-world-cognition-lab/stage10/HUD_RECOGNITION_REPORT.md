# Stage 10 — HUD / UI Recognition Report (Phases 2–3 HUD scope)

- Branch: `research/stage10-game-understanding`. Local CPU run, 0 CU (`CU_USAGE.md`).
- Sources: `scripts/s10_common.py` (`screen_change_analyze`, `ocr_rule_features`, `extract_frame_features`), `scripts/stage10_gpu_core.py`, `results/core_results.json`, `results/real_ocr_text.json`, `results/natural_genre_breakdown.json`.

## 1. HUD-related methods

### 1.1 Existing ScreenChangeAnalyzer (B) — ported, unit-tested, no product changes

- `s10_common.screen_change_analyze(prev_luma, cur_luma)` reproduces the logic of `engawa/app/src/main/java/dev/muse/plus/ScreenChangeAnalyzer.java` in numpy: global mean absolute error, changed fraction, edge-density delta, 3×3 grid HUD/subtitle classification, `Kind ∈ {STATIC, HUD, SUBTITLE, SCENE_CUT}` and importance/confidence scores.
- Unit tests (`tests/test_stage10_core.py::test_screen_change_analyzer_port_matches_contract`) verify `SUBTITLE` (not important), `HUD` (important), `SCENE_CUT` (important), `STATIC` (not important).
- Natural-proxy score = weighted `sc_conf` (HUD-important boosted, non-important damped). AUROC **.5992** overall [.5611, .6338], **.5856** on 5 held-out titles [.5273, .6317].

### 1.2 HUD region tracking heuristic (F) — region-relative, no fixed per-game coordinates

- Computes luma changes in top/bottom/left/right border regions vs center, HUD edge delta and HUD global MAE. No coordinates hard-coded to any game title; regions are relative to the 160×90 frame.
- Score = `4.0 * (border - center) + 1.5 * edge_delta`. Synthetic AUROC .7526, F1 .9031 (threshold .0046); natural AUROC **.5771** [.5411, .6090], held-out **.5567** [.5076, .6051].
- Per-recording natural AUROC is highly variable: .223 (Minetest) to .886 (OpenArena) — border-difference is not a stable HUD detector when the whole 3D scene moves (FPS/racing) or when HUD is sparse.

### 1.3 OCR + rules (E)

- Rule features (`ocr_rule_features`) cover numeric tokens, cues in EN/JA/ZH: e.g. victory/win/勝利/胜利/获胜, defeat/game over/敗北/失败, warning/警告/注意, boss/ボス/首领, hp/low/HP/残り/危险, heal/回復/恢复, revive/復活, reward/報酬/奖励, mission/quest/ミッション/任务, loading/読み込み/加载, menu/メニュー/菜单. Used on 2 frames per synthetic clip (t=6 pre, t=12 post) due to OCR cost.
- On synthetic clips E reaches recall 1.000 but precision only .7778, F1 .8750, AUROC .5405 (threshold 0.0; any numeric delta or cue fires). It is a high-recall rule trigger, not a precise discriminator.
- **Natural OCR was effectively unavailable in this run.** `pytesseract` had no Tesseract binary and no administrator installation was possible; backend fell back to `winocr` (Windows.Media.Ocr English pack only). On the 1,245 real frames (`results/real_ocr_text.json`): only **56 / 1,245 frames (4.5%)** produced non-empty text; only **9 frames (0.7%)** contained digits; total 387 characters; sample strings are garbage (`"i•.ia"`, `"dynarnt"`). On CJK synthetic frames `winocr` returned empty strings. Consequently E's natural scores are near-constant (AUROC **.4977** [.4897, .5073], held-out **.4891**), and **JP/ZH OCR recognition is UNVERIFIED**.
- The natural-proxy labels `y_proxy` are inherited from Stage 8's OCR pipeline on the 13 reused videos, **not** computed from these Stage 10 winocr outputs. Extra 3 videos stayed unlabeled because labeling was gated to Tesseract.

### 1.4 GameUI-Net (G)

- Input 7×90×160 (current RGB + previous RGB + abs-diff), 5 conv blocks (stride 2 ×4 then stride 1), ONNX-exportable pooling (`avg_pool2d(2×5)` replacing non-divisible `adaptive_avg_pool2d(2×3)`; `adaptive_max/avg_pool2d(1)` global pooling). 484,366 params; `Linear(96*6+96+96 → 96)` head; event classifier (18), important-event head, 3 auxiliary heads (boss / terminal / low_hp).
- Trained **only on synthetic clips** (432 train clips, 5 epochs CPU, 52 s/epoch, final loss 0.3639). No real-game frames were used for G training.
- Synthetic held-out templates: important-event P/R/F1 = 1.00, AUROC 1.00; event-type accuracy .9444, macro-F1 .9259 (only error: `benign_change → normal_play`, 0/14).
- Real zero-shot: natural proxy AUROC **.4736** [.4347, .5109], held-out titles **.4606** [.4193, .5093]. G's important-event probability is **anti-correlated / uninformative** for the OCR-number-change proxy on real games; it does not fix Stage 9's real-game failure, and synthetic success is not transferable evidence.

### 1.5 Fusion H

- Clip-level LR (11 features: G imp prob, G max class prob, G class entropy, frame_diff, sc_conf, sc_hud, hud_border_minus_center, hud_edge_delta, hud_global_mae, ocr_cue_count×0.1, ocr_n_numbers×0.05). Synthetic calibration fit → synthetic test P/R/F1/AUROC 1.00.
- **Natural-domain H** refits the 11-feature LR on the 6 train-title labeled frames only, then evaluates on held-out titles: AUROC **.6892** overall [.6533, .7208], **.6390** held-out [.5907, .6860]. It improves on D (.5194/.4496), G (.4736/.4606), E (.4977/.4891), F (.5771/.5567) and B (.5992/.5856), is comparable to C (.6674/.6228) but **does not beat simple frame-diff A** (.7074/.6846).
- Ablation of feature subsets (synthetic calibration protocol) is in `ABLATION_RESULTS.csv` / `results/fusion_ablation.json`.

## 2. Template matching, lightweight detectors, tracking

- **Template matching (OpenCV `matchTemplate`)** was surveyed (Apache-2.0) but not adopted as a cross-game detector: fixed icon/button templates are brittle to resolution, theme, language and HUD scale, and per-game templates would become game-specific coordinates in disguise. No template files are shipped.
- **Lightweight YOLO / ByteTrack / SORT**: surveyed; no detector/tracker was trained or executed in Stage 10 because the scope was game-agnostic HUD/event change with tiny Android budget. Ultralytics YOLO (AGPL-3.0) and SORT (GPL-3.0) are excluded for product bundling; ByteTrack (MIT) and YOLOX (Apache-2.0) remain future options if entity boxes are required (`OSS_TECHNOLOGY_SURVEY.md`).
- **Teacher (Phase 3)**: Qwen3-VL-4B/2B/8B and DINOv2-small were **not executed** (no GPU session; `CU_USAGE.md`). The 54-synthetic + natural teacher fixture is saved (`fixtures/stage10_teacher_subset_frames.npz`), and `TEACHER_COMPARISON.csv` records explicit `NOT_EXECUTED_GPU_BLOCKED` rows alongside Stage 9 reference numbers (clearly separated). No distillation was performed because the precondition "teacher beats lightweight/rules" was not demonstrated in Stage 10.

## 3. HUD recognition findings

1. **HUD localization in real games remains unsolved at the target level.** Relative border/center heuristics and the product ScreenChangeAnalyzer transfer only weakly (held-out AUROC .56–.59); scene motion dominates. The natural-domain LR (H) is the best non-trivial transfer among learned/heuristic HUD methods but still loses to raw frame difference.
2. **OCR is the weakest link locally.** English Windows OCR at 160×90 reads almost nothing (4.5% non-empty); JP/ZH untested. A real solution needs an on-device multi-script OCR (existing product ML Kit path or a single Apache-2.0 engine such as RapidOCR/PaddleOCR/Tesseract with JP/ZH data) and higher-resolution HUD crops.
3. **Synthetic HUD recognition is saturated and should not be cited as real performance.** Perfect binary scores on held-out templates reflect a shared renderer; the only event-type error (`benign_change` vs `normal_play`) reveals that subtle benign UI changes are harder than flashy important events but both are non-important.
4. **No fixed game-specific coordinates** were used. Region proposals are relative; all real-game evaluation is per-title and title-held-out. Template matching/tracking remain surveyed but unused.

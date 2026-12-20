# Stage 10.5 — Reproduce

All paths relative to `research/real-world-cognition-lab/stage10_5/` unless noted. Recorded run: local CPU only, **0 CU**, no paid API. `../stage10/` is the sibling Stage 10 directory (present on this branch at base `49ce508`).

## 1. Environment

- Windows 11, Python 3.15.2: `torch 2.16.0+cpu`, `scikit-learn`, `numpy`, `scipy`, `opencv-python-headless`, `Pillow`, `imageio-ffmpeg`, `winocr` (Windows OCR English), `pytesseract` (no Tesseract binary).
- WSL2 Ubuntu Python 3.14.4 native venv `/home/sou/s105env`: `onnxruntime 1.32.0`, `numpy`, `onnx`, `rapidocr_onnxruntime`, `opencv-python-headless`, `pillow` (used offline for RapidOCR timelines in `inputs/rapid_ocr/`). No GPU/CUDA used.
- Raw videos (not committed):
  - 13 reused Stage 8/9 videos: `%TEMP%\opencode\stage9\games\s8_work\games\<key>.webm`
  - 3 extra Stage 10 videos: `%TEMP%\opencode\stage10-data\games-extra\<key>.webm`
  - All 16 SHA256-verified against `../stage10/inputs/games_s10_meta.json` (environment variables `S10_RAW_REUSED`, `S10_RAW_EXTRA` can override directories; `S10_5_TMP` overrides temp work dir default `%TEMP%\opencode\stage10_5-data`).

## 2. Recorded commands (order)

```powershell
# from research/real-world-cognition-lab/stage10_5
# 0) Phase 1 resolution/FPS ablation + WinOCR HUD-ROI sweep (16 videos, 1,037 proxy windows)
python -X utf8 scripts\phase1_resolution_fps.py *> "$env:TEMP\opencode\stage10_5-data\phase1.log"
# outputs: RESOLUTION_FPS_ABLATION.csv, results/phase1_resolution_fps.json,
#          temp checkpoints: phase1_feat/<key>.json, phase1_ocr_ckpt/<key>.json, phase1_ocr_texts.json
# recorded elapsed ~358 s on final run (features checkpointed; feature workers ~7 min first run)

# 1) Offline RapidOCR timelines for 1 fps frames (WSL, native venv with rapidocr_onnxruntime)
#    frames extracted first: python scripts\extract_1fps.py --keys openarena,redeclipse,anarch,xonotic
#    WSL: /home/sou/s105env/bin/python scripts/rapid_ocr_timeline.py <frames_dir> inputs/rapid_ocr/<key>.json
#         /home/sou/s105env/bin/python scripts/rapid_ocr_redeclipse_health.py <frames_dir> inputs/rapid_ocr/redeclipse_health.json
# (outputs committed under inputs/rapid_ocr/; recorded ~180/250/387/152/181 s under CPU contention)

# 2) Phase 2 semantic dataset + evidence thumbnails
python -X utf8 scripts\build_semantic_dataset.py        # inputs/semantic_events.json, results/semantic_dataset_stats.json
python -X utf8 scripts\make_evidence_thumbs.py          # fixtures/semantic_evidence.npz (146 JPEGs, ~90 s)

# 3) Low-res 2 fps sequences + semantic-window evaluation + probes
python -X utf8 scripts\extract_lowres_seq.py --keys xonotic,openarena,redeclipse,anarch,supertux,bobs_game_puzzle,tuxracer_path,hedgewars,junk_runner_64 --max-dur "supertux:470,bobs_game_puzzle:170,tuxracer_path:65,hedgewars:100,junk_runner_64:335"
python -X utf8 scripts\eval_semantic.py                 # results/semantic_eval.json, results/semantic_features.npz
python -X utf8 scripts\probe_roi_and_gate.py            # results/roi_selector.json, results/consult_gate_probe.json

# 4) Teacher window fixture + scoring/table build (no GPU run recorded)
python -X utf8 scripts\build_teacher_windows.py --semantic-events-limit 120 --neg-per-split 25  # fixtures/teacher_windows.npz (~30 MB, 258 windows)
python -X utf8 scripts\score_teacher.py                 # TEACHER_COMPARISON.csv (NOT_EXECUTED rows when no predictions)
python -X utf8 scripts\build_stage10_5_tables.py        # MODEL_COMPARISON.csv

# 5) Tests
python -B -X utf8 -m unittest discover -s tests -p "test_stage10_5.py" -v   # 4 tests OK
```

Note: `build_teacher_windows.py` uses 960 px 1 fps JPEG frames for the four FPS titles (openarena, xonotic, redeclipse, anarch) and upscaled 160×90 2 fps sequence frames for other titles; for a high-fidelity GPU teacher rerun, extract native-resolution frames for all titles first.

## 3. Optional GPU teacher rerun (NOT executed in this run)

When a Colab GPU is obtainable (A100 preferred; stop own session after):

```powershell
colab --auth adc new -s engawa-s10.5-lead --gpu A100   # refused on 2026-12-20: concurrent engawa-s11-lead
# inside session (e.g. /content/stage10_5):
pip install -q -U transformers accelerate
# upload fixtures/teacher_windows.npz and scripts/teacher_vlm_run.py (+ scripts/s10_5_common.py)
python -X utf8 scripts/teacher_vlm_run.py --models "Qwen/Qwen3-VL-2B-Instruct,Qwen/Qwen3-VL-4B-Instruct,Qwen/Qwen3-VL-8B-Instruct" --windows fixtures/teacher_windows.npz
# download results/teacher_predictions_*.json and results/teacher_run_*.json, then locally:
python -X utf8 scripts/score_teacher.py
python -X utf8 scripts/build_stage10_5_tables.py
# stop own session: colab stop -s engawa-s10.5-lead
```

`teacher_vlm_run.py` prompt includes a 2×2 composite of 4 frames (oldest→NOW), genre, OCR aids and HUD-change context; it **never passes labels or future frames**. Outputs are pseudo-labels, never human ground truth. `score_teacher.py` computes detection precision/recall/specificity, event-type accuracy (semantic-equivalent mapping), abstain/unknown rates, unfounded win/loss claim rate, terminal win/loss accuracy, latency and VRAM summaries.

## 4. Determinism / seeds

- Phase 1: deterministic ffmpeg decode/scale; 1,037 one-second proxy windows from 13 labeled videos; WinOCR outputs may vary slightly by OS language pack.
- Semantic dataset: deterministic build from `inputs/semantic_events.json` curated lists + `inputs/rapid_ocr/` OCR timelines; evidence thumbnails deterministic ffmpeg frame extraction.
- Teacher windows: shuffle seed 20251221 for semantic event/negative subsampling (120 events, 25 negatives/split requested → 68 available); synthetic clips `generate_clips("test_unknown", 3)` deterministic Stage 10 seeds.
- `eval_semantic.py`: train-title thresholds; LR seed default; deterministic given cached features; bootstrap CIs seed 1101 (s10_common).
- `probe_roi_and_gate.py`: HGB `random_state=77`.

## 5. Known gaps

- No GPU teacher predictions; `TEACHER_COMPARISON.csv` has explicit `NOT_EXECUTED_GPU_BLOCKED` rows.
- No human semantic GT; 146 analyst/OCR-assisted events (below 200–500 goal); no game-state telemetry; non-FPS teacher frames low-res; WinOCR English only.
- No Android/device/TFLite measurement.
- `SHA256SUMS.txt` covers committed files; verify with `sha256sum -c SHA256SUMS.txt` in WSL.

# Stage 10.6 — Reproduce

- Branch: `research/stage10.6-semantic-game-distillation`, base `cef05dd1ad78044e6cbfd86e3f44c5fe0549f2c1` (Stage 10.5).
- Working directory for all commands: `research/real-world-cognition-lab/stage10_6/` inside the Stage 10.6 worktree.
- **Paid external API calls: 0.** GPU work uses a Colab L4 session via `colab --auth adc` (Google Colab CLI, not a paid API); budget cap 30 CU, keep ≥30 CU reserve (see `CU_USAGE.md`).
- Read-only sibling inputs: `../stage10_5/` and `../stage10/` (do not modify). Raw videos are expected in the same location used by Stage 10.5 (`../stage10_5` scripts resolve them through `s10_common.py`); if raw videos are absent, skip regeneration of frames/OCR and use the committed `inputs/semantic_events_v2.json` and `fixtures/teacher_windows_v2.npz`.

## 0. Environment used

- Windows host: Python 3.15.2, `torch 2.16.0+cpu`, `transformers 5.27.1`, `accelerate`, `safetensors`, `scikit-learn`, `opencv-python`, `Pillow`, `imageio-ffmpeg`, `winocr` (Windows OCR English pack only), `pytesseract` (no Tesseract binary). CPU only for local steps.
- WSL (`/home/sou/s105env` venv): `onnxruntime 1.32.0`, `rapidocr_onnxruntime` (PP-OCRv3 Chinese+English models; **no Japanese model**), OpenCV, Pillow; `colab` CLI in `~/.local/bin` (`google-colab-cli`).
- Colab L4 session (when available): Python 3.13, `torch 2.14.1+cu130`, `transformers 5.24.1`, `accelerate 1.16.0`, NVIDIA L4 23.66 GB.
- Local HF cache (not committed): `facebook/dinov2-small`, `google/siglip2-base-patch16-224`.

## 1. Dataset v2 and teacher fixture (CPU)

```powershell
python -X utf8 scripts\build_dataset_v2.py          # -> inputs/semantic_events_v2.json, results/dataset_v2_stats.json
python -X utf8 scripts\build_teacher_windows_v2.py  # -> fixtures/teacher_windows_v2.npz, results/teacher_windows_v2_stats.json
python -X utf8 scripts\build_teacher_subsets.py     # -> fixtures/teacher_subsets_v2.json (mode42 / model30)
```

- `build_dataset_v2.py` re-splits Stage 10.5 semantic events by game title, adds the Red Eclipse t=64 low-time warning, and adds 718 automatic OCR-proxy events from Stage 10 proxy labels + Phase 1 WinOCR timelines (3 extra videos). Labels are analyst/OCR-proxy, **not human GT**.
- `build_teacher_windows_v2.py` builds 294 windows (4 JPEG frames + 1 high-res NOW frame each; ≤6 s spacing); prompts/labels never include future frames or ground truth.

## 2. Same-window baselines, students, feature teachers (CPU, 0 CU)

```powershell
python -X utf8 scripts\eval_v2_windows.py           # -> results/v2_window_rows.json, results/v2_window_eval.json (~1-2 min CPU)
python -X utf8 scripts\feature_teacher_eval.py --models facebook/dinov2-small,google/siglip2-base-patch16-224
                                                     # -> results/feature_teacher_eval.json (~11 min CPU total; cached HF weights)
python -X utf8 scripts\train_small_arch_students.py # -> results/student_arch_extra.json (tiny CNN/TCN/GRU on 64x36 frames, ~1-2 min CPU)
python -X utf8 scripts\subset_baseline_eval.py      # -> results/baseline_subset_metrics.json (baselines restricted to mode42/model30 subsets)
```

- `eval_v2_windows.py` computes A/B/F features, Stage 8/9 frozen CNN outputs (C/D), Stage 10 GameUI-Net (G), and OCR cues for all 294 windows; fits train-split candidates (decision tree, HGB, MLP, logistic), selects thresholds on val, reports final_test only.
- `feature_teacher_eval.py` downloads Apache-2.0 HF weights to the local cache (not committed) and evaluates cosine-distance change scores (`dist_last`, `dist_max`, `dist_41`, `dispersion`) for DINOv2-small and SigLIP2-base.

## 3. Multilingual OCR synthetic benchmark (CPU)

```powershell
python -X utf8 scripts\ocr_multilingual_eval.py     # generates 180 synthetic frames (72 en / 45 ja / 63 zh), runs WinOCR
# WSL:
wsl.exe -e bash -lc "source /home/sou/s105env/bin/activate && python /mnt/c/Users/junca/AppData/Local/Temp/opencode/stage10.6-semantic-game-distillation/research/real-world-cognition-lab/stage10_6/scripts/rapid_ocr_multilingual_batch.py"
                                                     # -> results/ocr_multilingual_winocr.json, results/ocr_multilingual.json
```

- WinOCR is English-only (0% GT contains on JA/ZH); RapidOCR default model is Chinese+English (JA 17.8% shared-kanji only, no JA model). Synthetic only; real-game JP/ZH unverified.

## 4. Five-layer cascade, mock cloud consultation, virtual long-run (CPU)

```powershell
python -X utf8 scripts\cascade_eval.py              # -> results/cascade_eval.json
python -X utf8 scripts\phase7_longrun.py            # -> results/longrun_cascade_results.json (~150 s CPU; virtual synthetic 15/30/60/120 min)
```

- No real API calls: Layer 5 proposals are mock rules; token numbers are estimates (1,450 tokens/proposal). Long-run is **virtual synthetic time**, not real-time Android.

## 5. GPU VLM teacher execution (Colab L4; if allocation available)

1. Create session (A100 preferred, then L4/T4; check balance and concurrent sessions; never stop others' sessions):
   ```bash
   colab --auth adc sessions; colab --auth adc usage
   colab --auth adc new -s engawa-s10.6-lead --gpu A100   # fallback L4 / T4
   ```
2. Upload fixture/scripts/subsets (WSL example):
   ```bash
   export PATH="$HOME/.local/bin:$PATH"
   for d in scripts fixtures results ckpt out; do mkdir -p /tmp/s106_$d; done
   # remote dirs created with a small python exec script (/content/s106/{scripts,fixtures,results,ckpt,out})
   colab --auth adc upload /tmp/s106_tw2.npz /content/s106/fixtures/teacher_windows_v2.npz -s engawa-s10.6-lead
   colab --auth adc upload /tmp/s106_teacher.py /content/s106/scripts/teacher_vlm_run_v2.py -s engawa-s10.6-lead
   colab --auth adc upload /tmp/s106_common.py /content/s106/scripts/s10_6_common.py -s engawa-s10.6-lead
   colab --auth adc upload /tmp/s106_subsets.json /content/s106/fixtures/teacher_subsets_v2.json -s engawa-s10.6-lead
   ```
3. Run modes/models (the runner checkpoints each record to `/content/s106/ckpt/<tag>_<mode>.jsonl`; resume skips completed `window_id`s). **Actual Stage 10.6 runs executed (~16:04–17:10 session time):**
   - **Qwen3-VL-2B-Instruct modes `C,A,B,D,E,F,G` on `mode42` (42 windows; 294 generations, 51 min):** `python /content/s106/scripts/teacher_vlm_run_v2.py --models Qwen/Qwen3-VL-2B-Instruct --modes C,A,B,D,E,F,G --ids-file /content/s106/fixtures/teacher_subsets_v2.json --ids-name mode42 --max-new-tokens 420 --ckpt-dir /content/s106/ckpt --windows /content/s106/fixtures/teacher_windows_v2.npz` (mode C included the 4-window pilot at 520 tokens).
   - **Qwen3-VL-4B-Instruct, Qwen3-VL-8B-Instruct, OpenGVLab/InternVL3-2B mode `C` on nested `model30` (30 windows each; `max_new_tokens=480`; per-model `--max-seconds` caps 1000 / 1800 / 420):** run via a small wrapper executing the same runner per model: `python /content/s106/scripts/teacher_vlm_run_v2.py --models <id> --modes C --ids-file /content/s106/fixtures/teacher_subsets_v2.json --ids-name model30 --max-new-tokens 480 --max-seconds <cap> --ckpt-dir /content/s106/ckpt --windows /content/s106/fixtures/teacher_windows_v2.npz`. 4B and 8B completed 30/30; InternVL3-2B failed at load (`ValueError: Unrecognized configuration class InternVLChatConfig` for `AutoModelForImageTextToText`), recorded in `results/teacher_v2_InternVL3_2B_error.json`. A dedicated retry with `AutoModel(..., trust_remote_code=True)` (`scripts/internvl_pilot_attempt.py`) also failed on transformers 5.24.1 (`AttributeError: 'InternVLChatModel' object has no attribute 'all_tied_weights_keys'`).
4. Download consolidated JSONs and score:
   ```bash
   colab --auth adc download -s engawa-s10.6-lead /content/s106/results/teacher_v2_<tag>_<mode>.json /tmp/t.json
   cp /tmp/t.json results/teacher_v2_<tag>_<mode>.json
   python -X utf8 scripts\score_teacher_v2.py            # -> results/teacher_v2_scored.json
   python -X utf8 scripts\analyze_teacher_outputs.py     # -> results/teacher_v2_analysis.json
   python -X utf8 scripts\summarize_teacher_runs.py      # markdown summary tables
   ```
5. **Stop own session after downloading results:** `colab --auth adc stop -s engawa-s10.6-lead`; verify `colab --auth adc sessions` empty and record final `usage` balance in `CU_USAGE.md`.
6. If GPU allocation is refused: **do not mark teacher comparison complete**; keep `results/teacher_v2_scored.json` as `PENDING_GPU_ALLOCATION`, stop, report.

## 6. Tables, manifest, SHA256, tests

```powershell
python -X utf8 scripts\build_stage10_6_tables.py    # TEACHER_COMPARISON.csv, MODEL_COMPARISON.csv, ABLATION_RESULTS.csv
python -X utf8 scripts\build_manifest.py            # DATASET_MANIFEST.json
python -X utf8 scripts\build_sha256sums.py          # SHA256SUMS.txt (run last after all docs)
python -X utf8 -m unittest discover -s tests -p "test_stage10_6.py" -v
```

## 7. Notes on failures/blocked states

- If a teacher model fails to load/OOMs or produces invalid JSON, the runner records `teacher_v2_<tag>_error.json` or per-record `valid: false`; `score_teacher_v2.py` counts `json_valid_rate` and excludes invalid predictions from positive calls. Report these failures; do not drop them silently.
- GPU allocation refusal during most of the session and the later L4 acquisition are documented in `CU_USAGE.md`. `engawa-s11-lead` was never touched or stopped.

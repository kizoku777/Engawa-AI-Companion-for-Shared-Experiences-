# 再現手順（Stage 13）

## 0. 前提・環境

- Python 3.15（numpy, scipy, scikit-learn, torch 2.16.0+cpu, transformers 5.27.1, PIL, cv2, imageio-ffmpeg）
- 既存データ（一時キャッシュ、コミット対象外）:
  - 生ゲーム動画: `%TEMP%/opencode/stage9/games/s8_work/games/*.webm`、`%TEMP%/opencode/stage10-data/games-extra/*.webm`
  - 低解像度シーケンス: `%TEMP%/opencode/stage10_5-data/seq_160x90_2fps/*.npz` および Stage 13 で追加抽出した `%TEMP%/opencode/stage13-data/seq_160x90_2fps/*.npz`
  - OCR キャッシュ: `%TEMP%/opencode/stage10_5-data/phase1_ocr_texts.json`
  - Stage 10.5 fixture: `inputs/prior/stage10_5/...` には未同梱（30MB のため）— `%TEMP%/opencode/stage13_refs/s105/.../teacher_windows.npz`
- 環境変数（既定値は上記 temp）: `STAGE10_5_TMP`, `S13_SEQ_TMP`, `S13_PRIOR_FIXTURE`, `S13_MAX_CANDIDATES`, `S10_ROOT`（既定: `inputs/prior/stage10`）
- 本リポジトリの `inputs/prior/` に Stage 10/10.5/11/12 の必要物（113 ファイル、出典・SHA 付き）を同梱。

## 1. Phase 0/2: 監査と fixture 構築（CPU）

```
cd research/real-world-cognition-lab/stage13
python -X utf8 scripts/prepare_game_data.py
# -> results/phase0_annotation_audit.json, results/game_candidate_candidates.json,
#    fixtures/game_windows_v13.npz (377窓, 28個の空JPEG負例を修復), fixtures/game_windows_v13_manifest.json
```

## 2. Phase 1: 4 フレーム上の CPU ベースライン（CPU、約 8 分）

```
python -X utf8 scripts/eval_game_baselines.py
# -> results/game_baselines_4frame.json/.csv, results/game_window_features_4frame.npz
```

## 3. Phase 1: DINOv2-small 教師特徴（CPU、約 8 分。初回は HF からモデル取得）

```
python -X utf8 scripts/run_dinov2_game.py
# -> results/game_dino_features.npz, results/game_dino_baseline.json/.csv, results/dino_env.json
```

## 4. Phase 3: 選択的蒸留の試行（CPU、約 30 秒）

```
python -X utf8 scripts/run_game_distill_dino.py
# -> results/game_distill_dino.json/.csv, models/student_image_linear_{fp32,int8}.npz, models/parity_vectors.tsv
python -X utf8 scripts/run_game_fusion_gate.py
# -> results/game_fusion_gate.json (teacher C sweep + gated fusion; selected by train F1 only)
```

## 5. 採点器・プロンプト準備（GPU なしで実行可能）

```
python -X utf8 scripts/build_humor_eval_prompts.py      # -> data/humor_teacher_prompts_eval.jsonl (360)
python -X utf8 scripts/score_game_teacher.py            # -> results/game_teacher_scored.json, results/teacher_game_comparison.csv（予測が無ければ 0 行）
python -X utf8 scripts/build_conversation_examples.py   # -> CONVERSATION_EXAMPLES.md, results/conversation_examples.json
python -X utf8 scripts/make_stage13_tables.py           # -> TEACHER_COMPARISON.csv 等, RESEARCH_STATE.json, SHA256SUMS.txt
```

## 6. GPU 教師の実行（GPU セッションが得られた場合のみ。本 Stage では未実行）

```
# ゲーム（377 窓）: Colab に fixtures/game_windows_v13.npz と gpu/s13_game_teacher.py を置き、
python s13_game_teacher.py --root /content/s13 --models "Qwen/Qwen3-VL-2B-Instruct,Qwen/Qwen3-VL-4B-Instruct,Qwen/Qwen3-VL-8B-Instruct" \
   --out out/game_teacher --order priority --max-new-tokens 300
# 予測 pred_*.jsonl を results 側に戻して
python scripts/score_game_teacher.py --dir <pred_dir>   # -> results/game_teacher_scored.json 等

# 日本語ユーモア（eval 360）:
python s13_humor_teacher.py --prompts data/humor_teacher_prompts_eval.jsonl --out out/humor_eval \
   --models "qwen3_4b:Qwen/Qwen3-4B:bf16,qwen3_8b:Qwen/Qwen3-8B:bf16" --max-new-tokens 180 --batch-size 8
python scripts/evaluate_humor_teacher_s13.py --dir out/humor_eval --tag eval360
```

## 7. 検証

```
python -X utf8 -m unittest discover -s tests -p "test_stage13.py" -v
```

- `tests/test_stage13.py`: fixture 377 窓・不正 JPEG 0、パリティ最大差 <0.01、モデル ≤10MB、TEACHER_COMPARISON に NOT_EXECUTED 行があること、
  凍結データの SHA256 一致を検査する。

## 8. 既知の実行時注意

- Stage 13 の実行時、他セッションが同時稼働しており CPU/メモリが逼迫した（ベースライン評価 480 秒、DINOv2 476 秒）。
- Colab CLI は `wsl -d Ubuntu -- /home/sou/.local/bin/colab --auth adc ...`。GPU は A100→L4→T4 の順で試したが全滅（`CU_USAGE.md`）。

# Stage A6 再現手順（研究メモ）

前提: Windows + Python 3.12/3.15 + WSL(Colab CLI) + ネットワーク。生動画・字幕・データセットはリポジトリ外のキャッシュに置く（権利配慮）。

## 1. 環境構築（ローカル）
- 通常 Python: `yt-dlp`, `imageio-ffmpeg`, `torch`, `transformers`, `scikit-learn`, `onnx`, `onnxscript`。
- OCR用 venv (Python 3.12): `uv venv` → `paddlepaddle`, `paddleocr`, `opencv-python-headless`, `onnxruntime`, `rapidocr-onnxruntime` 等。
- 生メディア/抽出物の置き場（スクリプト内の既定値）: `%TEMP%/opencode/a6/media`, `extract_full`, `screen_events`, `dataset`。

## 2. メタデータ・字幕・画面
```text
python stage_a6/scripts/collect_channel_meta.py
python stage_a6/scripts/analyze_channel.py
python stage_a6/scripts/analyze_public.py
python stage_a6/scripts/select_pilot.py
python stage_a6/scripts/download_pilot.py            # 公開動画のみ。会員限定は除外
python stage_a6/scripts/run_extract_dynamic.py --workers 10 --ids <public video IDs>
python stage_a6/scripts/extract_audio_vad.py         # 任意補助（energy VAD）
python stage_a6/scripts/extract_screen_events.py     # 15秒キーフレーム＋差分
python stage_a6/scripts/ocr_screen_keyframes.py --stride 8   # 字幕帯を除いた上部80%のみOCR
python stage_a6/scripts/build_dataset.py             # 弱ラベル・split・タスクJSONL生成
```
- PaddleOCR は `enable_mkldnn=False`、`FLAGS_use_mkldnn=0`、`OMP_NUM_THREADS=1` で CPU 実行。GPU不要。
- 抽出ログ・出力は `%TEMP%/opencode/a6/` に残る。`results/` へは集計JSONのみ保存。

## 3. 軽量モデル・ONNX
```text
python stage_a6/scripts/train_lightweight.py
<venv312>/python stage_a6/scripts/onnx_latency.py
```
- レポートは `scripts/make_reports.py` が `results/*.json` から生成。

## 4. GPU学習（Colab T4）
```text
python stage_a6/scripts/colab_a6.py allocate --gpus G4,A100,L4,T4   # 他研究セッションは停止しない
python stage_a6/scripts/colab_a6.py upload %TEMP%/opencode/a6/media ...   # 実際は a6_bundle.zip (scripts+dataset)
python stage_a6/scripts/colab_a6.py exec scripts/remote_launch_train.py --timeout 90
python stage_a6/scripts/colab_a6.py exec scripts/remote_poll_train.py --timeout 60
python stage_a6/scripts/colab_a6.py exec scripts/remote_package_train.py --timeout 90
python stage_a6/scripts/colab_a6.py download /content/a6_results.zip <dest>
python stage_a6/scripts/colab_a6.py stop
```
- 条件: A base / B synthetic SFT / C human SFT / D human+synthetic SFT / E D+DPO（chosen=human、rejected=不一致文）。
- judge: `scripts/a6_judge.py`（Qwen/Qwen2.5-3B-Instruct、proxy評価）。
- 模擬実況: `scripts/simulate_game.py` → `a6_sim_run.py`（base/adapter）。
- 生の字幕・データセット・LoRA safetensors はコミットしない。再現時はユーザーの許諾範囲で再取得する。

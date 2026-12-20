# 再現手順（social-web-understanding）

## 0. 環境

- Windows 11 + Python 3.15（numpy, scipy, torch 2.16.0+cpu, transformers 5.27.1, Pillow, opencv, bs4/lxml）
- Node.js 26 + tesseract.js 5.1.1（研究用 OCR、WASM）
- Microsoft Edge（ヘッドレス撮影）
- 追加 Python パッケージ（ephemeral）: `beautifulsoup4`, `lxml`, `youtube-transcript-api` を `%TEMP%/opencode/sweb_pkgs` に導入
  ```
  python -m pip install --target "%TEMP%/opencode/sweb_pkgs" beautifulsoup4 lxml youtube-transcript-api
  ```
- tesseract.js（ephemeral）:
  ```
  cd "%TEMP%/opencode/sweb_node" ; npm.cmd init -y ; npm.cmd install tesseract.js@5 --no-audit --no-fund
  ```
- 生データ／モデルキャッシュの出力先: `%TEMP%/opencode/sweb-data`（環境変数 `SWEB_DATA` で変更可）。
  スクリプトは `SWEB_PKGS`, `SWEB_DATA`, `SWEB_EDGE` を環境変数で上書き可能。

## 1. 収集（すべて公開・ログインなし）

```
cd research/social-web-understanding
python -X utf8 scripts/collect_web_corpus.py      # 30 pages: web/<id>.png + dom/, data/web_capture_manifest.json
python -X utf8 scripts/collect_extra_web.py       # +5 cross-lingual Wikipedia pages
python -X utf8 scripts/collect_dom_text.py        # rendered DOM HTML -> sweb-data/dom_raw/ (ephemeral)
python -X utf8 scripts/collect_youtube_corpus.py  # 34 videos: metadata, thumbnails, public transcripts
python -X utf8 scripts/collect_sns_corpus.py      # Wikimedia Commons CC/PD SNS screenshots (<=31), incremental manifest
python -X utf8 scripts/make_synthetic_sns.py      # 24 authored synthetic X screens (fictional accounts)
```

注意: ネットワーク・レート制限・サイト側の応答で件数は変わりうる（例: Wikimedia upload の HTTP 429 で一部スキップ）。
すべての取得物は ephemeral で、リポジトリには manifest・ハッシュ・派生指標だけが残る。

## 2. OCR（tesseract.js、CPU）

```
python -X utf8 scripts/make_ocr_jobs.py
set NODE_PATH=%TEMP%\opencode\sweb_node\node_modules
set SWEB_TESSDATA=%TEMP%\opencode\sweb_node\tessdata
node scripts/ocr_batch.js "%TEMP%\opencode\sweb-data\ocr_jobs.json" "%TEMP%\opencode\sweb-data\ocr"
```

## 3. 評価（CPU、GPU 不要）

```
python -X utf8 scripts/analyze_web.py             # -> results/web_structure_eval.json/.csv
python -X utf8 scripts/analyze_youtube.py         # -> results/youtube_eval.json, youtube_retrieval.csv（e5-small を初回 DL）
python -X utf8 scripts/analyze_sns.py             # -> results/sns_eval.json
python -X utf8 scripts/analyze_retrieval.py       # -> results/retrieval_injection_eval.json（e5-small を初回 DL）
python -X utf8 scripts/train_tiny_layout.py       # -> results/tiny_layout_model.json, models/tiny_heading_logistic.json
python -X utf8 scripts/compute_api_cost.py        # -> results/api_cost_scenarios.json
python -X utf8 scripts/build_experience_examples.py  # -> results/experience_sessions.json, EXPERIENCE_COMPARISON.md, JAPANESE_CONVERSATION_EXAMPLES.md
python -X utf8 scripts/make_oss_matrix.py         # -> OSS_ADOPTION_MATRIX.csv
python -X utf8 scripts/make_summary_tables.py     # -> TEACHER_COMPARISON.csv, MODEL_COMPARISON.csv, FAILURE_CASES.json, RESEARCH_STATE.json
```

## 4. GPU 教師（未実行・GPU が得られた場合のみ）

```
# 1) 教師アイテムリストを作る（ephemeral 画像パス入り）
python -X utf8 scripts/make_teacher_items.py   # -> sweb-data/teacher_items.jsonl
# 2) Colab に sweb-data（images + teacher_items.jsonl）と gpu/sweb_teacher_run.py をアップロードし、
python sweb_teacher_run.py --items /content/sweb/teacher_items.jsonl --out /content/sweb/out \
    --models "Qwen/Qwen3-VL-2B-Instruct,Qwen/Qwen3-VL-4B-Instruct,Qwen/Qwen3-VL-8B-Instruct" \
    --max-new-tokens 360
# 3) 出力 pred_*.jsonl を results/teacher_*.json として保存し、採点スクリプト（未作成：教師出力スキーマに合わせて追加）で評価
```

## 5. 検証

```
python -X utf8 -c "import hashlib,pathlib; ..."   # SHA256SUMS.txt と照合
# または PowerShell:
# Get-Content SHA256SUMS.txt | ForEach-Object { $h,$p = $_ -split '  ',2; (Get-FileHash $p -Algorithm SHA256).Hash.ToLower() -eq $h }
```

- `SHA256SUMS.txt` は `scripts/make_summary_tables.py` の `make_sha256()`（別実行）で生成。
- 記録済みの主要数値は `results/*.json` にすべて残っており、本書の表はそこから転記している。

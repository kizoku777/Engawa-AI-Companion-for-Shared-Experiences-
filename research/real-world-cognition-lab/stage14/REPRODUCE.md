# 再現手順（Stage 14）

## 0. 環境

- Windows 11 + Python 3.15（numpy, scipy, scikit-learn, torch 2.16+cpu, transformers 5.27.1, Pillow, opencv, bs4/lxml）
- Node.js 26 + `tesseract.js@5`（`%TEMP%/opencode/sweb_node` に一時導入）
- Microsoft Edge（ヘッドレス撮影）
- 一時データ: `%TEMP%/opencode/sweb-data`（旧 indep の生データ）、`%TEMP%/opencode/s14-data`（Stage 14 の新規生データ）、
  `%TEMP%/opencode/s14_gpu_stage`（Colab 用画像バンドル）。リポジトリにはマニフェスト・派生指標のみ保存。
- 環境変数: `SWEB_DATA`, `S14_DATA`, `S14_GPU_STAGE`, `SWEB_PKGS`, `SWEB_EDGE`（既定値は上記）。

## 1. データ拡張（CPU、公開・許諾済みのみ）

```
cd research/real-world-cognition-lab/stage14
python -X utf8 scripts/collect_web_s14.py       # 39 new public pages (train_wiki + eval_web + eval_unknown)
python -X utf8 scripts/refetch_s14_dom.py       # re-fetch raw DOM HTML for the 39 new pages (35 ok) so body/headline weak labels work
python -X utf8 scripts/collect_youtube_s14.py   # 40 new public videos (metadata/thumbnails/public captions best-effort)
python -X utf8 scripts/collect_sns_s14.py       # 12 more openly licensed Commons SNS screenshots
python -X utf8 scripts/make_synthetic_s14.py    # 20 new synthetic SNS screens (5 unseen scene types x 4 langs)
python -X utf8 scripts/build_s14_dataset.py     # merge old+new -> data/s14_dataset_manifest.json + split assertions
```

## 2. OCR ベースライン（tesseract.js ローカル）

```
python -X utf8 scripts/make_s14_ocr_jobs.py
set NODE_PATH=%TEMP%\opencode\sweb_node\node_modules
set SWEB_TESSDATA=%TEMP%\opencode\sweb_node\tessdata
node scripts/ocr_batch.js "%TEMP%\opencode\s14-data\ocr_jobs.json" "%TEMP%\opencode\s14-data\ocr"
python -X utf8 scripts/evaluate_s14_baselines.py --ocr tesseract
```

## 3. DINOv2-small 埋め込み（CPU）

```
python -X utf8 scripts/run_dinov2_s14.py       # -> results/dino_s14_embeddings.npz, results/dino_s14_eval.json
```

## 4. 教師アイテム作成 & GPU 実行（GPU セッション取得時のみ）

```
python -X utf8 scripts/make_s14_teacher_items.py   # -> %TEMP%/opencode/s14_gpu_stage/{items.jsonl, images/}
# bundle: tar czf %TEMP%/opencode/s14_bundle.tgz -C %TEMP%/opencode/s14_gpu_stage .   (gpu scripts are copied inside)
# Colab 上で:
#   tar xzf /content/s14_bundle.tgz -C /content/s14
#   pip install -q rapidocr_onnxruntime
#   python /content/s14/s14_teacher_run.py --items /content/s14/items.jsonl --out /content/s14/out \
#       --models "Qwen/Qwen3-VL-2B-Instruct" --dtype float16 --batch-size 4   (then rerun with Qwen/Qwen3-VL-4B-Instruct)
#   python /content/s14/s14_rapidocr_run.py --items /content/s14/items.jsonl --out /content/s14/out/rapidocr.jsonl
# 予測を results/s14_teacher_pred_<tag>.jsonl、RapidOCR を %TEMP%/opencode/s14_gpu_out/rapidocr.jsonl にダウンロード
```

## 5. 評価・蒸留・レポート（CPU）

```
python -X utf8 scripts/evaluate_s14_teacher.py --pred results/s14_teacher_pred_Qwen3-VL-2B.jsonl --tag s14_Qwen3-VL-2B
python -X utf8 scripts/evaluate_s14_teacher.py --pred results/s14_teacher_pred_Qwen3-VL-4B.jsonl --tag s14_Qwen3-VL-4B
python -X utf8 scripts/rescore_prior_teacher.py          # 旧 b38293d 2B 予測の S14 split 再採点用 JSONL を作る
python -X utf8 scripts/evaluate_s14_teacher.py --pred "%TEMP%/opencode/s14_prior_teacher_mapped.jsonl" --tag prior_b38293d_Qwen3-VL-2B
python -X utf8 scripts/compute_s14_matched.py            # same-page teacher vs OCR rule + exact McNemar -> results/s14_matched_comparisons.json
python -X utf8 scripts/run_s14_distill.py --pred results/s14_teacher_pred_Qwen3-VL-2B.jsonl --ocr tesseract --tag s14_2b_tess
python -X utf8 scripts/run_s14_distill.py --pred results/s14_teacher_pred_Qwen3-VL-2B.jsonl --ocr rapidocr --tag s14_2b_rapid
python -X utf8 scripts/eval_s14_dedupe.py
python -X utf8 scripts/compute_s14_delegation.py
python -X utf8 scripts/analyze_s14_retention.py
python -X utf8 scripts/make_s14_models_manifest.py
python -X utf8 scripts/make_s14_tables.py
python -X utf8 scripts/make_s14_reports.py
python -X utf8 scripts/make_s14_final_report.py
```

注: `gpu/s14_teacher_run.py` は 22:47 JST の初回起動で `str.format()` が JSON の `{` を解釈して失敗したため、`build_prompt` を `str.replace()` に修正済み（`FAILURE_CASES.json` S14-F12）。

## 6. 検証

```
python -X utf8 -m unittest discover -s tests -p "test_stage14.py" -v
```
- `tests/test_stage14.py`: データセット分割の非重複（site/title/channel/layout）、マニフェスト件数、小型モデル容量 ≤10MB、
  パリティ、既存研究の凍結ハッシュ、SHA256SUMS の整合を検査する。

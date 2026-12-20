# Engawa Social & Web Understanding Lab

独立研究: X・YouTube・ニュース/ブログ・技術/学習資料を画面（AX/OCR/DOM/ASR）から理解し、記憶・共有知識・会話・ユーモアへつなぐ軽量パイプラインの合成プロキシ評価（Phase 0–10）。

> **重要な前提**: すべての評価データは合成（実在の投稿/動画/記事/人物/アカウントなし）。実 OCR は合成テスト画面 64 枚に対する RapidOCR の CPU 計測。実 VLM 教師・実 DeepSeek API・実機検証は未実施。数値は実世界性能ではない（`FINAL_REPORT.md`, `FAILURE_CASES.json`）。

## クイックスタート
```powershell
# 作業ディレクトリ: research/social-web-understanding
python -X utf8 -m unittest discover -s tests -p "test_*.py" -v
python -X utf8 scripts/generate_and_render.py                  # データ/合成画面（約 60–80 秒）
# OCR は Colab CPU で実行（scripts/ocr_colab_runner.py）。保存済み結果を使う場合は不要:
python -X utf8 scripts/run_eval.py --ocr-results results/ocr_rapidocr_results.json --tag final
python -X utf8 src/engawa_swu/replay.py                       # 4x10分リプレイ
python -X utf8 src/engawa_swu/knowledge.py                    # 共有知識/削除/忘却
python -X utf8 src/engawa_swu/cost_model.py                   # API コスト試算
python -X utf8 scripts/export_artifacts.py                    # manifest/CSV/failure/state
```
詳細は `REPRODUCE.md`。OCR を再実行しない場合、`results/ocr_rapidocr_results.json` と `data/dataset_with_ocr.json.gz` をそのまま利用可能。

## 必須 21 成果物
`FINAL_REPORT.md` / `OSS_TECHNOLOGY_SURVEY.md` / `DATASET_MANIFEST.json` / `X_UNDERSTANDING_REPORT.md` / `YOUTUBE_UNDERSTANDING_REPORT.md` / `WEB_UNDERSTANDING_REPORT.md` / `OCR_AND_LAYOUT_REPORT.md` / `TEACHER_COMPARISON.csv` / `DISTILLATION_REPORT.md` / `MODEL_COMPARISON.csv` / `SHARED_KNOWLEDGE_REPORT.md` / `CONVERSATION_COMPARISON.md` / `EXPERIENCE_REPLAY_REPORT.md` / `API_COST_REPORT.md` / `ANDROID_INTEGRATION_HANDOFF.md` / `PRIVACY_AND_LICENSE_AUDIT.md` / `FAILURE_CASES.json` / `REPRODUCE.md` / `CU_USAGE.md` / `RESEARCH_STATE.json` / `SHA256SUMS.txt`

## 主要結果（合成プロキシ）
| 指標 | 方法 C | 備考 |
|---|---:|---|
| ドメイン F1（64 テスト） | 1.000 | 合成テンプレートで飽和 |
| 帰属精度 | 0.979 | YouTube .922 / X .975 は分野別未達 |
| 重要保持（テスト/リプレイ） | 0.993 / 0.992 | リプレイ最小 .969 |
| 内容ロール F1 | 0.988 | 必須ブロック |
| Claim ペア F1 | 1.000 | AX+OCR 経路は .6275 |
| 重複抑止（リプレイ） | 0.908（最小 .863） | 重要保持と併記必須 |
| 注入実行（モック） | 0 | 検出 14/15=.933、x_en_012 観測不能 |
| 削除記憶再利用 | 0 | SQLite 削除・再起動後（テンプレート兄弟 10 は別ソース） |
| 月 60h API 試算（Flash ピーク） | 323.6 円 | 実 API 0 回・試算 |
| 小型モデル容量 | 284,367 B 選択 / 567,935 B 全出力 | 10MB 以下 |

## ディレクトリ
- `src/engawa_swu/`: generator, parsing, teacher, pipeline, baselines, evaluator, replay, knowledge, cost_model, models, lexicon, textutil
- `scripts/`: generate_and_render.py, ocr_colab_runner.py, ocr_launcher.py, run_eval.py, export_artifacts.py
- `models/`: 小型線形モデル `.npz` + `manifest.json`（選択 0.284MB）
- `data/`: `dataset.json.gz`（240+128）、`dataset_with_ocr.json.gz`（テスト実 OCR 統合）
- `fixtures/`: `test_screenshots/`（合成 64 PNG）、`test_manifest.json`、`replays/replay_*.json`
- `results/`: `eval_results.json`, `replay_results.json`, `shared_knowledge.json`, `shared_knowledge.sqlite`, `api_cost.json`, `per_item_eval.json`, `ocr_rapidocr_results.json`, `knowledge_links.csv`, `summary_for_reports.txt`
- `tests/test_core.py`: ユニット/スモークテスト

## やってはいけないこと（次担当へ）
- 本ラボの数値を実 X/YouTube/Web の性能・実機性能・実 LLM 安全性として引用しない。
- 既存 Engawa の記憶/OCR/ASR/VAD/発話判断/プライバシー境界を再実装しない。`ANDROID_INTEGRATION_HANDOFF.md` の既存再利用と OFF/SHADOW 既定に従う。
- 別承認なしに DeepSeek API を呼ばない（月 500 円、Flash 限定、上限ポリシーのみ）。

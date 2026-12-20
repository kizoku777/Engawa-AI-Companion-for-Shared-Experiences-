# 再現手順

## 0. 環境
- ローカル: Windows + PowerShell、Python 3.15.2、`numpy`、`scipy`、`scikit-learn`、`Pillow`、`requests`（`torch`/`transformers` は本ラボの最終パイプラインでは未使用）。
- OCR: Google Colab 無料 CPU セッション（Python 3.13、2 vCPU、rapidocr-onnxruntime 1.2.3）。または保存済み `results/ocr_rapidocr_results.json` を使用。
- フォント: Windows 標準 `msgothic.ttc` / `msyh.ttc` / `msjh.ttc` / `arial.ttf` / `consola.ttf`。
- 外部 API キー・認証情報は不要。DeepSeek API は呼ばない。

## 1. 最小再現（保存済み OCR 結果を使用）
作業ディレクトリを `research/social-web-understanding` とする。
```powershell
python -X utf8 -m unittest discover -s tests -p "test_*.py" -v
python -X utf8 scripts/run_eval.py --ocr-results results/ocr_rapidocr_results.json --tag final
python -X utf8 src/engawa_swu/replay.py
python -X utf8 src/engawa_swu/knowledge.py
python -X utf8 src/engawa_swu/cost_model.py
python -X utf8 scripts/export_artifacts.py
```
- `scripts/generate_and_render.py` はデータと 64 枚の合成 PNG を再生成する（約 60–80 秒）。保存済みデータを使う場合は不要。乱数なし・決定的。
- 実行順: `generate_and_render` →（OCR）→ `run_eval` → `replay` → `knowledge` → `cost_model` → `export_artifacts`。
- `run_eval.py --ocr-results` はテスト 64 件に実 OCR 行を統合し、`data/dataset_with_ocr.json.gz` を書き出す。`replay.py` と `knowledge.py` は `dataset_with_ocr.json.gz` を優先読み込みする。
- モデル学習は `run_eval.py` 内で決定的に実行（domain seed 11、role seed 13、importance seed 17）。`models/manifest.json` が選択モデル・しきい値・校正結果を保持。

## 2. OCR の再実行（任意・Colab CPU）
1. `scripts/generate_and_render.py` で `swu_test_screenshots.zip`（worktree 親ディレクトリ）と `fixtures/test_screenshots/*.png` を作る。
2. Colab CLI（認証済み環境）で CPU セッションを作成し、`rapidocr-onnxruntime==1.2.3` をインストールする。
3. `scripts/ocr_colab_runner.py` と `swu_test_screenshots.zip` をセッションへアップロードし、`ocr_colab_runner.py` を実行して `/content/swu_ocr_results.json` を生成（64 枚×約 3.8 秒、約 4 分）。
4. 結果を `results/ocr_rapidocr_results.json` にダウンロードする。
- 本ラボの実行では Colab CPU セッションを 1 つ使用し、終了時に停止した。GPU は割当拒否のため未使用。
- 注: `ocr_colab_runner.py` は `output.png` 名から item_id を復元する。RapidOCR のデフォルト ONNX モデルを使用しており、PP-OCRv5 ではない。

## 3. 各成果物と再現コマンド対応
| 成果物 | 生成元 |
|---|---|
| `DATASET_MANIFEST.json` | `scripts/export_artifacts.py` |
| `TEACHER_COMPARISON.csv` / `MODEL_COMPARISON.csv` | `scripts/export_artifacts.py`（`results/eval_results.json` とモデル manifest を参照） |
| `FAILURE_CASES.json` / `RESEARCH_STATE.json` | `scripts/export_artifacts.py`（最新 results を参照） |
| `results/eval_results.json` / `per_item_eval.json` | `scripts/run_eval.py` |
| `results/replay_results.json` / `fixtures/replays/replay_*.json` | `src/engawa_swu/replay.py` |
| `results/shared_knowledge.json` / `shared_knowledge.sqlite` / `knowledge_links.csv` | `src/engawa_swu/knowledge.py` |
| `results/api_cost.json` | `src/engawa_swu/cost_model.py`（`results/replay_results.json` 参照） |
| `models/*.npz` / `models/manifest.json` | `scripts/run_eval.py` |
| `results/ocr_rapidocr_results.json` | `scripts/ocr_colab_runner.py`（Colab）/ 保存済み |
| `SHA256SUMS.txt` | `scripts/make_sums.py`（全ファイルを列挙し SHA-256 を記録） |
| Markdown レポート / CU_USAGE | 計測結果を反映した文書（コミット済み内容を参照） |

## 4. 検証チェックリスト
- `python -X utf8 scripts/verify_sums.py`: `SHA256SUMS.txt` のハッシュ全一致を確認。
- `models/manifest.json`: 選択モデルは `role_direct.npz` / `domain_direct.npz` / `importance_direct.npz`、全出力 567,935 B < 10MB。
- `DATASET_MANIFEST.json`: アイテム同一性の分割漏えい 0。`synthetic_template_similarity_risk` の注意書きを確認。
- 実 API 呼び出し 0（コードに API クライアント・HTTP 呼び出しなし。外部 HTTP はオフライン調査時の GitHub/HF/価格表のみ）。
- 他ブランチ/worktree/製品コードは未変更（本ラボは独立 worktree）。

## 5. 既知の再現上の注意
- Windows のフォントパスは `C:\Windows\Fonts` 固定（`generator.py`）。フォントが無い環境では描画が変化し、保存済み OCR 結果と画像がずれる。その場合は OCR を再実行する。
- `char_bigram_dice` を含む評価マッチングは OCR 誤りを緩和するが、完全一致ではない。評価器を変えた場合は全レポートの数値を再生成すること。
- SQLite ファイルは再実行ごとに再作成される。バイト同一性は保証しない（内容・件数・削除結果は同一）。
- レイテンシは Windows/Colab の負荷で変動する（テスト C 平均 36–43ms/項目、リプレイ 32–48ms/フレーム程度）。
- 実 VLM 教師・実 GPU 学習・実 API・実機は本手順に含まれない（未実施）。

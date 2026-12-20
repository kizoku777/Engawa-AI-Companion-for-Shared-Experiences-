# Stage 2 再現手順（実画面・OCR・GPU 教師・記憶検索・蒸留・体験）

## 0. 前提・環境
- 独立 worktree: `C:\Users\junca\AppData\Local\Temp\opencode\sweb2-lab`（ブランチ `research/social-web-understanding-stage2`、基点 `f01dc7c269b1e1bef03d98daa989728c4ecbe22e`）。他 worktree・`main`・製品コード・他セッションは変更しない。
- Windows Python 3.15.2: `numpy`, `Pillow`, `requests`, `rapidfuzz`（評価器が使用）。Node.js + `playwright-core` 1.66.1 を一時ディレクトリにインストールし、システム既存の Microsoft Edge をヘッドレス操作（リポジトリには非同梱）。
- OCR: Google Colab 無料 CPU セッション（2 vCPU）。`rapidocr-onnxruntime==1.2.3`（旧）および `rapidocr==3.10.1` + `onnxruntime`（言語別 PP-OCRv4/v5 モデル）。
- GPU 教師/埋め込み: Google Colab 無料 T4（15.6GB）。A100→L4→T4 の順で割当確認し、T4 を 12:04–13:36 UTC に使用（消費 1.96 CU、`CU_USAGE.md`）。有料 API 0 回。DeepSeek 実 API は呼ばない。
- 実画面画像: 取得時は一時ディレクトリ `...\Temp\opencode\sweb2_shots` に保存。Wikipedia 57 枚のみ `fixtures/real_screens_allowed/` に帰属付きで同梱し、残り 245 枚は URL・SHA-256・DOM 参照・OCR 結果を同梱（画像は著作権/規約配慮で非同梱）。
- モデル重み: OCR ONNX・Qwen3-VL・Qwen3-Embedding はすべて Colab セッションのみに展開しリポジトリ非同梱。蒸留モデルは不採用のため `models/` に重みなし（0 bytes）。

## 1. データ取得（公開ページのみ、ログインなし）
```powershell
cd research/social-web-understanding-stage2
python -X utf8 scripts/harvest_urls.py        # Wikipedia/arXiv/docs/未知公開サイト/X公式公開埋め込み/Mastodon公開RSS
node scripts/harvest_youtube.js               # playwright-core + Edge で公開検索・YouTube watch URL 収集
node scripts/capture_real_screens.js          # Edge headless 412x915 4並列、公開ページ描画・DOM取得・JPEG保存
python -X utf8 scripts/build_real_dataset.py  # 有効302件を選抜、split付与、real_screens.json / reference生成準備
python -X utf8 src/stage2_ref.py              # DOM由来の独立参照 data/reference_screens.json
```
- 実際の順序: URL 収集 → YouTube URL 収集 → 実画面キャプチャ（`data/real_screens_raw.json` は取得ログ、`.gitignore` で除外）→ `build_real_dataset.py` → `stage2_ref.py`。
- 取得方針: Microsoft Edge ヘッドレス、モバイル viewport 412×915、言語別 locale/UA。ログイン・DM・私的アカウント・DRM・有料壁・規約回避なし。X は公式公開埋め込み 27 件のみ、SNS 残りは Mastodon 公開投稿 100 件。ネイティブ Android アプリは端末/エミュレータがないため未取得で、未知カテゴリは公開モバイル Web サイト 39 件で代替。YouTube は公開視聴ページ 63 件（動画メディアは読み込まず、停止画・UI・タイトル・チャンネル・説明・コメントを描画）。
- 再取得時は公開ページの変更・削除・403 で件数が変わり得る。取得時点の `data/real_screens.json`・`data/reference_screens.json`・`results/` を固定保存している。

## 2. OCR 実行（Colab CPU・実行済み）
`scripts/colab/` に実行スクリプトを保存。Colab では画像 zip を `/content/sweb2_real_screens.zip`、入力 JSON を `/content/` に upload し、各スクリプトを実行する。

```text
# sweb2-cpu: RapidOCR 1.2.3
pip install rapidocr_onnxruntime==1.2.3
python scripts/colab/ocr_old_rapidocr123.py   # /content/sweb2_ocr_old.json -> results/ocr_old_rapidocr123.json

# sweb2-cpu2: RapidOCR 3.10.1 言語別
pip install rapidocr==3.10.1 onnxruntime
upload data/ocr_lang_map.json -> /content/ocr_lang_map.json
python scripts/colab/ocr_modern_rapidocr310.py  # /content/sweb2_ocr_modern.json -> results/ocr_modern_rapidocr310.json

# sweb2-cpu3: 日本語 2x Lanczos upscale 追加検証
upload data/ja_screen_ids.json -> /content/ja_screen_ids.json
python scripts/colab/ocr_ja_upscale2x.py       # /content/sweb2_ocr_ja_upscale2x.json -> results/ocr_ja_upscale2x.json
```
- ローカルで `python -X utf8 scripts/ocr_hybrid.py` を実行すると、開発分割（train+calib）で言語別ルーティングを選び、`results/ocr_hybrid.json` / `ocr_hybrid_summary.txt` を再生成する（ja→新 japan、en/zh-Hant/zh-Hans→旧）。
- 旧: `ch_PP-OCRv3` 系 rec。新: `japan_PP-OCRv4_rec_mobile` / `chinese_cht_PP-OCRv4_rec_mobile` / `ch_PP-OCRv5_rec_mobile` / `en_PP-OCRv5_rec_mobile`。PP-OCRv5 は日本語・繁体字専用 rec を持たないため RapidOCR の対応表に従った。
- Google ML Kit OCR は Android 端末/エミュレータがないため未実行。PP-OCRv5 公式 PaddleOCR パイプラインも個別未実行（RapidOCR ONNX で代理）。

## 3. ローカル評価・生成（実行済み・再実行可能）
```powershell
cd research/social-web-understanding-stage2
python -X utf8 scripts/run_real_eval.py            # OCR比較・A/B/Cルール・教師2B/4B・融合E/F → results/real_eval.json
python -X utf8 scripts/compare_teacher_models.py   # 4Bと同じ20テスト画面で2B/4B/ルールを比較 → results/teacher_4b_matched_comparison.json
python -X utf8 scripts/real_memory.py              # BM25/cos/hybrid/tiny reranker・削除契約 → results/real_memory.json
python -X utf8 scripts/eval_memory_embed_gpu.py    # GPU埋め込み結果を集計 → results/real_memory_embed.json
python -X utf8 scripts/distill_real.py             # 校正で教師優位の課題のみ蒸留 → results/distillation_real.json / models/
python -X utf8 scripts/real_experience_replay.py   # 実画面55分タイムライン A-E・発話例 → results/real_experience.json, fixtures/real_replay_*.json
python -X utf8 scripts/important_retention_real.py # 重要情報保持 → results/important_retention_real.json
python -X utf8 scripts/cost_model_real.py          # DeepSeek Flash 試算（0 API calls）→ results/api_cost_real.json
python -X utf8 scripts/make_experience_md.py       # EXPERIENCE_COMPARISON.md
python -X utf8 scripts/make_conversation_md.py    # JAPANESE_CONVERSATION_EXAMPLES.md（40組）
python -X utf8 scripts/make_distillation_md.py    # DISTILLATION_REPORT.md
python -X utf8 scripts/make_api_cost_md.py        # API_COST_REPORT.md
python -X utf8 scripts/export_real_manifest.py    # REAL_SCREEN_DATASET_MANIFEST.json（results/*.json の SHA-256 を含む）
python -X utf8 scripts/export_stage2_tables.py    # TEACHER_COMPARISON.csv / MODEL_COMPARISON.csv / FAILURE_CASES.json / RESEARCH_STATE.json
```
- 重要: `REAL_SCREEN_DATASET_MANIFEST.json` は `results/*.json` の SHA-256 を列挙するため、**結果 JSON を更新した後、最後に `export_real_manifest.py` を実行**する。`export_stage2_tables.py` は results を変更しないのでその後でよい。
- `run_real_eval.py` は DOM 参照（`data/reference_screens.json`）と独立 OCR 出力のみを評価参照に使い、教師出力を正解に使わない。教師モデルごとに、そのモデルが出力を持つテスト画面だけで評価する（2B は 79 件、4B は 20 件）。教師 OCR は同じ DOM 参照で採点する。
- 参照は OCR/教師と独立だが、DOM のトークン行再構成に UI 連結ノイズが残る（人間の完全転記ではない）。人間ラベル 0。

## 4. GPU 教師・埋め込み（Colab T4・実行済み）
`configs/` に実行設定、`scripts/colab/` に GPU スクリプトを保存。
```text
# セットアップ（Colab GPU セッション sweb2-gpu）
python scripts/colab/... は /content/ 前提パス。手順:
1. upload scripts/colab/teacher_gpu_qwen3vl.py -> /content/sweb2_teacher_gpu_colab.py
   upload scripts/colab/launch_teacher.py -> /content/sweb2_teacher_launch.py
   upload configs/teacher_qwen3vl_2b_all.json -> /content/sweb2_teacher_config.json
   upload data/teacher_all_screens.json -> /content/sweb2_teacher_subset_all.json（設定の subset_file に合わせる）
   upload 実画面 zip -> /content/sweb2_real_screens.zip
2. pip install accelerate / 必要なら transformers 更新（scripts/colab の teacher_gpu_qwen3vl.py は transformers 5.x + torch 2.14.1+cu130 で実行）
3. python /content/sweb2_teacher_launch.py（バックグラウンド起動）
4. /content/sweb2_teacher_qwen3vl_2b.json を逐次確認し、finished=True 後に download -> results/teacher_qwen3vl_2b.json
5. 4B: configs/teacher_qwen3vl_4b_subset.json を /content/sweb2_teacher_config.json に upload、
   data/teacher_4b_subset.json を /content/sweb2_teacher_subset_4b.json に upload、同 launcher で実行
   -> /content/sweb2_teacher_qwen3vl_4b.json -> results/teacher_qwen3vl_4b.json
6. 埋め込み: upload scripts/colab/embed_gpu_qwen3.py -> /content/sweb2_embed_gpu_colab.py
   upload data/embed_inputs.json -> /content/sweb2_embed_inputs.json、実行
   -> /content/sweb2_embed_results.json -> results/real_memory_embed_results.json
   その後ローカルで python -X utf8 scripts/eval_memory_embed_gpu.py
```
- プロンプトは固定（OCR 転記プレーンテキスト、画面理解 JSON: category/source/title/important_points/uncertain）。テスト後にプロンプト・閾値を調整していない。
- 実行結果: Qwen3-VL-2B 302 画面（ロード 6.5–59s、実行 3,839.6s、VRAM ピーク約 4.26GB）、Qwen3-VL-4B 20 画面サブセット（ロード 282.8s、実行 634.3s、ピーク 9.03GB）、Qwen3-Embedding-0.6B（302 文書+302 クエリ 18.7s、VRAM 2.07GB）。
- 制約: 有料 API 0 回、pilot 追加 3 CU 以内、総追加 25 CU 以内、残高 30 CU 以上を維持。A100/L4 が割り当てられない場合は T4 へ。割当拒否時に無限再試行しない。Qwen3-VL-8B（fp16 約17.5GB）、ShowUI、UI-TARS、OmniParser、Qwen3-Reranker は未実行。

## 5. 検証・整合性
```powershell
python -X utf8 -m py_compile scripts/*.py src/*.py scripts/colab/*.py
python -X utf8 -m unittest discover -s tests -p "test_*.py" -v
python -X utf8 scripts/make_sums.py
python -X utf8 scripts/verify_sums.py
```
- `tests/test_stage2.py` は実画面件数・split 分離・参照・帰属一致・OCR 指標を検査する（4 テスト）。
- `SHA256SUMS.txt` はリポジトリ同梱ファイル全件（自身・キャッシュ・一時ログ除く）の SHA-256。`.gitattributes` の `* -text` で改行変換を防ぐ。
- commit/push 後に remote HEAD がローカル HEAD と一致し、commit blob の SHA-256 が `SHA256SUMS.txt` の記載と一致することを確認する。
- `CU_USAGE.md` に Colab 残高/レート/セッション時系列と最終 active 0 を記録。`PRIVACY_AND_LICENSE_AUDIT.md` にデータ・ライセンス監査を記録。

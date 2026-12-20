# Stage 15 再現手順

## 0. 環境・作業場
- 独立 worktree: `C:\Users\junca\AppData\Local\Temp\opencode\stage15-lab`
- ブランチ: `research/stage15-semantic-experience-understanding`（基点 `origin/main` `11cde2aa40a8d704476943e2fb327fc50b7ea2eb`）
- 成果物ルート: `research/stage15-semantic-experience-understanding/`
- Python: Windows Python 3.15.2（`numpy`, `Pillow`, `requests`, `rapidfuzz`, `torch` CPU など）＋ Node 不要（本 Stage は既存 Stage 2 fixture を再利用）。Colab は T4 GPU セッション `s15-gpu` を使用し、終了後に停止した。
- **モデル重み・raw 動画/音声/PNG フレームはリポジトリ非同梱**。Stage 2 の画像も含め raw メディアはコミットしない。
- 有料 API 0 回。DeepSeek 等は呼ばない。

## 1. 既存入力（リポジトリ同梱の派生 fixture または一時領域）
コミット済みの評価用入力:
- `data/video_corpus.json`（15 本の NASA 公開動画のメタデータ・ASR 334 セグメント・キーフレームキャプション 75・フレーム差分）
- `data/sns_corpus.json`（Stage 2 SNS 127 画面の派生テキスト）
- `data/web_corpus.json`（Stage 2 Web 73 ページの派生テキスト）
- `data/source_manifest.json`, `data/video_download_manifest.json`
- `inputs/stage2/real_memory.json`, `inputs/stage2/real_memory_embed.json`（Stage 2 の記憶検索結果の読み取りコピー）
追加の生成物（`data/benchmark_*.json`, `data/retrieval_requests.json`, `data/rerank_requests.json` 等）は以下のスクリプトで再生成できる。

フル再取得する場合のみ、一時領域 `C:\Users\junca\AppData\Local\Temp\opencode\stage15-data\` に以下の生データが必要:
- `videos/`（`data/video_download_manifest.json` の URL から Archive.org 動画を再取得）
- `audio/`（ffmpeg 16k WAV）、`frames/<video_id>/f_%04d.jpg`（1fps）
- `asr_small_en.json`、`frame_captions_qwen3vl_2b.json`、`selected_videos.json`、`keyframes.json`
- `pip install imageio-ffmpeg` で ffmpeg バイナリを利用。抽出例:
  `ffmpeg -y -i video.webm -vn -ac 1 -ar 16000 out.wav`、`ffmpeg -y -i video.webm -vf fps=1,scale=640:-2 f_%04d.jpg`

## 2. データ・ベンチマーク生成（ローカル）
```powershell
cd research/stage15-semantic-experience-understanding
python -X utf8 scripts/build_corpus.py        # ※フル再取得時のみ。一時 ASR/キャプション/フレームから data/*_corpus.json を再構築。コミット済みデータがあれば不要。
python -X utf8 scripts/build_benchmark.py     # 弱参照 QA を事前固定: data/benchmark_{video,sns,web}.json, data/benchmark_manifest.json
python -X utf8 scripts/prepare_retrieval.py   # 2,194 docs + 1,320 queries → data/retrieval_requests.json
```
- `build_benchmark.py` は Stage 2 の `real_screens.json` / `reference_screens.json` / OCR JSON を読み取り、SNS は著者グループ、Web はテンプレート/言語グループ、動画は動画 ID で split を固定する。split リーク 0 を `data/split_assertions.json` に出力。
- `build_corpus.py` の既定 `S2_ROOT` は `...\Temp\opencode\sweb2-lab\research\social-web-understanding-stage2`。別環境では環境変数 `S2_ROOT` / `S15_TMP` を設定する。

## 3. GPU 実行（Colab T4、実行済み）
`scripts/colab/` に実行スクリプトを保存。Colab では `/content/` にファイルをアップロードして実行した（有料 API 不使用）。
1. **ASR**（faster-whisper small.en）:
   - `scripts/colab/asr_faster_whisper_small_en.py` をアップロード。WAV zip を `/content/s15_audio_wavs.zip`、実行後に `/content/s15_asr_small_en.json` をダウンロード。
   - 実行時に `nvidia-cublas-cu12` / `nvidia-cudnn-cu12` を pip し、`LD_LIBRARY_PATH` を設定する処理を含む。PyAV 非互換を避けるため WAV を `wave` + numpy で読み、`model.transcribe(np_array)` を呼ぶ。
2. **キーフレームキャプション**（Qwen3-VL-2B-Instruct）:
   - 75 枚のキーフレーム zip（`s15_keyframes.zip`）と `scripts/colab/frame_caption_qwen3vl_2b.py` をアップロード。`/content/s15_frame_captions.json` をダウンロード。
3. **Dense retrieval**（Qwen3-Embedding-0.6B）:
   - `data/retrieval_requests.json` を `/content/s15_retrieval_requests.json`、`scripts/colab/embed_qwen3_0.6b.py` をアップロード。`/content/s15_dense_topk.json` を `results/dense_topk.json` に保存。
4. **Cross-encoder teacher**（BAAI/bge-reranker-v2-m3）:
   - ローカルで `python -X utf8 scripts/prepare_rerank.py` → `data/rerank_requests.json`（406 クエリ・7,217 ペア）。
   - アップロードして `scripts/colab/rerank_bge_m3.py` を実行。`/content/s15_rerank_scores.json` を `results/rerank_scores.json` に保存。
5. 実行後に必ず `colab stop -s s15-gpu`、`colab sessions` / `colab usage` を確認（`CU_USAGE.md`）。他セッションを停止しない。

## 4. ローカル評価・レポート生成
```powershell
python -X utf8 scripts/evaluate.py               # A/B(窓 5s/30s/2m/5m)/C/D/E → results/eval_all.json, eval_*.json, ABLATION_RESULTS.csv
python -X utf8 scripts/eval_rerank_teacher.py    # 教師 top1 vs B/C → results/rerank_teacher_eval.json
python -X utf8 scripts/eval_coverage_memory.py   # 重要情報カバレッジ、SNS/Web 検索、Stage2 再利用、削除 tombstone → results/important_coverage_stage15.json, memory_retrieval_stage15.json
python -X utf8 scripts/eval_injection.py         # 24 合成注入ケース → results/injection_eval.json, data/injection_cases.json
python -X utf8 scripts/build_experience_examples.py  # ルール生成の旧/改善会話例 → EXPERIENCE_COMPARISON.md, results/experience_examples.json
python -X utf8 scripts/export_stage15_tables.py  # TEACHER_COMPARISON.csv, MODEL_COMPARISON.csv, FAILURE_CASES.json, RESEARCH_STATE.json, results/distillation_stage15.json
```
- 実行順序はデータ・ベンチマーク → GPU 成果物（`results/dense_topk.json`, `results/rerank_scores.json`）→ 評価 → テーブル。`evaluate.py` は `results/dense_topk.json` があれば C/E の記憶検索に使い、無ければ字句のみにフォールバックする。
- 本 Stage の D（小型学生）は蒸留基準未達のため C と同一。E は C + 棄権/注入隔離。

## 5. 検証・チェックサム・commit
```powershell
python -X utf8 -m py_compile scripts/*.py scripts/colab/*.py
python -X utf8 -m unittest discover -s tests -p "test_stage15.py" -v
python -X utf8 scripts/make_sums.py
python -X utf8 scripts/verify_sums.py
```
- `tests/test_stage15.py` はコーパス件数、split リーク 0、ベンチマーク最低問数（test answerable≥100 / unanswerable≥30）、削除 0、注入 0、評価指標の整合を検証する。
- `SHA256SUMS.txt` はリポジトリ同梱ファイル全件（自身・キャッシュ・一時ログ除く）。commit/push 後に `git ls-remote origin refs/heads/research/stage15-semantic-experience-understanding` がローカル HEAD と一致すること、commit blob の SHA-256 が `SHA256SUMS.txt` と一致することを確認する。
- 製品コード・`main`・既存研究ブランチ・他 worktree は変更しない。

## 6. 既知の未実行・未検証
- 実 YouTube 動画ストリーム・実 X API/ログイン・ネイティブ Android アプリ・実機検証・人間評価・実 DeepSeek API・Qwen3-VL-8B/Qwen3-Reranker-0.6B・SenseVoice/Silero VAD・実動画の長編 (>6.3 分)・スクロール復元は未実行。詳細は `FAILURE_CASES.json`。

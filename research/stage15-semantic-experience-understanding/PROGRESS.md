# PROGRESS — Stage 15 Semantic Experience Understanding

- ブランチ: `research/stage15-semantic-experience-understanding`（基点 `origin/main` `11cde2aa40a8d704476943e2fb327fc50b7ea2eb`）
- 成果物ディレクトリ: `research/stage15-semantic-experience-understanding/`
- すべての時刻は 2026-12-20 UTC（作業環境のローカル日付は 12-21）。

| 時刻 (UTC) | フェーズ | 実施内容・結果 |
|---|---|---|
| 14:18 | 開始・Phase 0 | 残高 75.12 CU / active 0 を確認。Stage 2 (`57f0497`)、Stage 14 (`0360803`)、Stage 9、indep (`b38293d`)、personality-shared-memory-gpu-lab を読み取り監査。重複研究 `long-video-teacher-lab` 系一時データは使用せず除外方針を決定。独立 worktree `stage15-lab` を `origin/main` から作成。 |
| 14:23–14:36 | Phase 1 データ | Archive.org NASA コレクションから公共領域/CC0 動画 26 本を候補取得（YouTube 実ストリームは規約上非取得、代替を明記）。ffmpeg で 16k WAV と 1fps フレームを抽出。音声のある 15 本（43.1 分、ASR 4,387 語）を採用、無音/低発話 8 本を除外。 |
| 14:38–14:41 | GPU 割当 | A100 80s timeout → L4 80s timeout → **T4 READY 14:41:09**（残高 75.12、active 1）。他セッションなし・不干渉。 |
| 14:43–14:50 | Phase 1 ASR・視覚 | T4 で faster-whisper small.en（46.1s で 23 WAV）→ 15 本の timestamped ASR 334 セグメント。Qwen3-VL-2B でキーフレーム 75 枚をキャプション（227.9s、VRAM 約 4.3GB）。CUDA 12 ライブラリ不足と PyAV 非互換を numpy wav 入力＋nvidia-cublas/cudnn で解決。 |
| 14:50–15:00 | コーパス・ベンチマーク | Stage 2 の SNS 127・Web 73 を独立参照テキストとして再利用。動画 15（split 7/3/5）、SNS は著者グループ分割 67/25/35、Web はテンプレート/言語グループ分割 30/20/23、リーク 0。プログラム弱参照 QA を固定: test は video 101+40、SNS 159+35、Web 103+46（answerable+unanswerable）。 |
| 15:00–15:05 | Phase 4 検索 | Qwen3-Embedding-0.6B で 2,194 docs＋1,320 queries を T4 エンコード（31.2s+7.4s、VRAM 5.46GB）→ dense top20 保存。 |
| 15:05–15:10 | Phase 4 教師 | BAAI/bge-reranker-v2-m3 を T4 で 7,217 ペア／406 クエリに実行（28.5s scoring、96.5s ロード込み、VRAM 2.34GB）。教師 top1 は calib .585 / test .573 で既存 C（.915/.978）を上回らず、7 課題すべてで蒸留基準未達 → 蒸留不採用（0 モデル・0 bytes）。 |
| 15:10–15:16 | 評価・補助 | A/B/C/D/E 評価、窓 5s/30s/2m/5m アブレーション、重要情報保持、削除 tombstone、注入隔离 24 ケース、体験会話例（video 40 / SNS 40 / Web 43 ペア）を生成。T4 を 15:16:49 に停止（残高 74.39、消費 0.73 CU、active 0）。 |
| 15:16–15:45 | レポート・検証 | 必須 19 成果物、コード、fixture、prod 非同梱を整理。単体テスト・SHA256SUMS・commit/push・remote HEAD 一致・commit blob SHA 検証を実施。 |

## 完了した検証
- `tests/test_stage15.py`: データ件数、split リーク 0、ベンチマーク最低問数、評価指標整合、削除 0、注入 0 を検証。
- `SHA256SUMS.txt`: リポジトリ同梱ファイルの SHA-256。commit blob と一致確認。
- Colab: 全自セッション停止、`No active sessions found on server.`、残高 74.39 CU（最低 30 CU 以上）、有料 API 0。

## 既知の未達（詳細は FINAL_REPORT.md / FAILURE_CASES.json）
- 重要情報カバレッジ 90% は Web/SNS の弱参照 important-line 定義で未達（動画 1.00、SNS .443、Web .707）。
- 評価はすべてプログラム弱参照。人間評価・実機評価・実 LLM 生成評価は未実施。
- Web test はテンプレート偏り（zh-Hans Wikipedia + docs）、動画は 15 本・最長 6.3 分で 5 分窓がほぼ全内容を覆う。
- 蒸留モデルなし（教師が C を上回る課題なし）、Android 追加モデル 0MB。

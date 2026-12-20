# Engawa Social & Web Understanding — Stage 2（実画面・GPU 教師・選択的知識蒸留）

前回 Stage 1（`research/social-web-understanding`, 固定 `f01dc7c`）の合成評価から、実画面 302 件・GPU 教師モデル（Qwen3-VL-2B/4B・Qwen3-Embedding-0.6B）・実画面ベースの記憶検索・選択的蒸留へ進めた独立研究。有料外部 API は 0 回、実機検証は未実施。

- ブランチ: `research/social-web-understanding-stage2`
- 基点: `f01dc7c269b1e1bef03d98daa989728c4ecbe22e`
- 独立 worktree（他ブランチ・製品コード・他 worktree は未変更）
- 実行日: 2026-12-20（UTC）

## 主要成果物（必須 21）
`FINAL_REPORT.md` / `REAL_SCREEN_DATASET_MANIFEST.json` / `JAPANESE_OCR_REPORT.md` / `MULTILINGUAL_OCR_REPORT.md` / `TEACHER_COMPARISON.csv` / `MODEL_COMPARISON.csv` / `X_REAL_SCREEN_REPORT.md` / `YOUTUBE_REAL_SCREEN_REPORT.md` / `WEB_REAL_SCREEN_REPORT.md` / `MEMORY_RETRIEVAL_REPORT.md` / `DISTILLATION_REPORT.md` / `EXPERIENCE_COMPARISON.md` / `JAPANESE_CONVERSATION_EXAMPLES.md` / `API_COST_REPORT.md` / `ANDROID_INTEGRATION_HANDOFF.md` / `FAILURE_CASES.json` / `PRIVACY_AND_LICENSE_AUDIT.md` / `CU_USAGE.md` / `REPRODUCE.md` / `RESEARCH_STATE.json` / `SHA256SUMS.txt`

## データ・評価
- 実画面 **302 件**: X 公開埋め込み 27・Mastodon 公開投稿 100（X・SNS 計 127）、YouTube 公開視聴ページ 63、Wikipedia 57・arXiv 8・公開 docs 8（Web 73）、未知の公開モバイルサイト 39。4 言語（ja 76 / en 126 / zh-Hant 59 / zh-Hans 41）。train 168 / calib 55 / test 79。URL 重複なし・クロス split 共有 URL 0。
- Wikipedia 57 画面のみ CC BY-SA 4.0 として `fixtures/real_screens_allowed/` に帰属付きで同梱（4.45MB）。その他 245 画面は著作権/規約配慮で画像非同梱とし、URL・SHA-256・DOM 参照・OCR 結果を保存。
- 正解は DOM 可視テキスト・見出し・リンク・領域から独立生成（人間ラベル 0・教師ラベルを正解に不使用）。DOM 行再構成に UI 連結ノイズがあるためプロキシ評価。
- OCR: RapidOCR 1.2.3（旧）、RapidOCR 3.10.1 言語別（japan PP-OCRv4 / chinese_cht PP-OCRv4 / ch PP-OCRv5 / en PP-OCRv5）。旧→新→言語別ルーティングの順に改善（全体 CER .420 → .407 → .377、テスト .359）。日本語は japan モデルで CER .549→.376、行 F1 .385→.674。2x upscale は限界的（CER .376→.371）。
- GPU 教師: Qwen3-VL-2B-Instruct を T4 で全 302 画面に実行（OCR＋画面理解 JSON）。Qwen3-VL-4B-Instruct はテスト 20 画面サブセットのみ実行（VRAM 9.03GB）。8B/ShowUI/UI-TARS/OmniParser は未実行。
- 実画面テスト 79 件の画面理解: C（AX＋OCR＋タイトル/URL ルール）が cat .975 / attr 1.000 / title .899 / grounded .706 / grounded未支持 .254。2B 教師単独は cat .646 / attr .633 / title .532 / grounded .250、4B は 20 件で 2B に対する明確な優位なし。**VLM 単独で既存ルールを置換しない**。
- 記憶検索: BM25 .594 / 文字3gram .632 / hybrid .748（クロス言語 .333）。Qwen3-Embedding-0.6B 教師で Hit@5 **.845**、MRR .747、テスト .80、クロス言語 **.769**。削除 tombstone 適用後戻り 0（未適用なら 190 候補）。小型 reranker は不採用（.723）。
- 選択的蒸留: 教師が校正分割で既存ルールを >1pp 上回る課題のみ採用する方針。2B はカテゴリ・相談必要性のいずれも上回らず、**蒸留モデルは 0 件（0 bytes）**。詳細は `DISTILLATION_REPORT.md`。
- 体験比較: 実画面 55 分タイムライン（シミュレーション）。C は grounded 1.000・再訪 36 回で沈黙・ユーモア 10 回。E 相談は 18 回（すべてテキスト、画像 0）・60h 換算 44.5 円 peak。高負荷上限 120 回/時で 272.1 円、240 回/時で 544.2 円と超過。
- 計算資源: T4 を 12:04–13:36 UTC に使用、消費 **1.96 CU**（pilot 上限 3 CU・総上限 25 CU 内、最終残高 75.77 CU）。全 Colab セッション停止済み・active 0。有料 API 0 回。

## コード構成
- `scripts/harvest_urls.py`, `harvest_youtube.js`, `capture_real_screens.js`: 公開 URL 収集と Edge ヘッドレス実画面キャプチャ
- `scripts/build_real_dataset.py`, `src/stage2_ref.py`, `src/stage2_eval.py`: データセット選抜・分割・独立参照生成・評価器
- `scripts/run_real_eval.py`, `compare_teacher_models.py`, `ocr_hybrid.py`, `eval_memory_embed_gpu.py`: 実画面 OCR/画面理解/教師/記憶埋め込み評価
- `scripts/real_memory.py`, `distill_real.py`, `real_experience_replay.py`, `important_retention_real.py`, `cost_model_real.py`: 記憶検索・蒸留・体験・コスト
- `scripts/colab/`: Colab CPU/GPU 実行スクリプト（OCR 旧/新/upscale、Qwen3-VL 教師、Qwen3-Embedding、launcher）
- `configs/`: GPU 教師実行設定（2B 全画面/パイロット、4B サブセット）
- `scripts/export_real_manifest.py`, `export_stage2_tables.py`, `make_*.py`, `make_sums.py`, `verify_sums.py`: マニフェスト・CSV・レポート・SHA256 生成
- `results/`: 評価 JSON・CSV 元データ・OCR 結果・教師出力・記憶/体験/コスト結果（モデル重み・埋め込みベクトルは非同梱）
- `fixtures/`: 同梱可能な Wikipedia 実画面 57 枚＋`ATTRIBUTION.md`、実画面タイムライン JSON 4 本

## 重要な制約
- すべての数値は実画面プロキシ評価（DOM 参照に UI 連結ノイズあり、ネイティブ Android AX ではない、人間評価なし、タイムラインはシミュレーション）。参照の詳細は各レポートと `FAILURE_CASES.json`。
- X 実フィード・実動画/ASR・Google ML Kit OCR 実測・実機・有料 API・Qwen3-VL-8B 以上は未検証。再現手順は `REPRODUCE.md`。
- 研究完了後の新規研究・追加 GPU セッション・自動有効化は行わない。

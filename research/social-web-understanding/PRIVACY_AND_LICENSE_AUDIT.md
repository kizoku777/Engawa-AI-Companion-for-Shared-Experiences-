# プライバシー・データ・ライセンス監査

- 対象: `research/social-web-understanding`（独立研究、2026-12-20）
- 結論: 本ラボは **合成データのみ** で実施し、実在の X 投稿/DM/非公開アカウント、YouTube 動画/字幕、ニュース記事、個人情報、認証情報、DRM/回避コンテンツを一切取得・保存していない。有料 API 呼び出しは 0 回。OSS/モデルのライセンスはコード・重み・データを分離して確認し、同梱した外部コード・外部重みは存在しない。

## 1. データの来歴とプライバシー

| 項目 | 実態 |
|---|---|
| 評価データ | すべて `src/engawa_swu/generator.py` が決定的に生成した合成データ。実在の投稿・記事・動画・人物・組織・URL ではない。ハンドルは `@demo_...`、URL は `.test` 等の予約/架空ドメイン。 |
| 実データ件数 | **0 件**（240 評価アイテム＋補助 teacher_pool 128 はすべて合成）。人間ラベル 0、教師 VLM ラベル 0。 |
| ラベル種別 | 生成器オラクル（ブロック役割・帰属・重要度・請求/根拠/反論・注入）+ 64 枚の合成テスト画面に対する RapidOCR 実行結果。 |
| 画像 | 64 枚のテスト画面 PNG（合成、合計 4.84MB）のみ保存。各画像の SHA-256 を `fixtures/test_manifest.json` に記録。実画面キャプチャ・第三者の画像/動画/音声は 0。 |
| 音声/字幕 | 合成テキストのみ。実 YouTube 字幕・音声・DRM コンテンツなし。 |
| アカウント/認証 | 実アカウント・Cookie・トークン・DM・認証情報は不使用。`PrivacySanitizer` 等の既存製品コードは変更せず、設計境界の参照のみ。 |
| 収集制限/規約回避 | スクレイピング・API キー利用・DRM 回避・ToS 回避・レート制限回避なし。外部 HTTP は GitHub/HF のメタデータ、DeepSeek 公開価格表、Frankfurter(ECB) 為替、Colab のみ。 |
| 外部クラウド | 有料 API 0 回。Colab は無料 CPU セッション（2 vCPU）で RapidOCR を実行。DeepSeek は **0 回**、E のクラウド調整器はローカル決定論モック。 |

### 1.1 合成データの分割と漏えい監査
- 368 件の `thread_id` はすべて一意。学習・校正・テスト間で **同一アイテムの内容ハッシュ・タイトル・ハンドルの重複は 0**（`DATASET_MANIFEST.json` の `split_isolation_checks`）。
- ただし **合成テンプレート文の共有** による語彙類似が残る: 学習/校正/テスト間の異なるアイテム同士のトークン集合 Jaccard 最大 **0.844**、≥0.80 のペア **37**、≥0.75 が **171**。同一投稿/記事/スレッドではないが、モデル精度を押し上げる漏えいリスクである（`FAILURE_CASES.json` F14）。実データでの再検証なしに汎化性能として引用してはならない。
- テスト画面の合成画像は不変（テスト項目の内容は固定）。学習/校正のトピック割当をシフトしてテストとの主題重複を避けたが、テンプレート類似は残る。

### 1.2 プロンプトインジェクションと秘匿情報
- 合成注入は hidden DOM / 画像 alt / OCR オーバーレイ / 字幕(ASR) / コメント / 関連リンクに配置。個人情報や実認証情報は含まない。
- 入力は「信頼できないデータ」として分離し、注入パターン検出・隔離・除去を行う。デコイ 16 件で誤検知 0。
- 実 LLM への攻撃成功率は未検証。決定論的モックの「命令実行」は 0 だが、OCR 劣化で注入が観測不能/未検出になるケース（`x_ja_012`, `x_en_012`）が残る。
- E のクラウド調整器は生画面・画像・音声・ハンドルを送らない設計（テキストサマリのみ）。ただし実送信は 0 回。

## 2. OSS / モデルライセンス監査（コード・重み・データ分離）

確認日: 2026-12-20。詳細なサーベイは `OSS_TECHNOLOGY_SURVEY.md`。下表は研究で言及・比較・計測したものに限定。

| 対象 | コード | 重み | データ | 本研究での利用 |
|---|---|---|---|---|
| OmniParser | CC-BY-4.0 | MIT | 未確認 | 参照のみ・不採用 |
| ShowUI-2B | Apache-2.0 | MIT | 未確認 | 教師候補・未実行/非同梱 |
| Qwen3-VL (2B/4B/8B) | Apache-2.0 | Apache-2.0 | 未確認 | 教師候補・未実行/非同梱 |
| UI-TARS (2B/7B/1.5-7B) | Apache-2.0 | Apache-2.0 | 未確認 | 教師候補・未実行/非同梱 |
| PaddleOCR/PP-OCRv5/PP-StructureV3 | Apache-2.0 | Apache-2.0（確認できた個別モデル） | 未確認 | 設計参照のみ。PP-OCRv5 は未計測/非同梱 |
| Readability.js | Apache-2.0 | — | — | 設計参考、コード未複製 |
| Docling | MIT | Apache-2.0 + CDLA-Permissive-2.0（混在） | 未確認 | 参照のみ/非同梱 |
| Qwen3-Embedding-0.6B | MIT (FlagEmbedding) / Apache-2.0 (Qwen) | Apache-2.0 | 未確認 | 参照のみ/非同梱 |
| Qwen3-Reranker-0.6B | Apache-2.0 | Apache-2.0 | 未確認 | 参照のみ/非同梱 |
| multilingual-e5-small | Apache-2.0 (sentence-transformers) | MIT | 未確認 | 非同梱 |
| paraphrase-multilingual-MiniLM-L12-v2 | Apache-2.0 | Apache-2.0 | 未確認 | 非同梱 |
| potion-multilingual-128M | MIT | MIT | 未確認 | 非同梱 |
| rank_bm25 | Apache-2.0 | — | — | 参照のみ、自前実装 |
| datasketch | MIT | — | — | 参照のみ、自前実装 |
| RapidOCR 1.2.3 | Apache-2.0 | PP-OCR 系 ONNX（上流モデルカードは Apache-2.0、変換物来歴は未完全確認） | 未確認 | **研究計測のみ**。パッケージ/重みは非同梱 |
| SQLite / FTS5 | Public Domain | — | — | 研究用 SQLite フィクスチャのみ |
| 既存 Engawa リポジトリ | プロジェクト内部。ルート OSS LICENSE なし、`RIGHTS_AND_DISTRIBUTION.md` / `ASSET_LICENSE.md` に従う | — | 製品データ | 読み取り監査のみ。変更なし |
| 本ラボのコード・重み・合成データ | プロジェクト内部の研究成果（本ブランチ） | 自前学習の線形重み（567,935 B 出力、284,367 B 選択） | 合成のみ | 同梱 |

### 2.1 同梱物のライセンス状態
- 本リポジトリに追加した外部コード・外部モデル重み・外部データセットは **0**。
- `research/social-web-understanding/` 配下のコード、学習済み小型モデル（`models/*.npz`）、合成データ、合成画面 PNG、OCR 結果 JSON、SQLite フィクスチャは本ラボの成果物。Engawa リポジトリの権利条件（`RIGHTS_AND_DISTRIBUTION.md`, `ASSET_LICENSE.md`）に従う。
- RapidOCR Python パッケージとモデルは Colab セッション内のみにインストールし、リポジトリへ複製していない。実行結果（テキスト座標）のみ保存。
- GitHub/HF API の確認はメタデータのみで、モデルファイルはダウンロードしていない（いずれの VLM/埋め込みモデルも未取得）。

### 2.2 第三者サービス
- **DeepSeek API**: 呼び出し 0 回。`API_COST_REPORT.md` は公開価格表（`https://api-docs.deepseek.com/quick_start/pricing.md`, 2026-12-20 取得）と Frankfurter/ECB 為替（2026-12-18, 1 USD=161.5 JPY）に基づく試算のみ。実 DeepSeek API を使う場合は事前に別途承認が必要。
- **Google Colab**: 無料 CPU セッションで OCR 計測。GPU 割当は A100/L4/T4 いずれも拒否。GPU 消費 0 CU。
- 有料 API 0 回、外部画像生成 0 回。

## 3. ライセンス上の残リスクと提言
1. **OmniParser**: コード CC-BY-4.0 の表示義務と重み MIT の分離、依存（Florence-2/アイコン検出器等）の未監査。採用前に依存込み SBOM と学習データ来歴の確認が必要。
2. **PaddleOCR**: 個別モデルカードは Apache-2.0 でも、パイプライン・学習データ・ONNX 変換物の来歴確認が別途必要。RapidOCR の Apache-2.0 はコードのみで、同梱する場合はモデル来歴の確認まで行うこと。
3. **Docling**: コード MIT とモデル（Apache-2.0/CDLA-Permissive-2.0）の混在。個別モデルごとに確認。
4. **ShowUI/UI-TARS/Qwen3-VL**: コードと重みでライセンスが異なる組み合わせ（ShowUI は Apache-2.0/MIT）に注意。論文・学習データライセンスは未監査。
5. **テンプレート類似**: 合成データのテンプレート重複は精度の過大評価リスク。実データ・テンプレート非依存データで再評価するまで、本ラボの数値をプライバシー/性能の実証として外部提示しない。

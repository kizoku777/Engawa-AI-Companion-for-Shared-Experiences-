# ライセンス監査（Stage 14）

- 監査日: 2026-12-20。ライセンス情報は Hugging Face API（`cardData.license`）・GitHub REST API（`license.spdx_id`）・各プロジェクト文書で確認。
  研究記録であり法的意見ではない。最終判断は別途レビューが必要。
- 有料 API 呼び出し: **0 回**。生の Web ページ HTML・スクリーンショット・YouTube 字幕本文・Commons 画像は **リポジトリにコミットしていない**
  （ephemeral temp のみ）。リポジトリに保存するのはマニフェスト・ハッシュ・派生特徴・評価結果・教師の生成テキスト出力。

## 1. モデル・ツール

| モデル／ツール | 用途 | コードライセンス | 重み・データライセンス | 確認方法 | 備考 |
|---|---|---|---|---|---|
| `Qwen/Qwen3-VL-2B-Instruct`（2.13B） | VLM 教師（画面構造・SNS・サムネイル・字幕帰属） | — | **apache-2.0** | HF API | Stage 13/indep に加え Stage 14 でも実行済み（T4 fp16, 202 項目, 481.6 s） |
| `Qwen/Qwen3-VL-4B-Instruct`（4.44B） | VLM 教師 | — | **apache-2.0** | HF API | Stage 14 で実行済み（T4 fp16, 202 項目, 618.2 s, VRAM peak 9.59 GB） |
| `Qwen/Qwen3-VL-8B-Instruct`（8.77B） | VLM 教師（リソースに余裕がある場合） | — | **apache-2.0** | HF API | Stage 14 では未実行（T4 15.6GB では fp16 重みが収まらない; 4bit または L4/A100 が必要） |
| `Qwen/Qwen3-VL-32B-Instruct`（33.36B） | 参考（未使用） | — | apache-2.0 | HF API | 予算・VRAM の都合で未実行 |
| `facebook/dinov2-small`（22.1M） | 画面埋め込み（CPU 実行） | — | **apache-2.0** | HF API | 埋め込み特徴を `results/` に保存 |
| RapidOCR (`rapidocr_onnxruntime`) | 多言語 OCR ベースライン（Colab CPU で 184 画像実行済み） | **apache-2.0**（RapidOCR リポジトリ） | PaddleOCR PP-OCR ONNX モデルは PaddlePaddle モデルカード上 apache-2.0（ONNX 変換物の由来は未独立検証） | GitHub API / HF | 研究計測のみ。製品には既存 ML Kit OCR を維持し、RapidOCR は同梱しない |
| tesseract.js 5.1.1 + tessdata | ローカル CPU OCR ベースライン | **Apache-2.0** | tessdata Apache-2.0 | プロジェクト文書 | 研究専用（ephemeral インストール）、製品非同梱 |
| PaddleOCR PP-OCRv5 / PP-StructureV3 | 比較対象（直接実行は未実施、RapidOCR を代理として使用） | apache-2.0 | apache-2.0（PaddleOCR モデルカード） | GitHub API / HF | 参照のみ |
| 既存 Google ML Kit OCR（`text-recognition-japanese/chinese` 16.0.1） | 既存オンデバイス OCR 基準 | **proprietary**（Google Play services） | — | `engawa/app/build.gradle` | 購入・再配布不可。既存利用を維持（本研究ではオフデバイスで実行不能のため OCR+レイアウト代理で比較） |
| `intfloat/multilingual-e5-small`（118M） | 旧研究の検索ベースライン | — | MIT | HF API | Stage 14 では新規使用しない（prior 参照） |
| Sentence Transformers / BM25 / SimHash / MinHash | 参照アルゴリズム | Apache-2.0 / アルゴリズム | — | 既存調査 | 参照のみ、実装は自前 |
| DeepSeek V4.1 Flash API | 下流の会話・画像理解（**0 回呼び出し**） | 商用 API | — | 公式価格ページ 2026-12-20 | 料金は試算のみ |

## 2. データ

| データ | 出典・条件 | ライセンス／利用条件 | リポジトリでの扱い |
|---|---|---|---|
| Web 公開ページ 74（train_wiki 31, eval_web 33, eval_unknown 10） | 公開 URL をヘッドレス Edge で通常取得（ログイン・制限回避なし）。旧 35（b38293d）+ 新 39 | Wikipedia/Wikibooks/Wikinews は CC BY-SA 4.0（Wikinews CC BY 2.5）。その他サイトは各サイトの著作権・利用規約 | 生 PNG・DOM HTML は ephemeral のみ。マニフェスト・SHA256・派生指標のみ保存。文書内でページ内容を引用する場合は短い事実に留め出典 URL を併記 |
| YouTube 公開メタデータ・サムネイル 74・公開字幕 18 | 公開検索結果・oEmbed・公開サムネイル・`youtube-transcript-api`（公開字幕のみ、`IpBlocked`/`TranscriptsDisabled` はそのまま記録） | YouTube 利用規約・各権利者 | 生サムネイル・字幕本文は ephemeral のみ。動画 ID・タイトル・チャンネル名・統計・派生指標のみ保存。字幕本文の転記はプロンプト（評価用抜粋）と教師の生成出力に限る |
| Wikimedia Commons SNS スクリーンショット 43 | MediaWiki API（公開検索、ライセンスフィルタ通過分のみ） | Public domain 22 / CC BY-SA 4.0 12 / CC BY 4.0 5 / CC BY 3.0 3 / CC0 1 | 画像は ephemeral のみ。タイトル・ライセンス・作者・URL・ハッシュのみ保存。内容の転記・再配布はしない（投稿者テキストの権利は別途） |
| 合成 SNS 画面 44（既知 24 + 未知 20） | 著者作 HTML・架空アカウント・架空テキスト | プロジェクト内（著者作） | 画像は ephemeral、HTML ハッシュ・ラベル・評価結果のみ保存 |
| 旧研究的資産（f01dc7c / b38293d / 1fe6578） | `inputs/prior/` に参照コピー（1.26MB） | 各研究のライセンスに従う | 出典・SHA を `inputs/prior/STAGE14_PRIOR_MANIFEST.json` に記録 |

## 3. プライバシー・安全
- ログイン・認証制限・DRM・取得制限の回避は行っていない。私的アカウント・DM・認証情報は不使用。
- 個人データ・機密画面・生の閲覧履歴はリポジトリに保存しない。合成画面は架空アカウントのみ。
- 有料 API 0 回。DeepSeek への送信設計は既存の `CloudConsent` と「画面は信頼できない参考データ」原則を維持。

## 4. 残るリスク
- 公開ページ・YouTube・Commons の内容は各権利者の権利を保持する。研究目的の派生的利用に留め、再配布・商用利用は別途確認が必要。
- RapidOCR の ONNX モデル変換物のライセンス由来は未独立検証（上流 PaddleOCR は Apache-2.0）。製品同梱はしない。
- ライセンスは変更されうる。製品化前に再確認すること。

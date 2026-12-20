# ライセンス・プライバシー監査（Stage 15）

## 1. データの出所・ライセンス
| データ | 件数・規模 | 出所 | ライセンス/条件 | リポジトリ保存 |
|---|---|---|---|---|
| 公開 NASA 動画（Archive.org） | 15 本（43.1 分、ASR 4,387 語、334 セグメント、75 キーフレーム） | Archive.org NASA コレクション（`data/video_download_manifest.json` に URL、`data/source_manifest.json` にライセンス記録） | Public Domain Mark 1.0 9 本、CC0 1.0 5 本、publicdomain 1 本。一部は NASA 公式 YouTube 由来の公共領域素材 | **raw 動画/音声/フレームは非同梱**（一時領域のみ）。メタデータ・ASR・VLM キャプション・フレーム差分のみ `data/video_corpus.json` に保存。ダウンロード候補 26 本のうち無音等 11 本は未使用・破棄。 |
| Stage 2 実画面 SNS 127 件 | X 公開埋め込み 27 + Mastodon 公開投稿 100 | `research/social-web-understanding-stage2` commit `57f0497`（元取得は公開ページの正規ブラウザ閲覧、ログインなし） | X/Mastodon の各規約・投稿者著作権。画像は Stage 2 でも非同梱 | 画像なし。派生テキスト（帰属、可視行、OCR 行）のみ `data/sns_corpus.json` に保存。研究目的の引用・検証用であり、再配布時は権利確認が必要。 |
| Stage 2 実画面 Web 73 ページ | Wikipedia 57（ja 15/en 15/zh-Hans 15/zh-Hant 12）、arXiv 8、docs 8 | 同上。Wikipedia は CC BY-SA 4.0、arXiv/docs は各ページの条件 | Wikipedia 由来の参照テキストは **CC BY-SA 4.0**。URL・タイトルを保持し、改変しない参照抜粋として保存。arXiv/docs は各権利者・サイト条件 | 画像なし。参照テキスト・見出し・URL のみ `data/web_corpus.json` に保存。Wikipedia 由来部分の再配布時は CC BY-SA 4.0 の帰属・同一条件ライセンスに従う。 |
| Stage 2 参照・OCR 結果 | SNS/Web の可視行・帰属・重要行 | Stage 2 の DOM 由来参照・RapidOCR 3.10 言語別 | Stage 2 のプライバシー/ライセンス監査を継承 | 派生 JSON のみ。画像・DOM 生データは同梱しない。 |
| Stage 14 研究 | 参照のみ | `research/stage14-practical-mobile-screen` commit `0360803` | 参照のみ | ファイル・画像・重みはコピーしていない。 |
| Stage 9 / Stage 8 / psm-gpu 参照 | 参照のみ | 各研究ブランチ | 参照のみ | コード・重み・データはコピーしていない。 |

- すべてのデータは公開ページ・公共領域/CC0 動画のみ。ログイン・私的アカウント・DM・認証情報・有料壁・DRM・規約回避・スクレイピング制限回避は行っていない。
- 公開投稿には表示名・ハンドル・本文が含まれる。研究用の派生 fixture として保存し、個人のプロファイリング・連絡・非公開情報の取得は行っていない。raw メディアは非同梱。
- Stage 15 の参照・QA ラベルは programmatic weak reference で、人間ラベル・教師ラベルを正解にしていない（教師ラベルは BGE rerank の採点・蒸留判定のみに使用し、蒸留不採用）。Wikipedia 等の参照テキストの著作権は各権利者に帰属する。

## 2. モデル・ツールのライセンス
| モデル/ツール | バージョン/規模 | ライセンス | 実行・保存 |
|---|---|---|---|
| `Qwen/Qwen3-VL-2B-Instruct` | 2.13B, fp16 | Apache-2.0（HF model card） | Colab T4 のみ。重み・出力キャプションの一部を data に保存（弱参照）。重み非同梱。 |
| `Qwen/Qwen3-Embedding-0.6B` | 595.78M, fp16 | Apache-2.0 | Colab T4 のみ。埋め込みベクトルは非同梱、top-k 検索スコア JSON のみ保存。 |
| `BAAI/bge-reranker-v2-m3` | 568M, fp16 | Apache-2.0（HF model card） | Colab T4 のみ。スコア JSON のみ保存、重み非同梱。蒸留不採用。 |
| `openai/whisper-small.en`（faster-whisper CTranslate2） | small.en, fp16 | HF model card Apache-2.0 / OpenAI Whisper code MIT / faster-whisper MIT / CTranslate2 MIT | Colab T4 のみ。ASR テキストを data に保存。重み非同梱。 |
| `FunAudioLLM/SenseVoiceSmall` | 未実行 | コード MIT、モデル重み FunASR MODEL_LICENSE（利用条件確認要） | 未実行・未保存。Stage 8/9 の参照のみ。 |
| `transformers`, `torch`, `numpy`, `Pillow`, `imageio-ffmpeg`, `faster-whisper` | 実行環境 | 各 OSS ライセンス（Apache-2.0 / BSD / MIT 等） | コード・重みは非同梱。 |
| DeepSeek API その他有料 API | **0 回** | 利用なし | 課金・送信なし。 |

- モデル重み・学習データ来歴の完全監査は行っていない。公開モデルのカード記載ライセンスを記録し、研究利用の範囲で実行した。商用製品への組み込み時は別途法務確認が必要。
- 自前コードはプロジェクト内部の研究コード。外部コードのコピーは行っていない（Stage 2/9 の設計参照のみ）。

## 3. プライバシー・セキュリティ
- 実ユーザー・私的アカウント・DM・位置情報・認証情報は取得していない。NASA 公共動画の音声・映像のみ。
- プロンプト注入は合成 24 ケース（不活性マーカー文字列）で検証し、実コマンド実行は一切なし。実ページの攻撃成功率、実 LLM への注入耐性は未検証。
- 公開コーパスの一部に公開アカウントのハンドル・表示名が含まれる。fixture を外部共有する場合は公開情報のみであることを再確認し、私的情報の混入がないか再監査すること。
- 有料 API 0 回、外部への生データ送信なし（Colab のモデルダウンロードのみ）。

## 4. 残リスク・注意
1. Wikipedia 由来の参照テキスト（CC BY-SA 4.0）と公開 SNS 投稿の引用を含むため、再配布時は帰属・同一条件・引用範囲の確認が必要。
2. raw 動画・音声・画像は非同梱のため、第三者が `data/video_corpus.json` の ASR/キャプションだけでは元映像の視覚内容を完全再現できない。`video_download_manifest.json` の URL から再取得する必要があり、削除・変更・地域制限で失敗し得る。
3. 公開 VLM/埋め込み/reranker の学習データ来歴は未監査。研究目的の利用に留め、再配布・商用利用はモデルカードと法務確認に従う。
4. 評価ラベルはプログラム弱参照で、人間の同意・人間評価ではない。会話例・教師キャプション・ASR は誤りを含み得る。

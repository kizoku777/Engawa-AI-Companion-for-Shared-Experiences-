# プライバシー・ライセンス監査（Phase 1/9・最終）

## 1. データ取得の範囲（プライバシー）

| データ | 取得方法 | ログイン | 保存場所 | リポジトリへの保存 |
|---|---|---|---|---|
| 公開 Web 35 ページ（Wikipedia/ニュース/技術文書/Q&A/GitHub/電子書籍/未知サイト） | ヘッドレス Edge で公開アクセス（通常の閲覧と同等、`robots`・制限回避なし） | なし | `%TEMP%/opencode/sweb-data/web, dom_raw`（ephemeral） | **なし**（ハッシュ・ページ ID・派生指標のみ） |
| 公開 YouTube 34 本のメタデータ・サムネイル・公開字幕 18 本 | 公開検索結果・公開 oEmbed・公開サムネイル URL・`youtube-transcript-api`（公開字幕エンドポイント） | なし | `%TEMP%/opencode/sweb-data/yt`（ephemeral） | **なし**（動画 ID・タイトル・チャンネル名・統計・ハッシュのみ。字幕本文は保存しない） |
| Wikimedia Commons の SNS スクリーンショット 31 枚 | MediaWiki API（公開検索 + ライセンスフィルタ） | なし | `%TEMP%/opencode/sweb-data/sns`（ephemeral） | **なし**（Commons タイトル・ライセンス・作者・URL・ハッシュのみ） |
| 合成 X 画面 24 枚 | 著者作 HTML を Edge で撮影。架空アカウント・架空テキスト | — | `%TEMP%/opencode/sweb-data/synthetic`（ephemeral） | **なし**（ラベル・ハッシュのみ） |

- 私的アカウント・DM・認証情報・ログイン制限・DRM・取得制限の回避は **一切行っていない**。
- 実在人物の投稿内容の本文をリポジトリに転記していない（Commons 画像の内容要約も行っていない）。
- スクレイピングは「公開ページの通常の HTTP 取得」に限定（YouTube は検索結果 HTML の videoId 抽出、字幕は公開エンドポイント。
  `IpBlocked`/`TranscriptsDisabled` はそのまま記録し、回避しなかった）。
- 取得時刻: 2026-12-20 JST。生データは作業終了時に OS の一時領域として破棄可能。

## 2. ライセンス監査（ツール・モデル）

ライセンスは 2026-12-20 に Hugging Face API（`cardData.license`）・GitHub REST API（`license.spdx_id`）・公式ドキュメントで確認。
「確認した時点の情報」であり法的意見ではない。

| モデル / ツール | コード | 重み・データ | 確認方法 | 備考 |
|---|---|---|---|---|
| Qwen3-VL-2B/4B/8B/32B-Instruct | — | **apache-2.0** | HF API | 教師候補。**未実行** |
| Qwen3-Embedding-0.6B/4B / Qwen3-Reranker-0.6B | — | **apache-2.0** | HF API | 未実行 |
| ShowUI-2B | apache-2.0（GitHub） | mit（HF cardData） | GitHub/HF API | 不採用（操作エージェント） |
| UI-TARS-2B-SFT / 1.5-7B | apache-2.0（GitHub、アーカイブ済み） | apache-2.0 | GitHub/HF API | 不採用 |
| microsoft/OmniParser | **CC-BY-4.0**（GitHub API） | **mit**（HF `OmniParser-v2.0`、README に 2026/7 以降 MIT と記載） | GitHub/HF/検索 | コードと重みでライセンスが異なるため混同注意。参照のみ |
| PaddleOCR / PaddleX（PP-OCRv5, PP-StructureV3） | **apache-2.0** | apache-2.0 | GitHub API | 未実行（参照） |
| Google ML Kit Text Recognition v2 | **proprietary**（Play services） | — | アプリ `build.gradle` | 既存利用を維持。再配布不可 |
| Mozilla Readability | **apache-2.0** | — | GitHub API | コードのみ。採用候補 |
| Trafilatura | **apache-2.0** | — | GitHub API | 参照 |
| Docling | **mit** | モデル個別（Granite-Docling-258M は apache-2.0） | GitHub/HF API | 参照 |
| sentence-transformers | **apache-2.0** | モデル個別 | GitHub API | ライブラリ参照 |
| intfloat/multilingual-e5-small | — | **mit** | HF API | 本 Stage で実行（CPU） |
| paraphrase-multilingual-MiniLM-L12-v2 | — | apache-2.0 | HF API | 未使用 |
| BAAI/bge-m3 | — | mit | HF API | 未使用 |
| rank_bm25 | **apache-2.0** | — | GitHub API | アルゴリズム移植（Python 実装は自作） |
| datasketch（MinHash） | **mit** | — | GitHub API | アルゴリズム参照（SimHash は自作） |
| Silero VAD v5 | **mit** | mit | GitHub API | 既存利用を維持 |
| SenseVoiceSmall | **apache-2.0**（sherpa-onnx 経由） | **other**（FunAudioLLM カスタム） | HF API | 既存 Engawa のバンドル済みを維持（新規再配布なし） |
| YAMNet | apache-2.0 | apache-2.0（AudioSet オントロジー CC-BY 4.0） | 既存調査 | 既存利用を維持 |
| tesseract.js 5.1.1 | **Apache-2.0** | 学習データ（tessdata）は Apache-2.0 | npm/プロジェクト | 研究用に一時ディレクトリへ導入。製品非同梱 |
| Microsoft Edge（ヘッドレス） | proprietary（OS 既存） | — | — | 研究の撮影に使用するのみ |
| DeepSeek V4.1 Flash API | 商用 API | — | 公式価格ページ | **0 回呼び出し**。試算のみ |

## 3. データのライセンス・引用

| データ | ライセンス / 条件 | 本リポジトリでの扱い |
|---|---|---|
| Wikipedia / Wikibooks / Wikinews / Wikidata | CC BY-SA 4.0（Wikinews は CC BY 2.5、Wikidata は CC0） | 生テキスト・画像はコミットせず、出典 URL と派生統計のみ。文書内で言及する場合は出典を明記 |
| その他公開 Web ページ（ニュース・技術文書・Q&A 等） | 各サイトの著作権・利用規約 | 生テキスト・画像はコミットしない。取得 URL・ハッシュ・集計のみ |
| YouTube メタデータ・サムネイル・字幕 | YouTube 利用規約・各権利者 | 生のサムネイル・字幕本文はコミットしない。動画 ID・タイトル・チャンネル名・統計のみ（研究目的の言及） |
| Wikimedia Commons の SNS スクリーンショット | Public domain / CC0 / CC BY / CC BY-SA（31 枚: PD 19, CC BY-SA 4.0 8, CC BY 3.0 2, CC BY 4.0 1, CC0 1） | 画像はコミットせず、タイトル・ライセンス・作者・URL・ハッシュのみ。 Commons のアップロードライセンスは投稿内容（第三者テキスト）の権利を保証しないため、内容の再配布・転記はしない |
| 合成 X 画面 24 枚 | 著者作（プロジェクト内） | 画像はコミットしない。HTML テンプレートとラベル・ハッシュのみ |

## 4. 既存契約・ポリシーとの整合

- `RIGHTS_AND_DISTRIBUTION.md`: 「opt-in screen/audio capture、Android の保護サーフェスとアプリ制限を尊重、DRM 回避せず、
  著作権のある映像・文字起こし・音声を再配布しない」→ 本研究は生データを **リポジトリに一切コミットしていない**。
- `ASSET_LICENSE.md`: キャラクター素材・背景素材には触れていない。
- Phase 15 削除・同意契約: 変更していない。広告・プロモーションを記憶に残さない設計を提案。
- 既存 Engawa の `Prompts.java` L19 の untrusted 扱いを維持。

## 5. 残るリスク・未確認事項

- ライセンスは API メタデータ依存で、権利者による変更・モデルカードと実態の相違の可能性がある。製品化前に再確認が必要。
- Commons の PD/CC 表示はアップロード者の申告に基づく。第三者コンテンツの権利は保証されない。
- DeepSeek の価格・条件は変更されうる（2026-12-20 時点の公式ページを引用）。
- 法的意見ではなく、コンプライアンスの最終判断は別途レビューが必要。

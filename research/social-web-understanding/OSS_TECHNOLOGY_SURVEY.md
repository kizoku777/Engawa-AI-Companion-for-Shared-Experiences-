# OSS・公開モデル・既存研究サーベイ（Phase 0）

- 実施日: 2026-12-20 (UTC)
- 対象ブランチ: `research/social-web-understanding`（独立研究 worktree）
- 調査方法: GitHub REST API（`license.spdx_id`、README/LICENSE 本文）、Hugging Face Model API（`license:*` タグ、`safetensors.total`）、公開論文・公式 README の読み取り。有料 API・モデル重みの大規模ダウンロード・実データ取得は **0 回**。ライセンスは機械可読メタデータと配布文書の確認であり、法務判断ではない。
- 表記: **A**=直接利用/採用候補、**B**=教師・オフライン参照（端末非同梱）、**C**=アルゴリズム/設計のみ参考（コード・重みは持ち込まない）、**D**=不採用（容量・ライセンス・依存・精度・実行不能）。
- 重要な区別: **コード・重み・データ**を個別に記載。モデルカードのライセンスと学習データのライセンスは別物であり、本調査では学習データを取得・利用していない。RapidOCR は本ラボの OCR 計測にのみ使用した。

## 1. 総括表

| 技術 | コードライセンス（確認） | 重みライセンス（確認） | 学習データ | 規模 | 区分 | 本研究での扱い・理由 |
|---|---|---|---|---|---|---|
| OmniParser (microsoft) | **CC-BY-4.0**（GitHub API / LICENSE） | **MIT**（HF `microsoft/OmniParser-v2.0`） | 未確認・未利用 | 複合（Florence-2 + アイコン検出器等、合計サイズ未確認） | **D** | コードが CC-BY 表示義務、重みは MIT で条件が分離。複合パイプラインで依存ライセンス未監査、端末 10MB 予算に不適、GPU 未割当で未実行。採用しない。 |
| ShowUI-2B (showlab) | **Apache-2.0**（GitHub API） | **MIT**（HF `showlab/ShowUI-2B`） | 未確認・未利用 | 2B 級（HF safetensors 合計は未公開） | **B** | コードと重みでライセンスが異なる。オフライン教師候補。GPU 割当拒否のため未実行、非同梱。 |
| Qwen3-VL (2B/4B/8B Instruct) | **Apache-2.0**（GitHub API） | **Apache-2.0**（HF 3 モデルとも） | 未確認・未利用 | 2B=2,127,532,032 / 4B=4,437,815,808 / 8B=8,767,123,696 params | **B** | オフライン大規模教師の第一候補。bf16 で約 4.3/8.9/17.5GB。端末・10MB 予算外。GPU 未割当で比較未実施。 |
| UI-TARS (ByteDance) | **Apache-2.0**（GitHub API） | **Apache-2.0**（HF 2B-SFT/7B-SFT/1.5-7B） | 未確認・未利用 | 2B=2,442,359,296 / 7B=8,291,375,616 / 1.5-7B=8,292,166,656 params | **B** | GUI エージェント教師候補。約 4.9/16.6GB bf16。GPU 未割当で未実行、非同梱。 |
| PaddleOCR / PP-OCRv5 / PP-StructureV3 | **Apache-2.0**（GitHub API、README 明記） | **Apache-2.0**（HF `PP-OCRv5_mobile_det/rec`, `PP-OCRv5_server_det/rec`, `PP-DocLayoutV3`, `PP-OCRv6_*`, `PP-Chart2Table`, `PP-FormulaNet_*` 等のタグ確認） | 未確認・未利用 | モバイル〜サーバー級の複数モデル。HF API は参数量を返さず、個別重みサイズ未計測 | **C**（レイアウト/OCR 設計参考。PP-StructureV3 は B 相当のオフライン参照だが未実行） | PP-StructureV3 は単一 HF モデルカードではなく（HF API 401）、複数コンポーネントの複合。各モデルカードの Apache-2.0 は確認したが、パイプライン全体の同梱は未検証。**本ラボの実 OCR は RapidOCR 1.2.3（PP-OCR ONNX 系）であり PP-OCRv5 を計測したものではない**。Android では既存 ML Kit OCR を再利用し、PP-OCRv5 は置換候補として別途評価。 |
| Readability.js (Mozilla) | **Apache-2.0**（GitHub API） | なし | なし | 小規模 JS | **C** | 本文/広告/ナビ分離の設計参考。JS は同梱せず、DOM 記事コンテナ抽出ヒューリスティックを自前 Python で実装。 |
| Docling | **MIT**（GitHub API、README） | 複数: **Apache-2.0** と **CDLA-Permissive-2.0**（HF `ds4sd/docling-models` タグ） | 未確認・未利用 | Python パイプライン＋複数モデル。未計測 | **B**（オフライン参照） | コードは MIT だが個別モデルのライセンスが混在し、README も「個別モデルのライセンスを参照」と明記。重量級のため非同梱、未実行。 |
| Qwen3-Embedding-0.6B | **Apache-2.0**（HF）/ FlagEmbedding リポジトリは **MIT** | **Apache-2.0** | 未確認・未利用 | 595,776,512 params（bf16 約 1.19GB） | **B** | オフライン多言語検索・教師候補。10MB 予算外で非同梱。本ラボの文字 n-gram+BM25 の多言語リンク限界を補う候補。 |
| Qwen3-Reranker-0.6B | **Apache-2.0** | **Apache-2.0** | 未確認・未利用 | 595,776,512 params（bf16 約 1.19GB） | **B** | 同上。端末では既存 Stage 3 `LightweightReranker` を再利用し、大規模 reranker は非同梱・未実行。 |
| 軽量 Sentence Transformer 群 | `sentence-transformers` **Apache-2.0** | `intfloat/multilingual-e5-small` **MIT**（117,654,272 params）、`sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` **Apache-2.0**（同 117.65M）、`minishlab/potion-multilingual-128M` **MIT**（128,090,368 params） | 未確認・未利用 | 117–128M（fp16 約 235MB、potion は dtype により約 128–512MB） | **D**（端末同梱は不採用）/ 参照のみ | いずれも 10MB 目標を大きく超える。本ラボでは重みをダウンロードせず、検索・リンクは BM25＋文字 3-gram で実施。 |
| BM25 | アルゴリズム（著作権対象外） | なし | なし | — | **A/C** | 自前実装（`knowledge.py`）。参照実装 `dorianbrown/rank_bm25` は **Apache-2.0**（GitHub API）だがコード未複製。既存 Stage 3 の BM25 も再利用方針。 |
| SimHash / MinHash | アルゴリズム（Charikar 2002 / Broder 1997） | なし | なし | — | **A/C** | 自前実装（`textutil.py`）。`ekzhu/datasketch` は **MIT** 確認、コード未複製。重複抑止・ストリーム再同定に使用。 |
| SQLite / FTS5 | SQLite 本体は Public Domain（SQLite 公式） | なし | なし | 組込 | **A（研究フィクスチャのみ）** | Python 3.15 同梱 SQLite 3.53.4 の FTS5 を削除監査の保存先に使用。製品では既存 Stage 3 Java 検索/保存を再利用し、再実装しない。 |
| RapidOCR 1.2.3（実 OCR 計測） | **Apache-2.0**（GitHub `RapidAI/RapidOCR`） | PP-OCR 系 ONNX モデル。PaddlePaddle の PP-OCR モデルカードは Apache-2.0 だが、**ONNX 変換物の来歴・個別ライセンスは未完全確認** | 未確認・未利用 | デフォルト ONNX モデル群（未同梱） | **C（計測専用・非同梱）** | Colab CPU で 64 枚の合成テスト画面を OCR。コード/重みはリポジトリに同梱していない。結果は `results/ocr_rapidocr_results.json`。 |
| 既存 Engawa Stage 3 検索/記憶 | プロジェクト内部（独立 worktree のルートに OSS LICENSE なし。`RIGHTS_AND_DISTRIBUTION.md` / `ASSET_LICENSE.md` が権利条件を規定） | 同一 | 製品データ | Java | **A（既存再利用）** | `engawa/app/src/main/java/dev/engawa/episodic/*` を読み取り監査。BM25/vector/RRF/compact store/LightweightReranker を再実装しない。 | 
| 既存 Android 知覚（ML Kit OCR / SenseVoiceSmall / Silero VAD / YAMNet 等） | 既存製品の依存・権利監査に従う（本ラボでは再監査・再実装しない） | 既存製品に同じ | 製品データ | 既存 | **A（既存再利用）** | `RuntimeBudget`, `PerceptionIntegration`, `SpontaneousSpeechGate`, `SpontaneousSpeechIntegration`, `TruthMaintenanceLayer`, `OccAppraisal`, `PrivacySanitizer` 等の役割境界のみ確認。詳細は `PRIVACY_AND_LICENSE_AUDIT.md` と `ANDROID_INTEGRATION_HANDOFF.md`。 |

## 2. 技術別の詳細と採否理由

### 2.1 OmniParser（D）
- 確認: GitHub `microsoft/OmniParser` は `CC-BY-4.0`、HF `microsoft/OmniParser-v2.0` は `MIT`。README は `master` ブランチ。ルートに `LICENSE`（CC-BY-4.0 本文）。
- 研究上の意義: 画面を「アイコン検出＋キャプション＋OCR」に分解する pure-vision 画素解析の参照。
- 不採用理由: (1) コードと重みで表示義務が異なる、(2) Florence-2 やアイコン検出器等の依存ライセンス・学習データ来歴が未監査、(3) 複合モデルで端末 10MB 予算に収まらない、(4) GPU 未割当で精度再現不能。将来採用する場合もコード/重み/依存/データの 4 層監査が必要。
- 本ラボの代替: 幾何＋AX/DOM の軽量レイアウト解析と文字ベースの OCR レイアウト（`OCR_AND_LAYOUT_REPORT.md`）。

### 2.2 ShowUI-2B（B）
- 確認: GitHub `showlab/ShowUI` は Apache-2.0、HF `showlab/ShowUI-2B` は MIT。
- 研究上の意義: GUI 視覚言語アクションの end-to-end モデル。画面理解の教師候補だが端末実行は非現実的（2B 級、bf16 約 4GB）。
- 扱い: 教師比較 CSV に「GPU 不在で未実行」として明記。蒸留教師に使う場合もコード(Apache)と重み(MIT)の条件差を保持。

### 2.3 Qwen3-VL / UI-TARS（B）
- 確認: `QwenLM/Qwen3-VL` Apache-2.0、HF `Qwen/Qwen3-VL-{2B,4B,8B}-Instruct` は Apache-2.0、params は 2,127,532,032 / 4,437,815,808 / 8,767,123,696。`bytedance/UI-TARS` Apache-2.0、HF `ByteDance-Seed/UI-TARS-2B-SFT`（2,442,359,296）、`UI-TARS-7B-SFT`（8,291,375,616）、`UI-TARS-1.5-7B`（8,292,166,656）は Apache-2.0。
- 研究上の意義: 画面スクショ→構造化理解の高性能教師。教師が軽量学生に優位なら蒸留する計画だった。
- 実行状況: 2026-12-20 07:19 UTC に A100/L4/T4 を試行し全て `Allocation refused (precondition failed)`（他セッション `engawa-s10.6-lead` L4 稼働中）。08:24 UTC に L4/T4 を再試行したが他セッション `engawa-s13-lead` T4 稼働中で拒否。A100 試行は割当完了前にタイムアウト。GPU 消費 0 CU。よって実 VLM 教師の精度・蒸留は未検証。

### 2.4 PaddleOCR / PP-OCRv5 / PP-StructureV3（C / B参照）
- 確認: `PaddlePaddle/PaddleOCR` Apache-2.0、README に Apache 2.0 明記。HF の PP-OCRv5 mobile/server det/rec、PP-DocLayoutV3、PP-OCRv6 系、PP-Chart2Table、PP-FormulaNet 系の多数が `license:apache-2.0` タグ。
- 注意: PP-StructureV3 は単一 HF モデルではなくパイプライン。HF API で `PaddlePaddle/PP-StructureV3` は 401。個別モデルカードの確認に留まる。PP-OCR 学習データのライセンスは別途確認が必要で、本ラボはデータを利用していない。
- 本ラボとの関係: 実 OCR は RapidOCR 1.2.3 のデフォルト ONNX（PP-OCR 系）で、**PP-OCRv5 ではない**。したがって本ラボの日本語 CER 16.6% 等の数値を PP-OCRv5 の性能として引用してはならない。Android では既存 ML Kit OCR を再利用し、PP-OCRv5 は置換候補の別評価とする。

### 2.5 Readability.js / Docling（C / B）
- Readability: `mozilla/readability` Apache-2.0。DOM の本文コンテナ・ナビ/広告/関連記事の分離というアルゴリズムだけを参考にし、JS は実行・同梱していない。本ラボの DOM 経路は `<article>` 抽出＋段落分類で実装。
- Docling: コード MIT、HF `ds4sd/docling-models` は Apache-2.0 と CDLA-Permissive-2.0 の混在。README も個別モデルライセンス参照を明記。学術論文は arXiv:2408.09869。PDF/文書レイアウトのオフライン参照であり、端末同梱はしない。

### 2.6 Embedding / Reranker / 軽量文埋め込み（B/D）
- `Qwen/Qwen3-Embedding-0.6B` と `Qwen/Qwen3-Reranker-0.6B` は Apache-2.0、各 595,776,512 params（bf16 約 1.19GB）。オフライン多言語検索・教師の有力候補だが、端末 10MB 目標および現行 Stage 3 の軽量検索を置き換える根拠はない。
- `intfloat/multilingual-e5-small`（MIT, 117.65M）、`paraphrase-multilingual-MiniLM-L12-v2`（Apache-2.0, 117.65M）、`potion-multilingual-128M`/model2vec（MIT, 128.09M、静的埋め込み）は端末同梱には大きすぎる。本ラボでは重みを取得せず、検索/リンクは自前 BM25＋文字 3-gram コサイン。
- 結果として多言語の記事横断リンクは弱い（同一言語 precision@5 0.502、テスト全体 0.544、クロス言語リンク比率 0.084）。この不足を補うにはオフラインの多言語埋め込み評価が必要（GPU・承認次第）。

### 2.7 アルゴリズム系（A/C）
- BM25: Robertson & Zaragoza (2009) "The Probabilistic Relevance Framework: BM25 and Beyond"。自前実装。`rank_bm25` は Apache-2.0（参照のみ、コード未複製）。
- SimHash: Charikar (2002) "Similarity Estimation Techniques from Rounding Algorithms"。MinHash: Broder (1997)。`datasketch` は MIT（参照のみ、コード未複製）。
- 本ラボでは、画面内重複・フレーム間重複の抑止に SimHash/MinHash、共有知識検索に BM25＋文字 3-gram を使用。既存 Engawa Stage 3 の Java 実装（BM25/vector/RRF/LightweightReranker）は読み取り監査のみで、変更・再実装していない。

### 2.8 既存 Engawa 検索・知覚との関係（A再利用）
- 読み取り確認: `engawa/app/src/main/java/dev/engawa/episodic/EngineConfig.java` に `bm25|vector|convex|rrf`、`enableReranker`、`grounding*`、`hotLimit=768`、`chunkSize=128` 等。`EpisodicMemoryEngine`、`LightweightReranker`、`Tokens` が存在。過去研究資料の Stage 3 値（Java desktop file p95 6.86ms / SQLite 7.87ms、DB 15.78/23.70MB、heap 284–465MB）は既存研究の報告値であり本ラボで再計測していない。
- 外部 OSS の Python 検索・埋め込みを製品へ持ち込まず、研究上の比較対象・アルゴリズム検証に限定した。

## 3. 学術・規約面の参照（設計用）
- Indirect prompt injection: Greshake et al. (2023), arXiv:2302.12173。OWASP Top 10 for LLM Applications の Prompt Injection 分類。
- OmniParser: arXiv:2408.00203（Pure Vision Based GUI Agent）。
- ShowUI: arXiv:2410.12405。
- UI-TARS: arXiv:2501.12326。
- Docling: arXiv:2408.09869。
- Qwen3 Embedding 技術報告: arXiv:2506.05176（参照のみ、再現なし）。
- Android AccessibilityNodeInfo / `isHeading`、Web ARIA heading: レイアウト・見出し抽出の設計参考。実際の取得・アプリ実装は行っていない。

## 4. 未検証・制約
- 実 VLM 教師（Qwen3-VL/ShowUI/UI-TARS/OmniParser）は **未実行**。したがって「高性能教師が軽量モデルに勝つか」は本ラボのアルゴリズム教師参照でしか検証できていない。
- PP-OCRv5/PP-StructureV3 の精度は未計測。RapidOCR の結果を PP-OCRv5 の結果として扱わない。
- 学習データ・データセットライセンスは未監査（利用していない）。
- ライセンス確認は 2026-12-20 時点の公開メタデータに基づく。法務承認ではない。

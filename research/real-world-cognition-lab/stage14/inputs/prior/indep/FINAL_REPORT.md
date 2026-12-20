# 最終報告 — Engawa General Mobile Screen Understanding（SNS・動画・ウェブ閲覧）

- ブランチ: `research/social-web-understanding-indep`（ベース `9b9745e`、独立 worktree `Engawa-social-web-understanding`）
  - 正規名 `research/social-web-understanding` は別セッションが使用中だったため、指示「競合する作業セッションがある場合は独立 worktree を作成する」に従った。
- 成果物: `research/social-web-understanding/`
- 作業時間: 2026-12-20 16:18 JST 頃 開始（最大 5 時間）
- 制約: `main`・製品コード・既存研究ブランチは **未変更**。**有料外部 LLM API 呼び出し 0 回**。**自 GPU セッション消費 0.00 CU**。
- **最重要の正直な注記**
  1. **GPU セッションを作成できなかった**（A100→L4→T4 すべて `Allocation refused (precondition failed)`。他セッション
     `engawa-s10.6-lead`(L4, BUSY) と `engawa-sw-cpu`(CPU) が active assignments を占有）。このため VLM 教師比較・教師蒸留は
     **未実施（NOT_EXECUTED_GPU_BLOCKED）**。
  2. **実 X 画面は 0 枚**（ログイン必須・制限回避禁止のため）。実データ目標（X 50–100 / YouTube 50–100 / Web 50–100 / 未知 30–50 場面）は
     **未達**（達成: Web 35、YouTube 34、公開 Commons SNS 31、合成 SNS 24）。合成で実データ不足を隠していない。
  3. **人間評価 0 件**・実 LLM 出力 0 件。会話例の「新方式」列は **著者作の例示** であり、面白さ・自然さ・体験品質の改善は **未証明**。

## 1. エグゼクティブサマリー（CPU で実測できたこと）

| 領域 | 実測結果（要約） | ファイル |
|---|---|---|
| 画面構造（Web 29 ページ、OCR vs DOM 弱ラベル） | 見出し top-1 命中率: OCR のみ **0.000** → OCR+レイアウト **0.276**（DOM 参照 1.000）。本文 token precision 0.444 → 0.450、recall 約 0.065（先頭ビューポートのみのため）。OCR エンジン（tesseract.js）が最大のボトルネック | `results/web_structure_eval.json` |
| OCR 言語別品質 | 平均信頼度 en 86.2 / ja 84.3 / zh-hans 77.9 / zh-hant 77.5。合成 SNS の本文カバレッジ en 0.833 に対し ja・zh は 0.000 | 同上, `results/sns_eval.json` |
| X/SNS（合成 24 画面、著者ラベル） | ハンドル 0.667 / 投稿者名 0.250 / 本文 0.208 / 広告 recall 0.500・FPR 0.000。重複検出 SimHash 最近傍 Recall@1 **0.75**（正例ハミング 16.0 vs 負例 25.7） | `results/sns_eval.json` |
| 実 Commons SNS 31 枚（ラベルなし） | 平均 OCR 信頼度 twitter_x 66.1 / reddit 82.5 / youtube 50.1。広告キーワード検出 0.0 | 同上 |
| YouTube（実 34 本、公開字幕 18 本） | 字幕→動画検索 R@1: BM25 **0.556** / 埋め込み e5-small 0.500（R@5 **0.944**, MRR 0.698）。サムネ OCR のみ→動画 R@1 0.265。字幕+OCR 融合 BM25 R@1 **0.667**。タイトル↔サムネ OCR F1 0.051 | `results/youtube_eval.json` |
| Web 検索 | タイトル→ページ R@1: BM25 0.581 → 埋め込み e5-small **0.774**（MRR 0.851）。言語をまたぐ概念マッチ top5率: BM25 0.143 → 埋め込み **0.429**（rank1 は 0.0） | `results/retrieval_injection_eval.json` |
| プロンプトインジェクション | 既存 Engawa `INJECTION` ルールの移植テスト: 攻撃 8/8 隔離、正常 1/8 誤隔離、実ページ 0/31 誤検出。**モデルレベル耐性は未計測** | 同上 |
| 重複（Web OCR 全文） | SimHash は共通 chrome で誤検出（wiki_en_china ↔ wiki_en_taiwan ハミング 6）→ **本文抽出後に適用すべき** | 同上 |
| 小型モデル | 弱教師あり見出しロジスティック（695 バイト JSON）: LOPO top-1 **0.214** vs ルール C **0.571** → **不採用** | `results/tiny_layout_model.json` |
| API 費用試算（DeepSeek V4.1 Flash、2h/日×30日） | 80% キャッシュ時: light 15.4 円/月・moderate 30.9 円/月・heavy 69.7 円/月（キャッシュ 0 でも最大 103 円/月）→ **月 500 円予算に十分適合**。実 API 0 回 | `results/api_cost_scenarios.json` |

## 2. データの現実（目標との差）

| ドメイン | 目標 | 実データ | 合成 | 判定 |
|---|---:|---:|---:|---|
| X / SNS | 50–100 場面 | **0 実アプリ画面**（Commons 公開 31 枚は別集計） | 24 画面（6 シーン×4 言語、架空） | **未達** |
| YouTube | 50–100 場面 | **34 本**（メタデータ+サムネ OCR+公開字幕 18） | 0 | 未達（部分） |
| Web | 50–100 場面 | **35 ページ**（スクショ成功 32、DOM 35） | 0 | 未達（部分） |
| 未知アプリ・サイト | 30–50 場面 | **5 サイト**（gnu.org, Wikidata, Internet Archive, Simple Wikipedia, はてなブックマーク） | 合成 X の一部 | 未達 |

理由: ログイン制限・取得制限・DRM の回避禁止、他セッションによるエミュレータ占有（`emulator-5554/5580/5584`）とメモリ逼迫、
GPU 未割当。実データ数をそのまま記録し、合成データで水増ししていない。

## 3. フェーズ別サマリー

### Phase 1: 既存技術の調査と選抜
- `OSS_ADOPTION_MATRIX.csv`（26 行）: GUI（OmniParser, ShowUI, Qwen3-VL, UI-TARS）、OCR/文書（PaddleOCR PP-OCRv5 / PP-StructureV3,
  ML Kit OCR, Readability, Docling/Trafilatura）、意味・検索（Qwen3-Embedding/Reranker, Sentence Transformers, BM25, SimHash/MinHash）、
  動画・音声（Qwen3-VL video, SenseVoiceSmall, Silero VAD, YAMNet）をライセンス確認日付きで A（採用候補）/参照/不採用に分類。
- 確認方法: HF API・GitHub API・公式価格ページ（2026-12-20 JST）。詳細は `PRIVACY_AND_LICENSE_AUDIT.md`。
- 主な判断: Qwen3-VL-2B/4B/8B（Apache-2.0）を教師候補の主軸、OmniParser はコード CC-BY-4.0 と重み MIT の混在に注意し参照のみ、
  ShowUI/UI-TARS は操作エージェント用途のため不採用、ML Kit OCR は既存維持、PaddleOCR は次期比較候補、BM25/SimHash は端末内ベースライン。

### Phase 2: 汎用画面構造理解 → `SCREEN_STRUCTURE_REPORT.md`
- A（DOM 参照）・B（OCR のみ）・C（OCR+座標）を実測。D（OmniParser）・E（VLM）・F（融合）は **未実施**。
- 詳細数値は §1 と `SCREEN_STRUCTURE_REPORT.md`。

### Phase 3: X・SNS 理解 → `X_UNDERSTANDING_REPORT.md`
- 合成 24 画面（正解ラベル付き）で投稿者/ハンドル/本文/広告/引用/コメント/重複を測定。実 X アプリ画面は 0。
- 抽出精度は OCR 品質に強く依存し、英語以外は実用水準にない。重複検出（SimHash）は本文 OCR が取れれば有効（NN Recall@1 0.75）。

### Phase 4: YouTube 理解 → `YOUTUBE_UNDERSTANDING_REPORT.md`
- 公開メタデータ 34 本・公開字幕 18 本。字幕検索（BM25 vs 埋め込み）、サムネ OCR、融合、タイトル↔サムネ一貫性を実測。
- フル動画フレーム・音声・コメントは未取得のため、ASR・時系列 VLM・音声同期・コメント分離は **未実施**。

### Phase 5: Web・ネットサーフィン → `WEB_UNDERSTANDING_REPORT.md`
- 本文/広告分離、見出し・段落、単言語/多言語検索、重複、注入隔離ルールを実測。複数画面復元・主張/根拠/反論の自動構造化は設計と部品のみ。

### Phase 6: 教師モデルによる GPU 高速評価 → `TEACHER_COMPARISON.csv`
- **未実施（GPU 割当ブロック）**。Qwen3-VL-2B/4B/8B・Qwen3-Embedding・OmniParser の行は `NOT_EXECUTED_GPU_BLOCKED`。
- ランナーとプロンプトは `gpu/sweb_teacher_run.py`、入力リストは `scripts/make_teacher_items.py` に準備済み（A100/L4 で即実行可能な形）。

### Phase 7: 選択的知識蒸留 → `DISTILLATION_REPORT.md`
- 教師未実行のため蒸留なし。弱教師あり小型見出しモデルはルールに負け不採用。ゲート条件・候補課題・容量要件を事前登録。

### Phase 8: DeepSeek 協調方式と API 費用 → `API_COST_REPORT.md`
- 公式価格（V4.1-Flash-1214）に基づく月額試算。重め想定でも月 70 円前後（80% キャッシュ）で月 500 円予算に適合。既存 `ApiCostGate`/`UsageBudget` を維持。

### Phase 9: 共有体験・ユーモア・自発考察 → `EXPERIENCE_COMPARISON.md`, `JAPANESE_CONVERSATION_EXAMPLES.md`
- 36 組の発言例（X 9 / YouTube 9 / Web 9 / 未知 9）。`new_pipeline` は著者作の例示で実 LLM 出力ではない。既存 Stage 12 の日本語ユーモア/
  安全ガード資産を再利用する設計。面白さの人間評価は 0。

### Phase 10: 実際の体験による統合比較 → `EXPERIENCE_COMPARISON.md`
- 55 分想定の連続セッションと 36 発言例、API 判断分布（local_only 25 / text_call 10 / abstain_local 1）。
- 内容理解正答率・情報帰属精度・会話の深さ・自発発話の適切さ・教師参考上限は **未計測**。

## 4. 成果物一覧（`research/social-web-understanding/`）

必須: `FINAL_REPORT.md`, `OSS_ADOPTION_MATRIX.csv`, `SCREEN_STRUCTURE_REPORT.md`, `X_UNDERSTANDING_REPORT.md`,
`YOUTUBE_UNDERSTANDING_REPORT.md`, `WEB_UNDERSTANDING_REPORT.md`, `TEACHER_COMPARISON.csv`, `DISTILLATION_REPORT.md`,
`MODEL_COMPARISON.csv`, `EXPERIENCE_COMPARISON.md`, `JAPANESE_CONVERSATION_EXAMPLES.md`, `API_COST_REPORT.md`,
`ANDROID_INTEGRATION_HANDOFF.md`, `PRIVACY_AND_LICENSE_AUDIT.md`, `FAILURE_CASES.json`, `REPRODUCE.md`, `CU_USAGE.md`,
`RESEARCH_STATE.json`, `SHA256SUMS.txt`

追加: `README.md`, `data/*_manifest.json`（Web 35 / YouTube 34 / Commons SNS 31 / 合成 SNS 24）, `results/*`（実測 JSON/CSV）,
`scripts/*`（収集・OCR・評価一式）, `gpu/sweb_teacher_run.py`, `models/tiny_heading_logistic.json`（不採用だが記録）

## 5. 予算・制約の遵守

- 追加 GPU 消費: **0.00 CU**（自セッション未作成）。残高は他セッション稼働により 83.59 → 80.17 CU（自消費ではない）。
- 有料 API: **0 回**。`main`・製品コード・既存研究ブランチ: **未変更**。他セッションへの干渉: **なし**。
- 詳細: `CU_USAGE.md`。

## 6. 限界と次の一手（優先順）

1. **GPU セッションが空いたら最優先**: `gpu/sweb_teacher_run.py` で Qwen3-VL-2B/4B/8B を web 32 + 合成 SNS 24 + yt サムネ 34 に実行し、
   `TEACHER_COMPARISON.csv` の NOT_EXECUTED を実測値に置換 → 優位課題のみ蒸留。
2. **OCR エンジンの刷新**: 既存 ML Kit OCR（Android 実機）または PaddleOCR PP-OCRv5（onnxruntime が動く環境）で同じ 35+24 画面を再評価。
   tesseract.js の数値は「軽量 WASM OCR の下限」であり、製品判断には使わない。
3. **実データ拡充**: 同意ベースの画面提供・スクロール連続キャプチャ（複数画面復元）・YouTube は公開字幕 + ユーザー提供メディアで ASR/VLM 評価。
4. **人間評価**: 面白さ・自然さ・共同体験品質は未計測。`HUMAN_EVALUATION_PROTOCOL.md`（Stage 12 資産）に従い 2 名以上・ブラインドで実施。

## 7. 追記（最終更新）: GPU T4 セッション取得と Qwen3-VL-2B 教師の実測

- 経緯: 他セッションが GPU を占有していたため 16:23–16:47 は `Allocation refused (precondition failed)`。17:14 に GPU 枠が空き、A100/L4 は HTTP 503、**T4 を 17:24 に取得**したが、ホスト PC のサスペンド（17:56–20:12）でセッションが失効。
  20:12 に T4 を再作成し、20:39 に社会/Web 用の T4 セッション `engawa-sweb-lead` を別途作成して 21:00 までに Qwen3-VL-2B 教師を 90 項目（Web 32・合成 SNS 24・YouTube サムネイル 34）で完走させた。
- 追加 GPU 消費（社会/Web 分）: 残高 78.23 → 77.74 CU の差 **約 0.5 CU**（21:01 に自セッション停止確認済み）。Stage 13 分（約 1.3–1.5 CU）と合わせても **合計 ~2 CU 以下**で、各上限（20/30 CU）・予備残高 30 CU を大きく満たす。有料 API 0 回のまま。
- **Qwen3-VL-2B 教師の実測（`results/sweb_teacher_eval_Qwen3-VL-2B.json`、T4 fp16 簡潔 JSON プロンプト、960px 長辺）**:
  - Web 32 画面: JSON valid **0.9143**、見出し top-1 命中 **0.5938**（F1 0.588、CPU OCR B 0.000 / C 0.276 を大きく上回る）、言語一致 **1.0**、要約グラウンディング代理 0.5987。広告/コメントフラグは precision/recall 0（未達）。
  - YouTube サムネイル 34 枚: JSON valid **0.9412**、サムネ文字 vs 実タイトル F1 **0.3181**（tesseract OCR 0.051 の約 6 倍）、成功(title_hit@0.3) 0.4375、場面説明生成 100%。
  - 合成 SNS 24 画面: JSON valid **0.2917**（7/24）と低く、有効 7 画面では author/handle/body 各 0.5714/0.5714/0.5714、広告 recall 0.5/FPR 0.0、引用フラグ一致 1.0。**教師の優位は断定できない**（JSON 安定性がボトルネック）。
- **選択的蒸留への示唆**: 「Web 見出し同定」「YouTube サムネイル文字抽出」は教師が OCR ベースラインを明確に上回ったため、**将来の蒸留候補**（今回の残り時間では蒸留未実施）。広告/コメント領域・SNS 構造は教師優位が未確認のため蒸留しない。
- 4B/8B/32B・Qwen3-Embedding・OmniParser は未実行のまま（`TEACHER_COMPARISON.csv` の NOT_EXECUTED 行）。

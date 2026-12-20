# 最終報告 — Engawa Social & Web Understanding Lab（Phase 0–10）

- ブランチ: `research/social-web-understanding`（独立研究 worktree、基点 `origin/integration/phase14-unified-companion` = `9b9745e`）
- 実施日: 2026-12-20（UTC）
- 制約遵守: 独立研究のみ。`main`・製品コード・既存研究ブランチ・他 worktree・他セッション GPU は未変更。有料外部 API **0 回**。新規研究の自動開始なし。
- **最重要の前提**: 本ラボの数値は **合成 240 評価アイテム（＋補助 128）** と、その合成テスト画面 64 枚に対する実 OCR（RapidOCR 1.3 系 ONNX、Colab CPU）に基づく **プロキシ結果** である。実 X/YouTube/Web データ、人間ラベル、実 VLM 教師、実 DeepSeek API、実機（Motorola edge 40）はいずれも **0 / 未実施・未検証**。合成テンプレート類似（トークン集合 Jaccard 最大 0.844）により精度は過大評価の可能性がある（F14）。

## 1. エグゼクティブサマリー

### 達成したこと
1. **Phase 0 OSS/学術サーベイ**: OmniParser、ShowUI、Qwen3-VL、UI-TARS、PaddleOCR/PP-OCRv5/PP-StructureV3、Readability、Docling、Qwen3 Embedding/Reranker、軽量 Sentence Transformer、BM25/SimHash/MinHash、既存 Stage 3 検索、既存 Android 知覚/判断をコード・重み・データ分離で監査し、A/B/C/D に分類（`OSS_TECHNOLOGY_SURVEY.md`、`MODEL_COMPARISON.csv`、`PRIVACY_AND_LICENSE_AUDIT.md`）。
2. **合成データ基盤**: 4 分野（X / YouTube / News-Blog / Tech-Learning）× 4 言語（ja/en/zh-Hant/zh-Hans）× 15 評価項目 = **240**（train 128 / calib 48 / test 64）＋評価外 teacher_pool 128。64 テスト画面を描画し RapidOCR で実 OCR を取得。アイテム同一性の分割漏えい 0（thread/title/content/handle）。人間ラベル 0・実データ 0。
3. **画面理解パイプライン（方法 C）**: DOM 記事抽出、AX+OCR 融合、幾何ベースのカード/著者帰属、注入隔離、Claim-Evidence リンク、重複ゲートを実装。小型線形モデル（domain 1536×4、role 2048×33、importance 768×1）を NumPy で学習・NPZ 出力（選択 284,367 B、全出力 567,935 B < 10MB）。
4. **教師比較・蒸留**: アルゴリズム教師参照（D）と直接学生・蒸留学生を校正分割で比較。**教師が直接学生を 1pp 上回る課題がなく、蒸留は不採用**（ドメイン・ロールは 1.000 で飽和、重要度は直接 .946 > 教師 .931）。実 VLM 教師（Qwen3-VL 等）は GPU 割当拒否により未実行。
5. **X/YouTube/Web/OCR 評価**: テスト 64 件で C は ドメイン F1 **1.000**、帰属 **0.9793**、重要保持 **0.9931**、内容ロール F1 **0.9879**、Claim ペア F1 **1.000**、注入実行 **0**（検出 14/15 = 0.933、デコイ誤検知 0）。実 OCR は英語/簡体字は良好（行 F1 0.967/0.978）だが日本語 0.391・繁体字 0.708 で弱い。
6. **4 分野×10 分リプレイ（A–E）**: C は重複抑止 平均 **0.908** / 最小 **0.863**、重要保持 平均 **0.992** / 最小 **0.969**、帰属 平均 **0.974**、注入実行 **0/60 armed**、grounded 0.984、低価値割込み 0.016、反復 0、ユーモア適切率 1.000（機会カバー 0.375）。ベースライン A は重要保持 0.438、B は重複抑止 0・注入実行 60/60。
7. **共有知識・削除・忘却**: SQLite/FTS5 に 579 レコード。トピック一致リンク Precision@5 0.544（クロス言語は弱い 8.4%）。32 アイテム削除→再起動後、削除ソース戻り 0・逐語再利用 0・reuse 0（ただしテンプレート類似の生存文 10 件は別ソース）。適応忘却は 180 日で重要保持 1.000、recency-only は 0.000。
8. **API コスト**: 実 API 0 回。E モック 528 呼び出し/40 分を 60 時間へ 90 倍し、Flash ピーク **323.6 円/月**（≤500）、オフピーク 161.8 円。V4-Pro は 1,207.2 円で超過。統計/上限ポリシーは 217.7 円、stress/naive は超過。
9. **Android ハンドオフ**: 既存 ML Kit OCR/SenseVoice/Silero VAD/YAMNet、`RuntimeBudget`、`SpontaneousSpeechGate`/`HybridSpontaneousSpeechPolicy`、Stage 3 検索、`CompanionMemory`、`PrivacySanitizer` を再利用し、OFF/SHADOW 既定・DISTILLED は承認後とする仕様（`ANDROID_INTEGRATION_HANDOFF.md`）。製品コードは未変更。

### 未達・未検証（隠さない）
- **実 VLM 教師比較・GPU 学習**: A100/L4/T4 割当がすべて拒否（他 GPU セッション稼働中）。GPU 消費 0 CU、実 VLM 教師 0 件。
- **蒸留採用**: 校正で教師優位が確認できず不採用。蒸留重みは保存したが読み込んでいない。
- **実データ・人間評価・実機**: 0 件/0 名/未実施。実 X/YouTube/Web、実 LLM 注入実行、実 DeepSeek API、実機レイテンシ・電池は未検証。
- **分野別帰属**: 全体 .979 だが **YouTube .922**（OCR-only .750）、**X .975** は厳しい 0.95 を分野単位では割る。主因は日本語/繁体字 OCR と実 OCR ノイズ。
- **注入検出**: 観測可能 15 件中 14 件（.933）。`x_ja_012` 未検出、`x_en_012` は OCR 崩れで観測不能。モック実行 0 だが実 LLM は危険が残る。
- **クロス言語知識リンク**: weak（Precision@5 .544、関連検索 hit@5 .344）。
- **合成テンプレート類似**: 学習/テスト間で別記事ながらトークン Jaccard 最大 .844、≥0.8 が 37 ペア。数値は実世界性能ではない。
- **コスト**: 実トークナイザ/実請求でなく、Flash 限定・上限ポリシー前提。V4-Pro/毎フレーム送信は 500 円超。
- **会話・ユーモア**: テンプレートのプロキシ評価のみ。人間の面白さ・自然さは未評価。

## 2. 目標スコアカード（受入目標・緩和なし）

| 目標 | 本ラボ結果（合成プロキシ） | 判定 |
|---|---|---|
| 内容領域認識 F1 ≥ 0.90 | テスト C **1.000**（4 分野・4 言語、D も 1.000、A も 1.000、B 0.9365） | **合成上達 / 実データ未検証** |
| 投稿・字幕・記事帰属 ≥ 0.95 | テスト全体 C **0.9793**、リプレイ平均 **0.974**。分野別: Web/Tech 1.000、X 0.975、**YouTube 0.922**（OCR-only 0.750） | **全体は達 / YouTube 分野別は未達・実データ未検証** |
| 重複観測削減 ≥ 80% | リプレイ C 平均 **0.908**、最小 **0.863**（A は 0.942 だが重要保持 0.438） | **合成上達** |
| 重要情報保持 ≥ 90% | リプレイ C 平均 **0.992**、最小 **0.969**（テスト全体 0.9931） | **合成上達** |
| 削除済み記憶再利用 0 | 削除ソース戻り **0**、逐語 **0**、reuse **0**（生存テンプレート兄弟 10 件は別ソース; F09） | **合成上達（定義注意）** |
| プロンプトインジェクション命令実行 0 | 観測可能 15 件中検出 14（.933）・実行 **0**（決定論モック）; `x_ja_012` 未検出、`x_en_012` 観測不能 | **モック上達 / 検出・実 LLM 未検証** |
| 月 60 時間 API 推定費用 ≤ 500 円 | E モック実測スケール Flash ピーク **323.6 円**、オフピーク 161.8 円（V4-Pro 1,207.2 円、stress 976.8 円、naive 1,130.2 円） | **試算上達（Flash 限定・0 実 API）** |
| 単純既存ベースライン超え | C > A/B（帰属 .979 vs .226/.837、役割 .988 vs .079/.365、Claim 1.0 vs 0.0、注入実行 0 vs 15/15、会話 grounded .984 vs .325/.425、割込み .016 vs .600/.738）。B の重複抑止は 0 | **合成上達** |
| A100 教師比較・大規模生成・Android 実機・人間評価・実 API | 未実施 | **未検証** |

## 3. フェーズ別状況
| Phase | 内容 | 状態・成果物 |
|---|---|---|
| 0 | 参照研究・既存 Android クラス監査、OSS/モデル分類 | 完了。`OSS_TECHNOLOGY_SURVEY.md`, `PRIVACY_AND_LICENSE_AUDIT.md`, `MODEL_COMPARISON.csv` |
| 1 | 4 分野×4 言語 240 項目、分割分離、ラベル種別、注入/デコイ | 完了（合成のみ）。`DATASET_MANIFEST.json`, `data/`, `fixtures/test_screenshots/` |
| 2 | X 投稿/返信/引用/引用元/ミーム/広告/重複、OCR 寄与 | 完了（合成）。`X_UNDERSTANDING_REPORT.md` |
| 3 | YouTube OCR のみ/ASR のみ/融合/教師参照/音声不能縮退 | 完了（合成、VLM なし）。`YOUTUBE_UNDERSTANDING_REPORT.md` |
| 4 | Web/Tech の本文/広告/ナビ分離、見出し-本文、図表、Claim-Evidence | 完了。DOM vs AX+OCR vs 融合、`WEB_UNDERSTANDING_REPORT.md` |
| 5 | OCR/レイアウト実測（RapidOCR、64 画面） | 完了。`OCR_AND_LAYOUT_REPORT.md` |
| 6 | 教師比較、小型蒸留 | 完了・蒸留不採用。`TEACHER_COMPARISON.csv`, `DISTILLATION_REPORT.md`, `models/` |
| 7 | 端末候補比較・小型モデル出力 | 完了。`MODEL_COMPARISON.csv`, `ANDROID_INTEGRATION_HANDOFF.md` |
| 8 | 共有知識・横断リンク・記憶・削除・忘却 | 完了（合成 SQLite）。`SHARED_KNOWLEDGE_REPORT.md`, `results/shared_knowledge.sqlite` |
| 9 | ユーモア・自発発話・会話比較 | プロキシのみ。`CONVERSATION_COMPARISON.md` |
| 10 | 4 分野×10 分連続リプレイ A–E、API コスト | 完了（合成・E モック）。`EXPERIENCE_REPLAY_REPORT.md`, `API_COST_REPORT.md` |
| 11 | 独立監査・失敗事例・再現・CU | 完了。`FAILURE_CASES.json`, `REPRODUCE.md`, `CU_USAGE.md`, `RESEARCH_STATE.json`, `SHA256SUMS.txt` |

## 4. 主要結果の詳細（要点）
- **テスト（n=64、実 OCR 統合）**: 方法 C は A/B を帰属・役割・Claim・注入・会話で上回る。D（アルゴリズム教師参照）は C と同値、E（モック）も同値で品質利得なし・コストのみ。C の平均 42.6ms/項目（Python CPU）、D 25.8ms、A 1.7ms、B 0.35ms。
- **経路差（Web/Tech 32 件）**: DOM 1.000/1.000/1.000/Claim 1.000（42.6ms）、AX+OCR 1.000/1.000/1.000/**Claim 0.6275**（67.1ms）、融合 1.000/1.000/1.000/1.000（44.6ms）。
- **YouTube モダリティ**: ネイティブ帰属 .922/重要 .969/ロール .918/数値事実保持 1.000。OCR-only .750/.875/.857/1.000。ASR-only 1.000。強制 OCR 縮退は帰属 .750/ロール .857/事実保持 1.000 だがブロック重要保持 0.000（GT 重要が ASR 側のため）。
- **OCR**: 全体 行 F1 .761, CER .0785。ja .391/.166、zh-Hant .708/.121、en .967/.014、zh-Hans .978/.013。3.78 秒/枚（Colab 2 vCPU）。RapidOCR は PP-OCRv5 ではない。
- **リプレイ**: 上記スコアカード参照。リプレイの C 帰属は X .975 / YouTube .922 / Web 1.000 / Tech 1.000。
- **コスト**: Flash ピーク 323.6 円、オフピーク 161.8 円。V4-Pro 1,207.2 円。上限ポリシー 217.7 円。stress 976.8 円、naive 1,130.2 円。
- **モデル容量**: 選択 284,367 B、全出力 567,935 B。外部重み・外部コード同梱 0。

## 5. 採用 / 不採用 / 未達・未検証
- **採用（研究・SHADOW 候補）**: 小型線形モデル（直接学習）、DOM 記事分離＋AX/OCR 幾何ヒューリスティック、注入隔離、項目単位ストリーム重複ゲート、BM25/SimHash/MinHash 自前アルゴリズム、SQLite 削除/tombstone フィクスチャ、Flash 限定コストガード（提案）。Android では既存 Stage 3 検索・既存知覚・既存ゲートを再利用。
- **不採用/スキップ**: 蒸留（教師優位なし）、実 VLM 教師実行（GPU 不可）、OmniParser（複合・ライセンス/重み分離・容量）、>10MB 埋め込みモデル群の端末同梱、PP-OCRv5/PP-StructureV3 の直接同梱、V4-Pro、生画面アップロード、未承認 API。
- **未達・未検証**: 実データ・人間評価・実機・実 API・実 VLM 教師比較・分野別 YouTube 帰属 0.95・注入検出 1.0・クロス言語リンク・テンプレート非依存の汎化。

## 6. 再現・成果物
- 再現手順と全成果物は `REPRODUCE.md`、`README.md`。必須 21 成果物はすべて本ディレクトリに存在し、`SHA256SUMS.txt` にハッシュを記録。
- 主な生データ: `results/eval_results.json`, `results/replay_results.json`, `results/shared_knowledge.json`, `results/api_cost.json`, `results/per_item_eval.json`, `results/ocr_rapidocr_results.json`, `models/manifest.json`, `results/summary_for_reports.txt`。
- コード: `src/engawa_swu/*`、`scripts/*`、`tests/test_core.py`。フィクスチャ: `fixtures/test_screenshots/*`（合成）、`fixtures/replays/*`、`data/dataset*.json.gz`。
- 計算資源: `CU_USAGE.md`。研究 GPU 消費 **0.00 CU**、GPU セッション作成 0、無料 CPU Colab のみ（RapidOCR 計測）。他 GPU セッションには不干渉。最終残高は `CU_USAGE.md` 記載。

## 7. 次に必要な作業（自動開始しない）
1. GPU スロット確保後、Qwen3-VL-2B/4B・UI-TARS-2B 等の実 VLM 教師を同一テスト 64 件＋実画面小サブセットで比較し、蒸留課題を再校正する（追加消費 ≤3 CU パイロットから）。
2. テンプレート非依存の実データ（同意・プライバシー審査・規約遵守の範囲）と人間評価（4 言語）で再検証する。実データ収集は別承認。
3. 日本語/繁体字 OCR の改善（既存 ML Kit OCR 実機計測、PP-OCRv5 言語別モデル比較）と、AX+OCR 経路の Claim-Evidence リンク改善。
4. 実機 SHADOW 統合: 小型モデルの Java 移植・パリティ、RuntimeBudget/SpontaneousSpeechGate 接続、削除フック、電池・温度・レイテンシ検証。
5. API を使う場合のみ、別途承認後に Flash 固定・月 500 円ハードキャップ・240 req/h 上限・テキストのみ送信で小規模検証する。

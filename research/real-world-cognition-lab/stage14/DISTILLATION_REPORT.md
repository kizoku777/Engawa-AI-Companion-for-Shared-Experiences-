# 選択的知識蒸留レポート（Stage 14 Phase 3）

方針: **教師が独立評価で既存手法を上回った課題のみ**蒸留し、10MB 以下の Android 候補を作る。既存ルールより劣るモデルは不採用。

## 1. 蒸留候補課題と判定

| 候補課題 | 教師優位（実測） | 蒸留実施 | 結果・判定 |
|---|---|---|---|
| 記事の見出し認識（Web） | 同一ページ比較では教師 VLM は train_wiki で大きく上回るが、未知サイト eval では優位が小さい（s14_Qwen3-VL-2B: train_wiki .774 vs tesseract .355 / RapidOCR .419、eval_web .280 vs .240、eval_unknown .556 vs .444–.556、eval は正確 McNemar p=1.0）。 | 実施 | 学生 headline hit（eval 34 ページ、s14 2B 教師ラベル）: s14_2b_rapid(rapidocr): rule=0.294 LR=0.265 MLP8=0.294 teacher_ref=0.353; s14_2b_tess(tesseract): rule=0.324 LR=0.147 MLP8=0.294 teacher_ref=0.353 → **不採用（既存ルールへの優位が統計的に確認できない）** |
| 字幕と動画タイトルの帰属 | **教師が語彙規則を明確に上回る**: 教師 eval_channel **1.000**（9/9、idf_overlap 規則 .333 に対し正確 McNemar p=0.031）、train_channel .889。ただし n=9 と小さい | 実施（教師ラベル→tiny logistic） | s14_2b_rapid: student=0.333 rule_max=0.333 teacher=1.000 labels=teacher_choice; s14_2b_tess: student=0.333 rule_max=0.333 teacher=1.000 labels=teacher_choice; prior2b_rapid: student=0.333 rule_max=0.333 teacher=— labels=ground_truth (no teacher labels); prior2b_tess: student=0.333 rule_max=0.333 teacher=— labels=ground_truth (no teacher labels); s14_4b_rapid: student=0.333 rule_max=0.333 teacher=0.889 labels=teacher_choice; s14_4b_tess: student=0.333 rule_max=0.333 teacher=0.889 labels=teacher_choice;  → **不採用（教師は強いが学生がルールと同等以下）** |
| 投稿本文と広告の分離（SNS） | s14 2B: JSON valid は既知 0.542 / 未知 0.500 と低く、広告 recall 0.250（既知）・未知レイアウトでは広告陽性なし。構造化出力が不安定で教師優位を確認できない | 未実施 | **蒸留しない** |
| 重要な画面変化の判定 | Stage 13（ゲーム 377 窓）で DINOv2 教師 AUROC .927 vs 小 VLM 2B .544 / 4B .580（prior 1fe6578）。画面変化の蒸留学生は 0.743 で frame-diff と同等のため不採用（Stage 13） | 済（Stage 13） | Stage 14 では再実施しない |
| 重複情報の削減 | DINOv2 埋め込みはテンプレート類似支配で NN recall@1 0.25（`results/dino_s14_eval.json`）、OCR 本文 SimHash は 0.75（prior）。SimHash は既存ルールで採用済み | 不要（ルールで十分） | 教師蒸留不要。本文抽出後 SimHash を推奨 |
| 記憶すべき内容の選択 | 専用ラベルなし。Stage 14 で重要度判断の教師比較は未計測 | 未実施 | 教師優位未確認のため **蒸留しない** |

### 1.1 見出しセレクタの詳細（対応のある評価）

| 蒸留 run | OCR | eval n | ルール C hit | LR hit | LR vs ルール（student-only / rule-only ページ, 正確 McNemar p） | MLP8 hit | MLP8 vs ルール（同上） | 教師参照 hit (n) | 判定 |
|---|---|---:|---:|---:|---|---:|---|---:|---|
| s14_2b_rapid | rapidocr | 34 | 0.294 | 0.265 | 1 / 2, p=1.0 | 0.294 | 1 / 1, p=1.0 | 0.353 (34) | 不採用（保留） |
| s14_2b_tess | tesseract | 34 | 0.324 | 0.147 | 0 / 6, p=0.0312 | 0.294 | 1 / 2, p=1.0 | 0.353 (34) | 不採用（保留） |
| prior2b_rapid | rapidocr | 15 | 0.200 | 0.267 | 1 / 0, p=1.0 | 0.267 | 1 / 0, p=1.0 | 0.333 (15) | 不採用（保留） |
| prior2b_tess | tesseract | 15 | 0.267 | 0.000 | 0 / 4, p=0.125 | 0.200 | 0 / 1, p=1.0 | 0.333 (15) | 不採用（保留） |
| s14_4b_rapid | rapidocr | 34 | 0.294 | 0.206 | 0 / 3, p=0.25 | 0.294 | 1 / 1, p=1.0 | 0.324 (34) | 不採用（保留） |
| s14_4b_tess | tesseract | 34 | 0.324 | 0.147 | 0 / 6, p=0.0312 | 0.206 | 1 / 5, p=0.2188 | 0.324 (34) | 不採用（保留） |

- 読み方: `student-only / rule-only` は「学生だけ正解したページ数 / ルールだけ正解したページ数」。
  - **s14_2b_rapid** (rapidocr, n=34): ルール C 0.294 / LR 0.265 (student-only 1 / rule-only 2, p=1.0) / MLP8 0.294 (student-only 1 / rule-only 1, p=1.0) / 教師参照 0.353。
  - **s14_2b_tess** (tesseract, n=34): ルール C 0.324 / LR 0.147 (student-only 0 / rule-only 6, p=0.0312) / MLP8 0.294 (student-only 1 / rule-only 2, p=1.0) / 教師参照 0.353。
- 最新の 2B 教師ラベル（train_wiki 31 ページ中、OCR 行に教師見出しが一致したのは RapidOCR 25 ページ・tesseract 19 ページ）で学習した学生は、**RapidOCR 条件で MLP8 がルールと同点（10/34）・LR は下回り、tesseract 条件では LR が有意に下回った（p=0.031）**。どの学生もルールを統計的に上回らない。
- 教師自身の eval 命中は .353（12/34）でルール（.294–.324）を 1〜2 ページ上回る程度。train_wiki では教師 .774 と高いが、未知サイトでは教師の優位も小さい（`TEACHER_COMPARISON_REPORT.md` §2.2）。
- よって採用基準（eval でルールを上回り、かつ対応のある正確 McNemar p<0.05）を満たすモデルは無く **不採用**。`models/` の学生モデルはすべて研究記録であり Android には載せない。
- 補足: 旧 2B 教師（旧ページのみ）の蒸留 run（prior2b_*）では RapidOCR 条件で 4/15 vs ルール 3/15（1 ページ差、p=1.0）と名目上ルールを上回ったが、同様に採用基準を満たさない。
- 補足 2: 帰属タスクは教師が eval 1.000（9/9）・train .889 と語彙ルール（.333）を明確に上回った（p=0.031）のに、教師ラベルで学習した tiny logistic 学生は eval .333 とルール同等に留まった（学習 9 問のみ・特徴 7 個で過学習）。蒸留にはより多くの教師ラベル（テキストのみなので安価に増やせる）が必要。
- 補足 3: Web 見出しの DOM h1 弱ラベルは、ニュース等のホームページではサイト名・ロゴ（例: 「Yahoo!ニュース」「ITmedia NEWS」）で、VLM が選ぶ記事見出しと意味的にずれる。弱ラベルに起因する測定ノイズが大きく、人間 GT での再評価が必要。

## 2. 学生モデルの容量・パリティ

- `s14_2b_rapid` (rapidocr): LR JSON 674 B / NPZ 863 B / MLP8 JSON 2015 B（すべて ≤10MB）。パリティ: LR 8/8、MLP 8/8 で numpy 実装と一致。
- `s14_2b_rapid` attribution scorer: <1KB JSON、features=['ov', 'idf_ov', 'jaccard', 'title_tok', 'title_chars', 'title_in_excerpt_frac', 'rank_ov']、weights=[0.5502, 0.6083, 0.381, -0.3184, 0.1291, 0.2317, -0.3198]。
- `s14_2b_tess` (tesseract): LR JSON 669 B / NPZ 862 B / MLP8 JSON 2015 B（すべて ≤10MB）。パリティ: LR 8/8、MLP 8/8 で numpy 実装と一致。
- `s14_2b_tess` attribution scorer: <1KB JSON、features=['ov', 'idf_ov', 'jaccard', 'title_tok', 'title_chars', 'title_in_excerpt_frac', 'rank_ov']、weights=[0.5502, 0.6083, 0.381, -0.3184, 0.1291, 0.2317, -0.3198]。
- `prior2b_rapid` (rapidocr): LR JSON 669 B / NPZ 863 B / MLP8 JSON 2011 B（すべて ≤10MB）。パリティ: LR 8/8、MLP 8/8 で numpy 実装と一致。
- `prior2b_rapid` attribution scorer: <1KB JSON、features=['ov', 'idf_ov', 'jaccard', 'title_tok', 'title_chars', 'title_in_excerpt_frac', 'rank_ov']、weights=[0.5886, 0.6471, 0.414, -0.2922, 0.1245, 0.2549, -0.162]。
- `prior2b_tess` (tesseract): LR JSON 672 B / NPZ 864 B / MLP8 JSON 2017 B（すべて ≤10MB）。パリティ: LR 8/8、MLP 8/8 で numpy 実装と一致。
- `prior2b_tess` attribution scorer: <1KB JSON、features=['ov', 'idf_ov', 'jaccard', 'title_tok', 'title_chars', 'title_in_excerpt_frac', 'rank_ov']、weights=[0.5886, 0.6471, 0.414, -0.2922, 0.1245, 0.2549, -0.162]。
- `s14_4b_rapid` (rapidocr): LR JSON 672 B / NPZ 863 B / MLP8 JSON 2023 B（すべて ≤10MB）。パリティ: LR 8/8、MLP 8/8 で numpy 実装と一致。
- `s14_4b_rapid` attribution scorer: <1KB JSON、features=['ov', 'idf_ov', 'jaccard', 'title_tok', 'title_chars', 'title_in_excerpt_frac', 'rank_ov']、weights=[0.5502, 0.6083, 0.381, -0.3184, 0.1291, 0.2317, -0.3198]。
- `s14_4b_tess` (tesseract): LR JSON 672 B / NPZ 864 B / MLP8 JSON 2023 B（すべて ≤10MB）。パリティ: LR 8/8、MLP 8/8 で numpy 実装と一致。
- `s14_4b_tess` attribution scorer: <1KB JSON、features=['ov', 'idf_ov', 'jaccard', 'title_tok', 'title_chars', 'title_in_excerpt_frac', 'rank_ov']、weights=[0.5502, 0.6083, 0.381, -0.3184, 0.1291, 0.2317, -0.3198]。

## 3. 採用判定の基準

1. 学生モデルが **同一 OCR エンジンの既存ルール（font-rank ヒューリスティック / 語彙重複）を eval ページ・eval チャンネルで上回る**こと。
2. 上回る差が偶然で説明できないこと（同一ページでの対応のある比較・正確 McNemar 検定 両側 p < 0.05）。1 ページ差の名目上の優位は不採用。
3. 上回らない場合・教師が既存ルールを上回らない場合は **不採用** とし、`MODEL_COMPARISON.csv` に理由を記録する。
4. 容量は合計 10MB 以下、純 Java パリティ（最大確率差 < 0.01）を確認する。

## 4. 注意（重複・リーク防止）

- 学習は `train_wiki` 31 ページ（教師が見出しを付けたページのみ: s14 2B で RapidOCR 25 / tesseract 19）／`train_channel` 9 字幕のみ。評価は host/channel が完全に重複しない `eval_web`・`eval_unknown`（見出し参照あり 34 ページ）・`eval_channel`（9 問）。
- 教師ラベルは疑似ラベルであり人間 GT ではない。DOM ラベルも弱ラベル。数字は「弱ラベル・教師ラベルとの一致」である。
- 詳細: `results/s14_distill_*.json`、`models/`、`scripts/run_s14_distill.py`。

# 評価レポート（Stage 14 Phase 5）

5 つの評価軸（未知サイト一般化 / 多言語 OCR / 意味情報の保持率 / 重複削減率 / 蒸留前後比較）＋ Android 移植性・会話/記憶接続・不採用理由を整理する。

## 1. 未知サイト・未知レイアウトでの一般化

### 1.1 Web（host 単位で disjoint: train_wiki 31 / eval_web 33 / eval_unknown 10、スクショ 31/25/10）

| 手法 | train_wiki headline hit | eval_web headline hit | eval_unknown headline hit | eval_web output retention | eval_unknown output retention |
|---|---:|---:|---:|---:|---:|
| tesseract.js OCR+layout | 0.355 | 0.240 | 0.556 | 0.355 | 0.507 |
| RapidOCR(default ch+en) OCR+layout | 0.419 | 0.240 | 0.444 | 0.466 | 0.582 |
| prior_b38293d_Qwen3-VL-2B (VLM) | 0.875 | 0.300 | 0.333 | 0.300 | 0.325 |
| s14_Qwen3-VL-2B (VLM) | 0.774 | 0.280 | 0.500 | 0.305 | 0.425 |
| s14_Qwen3-VL-4B (VLM) | 0.806 | 0.280 | 0.400 | 0.231 | 0.325 |

- 注: OCR ルールは見出し DOM 参照のあるページのみ（train_wiki 31 / eval_web 25 / eval_unknown 9）。VLM の eval_unknown は 10 ページ中 gnu_home（DOM 参照なし）を 1 ミスとして含む。同一ページ比較は `TEACHER_COMPARISON_REPORT.md` §2.2 / §8.1 を参照（正確 McNemar 検定）。
- 解釈: OCR ルールは train_wiki で tesseract 0.355 / RapidOCR 0.419、eval_web で tesseract 0.240 / RapidOCR 0.240、eval_unknown で tesseract 0.556 / RapidOCR 0.444。s14_Qwen3-VL-2B は train_wiki 0.774 → eval_web 0.280 / eval_unknown 0.500; s14_Qwen3-VL-4B は train_wiki 0.806 → eval_web 0.280 / eval_unknown 0.400。 **未知サイトでは VLM と OCR ルールの見出し命中差はほぼ消える**（同一ページ比較で eval_web / eval_unknown の正確 McNemar p=1.0）。既知テンプレート（train_wiki）での優位が主で、未知サイト一般化は限定的。
- SNS 未知レイアウト（train_layout 24 vs eval unseen 20）は `TEACHER_COMPARISON_REPORT.md` §3 を参照。

## 2. 多言語 OCR 性能（Web 66 スクリーンショット、DOM 弱ラベル基準）

| OCR | lang | n_ocr | n_head_ref | n_body_ref | headline hit | body precision | mean conf | mean chars |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| tesseract.js | en | 29 | 28 | 25 | 0.607 | 0.615 | 79.9 | 728 |
| tesseract.js | ja | 18 | 18 | 18 | 0.222 | 0.385 | 79.3 | 618 |
| tesseract.js | zh-hans | 9 | 9 | 9 | 0.000 | 0.311 | 67.6 | 442 |
| tesseract.js | zh-hant | 10 | 10 | 10 | 0.100 | 0.197 | 49.5 | 418 |
| RapidOCR | en | 29 | 28 | 25 | 0.607 | 0.635 | 85.9 | 715 |
| RapidOCR | ja | 18 | 18 | 18 | 0.167 | 0.376 | 74.1 | 244 |
| RapidOCR | zh-hans | 9 | 9 | 9 | 0.111 | 0.482 | 77.8 | 270 |
| RapidOCR | zh-hant | 10 | 10 | 10 | 0.200 | 0.295 | 71.7 | 218 |

- tesseract.js: en .607 に対し ja .222 / zh-hans .000 / zh-hant .100（平均信頼度 zh-hant 49.5）— CJK で不安定。
- RapidOCR（既定の ch+en 認識モデル）: en .607 / ja .167 / zh-hans .111 / zh-hant .200。日本語・繁体字を誤認識（例: 新幹線→新斡線、百科事典→一百科事典）。言語別モデル（japan / chinese_cht / PP-OCRv5）が必要。
- どちらの OCR も既存 ML Kit OCR の代理にはならない（ML Kit はオフデバイス実行不可のため未計測）。

- prior_b38293d_Qwen3-VL-2B VLM の Web 言語別 headline hit（全 split 混合）: en 0.643 (n=14), ja 0.444 (n=9), zh-hans 0.600 (n=5), zh-hant 0.750 (n=4)

- s14_Qwen3-VL-2B VLM の Web 言語別 headline hit（全 split 混合）: en 0.690 (n=29), ja 0.444 (n=18), zh-hans 0.444 (n=9), zh-hant 0.400 (n=10)

- s14_Qwen3-VL-4B VLM の Web 言語別 headline hit（全 split 混合）: en 0.655 (n=29), ja 0.500 (n=18), zh-hans 0.444 (n=9), zh-hant 0.400 (n=10)

## 3. 意味情報の保持率

定義: 参照テキスト（DOM の h1/title + 先頭 3 段落の先頭 400 字、弱ラベル）のトークンのうち、出力テキストに含まれる割合（CJK 2-gram + 英数字語）。本文参照があるページのみ（train_wiki 31 / eval_web 24 / eval_unknown 7）。

| 手法 | train_wiki | eval_web | eval_unknown |
|---|---:|---:|---:|
| tesseract.js OCR 全文 | 0.263 | 0.355 | 0.507 |
| RapidOCR OCR 全文 | 0.285 | 0.466 | 0.582 |
| prior_b38293d_Qwen3-VL-2B VLM（headline+summary+key_facts） | 0.246 | 0.300 | 0.325 |
| s14_Qwen3-VL-2B VLM（headline+summary+key_facts） | 0.240 | 0.305 | 0.425 |
| s14_Qwen3-VL-4B VLM（headline+summary+key_facts） | 0.211 | 0.231 | 0.325 |

- 参考: VLM の `summary_grounding_proxy_mean`（要約+key_facts トークンのうち DOM 本文に含まれる割合）は prior_b38293d_Qwen3-VL-2B: eval_web 0.518, eval_unknown 0.371; s14_Qwen3-VL-2B: eval_web 0.565, eval_unknown 0.476; s14_Qwen3-VL-4B: eval_web 0.494, eval_unknown 0.376。
- 同一ページ比較（prior_b38293d_Qwen3-VL-2B, valid 32 ページ中 本文参照 31）: 教師の出力保持率 0.278 vs OCR 全文 tesseract 0.321 / RapidOCR 0.355（差 -0.043 / -0.077）。
- 同一ページ比較（s14_Qwen3-VL-2B, valid 32 ページ中 本文参照 31）: 教師の出力保持率 0.293 vs OCR 全文 tesseract 0.327 / RapidOCR 0.388（差 -0.034 / -0.096）。
- 同一ページ比較（s14_Qwen3-VL-4B, valid 32 ページ中 本文参照 31）: 教師の出力保持率 0.236 vs OCR 全文 tesseract 0.327 / RapidOCR 0.388（差 -0.090 / -0.152）。
- 解釈: 保持率は「出力トークンのうち参照に含まれる割合」であり、短く要約する VLM は長い OCR 全文より低く出る（precision 側の裏返し）。**意味情報をどれだけ保持したか**の指標としては不完全で、重要な固有名詞・数値・主張を落としていないかの人間評価が必要（未実施）。

## 4. 重複削減率

- 合成 SNS の近傍重複（既知 24 画面中の同一本文・別著者 4 対、`results/s14_dedupe_eval.json`）: OCR テキスト SimHash は正例平均ハミング **16.0 bit**、NN Recall@1 **0.750**。
- dHash（画像知覚ハッシュ）: 正例平均ハミング 4.2 bit、NN Recall@1 **0.000**（テンプレート画面のため他シーンと衝突）。
- DINOv2-small 埋め込み（Stage 14 実測、227 画面）: 正例平均コサイン **1.000**、NN Recall@1 **0.250**（正例同士のコサインがほぼ 1 で同点になり、テンプレート類似に埋もれる）。
- 結論: **本文抽出後のテキスト SimHash** を重複削減に使い、DINOv2 は言語をまたぐ同一概念の検索（hits@1 0.625 vs dHash 0.500）に使う。アプリのセッション内重複除去はルールのみで実現可能。
- 重複削減率（重複投稿・再表示の抑制）は合成リプレイ（prior f01dc7c）で平均 0.908・最小 0.863 の記録があるが、Stage 14 の実データ・新規画面での削減率再計測は行っていない（未計測と明記。上記は Recall@1 の検出性能）。

## 5. 蒸留前後比較（before = 既存ルール / after = 蒸留した小型学生）

| run | OCR | 手法 | eval n | 見出し hit vs DOM | 見出し F1 vs DOM | ルールとの差（正確 McNemar p） | 判定 |
|---|---|---|---:|---:|---:|---|---|
| s14_2b_rapid | rapidocr | 既存ルール C（font-rank） | 34 | 0.294 | 0.280 | — | 基準 |
| s14_2b_rapid | rapidocr | LR_teacher_distilled | 34 | 0.265 | 0.262 | student-only 1 / rule-only 2, p=1.0 | 不採用 |
| s14_2b_rapid | rapidocr | MLP8_teacher_distilled | 34 | 0.294 | 0.291 | student-only 1 / rule-only 1, p=1.0 | 不採用 |
| s14_2b_rapid | rapidocr | 教師 VLM 参照（s14_2b_rapid の疑似ラベル） | 34 | 0.353 | 0.387 | — | 参考 |
| s14_2b_rapid | — | 字幕帰属: 学生ロジスティック | 9 | — | student acc 0.333 | ルール max 0.3333 / 教師 1.000 | 不採用（ルール同等以下） |
| s14_2b_tess | tesseract | 既存ルール C（font-rank） | 34 | 0.324 | 0.336 | — | 基準 |
| s14_2b_tess | tesseract | LR_teacher_distilled | 34 | 0.147 | 0.152 | student-only 0 / rule-only 6, p=0.0312 | 不採用 |
| s14_2b_tess | tesseract | MLP8_teacher_distilled | 34 | 0.294 | 0.313 | student-only 1 / rule-only 2, p=1.0 | 不採用 |
| s14_2b_tess | tesseract | 教師 VLM 参照（s14_2b_tess の疑似ラベル） | 34 | 0.353 | 0.387 | — | 参考 |
| s14_2b_tess | — | 字幕帰属: 学生ロジスティック | 9 | — | student acc 0.333 | ルール max 0.3333 / 教師 1.000 | 不採用（ルール同等以下） |
| prior2b_rapid | rapidocr | 既存ルール C（font-rank） | 15 | 0.200 | 0.193 | — | 基準 |
| prior2b_rapid | rapidocr | LR_teacher_distilled | 15 | 0.267 | 0.265 | student-only 1 / rule-only 0, p=1.0 | 不採用 |
| prior2b_rapid | rapidocr | MLP8_teacher_distilled | 15 | 0.267 | 0.260 | student-only 1 / rule-only 0, p=1.0 | 不採用 |
| prior2b_rapid | rapidocr | 教師 VLM 参照（prior2b_rapid の疑似ラベル） | 15 | 0.333 | 0.340 | — | 参考 |
| prior2b_rapid | — | 字幕帰属: 学生ロジスティック | 9 | — | student acc 0.333 | ルール max 0.3333 / 教師 — | 不採用（ルール同等以下） |
| prior2b_tess | tesseract | 既存ルール C（font-rank） | 15 | 0.267 | 0.265 | — | 基準 |
| prior2b_tess | tesseract | LR_teacher_distilled | 15 | 0.000 | 0.000 | student-only 0 / rule-only 4, p=0.125 | 不採用 |
| prior2b_tess | tesseract | MLP8_teacher_distilled | 15 | 0.200 | 0.207 | student-only 0 / rule-only 1, p=1.0 | 不採用 |
| prior2b_tess | tesseract | 教師 VLM 参照（prior2b_tess の疑似ラベル） | 15 | 0.333 | 0.340 | — | 参考 |
| prior2b_tess | — | 字幕帰属: 学生ロジスティック | 9 | — | student acc 0.333 | ルール max 0.3333 / 教師 — | 不採用（ルール同等以下） |
| s14_4b_rapid | rapidocr | 既存ルール C（font-rank） | 34 | 0.294 | 0.280 | — | 基準 |
| s14_4b_rapid | rapidocr | LR_teacher_distilled | 34 | 0.206 | 0.229 | student-only 0 / rule-only 3, p=0.25 | 不採用 |
| s14_4b_rapid | rapidocr | MLP8_teacher_distilled | 34 | 0.294 | 0.291 | student-only 1 / rule-only 1, p=1.0 | 不採用 |
| s14_4b_rapid | rapidocr | 教師 VLM 参照（s14_4b_rapid の疑似ラベル） | 34 | 0.324 | 0.315 | — | 参考 |
| s14_4b_rapid | — | 字幕帰属: 学生ロジスティック | 9 | — | student acc 0.333 | ルール max 0.3333 / 教師 0.889 | 不採用（ルール同等以下） |
| s14_4b_tess | tesseract | 既存ルール C（font-rank） | 34 | 0.324 | 0.336 | — | 基準 |
| s14_4b_tess | tesseract | LR_teacher_distilled | 34 | 0.147 | 0.166 | student-only 0 / rule-only 6, p=0.0312 | 不採用 |
| s14_4b_tess | tesseract | MLP8_teacher_distilled | 34 | 0.206 | 0.225 | student-only 1 / rule-only 5, p=0.2188 | 不採用 |
| s14_4b_tess | tesseract | 教師 VLM 参照（s14_4b_tess の疑似ラベル） | 34 | 0.324 | 0.315 | — | 参考 |
| s14_4b_tess | — | 字幕帰属: 学生ロジスティック | 9 | — | student acc 0.333 | ルール max 0.3333 / 教師 0.889 | 不採用（ルール同等以下） |

- 要約: 最新の s14 2B 教師ラベル（train_wiki 31 ページ中 RapidOCR 25 / tesseract 19 ページで一致）で学習した学生は、RapidOCR 条件でルール C .294（10/34）に対し LR .265（9/34, p=1.0）・MLP8 .294（10/34, p=1.0）、tesseract 条件でルール C .324（11/34）に対し LR .147（5/34, p=0.031 で有意に悪化）・MLP8 .294（10/34, p=1.0）。教師参照は .353（12/34）。**どの学生も既存ルールを統計的に上回らない → 不採用**。
- 字幕帰属は教師 1.000（9/9）が語彙ルール .333 を上回る（p=0.031）が、教師ラベルで学習した学生ロジスティックは eval .333 でルール同等に留まり **不採用**。
- 旧 2B 疑似ラベルの small run（prior2b_*）でも RapidOCR 条件 4/15 vs ルール 3/15 の 1 ページ差（p=1.0）で不採用。
- 蒸留前後比較の結論: **今回の教師ラベル・OCR 条件では、小型学生が既存ルールを統計的に上回る証拠は得られなかった**。`models/` のモデルは研究記録であり Android には入れない。

## 6. Android 移植性

- 蒸留モデル（不採用の研究記録）はすべて JSON 1〜2KB（headline LR 674B / NPZ 863B / MLP8 2015B / attribution 716B）、合計 約 9KB で **10MB 予算を大きくクリア**。純 Java の線形・MLP 実装で推論可能。
- パリティ: numpy 純実装 vs sklearn の一致を確認（各 run 8/8 ページ、`DISTILLATION_REPORT.md` §2）。
- 既存 Engawa の ML Kit OCR / Accessibility / ScreenChangeAnalyzer / Prompts / AutonomyPerception / ApiCostGate / Stage 3 検索を再利用する設計（`ANDROID_INTEGRATION_HANDOFF.md`）。実機評価は未実施。**今回の結果では Android に追加する蒸留モデルは無し**。

## 7. 会話・記憶への接続仕様

- `CONVERSATION_MEMORY_INTEGRATION.md` に `ScreenObservation` 契約、観測/推論分離、事実 ID、広告の記憶除外、削除・拒否契約、自発発話ゲートとの接続を記載。

## 8. 不採用モデル・失敗理由（要約）

| モデル/手法 | 判定 | 理由 |
|---|---|---|
| OmniParser v2.0 | 不採用 | 共視聴に不要・重量・コード CC-BY-4.0 と重み MIT の混在・実行せず |
| ShowUI-2B / UI-TARS / UI-TARS-1.5-7B | 不採用（対象外） | アプリ操作・自動実行は研究対象外 |
| Qwen3-VL-8B / 32B | 未実行 | T4 15.6GB VRAM に fp16 重みが収まらない（8B）/ 予算外（32B）。L4/A100 スロット未取得 |
| PaddleOCR PP-OCRv5 / PP-StructureV3 / Qwen3-Embedding / Qwen3-Reranker | 参照のみ | 重量・容量 >10MB・RapidOCR 代理のみ実行 |
| DINOv2 埋め込みによる重複検出 | 不採用 | テンプレート類似支配で NN Recall@1 0.25（dHash 0.0、SimHash 0.75） |
| 見出し蒸留学生（LR/MLP8） | 不採用 | s14 2B 教師ラベル: RapidOCR ルール .294 vs LR .265 / MLP8 .294（p=1.0）、tesseract ルール .324 vs LR .147（p=.031 悪化）/ MLP8 .294（p=1.0）。教師参照 .353 |
| 帰属スコアラ（tiny logistic） | 不採用 | 教師 1.000 だが学生は eval .333 でルール .333 と同等（n=9） |
| 重要度判断の蒸留 | 未実施 | 専用ラベル・教師優位の確認なし |
| 詳細: `MODEL_COMPARISON.csv`, `FAILURE_CASES.json` |


# 評価レポート（Stage 14 Phase 5）

5 つの評価軸（未知サイト一般化 / 多言語 OCR / 意味情報の保持率 / 重複削減率 / 蒸留前後比較）＋ Android 移植性・会話/記憶接続・不採用理由を整理する。

## 1. 未知サイト・未知レイアウトでの一般化

### 1.1 Web（host 単位で disjoint: train_wiki 31 / eval_web 33 / eval_unknown 10、スクショ 31/25/10）

| 手法 | train_wiki headline hit | eval_web headline hit | eval_unknown headline hit | eval_web output retention | eval_unknown output retention |
|---|---:|---:|---:|---:|---:|
| tesseract.js OCR+layout | 0.129 | 0.080 | 0.200 | 0.124 | 0.271 |
| prior_b38293d_Qwen3-VL-2B (VLM) | 0.875 | 0.300 | 0.333 | 0.300 | 0.325 |

- 解釈: tesseract OCR+レイアウトは既知 Wiki ですら headline hit 0.129、非 Wiki サイトで 0.080–0.200 と低い。旧 Qwen3-VL-2B は train_wiki で 0.875 と高いが、eval_web 0.300 / eval_unknown 0.333 に大きく低下し、**既知テンプレート依存**が確認された。
- SNS 未知レイアウト（train_layout 24 vs eval unseen 20）は `TEACHER_COMPARISON_REPORT.md` §3 を参照。

## 2. 多言語 OCR 性能（Web 66 スクリーンショット、DOM 弱ラベル基準）

| OCR | lang | n | headline hit | body precision | mean conf | mean chars |
|---|---|---:|---:|---:|---:|---:|
| tesseract.js | en | 29 | 0.276 | 0.228 | 79.9 | 728 |
| tesseract.js | ja | 18 | 0.000 | 0.177 | 79.3 | 618 |
| tesseract.js | zh-hans | 9 | 0.000 | 0.203 | 67.6 | 442 |
| tesseract.js | zh-hant | 10 | 0.000 | 0.109 | 49.5 | 418 |

- RapidOCR（PaddleOCR PP-OCR ONNX）は本レポート生成時点では未取得。tesseract.js の CJK 結果（ja/zh 見出し命中 0.000）は既存 ML Kit OCR の代理にならない。

- prior_b38293d_Qwen3-VL-2B VLM の Web 言語別（eval pages, by_lang）: {"en": {"n_valid": 14, "headline_hit_rate_vs_dom": 0.6429, "language_accuracy": 1.0, "headline_f1_mean": 0.6456}, "ja": {"n_valid": 9, "headline_hit_rate_vs_dom": 0.4444, "language_accuracy": 1.0, "headline_f1_mean": 0.4516}, "zh-hans": {"n_valid": 5, "headline_hit_rate_vs_dom": 0.6, "language_accuracy": 1.0, "headline_f1_mean": 0.5714}, "zh-hant": {"n_valid": 4, "headline_hit_rate_vs_dom": 0.75, "language_accuracy": 1.0, "headline_f1_mean": 0.7143}}

## 3. 意味情報の保持率

定義: 参照テキスト（DOM の h1/title + 先頭 3 段落の先頭 400 字、弱ラベル）のトークンのうち、出力テキストに含まれる割合（CJK 2-gram + 英数字語）。

| 手法 | train_wiki | eval_web | eval_unknown |
|---|---:|---:|---:|
| tesseract.js OCR 全文 | 0.132 | 0.124 | 0.271 |
| prior_b38293d_Qwen3-VL-2B VLM（headline+summary+key_facts） | 0.246 | 0.300 | 0.325 |

- 参考: VLM の `summary_grounding_proxy_mean`（要約+key_facts トークンのうち DOM 本文に含まれる割合）は prior_b38293d_Qwen3-VL-2B: eval_web 0.518。
- 保持率は要約が短いほど低下する指標であり、長い OCR 全文が有利になる点に注意（precision 側の裏返し）。重要情報の保持は人間評価なしのため未確定。

## 4. 重複削減率

- 合成 SNS の近傍重複（同一本文・別著者、4 対）: OCR テキスト SimHash（prior b38293d）NN Recall@1 **0.75**、正例平均ハミング 16.0 vs 負例 25.7（差 9.7）。
- DINOv2-small 埋め込み（Stage 14 実測、227 画面）: 正例平均コサイン **1.000**・負例平均 0.763、NN Recall@1 **0.250**。テンプレート類似が支配的なため、埋め込み単独の重複検出は不向き。
- 結論: **本文抽出後のテキスト SimHash** を重複削減に使い、DINOv2 は言語をまたぐ同一概念の検索（hits@1 0.625 vs dHash 0.500）に使う。
- 重複削減率（重複投稿・再表示の抑制）は合成リプレイ（prior f01dc7c）で平均 0.908・最小 0.863 の記録があるが、Stage 14 の実データでの再計測は行っていない（未計測と明記）。

## 5. 蒸留前後比較

- [prior2b_tess / tesseract] LR_teacher_distilled: eval headline hit 0.000 / F1 0.000 (train_wiki pages=)
- [prior2b_tess / tesseract] MLP8_teacher_distilled: eval headline hit 0.200 / F1 0.207 (train_wiki pages=)
- [prior2b_tess / tesseract] heuristic_C_font_rank: eval headline hit 0.267 / F1 0.265 (train_wiki pages=)
- [prior2b_tess / tesseract] teacher_vlm_reference: eval headline hit 0.333 / F1 0.340 (train_wiki pages=)
- [prior2b_tess] attribution: student 0.333, lexical rules {"token_overlap": 0.3333, "idf_overlap": 0.3333, "jaccard": 0.3333, "title_len_prior(longer)": 0.1111}, teacher —

- 採用判定の詳細は `DISTILLATION_REPORT.md`。**eval で既存ルールを上回らなかった学生モデルは不採用**。

## 6. Android 移植性

- 蒸留モデルはすべて JSON 1〜2KB（headline LR 672B / MLP8 2,017B / attribution <1KB）、FP32 でも 10KB 未満で **10MB 予算を大きくクリア**。純 Java の線形・MLP 実装で推論可能。
- パリティ: numpy 純実装 vs sklearn の一致を確認（`DISTILLATION_REPORT.md` §2）。INT8 量子化は Stage 13 と同様に per-vector 対称量子化が可能（必要なら追加）。
- 既存 Engawa の ML Kit OCR / Accessibility / ScreenChangeAnalyzer / Prompts / AutonomyPerception / ApiCostGate / Stage 3 検索を再利用する設計（`ANDROID_INTEGRATION_HANDOFF.md`）。実機評価は未実施。

## 7. 会話・記憶への接続仕様

- `CONVERSATION_MEMORY_INTEGRATION.md` に `ScreenObservation` 契約、観測/推論分離、事実 ID、広告の記憶除外、削除・拒否契約、自発発話ゲートとの接続を記載。

## 8. 不採用モデル・失敗理由（要約）

| モデル/手法 | 判定 | 理由 |
|---|---|---|
| OmniParser v2.0 | 不採用 | 共視聴に不要・重量・コード CC-BY-4.0 と重み MIT の混在・GPU 未実行 |
| ShowUI-2B / UI-TARS / UI-TARS-1.5-7B | 不採用（対象外） | アプリ操作・自動実行は研究対象外 |
| Qwen3-VL-32B | 未実行 | リソース・予算外 |
| PaddleOCR PP-OCRv5 / PP-StructureV3 / Qwen3-Embedding / Qwen3-Reranker | 参照のみ | 重量・容量 >10MB・RapidOCR 代理のみ実行 |
| DINOv2 埋め込みによる重複検出 | 不採用 | テンプレート類似支配で NN Recall@1 0.25（SimHash 0.75） |
| 見出し蒸留学生（tesseract OCR 条件） | 不採用（暫定） | eval でルールに負けた（`DISTILLATION_REPORT.md`） |
| 重要度判断の蒸留 | 未実施 | 専用ラベル・教師優位の確認なし |
| 詳細: `MODEL_COMPARISON.csv`, `FAILURE_CASES.json` |


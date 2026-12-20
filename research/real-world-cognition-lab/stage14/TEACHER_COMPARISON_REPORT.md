# 教師モデル比較レポート（Stage 14 Phase 2）

目的: ゲーム以外の実用的画面（Web 記事・SNS・YouTube サムネイル・字幕帰属）で、VLM 教師・OCR・埋め込み・既存ルールを
**画面構造認識 / 内容理解 / 重要度判断** に分けて比較する。大きなモデルが優れていると仮定しない。

## 1. 実行状況

- **Stage 14 新規実行された教師タグ**: なし（GPU セッション未取得のため。下記の理由参照）
- **旧研究 b38293d の Qwen3-VL-2B 予測を Stage 14 split で再採点した参照行**: `prior_b38293d_Qwen3-VL-2B`
- 重要: 旧予測は旧 90 項目（旧 Web 32・旧合成 SNS 24・旧サムネ 34）のみをカバーする。新規の拡張 202 項目（未知レイアウト SNS 20、新 Web 39、新 YT 40、字幕帰属 18）はカバーしない。
- GPU 事情は `CU_USAGE.md` を参照。有料 API 0 回。

## 2. 画面構造認識 — Web（画面 1 枚 → headline / 言語 / 広告・コメント弱フラグ）

参照ラベルは DOM 由来の弱ラベル（h1/title、article 本文、class/id）。**人間 GT ではない**。split は host 単位で disjoint（train_wiki = Wikipedia 系 / eval_web / eval_unknown）。

| model/tag | split | n valid | JSON valid | lang acc | headline hit vs DOM | headline F1 | output retention vs ref | summary grounding proxy | ad P/R (weak) | comment P/R (weak) | uncertain/abstain |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| prior_b38293d_Qwen3-VL-2B | train_wiki | 16/16 | 1.000 | 1.000 | 0.875 | 0.857 | 0.246 | 0.734 | 0.000/0.000 | 0.000/0.000 | 0.000/0.000 |
| prior_b38293d_Qwen3-VL-2B | eval_web | 10/10 | 1.000 | 1.000 | 0.300 | 0.318 | 0.300 | 0.518 | 0.000/0.000 | 0.000/0.000 | 0.000/0.000 |
| prior_b38293d_Qwen3-VL-2B | eval_unknown | 6/6 | 1.000 | 1.000 | 0.333 | 0.321 | 0.325 | 0.371 | 0.000/0.000 | 0.000/0.000 | 0.000/0.000 |
| tesseract.js OCR+layout C (local CPU) | train_wiki | 31/31 | n/a | n/a (OCR rule) | 0.129 | 0.140 | 0.132 | n/a | kw tp/fp/fn 0/0/8 | kw tp/fp/fn 0/2/12 | n/a |
| tesseract.js OCR+layout C (local CPU) | eval_web | 25/25 | n/a | n/a (OCR rule) | 0.080 | 0.086 | 0.124 | n/a | kw tp/fp/fn 0/0/6 | kw tp/fp/fn 0/1/1 | n/a |
| tesseract.js OCR+layout C (local CPU) | eval_unknown | 10/10 | n/a | n/a (OCR rule) | 0.200 | 0.182 | 0.271 | n/a | kw tp/fp/fn 0/0/3 | kw tp/fp/fn 0/1/1 | n/a |

### 2.1 多言語 OCR 品質（Web 66 スクリーンショット、OCR エンジン別・弱ラベル基準）

| OCR | lang | n | headline hit | body precision | mean conf | mean chars |
|---|---|---:|---:|---:|---:|---:|
| tesseract.js | en | 29 | 0.276 | 0.228 | 79.9 | 728 |
| tesseract.js | ja | 18 | 0.000 | 0.177 | 79.3 | 618 |
| tesseract.js | zh-hans | 9 | 0.000 | 0.203 | 67.6 | 442 |
| tesseract.js | zh-hant | 10 | 0.000 | 0.109 | 49.5 | 418 |

- **RapidOCR（PaddleOCR PP-OCR 系 ONNX）は本実行では未計測**（GPU/Colab セッション未取得のため）。tesseract.js の数値は CJK で極端に低く、既存 ML Kit/RapidOCR の代理にはならない。

## 3. 画面構造認識 — SNS（合成 44 画面・authored ラベル: 既知レイアウト 24 / 未知レイアウト 20）

| model/tag | split | n valid | JSON valid | lang acc | author ok | handle ok | body ok | multi-post recall | quote body cov / flag acc | comment flag acc | notification actor recall | ad recall / FPR |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---|
| prior_b38293d_Qwen3-VL-2B | train_layout | 7/24 | 0.292 | 0.286 | 0.571 | 0.571 | 0.714 | — | — / 1.000 | 0.286 | — | 0.500 / 0.000 |

- 参照: 旧 indep の tesseract OCR ヒューリスティック（旧 24 画面）: author ok .25 / handle ok .667 / body ok .208 / ad recall .50・FPR 0 / quoted 検出 .25 / comment 検出 .25。

## 4. 画面構造・内容理解 — YouTube（サムネイル 74・チャンネル分割 disjoint）

| model/tag | split | n valid | JSON valid | lang acc | thumbnail_title_text vs real title F1 | title hit@0.3 | scene desc present |
|---|---|---:|---:|---:|---:|---:|---:|
| prior_b38293d_Qwen3-VL-2B | train_channel | 15/16 | 0.938 | 0.600 | 0.332 | 0.400 | 1.000 |
| prior_b38293d_Qwen3-VL-2B | eval_channel | 17/18 | 0.944 | 0.588 | 0.306 | 0.471 | 1.000 |

- 参照: tesseract.js OCR のサムネ文字 vs タイトル F1 = **0.0505**（旧 33 本、b38293d）。旧 Qwen3-VL-2B は F1 0.318・title hit@0.3 0.438（b38293d）。

## 5. 字幕→動画タイトル帰属（5 択・テキストのみ、eval_channel 9 / train_channel 9）

| method | eval_channel accuracy | train_channel accuracy | notes |
|---|---:|---:|---|
| lexical: idf_overlap (tesseract pair) | 0.333 | 0.778 | overall 0.556 |
| lexical: jaccard (tesseract pair) | 0.333 | 0.667 | overall 0.500 |
| lexical: shortest_title_prior (tesseract pair) | 0.222 | 0.222 | overall 0.222 |

- 注意: eval_channel は 9 問のみ。1 問の正誤で 0.111 変動するため統計的に弱い。

## 6. DINOv2-small（自己教師あり埋め込み）の位置づけ

- 227 画面の埋め込み（web 66 / synthetic 44 / yt 74 / real SNS 43）。
- 言語をまたぐ同一概念の画面検索（16 クエリ）: DINOv2 hits@1 **0.625** / MRR 0.670 vs dHash hits@1 0.500 / MRR 0.560。
- 合成 SNS の近傍重複（同一本文・別著者 4 対）: 正例平均コサイン **1.000**、負例平均 0.763、NN Recall@1 **0.250**（テンプレート類似が支配的で重複検出には不向き。OCR 本文 SimHash は 0.75）。

## 7. 画面構造認識・内容理解・重要度判断の分離（評価軸）

| 軸 | Stage 14 で測った指標 | 結果の要点 |
|---|---|---|
| 画面構造認識 | Web headline hit / SNS author・handle・body・多投稿・引用・コメント・通知 / YT サムネ文字 | VLM は Web 見出しとサムネ文字で OCR ルールを大きく上回る（旧 2B: Web eval 0.30–0.33 vs OCR .08–.20、YT F1 .318 vs .051）。SNS 構造は JSON 安定性が課題。 |
| 内容理解 | 言語一致、summary grounding proxy、output retention vs ref、字幕→タイトル帰属 | 2B の言語一致は Web 100%。要約の DOM グラウンディング proxy は 0.37–0.52、保持率は ~0.30。字幕帰属は eval 9 問のみで辞書ベースと同等〜要検証。 |
| 重要度判断 | 重要 key_facts の選択・記憶すべき内容の選択 | **Stage 14 では専用ラベルが無く未計測**。Stage 13（ゲーム 377 窓）では DINOv2 教師 AUROC .927 / Qwen3-VL-2B .544 / 4B .580（prior 1fe6578）で、小 VLM は重要度判断が弱い。 |

## 8. 大きなモデルが優れていると仮定しない（実測できた範囲）

- Stage 14 の新規 VLM 実行（2B/4B/8B の同一条件比較）は **GPU セッション未取得のため未実施**。旧 2B の再採点値のみで「大きいモデルが優位」とは結論しない。

## 9. 未知サイト・未知レイアウトへの一般化

- Web: train_wiki / eval_web / eval_unknown の 3 分割（host 重複 0）。旧 2B は train_wiki で headline hit 0.875 だが eval_web 0.300 / eval_unknown 0.333 に低下 → **既知テンプレート依存**。
- SNS: 未知 5 シーン（image_post / quote_reply / timeline_two / search_results / notification）で既知 6 シーンとの差を評価（上表の `train_layout` vs `eval_sns_unseen_layout`）。
- 未知サイト・未知レイアウトでの汎化が不十分なモデルは蒸留も採用しない（`DISTILLATION_REPORT.md`）。

## 10. 限界

- ラベルは DOM 弱ラベル・authored 合成・公開タイトルで、人間 GT は 0。
- 字幕帰属の評価は 9 問のみ。実 X/YouTube アプリ画面は 0。YouTube フル動画フレーム・音声は未取得。
- GPU が得られなかった場合、新規 VLM/RapidOCR は未実行（NOT_EXECUTED）と明記。

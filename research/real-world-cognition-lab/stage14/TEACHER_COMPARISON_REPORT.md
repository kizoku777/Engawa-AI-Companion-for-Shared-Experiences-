# 教師モデル比較レポート（Stage 14 Phase 2）

目的: ゲーム以外の実用的画面（Web 記事・SNS・YouTube サムネイル・字幕帰属）で、VLM 教師・OCR・埋め込み・既存ルールを
**画面構造認識 / 内容理解 / 重要度判断** に分けて比較する。大きなモデルが優れていると仮定しない。

## 1. 実行状況

- **Stage 14 新規実行された教師タグ**: `s14_Qwen3-VL-2B`, `s14_Qwen3-VL-4B`
- **旧研究 b38293d の Qwen3-VL-2B 予測を Stage 14 split で再採点した参照行**: `prior_b38293d_Qwen3-VL-2B`
- 重要: 新規実行タグは拡張 202 項目（Web 66 画面 + 字幕帰属 18 = 184 画像/テキスト項目、SNS 44 画面、YT サムネ 74 枚）をカバーする。
- GPU 事情は `CU_USAGE.md` を参照。有料 API 0 回。

## 2. 画面構造認識 — Web（画面 1 枚 → headline / 言語 / 広告・コメント弱フラグ）

参照ラベルは DOM 由来の弱ラベル（h1/title、article 本文、class/id）。**人間 GT ではない**。split は host 単位で disjoint（train_wiki = Wikipedia 系 / eval_web / eval_unknown）。

| model/tag | split | n valid | JSON valid | lang acc | headline hit vs DOM | headline F1 | output retention vs ref | summary grounding proxy | ad P/R (weak) | comment P/R (weak) | uncertain/abstain |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|---|
| prior_b38293d_Qwen3-VL-2B | train_wiki | 16/16 | 1.000 | 1.000 | 0.875 | 0.857 | 0.246 | 0.734 | 0.000/0.000 | 0.000/0.000 | 0.000/0.000 |
| prior_b38293d_Qwen3-VL-2B | eval_web | 10/10 | 1.000 | 1.000 | 0.300 | 0.318 | 0.300 | 0.518 | 0.000/0.000 | 0.000/0.000 | 0.000/0.000 |
| prior_b38293d_Qwen3-VL-2B | eval_unknown | 6/6 | 1.000 | 1.000 | 0.333 | 0.321 | 0.325 | 0.371 | 0.000/0.000 | 0.000/0.000 | 0.000/0.000 |
| s14_Qwen3-VL-2B | train_wiki | 31/31 | 1.000 | 1.000 | 0.774 | 0.773 | 0.240 | 0.733 | 0.000/0.000 | 0.000/0.000 | 0.000/0.000 |
| s14_Qwen3-VL-2B | eval_web | 25/25 | 1.000 | 0.960 | 0.280 | 0.335 | 0.305 | 0.565 | 1.000/0.062 | 0.000/0.000 | 0.000/0.000 |
| s14_Qwen3-VL-2B | eval_unknown | 10/10 | 1.000 | 0.800 | 0.500 | 0.478 | 0.425 | 0.476 | 0.000/0.000 | 0.000/0.000 | 0.000/0.000 |
| s14_Qwen3-VL-4B | train_wiki | 31/31 | 1.000 | 1.000 | 0.806 | 0.709 | 0.211 | 0.643 | 0.000/0.000 | 0.000/0.000 | 0.000/0.000 |
| s14_Qwen3-VL-4B | eval_web | 25/25 | 1.000 | 0.960 | 0.280 | 0.281 | 0.231 | 0.494 | 1.000/0.188 | 0.000/0.000 | 0.000/0.000 |
| s14_Qwen3-VL-4B | eval_unknown | 10/10 | 1.000 | 0.900 | 0.400 | 0.369 | 0.325 | 0.376 | 0.000/0.000 | 0.000/0.000 | 0.000/0.000 |
| tesseract.js OCR+layout C (local CPU) | train_wiki | 31/31 (見出し ref 31, 本文 ref 31) | n/a | n/a (OCR rule) | 0.355 | 0.362 | 0.263 | n/a | kw tp/fp/fn 0/0/17 | kw tp/fp/fn 0/2/20 | n/a |
| tesseract.js OCR+layout C (local CPU) | eval_web | 25/25 (見出し ref 25, 本文 ref 24) | n/a | n/a (OCR rule) | 0.240 | 0.264 | 0.355 | n/a | kw tp/fp/fn 0/0/16 | kw tp/fp/fn 0/1/2 | n/a |
| tesseract.js OCR+layout C (local CPU) | eval_unknown | 10/10 (見出し ref 9, 本文 ref 7) | n/a | n/a (OCR rule) | 0.556 | 0.536 | 0.507 | n/a | kw tp/fp/fn 0/0/4 | kw tp/fp/fn 0/1/1 | n/a |
| RapidOCR PP-OCR + layout C (Colab CPU) | train_wiki | 31/31 (見出し ref 31, 本文 ref 31) | n/a | n/a (OCR rule) | 0.419 | 0.377 | 0.285 | n/a | kw tp/fp/fn 0/0/17 | kw tp/fp/fn 0/2/20 | n/a |
| RapidOCR PP-OCR + layout C (Colab CPU) | eval_web | 25/25 (見出し ref 25, 本文 ref 24) | n/a | n/a (OCR rule) | 0.240 | 0.224 | 0.466 | n/a | kw tp/fp/fn 0/0/16 | kw tp/fp/fn 0/2/2 | n/a |
| RapidOCR PP-OCR + layout C (Colab CPU) | eval_unknown | 10/10 (見出し ref 9, 本文 ref 7) | n/a | n/a (OCR rule) | 0.444 | 0.433 | 0.582 | n/a | kw tp/fp/fn 0/0/4 | kw tp/fp/fn 0/1/1 | n/a |

### 2.1 多言語 OCR 品質（Web 66 スクリーンショット、OCR エンジン別・弱ラベル基準）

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

- 注: 本文 precision / 出力保持率は本文 DOM 参照があるページのみ（n_body_ref）で集計。新規 39 ページのうちスクリーンショット成功 34 ページ。初回収集で新規ページの本文 HTML を保存していなかったため 35 ページ分を再取得して補完した（`scripts/refetch_s14_dom.py`）。スクリーンショット 66 ページのうち見出し参照あり 65（旧 `gnu_home` のみ DOM なし）、本文参照あり 62（`hackernews`, `archive_org`, `gnu_home`, `s14_kernel_org` は本文参照なし）。`n_head_ref` は見出し参照（h1/title）があるページ数。

#### 2.2 同一ページでの対応比較（教師が valid かつ DOM 見出し参照ありのページのみ）

- **prior_b38293d_Qwen3-VL-2B** vs tesseract: train_wiki n=16 OCR 0.250 vs teacher 0.875, eval_web n=10 OCR 0.200 vs teacher 0.300, eval_unknown n=5 OCR 0.400 vs teacher 0.400
- **prior_b38293d_Qwen3-VL-2B** vs RapidOCR: train_wiki n=16 OCR 0.438 vs teacher 0.875, eval_web n=10 OCR 0.200 vs teacher 0.300, eval_unknown n=5 OCR 0.200 vs teacher 0.400
- **s14_Qwen3-VL-2B** vs tesseract: train_wiki n=31 OCR 0.355 vs teacher 0.774, eval_web n=25 OCR 0.240 vs teacher 0.280, eval_unknown n=9 OCR 0.556 vs teacher 0.556
- **s14_Qwen3-VL-2B** vs RapidOCR: train_wiki n=31 OCR 0.419 vs teacher 0.774, eval_web n=25 OCR 0.240 vs teacher 0.280, eval_unknown n=9 OCR 0.444 vs teacher 0.556
- **s14_Qwen3-VL-4B** vs tesseract: train_wiki n=31 OCR 0.355 vs teacher 0.806, eval_web n=25 OCR 0.240 vs teacher 0.280, eval_unknown n=9 OCR 0.556 vs teacher 0.444
- **s14_Qwen3-VL-4B** vs RapidOCR: train_wiki n=31 OCR 0.419 vs teacher 0.806, eval_web n=25 OCR 0.240 vs teacher 0.280, eval_unknown n=9 OCR 0.444 vs teacher 0.444

## 3. 画面構造認識 — SNS（合成 44 画面・authored ラベル: 既知レイアウト 24 / 未知レイアウト 20）

| model/tag | split | n valid | JSON valid | lang acc | author ok | handle ok | body ok | multi-post recall | quote body cov / flag acc | comment flag acc | notification actor recall | ad recall / FPR |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---|
| prior_b38293d_Qwen3-VL-2B | train_layout | 7/24 | 0.292 | 0.286 | 0.571 | 0.571 | 0.714 | — | — / 1.000 | 0.286 | — | 0.500 / 0.000 |
| s14_Qwen3-VL-2B | train_layout | 13/24 | 0.542 | 0.385 | 0.462 | 0.462 | 0.692 | — | — / 1.000 | 0.923 | — | 0.250 / 0.000 |
| s14_Qwen3-VL-2B | eval_sns_unseen_layout | 10/20 | 0.500 | 0.500 | 1.000 | 1.000 | 0.600 | 1.000 | 0.500 / 0.800 | 0.700 | 1.000 | — / 0.000 |
| s14_Qwen3-VL-4B | train_layout | 21/24 | 0.875 | 0.476 | 0.619 | 0.619 | 0.667 | — | 0.769 / 0.714 | 0.191 | — | 1.000 / 0.000 |
| s14_Qwen3-VL-4B | eval_sns_unseen_layout | 12/20 | 0.600 | 0.500 | 1.000 | 0.583 | 0.500 | 0.750 | — / 1.000 | 0.333 | 1.000 | — / 0.000 |

- 参照: 旧 indep の tesseract OCR ヒューリスティック（旧 24 画面）: author ok .25 / handle ok .667 / body ok .208 / ad recall .50・FPR 0 / quoted 検出 .25 / comment 検出 .25。

## 4. 画面構造・内容理解 — YouTube（サムネイル 74・チャンネル分割 disjoint）

| model/tag | split | n valid | JSON valid | lang acc | thumbnail_title_text vs real title F1 | title hit@0.3 | scene desc present |
|---|---|---:|---:|---:|---:|---:|---:|
| prior_b38293d_Qwen3-VL-2B | train_channel | 15/16 | 0.938 | 0.600 | 0.332 | 0.400 | 1.000 |
| prior_b38293d_Qwen3-VL-2B | eval_channel | 17/18 | 0.944 | 0.588 | 0.306 | 0.471 | 1.000 |
| s14_Qwen3-VL-2B | train_channel | 31/32 | 0.969 | 0.677 | 0.331 | 0.419 | 1.000 |
| s14_Qwen3-VL-2B | eval_channel | 40/42 | 0.952 | 0.625 | 0.303 | 0.450 | 1.000 |
| s14_Qwen3-VL-4B | train_channel | 32/32 | 1.000 | 0.656 | 0.244 | 0.375 | 1.000 |
| s14_Qwen3-VL-4B | eval_channel | 42/42 | 1.000 | 0.619 | 0.240 | 0.309 | 1.000 |

- 参照: tesseract.js OCR のサムネ文字 vs タイトル F1 = **0.0505**（旧 33 本、b38293d）。旧 Qwen3-VL-2B は F1 0.318・title hit@0.3 0.438（b38293d）。

## 5. 字幕→動画タイトル帰属（5 択・テキストのみ、eval_channel 9 / train_channel 9）

| method | eval_channel accuracy | train_channel accuracy | notes |
|---|---:|---:|---|
| s14_Qwen3-VL-2B (VLM teacher text-only) | 1.000 (n=9) | 0.889 | teacher pseudo-label choice parsed from JSON |
| s14_Qwen3-VL-4B (VLM teacher text-only) | 0.889 (n=9) | 0.889 | teacher pseudo-label choice parsed from JSON |
| lexical: idf_overlap (tesseract pair) | 0.333 | 0.778 | overall 0.556 |
| lexical: jaccard (tesseract pair) | 0.333 | 0.667 | overall 0.500 |
| lexical: shortest_title_prior (tesseract pair) | 0.222 | 0.222 | overall 0.222 |
| lexical: idf_overlap (rapidocr pair) | 0.333 | 0.778 | overall 0.556 |
| lexical: jaccard (rapidocr pair) | 0.333 | 0.667 | overall 0.500 |
| lexical: shortest_title_prior (rapidocr pair) | 0.222 | 0.222 | overall 0.222 |

- 注意: eval_channel は 9 問のみ。1 問の正誤で 0.111 変動するため統計的に弱い。

## 6. DINOv2-small（自己教師あり埋め込み）の位置づけ

- 227 画面の埋め込み（web 66 / synthetic 44 / yt 74 / real SNS 43）。
- 言語をまたぐ同一概念の画面検索（16 クエリ）: DINOv2 hits@1 **0.625** / MRR 0.670 vs dHash hits@1 0.500 / MRR 0.560。
- 合成 SNS の近傍重複（同一本文・別著者 4 対）: 正例平均コサイン **1.000**、負例平均 0.763、NN Recall@1 **0.250**（テンプレート類似が支配的で重複検出には不向き。OCR 本文 SimHash は 0.75）。

## 7. 画面構造認識・内容理解・重要度判断の分離（評価軸）

| 軸 | Stage 14 で測った指標 | 結果の要点 |
|---|---|---|
| 画面構造認識 | Web headline hit / SNS author・handle・body・多投稿・引用・コメント・通知 / YT サムネ文字 | Web 見出しは **既知 Wiki では VLM が OCR ルールを大きく上回るが（2B .774 / 4B .806 vs OCR .355–.419）、未知サイト eval ではほぼ同等**（§2.2 の同一ページ比較）。サムネ文字は VLM F1 ≈ .24–.30 vs OCR .051。SNS 構造は JSON valid が 2B ~.50、4B .875（既知）/.600（未知）と不安定でモデル依存。 |
| 内容理解 | 言語一致、summary grounding proxy、output retention vs ref、字幕→タイトル帰属 | VLM の言語一致は Web .80–1.00、要約グラウンディング proxy は .48–.73。要約ベースの保持率は短い出力のため OCR 全文より低く出る（.24–.42、参考値）。字幕→タイトル帰属は VLM 1.000（eval 9 問）vs 語彙規則 .333。 |
| 重要度判断 | 重要 key_facts の選択・記憶すべき内容の選択 | **Stage 14 では専用ラベルが無く未計測**。Stage 13（ゲーム 377 窓）では DINOv2 教師 AUROC .927 / Qwen3-VL-2B .544 / 4B .580（prior 1fe6578）で、小 VLM は重要度判断が弱い。 |

## 8. 大きなモデルが優れていると仮定しない（実測できた範囲）

- Stage 14 新規実行タグ: s14_Qwen3-VL-2B, s14_Qwen3-VL-4B。下表のとおりタスク別に優劣を確認（総合点で自動的に大きいモデルを採用しない）。

| tag | web eval_web headline hit | web eval_unknown headline hit | sns unseen JSON valid | sns unseen body ok | yt eval title F1 | attr eval acc |
|---|---:|---:|---:|---:|---:|---:|
| s14_Qwen3-VL-2B | 0.280 | 0.500 | 0.500 | 0.600 | 0.303 | 1.000 |
| s14_Qwen3-VL-4B | 0.280 | 0.400 | 0.600 | 0.500 | 0.240 | 0.889 |

**2B vs 4B のタスク別比較**（s14_Qwen3-VL-2B vs s14_Qwen3-VL-4B、同じ 202 項目・同じ T4 fp16・同じプロンプト）:

- train_wiki Web headline: 2B 0.774 / 4B 0.806 → 4B
- eval_web Web headline: 2B 0.280 / 4B 0.280 → tie
- eval_unknown Web headline: 2B 0.500 / 4B 0.400 → 2B
- eval_web summary grounding: 2B 0.565 / 4B 0.494 → 2B
- SNS train JSON valid: 2B 0.542 / 4B 0.875 → 4B
- SNS unseen JSON valid: 2B 0.500 / 4B 0.600 → 4B
- SNS train ad recall: 2B 0.250 / 4B 1.000 → 4B
- SNS unseen body ok: 2B 0.600 / 4B 0.500 → 2B
- YT thumb F1 (eval): 2B 0.303 / 4B 0.240 → 2B
- YT thumb title hit@0.3 (eval): 2B 0.450 / 4B 0.309 → 2B
- attribution eval acc: 2B 1.000 / 4B 0.889 → 2B

- 結論: **大きい 4B が全タスクで優位ではない**。4B は SNS の JSON 妥当性（train .875 vs .542、unseen .600 vs .500）・既知レイアウトの広告 recall（1.000 vs .250）・train_wiki Web 見出し（.806 vs .774）で優位。一方 2B は YT サムネ文字 F1（.303 vs .240）・字幕帰属（1.000 vs .889）・未知サイト Web 見出し（eval_unknown .500 vs .400）・要約グラウンディング proxy（eval_web .565 vs .495）で優位。未知サイト eval での OCR ルールとの差はどちらも有意でない（p=1.0）。

### 8.1 同一ページでの教師 vs OCR ルール（正確 McNemar 検定）

| teacher tag | baseline | split | n | teacher hit | OCR hit | teacher-only | OCR-only | p (両側) |
|---|---|---|---:|---:|---:|---:|---:|---:|
| prior_b38293d_Qwen3-VL-2B | tesseract | ALL | 31 | 0.613 | 0.258 | 12 | 1 | 0.0034 |
| prior_b38293d_Qwen3-VL-2B | tesseract | train_wiki | 16 | 0.875 | 0.250 | 10 | 0 | 0.002 |
| prior_b38293d_Qwen3-VL-2B | tesseract | eval_web | 10 | 0.300 | 0.200 | 1 | 0 | 1.0 |
| prior_b38293d_Qwen3-VL-2B | tesseract | eval_unknown | 5 | 0.400 | 0.400 | 1 | 1 | 1.0 |
| prior_b38293d_Qwen3-VL-2B | rapidocr | ALL | 31 | 0.613 | 0.323 | 9 | 0 | 0.0039 |
| prior_b38293d_Qwen3-VL-2B | rapidocr | train_wiki | 16 | 0.875 | 0.438 | 7 | 0 | 0.0156 |
| prior_b38293d_Qwen3-VL-2B | rapidocr | eval_web | 10 | 0.300 | 0.200 | 1 | 0 | 1.0 |
| prior_b38293d_Qwen3-VL-2B | rapidocr | eval_unknown | 5 | 0.400 | 0.200 | 1 | 0 | 1.0 |
| s14_Qwen3-VL-2B | tesseract | ALL | 65 | 0.554 | 0.339 | 20 | 6 | 0.0094 |
| s14_Qwen3-VL-2B | tesseract | train_wiki | 31 | 0.774 | 0.355 | 15 | 2 | 0.0023 |
| s14_Qwen3-VL-2B | tesseract | eval_web | 25 | 0.280 | 0.240 | 3 | 2 | 1.0 |
| s14_Qwen3-VL-2B | tesseract | eval_unknown | 9 | 0.556 | 0.556 | 2 | 2 | 1.0 |
| s14_Qwen3-VL-2B | rapidocr | ALL | 65 | 0.554 | 0.354 | 17 | 4 | 0.0072 |
| s14_Qwen3-VL-2B | rapidocr | train_wiki | 31 | 0.774 | 0.419 | 12 | 1 | 0.0034 |
| s14_Qwen3-VL-2B | rapidocr | eval_web | 25 | 0.280 | 0.240 | 3 | 2 | 1.0 |
| s14_Qwen3-VL-2B | rapidocr | eval_unknown | 9 | 0.556 | 0.444 | 2 | 1 | 1.0 |
| s14_Qwen3-VL-4B | tesseract | ALL | 65 | 0.554 | 0.339 | 18 | 4 | 0.0043 |
| s14_Qwen3-VL-4B | tesseract | train_wiki | 31 | 0.806 | 0.355 | 14 | 0 | 0.0001 |
| s14_Qwen3-VL-4B | tesseract | eval_web | 25 | 0.280 | 0.240 | 3 | 2 | 1.0 |
| s14_Qwen3-VL-4B | tesseract | eval_unknown | 9 | 0.444 | 0.556 | 1 | 2 | 1.0 |
| s14_Qwen3-VL-4B | rapidocr | ALL | 65 | 0.554 | 0.354 | 17 | 4 | 0.0072 |
| s14_Qwen3-VL-4B | rapidocr | train_wiki | 31 | 0.806 | 0.419 | 13 | 1 | 0.0018 |
| s14_Qwen3-VL-4B | rapidocr | eval_web | 25 | 0.280 | 0.240 | 3 | 2 | 1.0 |
| s14_Qwen3-VL-4B | rapidocr | eval_unknown | 9 | 0.444 | 0.444 | 1 | 1 | 1.0 |

- 注意: 参照ラベルは DOM の h1/title（弱ラベル）。ニュース等のホームページでは DOM h1 がサイト名・ロゴであり、VLM が選んだ記事見出しと意味的にずれる（例: Yahoo!ニュース / ITmedia NEWS）。このため eval_web / eval_unknown の「見出し命中」は測定ノイズが大きい。train_wiki は記事ページで h1 が記事名のため差が大きく出る。

## 9. 未知サイト・未知レイアウトへの一般化

- Web: train_wiki / eval_web / eval_unknown の 3 分割（host 重複 0）。s14_Qwen3-VL-2B は train_wiki で headline hit .774 だが eval_web .280 / eval_unknown .500 に低下（旧 2B 再採点でも train_wiki .875 → eval_web .300 / eval_unknown .333）→ **既知テンプレート依存**。OCR ルールも train_wiki .355–.419 → eval_web .240 / eval_unknown .444–.556 で、未知サイトでは VLM の優位はほぼ消える（§2.2）。
- SNS: 未知 5 シーン（image_post / quote_reply / timeline_two / search_results / notification）で既知 6 シーンとの差を評価（上表の `train_layout` vs `eval_sns_unseen_layout`）。
- 未知サイト・未知レイアウトでの汎化が不十分なモデルは蒸留も採用しない（`DISTILLATION_REPORT.md`）。

## 10. 限界

- ラベルは DOM 弱ラベル・authored 合成・公開タイトルで、人間 GT は 0。
- 字幕帰属の評価は 9 問のみ。実 X/YouTube アプリ画面は 0。YouTube フル動画フレーム・音声は未取得。
- 実行状況は `CU_USAGE.md` を参照（未実行モデルは NOT_EXECUTED と明記）。

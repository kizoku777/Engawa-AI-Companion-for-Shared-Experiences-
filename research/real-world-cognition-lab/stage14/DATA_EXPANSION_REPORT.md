# Stage 14 — 評価データ拡張レポート（Phase 1）

## 1. 方針と実データ／合成データの分離

- 対象は **公開・許諾済みデータのみ**（ログイン不要、認証制限・DRM の回避なし、公開 URL の通常取得のみ）。
- 実データと合成データはマニフェスト上で明確に分離（`origin`: `prior_b38293d` / `new_s14`, `synthetic` フラグ, `sns_synthetic` と `sns_real` を別配列）。
- 生画像・DOM HTML・字幕本文は **ephemeral temp**（`%TEMP%/opencode/sweb-data` と `s14-data`）にのみ保存し、リポジトリには
  マニフェスト・ハッシュ・派生特徴・評価結果のみを保存する。
- 学習と評価の **サイト／タイトル／チャンネル／レイアウト重複を禁止** し、`data/s14_split_assertions.json` で機械的に検査した（全項目 0 件 = `all_clean: true`）。

## 2. データセット全体（`data/s14_dataset_manifest.json`）

| 領域 | 合計 | 内訳 | 実データ／合成 |
|---|---:|---|---|
| Web ページ | **74** | `train_wiki` 31 / `eval_web` 33 / `eval_unknown` 10。スクリーンショット成功 66（train_wiki 31 / eval_web 25 / eval_unknown 10）、DOM 取得 74（うち新規 39 はメタデータ JSON。新規 39 ページ中 35 ページ分の本文 HTML を後日再取得して補完し、スクリーンショット成功 34 ページはすべて含む。`scripts/refetch_s14_dom.py`） | 実データのみ（公開ページ 39 新規追加 + 旧 35） |
| YouTube 動画 | **74** | `eval_channel` 42 / `train_channel` 32（チャンネル 71、重複なし）。公開字幕あり 18（eval 9 / train 9） | 実データのみ（新規 40 本 + 旧 34 本） |
| SNS 合成画面 | **44** | `train_layout` 24（既知 6 シーン）/ `eval_sns_unseen_layout` 20（**未知 5 シーン**） | 著者作 HTML（架空アカウント） |
| SNS 実スクリーンショット | **43** | Wikimedia Commons の Public domain / CC0 / CC BY / CC BY-SA のみ（旧 31 + 新 12）。ラベルなし | 実データ |

### 2.1 Web（多言語・未知サイト）
- 言語: train_wiki（en 11 / ja 10 / zh-Hans 5 / zh-Hant 5）、eval_web（en 15 / ja 8 / zh-Hans 6 / zh-Hant 4）、eval_unknown（en 7 / ja 2 / zh-Hant 1）。
- **サイト分割（host 単位で完全不重複）**:
  - `train_wiki` = `*.wikipedia.org`, `*.wikibooks.org`, `*.wikinews.org`（31 ページ）。学生モデルの弱教師あり学習用。
  - `eval_web` = ニュース・技術文書・Q&A・大学・政府・電子書籍・コードホスト等の非 Wiki サイト（33 ページ）。
  - `eval_unknown` = 未知デザイン・ポータル・旧式サイト・政府ポータル等（10 ページ: gnu.org, wikidata, archive.org, hatena, zenn, kernel.org, sqlite.org, w3c.org, gov.tw, simple.wikipedia.org）。
  - 検査: host 重複 0、DOM タイトル重複 0（`simple_wiki` の Main_Page はタイトル "Wikipedia" が `www.wikipedia.org` ポータルと衝突するため `eval_unknown` へ移し、host も train に含めない）。
- 新規 39 ページのうちスクリーンショット成功 34（`s14_nhk_easy`, `s14_gnu_bash_manual`, `s14_so_git_undo`, `s14_pku`, `s14_tsinghua` の 5 ページはヘッドレス撮影タイムアウト）。旧 35 ページのうち成功 32（`asahi_home`, `bbc_news`, `stackoverflow_11227809` の 3 ページは撮影タイムアウト）。合計 66。
- 新規ページの DOM 弱ラベル補完: 初回収集はメタデータ JSON（title / h1h2h3 / regions / body hash）のみ保存していたため、本文 precision・出力保持率の参照本文が新規ページで欠けていた。公開 URL を再取得して raw DOM を ephemeral `s14-data/dom_raw/` に保存（35/39 成功、スクリーンショット対象の新規 34 ページはすべて取得済み）。スクリーンショット 66 ページのうち見出し参照あり 65（旧 `gnu_home` のみ DOM なし）、本文参照あり 62（`hackernews`, `archive_org`, `gnu_home`, `s14_kernel_org` は本文参照なし）。詳細は `FAILURE_CASES.json` S14-F13。
- 既知の限界: 1 ページ = 先頭ビューポート 1 画面のみ（複数スクロール復元は未実施）。DOM 本文はページ全体のため、OCR の本文 recall は構造的に低い。

### 2.2 YouTube（チャンネル分割・字幕帰属タスク）
- 公開検索結果・oEmbed・公開サムネイル・`youtube-transcript-api`（公開字幕のみ）。
- **チャンネル単位で train/eval を完全分離**（同一チャンネルの動画が両側に現れない）: eval_channel 42 本（en 13 / ja 13 / zh-Hans 6 / zh-Hant 10）、train_channel 32 本（en 9 / ja 13 / zh-Hans 6 / zh-Hant 4）。
- 公開字幕が取れたのは 18 本（eval 9 / train 9、ja 12 / en 6）。新規 40 本は `IpBlocked` / `TranscriptsDisabled` で字幕取得 0 件（回避せずそのまま記録）。
- 字幕→動画タイトル帰属タスク用に、字幕のある 18 本それぞれについて「正解タイトル 1 + 同 split の他動画タイトル 4」の 5 択候補を決定的に生成（`data/s14_attribution_labels.json`、文字位置はシャッフル、教師入力には正解を含めない）。
- **フル動画フレーム**: YouTube 動画のダウンロードは利用規約上行っていない（取得制限の回避禁止）。したがって YouTube の「動画フレーム」入力は未取得であり、
  サムネイル（公開画像）と字幕・タイトルのみを評価対象とする。※オープンライセンス動画からのフレーム抽出は時間の都合で未実施（次段候補）。

### 2.3 SNS（合成＝正解ラベルあり／実画面＝ラベルなし）
- 合成 **44 画面**（6 既知シーン × 4 言語 = 24 + **未知 5 シーン × 4 言語 = 20**）:
  - 既知（`train_layout`）: simple_post, quote_post, reply_thread, promoted_ad, link_card, near_duplicate。
  - **未知（`eval_sns_unseen_layout`）**: image_post, quote_reply, timeline_two, search_results, notification。
  - 著者作 HTML をヘッドレス Edge で撮影。ラベルは authored（人間 GT ではない）。
  - シーン重複 0・画面 ID 重複 0 をアサート。
- 実画面 **43 枚**（Commons API、ライセンスフィルタ: Public domain 22 / CC BY-SA 4.0 12 / CC BY 4.0 5 / CC BY 3.0 3 / CC0 1）。
  ラベルなしのため OCR 記述統計・重複・埋め込み検証のみに使用し、教師の正解評価には混ぜない。

## 3. タスク定義（教師・ベースライン・学生で共通）

| タスク | 入力 | 参照ラベル（性質） | 主指標 |
|---|---|---|---|
| `web_structure` | 画面 1 枚 | DOM 由来の弱ラベル（h1/title、article 本文、class/id コンテナ）— **人間 GT ではない** | 見出し top-1 命中/F1、言語一致、要約グラウンディング代理、出力保持率、広告/コメント弱フラグ、abstain/uncertain |
| `sns_structure` | 画面 1 枚 | 合成 44 画面の authored ラベル（既知/未知レイアウト別）— **人間 GT ではない** | JSON valid、author/handle/body、複数投稿 recall、引用/コメント/通知、広告 recall/FPR |
| `yt_thumbnail` | サムネイル 1 枚 | 実動画タイトル・言語（公開メタデータ） | サムネ文字 vs 実タイトル F1 / hit@0.3、言語一致、場面説明生成率 |
| `yt_attribution`（テキストのみ） | 字幕抜粋 + 5 択タイトル | 実際の動画タイトル（公開） | 正解選択率（全体・split 別） |
| `ocr_multilingual`（ベースライン） | 画面 1 枚 | DOM 弱ラベル（Web） | 見出し命中、本文 precision、平均信頼度、出力保持率、言語別 |

## 4. 既存研究との差分（繰り返し禁止の確認）

- 既存 `research/social-web-understanding`（f01dc7c）: **合成 240 アイテムのプロキシ**とトークン Jaccard 0.844 の漏れ懸念、VLM 教師未実行。Stage 14 は実データ中心（公開 Web 74・実 YouTube 74・実 Commons 43）＋合成 44（未知レイアウト 20 追加）、サイト/チャンネル/レイアウト完全分離、実 VLM 教師（Qwen3-VL）と OCR ベースラインを実行する。
- 既存 `research/social-web-understanding-indep`（b38293d）: 旧 90 項目で Qwen3-VL-2B を実測（Web 見出し .594、YouTube サムネ F1 .318）。Stage 14 はその成功部分（見出し・サムネイル文字）を起点に、データを 2 倍超に拡張し、
  **2B/4B/8B・RapidOCR・DINOv2 の比較**、**未知レイアウト SNS への一般化**、**字幕→タイトル帰属**、**選択的蒸留**、**DeepSeek 分業**へ進める。
- 既存 `research/stage13-teacher-distillation`（1fe6578）: ゲーム画面教師蒸留。Stage 14 はゲームではなく SNS/動画/Web 画面を対象とし、Stage13 の教訓（小 VLM 2B は弱い、詳細プロンプトは出力切れ、T4 では fp16 必須）を反映。

## 5. 限界
- 実 X/YouTube アプリのログイン済み画面は 0。スクリーンショットは公開ページ／公開サムネイル／Commons 公開画像のみ。
- YouTube フル動画フレーム・音声は未取得。字幕は 18/74 本のみ・ja/en に偏る。
- ラベルは DOM 弱ラベル／authored 合成ラベル／公開タイトルであり、**人間 GT は 0 件**。

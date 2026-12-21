# Glimmer 教師レポート（Muse Glimmer 1.5 30B / L4 INT4 pilot）

- 対象: `meta-models/Muse-Glimmer-1.5-30B`（revision `4bc2b4050e6e7ea0d989131dbe55d7eb5b1a72aa`）
- 実行形態: `meta-models/Muse-Glimmer-1.5-30B-GGUF` の公式 INT4 Q4_K + mmproj を llama.cpp CUDA（localhost, port 8090）で実行
- GPU: NVIDIA L4 23.66GB（sm89）。A100 は HTTP 503 のため、ユーザー更新で許可された L4 を使用。T4 未使用。
- ライセンス: Apache-2.0 + Muse Glimmer Usage Policy（`licenses/`、`LICENSE_AUDIT.md`）
- 実行結果: **完了（画面 79/79、動画 core 36/36 unique、vision_only 20 は未回収）**。有料 API 0 回。

## 1. 配備・実行条件

| 項目 | 実測/設定 |
|---|---|
| 重み | `Muse-Glimmer-1.5-30B-INT4-Q4_K.gguf` 15,686,273,440 B（SHA-256 `ded20b3bb3e98b9872a53e6e4c59b4b2e4c77d793c9559ac5c534d415addeb91`）+ `mmproj-Muse-Glimmer-1.5-30B-INT4.gguf` 1,664,293,760 B（`7b7ccaf0d05732d42c6c41add16616086cffdf426c7c55b9460db82429da2827`） |
| llama.cpp | master（Glimmer 1.5 vision/video 対応 PR #35153 が 2026-12-18 にマージ済み）。ソースを CUDA (`GGML_CUDA=ON`, sm89) でビルド、`llama-server` target 成功。ビルド+GGUF 取得は並列で約 13 分（04:28:38–04:41:36 UTC）。 |
| server 設定 | `-ngl 999 -fa on -c 8192 --parallel 1 --image-max-tokens 768 --jinja`、localhost 8090（8080 は使用中）。起動〜health まで 56.1s。 |
| draft | 使用しない（Draft/DFlash-2 は初期段階で省略。速度は後述）。 |
| プロンプト | `gl-screen-v1+video-v1`。temperature 0.0、seed 42、reasoning_effort low、画像最大辺 448px JPEG。画面は画像 + AX/OCR 可視行（最大 120 行）、動画は cutoff 以下の 1fps フレーム + ASR 字幕。 |
| コンテキスト/バッチ | 8192 tokens、batch=1。BF16 59.6GB は L4 24GB に非搭載、A100 40GB でも不能のため公式 INT4 を採用（BF16 比の量子化影響は未計測）。 |

## 2. 画面理解 pilot（Stage 2 実画面 test 79、凍結データ再利用）

入力: `data/pilot/glimmer_screen_inputs.jsonl` の test 79（x_sns 32 / youtube 19 / web 17 / unknown_site 11; ja 17 / en 35 / zh-Hant 16 / zh-Hans 11）。参照: DOM 弱参照（人間 GT 0）。ランナーは 1 件ごとに JSONL 追記・flush、成功済みは再開スキップ。

### 2.1 実行・レイテンシ

- 実行: 13:47:59–14:05:56 JST、**79/79 parsed・0 error**（初回 220 token で parse error が出たためプロンプトを簡潔化し max_tokens 340 で再実行）。
- レイテンシ: 平均 **13.63 s/件**、中央値 13.33s、p95 18.45s（L4、INT4、画像 448px、768 image tokens、出力最大 340 tokens）。これは Android 実機性能ではない。

### 2.2 結果（`results/glimmer/screen_eval.json`）

| 指標 | Glimmer INT4 | 既存 Stage2 C（rules） | 差 |
|---|---:|---:|---:|
| category accuracy | **.8861** | .9747 | -8.86pp（McNemar p=.0156） |
| attribution accuracy | **.7848** | 1.0000 | -21.52pp（p=1.5e-5） |
| title accuracy | **.6329** | .8987 | -26.58pp（p=1.9e-5） |
| important coverage | **.4177** | .6013 | -18.35pp（bootstrap CI [-.269, -.101]） |
| point grounded rate | .6835（n=74 で .7207） | .7061 | 有意差なし |
| mean unsupported token rate | .2833 | .2542 | やや悪化（対応 subset .2631 vs .2542） |
| uncertain rate | .0127 | 0.0000 | — |

カテゴリ別: YouTube category/attr/title 1.0/0.842/1.0、X/SNS 1.0/1.0/**.281**、Web 1.0/**.353**/1.0、未知サイト **.182**/.727/.455、重要カバレッジは Web **.103**・YouTube .526・SNS .477・未知 .545。言語別: ja category .765 / title .471 / grounded .980 / unsupported .037、en title .657 / grounded .352 / unsupported **.554**、zh-Hans category .818 / title .818 / grounded 1.0、zh-Hant category .875 / title .625 / grounded .875。
**結論: 画面意味理解で Glimmer 30B INT4 は既存ルールを上回らず、単独置換・蒸留の根拠にならない。**

## 3. 動画時系列 pilot（Stage 15 最短 test 2 本、core 36 問）

入力: `4-H_and_NASA`（63.3s）/`SpaceToGround`（97.1s）、cutoff 以下の 1fps フレーム + 同時刻以前の ASR 字幕、未来フレーム・未来字幕・キーフレームキャプション・gold は遮断。ネイティブ動画/音声/OCR なし。

### 3.1 実行・レイテンシ

- 実行: 13:55–14:14 JST 頃（初回 max_tokens 140 で parse error 多数 → 240 で失敗 item を再試行、成功済み 2 件は再利用）。最終 unique **36 件中 parsed 33・parse error 3**（`video_core_retry_attempts.jsonl` に初回失敗の記録）。再開分 34 件の平均 10.31s/件（p95 14.42s）。
- 入力遮断: `tests/test_pilot_integrity.py` で全 frame_seconds/字幕開始が cutoff 以下であることを検証。`unanswerable_*` には未来/欠損情報を与えていない。
- 注: この動画評価は core 36 のみ。事前登録 core の範囲で比較し、全 65 問の外挿はしない。

### 3.2 結果（`results/glimmer/video_eval.json`）

| 指標 | Glimmer (n=36) | Stage15 E（同一 qid 36） |
|---|---:|---:|
| answer accuracy | **.6667** | **.9167** |
| evidence accuracy | **.6667** | .9167 |
| attr/evidence一致 | .6667 | .9167 |
| important coverage | **.6979** | .9167 |
| unanswerable abstention recall | **1.000** (12/12) | 1.000 |
| hallucination rate unanswerable | **0.000** | 0.000 |
| over-abstention rate answerable | **.125** | .000 |

タスク別: past_connection 3/3、odd_one_out 3/3 は良好。claim_evidence .833、current_topic .667 だが、**visual_frame は .167（evidence 0）**、unknown/future ではない answerable visual の失敗が大きい。parse error 3 件は未回答扱い（評価で棄権に倒す）。**結論: 教師は既存 Stage15 E を上回らず、蒸留不採用。**

## 4. vision_only ablation（未完了）

20 件（test 先頭）で AX/OCR 可視行を除く画像のみモードを開始したが、pilot 上限 CU 内での session 停止までに出力を回収できなかった。`logs/l4_pilot/glimmer_vision_only.log` に 12/20 時点（parse_error 1）までの部分ログのみ保存。**ablation の数値は主張しない。**

## 5. 限界・再評価提案

- BF16・A100 80GB・ネイティブ動画・高解像度画像・別プロンプトでの結果ではない。Q4_K の量子化影響、画像トークン 768 制限、重要点を 2–3 個に絞った指示（カバレッジ低下の一因）、reasoning_effort low/temp 0 の影響は未分離。
- 既存 C は Stage 2 の DOM/AX+OCR ルールで、Glimmer は可視行を入力に持つ。教師の強みは assigned-language の一部や grounded 日本語にあるが、総合・未知レイアウト・タイトル/帰属/重要点で劣る。
- 実 UI スクリーンは既存研究の一時画像を評価のみに使用（画像は未コミット）。人間評価は 0 件。L4 の結果を Android 実機・製品性能として扱わない。

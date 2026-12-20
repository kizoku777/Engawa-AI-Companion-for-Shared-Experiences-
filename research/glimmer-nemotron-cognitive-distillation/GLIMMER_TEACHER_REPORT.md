# Glimmer 教師レポート（Muse Glimmer 1.5 30B）

- 対象モデル: `meta-models/Muse-Glimmer-1.5-30B`（revision `4bc2b4050e6e7ea0d989131dbe55d7eb5b1a72aa`）
- ライセンス: Apache-2.0 + Muse Glimmer Usage Policy（`licenses/`、`LICENSE_AUDIT.md`）
- 実行状況: **未実行（A100 取得待ち・HTTP 503）**。本ファイルは準備・仕様・評価設計を記録し、実行後に結果を追記する。

## 1. モデル仕様（公式モデルカード確認）

- 約 29.6B パラメータの Dense 因果 Transformer + 知覚エンコーダ（ViT-G/14 約 1.8B）。
- 入力: テキスト・画像・動画（ネイティブ動画対応）。出力: テキスト。**音声入出力は非対応**（Glimmer を音響認識モデルとして扱わない）。
- コンテキスト: 1M+ 対応だが、最初から確保せず 8K から開始（本研究の server は `-c 8192`）。必要なら 16K/32K へ実測調整。
- 元 BF16 重みは 59.6GB で A100 40GB に載らない。A100 40GB では公式推奨の `Muse-Glimmer-1.5-30B-GGUF`（INT4 Q4_K 15.69GB + mmproj 1.66GB）を llama.cpp（PR #35153 merged into master 2026-12-18）で使う方針。80GB 以上なら BF16 も候補だが、本 pilot では公式 INT4 を優先し、量子化差分は未計測と明記する。
- 公式推奨の推論設定: temperature 1.0, top_p 0.95, top_k 64, reasoning_effort low/medium/high/xhigh。本研究では構造化 JSON の再現性のため temperature 0 / seed 42 / reasoning_effort low で固定し、設定を meta に保存する（モデルカード推奨との差を明記）。
- 取得ファイルと SHA-256:
  - `Muse-Glimmer-1.5-30B-INT4-Q4_K.gguf` 15,686,273,440 B `ded20b3bb3e98b9872a53e6e4c59b4b2e4c77d793c9559ac5c534d415addeb91`
  - `mmproj-Muse-Glimmer-1.5-30B-INT4.gguf` 1,664,293,760 B `7b7ccaf0d05732d42c6c41add16616086cffdf426c7c55b9460db82429da2827`

## 2. 蒸留対象能力（本研究で扱う範囲）

1. 画面・映像理解:
   - YouTube: 字幕と画面の対応、話者・話題・重要場面（Stage 15 動画 + 既存画面参照）
   - X・SNS: 投稿構造、ミーム・皮肉、重要点（Stage 2 実画面 test の x_sns 32 画面）
   - Web: 記事本文・広告・コメント分離、見出し・主張・根拠（Stage 2 Web 17 画面 + 未知サイト 11 画面）
   - ゲーム: Stage 13 fixture（DINOv2 が強いため、差分価値が確認できた場合のみ小規模追加）
   - アニメ: 既存権利データなし。未知場面での棄権設計と将来課題として扱う
2. 認知・文脈理解: 時系列、因果/共起、伏線、自発考察候補、重要情報、既存記憶関連、関心推定、会話圧縮
3. ユーモア・感情・身体表現: 日本語の冗談・皮肉・ツッコミ候補、不適切/拒否/反復抑制、53 アニメ ID との対応（既存定義を再利用）
4. 将来拡張: 学習つまずき、勉強/集中/休憩、数式・図表重要性（UI 実装はせず認識研究のみ）

## 3. 入力パイロット設計

### 3.1 画面（Stage 2 実画面 test 79、既存弱参照と同一比較）

- 入力: 1 枚のスクリーンショット + 端末で得られる AX/OCR 可視行（`dom.lines` 順序、最大 120 行）。画像は最大辺 448px JPEG。
- プロンプト（`scripts/run_glimmer_teacher.py`, `gl-screen-v1`）: 画面カテゴリ（sns/youtube/web/other）、帰属 source、タイトル、最大 4 つの重要点（可視言語・逐語寄り）、不確実フラグを厳格 JSON で要求。参照テキスト・正解・答えトークンは渡さない。
- 評価: Stage 2 の `stage2_eval.evaluate_predictions` をそのまま再利用。category/attribution/title 正答率、important_coverage、point_grounded_rate、mean_unsupported_token_rate、uncertain_rate。既存ルール C（`C_ax_ocr_title_rules`）と Qwen3-VL-2B の凍結 per-item 結果に matched 比較（対応のある McNemar、bootstrap 差）。
- 参考既存値（test 79、弱参照）: C は category .9747 / attribution 1.000 / title .8987 / important_coverage .6013 / grounded .7061 / unsupported .2542。Qwen3-VL-2B は category .6456 / attribution .6329 / title .5316 / grounded .2500。人間 GT 0。
- 劣化入力 ablation: `--prompt-mode vision_only`（可視行なし画像のみ）を 20 件（余力があれば全 79 件）で比較予定。

### 3.2 動画時系列（Stage 15 test 2 本・future-blind）

- 対象: 最短 test 動画 2 本 `4-H_and_NASA`（63.3s）、`SpaceToGround`（97.1s）。test 65 問（current_topic 16 / claim_evidence 14 / visual_frame 10 / unanswerable_future 8 / unanswerable_absent 8 / past_connection 5 / odd_one_out 4）。事前登録 core 36 問を主 pilot とする。
- ネイティブ動画入力の代替: 1fps フレームから cutoff 以下の時刻だけを選択し、cutoff 以前の字幕セグメント（ASR）と共に時系列順で提示。**cutoff より後の字幕・フレーム・未来情報は一切与えない**。OCR は字幕/可視テキストに限定。
- プロンプト（`gl-video-v1`）: `{abstain, answer, evidence_ids, confidence, reason_code}` の厳格 JSON。unanswerable_future/absent は棄権、visual_frame は見えるもののみ、odd_one_out は options から選択。
- 評価: Stage 15 の answer/evidence/abstain 指標を再実装し、同一 qid の Stage 15 メソッド E（および A/B/C）の凍結 per-item 記録と比較。answer_correct は gold_answer_tokens のカバレッジ ≥0.5、unanswerable は abstain 正解/幻覚。弱参照であり人間 GT ではない。

## 4. 実行予定コマンド

`REPRODUCE.md` §5 の通り。`scripts/colab_setup_glimmer.py` が llama.cpp CUDA ビルドと公式 GGUF ダウンロードを並列実行し、`scripts/colab_start_glimmer_server.py` が `127.0.0.1:8080` で起動・health 確認。`scripts/run_glimmer_teacher.py` は resumable に結果 JSONL と meta（latency/usage/画像 SHA-256）を保存する。

## 5. 実行結果

**NOT EXECUTED — A100/H100/H200 を取得できず（A100 HTTP 503、H100 entitlement 拒否）。L4/T4 フォールバックは禁止のため未実行。有料 API 0 回、消費 CU 0.00。**

- 画面 pilot: 未実行
- 動画 pilot: 未実行
- vision_only ablation: 未実行
- 教師優位の判定: 未判定（蒸留前提を満たさない）
- 実測 VRAM / レイテンシ / 精度: なし（推測値を実測として記載しない）

## 6. 既知の限界

- 弱参照（DOM/ASR/キーフレーム由来）に対する評価であり、人間の意味理解・面白さ・重要度評価ではない。
- INT4 Q4_K の量子化劣化は BF16 比で未計測。A100 40GB で BF16 は不可。
- 実 YouTube/X アプリのネイティブ画面・字幕・DRM は扱わない。Stage 2 公開画面参照と NASA 公共動画のみ。
- 動画はネイティブ動画入力ではなく 1fps フレーム + ASR 代替。フレーム間の細かい動き・音響感情は扱わず、音響は既存研究に委ねる。

# 進捗ログ

すべて JST 基準（UTC 併記箇所あり）。

## 2026-12-21 06:20 JST（初回・P0 完了〜A100 待機）

- 既存研究監査、研究ブランチ独立作成、凍結入力 143 ファイル、pilot 入力/参照分離、CPU ベースライン再計算、動画/画面一時アセット、ライセンス監査、再現コード/テスト 11 件、全成果物の雛形を作成。
- A100 を 3 回試行（2026-12-20 20:53Z / 21:17Z / 21:40Z、20 分間隔）したがすべて HTTP 503。commit `8752da69` として保存・push・Issue #31 追記済み（0 CU、有料 API 0）。

## 2026-12-21 12:53–14:32 JST（再開・GPU 方針更新・L4 pilot）

1. **再開・P0 繰り返さず**: `RESEARCH_STATE.json` / `REPRODUCE.md` / 前回 GPU 記録を確認。凍結済み `data/pilot`・`inputs/prior` は再生成せず再利用。
2. **A100 追加試行**: 12:53 JST に A100 を 1 回再試行 → HTTP 503。ユーザー指示で **L4 24GB 許可**（優先順 A10080/H100+ → A10040 → L4、T4 禁止）を受領。実行中の A100 リトライを停止。
3. **L4 セッション確保**: `engawa-glimmer-pilot-l4` 作成成功（NVIDIA L4 23.66GB, sm89, 12 vCPU, 252GB disk, rate 2.73 CU/hr, 残高 74.39 CU）。教師同時常駐なしで順次実行。
4. **バンドル/データ展開**: 凍結研究コード・凍結入力・Glimmer/Nemotron 用資産（NASA 2 動画・1fps 160 フレーム、Stage 2 一時画面 302 枚）を Colab にアップロード、bootstrap で展開（302 画面・フレームあり）。
5. **Nemotron BF16 実行**:
   - 依存準備成功（transformers 5.27.1 / torch 2.14.1+cu130、L4）。
   - accuracy mode 538 件（13:32:11–13:34:26 JST）: errors 0、平均 0.251s/件、peak VRAM 17.12GB、load 67.17s（初回取得込み）。
   - throughput mode 538 件（13:36:02–13:38:24 JST）: errors 0、平均 0.264s/件、load 14.02s（キャッシュ）。accuracy 精度 .8086 vs .7918、一致率 .9089、speedup .951x。
   - 結果・meta をダウンロード、CPU で評価（`results/nemotron/eval_summary.json`, `predictions_eval.csv`）。
6. **Glimmer INT4 GGUF 準備**: llama.cpp master（PR #35153 merged）を CUDA sm89 でビルド + 公式 `INT4-Q4_K` 15.69GB と `mmproj` 1.66GB を並列取得、SHA/size 検証（約 13 分）。
7. **Glimmer server 起動**: port 8080 使用中のため 8090、ctx 8192 / batch 1 / image-max-tokens 768 / `--jinja`、draft なし。health 56.1s。
8. **Glimmer 画面 test 79**: 初回 220 token で parse error が出たためプロンプト簡潔化・max_tokens 340 で削除/再実行。13:47:59–14:05:56 JST、79/79 parsed・0 error、平均 13.63s/件。評価: category .8861 / attr .7848 / title .6329 / coverage .4177 で既存 Stage2 C に有意に劣後。
9. **Glimmer 動画 core 36**: max_tokens 140 で parse error 多発 → 240 で再試行・成功済み再利用。unique 36（parsed 33 / parse error 3）、再開分 34 件平均 10.31s/件。answer .6667 / evidence .6667 / abstain 1.0 vs Stage15 E 同一 qid .9167/.9167/1.0。未来遮断入力のテスト済み。
10. **vision_only ablation 20**: 開始したが L4 session 停止までに出力を回収できず未完了（部分ログ 12/20 のみ `logs/l4_pilot/glimmer_vision_only.log`）。数値主張しない。
11. **セッション停止**: 14:32:12 JST に `colab stop -s engawa-glimmer-pilot-l4`。停止後 `sessions` なし、active 0、rate 0.00/hr、残高 **71.46 CU**、消費 **2.93 CU**（pilot 上限 3 CU 内、残高 30 CU 以上）。
12. **蒸留判定**: 全 8 軸で教師優位の事前基準未達 → 新規学生 0 件・0 bytes。容量 1/5/10/20MB は未学習として記録。
13. **成果物更新**: 各レポート/CSV/失敗事例/状態/CU/README/REPRODUCE/ライセンス/ログを更新。`tests` 15 件成功、`SHA256SUMS.txt` 230 エントリ再生成・検証。commit/push/Issue #31 追記を実施。

## 現在の状態

**`pilot_completed_no_distillation`**。L4 pilot 完了、教師出力・評価・ログ保存済み、追加候補モデルなし（0 bytes）。有料 API 0 回、消費 2.93 CU、自セッション停止済み（active 0）。次回は別予算・別承認で A100 80GB/BF16、ネイティブ動画、natural 評価を検討する。

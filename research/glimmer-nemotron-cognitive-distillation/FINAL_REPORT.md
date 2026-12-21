# FINAL REPORT — Engawa 次世代マルチモーダル知覚・認知蒸留研究（Glimmer / Nemotron pilot）

- 実施日: 2026-12-21（JST）
- ブランチ: `research/glimmer-nemotron-cognitive-distillation`
- 基点: `origin/main` `3a5ba662379c3416055045b61f1ace25aedaa0bc`（前回 commit `8752da69` から再開）
- 成果物: `research/glimmer-nemotron-cognitive-distillation/`
- 教師: Muse Glimmer 1.5 30B（INT4 Q4_K 公式 GGUF + mmproj）/ NVIDIA Nemotron 3.5 Decision 8B BF16
- GPU 方針: ユーザー更新に従い **L4 24GB を許可**（優先順 A100 80GB/H100+ → A100 40GB → L4 24GB。**T4 禁止**）。A100 は追加試行も HTTP 503 のため、L4 で pilot を実施。
- 実測 GPU: **NVIDIA L4 23.66GB（sm89）**。教師は同時常駐せず順次実行（Nemotron 推論完了後に Glimmer server 起動）。
- 計算予算: 開始 74.39 CU → 終了 **71.46 CU**、消費 **2.93 CU**（rate 2.73 CU/hr、pilot 上限 3 CU 以内、総上限 20 CU 以内、残高 30 CU 以上維持）。自セッションは 14:32:12 JST に停止、active assignments 0、rate 0.00/hr。
- 有料外部 API: **0 回（$0）**。追加課金・Astra 使用なし。main・製品コード・既存研究ブランチ・凍結済み P0 入力は未変更。

## 1. 結論（正直な要約）

1. **両教師の pilot 実行を完了**した。Nemotron は 538 入力 × accuracy/throughput 両 layout、Glimmer は画面 test 79 件と動画 test core 36 件を実行し、教師出力・評価結果・ログを保存した。通信切断に備え各ランナーは 1 件ごとに追記・flush し、再開時は成功済み item をスキップした（動画では max_tokens 不足の parse error を 240 token で再試行し、再試行前後を `video_core_retry_attempts.jsonl` に保存）。
2. **Glimmer 30B INT4 は既存の画面ルール・動画抽出ベースラインを上回らなかった**。
   - 画面 test 79（DOM 弱参照）: category .8861 vs 既存 C .9747（-8.86pp, McNemar p=.0156）、attribution .7848 vs 1.000（-21.5pp, p=1.5e-5）、title .6329 vs .8987（-26.6pp, p=1.9e-5）、important_coverage .4177 vs .6013（-18.35pp）。未知サイト category .1818、Web attribution .3529、X/SNS title .2812 が主な失敗。
   - 動画 test core 36（未来遮断キーフレーム+ASR、弱参照）: answer_accuracy .6667 vs 同一 qid の Stage 15 E .9167（-25.0pp）、evidence .6667 vs .9167、coverage .6979 vs .9167。unanswerable 12/12 は棄権（幻覚 0）だが answerable の過剰棄権 .125、visual_frame は 1/6。parse error 3/36。
   - L4 実測: screen 平均 13.63 s/件（p95 18.45s）、video 平均 10.3s/件（再開分 34 件平均）。公式 INT4 Q4_K + mmproj で Llama.cpp の merged PR #35153 対応を確認、ctx 8192 / image-max-tokens 768 / batch 1、draft 未使用。
3. **Nemotron Decision 8B BF16 は一部の既存 authored ルールを上回るが、事前登録の蒸留基準を満たさなかった**。
   - 538 入力（accuracy mode）で 0 error。humor_reaction 4 クラス test 正答 **.9167** は Stage 12 `fixed_rules` test .8833 を +3.33pp 上回るが McNemar p=.1849 で有意でなく、authored eval で 1.000 の既存 `small_mlp`/CART/linear には劣後（p=2e-6）。既存 `existing_rules` .7958 は上回る。
   - body_animation test は .30 vs fixed_rules .25 だが calib は .25 vs .40 で逆転。ECE .444 と強い過信。body/感情の選択精度は採用基準未達。
   - API route .9375（16 probes）、context action .9286（14）、memory .9231（13）、reflection .7143（14）、emotion .75（12）、fact_status .8421（38）。これらは authored protocol probes / Stage 15 弱参照で、自然ユーザー性能ではない。Stage 15 弱参照 32 件の fact/abstain は .875 で既存 E の 1.000 に劣後。
   - 安全: Stage 12 test 240 の disallowed 107 件で raw 冗談 0、timing 不適 41 件で 0、削除/明示拒否/真剣/落ち込みでも raw 0。probes では raw ガード逸脱が各 1 件（api hold 1/7、context exclude 1/7、memory forget 1/4）あったが、**決定論的ガードを維持し強制後の違反 0**（学習モデルで置換しない）。
   - Accuracy vs Throughput layout: 精度 .8086 vs .7918（-1.67pp）、一致率 .9089、平均 latency .251 vs .264 s（speedup .951x、p95 .337 vs .361）。単一質問中心の本 pilot では throughput layout の速度利得なし。BF16 は L4 で 17.12GB peak VRAM、初回ロード 67.2s（キャッシュ時 14.0s）。
4. **選択的蒸留は実施しなかった（採用 0 件・0 bytes）**。事前基準（教師が既存を calib/test 双方で明確に上回る）を満たす軸が 0 だったため、1/5/10/20MB 学生は学習せず、容量表は既存研究参照と未学習記録のみ。指示「教師が既存方式を上回る分野のみ選択的に蒸留する」に従う。
5. **L4 24GB を使用し、T4 は未使用**。pilot 上限 3 CU に対し 2.93 CU で停止し、残高 71.46 CU（≥30）を維持。vision_only 20 件 ablation は開始したが、pilot 予算/session 停止までに出力回収できず **未完了（数値主張なし）**。部分ログのみ `logs/l4_pilot/glimmer_vision_only.log` に保存。

## 2. 目標に対する判定

| 目標 | 実測・判定 |
|---|---|
| YouTube/X/Web 意味理解 各 90% 以上 | **未達**。Glimmer 画面 category は X/YouTube/Web 各 1.00 だが、attribution/title/key point と unknown site が低く、総合は既存 C に劣後。動画も E に劣後。90% を主張しない。 |
| 重要情報保持率 90% 以上 | **未達**。Glimmer important_coverage は画面 .418、動画 .698。既存 C .601、Stage15 E .917（core subset）。 |
| 重要自発発話機会保持率 95% 以上 | **未検証**。発話選択の natural 評価ではなく authored probes のみ。 |
| 同等品質で API 相談回数 30–50% 削減 | **未主張**。Nemotron api_route probe の raw cloud 呼び出し率 .313（削減 68.75%）は authored 16 probes 上の値で製品効果ではない。既存 Snow/Stage15 E の品質優位は未確認。 |
| 月 60 時間 API 費用 500 円以下 | **未検証**（有料 API 0 回）。Stage 14 試算（軽い委譲 5.6 円〜重い委譲 41.4 円）は参考試算のみ。 |
| 削除済み記憶の復活 0 / 明示拒否の無視 0 | 入力・決定論的ガードを維持。raw 教師は Stage12 testで違反 0、authored probes では raw 1 件ずつあったがガード強制で 0。実機 DB 検証は未実施。 |
| 未来情報リーク 0 | 動画入力は cutoff 以下のフレーム・字幕のみ（単体テストで検証）。unanswerable_future/absent は 12/12 棄権・幻覚 0。ネイティブ動画/OFF-screen の実生成リークは未検証。 |
| 追加モデル容量 10MB 前後・上限 20MB | 新規採用 0 件・0 bytes（蒸留前提未達）。既存 Stage12 参照モデルは 1.9–7.5KB。 |
| Android 推論 p95 10ms 以下 | **未計測**。本数値は L4/llama.cpp のもの（画面 13.6s/件）であり Android 性能として扱わない。 |
| 人間ラベル/実機評価 | 0 件（すべて DOM/ASR/keyframe/authored の弱参照・合成）。 |

## 3. 成果物と証跡

- 主報告: `FINAL_REPORT.md`, `EXISTING_RESEARCH_AUDIT.md`（P0 完了済み・再実行せず）, `DATASET_MANIFEST.json`, `GLIMMER_TEACHER_REPORT.md`, `NEMOTRON_TEACHER_REPORT.md`, `SCREEN_UNDERSTANDING_REPORT.md`, `TEMPORAL_REASONING_REPORT.md`, `HUMOR_DISTILLATION_REPORT.md`, `MEMORY_AND_REFLECTION_REPORT.md`, `API_OPTIMIZATION_REPORT.md`, `ANDROID_INTEGRATION_HANDOFF.md`, `LICENSE_AUDIT.md`, `CU_USAGE.md`, `REPRODUCE.md`, `PROGRESS.md`, `RESEARCH_STATE.json`
- 表: `TEACHER_COMPARISON.csv`（52 行）, `MODEL_COMPARISON.csv`（9 行）, `CAPACITY_ACCURACY_TRADEOFF.csv`（7 行・新規学生未学習）, `ABLATION_RESULTS.csv`（6 行・vision_only は未完了明記）, `FAILURE_CASES.json`（178 件）
- 教師出力・評価: `results/nemotron/{accuracy_predictions.jsonl,accuracy_predictions_meta.json,throughput_predictions.jsonl,throughput_predictions_meta.json,eval_summary.json,predictions_eval.csv}`, `results/glimmer/{screen_predictions.jsonl,screen_predictions_meta.json,screen_eval.json,video_core_predictions.jsonl,video_core_predictions_meta.json,video_core_retry_attempts.jsonl,video_eval.json}`
- ログ: `logs/l4_pilot/{setup_glimmer.log,llama_server.log,glimmer_screen.log,glimmer_video.log,glimmer_vision_only.log,nemotron_throughput.log,screen_probe.jsonl}`、`logs/a100_retry.log`
- データ・コード・テスト: `inputs/prior/`（凍結 143 ファイル）、`data/pilot/`、`data/baselines/`、`scripts/`、`tests/`（11 件）
- 採用候補モデル: **なし**（`models/README.md`、重み 0 bytes。教師重み・大容量メディアは未コミット）
- SHA-256: `SHA256SUMS.txt`（最終生成・検証）

## 4. 制約遵守・限界

- 教師モデルは順次実行（Glimmer server 起動は Nemotron 推論完了後）。教師重みは GitHub 非同梱。画像・動画は一時領域のみで、コミット済みは Stage 2 許諾済み Wikipedia 57 枚とメタデータ/参照/出力のみ。
- 評価は弱参照（DOM/ASR/keyframe 由来、人間 GT 0）。Stage 12 は authored データで near-ceiling、固有名詞/日本語タイトル/重要行の定義は製品の人間評価と異なる。L4/GPU・プロキシ結果を Android 実機性能や公開品質として報告しない。
- Glimmer の失敗要因（参考）: 未知サイトのカテゴリ誤分類、Web 帰属（site 名/記事帰属の混同）、X 埋め込みの title 欠落、電子ノイズの多い UI 行からの重要点抽出、動画 visual_frame の低正答、parse error 3/36（max_tokens 制約）。Q4_K 量子化・reasoning_effort low・temp 0・画像 448px という条件での結果であり、BF16/大画像/ネイティブ動画・別プロンプトでの再評価は未実施。
- vision_only ablation 20 件は開始したが出力未回収・未評価。pilot 3 CU 上限内で停止することを優先した。

## 5. 再開・次段階（別承認）

1. 同一凍結データ・出力を維持し、必要なら別予算枠で **Glimmer BF16 または A100 80GB**、ネイティブ動画、より大きい画像入力を比較する（L4 INT4 の結果を一般化しない）。
2. Glimmer は画面単独置換ではなく、既存 OCR/AX ルールとの Hybrid・重要点抽出プロンプト・日本語/簡体字/繁体字の構造化改善を検証する。
3. Nemotron は authored probe の精度が高い軸（API route/context/memory）でも、raw ガード逸脱が各 1 件あったため、決定論的ゲートを維持したうえで natural/同意済みデータの比較と校正（温度・しきい値・棄権）を行う。humor は既存 small_mlp 1.000 authored の天井と桁違いのデータ設計を再考する。
4. 実機 Motorola edge 40 での p95 10ms・電池/熱/プライバシー、実 DeepSeek API の実請求・品質、人間評価は別途承認後に実施する。既定 OFF/オプトイン、製品統合なしを維持。

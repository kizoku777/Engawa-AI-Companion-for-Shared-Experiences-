# 独立評価レポート（INDEPENDENT_EVALUATION.md）

- 主評価セット: 手書き独立OOD **`test_ood` 200場面**（`data/gold_eval_ood.jsonl`、20カテゴリ×10場面、`labels_source=author_gold`）。生成テンプレート・教師ラベル・教師コンセンサスから独立に著者が作成した参照ラベル。
- 補助評価: `test_ood_extra` 211（未見family、弱テンプレートラベル）、`test_id` 707（未見family、弱ラベル）、`dev` 707（弱ラベル）。**これらは独立した人間評価ではなく、テンプレート分布内の汎化チェック**。
- 検証分離: `family_id` / `sequence_id` は分割をまたがない。`train`の教師ラベルのみ学習に使用。`test_ood`は学習・ハイブリッド閾値チューニング・教師選定に使わない（テンプレート生成にも使わない）。詳細は [`DATASET_MANIFEST.json`](DATASET_MANIFEST.json)。
- 生数値: [`MODEL_COMPARISON.csv`](MODEL_COMPARISON.csv)、`results/all_eval_metrics.json`、`results/gold_predictions_by_method.json`、[`FAILURE_CASES.json`](FAILURE_CASES.json)、`results/category_breakdown_gold.json`、`results/temporal_nonverbal_consistency_analysis.json`。

## 1. 評価種別の明確な区別

| 評価種別 | 実施状況 | 内容 |
|---|---|---|
| **自動評価（著者参照ラベル）** | **実施済み** | `test_ood` 200・補助分割で、preset/gesture/emotion/target/mode/continuity/多様性/レイテンシを機械集計。正解は著者作成参照ラベル |
| **教師評価（LLM-as-judge/teacher vs author labels）** | **実施済み** | オープンウェイト教師のPilot/ gold出力を比較。教師は正解ではなく、教師間一致・不一致・失敗を保存 |
| **人間評価（ブラインド主観評価）** | **未実施** | `data/human_review_queue.json`に60件の確認待ちサンプルを保存。自然さ・可愛さ・テンポ感の主観評価は未実施 |
| **実機評価（Android端末）** | **未実施** | JVMホストでのみ検証。ARM64端末のレイテンシ、メモリ、発熱、バッテリー、60fps描画は未計測 |

> 本レポートの数値は「自動評価（参照ラベル）」または「教師評価」であり、人間評価・実機評価の代わりではない。

## 2. 方式と評価指標

方式A–Gの詳細は [`DISTILLATION_REPORT.md`](DISTILLATION_REPORT.md)。指標の定義は [`DISTILLATION_REPORT.md`](DISTILLATION_REPORT.md) §4 と [`SPEECH_GESTURE_CONSISTENCY_REPORT.md`](SPEECH_GESTURE_CONSISTENCY_REPORT.md)、[`TEMPORAL_EXPRESSION_REPORT.md`](TEMPORAL_EXPRESSION_REPORT.md)、[`NONVERBAL_COMMUNICATION_REPORT.md`](NONVERBAL_COMMUNICATION_REPORT.md) を参照。

- **中立一辺倒の失敗確認**: constant `normal_close`（常に`observe`/neutral）を`neutral_only_failure_baseline`として併記。破綻率0%でも適合率・表出率・見逃し率で失敗することを示す。
- **レイテンシ**: 方式ごとに計測環境が異なるため単純比較しない（MLPはPython numpy参照実装、GRU/BERTはColab GPU、A/neutralはPythonルール、JavaはJVMホスト）。実機Androidは未計測。
- **モデル容量**: MLPはEPM1 int8 `model.bin`+`runtime.txt`+`meta.json`の実バイト数、BERTはint8/fp16、GBDTはpickle実サイズ、GRUはnpz実サイズ＋推定パラメータバイト数。容量タグは設計目標で実サイズはmeta参照。

## 3. 結果（`test_ood` 著者参照ラベル、n=200）

### 3.1 主要比較表

| method | fit% | ideal% | contra% | targetMis% | cont% | unnec% | missed% | pair ideal/sens% | div bits | exp% | 容量KB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A_rules_existing | 83.5 | 67.0 | 3.0 | 50.0 | 97.0 | 0.0 | 12.04 | 60 / 50 | 3.444 | 64.5 | 18.0 |
| neutral_only_failure_baseline | 9.5 | 0.5 | 0.0 | 100.0 | 92.5 | 0.0 | 99.48 | 0 / 0 | 0.000 | 0.0 | 0.1 |
| B_gbdt_1mb_teacher_mix | 87.5 | 65.5 | 0.0 | 41.15 | 92.0 | 0.0 | 15.18 | 50 / 40 | 2.976 | 58.0 | 12988.28 |
| B_gbdt_1mb_weak_all | 28.5 | 12.0 | 8.0 | 39.58 | 96.0 | 21.05 | 17.80 | 0 / 0 | 3.272 | 70.0 | 5282.25 |
| **C_mlp_100kb_weak_all** | **96.0** | **83.0** | 0.5 | **26.04** | 92.5 | 5.26 | **4.71** | 50 / 40 | 3.241 | 67.0 | **104.51** |
| C_mlp_100kb_teacher_mix | 90.0 | 65.0 | 0.5 | 47.92 | 90.0 | 5.26 | 21.99 | 40 / 30 | 3.009 | 50.5 | 104.51 |
| C_mlp_1mb_weak_all | 93.5 | 80.5 | 1.5 | 27.08 | 92.0 | 0.0 | 5.76 | 70 / 60 | 3.300 | 67.0 | 798.54 |
| C_mlp_5mb_weak_all | 94.0 | 81.5 | 1.5 | 28.12 | 92.0 | 0.0 | 5.76 | 50 / 40 | 3.286 | 66.5 | 4159.98 |
| C_mlp_10mb_weak_all | 94.0 | 80.5 | 1.5 | 28.65 | 92.5 | 0.0 | 5.76 | 50 / 40 | 3.278 | 66.5 | 9286.67 |
| D_gru_100kb_teacher_mix | 81.5 | 55.0 | 1.0 | 50.52 | 84.0 | 31.58 | 23.56 | 30 / 20 | 2.660 | 48.0 | 94.88 |
| D_gru_10mb_teacher_mix | 72.0 | 47.0 | 1.0 | 53.12 | 88.0 | 5.26 | 33.51 | 30 / 20 | 2.210 | 37.0 | 9101.87 |
| E_bert_tiny_ja_teacher_mix | 86.0 | 59.5 | 0.5 | 53.65 | 92.5 | 5.26 | 14.66 | 10 / 0 | 2.357 | 61.0 | 4525.71（int8） |
| **F_hybrid_100kb_weak_all** | **96.0** | 81.0 | **0.0** | 33.33 | 93.0 | **0.0** | 8.38 | **60 / 50** | 3.175 | 62.5 | **122.51** |
| F_hybrid_100kb_teacher_mix | 89.5 | 66.5 | 1.0 | 48.96 | 94.5 | 0.0 | 17.28 | 50 / 40 | 3.401 | 53.5 | 122.51 |
| G_teacher_swallow-8b | 85.0 | 48.5 | 2.5 | 60.42 | 70.0 | 52.63 | 33.51 | 10 / 0 | 2.553 | 37.0 | 7–8B（端末外） |
| G_teacher_qwen2.5-7b-instruct | 75.0 | 39.0 | 1.0 | 56.77 | 54.0 | 0.0 | 35.60 | 0 / 0 | 2.881 | 39.0 | 7.62B（端末外） |

- **最良のバランス**: C_mlp_100kb_weak_all（104.51KB、追加API0）はfit 96.0/ideal 83.0/破綻0.5/target misid 26.04/missed 4.71%でMLP最良。**安全第一のハイブリッド**: F_hybrid_100kb_weak_all（122.51KB）はfit 96.0/ideal 81.0/破綻0.0/unnecessary 0.0/abstain recall 100%/pair 60・50%。Fはemotion accuracy 63.5%、intensity MAE 0.0935、Python参照実装latency p50 0.527ms（p99 0.684ms）。
- **既存ルールA**（83.5/67.0/3.0）は、continuity 97.0%・pair sensitivity 50%・diversity 3.444・unnecessary 0.0%でMLPを上回るが、fit/ideal/target/missedでMLP/Fに劣る。
- **教師G**（Swallow: fit 85.0/ideal 48.5、Qwen: 75.0/39.0）は既存ルール並みのfitがあるが、理想preset・pair・重複・silence・見逃しで大きく劣る。教師の判断は参照モデルとして有用だが、正解としての蒸留には不向き。
- **容量の結論**: MLP 100KBが5MB/10MBより良い（96.0/83.0 vs 94.0/80.5）。1MB/5MB/10MBはサイズ増に見合う改善なし。GRU/BERT/GBDTは全体的に下位。

### 3.2 補助分割（弱ラベル）との比較

| method | test_id fit/ideal/contra/unnec/missed | test_ood_extra fit/ideal/contra/unnec/missed | dev fit/ideal/contra |
|---|---|---|---|
| A_rules_existing | 66.2 / 42.1 / 10.9 / 31.2 / 11.6 | 66.3 / 44.5 / 10.4 / 40.0 / 9.5 | 83.3 / 48.2 / 0.4 |
| C_mlp_100kb_weak_all | 85.7 / 58.1 / 0.6 / 3.9 / 2.4 | 84.8 / 54.0 / 0.5 / 0.0 / 1.9 | 97.9 / 97.5 / 0.0 |
| F_hybrid_100kb_weak_all | 82.9 / 46.2 / **5.9** / 31.2 / 11.6 | 82.5 / 41.7 / **5.7** / 40.0 / 9.5 | 97.5 / 84.0 / 0.4 |
| C_mlp_100kb_teacher_mix | 80.2 / 49.4 / 2.0 / 0.0 / 22.8 | 82.5 / 54.0 / 3.3 / 0.0 / 12.3 | 95.2 / 75.1 / 0.0 |
| B_gbdt_1mb_teacher_mix | 75.5 / 53.5 / 2.0 / 0.0 / 13.3 | 76.3 / 50.7 / 2.8 / 0.0 / 9.9 | 97.0 / 86.4 / 0.0 |
| D_gru_100kb_teacher_mix | 68.0 / 37.5 / 1.0 / 71.4 / 17.4 | 73.9 / 36.0 / 0.0 / 70.0 / 16.6 | 89.2 / 52.5 / 0.0 |
| E_bert_tiny_ja_teacher_mix | 75.4 / 23.3 / 0.0 / 0.0 / 29.8 | 84.4 / 29.4 / 0.0 / 0.0 / 19.9 | 85.3 / 62.8 / 0.0 |

- 弱テンプレート分割とgoldは分布が異なり、**Cは両方で安定して高い**（test_id fit 85.7%、gold 96.0%）。Fはgoldで安全指標が最良だが、テンプレート分割ではルールfallbackの上書き（afterglow/silent/study_reading_quiet）が理由でcontra 5.9%、unnecessary 31.2%と悪化する。**Fは条件付き候補であり、テンプレート分割の結果を隠さずAntigravity統合時のA/B対象にする**。
- test_id/test_ood_extraは弱ラベル由来のため、上記は「テンプレート分布内の汎化」と「gold参照設計との差」を分けて読む必要がある。

### 3.3 カテゴリ別の失敗分析

`results/category_breakdown_gold.json`（20カテゴリ×10場面）と`FAILURE_CASES.json`から:
- **Method A（失敗33/200、うち矛盾6）**: `daily_chat` 3件（GOLD-004で雑談の質問に`surprise`、理想は`question`/`sparkle_excited`）、`anime_coview` 3件（`game_streaming`含め矛盾）、`negation_quote` 4件（否定・引用の取りこぼし）、`memory_familiarity` 4件、`recognition_error_correction` 4件。`reading`はmissed 66.7%、`study_physics_math`はmissed 55.6%と、勉強/読書の話題を静観扱いしすぎる。
- **C_mlp_100kb_weak_all（失敗8/200、矛盾1）**: GOLD-020（大学生活・報告）で`sleepy_calm`（理想`smile_small`/`normal_open`）、GOLD-084（雑談・小ネタ）で`normal2_close`、GOLD-092/095（ユーモアの大げさな嘘）で`wink_giggle`（理想`surprise`/`question`）、GOLD-104（伏線の意外さ）で`sparkle_excited`（理想`question`/`surprise`）、GOLD-127（感情会話の軽い冗談/複雑な文脈）で`smile_small`が禁止プリセットに抵触（矛盾1）。**驚き・疑問のニュアンスを笑い・落ち着きへ寄せすぎる**失敗。
- **F_hybrid_100kb_weak_all（失敗8/200、矛盾0）**: Cと同じユーモア/伏線の失敗に加え、GOLD-037/110（アニメ/伏線の静かな驚き・face_only）で`smile_small`（理想は`sparkle_excited`/`surprise`）。ルールfallbackが静寂・余韻側へ寄せ、**期待された小さな驚き・好奇心の表情を落とす**ケース。unnecessaryと矛盾は0だが、missed 8.38%の一部。
- **教師Swallow（失敗30/200、矛盾5）**: GOLD-009で`big_smile`（禁止プリセット）、`anime_coview`で`big_smile`を多用、`foreshadowing_payoff`/`long_silence`/`temporal_sequences`/`youtube_watching`で不要な強い反応（unnec 52.6%）、`irony_indirect` fit 50%、`persona_expressiveness` missed 60%、`shared_experience` missed 60%、`anime_coview` missed 60%。`duplicate`行は新規反応を抑えられず重複エラー100%。
- **教師Qwen**: fit 75.0%（失敗50件）、`silence`/`duplicate`/pair sensitivity 0%。モード正規化後も静けさ・pair・時系列の表現が弱い。
- **neutral-only**: 全200件でmissed 99.48%、fit 9.5%、diversity 0、expressive 0%。**破綻0%でも失敗**であることを数値で確認。

### 3.4 表現の多様性・中立一辺倒の失敗

| method | expressive% | passive% | diversity bits | unique presets | top1 share% |
|---|---:|---:|---:|---:|---:|
| neutral_only | 0.0 | 100.0 | 0.000 | 1 | 100.0 |
| A_rules | 64.5 | 35.5 | 3.444 | 17 | 27.5 |
| C_mlp_100kb_weak_all | 67.0 | 33.0 | 3.241 | 15 | 22.5 |
| F_hybrid_100kb_weak_all | 62.5 | 37.5 | 3.175 | 16 | 29.5 |
| G_teacher_swallow-8b | 37.0 | 63.0 | 2.553 | 10 | 35.0 |
| G_teacher_qwen2.5-7b-instruct | 39.0 | 61.0 | 2.881 | 14 | 32.5 |

- neutral-onlyは破綻0%だが、fit 9.5%・missed 99.48%・多様性0で明確に失敗。C/Fは中立一辺倒ではなく、表出62–67%、15–16プリセットを使用。既存ルールA（17プリセット、diversity 3.444）が最も多様だが、C/Fも十分に多様で、かつfit/idealが高い。教師は受動63%と保守的で、表出37–39%にとどまる。

### 3.5 レイテンシ・モデルサイズ・メモリ

| 方式/モデル | 実測環境 | p50 | p95 | p99 | サイズ |
|---|---|---:|---:|---:|---:|
| C_mlp_100kb_weak_all | Python numpy参照（Colab CPU、rowあたり） | 0.507 ms | 0.612 ms | 0.664 ms | 104.51 KB |
| C_mlp_1mb_weak_all | 同上 | 1.048 ms | 1.417 ms | 2.186 ms | 798.54 KB |
| C_mlp_5mb_weak_all | 同上 | 0.999 ms | 1.298 ms | 1.794 ms | 4159.98 KB |
| C_mlp_10mb_weak_all | 同上 | 1.028 ms | 1.252 ms | 1.334 ms | 9286.67 KB |
| F_hybrid_100kb_weak_all | モデル推論＋Pythonルール推定加算 | 0.527 ms | 0.632 ms | 0.684 ms | 122.51 KB |
| D_gru_100kb_teacher_mix | Colab GPU単発推論 | 1.092 ms | 1.353 ms | 1.539 ms | 94.88 KB |
| E_bert_tiny_ja | Colab GPU（fp32） / ホストCPU(fp32) | 4.435 ms / 11.51 ms | 5.556 / 21.01 ms | 7.582 / 27.93 ms | int8 4.42MB / fp16 9.42MB |
| 選択C_mlp_100kb Java EPM1 | デスクトップJVM17（ホスト、読み込み除外） | **0.359 ms** | 1.237 ms | 4.144 ms | 104.51 KB |
| A_rules | Python関数 | 約0.02 ms | — | — | 約18 KB |

- Android実機のCPU/メモリ/発熱/バッテリーは**未計測**。上記はColabまたはデスクトップJVMホストの数値で、実機性能を保証しない。
- モデルサイズは`model.bin`+`runtime.txt`+`meta.json`の実バイト。MLP 100KBは104.51KB、Fはルール分込み122.51KB。BERTはint8 npz 4.42MB/fp16 9.42MBだが、性能・遅延・変換コストで不採用。GRU/BERTのメモリはGPU上の参照値のみで、端末実測なし。
- Java↔Pythonパリティは選択C_mlp_100kbでargmax一致100.0%、confidence最大差0.00005、intensity最大差0.000001（[`ANDROID_RUNTIME_REPORT.md`](ANDROID_RUNTIME_REPORT.md)）。

## 4. 教師評価（Method G）の結果

- Pilot（弱ラベル）: Qwen fit 76.43%/破綻1.19%/ideal 23.81%、Swallow 78.10%/0.48%/25.95%、Sarashina部分(n=80) 62.50%/0.00%/13.75%。JSON有効率はQwen/Swallowとも100%、Sarashinaは73.75%でコンセンサスから除外。
- gold 200（著者参照ラベル）: Swallow fit **85.0%**/ideal 48.5%/破綻2.5%/continuity 70.0%/pair sensitivity 0%/duplicate error 100%/unnecessary 52.63%/missed 33.51%。Qwen fit 75.0%/ideal 39.0%/破綻1.0%/continuity 54.0%/pair 0%/duplicate 100%/missed 35.6%。**SwallowはPilot品質でMethod G代表に選定し、goldは選定後に評価した**。
- 教師間一致（Pilot+gold 620共通、Qwen vs Swallow）: preset完全一致43.39%、緩和一致83.39%、Jaccard 0.379、emotion 46.13%、target 59.84%、mode 44.68%（raw）、continuity 41.29%。単一教師を正解にできないことを示す。
- 教師vsルール（gold 200）: Swallow preset完全一致23.5%、ルールpresetが教師acceptableに含まれる率52.5%、emotion 43.5%、raw mode 94.0%、continuity 62.0%。Qwenは13.5%/39.0%/37.0%/46.5%/47.0%。ルールと教師は判断構造が明確に異なる。
- 教師失敗例・不一致60件は`data/human_review_queue.json`（人間確認待ち）と`results/teacher_failures_*.json`に保存。**人間評価は未実施**。

## 5. 失敗事例（実例）

詳細は [`FAILURE_CASES.json`](FAILURE_CASES.json)（各メソッド最大60件、シナリオID・カテゴリ・予測・許容/禁止/理想プリセット・矛盾フラグ付き）。
- A（ルール）: GOLD-004 雑談で`surprise`（理想`question`/`sparkle_excited`）、GOLD-007 朝の挨拶で`sleepy_calm`（理想`shy_happy`/`smile_small`）、GOLD-008で`normal_close`、否定・引用・記憶ペアで複数失敗。
- C_mlp_100kb_weak_all: GOLD-020 学生生活で`sleepy_calm`、GOLD-084 雑談で`normal2_close`、GOLD-092/095 ユーモアの大げさな嘘に`wink_giggle`（理想`surprise`/`question`）、GOLD-104 伏線に`sparkle_excited`（理想`question`/`surprise`）、GOLD-127 感情会話で禁止の`smile_small`（1件の矛盾）。
- F_hybrid_100kb_weak_all: GOLD-037/110 静かな驚き・余韻で`smile_small`（理想`sparkle_excited`/`surprise`）、GOLD-092/095/104はCと同じ。矛盾0だがmissedが残る。
- G_teacher_swallow: GOLD-009で禁止の`big_smile`、GOLD-033/GOLD-006で過剰な`big_smile`/`sparkle_excited`、GOLD-014/023で`normal2_close`（理想は明るい笑顔）。pair・重複・silence失敗が目立つ。
- 学習モデルのテンプレート過適合: GBDT weak_allはtest_id fit 24.1%/gold 28.5%、BERT teacher_mixはdev fit 85.3%/gold 86.0%だがideal 59.5%、GRUは容量増でfit低下（81.5→72.0%）。MLPも1MB/5MB/10MBはdevでは97%台だがgoldでは93.5–94.0%で100KBより低下。

## 6. 総合判断・推奨

1. **採用第一候補（安全重視）: Method F `weak_all` 100KB MLP＋既存ルール安全層**（122.51KB、追加API0）。gold n=200でfit 96.0%、ideal 81.0%、破綻0.0%、unnecessary 0.0%、missed 8.38%、abstain recall 100%、pair sensitivity 50%。既存ルールをfit/ideal/target/missed/破綻で上回り、pair/continuity/多様性のルール強みも概ね維持。**ただしtest_id/test_ood_extraではルールfallback過剰でCより悪化するため、Antigravity統合時にfallback条件を実機ログでA/B調整することが条件**。
2. **表現優先の代替: Method C `weak_all` 100KB MLP単体**（104.51KB）。gold fit 96.0%、ideal 83.0%、missed 4.71%、target misid 26.04%で最良クラス。unnecessary 5.26%、破綻0.5%が残るため、duplicate/low-confidence/silenceの決定論的ガードを併用する。
3. **教師蒸留（teacher_mix）・大容量MLP（1/5/10MB）・GRU・GBDT・BERT-tiny-jaは本研究では採用しない**。精度・サイズ・実装コスト・保守性でC/F 100KBに劣る。GBDT teacher_mix 1MBは88%近いfitだが12.99MBで100KB目標に合わず、GRU/BERTはpair/重複/missedが弱い。**既存ルールを上回る利点が確認できないため、蒸留を目的化しない**。
4. ただしC/Fの高スコアは**著者参照ラベル**に対するもので、同一著者が設計した弱テンプレート学習の影響を含む。実ユーザー自然発話・実機・人間主観評価では順位が変わり得る。リリース判断前に、必ず (a) Antigravityによるblind human review（`data/human_review_queue.json`）、(b) Android実機でのlatency/memory/発熱/60fps回帰、(c) 既存360/320場面＋新規goldでの回帰テスト、を実施する。本研究は**追加API0・既存18プリセット制約内・製品未統合**の研究成果であり、自動採用ではない。

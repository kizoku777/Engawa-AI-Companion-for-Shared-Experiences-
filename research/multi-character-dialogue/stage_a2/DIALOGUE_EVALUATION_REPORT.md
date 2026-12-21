# DIALOGUE_EVALUATION_REPORT — A2-3 自然な掛け合い評価モデル / 独立評価

- 実施日: 2026-12-22 JST
- データ: `stage_a2/data/a2_dataset/`（教師生成 4,032→有効3,892、train 3,134 / dev 388 / test 370、context グループ交差0）
- 実行スクリプト: `stage_a2/scripts/quality_models.py`, `quality_dense_student.py`, `teacher_judge.py`, `teacher_distill.py`, `make_human_eval.py`
- 生結果: `stage_a2/results/quality_full/model_comparison.json`, `results/judge_scores.jsonl`, `results/judge_distill.json`, `models/a2_quality/quality_dense_student.json`, `results/quality_full/dev_failures.json`
- **test set は最終評価で1回のみ使用（`--evaluate-test`）**。モデル選択・閾値は dev のみ。

## 1. ラベルの性質（最重要の注意）
- 学習ラベルは「教師生成条件」: good_balanced/good_creative vs bad（不自然・冗長・鸚鵡返し・機械的交互・面白くない・場面無関係・反復・平板の8種を意図的に生成）。
- 入力は**会話本文（日本語テキスト）のみ**。ラベル生成条件や人手特徴量の正解スコアは入力しない。文脈テキスト（場面・記憶・人格）を併用する Cross-encoder のみ文脈+本文。
- したがって高精度は主に「意図的に作られた欠陥の検出」性能であり、**人間の面白さ・掛け合いの機微の評価性能ではない**。good同士の優劣（どちらがより面白いか）は未学習。LLM Judge スコアも人間GTではない。
- Stage A のような authored oracle の特徴量→ラベル決定式の循環はない（入力は実テキストのみ）。

## 2. モデル比較（dev / sealed test。test は1回評価）

| モデル | 種類 | dev acc | dev pairwise | dev top1 | dev AUC | **test acc** | **test pairwise** | **test top1** | test AUC |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| rule_text_heuristics | ルール（表面特徴） | 0.8608 | 0.8375 | 0.9167 | 0.8155 | 0.8405 | 0.7888 | 0.8621 | 0.7900 |
| tfidf_char1_4_logreg | 軽量特徴（TF-IDF） | 0.8686 | 0.9375 | 0.9667 | 0.9211 | 0.8811 | 0.9310 | 0.9655 | 0.9116 |
| tfidf_ridge_ranker | 軽量特徴（TF-IDF） | 0.8686 | 0.9375 | 0.9667 | 0.9239 | 0.8784 | 0.9353 | 0.9741 | 0.9103 |
| text_features_logreg | 軽量特徴（21表面特徴） | 0.9459 | 0.9875 | 0.9917 | 0.9812 | 0.9486 | 0.9828 | 1.0000 | 0.9789 |
| text_features_gbdt | 軽量特徴（21表面特徴） | 0.9588 | 0.9958 | 1.0000 | 0.9897 | 0.9541 | 0.9914 | 1.0000 | 0.9804 |
| ruri_emb_logreg | 日本語埋め込み（ruri-v3-30m 30M） | 0.7809 | 0.8500 | 0.9417 | 0.8194 | 0.7811 | 0.8578 | 0.9224 | 0.8161 |
| ruri_emb_mlp | 埋め込み+MLP | 0.8479 | 0.8833 | 0.9500 | 0.8906 | 0.8351 | 0.8707 | 0.9483 | 0.8922 |
| e5_emb_logreg | 多言語埋め込み（e5-small） | 0.8866 | 0.9458 | 0.9750 | 0.9363 | 0.8811 | 0.9698 | 1.0000 | 0.9388 |
| e5_emb_mlp | 埋め込み+MLP | 0.9149 | 0.9542 | 0.9750 | 0.9544 | 0.8865 | 0.9655 | 0.9828 | 0.9539 |
| pairwise_ranknet | 選好学習（ruri+e5+特徴、RankNet） | 0.9768 | 0.9958 | 1.0000 | 0.9918 | **0.9676** | **0.9957** | 1.0000 | **0.9938** |
| finetuned_ruri30m_classifier | 小型Transformer fine-tune（last 4 layers、2 epoch、2000 train cap） | 0.9639 | 0.9958 | 1.0000 | 0.9931 | **0.9703** | 0.9914 | 1.0000 | 0.9890 |
| cross_encoder_zeroshot | Cross-encoder 事前学習ゼロショット | 0.6701 | 0.4417 | 0.5500 | 0.4618 | 0.6541 | 0.4440 | 0.5603 | 0.4540 |

- 注意: test の pair 数は dev 120 contexts / 240 pairs、test 同数（pairwise_acc は good>bad の割合、top1 は context 内の good が bad を上回る割合）。test n=370。
- 最良は `finetuned_ruri30m` と `pairwise_ranknet`。ただし両者も「bad条件検出」であり、good同士のランキングや人間の面白さではない。
- Cross-encoder は事前学習 relevance モデルをそのまま使うと good/bad 分離に失敗（pairwise 0.444、AUC 0.454）。ファインチューニングせずに C/D を採用しない判断。
- ruri 単体は e5 より弱い。ruri は fine-tune で大きく改善（0.78→0.97）。
- 軽量な21表面特徴モデルが強いのは、bad条件の多くが機械的交互・反復・鸚鵡返し・長文・メタ語などの表層欠陥を持つため。自然な good同士の差は測れていない。

### 学習条件
- 温度・クラス重み: LogisticRegression(class_weight=balanced, C=4 など)。TF-IDF char 1–4 gram, sublinear, max_features 30k。
- ruri fine-tune: 36.7M params、エポックあたり train 2,000件（固定seed層化サブサンプル）を2 epoch、CPU 6スレッドで 285.8秒。GPU大規模FTは未実施。
- `quality_dense_student.py`: 21特徴量のロジスティック（dev acc 0.9459 / pair 0.9875、test は `models/a2_quality/quality_dense_student.json`）と MLP（10,138 bytes ONNX、max_abs_diff 1.19e-7）。Android 参照実装 `DialogueQualityStudent.java` はこのロジスティック係数を移植。

## 3. 独立 LLM Judge（Qwen2.5-14B-Instruct 4bit）
- 対象: train 120件 + dev 60件（good 117 / bad 63）、本文のみ提示し生成条件ラベルは非提示。180/180 パース成功（実測204.7秒、teacher judge は Qwen3-8B と別系統）。
- 結果: good 平均 overall 3.479 vs bad 2.857（Mann-Whitney p=3.39e-07）、good>bad の割合 0.5575（ペア比較）。
  - 次元別 good/bad: naturalness 3.675/3.032、banter_fun 2.624/1.952、context_fit 3.855/3.127、persona_consistency 4.530/3.968、memory_use 3.496/2.714。
- 解釈: 教師条件との相関は統計的にあるが、LLM Judge でも bad を natural と誤認する例は多い。Judge は合成ラベルであり人間評価ではない。
- Judge 蒸留（train 120 → dev 60、Ridge）: 21表面特徴 Spearman 0.467 / ペア一致 0.738、e5埋め込み 0.447 / 0.727、ruri 0.258 / 0.628。サンプル数が小さく、教師条件の品質モデルより弱い。選好学習の追加教師信号として限定的に有用。

## 4. 失敗例・弱点
- `results/quality_full/dev_failures.json` に保存（最良モデル pairwise_ranknet の dev 誤り）。good を bad 扱いする例、bad のうち flat/offtopic を good と誤認する例を含む。
- 最大の弱点: **意図的bad条件の検出に最適化されやすく、自然な会話同士の「面白さ・掛け合いの質」**を測れていない。good同士の選好データ・人間スコアが必要。
- LLM Judge の評価は「面白さ」平均 banter_fun 2.6台と辛口で、生成会話自体の娯楽品質は限定的。
- 人間評価シート: `stage_a2/human_eval/human_scoring_sheet.csv`（40件、dev から無作為、採点欄は**空欄**）、`human_scoring_key.json` は別管理。**人間採点は未実施であり、人間品質確認済みとは主張しない。**

## 5. 再現・次段への接続
- `scripts/quality_models.py --data-dir data/a2_dataset --out results/quality_full --evaluate-test`（16分前後、CPU）。
- A2-5 の実況、A2-6 の再蒸留、TalkMatrix の quality 拡張は、この結果（21特徴モデル・pairwise RankNet/Ridge・TF-IDF）と整合する範囲で利用。A2-7 の自動反復は dev/fresh-dev のみで別途実施（`results/auto_iterate/`）。
- Android統合は軽量21特徴ロジスティックのみを debug限定・既定OFFで参照。大規模 Transformer/埋め込みは APK に含めない。

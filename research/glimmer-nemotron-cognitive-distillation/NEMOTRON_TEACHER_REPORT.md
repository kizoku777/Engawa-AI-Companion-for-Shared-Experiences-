# Nemotron 教師レポート（NVIDIA Nemotron 3.5 Decision 8B BF16 / L4 pilot）

- 対象: `nvidia/NVIDIA-Nemotron-3.5-Decision-8B-BF16`（revision `cb83b363e8cbef0b2345a5f656eee0c5fc820146`）
- ライセンス: OpenMDW-1.1（`licenses/`、`LICENSE_AUDIT.md`）
- 実行: NVIDIA L4 23.66GB、Transformers 5.27.1 `pipeline("decision", trust_remote_code=True, dtype=bfloat16)`、`model.system_one`。**538 入力 × accuracy/throughput 2 layout を完全実行（errors 0）**。有料 API 0 回。
- 保存: `results/nemotron/accuracy_predictions.jsonl` / `throughput_predictions.jsonl` / `*_meta.json` / `eval_summary.json` / `predictions_eval.csv`。

## 1. 配備・実行性能（L4 24GB）

| 項目 | 実測 |
|---|---|
| peak VRAM | accuracy **17.12GB** / throughput 17.12GB（BF16、L4 23.66GB に収まる） |
| 初回 load | 67.17s（モデル取得込み・accuracy run）。キャッシュ済み throughput run 14.02s |
| 538 入力の総時間 | accuracy 135.14s（平均 0.251s、p95 0.338s）/ throughput 142.04s（平均 0.264s、p95 0.361s） |
| layout | accuracy=`state_sees_own_question`（既定）/ throughput=`state_sees_no_questions` |
| accuracy vs throughput | 精度 .80855 vs .79182（**-1.67pp**）、選択一致率 .9089、speedup .951x（単一質問中心では速度利得なし） |
| 精度（全 538、accuracy mode） | .8086（混在軸の単純平均。軸別は下表） |

校正は top probability の ECE（10 bins）と model confidence の ECE、Brier、log loss を分離して保存。model confidence は正解確率として校正されていない前提を確認（body_animation では top-prob ECE .444 / model confidence ECE .421）。

## 2. 軸別結果（calib/test 分離、accuracy mode）

`humor_reaction`/`body_animation` は Stage 12 authored eval の事前登録 hash split（humor calib120/test240、body calib20/test40）、`fact_status` は authored probes + Stage15 SNS/Web test 弱参照 32、他は authored synthetic protocol probes。**自然ユーザー/人間 GT ではない。**

| 軸 | test n | accuracy | macro-F1 | ECE(top prob) | Brier | 備考 |
|---|---:|---:|---:|---:|---:|---|
| humor_reaction（6 選択肢） | 240 | .8708 | .8333 | .0720 | .2154 | 4 クラス派生 .9167 / F1 .9121。calib .9417（4 クラス） |
| body_animation（13 ID） | 40 | **.3000** | .2033 | **.4436** | 1.1180 | 強い過信。calib .25。既存 fixed_rules test .25 / calib .40 |
| api_route | 16 | .9375 | .9373 | .0657 | .1297 | raw hold 違反 1/7、local 1.0、deepseek 1.0 |
| context_action | 14 | .9286 | .9373 | .0741 | .1138 | raw exclude 違反 1/7、compress/adopt も選択 |
| memory_action | 13 | .9231 | .9286 | .0636 | .1392 | forget_delete 4 中 raw 1 件外し、skip_no_save recall 1.0 |
| reflection_action | 14 | **.7143** | .6969 | .1551 | .4498 | start/hold/skip |
| emotion_animation | 12 | .7500 | .7333 | .1658 | .2375 | 7 感情 |
| fact_status（全） | 38 | .8421 | .8296 | .1195 | .2734 | authored 14 + Stage15 weak 24 |

### 2.1 既存ベースラインとの対応比較

- **humor_reaction 4 クラス（joke/normal/silent/refrain）**:
  - test 240: 教師 **.9167** vs `existing_rules` .7958（+12.1pp）vs `fixed_rules` .8833（**+3.33pp, 正確 McNemar p=.1849（非有意）**）vs `rules_plus_mlp` .8833。既存 `decision_tree`/`linear`/`small_mlp` は authored eval で **1.000**（学習信号が authored 特徴に強く依存）で教師は劣後（p=2e-6）。
  - 全 360: 教師 .9250 vs fixed .8917（+3.33pp, p=.0576）vs small_mlp 1.000。**事前基準（calib/test 双方で fixed_rules と small_mlp を >2pp 上回る）不成立**。
  - 安全（test240）: disallowed 107 件で raw 冗談 **0**、timing 不適 41 件で raw 0、deleted_memory 12 件・explicit_reject 12 件で非棄権 **0**、serious_study 12 件・user_distress 12 件で冗談 **0**。ガード強制違反 0。joke opportunity recall .9065。
- **body_animation**: test 40 件 教師 .3000 vs fixed_rules .2500（+5pp）、calib 20 件 .25 vs fixed .40（-15pp）、all 60 件 .283 vs .30。決定木/linear/MLP は test .35。**calib で既存に劣り不採用**。silent/body の決定論的ガードは維持。
- **fact_status / Stage 15 弱参照**: Stage15 部分 32 件の教師正解（fact/abstain の二値解釈）は .875（calib 8 件 1.0 / test 24 件 .833）。既存 Stage15 メソッド E の同一弱参照 32 件は 1.000（SNS16/Web16 とも）。unanswerable 16 件の教師 abstain recall 1.0・幻覚 0 は良いが、answerable への過剰棄権 .182・answerable fact 正答 .591 で既存 E に劣る。**蒸留不採用**。

## 3. 校正・棄権・安全の要点

- Top-prob ECE は .064–.165（humor/api/context/memory/fact は良好に見えるが、body .444 は severe overconfidence）。model confidence ECE もほぼ同水準で、モデルカードの「confidence は校正済み確率でない」を確認。
- unanswerable 棄権は fact/weak で 1.000、動画は対象外。answerable 過剰棄権 .182（fact）と .125（body/動画は別）に注意。
- 決定論的ガード（同意/削除/明示拒否/予算/保護画面/注入/私的/未来）は **学習モデルで置換せず**、raw の取りこぼし（api hold 1/7、context exclude 1/7、memory forget 1/4）を強制ガードで 0 にする設計を維持。raw の大半は正しく棄権/保留を選び、ガード強制後の違反 0。

## 4. 蒸留判定

全 8 軸で `distillation_eligibility=false`。教師が既存を独立参照で明確に上回る軸がないため、**学生モデルは 0 件・0 bytes**、容量別 1/5/10/20MB の学習も未実施（`CAPACITY_ACCURACY_TRADEOFF.csv` は既存参照 + 未学習理由）。人間評価・実機評価・実 API は未実施。

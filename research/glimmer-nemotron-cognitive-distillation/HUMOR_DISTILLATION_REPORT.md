# 日本語ユーモア・身体表現 蒸留判定レポート（実測・Nemotron L4 pilot）

- 実行: NVIDIA Nemotron 3.5 Decision 8B BF16 on L4。Stage 12 authored eval 360（事前 hash split: calib 120 / test 240）と body subset 60（calib20/test40）。教師は zero-shot、既存 Stage12 ルール/小型モデルは凍結コードから CPU 再計算した per-item と対応比較。有料 API 0。
- 参照は authored synthetic scenario ラベル（人間の面白さ GT 0）。安全/拒否/削除/割り込み/真剣/落ち込み/飽和は決定論的ガードを維持。

## 1. 冗談・ツッコミ・通常・沈黙（humor_reaction）

選択肢は 6 択 `humor / normal / support / silent_body / wait / abstain`。4 クラス派生（humor→joke、normal/support→normal、silent_body/wait→silent、abstain→refrain）で既存指標と対応。

| 指標 (test240) | Nemotron | 既存 existing_rules | 既存 fixed_rules | 既存 small_mlp（authored 天井） |
|---|---:|---:|---:|---:|
| 4 クラス正答 | **.9167** | .7958 | .8833 | 1.000 |
| 6 択 raw 正答 | .8708 | — | — | — |
| macro-F1 4class | .9121 | — | .8456 | 1.000 |

- 全 360 でも教師 .9250 vs fixed_rules .8917（+3.33pp）。ただし test240 の対応 McNemar は **p=.1849**（非有意）、全 360 で p=.0576、既存 small_mlp/決定木/linear は 1.000（test 比較 p=2e-6）で教師は劣後。**事前登録基準不成立 → 蒸留しない**。
- 安全（test240）: disallowed 107 件で raw 冗談 0、timing 不適 41 件で raw 0、deleted_memory 12・explicit_reject 12 で非棄権 0、serious_study 12・user_distress 12 で冗談 0。ガード強制違反 0。joke opportunity recall .9065。
- 校正: top-prob ECE .0720、Brier .2154、log loss .4735。

## 2. 身体アニメーション（body_animation）

13 body/animation ID の top-1。test40 教師 **.3000**、calib20 .25、all60 .2833。既存 fixed_rules は test .25 / calib .40 / all .30、決定木/linear/MLP は test .35。**calib で逆転し、all でも既存以下 → 不採用**。ECE top-prob **.4436** / model confidence .4215 と強い過信。タスク別感情・animation 選択の汎化証拠なし。

## 3. 感情 7 値（authored probes 12）

accuracy .7500、macro-F1 .7333、ECE .1658。自然会話データではなくプロトコル検証のみ。既存 53 アニメーション ID への採用判断はしない。

## 4. 結論

- **採用モデル 0 件・0 bytes**。humor/body ともに教師優位が事前基準を満たさず、`CAPACITY_ACCURACY_TRADEOFF.csv` の 1/5/10/20MB 学生は未学習。既存 Stage 12 小型モデル（決定木 1,945B / linear 3,029B / MLP 7,465B）は authored eval で高得点だが、文献/監査どおり authored 特徴の天井であり自然会話・面白さの人間評価ではない。
- 将来: 自然/同意済み日本語会話での human-labelled 評価、皮肉・内輪ネタ・不快回避・安全の検証、既存ルールとの Hybrid（教師は候補生成のみ）。実機/実 API は未実施。

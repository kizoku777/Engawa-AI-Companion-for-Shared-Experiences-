# 教師モデル品質レポート（TEACHER_QUALITY_REPORT.md）

- 目的: オープンウェイト教師のPilot出力を、**単一教師を絶対的正解にせず**、JSON遵守・語彙遵守・参照ラベルとの一致・教師間一致/不一致・ルールとの比較・失敗例・コンセンサス形成の観点で評価する。
- 生データ: `data/pilot_420.jsonl`（Pilot 420 = train 300 / dev 60 / test_id 60）、`results/teacher_outputs_pilot.jsonl`、`results/teacher_outputs_gold.jsonl`、`results/teacher_outputs_expanded.jsonl`、`results/teacher_outputs_sarashina80.jsonl`、`results/teacher_quality_summary.json`、`data/human_review_queue.json`。
- 再評価: `scripts/build_teacher_labels.py` が生の`raw_output`を現行パーサで再正規化し、教師出力の`parsed`を統一して集計する（Pilot前半と拡張でパーサのエイリアスが更新されたため）。
- **評価種別**: 本レポートの「参照ラベル一致」は自動評価、「教師間一致」は教師間の合意、「gold一致」は著者参照ラベル（人間評価ではない）との比較。人間被験者評価は未実施。

## 1. 教師候補と実行条件

| alias | モデル | ライセンス | 実行数 | 量子化 | 備考 |
|---|---|---|---:|---|---|
| `qwen2.5-7b-instruct` | Qwen/Qwen2.5-7B-Instruct (7.62B) | Apache-2.0 | Pilot 420 / gold 200 / expanded 300 | 4bit NF4, fp16 compute | 主教師 |
| `swallow-8b` | tokyotech-llm/Llama-3.1-Swallow-8B-Instruct-v0.3 (8.03B) | Llama 3.1 community license | Pilot 420 / gold 200 | 4bit NF4, fp16 compute | 日本語特化の別系統教師 |
| `sarashina-3b` | sbintuitions/sarashina2.2-3b-instruct-v0.1 (3.36B) | MIT | Pilot部分 80（予定） | 4bit NF4, fp16 compute | 軽量日本語モデルの品質確認。JSON/語彙遵守が基準未満ならコンセンサスから除外 |

※ 初回スモークでは各モデル4件を実行し、その後Pilotを本実行。Qwen2.5-7Bは先行セッション消失時に272件まで保存済みだったため、残り148件を再開して合計420件を取得した。セッション消失・再開の詳細は[`CU_USAGE.md`](CU_USAGE.md)。

## 2. JSON遵守・出力形式（Pilot）

| alias | n | JSON有効率% | 出力トークン平均 | 遅延 p50 (s/件) | 遅延 p95 (s/件) | 読み込み秒（session2） | ピークGPU MB | 主な正規化フラグ |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| qwen2.5-7b-instruct | 420 | **100.0** | 161.9 | 5.894 | 6.524 | 436.9（初回ダウンロード含む） | 7183.8 | acceptable_preset_invalid 70, forbidden_preset_invalid 18, emotion_aliased_or_invalid 11 |
| swallow-8b | 420 | **100.0** | 158.3 | 6.154 | 6.486 | 220.7（初回ダウンロード含む） | 7756.8 | acceptable_preset_invalid 14, gesture_invalid_or_derived 6, emotion_aliased_or_invalid 5 |
| sarashina-3b (部分) | 80 | **73.75** | 194.0 | 4.230 | 5.225 | 78.2（拡張時） | 4468.9 | invalid_json 21, gesture_invalid_or_derived 19, emotion_aliased_or_invalid 7, target_aliased_or_invalid 2 |

- Qwen・SwallowともPilot全420件でJSONとして解析可能で、`preferred_preset`は18プリセット内に収まった。一方、`acceptable_presets`に`worry`・`comfort`等の存在しない感情語や、モーション名（`wobble`, `big_shock`等）を混ぜるケースがあった（Qwenで70件、Swallowで14件のacceptable無効語フラグ）。モーション名の一部はプリセットへ正規化し、それでも対応しない語はフラグを立てて除外した。SwallowはQwenより語彙遵守が良好。
- `speech_mode`のraw一致率は**Qwen 45.0% / Swallow 96.67%**と大きく異なった。Qwenはキャラクター発話案が非空の場面でも`face_only`/`observe`を多く選んだが、Swallowはほぼ契約どおり`speak`を選んだ。ランタイム契約（発話案非空→speak）に合わせ、評価・蒸留ではmodeをドラフト整合に正規化しつつ、raw mode一致率は品質指標として保存した。教師モデル一般に「全員がface_onlyを選ぶ」わけではない。

## 3. 参照弱ラベルとの一致（Pilot 420、自動評価）

弱ラベルは生成テンプレート由来のラベルであり**正解ではない**。教師がテンプレートの想定とどう違うかを測る参考値。

| alias | preset fit% | ideal preset% | contradiction% | gesture fit% | emotion acc% | target acc% | mode acc% (正規化) | raw mode match% | continuity acc% | diversity bits | 表出preset% | 受動preset% |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| qwen2.5-7b-instruct | 76.43 | 23.81 | 1.19 | 14.29 | 30.95 | 29.52 | 100.0 | 45.00 | 50.95 | 2.955 | 43.33 | 56.67 |
| swallow-8b | 78.10 | 25.95 | 0.48 | 26.90 | 28.10 | 26.90 | 96.90 | 96.67 | 65.24 | 2.713 | 40.95 | 59.05 |
| sarashina-3b (部分) | 62.50 | 13.75 | 0.00 | 18.75 | 15.00 | 15.00 | 100.0 | 78.75 | 66.25 | 3.038 | 33.75 | 66.25 |

- 両教師とも破綻率が低く（Qwen 1.19%、Swallow 0.48%）、多様な18プリセットを使う（エントロピー2.955/2.713 bits）が、我々のテンプレート理想プリセット（`ideal_preset_rate` 23.81/25.95%）やgesture（プリセット付随motion）・emotion・target・continuityの一致は低い。**教師は我々のテンプレート設計とは異なる表現・語彙選択をする**ことが分かる（したがって教師出力をそのまま弱ラベルの代用にはせず、コンセンサスとして別管理する）。
- 教師は受動preset（`normal_close`/`normal2_close`/`normal_open`/`normal2_open`）を56.67%（Qwen）/59.05%（Swallow）選び、弱テンプレートより控えめ。`big_smile`や`wink_giggle`などのピークを避ける安全志向が見られる。中立一辺倒ではない（表出43.33%/40.95%）。
- SwallowはQwenより語彙遵守（無効acceptableフラグ14 vs 70）、破綻率（0.48% vs 1.19%）、continuity一致（65.24% vs 50.95%）、raw mode一致（96.67% vs 45.0%）で優る。Pilot品質ではSwallowがMethod G代表候補として最有力。
- `ideal_preset_rate`やgesture fitの低さは、教師のgestureがプリセット付随motionと独立に選ばれていること、およびテンプレートの厳しい単一理想ラベルに起因する。ランタイムではgestureをプリセットから導出するため、gesture適合率は参考指標である。

## 4. 教師間一致・不一致（Pilot + goldの共通場面）

| pair | n common | 両方JSON有効% | preset exact% | preset lenient% (相手のacceptableに含む) | acceptable Jaccard | emotion% | target% | mode% | continuity% |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| qwen vs swallow | 620 | 100.0 | 43.39 | 83.39 | 0.379 | 46.13 | 59.84 | 44.68 | 41.29 |
| qwen vs sarashina(部分) | 80 | 73.75 | 21.25 | 48.75 | 0.148 | 23.75 | 20.00 | 57.50 | 65.00 |
| swallow vs sarashina(部分) | 80 | 73.75 | 22.50 | 45.00 | 0.151 | 30.00 | 35.00 | 73.75 | 51.25 |

- **Qwen vs Swallow**（Pilot420 + gold200 = 620共通）: preferred preset完全一致43.39%、相手のacceptableに含まれる緩和一致83.39%、acceptable Jaccard平均0.379、emotion一致46.13%、target 59.84%、raw mode 44.68%、continuity 41.29%。両者は同じ場面で過半数で別のプリセットを選ぶが、約83%はどちらかの許容範囲に入る。単一教師を正解にする危険性を示す。
- **Sarashina2.2-3B**（部分80共通）: JSON有効率73.75%のため両方有効な比較が限定的。Qwen/Swallowとのpreset完全一致21–23%、緩和一致45–49%、Jaccard 0.15と低く、語彙・構造の遵守不足が目立つ。Pilot n=80（基準n>=200未満）かつJSON有効率90%未満のため、**教師コンセンサスから除外**した（結果は品質比較用に保存）。
- Pilotで教師と既存ルール（Method A）の一致: Qwenはpreset完全一致21.19%／ルールpresetが教師acceptableに含まれる率40.48%、emotion 45.24%、raw mode 44.05%、continuity 48.33%。Swallowはpreset完全一致24.76%／ルールpresetが教師acceptableに含まれる率49.52%、emotion 33.81%、raw mode 96.19%（ルールのmode判定と高一致）、continuity 61.43%。
- 不一致例は`data/human_review_queue.json`（Pilotから60件）と`results/teacher_failures_*.json`に保存。教師間不一致は「どちらかが誤り」と即断せず、表現の許容範囲・解釈の違いとして人間確認へ回す。

## 5. 教師 vs 既存ルール（Method A）・gold参照ラベル

gold 200場面（手書きOOD、著者参照ラベル）の教師出力（Qwen/Swallow各200件）:

| alias | preset fit% | ideal% | contra% | gesture fit% | emotion% | target acc% | mode acc% | silence acc% | continuity% | dup error% | unnec% | missed% | diversity bits | 表出% |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| qwen2.5-7b-instruct | 75.0 | 39.0 | 1.0 | 27.5 | 42.0 | 41.5 | 100.0 | 100.0 | 54.0 | 100.0 | 0.0 | 35.6 | 2.881 | 39.0 |
| swallow-8b | **85.0** | 48.5 | 2.5 | 48.5 | 52.5 | 38.0 | 95.0 | 95.0 | 70.0 | 100.0 | 52.63 | 33.5 | 2.553 | 37.0 |

- **参照ラベルとの比較**: Swallowはpreset fit 85.0%（Method Aルール83.5%をわずかに上回る）だが、理想preset 48.5%（ルール67.0%）、破綻2.5%（同3.0%）、continuity 70.0%（同97.0%）、重複反応エラー100%（同0%）、不要反応52.6%（同5.3%）、重要反応見逃し33.5%（同12.0%）だった。Qwenはfit 75.0%でルールを下回る。
- **人格・記憶pair**: goldの10ペアで、Qwenはpair両方理想0.0%・sensitivity 0.0%、Swallowは10.0%・0.0%。N数は10ペアと小さいが、教師は人格・記憶による意図的な表現差をほとんど反映しない。
- **教師 vs ルール（gold共通200）**: Qwenはpreset完全一致13.5%／ルールpresetが教師acceptableに含まれる率39.0%、emotion 37.0%、raw mode 46.5%、continuity 47.0%。Swallowは23.5%／52.5%、emotion 43.5%、raw mode 94.0%、continuity 62.0%。教師と既存ルールはかなり異なる判断をする。
- **含意**: 教師は「自然な表現の別解」を広く出せるが、既存18プリセット制約・silence・重複抑制・人格/記憶pairについては我々の参照ラベルやルールと大きくずれる。**教師出力を正解ラベルとしてそのまま拡散すると、重複反応・不要な強い反応・pair感度低下を学習し得る**。実際、教師コンセンサスを混ぜた蒸留（teacher_mix）は、教師なし弱ラベル学習（weak_all）よりgold性能が低くなる傾向を後述の独立評価で確認する。
- 参考: Pilot（弱テンプレートラベル）での教師 vs ルール一致はQwen 21.19%/40.48%（完全/許容）、Swallow 24.76%/49.52%で、goldと同様に不一致が大きい。
- 教師がgold参照ラベルと矛盾した出力は`results/teacher_failures_*_gold.json`、不一致の生例は`data/human_review_queue.json`に保存。著者参照ラベル側にも厳しすぎる単一理想・複数許容の不足があり得るため、数値は「教師の誤り率」ではなく「参照設計との差」として解釈する。

## 6. コンセンサス形成

- 採用基準（Pilot実行前に規定）: `n_pilot >= 200` かつ `JSON有効率 >= 90%`。両方を満たす教師だけをコンセンサスに使う。
- 集約:
  - `preferred_preset`: 教師のpreferred投票を優先。同数なら他教師のacceptableでの支持数、教師優先順位、平均confidenceで決定。
  - `acceptable_presets`: 採用教師のpreferred＋過半数のacceptableを統合（最大5）。
  - `forbidden_presets`: 過半数のforbiddenからacceptableを除外。
  - `emotion` / `emotion_target` / `continuity`: 多数決、同数は優先順位・confidence。
  - `speech_mode`: ランタイム契約（発話案非空→speak、空→非発話教師多数orシナリオ仕様）を採用。
  - `emotion_intensity`: 中央値、`confidence`: 平均。
- 追加expanded 300 trainはQwen単独教師ラベル（n_teachers=1）として保存し、Pilot 300 trainの2教師コンセンサスと区別してsupportを記録する。
- 出力: `data/teacher_consensus.jsonl`（`teachers`, `per_teacher`, `agreement`付き）。gold 200の教師出力は評価用であり学習には使わない。
- 結果（最終）: 採用教師 **Qwen2.5-7B-Instruct + Swallow-8B**（両者ともn_pilot=420、JSON有効率100%、基準を満たす）。Sarashina2.2-3Bはn_pilot=80・JSON有効率73.75%で基準未達のため除外。コンセンサスは**920行**（Pilot 420 + gold 200 = 2教師コンセンサス620行、expanded 300 = Qwen単一教師silver 300行）。2教師のpreset supportは完全一致43.39%・緩和一致83.39%、全ヘッド完全一致（unanimous）は318/620行（51.3%）。学習に使うのはtrainの**約600行**（Pilot train 300の2教師コンセンサス + expanded 300のQwen silver）のみで、dev/test_id/goldの教師ラベルは評価・分析用に隔離する。詳細は`results/teacher_quality_summary.json`と`data/teacher_consensus.jsonl`の`agreement`/`per_teacher`。

## 7. 失敗例・人間確認用サンプル

- `results/teacher_failures_qwen2.5-7b-instruct_pilot.json` / `_gold.json`、`results/teacher_failures_swallow-8b_*.json`、`results/teacher_failures_sarashina-3b_*.json` に、参照ラベルと不一致/矛盾した出力を保存。
- `data/human_review_queue.json` に教師間でpresetまたはmodeが不一致の最大60件を、入力・教師出力・参照ラベル（goldのみ）付きで保存（`human_review_completed=false`）。**人間評価は未実施**。
- 既知の教師失敗パターン:
  - Qwen: acceptable/forbiddenへの存在しない語・モーション名の混入。
  - Sarashina(スモーク): 存在しないプリセット（`shut_eye_grip`, `slow_sigh`等）の生成、キー名スペルミス、長いrationaleによるトークン上限でのJSON途中切れ。
  - 全教師: 発話案があるのに`face_only`を選ぶmodeバイアス。
  - 教師はreferenceの理想プリセットより受動的な選択が多い（安全志向またはテンプレートの想定との差）。

## 8. 限界と結論

- 教師品質の「正解」は存在しない。本研究では弱テンプレートラベル・著者goldラベル・教師間一致・ルールとの比較を並置し、単一教師を絶対視しない。
- 教師モデルはT4 16GBで4bit推論した。bf16/8bit/大規模モデル、追加のプロンプトチューニング、複数回サンプリングによる自己整合性は未実施。
- コンセンサスは蒸留用の弱教師信号であり、ゴールド正解ではない。最終的な採用判断は独立評価（[`INDEPENDENT_EVALUATION.md`](INDEPENDENT_EVALUATION.md)）と安全性・コストで行う。

# 人格・記憶・関係性の寄与とAblation（PERSONALITY_MEMORY_ABLATION.md）

- 問い: 同じ発言・状況でも、過去の共同体験、関係性、好意/信頼、過去の失敗/成功、人格、長期的な機嫌、現在の感情状態によって表情・しぐさは変わるべきか。また、人格・記憶の追加が表現品質を改善するか、不要な情報で悪化させないか。
- 重点: Antigravityの合成360場面ではE_lite（記憶・人格なし）とE_full（完全統合）が同点（100%）になった。その原因を分析し、**合成テンプレートに依存しない手書きOOD 200のペア**と**複数教師ラベル**で再検証する。
- 結果生データ: `results/memory_persona_ablation.json`（`ablation_runtime.py`）、`results/temporal_nonverbal_consistency_analysis.json`、`results/category_breakdown_gold.json`、`results/gold_predictions_by_method.json`。

## 1. Antigravity合成評価の再確認（参照値）

`reference_snapshot/antigravity_psd/EVALUATION_REPORT.md` / `METHOD_COMPARISON.csv`（360場面・dev 200/eval 160）:
- E_lite（記憶・人格なし軽量統合）: 適合率100%、破綻0%、重複0%
- E_full（完全統合）: 適合率100%、破綻0%、重複0%
- つまり**元の360場面ではE_liteとE_fullが同点**。360場面のラベルはテンプレート生成側が`acceptable_presets`を広く設定し、memory/persona修飾がなくても許容プリセットに入るように作られていたこと、またE_lite/E_fullが同じ語用論ガードとTemporalを共有していたことが主因。

Antigravityは後に`EVALUATION_DATASET_INDEPENDENT_V2.jsonl`（320場面）でペア評価を追加し、`INDEPENDENT_EVAL_COMPARISON.csv` / `ABLATION_COMPARISON.csv` では:
- E_lite: context fit 85.31%、contradiction 4.06%、nuance depth 78.12%、pair authenticity 0.00%
- E_full: context fit 88.44%、contradiction 3.12%、nuance depth 88.12%、pair authenticity 82.35%
- ablation_no_memory: 87.19% / 4.06% / 81.56% / 32.35%
- ablation_no_persona: 86.56% / 3.12% / 84.69% / 50.00%
- ablation_no_pragmatic_guard: 50.62% / 41.56% / 41.56% / 100.00%
- ablation_no_temporal: 80.94% / 5.62% / 80.62% / 82.35%

ただしV2も**合成テンプレート**（同一発言を高familiarity/低familiarity、calm/lively personaで繰り返すペア）であり、ラベルもAntigravity自身の設計に基づく。E_fullのpair authenticity 82.35%はルール内の明示的閾値（familiarity≥0.72、sharedHist≥0.35、persona≤0.78/≥1.22）がペアラベルに直接対応しているためで、未知の自然言語での有効性を保証しない。この点を本研究の独立評価で検証する。

## 2. 本研究の評価設計

### 2.1 手書きOODペア（gold 200内、計10ペア）
- **人格ペア（5ペア = 10場面）**: 同一イベント・同一発話に対し、`persona_expressiveness=0.65`（calm） vs `1.35`（lively）を設定。例: 大会優勝（calm→`smile_small`理想、lively→`big_smile`理想）、約束破りへの怒り（calm→`jito_tsukkomi`、lively→`angry_shout`）、急な停電（calm→`surprise`、lively→`shock_scream`）、温かい言葉（calm→`smile_small`、lively→`big_smile`）、成功報告（calm→`smile_small`、lively→`smug_cat`）。
- **記憶・関係性ペア（5ペア = 10場面）**: 同じ発言でも、長年の相棒（familiarity≈0.88、sharedHistory≈+0.65、履歴メモあり） vs 知り合ったばかり（familiarity≈0.15、sharedHistory≈0、履歴なし）またはぎくしゃくした関係（familiarity≈0.45、sharedHistory≈−0.55）。例: 今日も話せてよかった（warm→`big_smile`理想、stranger→`smile_small`理想）、パズル達成、以前の冗談、過去の失敗、悩み相談。過去の失敗ペアはwarm→`smile_small`/`wink_giggle`、strained→`normal_open`。
- 評価:
  - `pair_both_ideal_rate`: ペア両方がそれぞれの理想プリセットに一致した率
  - `pair_sensitivity_rate`: 両方が理想一致し、かつ**異なるプリセット**を選んだ率（同じneutralへ潰れない）
  - 全体のpreset fit / ideal / contradiction / nuance
  - 記憶・人格を特徴から除いた場合の変化

### 2.2 既存ルールのablation（Method A、`ablation_runtime.py`）
`predict_rules`の`use_memory` / `use_persona` / `use_intensity` / `use_guard` / `use_temporal`を切り替えてgold 200で評価。**結果は §4 に実測を記載**。

### 2.3 学習モデルの特徴量ablation
- 学習時にメモリ・人格特徴を学習していても、実行時にそれらを既定値へ潰して推論すると性能がどう変わるかを検証（`memory` = familiarity 0.5 / sharedHistory 0 / note空、`persona` = expressiveness 1.0、`fatigue` = sleepiness 0.2 / energy 0.6）。Androidで`AdaptiveProfile`や`NarrativeMemory`が無効な状況の性能低下を確認する目的。
- 教師コンセンサスラベルは、記憶・人格を含む実行時コンテキストを与えた教師判断に基づく。ただし教師自身がペアの違いをどの程度反映しているかは`TEACHER_QUALITY_REPORT.md`の教師間一致・goldペアで確認する。

## 3. E_liteとE_fullが同点になった原因の整理

1. **元360場面のラベル設計**: `acceptable_presets`が広く、memory/persona修飾前のデフォルトpresetでも許容される場面が多い。E_liteでもfit=100%になり得た。
2. **ペア評価の欠如**: 同じ発言・状況で関係性/人格だけを変える対照ペアが元360場面の主評価に含まれていなかった（V2で追加された）。
3. **安全ガードの共有**: E_lite/E_fullは同じ整合性ガード・Temporal・基本OCCロジックを共有しており、記憶・人格の差は弱い修飾（±12%/±18%等）に限られる。多くの場面で最終presetが変わらない。
4. **合成テンプレートの規則性**: 教師なしのルール設計者がラベル条件（familiarity≥0.72等）とルールの閾値を同時に設計したため、ルールがペアラベルに構造的に一致しやすい（V2のpair authenticityがE_fullで高い）。
5. **安全性優先の設計**: 困窮・勉強静観・低確信・重複では記憶・人格より安全ガードが優先される。これは意図した設計だが、全体平均では差が出にくい。

## 4. 本研究の実測結果

### 4.1 既存ルールのablation（gold 200）

| variant | preset fit% | ideal% | contra% | pair both ideal% | pair sensitivity% | 解釈 |
|---|---:|---:|---:|---:|---:|---|
| rules_full | 83.5 | 67.0 | 3.0 | 60.0 | 50.0 | ベースライン |
| rules_no_memory | 83.0 | 66.5 | 3.5 | 50.0 | 40.0 | 記憶を外すとペア感度が50→40%へ低下 |
| rules_no_persona | 83.0 | 65.0 | 3.0 | 20.0 | 10.0 | 人格を外すとペア感度が大きく低下（50→10%） |
| rules_no_memory_persona | 82.5 | 64.5 | 3.5 | 10.0 | 0.0 | ペアをほぼ区別できない |
| rules_no_fatigue_intensity | 83.0 | 64.0 | 3.0 | 50.0 | 40.0 | 疲労/強度も寄与 |
| rules_no_guard | 68.5 | 53.5 | 8.0 | 60.0 | 60.0 | 語用論ガードがfit/破綻に最も効く |
| rules_no_temporal | 83.5 | 66.5 | 3.0 | 60.0 | 50.0 | 全体fitは変わらないが連続場面・重複で崩れる（Temporalレポート参照） |

※ ペア数は10ペア（persona 5 + memory 5）。割合は10ペア中の比率。全体fitの差は小さいが、ペア感度では人格・記憶の寄与が明確。

### 4.2 学習モデル（C MLP）の特徴量ablation

`ablation_runtime.py`で実行時特徴を既定値へ潰して推論（`no_memory`: familiarity=0.5/history=0/note空、`no_persona`: expressiveness=1.0、`no_fatigue`: sleepiness=0.2/energy=0.6）。

| model | variant | fit% | ideal% | contra% | pair ideal% | pair sens% |
|---|---|---:|---:|---:|---:|---:|
| C_mlp_100kb weak_all | full | 96.0 | 83.0 | 0.5 | 50 | 40 |
| C_mlp_100kb weak_all | no_memory | 95.5 | 82.0 | 0.5 | 30 | 20 |
| C_mlp_100kb weak_all | no_persona | 96.5 | 82.5 | 0.5 | 40 | 30 |
| C_mlp_100kb weak_all | no_memory_persona | 96.0 | 81.5 | 0.5 | **20** | **10** |
| C_mlp_100kb weak_all | no_fatigue | 96.0 | 83.5 | 0.5 | 50 | 40 |
| C_mlp_100kb teacher_mix | full | 90.0 | 65.0 | 0.5 | 40 | 30 |
| C_mlp_100kb teacher_mix | no_memory_persona | 90.5 | 64.5 | 0.5 | 30 | 20 |
| C_mlp_1mb weak_all | full | 93.5 | 80.5 | 1.5 | **70** | **60** |
| C_mlp_1mb weak_all | no_memory | 92.5 | 79.0 | 1.0 | 40 | 30 |
| C_mlp_1mb weak_all | no_persona | 93.0 | 79.0 | 2.0 | 50 | 40 |
| C_mlp_1mb weak_all | no_memory_persona | 92.5 | 78.5 | 1.5 | 40 | 30 |

- **学習モデルも人格・記憶特徴を実際に使っている**。100KB weak_allは両方を潰すとpair感度が40%→10%、pair両方理想が50%→20%へ低下。1MBは60%→30%/70%→40%へ低下し、100KBよりpair感度が高い（pairでは1MBが優位）。
- 一方、全体fitへの寄与は0.0–0.5ポイント程度と小さく、**安全性・全体精度のためだけに人格/記憶を常時有効にする必然性は低い**。ただしpairの自然な差を出したい場合は有効。Runtimeでこれらの特徴が欠ける場合（AdaptiveProfile/NarrativeMemoryが既定OFF・未取得）でもfitは95.5%前後を維持するが、pair感度は半減する。
- `teacher_mix`はpair感度が30%と低く、教師コンセンサスが人格・記憶の差を十分に学習させていない。

### 4.3 教師モデルの人格・記憶ペアへの感度（gold 10ペア）

| model | pair both ideal% | pair sensitivity% | 備考 |
|---|---:|---:|---|
| Qwen2.5-7B-Instruct (gold) | 0.0 | 0.0 | goldペアを区別しない |
| Llama-3.1-Swallow-8B-Instruct-v0.3 (gold) | 10.0 | 0.0 | 両方理想は1ペアのみ、異なる選択0 |
| A_rules_existing | 60.0 | 50.0 | 人間設計の明示的persona/memory閾値 |
| C_mlp_100kb_weak_all | 50.0 | 40.0 | 数値特徴で一部反映 |
| C_mlp_1mb_weak_all | **70.0** | **60.0** | 本評価で最高のpair感度 |
| F_hybrid_100kb_weak_all | 60.0 | 50.0 | ルール変調併用で100KBでもpair改善 |

- 教師はPilotでQwen vs Swallowのemotion一致46%、continuity一致41%と揺れが大きく、goldペアではpersona/memoryによる意図的な差をほとんど出さない。**教師出力をペアラベルとして蒸留するとpair感度が低下する**（teacher_mix 100KBのpair sens 30%）。
- ルールAはpersona/memoryの明示的modulationを持つためpair感度50%を達成するが、教師gold評価のpair感度は0%。我々のgoldペアが設計した差を教師が共有している保証はなく、ここでも参照設計依存の留保が必要。

## 5. 結論と推奨

- E_lite/E_fullが元合成360場面で同点だったのは、広いacceptableラベル・ペア評価の欠如・共有ガード・弱いmodulationが原因であり、「記憶・人格が無意味」という証明ではない。GoldペアとV2追加評価、ablationでは明確に差が出る。
- 本研究の独立OODでは、**ルールAはpair sensitivity 50%、MLP 100KBは40%、MLP 1MBは60%、F 100KBは50%、教師は0%**。ルール・F・1MB MLPは人格/記憶を表現に反映できる。ただし全体fitでは100KB MLP/Fが最良で、**pairだけを理由に1MBへ増やすほどの差は小さい**（1MB: fit 93.5/破綻1.0 vs 100KB: 96.0/破綻0.5）。
- 推奨: (1) 人格・記憶は**数値の明示特徴（persona_expressiveness, familiarity, shared_history_valence, note有無）**として利用し、生テキスト記憶をPROMPTに追加しない（privacy/サイズ/再現性）。(2) 安全条件（ユーザー distress、低確信/競合、重複、勉強・読書の静寂等）では人格・記憶より安全ガードを優先し、記憶で強い陽性反応へ上げない。(3) E_lite/E_full再発防止のため、**ペア評価（both ideal / sensitivity）を必須指標**にし、平均fitだけで判断しない。(4) 教師のpair感度が低いため、pair教師ラベルは使わず、シナリオ仕様のpersona/memory対照またはルールmodulationを維持する。

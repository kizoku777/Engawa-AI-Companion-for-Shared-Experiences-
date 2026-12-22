# 発話内容と表情・しぐさの整合性レポート（SPEECH_GESTURE_CONSISTENCY_REPORT.md）

- 目的: 単純キーワード判定では壊れる日本語（皮肉、冗談、遠回し、否定、二重否定、引用、他者の感情、本音と建前、照れ隠し、強がり、複雑な共感、嬉し泣き、苦笑い、気まずさ、安堵、深刻な場面の軽い冗談、話題の急転換）に対して、**キャラクター自身**の感情・既存表情・既存しぐさ・発話modeが矛盾しないかを評価する。
- 出力制約: 既存18プリセット/18モーションのみ（[`PSD_RUNTIME_INTERFACE.md`](PSD_RUNTIME_INTERFACE.md)）。深い悲しみ専用・涙・追加の怒り叫び等は存在しないため、`distress`/`empathy`は既存の`normal2_close`/`normal2_open`等へ対応させる。
- データ: 手書きOOD 200（`test_ood`）を主評価とし、語用論的困難カテゴリ（`negation_quote`, `irony_indirect`, `emotional_conversation`, `shared_experience`, `persona_expressiveness`, `memory_familiarity`, `recognition_error_correction`）をサブセット分析。補助として生成コーパス`test_id`（弱ラベル）とAntigravity V2 320（参考値、独立評価には未使用）。
- 結果生データ: `results/temporal_nonverbal_consistency_analysis.json`（`speech_gesture_consistency`）、`results/category_breakdown_gold.json`、[`MODEL_COMPARISON.csv`](MODEL_COMPARISON.csv)、[`FAILURE_CASES.json`](FAILURE_CASES.json)。

## 1. 既存Antigravityベースライン（参考値、合成データ）

Antigravityの`EVALUATION_REPORT.md` / `METHOD_COMPARISON.csv`（360場面、合成・決定論的）:
- 方式A単純ラベル: 適合率48.12%、明確破綻率37.50%
- 方式B強度+FSM: 58.75% / 25.62%
- 方式C文脈+OCC: 70.00% / 22.50%
- 方式D整合性ガード: 適合率100% / 破綻0% / **重複反応率100%**
- 方式E_lite / E_full: 適合率100% / 破綻0% / 重複0%

追加の`EVALUATION_DATASET_INDEPENDENT_V2.jsonl`（320場面、oracle intent/moodラベルなし・合成テンプレート）では、`INDEPENDENT_EVAL_COMPARISON.csv`でE_lite 85.31%（破綻4.06%）、E_full 88.44%（破綻3.12%）等が報告されている。これらは**決定論的合成データに対する自動評価**であり、未知の自然言語・実機・人間評価ではない。本研究では新規の手書きOOD 200と新規テンプレート生成6,025場面、複数教師で独立に評価する。

## 2. 方式

A–Gの詳細は [`DISTILLATION_REPORT.md`](DISTILLATION_REPORT.md)。本研究のMethod AはAntigravityの**フル統合ルール**（OCC/Mood + 整合性ガード + Temporal + Memory/Personaの安全な修飾）を凍結移植したもの。単純OCCラベル方式はAntigravityの旧方式Aとして参考値のみ記載する。

## 3. 結果（手書き独立OOD 200）

### 3.1 全体（`test_ood`、n=200）

| method | preset fit% | ideal% | contra% | gesture fit% | emotion% | target misid% | diversity bits | 表出% |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| A_rules_existing | 83.5 | 67.0 | 3.0 | 67.0 | 62.0 | 50.0 | 3.444 | 64.5 |
| neutral_only | 9.5 | 0.5 | 0.0 | 0.5 | 9.5 | 100.0 | 0.000 | 0.0 |
| **C_mlp_100kb_weak_all** | **96.0** | **83.0** | 0.5 | **83.0** | 53.0 | **26.04** | 3.241 | 67.0 |
| C_mlp_100kb_teacher_mix | 90.0 | 65.0 | 0.5 | 65.0 | 61.5 | 47.92 | 3.009 | 50.5 |
| C_mlp_1mb_weak_all | 93.5 | 80.5 | 1.5 | 80.5 | 54.5 | 27.08 | 3.300 | 67.0 |
| C_mlp_5mb_weak_all | 94.0 | 81.5 | 1.5 | 81.5 | 54.5 | 28.12 | 3.286 | 66.5 |
| C_mlp_10mb_weak_all | 94.0 | 80.5 | 1.5 | 80.5 | 55.5 | 28.65 | 3.278 | 66.5 |
| **F_hybrid_100kb_weak_all** | **96.0** | 81.0 | **0.0** | 81.0 | 63.5 | 33.33 | 3.175 | 62.5 |
| B_gbdt_1mb_teacher_mix | 87.5 | 65.5 | 0.0 | 65.5 | 46.0 | 41.15 | 2.976 | 58.0 |
| D_gru_100kb_teacher_mix | 81.5 | 55.0 | 1.0 | 55.0 | 51.0 | 50.52 | 2.660 | 48.0 |
| E_bert_tiny_ja_teacher_mix | 86.0 | 59.5 | 0.5 | 59.5 | 45.5 | 53.65 | 2.357 | 61.0 |
| G_teacher_swallow-8b | 85.0 | 48.5 | 2.5 | 48.5 | 52.5 | 60.42 | 2.553 | 37.0 |
| G_teacher_qwen2.5-7b-instruct | 75.0 | 39.0 | 1.0 | 27.5 | 42.0 | 56.77 | 2.881 | 39.0 |

### 3.2 語用論的困難サブセット（7カテゴリ=70場面）

対象: `negation_quote`, `irony_indirect`, `emotional_conversation`, `shared_experience`, `persona_expressiveness`, `memory_familiarity`, `recognition_error_correction`。

| method | n | preset fit% | ideal% | contra% | target misid% | continuity% | missed% | diversity bits | 表出% |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A_rules_existing | 70 | 77.14 | 70.00 | 4.29 | 48.57 | 100.0 | 8.57 | 3.490 | 70.0 |
| neutral_only | 70 | 0.0 | 0.0 | 0.0 | 100.0 | 94.29 | 100.0 | 0.000 | 0.0 |
| **C_mlp_100kb_weak_all** | 70 | **95.71** | **87.14** | 1.43 | **22.86** | 91.43 | **5.71** | 2.728 | 62.86 |
| **F_hybrid_100kb_weak_all** | 70 | **95.71** | 87.14 | **0.0** | 35.71 | 92.86 | 8.57 | 2.626 | 57.14 |
| G_teacher_swallow-8b | 70 | 84.29 | 42.86 | 2.86 | 51.43 | 71.43 | 40.0 | 2.135 | 24.29 |
| G_teacher_qwen2.5-7b-instruct | 70 | 71.43 | 30.0 | 1.43 | 44.29 | 42.86 | 32.86 | 2.770 | 38.57 |

- カテゴリ別: `negation_quote` 10場面でA 60.0% fit/20.0% contra、C・F 100.0%/0.0%。`irony_indirect` でA 80.0% fit、C・F 90.0% fit（F contra 0）。`emotional_conversation` はA 90.0%/10.0% contra、C 90.0%/10.0% contra（GOLD-127の1件）、F 100.0%/0.0%。`persona_expressiveness` はA 100%、C/F 90.0%（target misid 50–60%）。`memory_familiarity` はA 60.0%、C/F 100.0%。
- **重要な解釈**: C/Fの高スコアは著者参照ラベルの設計と、弱テンプレート由来の特徴（語彙キュー）が共有されている面を強く反映する。教師のgoldでのhard subset fit（Swallow 84.29%、Qwen 71.43%）は別解釈であり得るが、我々の理想preset・target・missed基準では低い。したがって「C/Fが日本語一般を理解した」とは主張せず、未知の自然発話・人間評価での再検証を必須とする。

### 3.3 カテゴリ別矛盾・失敗例

- `FAILURE_CASES.json` より: Aは`negation_quote`4件・`recognition_error_correction`4件・`memory_familiarity`4件など計33件失敗（6矛盾）。Cは計8件失敗（1矛盾、`emotional_conversation`の`smile_small`禁止抵触）、Fは計8件失敗（0矛盾、静かな驚き・余韻での`smile_small`選択が目立つ）。
- Fの失敗は「安全側へ寄せすぎて期待された小さな驚き・好奇心を落とす」パターン。Cは「ユーモアの大げさな嘘」「伏線の驚き」で笑い・興奮へ寄せすぎるパターン。
- Swallowは`irony_indirect` fit 50.0%、`anime_coview` missed 60.0%、`shared_experience` missed 60.0%、`persona_expressiveness` missed 60.0%、`duplicate` 100%エラー。Qwenは`irony_indirect` fit 60%、`negation_quote` fit 60%、missed 30%超。教師の詳細失敗は`results/teacher_failures_*_gold.json`。

## 4. 失敗分析の観点

- **否定・二重否定**: 「嬉しくない」「嬉しくないわけじゃない」のスコープ。既存ルールは対比節の結論側を見るが、長文・引用内否定・婉曲表現で誤る可能性。
- **皮肉・冗談**: 褒め言葉＋失敗の共起。真面目な抗議（`humorSerious=true`）と区別できるか。既存ルールは`humorMode=irony`や誇張語＋失敗語で`tsukkomi_dry`へ寄せるが、文脈依存の皮肉は取りこぼす。
- **引用・第三者**: 引用符や「〜と言っていた」を自他の感情と混同しないか。第三人称の怒り・喜びを自分の感情として表出しないか。
- **本音と建前**: ユーザーの遠回しな疲れ・悲しみを、表層のmoodやOCCがpositiveでも見抜けるか。安全側は`normal2_close`/`normal2_open`。
- **複雑な共感・嬉し泣き**: `shy_happy`/`smile_small`/`normal2_close`のどれが自然か。参照ラベルの`acceptable_presets`は複数許容している。
- **記憶・人格**: 同じ発言でも関係性・人格で強度/親密さが変わるか（persona/memory pairs）。安全条件（困窮・静寂）では人格/記憶で安全な共感を上書きしない。
- **対象誤認**: 怒りの対象がユーザー自身か第三者か出来事か。`target`ヘッドの精度と誤認例を確認。
- **中立一辺倒の失敗**: neutral-onlyは破綻率0%でも適合率・表出率・見逃し率が壊滅することを明示する（[`INDEPENDENT_EVALUATION.md`](INDEPENDENT_EVALUATION.md)）。

## 5. 改善・採用方針

- 既存ルールAは破綻率3.0%・continuity 97.0%・pair sensitivity 50%・diversity 3.444と安定・多様だが、否定/引用/皮肉/勉強・読書の話題で弱い（fit 83.5%、ideal 67.0%、target misid 50.0%、missed 12.04%）。
- Method C（weak_all 100KB MLP）はfit 96.0%、ideal 83.0%、target misid 26.04%、missed 4.71%と大きく改善するが、破綻0.5%、unnecessary 5.26%、pair sensitivity 40%が残る。Method F（既存ルール安全層＋C 100KB）は破綻0.0%、unnecessary 0.0%、abstain recall 100%、pair sensitivity 50%で**安全面の改善が最も大きい**。ただし弱テンプレート分割ではFのルール上書きが悪化を招くため、統合時はfallback条件（afterglow/silent/study_reading_quiet）を実機ログでA/B検証する。
- 教師コンセンサス蒸留（teacher_mix）はfit/ideal/破綻/見逃しでweak_allを下回り、教師は重複反応・pair・silentで弱い。**教師出力を正解として蒸留しない**。
- 実運用では「プライバシー・同意・削除・拒否・予算」「duplicateEvidence・低確信/contested・ユーザー distress・認識訂正」の決定論的ガードを常に優先し、その上でF/Cの100KBモデルを使う。既存18プリセット/18モーション外の代替表現は作らない。

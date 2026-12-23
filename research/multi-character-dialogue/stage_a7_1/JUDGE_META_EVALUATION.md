# JUDGE_META_EVALUATION — ルール評価器/Judgeのメタ監査（Stage A7.1）

- 背景: A7/A7.1の能動的評価は決定論的ルール評価器（`stage_a7/scripts/evaluate_a7.py`）のみ。**有効な独立LLM Judgeや人間ラベルは存在しない**（A4の旧Qwen Judgeは退化/無効または混在で流用不可、有料API 0/$0、Antigravity独立評価未実施、人間評価0名）。したがって本監査は**自己整合性・摂動感度・重み感度・スライス安定性**を測るもので、**人間品質との相関や妥当性を証明しない**。
- 対象: 実DeepSeek生成 A–R 最新行 **1520 件**（重複無視 41）。ルール評価器の出力を再計算し、摂動・重み変更・ブートストラップCIを適用。

## 1. 決定論性・順序不変性
- 同一入力の再評価一致率: **100.0%**（n=1520）
- 評価順序反転での一致率: **100.0%**
- 内訳成分（natural/banter/tempo/screen/persona/rel_mem）合計と `rule_score_100` の一致率: **100.0%**
- → 決定論的・順序不変であること自体は確認。ただし後述の通り「何を測っているか」は代理指標。

## 2. 既知欠陥の摂動テスト（strict行）
| 種類 | tested | detected | 検出率 | 前平均 | 後平均 | 平均Δ |
|---|---|---|---|---|---|---|
| duplicate_lines | 1052 | 1052 | 100.0% | 93.11 | 57.39 | -35.72 |
| incomplete_sentence | 1052 | 1052 | 100.0% | 93.11 | 77.76 | -15.36 |
| meta_leak | 1052 | 1052 | 100.0% | 93.11 | 49.4 | -43.71 |
| too_long | 1052 | 1049 | 99.7% | 93.11 | 70.52 | -22.59 |
| filler_only | 1052 | 1052 | 100.0% | 93.11 | 47.5 | -45.62 |
| user_echo | 546 | 546 | 100.0% | — | — | 7.83 |
| screen_swap | 1052 | 1049 | 99.7% | 93.11 | 71.75 | 21.37 |

- 注: filler_only は「全行が定型句（あ/うん等）」への置換で、検出条件に字面条件を含むため検出率は高め。スコア低下の大きさは平均Δを参照。
- user_echo はユーザー発言行の復唱（user_present行のみ対象）。screen_swap は別シーンの画面・キーワードに差替えた場合の grounding/スコア低下。
- too_long は55文字化（パーサ上限60以内だがルールの自然長≤50を超過）。検出率99.7%。

## 3. パーサ境界（strict行に対する境界検査）
| 検査 | tested | rejected | 拒否率 |
|---|---|---|---|
| single_B_speaker_rejected | 528 | 528 | 100.0% |
| five_lines_rejected | 532 | 532 | 100.0% |
| extra_key_rejected | 1052 | 1052 | 100.0% |
| code_fence_rejected | 1052 | 1052 | 100.0% |

## 4. Parse支配と評価器の構造的バイアス
- strict行の平均スコア **93.11** vs 非strict行 **1.01**（差 92.1, n_strict=1052, n_nonstrict=468）
- 非strict行はほぼ0点（平均1.01）で、**全行スコアはstrict parse率に強く支配される**。一方 strict限定スコアは90点台でほぼ飽和しており、strict内の品質差をほとんど識別しない。したがって方式順位は主に「JSON形式を守れたか」を測っており、 strict-onlyと全行の両方、CI、人間評価を併記せずに品質優位と主張しない。
- 長さ・発言数との関連: {'pearson_score_vs_line_count_strict': 0.22, 'pearson_score_vs_mean_chars_strict': -0.0883, 'mean_score_by_line_count': {'1': 80, '2': 92.17, '3': 92.35, '4': 94.32}, 'note': 'Associations are evaluator behavior, not human quality effects.'}
- ルール評価器は「文末句点・4〜50文字・定型句回避・画面キーワード/2-gram・話者数」等を直接採点しており、LLM Judgeの自己選好・順序・冗長性バイアスとは別種の**ルール設計バイアス**を持つ。

## 5. ルーブリック重み感度（criteria transfer の簡易検査）
- 基準重み: {'natural': 20, 'banter': 25, 'tempo': 20, 'screen': 15, 'persona': 10, 'rel_mem': 10}
- 基準スコア: {'A': 64.38, 'B': 67.25, 'C': 60.94, 'D': 70.25, 'E': 67.91, 'F': 64.1, 'G': 69.16, 'H': 60.52, 'I': 69.27, 'J': 59.03, 'K': 62.73, 'L': 61.83, 'M': 65.0, 'N': 65.15, 'O': 67.28, 'P': 62.73, 'Q': 60.4, 'R': 63.32}
- 基準順位: D, I, G, E, O, B, N, M, A, F, R, K, P, L, C, H, Q, J
| 重み変更/除去 | Spearman(vs base) | top3 | top3重複 |
|---|---|---|---|
| natural_x0.7 | 0.9979 | D,I,G | 3 |
| natural_x1.3 | 0.9959 | D,I,G | 3 |
| natural_ablation | 0.9959 | D,G,I | 3 |
| banter_x0.7 | 0.9979 | D,I,G | 3 |
| banter_x1.3 | 0.9979 | D,G,I | 3 |
| banter_ablation | 0.9711 | I,D,G | 3 |
| tempo_x0.7 | 1.0 | D,I,G | 3 |
| tempo_x1.3 | 0.9979 | D,I,G | 3 |
| tempo_ablation | 0.9773 | D,G,I | 3 |
| screen_x0.7 | 0.9979 | D,I,G | 3 |
| screen_x1.3 | 0.9938 | D,G,I | 3 |
| screen_ablation | 0.9912 | I,D,G | 3 |
| persona_x0.7 | 1.0 | D,I,G | 3 |
| persona_x1.3 | 0.9974 | D,I,G | 3 |
| persona_ablation | 0.9959 | D,G,I | 3 |
| rel_mem_x0.7 | 0.9959 | D,G,I | 3 |
| rel_mem_x1.3 | 1.0 | D,I,G | 3 |
| rel_mem_ablation | 0.9897 | D,G,I | 3 |

- 重みを±30%変える/1項目を除去した場合の順位安定性を確認。top3が変わる条件では、**方式順位の主張を重み設計に依存させない**（複数指標とCIで報告）。

## 6. スライス安定性（single/duo、ユーザー有無）
| slice | methods | top3 | Spearman(vs all) |
|---|---|---|---|
| single | 18 | I,K,N | 0.612 |
| duo | 18 | D,M,L | 0.3148 |
| user_present | 18 | G,I,K | 0.5542 |
| no_user | 18 | D,O,Q | 0.4863 |

## 7. 方式別の不確実性（ブートストラップ95%CI、seed固定）
| method | n | strict率 [95%CI] | rule score [95%CI] |
|---|---|---|---|
| A | 100 | 0.690 [0.600, 0.780] | 64.38 [55.90, 72.44] |
| D | 100 | 0.740 [0.650, 0.820] | 70.25 [62.34, 78.47] |
| G | 100 | 0.750 [0.660, 0.840] | 69.16 [60.67, 76.28] |
| H | 100 | 0.660 [0.570, 0.750] | 60.52 [51.17, 68.74] |
| Q | 100 | 0.630 [0.530, 0.720] | 60.40 [52.01, 68.93] |
| R | 100 | 0.690 [0.600, 0.780] | 63.32 [54.62, 71.16] |

- CIが重なる方式間の差を「優位」と書かない。詳細は `results/prompt_metrics.json` の paired bootstrap を参照。

## 8. 独立Judge/人間評価の状況
- Stage A7: No valid LLM judge was run in Stage A7; evaluations are deterministic rule heuristics only.
- A4以前: Prior Qwen2.5 judge / Qwen2.5-3B judge results were reported degenerate/invalid or mixed in A4; not reused as ground truth.
- 直接/有料Judge: NOT RUN (paid API 0 calls/$0; separate approval required)
- Antigravity独立Judge: UNVALIDATED (not performed)
- 人間ground truth: UNVALIDATED (no human blind evaluation performed)
- 参考概念: RULERS（ルーブリック固定・証拠検証・キャリブレーション）、PoLL（異種モデルパネル）、G-Eval（CoT/フォーム/確率重み）。いずれも**概念参照のみ**で外部コード・有料APIは未使用（`OSS_TECHNOLOGY_AUDIT.md`）。

## 9. 推奨
1. Keep strict-parse validity separate from quality ranking; non-strict rows score near zero while strict-only scores saturate (see parse_dominance), so all-row ranking mostly measures parse validity.
2. Do not treat rule-score differences < bootstrap CI overlap as meaningful.
3. Add human blind evaluation (HUMAN_REVIEW/) and independent judge before any product-quality or fun claim.
4. If an LLM judge is later used, pre-register rubric hash, measure order/verbosity/self-preference bias, and report agreement with human labels (RULERS/PoLL/G-Eval concepts).

- 成果物: `stage_a7_1/results/judge_meta_eval.json`, `stage_a7_1/scripts/eval_judge_meta.py`, `stage_a7_1/HUMAN_REVIEW/`


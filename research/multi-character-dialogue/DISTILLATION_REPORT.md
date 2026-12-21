# DISTILLATION_REPORT — 4中核モデル Stage A pilot

更新: 2026-12-22 JST / 評価: 凍結group split（train 1337 / dev 509 / test 554）  
教師: 自作の決定論的authored oracle（外部LLM・重み・有料APIではない。学生は同一trainで学習、devでseed選択、testで最終評価）。  
注意: 本結果は**合成Pilot・authored教師**での比較であり、実会話・人間GT・実API性能の証明ではない。

## 1. 実行環境・成果物
- 実行: NVIDIA L4 22.03GB / 32.0秒 / 消費0.17CU（`GPU_EXPERIMENT_LOG.md`）、予備30CU以上・停止確認済み。
- コード: `src/mcd/core.py`, `scripts/train_eval.py`, `scripts/export_models.py`。
- 重み: `models/*.pt`（13モデル、各15〜25KB）、`models/*.onnx`（13モデル、12〜22KB）。
- 指標: `results/model_metrics.json`, `results/model_metrics.csv`, `results/onnx_quant_adoption_report.json`。

## 2. タスク1: 会話ターン制御・タイミング（5クラス + response_type + timing）
入力: 42次元（イベント重要度/新規性/意味変化/割込み/未知/静穏/繰り返し/人格特性/関係性）。

| 手法 | test acc | test macro-F1 |
| --- | ---: | ---: |
| 既存ルール近似 (`baseline_turn_rule`) | 0.6588 | 0.6544 |
| LogisticRegression | 0.7744 | — |
| HistGradientBoosting | 0.9079 | — |
| **MLP（3 seeds, dev選択）** | **0.9170** | **0.9283** |

- MLP seeds test acc: 0.9332 / 0.9170 / 0.9386（dev acc 0.9273 / 0.9391 / 0.9253）。
- vs 既存ルール: **+25.81pp**、McNemar exact p=1.79e-29（rule-only正解162、MLP-only正解19）。
- 補助: response_type acc 0.9621、start_delay MAE 232.99ms、gap MAE 136.91ms、gap 100–500ms範囲率 1.000（シミュレーション教師値に対する回帰）。
- 判断: **採用候補（合成Pilot上）**。ただし学習ラベルはauthored oracleのため、実API・人間発話での再検証必須。

## 3. タスク2: 掛け合い品質ランカー（4候補から最良を選択）
入力: 9特徴（関連性・具体性・新鮮さ・長さバランス・鸚鵡返し/反復・ユーモア・人格適合・記憶接地・安全）＋バッチ平均関連性。bad候補（反復高・新鮮度低・記憶低）を含む。

| 手法 | top1 acc | NDCG@4 | bad候補選択率 | mean regret |
| --- | ---: | ---: | ---: | ---: |
| 既存ルール近似 | 0.6588 | 0.9524 | 0.000 | — |
| Ridge | **0.9621** | 0.9995 | 0.000 | 0.0026 |
| GBDT | 0.9386 | 0.9984 | 0.000 | 0.0063 |
| MLP | 0.8556 | 0.9918 | 0.000 | 0.0350 |

- MLPも既存ルール比+19.7ppだが、合成特徴ではRidgeが最良。**線形/GBDT系の軽量学生が優位**（Pilot内）。品質ゲートの最終実装は合成PilotではRidge係数を最有力候補とし、MLP/ONNXも保持。
- 鸚鵡返し・bad候補選択率は全学生0.0（教師が明示的に低スコア化しているため。実際の反復抑制は実会話で要検証）。

## 4. タスク3: 先読み再計画ポリシー（4クラス + prep_next_api）
入力: 14次元（意味変化量、割込み、同意撤回/削除、矛盾、訂正、反復、重要度、新規性、静穏、未知、保留候補数、残予算、前回APIからのターン、覚醒度）。

| 手法 | test acc | test macro-F1 |
| --- | ---: | ---: |
| 既存ルール近似 | 0.6137 | 0.4730 |
| LogisticRegression | 0.8412 | — |
| HistGradientBoosting | **0.9946** | — |
| **MLP（dev選択）** | **0.9404** | **0.9449** |

- MLP seeds test acc: 0.9278 / 0.9404 / 0.9368（dev acc 0.9018 / 0.9371 / 0.9234）。
- vs 既存ルール: **+32.67pp**、McNemar p=7.57e-44（rule-only正解192、MLP-only正解11）。
- prep_next_api 二値MLP: acc 0.9224 / macro-F1 0.9092。
- 判断: **採用候補**。GBDTがさらに高いが、端末軽量配布のためMLP/ONNXを第一候補として保持し、GBDTをオフライン上限比較として記録。

## 5. タスク4: 関係性・人格適応
### 5.1 記憶想起（上位2件選択）
| 手法 | recall/F1 | 削除済みメモリ漏出 |
| --- | ---: | ---: |
| 既存ルール近似（salienceのみ） | 0.7726 | 0 |
| Ridge | 0.9874 | 0 |
| GBDT | 0.9919 | 0 |
| MLP | 0.8908 | 0 |

MLPは+11.8ppでルール改良。PilotではRidge/GBDTが優位。削除済みメモリの入力混入・想起は0。

### 5.2 キャラ別 emotion / stance（AとBで別モデル）
| 対象 | 既存ルール | GBDT | Logistic | MLP |
| --- | ---: | ---: | ---: | ---: |
| A emotion acc | 0.0000 | 0.9097 | 0.7383 | 0.8574 |
| A stance acc | 0.1282 | 0.9097 | 0.8917 | 0.8917 |
| B emotion acc | 0.1516 | 0.9224 | 0.7870 | 0.8827 |
| B stance acc | 0.0469 | 0.9495 | 0.8556 | 0.9134 |

- 人格差別化: gold A/B反応差分率 0.8917、予測差分率 0.9224、差分一致率 0.9188（同じ場面でA/Bが異なる反応を返せている）。
- 関係性delta回帰: 6出力（3辺×trust/closeness）。zero baseline MAE 0.01679、Ridge MAE **0.00058**（sign acc 0.9907）、MLP MAE 0.00764（sign acc 0.8933）。

## 6. ONNX・量子化（CPUローカル検証）
- 13モデルをlegacy TorchScript exporterでONNX化（opset17）、`onnx.checker` 合格、ONNX ReferenceEvaluator vs PyTorch 最大絶対差 **1.53e-5**（全13モデル）。サイズ12〜22KB。
- 動的INT8量子化: turn_control FP32 23,821B→11,065B（2.15x）、acc 0.9170→**0.9188**。lookahead_replanning 16,013B→8,953B（1.79x）、acc 0.9404→**0.9368**（-0.36pp）。
- onnxruntime/onnxscriptはPython3.15向けwheelが無くインストール不可のため、ONNX実行検証はReferenceEvaluatorで実施。Android実機推論は未計測。

## 7. 採否まとめ（Pilot上の候補・製品採用ではない）
| タスク | 既存ルール | 最良学生 | 判断 |
| --- | ---: | ---: | --- |
| Turn control | 0.6588 | MLP 0.9170 (+25.8pp, p<1e-28) | adopt_candidate |
| Quality ranker | 0.6588 | Ridge 0.9621 (+30.3pp) / MLP 0.8556 | adopt_candidate（軽量線形優先、実会話で再検証） |
| Lookahead replanning | 0.6137 | GBDT 0.9946 / MLP 0.9404 (+32.7pp, p<1e-43) | adopt_candidate（MLP/ONNX第一候補） |
| Memory recall | 0.7726 | GBDT 0.9919 / Ridge 0.9874 / MLP 0.8908 (+11.8pp) | adopt_candidate（軽量ランカー、削除漏出0） |
| Emotion/Stance | 0〜0.15 | MLP 0.86〜0.91 / GBDT 0.91〜0.95 | adopt_candidate（人格別モデル、実会話で再検証） |
| Relationship delta | zero MAE 0.0168 | Ridge 0.00058 / MLP 0.00764 | adopt_candidate（Ridgeが優位） |

**重要な留保**: 教師は自作authored oracleであり、LLM教師蒸留ではない。合成データ・テンプレート特徴に強く依存するため、この数値を実会話品質の達成証拠として扱わない。実API・人間評価・実機検証なしに製品採用しない。

# DISTILLATION_REPORT — Stage A6 Phase 7

GPU学習で効果が確認できた候補のみを軽量モデル（MLP/軽量Transformer/ONNX）へ蒸留する方針。
実DeepSeek APIを置き換えず、掛け合い品質・タイミング・画面整合・話題転換・ユーモア反応の補助判定に使う。

- humor: {"logistic": {"accuracy": 0.8858, "f1": 0.4065, "precision": 0.3125, "recall": 0.5814, "roc_auc": 0.7779}, "mlp": {"accuracy": 0.9327, "f1": 0.0, "precision": 0.0, "recall": 0.0, "roc_auc": 0.6789, "best_epoch": 0, "best_val_loss": 0.296}, "tiny_transformer": {"accuracy": 0.928, "f1": 0.1154, "roc_auc": 0.6769, "params": 156161, "vocab": 1329, "seconds": 55.8}}
- topic: {"logistic": {"accuracy": 0.8779, "f1": 0.1333, "precision": 0.0952, "recall": 0.2222, "roc_auc": 0.7265}, "mlp": {"accuracy": 0.9577, "f1": 0.0, "precision": 0.0, "recall": 0.0, "roc_auc": 0.6797, "best_epoch": 0, "best_val_loss": 0.1751}}
- grounding: {"logistic": {"accuracy": 0.5, "f1": 0.575, "precision": 0.5, "recall": 0.6765, "roc_auc": 0.5087}, "mlp": {"accuracy": 0.5, "f1": 0.0, "precision": 0.0, "recall": 0.0, "roc_auc": 0.5208, "best_epoch": 0, "best_val_loss": 0.6957}}
- banter: {"logistic": {"pair_accuracy": 0.6088, "roc_auc": 0.6054}, "mlp": {"pair_accuracy": 0.6007, "roc_auc": 0.5885, "best_epoch": 2, "best_val_loss": 0.6775}, "rule_overlap_pair_acc": 0.4615}
- timing: {}

## ONNXヘッドのCPU遅延（ONNX Runtime）
| model | input_dim | p50_ms | p95_ms | size_kb |
|---|---|---|---|---|
| a6_banter_ranker_mlp.onnx | 3506 | 0.06 | 0.137 | 11.0 |
| a6_grounding_mlp.onnx | 4004 | 0.056 | 0.078 | 11.0 |
| a6_humor_mlp.onnx | 4000 | 0.044 | 0.058 | 11.0 |
| a6_timing_gap_mlp.onnx | 10 | 0.032 | 0.035 | 11.0 |
| a6_timing_len_mlp.onnx | 10 | 0.032 | 0.034 | 11.0 |
| a6_timing_silence_mlp.onnx | 10 | 0.024 | 0.033 | 11.0 |
| a6_topic_mlp.onnx | 4003 | 0.04 | 0.048 | 11.0 |

## 正直な結論（負の結果を含む）
- banter pair ranker: logistic / MLP とも pair accuracy 約0.60〜0.61（ランダム0.5、rule overlap 0.46）で弱い正の信号。ただし MLP は logistic を上回らなかった。
- humor/topic: ラベル陽性率が 4.6〜6.5% と低く、MLP は多数派予測に潰れた。logistic は AUC 0.73〜0.78 だが F1 0.13〜0.41。tiny Transformer (humor) も AUC 0.68・F1 0.12。
- grounding: test AUC 0.51〜0.52 でほぼランダム（HUD OCRの疎さが原因）。
- timing: 間隔・文字数の回帰 R² はほぼ0以下、3秒以上沈黙分類も F1 0.06〜0.11（陽性4.7%）で、中央値/多数派ベースラインを実用的に改善しなかった。
- したがって「軽量モデルを製品へ採用」は現時点で推奨しない。banterランカー等は今後の大規模・人間ラベルデータでの再検証候補。
- ONNXヘッドは CPU で p50 0.02〜0.06ms と軽量だが、TF-IDFベクトル化・特徴量生成のコストは別途。外部 .data を含むモデル合計は約11MB。

## 制約
- TF-IDF→MLP/軽量Transformerヘッドは文字特徴ベース。埋め込みモデルは追加せず端末常駐重み0MB方針を守る。
- 教師信号は弱ラベル/不一致ペアであり、LLM教師による大規模蒸留は未実施（judgeは生成比較用で、軽量モデルの蒸留教師には未使用）。
- 追加モデル遅延はONNX CPU数十ms以下だが、DeepSeek APIとの合算2-3秒は本成果だけでは主張しない。
# HUMOR_LEARNING_REPORT — Stage A6 (Banter / Humor / Reaction)

## ユーモア・反応分類（弱ラベル）
- train/test: 3509 / 639
- baseline: {"positive_rate_train": 0.0647, "majority_baseline_acc": 0.9327}
- logistic: {"accuracy": 0.8858, "f1": 0.4065, "precision": 0.3125, "recall": 0.5814, "roc_auc": 0.7779}
- mlp: {"accuracy": 0.9327, "f1": 0.0, "precision": 0.0, "recall": 0.0, "roc_auc": 0.6789, "best_epoch": 0, "best_val_loss": 0.296}
- tiny_transformer: {"accuracy": 0.928, "f1": 0.1154, "roc_auc": 0.6769, "params": 156161, "vocab": 1329, "seconds": 55.8}

## 掛け合い品質ランカー（実発話 vs 不一致発話）
- train/test: 3284 / 611
- baseline: {"random_pair_acc": 0.5, "rule_overlap_pair_acc": 0.4615}
- logistic: {"pair_accuracy": 0.6088, "roc_auc": 0.6054}
- mlp: {"pair_accuracy": 0.6007, "roc_auc": 0.5885, "best_epoch": 2, "best_val_loss": 0.6775}


## 解釈上の注意
- ラベルは人間の「面白い」評価ではなく、語彙・句読点・役割の弱ラベル／実発話 vs 不一致文の識別。
- 未知ゲームの test split で評価し、train とゲームを分離している。
- 元動画の台詞検索・再生は行わず、軽量モデルは発話候補の品質判定補助に限定する方針。
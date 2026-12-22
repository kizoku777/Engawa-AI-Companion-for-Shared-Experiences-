# TIMING_LEARNING_REPORT — Stage A6 (Timing / Silence)

## 発話間隔・長さ・沈黙予測（未知ゲーム test）
- train/test: 3509 / 639
### 次の発話までの間隔（秒）
| model | MAE | RMSE | R2 |
|---|---|---|---|
| median_baseline | 0.45 | 1.19 | -0.1659 |
| ridge | 0.7 | 1.12 | -0.033 |
| hist_gbdt | 0.73 | 1.12 | -0.0383 |
| mlp | 0.59 | 1.11 | -0.0125 |

### 次の発話の文字数
| model | MAE | RMSE | R2 |
|---|---|---|---|
| median_baseline | 4.27 | 5.22 | -0.0421 |
| ridge | 4.27 | 5.19 | -0.0319 |
| hist_gbdt | 4.26 | 5.2 | -0.037 |
| mlp | 4.23 | 5.15 | -0.0164 |

### 長い沈黙（3秒以上）の分類
| model | accuracy | F1 | AUC |
|---|---|---|---|
| logistic | 0.7058 | 0.1132 | 0.5572 |
| mlp | 0.9546 | 0.0645 | 0.5655 |

### 字幕表示と発話VADの関係（参考）
- 字幕表示平均/中央値: {'mean': 1991.7, 'median': 2000.0} ms
- video_stats の speech_delay_mean_ms は字幕表示開始と VAD 発話開始の差（BGM混在・energy VADのため参考値）。

## 実用上の提案
- 発話タイミングは MLP/ONNX を補助判定に使用し、既存の安全・割込み・予算ゲートは変更しない。
- 3秒以上の沈黙は説明/画面変化待ちとして扱い、必要以上の発話を避ける特徴として利用可能。
# LOOKAHEAD_REPORT — Stage A7
- 既存 `LookaheadQueue` / `SemanticDeltaReplanner` / `A3StreamingDialogueParser` と `T3ExpressionBridge`（IC-001）を保持。
- 加速リプレイ（102.67仮想時間）での先読みあり/なしAPI回数・未使用トークン比較は `LONG_SESSION_REPORT.md` と `results/LONG_SESSION_SUMMARY.csv`。
- 先読みは有効時は呼び出しを減らすが、破棄時に未使用トークンが発生。端末判断モデル（R5/R6/R12）併用が必須。直接API/実機の実時間検証はUNVERIFIED。

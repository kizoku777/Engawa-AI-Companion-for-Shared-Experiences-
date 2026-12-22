# 研究進捗ログ（PROGRESS.md）

- **開始**: 2026-12-22
- **ブランチ**: `research/psd-emotional-expression-integration`（ベース `0c02739` / 隔離worktree）
- **ステータス**: Phase A〜H 全工程完了（自動評価・JVMテスト・デバッグAPKビルド通過／人間評価・実機評価は未実施）

| Phase | 内容 | 状態 | 主な成果物 |
|---|---|---|---|
| A | 既存感情・認知・身体表現・PSDシステム徹底監査 | **完了** | `EXISTING_EMOTION_SYSTEM_AUDIT.md`, `EMOTION_OUTPUT_INVENTORY.md` |
| B | 感情→PSD意味ロール接続設計 | **完了** | `PSD_EXPRESSION_MAPPING.json`, `EMOTION_EXPRESSION_ARCHITECTURE.md` |
| C | 会話内容としぐさの整合性ガード設計（12破綻パターン） | **完了** | `SPEECH_GESTURE_CONSISTENCY_REPORT.md` |
| D | 時間的整合性・8段階2段階オンセット設計 | **完了** | `TEMPORAL_EXPRESSION_REPORT.md` |
| E | 6方式（A/B/C/D/E_lite/E）比較実装 | **完了** | `scripts/evaluate_methods.py`, `METHOD_COMPARISON.csv` |
| F | 360場面固定評価セット（dev 200 / eval 160）と実験 | **完了（自動評価のみ）** | `EVALUATION_DATASET.jsonl`, `FAILURE_CASES.json`, `EVALUATION_REPORT.md` |
| G | ローカルPSD/ZIP読込式 比較HTMLデモ | **完了（画像埋込ゼロ）** | `demo/psd_emotion_comparison.html`, `demo/demo_scenarios.json` |
| H | Android統合アダプター試作・テスト・ビルド | **完了（既定OFF）** | `SpeechGestureConsistencyGuard.java`, `TemporalExpressionController.java`, `PsdEmotionExpressionAdapter.java`, `PsdEmotionExpressionAdapterTest.java`, `ANDROID_INTEGRATION_HANDOFF.md` |

# 研究進捗ログ（PROGRESS.md）

- **最終更新**: 2026-12-22
- **ブランチ**: `research/psd-emotional-expression-integration`（ベース `0c02739` / `main` 未マージ）
- **ステータス**: 続行タスク（実信号接続・V2独立320場面・7種アブレーション・10分×3本デモ・開発者UI・非永続診断ログ・回帰テスト・Android 15エミュレーター検証）完了

| Phase / 項目 | 状態 | 主な成果物 |
|---|---|---|
| Phase A（既存監査・語彙棚卸し） | **完了** | `EXISTING_EMOTION_SYSTEM_AUDIT.md`, `EMOTION_OUTPUT_INVENTORY.md` |
| Phase B–D（設計・整合性・時間制御） | **完了** | `PSD_EXPRESSION_MAPPING.json`, `EMOTION_EXPRESSION_ARCHITECTURE.md`, `SPEECH_GESTURE_CONSISTENCY_REPORT.md`, `TEMPORAL_EXPRESSION_REPORT.md` |
| Phase E–F V1（360場面・6方式） | **完了（自動評価）** | `EVALUATION_DATASET.jsonl`, `METHOD_COMPARISON.csv`, `FAILURE_CASES.json`, `EVALUATION_REPORT.md` |
| 続行1: 実信号接続＆非永続診断ログ | **完了（既定OFF）** | `MuseOverlay.java`, `MainActivity.java`, `PsdEmotionDiagnostics.java`, `TruthMaintenanceLayer.java`, `Mood.java` |
| 続行2: V2独立320場面（オラクルなし） | **完了（自動評価）** | `EVALUATION_DATASET_INDEPENDENT_V2.jsonl`, `INDEPENDENT_EVAL_COMPARISON.csv`, `FAILURE_CASES_V2.json` |
| 続行3: 7種アブレーション分析 | **完了（自動評価）** | `ABLATION_COMPARISON.csv`, `ABLATION_AND_INDEPENDENT_EVAL_REPORT.md` |
| 続行4: 10分×3本長時間比較HTML | **完了（合成ログ明記・画像埋込ゼロ）** | `demo/long_scenarios_10min.json`, `demo/psd_emotion_comparison.html` |
| 続行5: 単体・統合・既存5回帰テスト | **完了・全PASS** | `PsdTachieTest`, `PsdEmotionExpressionAdapterTest`, `EmbodiedBodySafetyTest`, `EmbodiedBodyScenarioTest`, `MoodMathTest`, `Phase16EmbodiedRouterTest`, `Phase16HumorIntegrationTest` |
| 続行6: Android 15 エミュレーター検証 | **完了・スモークPASS** | `EMULATOR_VERIFICATION_REPORT.md` |
| 人間評価 / 物理実機評価 | **未実施** | 明記済み |

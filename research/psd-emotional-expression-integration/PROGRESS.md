# 研究進捗ログ（PROGRESS.md）

- **最終更新**: 2026-12-22
- **ブランチ**: `research/psd-emotional-expression-integration`（ベース `0c02739` / `main` 未マージ）
- **ステータス**: **研究完了・凍結（T3 Code の GPU 研究結果待ち）**

| 工程 | 状態 | 主な成果物 |
|---|---|---|
| Phase A–D（監査・設計・整合性・時間制御） | **完了** | `EXISTING_EMOTION_SYSTEM_AUDIT.md`, `EMOTION_OUTPUT_INVENTORY.md`, `PSD_EXPRESSION_MAPPING.json`, `EMOTION_EXPRESSION_ARCHITECTURE.md`, `SPEECH_GESTURE_CONSISTENCY_REPORT.md`, `TEMPORAL_EXPRESSION_REPORT.md` |
| Phase E–F V1（360場面・6方式） | **完了（自動評価）** | `EVALUATION_DATASET.jsonl`, `METHOD_COMPARISON.csv`, `FAILURE_CASES.json`, `EVALUATION_REPORT.md` |
| V2 独立評価（320場面・オラクルなし）＆ 7種アブレーション | **完了（自動評価）** | `EVALUATION_DATASET_INDEPENDENT_V2.jsonl`, `INDEPENDENT_EVAL_COMPARISON.csv`, `ABLATION_COMPARISON.csv`, `FAILURE_CASES_V2.json`, `ABLATION_AND_INDEPENDENT_EVAL_REPORT.md` |
| 10分×3本長時間比較HTML（合成ログ明記・画像埋込ゼロ） | **完了** | `demo/long_scenarios_10min.json`, `demo/psd_emotion_comparison.html` |
| 実信号接続・開発者ON/OFF・非永続診断ログ | **完了（既定OFF）** | `MuseOverlay.java`, `MainActivity.java`, `PsdEmotionDiagnostics.java`, `TruthMaintenanceLayer.java`, `Mood.java` |
| T3 Code 統合インターフェース＆引継ぎ資料 | **完了** | `T3ExpressionBridge.java`, `T3_INTEGRATION_HANDOFF.md` |
| 最終エミュレーター検証（実ZIP 18表情・同期・切替・**実時間31分連続耐久**） | **完了・全PASS** | `PsdEmotionEmulatorVerificationTest.java`, `EMULATOR_VERIFICATION_REPORT.md` |
| 物理実機評価 / 人間主観評価 | **未実施** | T3 Code GPU結果統合後に実施予定 |

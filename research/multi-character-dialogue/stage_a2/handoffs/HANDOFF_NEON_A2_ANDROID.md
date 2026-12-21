# HANDOFF_NEON_A2_ANDROID — Android 統合・実機計測

- `handoff_required = true`（Neon 未実施）
- 本体: `stage_a2/handoffs/HANDOFF_NEON_A2.md`

## 引継ぎ対象
1. A2 追加: `dev.engawa.dialogue.DialogueQualityStudent`（21表面特徴ロジスティック、`quality_dense_logistic.json` から自動生成）と `MultiCharacterDialogueController.enableDebugQualityStudent()` / `offerLookaheadGroupIfQuality()`。**既定OFF（qualityStudent=null）で既存経路不変**。
2. Java と Python の特徴量実装差（正規化・Unicode・文字列長・bigram集合・regex content token）の数値一致検証（同一入力で確率差を比較）。現状は代表例の単体テストのみ。
3. debug限定・既定OFF・`AutonomyHost` 単一所有・記憶/同意/削除/予算の非重複の維持確認。
4. 全JVM回帰テスト結果（`stage_a2/ANDROID_INTEGRATION_REPORT.md`）の再現と、生成された tracked SCORECARD 類を元に戻したことの確認。
5. **実機 Motorola edge 40 での推論時間・メモリ・電力・発熱は未計測**。ONNX (a2_quality_dense_mlp.onnx, a2_turn_control_mlp.onnx, a2_memory_ranker_mlp.onnx, a2_replan_mlp.onnx) は研究用で APK 未搭載。ローカルCPUマイクロベンチを実機性能として扱わない。
6. 大規模教師モデル・埋め込みモデルは APK に含めない。TTS (Irodori 等) は追加しない。

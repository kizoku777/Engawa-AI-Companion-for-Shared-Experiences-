# HANDOFF_NEON_A2_ARCHITECTURE — アーキテクチャ・ストリーミング

- `handoff_required = true`（Neon 未実施）
- 本体: `stage_a2/handoffs/HANDOFF_NEON_A2.md`

## 引継ぎ対象
1. `commentary_engine.py` の virtual（加速シミュレーション） vs realtime（壁時計）の分離、遅延モデル化の妥当性。
2. 先読み＋蒸留replan（方式D/E）の実装が「未表示分のみ破棄・再生成」「未来画面を参照しない」制約を満たすか。現状の virtual 実装はオフライン一括生成＋後処理（E は lightweight logistic replan_student で WAIT 抑制/キャッシュ判定）。真のストリーミング逐次アーキテクチャ監査は未実施。
3. HUD OCR は自作レンダリング画面の同フォントテンプレートマッチ（正答率1.00だが人工画面限定）。実画面・既存 Engawa ML Kit OCR 経路との差、Qwen3-VL 等の要否。
4. LiveCC/VideoLLM-online の Streaming EOS/先読み設計の実装移植可否（ライセンス・gated 重み確認が前提）。
5. `replan_student.json` と既存 Java `SemanticDeltaReplanner` の決定論的安全ガードの優先関係（安全ガードは常に上書き）。

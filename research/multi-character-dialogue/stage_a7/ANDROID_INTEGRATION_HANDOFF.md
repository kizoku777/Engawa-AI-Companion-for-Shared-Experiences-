# ANDROID_INTEGRATION_HANDOFF — Stage A7

- 目的: 実DeepSeek会話を既存Android会話エンジンへ安全に接続するための**研究候補**と契約。製品コード・PSD画像・モーション曲線・既定ONフラグ・main統合は変更しない。
- Android統合候補（research配下、純Java、依存ライブラリなし）:
  - `android/src/dev/muse/research/dialogue/A7DialogueParser.java`: A7厳格JSONパーサ。fail-closed、コードフェンス/修復なし、最大4発言、`single`はAのみ、キー一致、空/60文字超拒否。`prompts_a7.parse_output`と同等仕様。
  - `android/src/dev/muse/research/dialogue/A7DisplayScheduler.java`: 確定発言の表示間隔 `clamp(150,600,120+12*chars)` ms、先読み破棄 `semanticDelta>0.5 or userInterrupt`、表示済み発言は遡って表情変更しない前提。
  - `android/src/dev/muse/research/dialogue/A7CandidateRuntimeTest.java`: host JVM一致・レイテンシ検証。
- 検証結果（host JVM OpenJDK 17、**Android実機ではない**）:
  - パーサ一致: **920/920**（一致率 100.0%）、strict一致 644/644。対象は実DeepSeek生成の全評価行（`data/android_parser_vectors.tsv`）。
  - host JVM パーサ時間: P50 0.0065 ms / P95 0.0183 ms（バッチ計測、Android実機値ではない）。
  - scheduler境界・計画・キャンセルテスト: gap_bounds=True, plan=True, cancel=True。
- 既存資産との接続契約（IC-001 / 既存クラスは未変更）:
  - `MultiSpeakerStreamParser` / `A3StreamingDialogueParser` 互換の話者ID（A/B）とテキスト。
  - `LookaheadQueue` / `SemanticDeltaReplanner`: 未確定先読みの破棄・再生成。破棄時に表示・表情を変更しない。
  - `T3ExpressionBridge`（IC-001）: **確定表示された発言のみ**をきっかけに表情・しぐさを同期。話者別感情状態を独立管理。PSD Method F/C（別ブランチのSHADOW候補）を非言語判断に再利用可能だが未採用・未接続。
  - `SpontaneousSpeechGate` / `HybridSpontaneousSpeechPolicy`: 端末側の発話必要性ゲート。GPU学習R12 API Invocation Policy/R4 Speech Timingの判断と接続予定（未実装）。
- Antigravity側の次作業:
  1. 本候補をリサーチモジュールとしてAndroidビルドへ取り込み、ユニットテスト（host JVM→instrumented）を実行。
  2. `T3ExpressionBridge`とのスモーク: 確定発言のみ表情同期、先読み破棄で不変、割込み処理≤100ms、通常発言間隔150–600msを実機計測。
  3. 実機（Motorola edge 40等）でレイテンシ・メモリ・発熱・電池・60fps回帰・PSD18表情回帰を確認。
  4. 直接DeepSeek API接続は別途実費承認後。デモでは証拠区分（固定台本/DeepSeek事前生成リプレイ/T3経由/直接API/エミュレータ/実機）を明示。
- 制約: mainマージ・公開リリース・APK公開・既定ON・Irodori TTSは禁止。A6データは権利確認まで保留。

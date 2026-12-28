# main 統合・リアルタイム性 完成度レポート（2026-12-25）

基点: `origin/main` (`90617224`) / 作業ブランチ: `integration/all-realtime-main-20261225`

## 統合内容

| 分野 | 主な追加・変更 | 既定状態 |
|---|---|---|
| マルチキャラ対話 | `dev.engawa.dialogue` 13ファイル（A3ContinuousDialogueSession / MultiCharacterDialogueController / LookaheadQueue / SemanticDeltaReplanner / SpeechOutputAdapter / 他）、`AutonomyHost.multiCharacterPrototype()` / `multiCharacterA3Session()`、`MultiCharacterFlags`、JVMテスト3本 | debug 限定・`multiCharacterDialoguePrototype` 既定OFF（release は fail-closed） |
| A7.2 純Java候補 | `A72FormatParser` / `A72IncrementalParser` / `A72UserArbiter` / `A7DisplayScheduler` / `A7DialogueParser` / `MiniJson` を `dev.engawa.dialogue` へ移植、`A72RuntimeParityTest` | ライブラリのみ・既存経路非接続 |
| リアルタイム逐次読み上げ | `StreamingReplyCoordinator`（文分割・48文字ソフト分割・逐次 `SpeechOutput`・世代/割り込み失効）、`RealtimeSpeechFlags`、`ChatPanel` の streaming partial へ配線、停止/新規送信/エラーで即時破棄、「読む」は逐次再生を停止してから単発再生、`StreamingReplyCoordinatorTest` | debug 限定・`realtimeStreamingTts` 既定OFF（release は fail-closed） |
| PSD 感情・しぐさ統合 | `PsdEmotionExpressionAdapter` / `PsdEmotionDiagnostics` / `SpeechGestureConsistencyGuard` / `T3ExpressionBridge` / `TemporalExpressionController`、`OverlayMascotBridge.renderFrame` の PSD 表情上書き、`MuseOverlay.resolvePsdExpression()`、`Mood.valence()`、`TruthMaintenanceLayer.hasContestedClaim()` / `averageConfidence()`、診断ログUI（非永続・メモリのみ）、`assets/psd_presets/itako_layer_mapping.json`、テスト | `psdEmotionIntegration` 既定OFF・OFF時は従来のPSD切替/WebpMascotへフォールバック |
| 外部アニメパイプライン (Arm C) | `ExternalAnimationPipeline`、`assets/engawa/external_anchor_corrections.json`、`CharacterAnimationFlags.externalPipeline()`、`OverlayMascotBridge` の attach、`WebpMascot` の補正/クロスフェード/Choreographer/先読み/キャッシュ統計、比較テスト | debug 限定・`characterAnimationExternalPipeline` 既定OFF（release は fail-closed） |
| デモ動画評価ハーネス | `DemoVideoStageActivity` / `DemoScenarioCatalog` / `DemoPsdActorView` / `DemoMiniGameView` / `a4_e1_gpu_replay_sample.json`、debug `AndroidManifest.xml`、`DemoVideoHarnessTest`、`PsdEmotionEmulatorVerificationTest` | debug ビルド限定の独立Activity（通常導線からは起動しない） |
| PR #36 製品コード | `PrivacySanitizer`、`SocialWebExperienceBridge`、`SocialWebScreenEngine`、`Stage15TemporalContext`、関連テスト・`synthetic_vectors.json` を main へ 3-way 適用（競合なし） | PR #36 の研究ログ・品質ログ・docs は取り込み対象外 |

## 取り込まなかったもの

- 研究データ・モデル重み・大量評価ログ・研究ブランチの docs/quality ログは main にコピーしていない。
- `PsdEmotionExpressionAdapterTest` の研究用 V2 データセット検証は、データセットが無いクリーン checkout では `Assume` でスキップ。`ExternalAnimationPipelineComparisonTest` は研究用 drift CSV が無い場合のみ該当アサーションをスキップし、ベンチマークJSONは `app/build/reports/...` へ出力する。
- 旧構成の PR #3 は現行 main の NarrativeMemory 系と重複するため統合対象外（close 提案）。

## 検証結果（ローカル・JDK17 / Android SDK platform-35）

- `:app:testDebugUnitTest --tests ...` 対象10スイート 73テスト: 成功
- `:app:testDebugUnitTest` 全件: 成功
- `:app:lintDebug :app:assembleDebug`: 成功
- `:app:compileDebugAndroidTestJavaWithJavac`: 成功（instrumented test の実機実行は未実施）
- CI は JDK21 構成のため、push 後の GitHub Actions 結果を正とする。
- CI `android-tests` の `Phase19SocialWebDeviceTest` 失敗への対応: PR #36 の Stage 15 grounding により、出典・カテゴリが不明な画面（`uncertain`）は正本メモリへ保存しない契約になった。既存 device test の fixture は出典のない汎用リーダー画面だったため、ON/SHADOW の fixture に観測可能な出典URLを追加して新契約に整合させた（製品コードの挙動は変更せず、JVMテスト `groundedReaderScreenWithSourceIsNotUncertainAndKeepsMemorySummary` を追加）。

## 未検証・残課題

- 実機での逐次TTS体感（初回発話遅延・割り込みack・エコー/二重再生）、PSD実素材での表情遷移、Arm Cの実機PSS/電池/発熱は未検証。
- 有料 DeepSeek API 呼び出しは 0 回（$0）。追加購入・新規有料サービスなし。月500円予算ガード（保守為替165円/USD）は既存のまま。
- マルチキャラ対話・A7.2・リアルタイムTTS・PSD感情統合・外部アニメはすべて実験フラグ既定OFF。実機・人間評価・独立監査を経るまで既定ONにしない。
- CROWN 側の正本台帳・製品コード・G2 監査状態には一切触れていない。

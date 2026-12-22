# ANDROID_INTEGRATION_REPORT — Stage A3（debug限定・既定OFF）

- 日付: 2026-12-22 JST
- ブランチ: `research/multi-character-dialogue`
- Stage A2 の `ANDROID_INTEGRATION_REPORT.md` は保存。本ファイルは A3 追加分。
- 実機 Motorola edge 40 は利用できず、**実機の推論時間・メモリ・電力・発熱は未計測**。エミュレータ/実機用の検証手順は本書 §5 に記載。ONNX 変換成功や JVM テスト成功を実機成功として扱わない。

## 1. A3 で追加した debug-limited 継続会話経路（純Java）
既存構造（`AutonomyHost` 単一所有、`DialogueMemoryStore` 単一共有記憶、`ThreeEdgeRelationship`、`LookaheadQueue`、`SpeechOutputAdapter`、`SemanticDeltaReplanner`）を維持し、以下を追加:

1. `A3DialogueEvent.java`
   - `speaker, text, kind, emotion, stance, replyTo, modelTimingMs, memoryIds, validityCondition, generationId, worldRevision` と、各フィールドの**モデル出力有無フラグ**（`emotionPresent/stancePresent/timingPresent/replyToPresent/validityPresent`）を保持。
   - A2の `emotion="neutral"/timing_ms=250/reply_to=None` parserデフォルト補完を廃止。欠損は null/flag=false として別集計可能。
2. `A3StreamingDialogueParser.java`
   - **UTF-8バイト分割対応**（不完全マルチバイトを pendingBytes に保持し、strict decoder で不正バイトを fail-closed）。
   - `{"events":[...]}` JSON のイベントオブジェクトをバランス走査で増分パースし、**完全なイベントのみ即時 emit**。NDJSON も対応。
   - 不完全/壊れた JSON・不正UTF-8は `DialogueProtocolException` で fail-closed。`cancel()` で未表示バッファを破棄。制御用文字列・プレースホルダ・A2例文は表示しない。
3. `A3ContinuousDialogueSession.java`
   - 状態: persona A/B、共有 `DialogueMemoryStore`、3関係 `ThreeEdgeRelationship`、履歴（USER含む）、未表示イベントキュー、現在話題、未解決質問/冗談、最新ユーザー発言、画面観測、world_revision/generation_id、統計。
   - `buildPrompt(n)` は A/B人格、3関係、現在画面・最近の変化、共有記憶（`retrieveTopK` の文字bigram検索で日本語未分かち書き対応）、直近の会話履歴、未解決質問/冗談、最新ユーザー発言、直前表示、未表示先読み、重複禁止リスト、非交互/B開始許容、未来画面捏造禁止、reply_to/emotion/timing/validity/memory_idsスキーマ（**具体的な例文台詞なし**）を含む。
   - `applyGenerated(events)` は空/プレースホルダ/制御文/例文/履歴・キュー内と同一または高類似の重複を拒否。
   - `displayNext(nowMs)` は**表示済み履歴を変更しない**。モデル `modelTimingMs` と表示スケジューラ計算 `scheduledGapMs` を分離。沈黙は `silenceUntilMs`。`replyToUser` で最新ユーザー発言を解決済みに。
   - `onScreenEvent(...)` は共有記憶へ観測を追加（新規DBなし）、関係性を有界更新（±0.03）、**未表示イベントのみ** validity/旧画面参照で破棄・保持。表示済みは不変。
   - `onUserMessage` / `onUserInterrupt` は未表示のみ破棄（表示済み不変）、`deleteMemory` / `withdrawConsent` は既存 `DialogueMemoryStore` へ委譲し未表示も破棄（新規メモリDBなし）。
4. `DialogueMemoryStore.retrieveTopK(query, limit)` を追加（既存 `retrieve` は後方互換維持）。単一ストア内で日本語文字bigram類似＋inside_joke/shared_event優先のtop-k検索。
5. `MultiCharacterDialogueController.a3Session(personaA, personaB)` で、**同一コントローラの memory/relationship/lookahead/output を共有**する A3 セッションをopt-in生成（`a3SessionOrNull` は未生成時null＝既定OFF）。
6. `AutonomyHost.multiCharacterA3Session(store, output, personaA, personaB)` は既存 `MultiCharacterFlags.enabled(store)`（debugビルド＋prefs明示ON）時のみ生成し、既定/リリース/nullを維持。既存 `multiCharacterPrototype` は不変。

## 2. 既存保護・非重複の維持
- `AutonomyHost` 単一所有の gate/factory 経由のみ。
- 記憶ストアは `DialogueMemoryStore` 1つのみ（独立記憶DB・キャラ別APIループなし）。共有観測は `shared_event`、キャラ別意見/感情は `opinion/emotion` として別管理可能。
- `LookaheadQueue` / `SemanticDeltaReplanner` / `SpeechOutputAdapter` は既存構造を維持（A3 sessionは独自のリッチイベントキューを持つが、既存 `lookahead` 参照も保持。将来は `LookaheadQueue.Candidate` にextra metadataを載せて一本化する余地を Neon 引継ぎに記載）。
- 予算管理・同意/削除・既定LEGACY経路は変更なし。大規模教師/埋め込みモデルは APK 非同梱。Irodori TTS 追加なし。

## 3. 追加テスト（実測）
- 新規 `dev.engawa.dialogue.A3ContinuousDialogueTest` **5 tests**:
  - UTF-8バイト毎分割＋増分イベントemit＋欠損フィールドがデフォルト補完されないこと
  - 壊れたJSON/不完全JSON/不正UTF-8の fail-closed、cancel の動作
  - 例文なしプロンプト＋記憶/履歴/ユーザー/未表示/重複禁止の包含、重複拒否
  - 画面変化で未表示のみ破棄・表示済み不変、memory削除の検索/プロンプト波及
  - controller session が単一memory/relationshipを共有しopt-inであること
- 既存 `MultiCharacterDialogueTest` 8 tests、`MultiCharacterPrototypeWiringTest` 2 tests も成功。
- **全JVM回帰**: `ANDROID_HOME=<sdk> .\gradlew.bat :app:testDebugUnitTest --offline --no-daemon`
  - **BUILD SUCCESSFUL / 156 suites / 867 tests / failures 0 / errors 0 / skipped 0**（A2時点862から+5）。最終Javaプロンプト編集後の再実行でも同一結果（2026-12-22 10:17 JST、2m28s）。
  - 実行により生成された tracked `SCORECARD.csv` / `quality/phase*` は元に戻し、意図しない差分なし。

## 4. Python-Java 一致・モデル比較
- A3継続会話エンジンのPython (`a3_engine.py`) とJava (`A3ContinuousDialogueSession` / `A3StreamingDialogueParser`) は、状態・プロンプト仕様・イベント検証・ストリーミングfail-closed・表示スケジューラ分離・未表示のみ破棄を同等に実装。
- A2品質学生 `DialogueQualityStudent.java` は21特徴ロジスティック係数を移植済み。**網羅的Python-Java一致テスト（多数サンプルでの確率差比較）は未実施**（代表例のみ）。A3では新規ONNXを追加せず、端末は純Javaの制御・品質学生、研究用Largeモデルはサーバー/GPU側という分担。ONNX変換やサイズ削減率を端末速度改善と解釈しない。
- 性能・メモリ・電力の実機比較は未実施。

## 5. エミュレータ・実機検証手順（未実行・Neon/オーナー用）
1. Debugビルドで `MultiCharacterFlags.set(store, true)` を明示設定し、`AutonomyHost.multiCharacterA3Session(store, speechOutput, personaA, personaB)` からセッション取得（通常経路では未呼び出し・既定OFF）。
2. 共有記憶/関係性/削除: 共有イベント追加→A3 sessionで参照→`session.deleteMemory(id)`→再検索・プロンプト・未表示キューから消えること、tombstone再出現0を確認。
3. ストリーミング: 実DeepSeek APIまたはローカル検証用サーバーから `{"events":[...]}` を任意バイト境界（日本語UTF-8途中）で chunk 分割し、表示済み台詞に制御文字・未完成文が混ざらないこと、キャンセル/画面変化で未表示のみ破棄されることを確認。
4. 実機/エミュレータ: Motorola edge 40 で debug APK を `adb install`、画面表示の吹き出しタイミング、初回完全発言確定時間とネットワーク遅延を分離計測、`dumpsys meminfo`、`dumpsys batterystats`、Perfetto/energy でメモリ・電力・発熱を取得（電源接続/wi-fi固定/輝度固定/複数回）。
5. 3者会話と30分以上連続運転を実機で実施。実機ログと `SpeechOutputAdapter` イベントを保存。
6. ノーマル経路（フラグOFF）で回帰テスト・発話/予算/記憶/同意/削除に差分がないことを確認。
- これらは**未実行**であり、実機成功の主張はしない。

## 6. 未完了・Neon引継ぎ
- Motorola edge 40実機計測、エミュレータ検証、実API接続アダプタ（NDJSON/JSON増分パースの実サーバー接続）、予算protector連携の実通信検証。
- Python-Java網羅的一致テスト、A2品質学生の端末キャリブレーション、ONNX vs 純Javaの端末速度/メモリ比較、電力計測。
- `LookaheadQueue` とA3リッチイベントの一本化、UI吹き出し表示の実機検証。

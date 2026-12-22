# INTEGRATION_CANDIDATES — Engawa 研究成果の統合候補台帳

- 更新: 2026-12-22 JST
- ブランチ: `research/multi-character-dialogue`
- 方針: 統合候補の登録のみ。**mainへのマージは別途承認まで行わない**。進行中のGPU研究・既存研究は継続する。

## Candidate 001: 立ち絵・感情表現統合（T3ExpressionBridge）
- **状態**: `INTEGRATION_CANDIDATE`（研究完了・登録済み、未マージ）
- **Branch**: `research/psd-emotional-expression-integration`
- **Commit**: `ac9f888`
- **参照**: `research/psd-emotional-expression-integration/T3_INTEGRATION_HANDOFF.md`
- **主な資産**:
  - `engawa/app/src/main/java/dev/muse/plus/T3ExpressionBridge.java`
  - `PsdTachieDrawable` / `WebpMascot` / PSD素材は無改変、画像同梱なし
  - `T3ExpressionBridge.evaluate(SignalPacket)` → `ExpressionOutput`（`presetKey`, `motionHint`, `bubbleEmotion`, `phase`, `abstained`, `lagMs`, `holdMs`, `contributors`, `reason`）
  - 検証済み: 単体・統合・既存回帰全PASS、V2独立20場面 fit 98.44% / contra 0.00% / nuance 98.13% / pair_authenticity 100%、Android 15エミュレータでPSD↔WebpMascot往復・削除フォールバック・1万フレーム連続耐久7,035判定/矛盾0/クラッシュ0。物理Android実機長時間発熱・バッテリー・人間主観評価は未実施。
- **1人・2人共通会話エンジン（G14〜G17）との接続契約（想定）**:
  1. **キャラクターごとに独立した感情状態**: `A3/A5` の話者A/Bごとに独立した `T3ExpressionBridge` インスタンス（または話者別状態）を持ち、相手の感情を上書きしない。ユーザーは別エンティティとして扱う。
  2. **確定表示された発言に同期**: `display_next`/確定表示コールバック（実際に吹き出し表示された発言）でのみ `evaluate()` を呼び、`presetKey`/`motionHint`/`bubbleEmotion` を `PsdTachieDrawable`・`SpeechBubbleStyle` へ反映する。生成直後・未表示キュー登録時には呼ばない。
  3. **破棄された先読み発言では表情を変更しない**: ユーザー割込み・画面変化・epoch不一致で未表示を破棄した場合、その発言に対応する `SignalPacket` は生成・適用しない（既存A4 prefetch controllerの `stale_discarded` と同じ境界）。
  4. **相手の発言に対する無言の反応**: 表示発言者とは別キャラの無言リアクション（相槌なしの表情/しぐさ変化）を許可するため、`SignalPacket` の `activity`/`occ*`/`aiUtterance`（空または観測のみ）と `bodyEvidenceGate` を使い、独立して表情更新できるインターフェースを設ける。無言反応は確定表示済みの相手発言のみをトリガにする。
  5. **過剰な切り替え防止**: `holdMs`/`lagMs`、`abstained`、`duplicateEvidence`、`topicChanged` を尊重し、短時間の連続切替をクールダウン。`abstained=true` の場合は前の表情を維持。
  6. **追加API通信なし**: `T3ExpressionBridge` は端末内Javaルールのみで動作（追加API呼び出しゼロ）。会話エンジン側のLLM生成プロンプトに感情制御用の追加APIリクエストを増やさない。表情推定は端末内ルール/軽量モデルに限定。
- **プライバシー/安全**: `PsdEmotionDiagnostics` はメモリ内リングバッファ最大40件、停止/終了時消去、ユーザー発言・機密情報は保持・永続化しない。`reset()`/`clear()` をセッション停止・記録削除・話題大転換時に呼ぶ。
- **未検証・リスク**: 実機（非エミュレータ）の長時間発熱/バッテリー/主観評価、A5単一/2人/3者での実際のBridge統合テスト、T3ExpressionBridgeのAPI/状態契約のJava単体テスト追加、A3/A4の会話表示イベントとの結線は今回未実施。統合時にAndroid回帰テスト（既存867 tests）と新規テストを実行する。
- **次アクション**: A5共通会話エンジンの表示イベントインターフェースに `SpeakerExpressionSink` を追加し、`T3ExpressionBridge` を話者別に接続する。統合候補ブランチを作成する場合はmainではなく研究ブランチで行い、mainマージは別途承認を待つ。

## 登録状況
- Candidate 001: 登録済み（commit `ac9f888` 参照のみ、コード変更・マージなし）
- 既存のStage A3/A4成果・進行中のGPU研究は変更しない。

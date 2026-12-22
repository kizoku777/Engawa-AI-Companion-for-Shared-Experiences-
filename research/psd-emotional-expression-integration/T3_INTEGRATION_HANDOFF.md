# T3 Code 向け統合インターフェース・引継ぎ資料

- 対象ブランチ: `research/psd-emotional-expression-integration`（`main` 未マージ）
- ステータス: **研究完了・凍結（T3 Code の GPU 対話/感情研究結果待ち）**
- 既存アニメーション（`PsdTachieDrawable` / `WebpMascot`）および PSD 素材: **無改変・画像同梱ゼロ**

## 1. 統合エントリポイント：`T3ExpressionBridge`

場所: `engawa/app/src/main/java/dev/muse/plus/T3ExpressionBridge.java`

T3 Code（GPU会話・感情推論側）が `MuseOverlay` や `PsdTachieDrawable` の内部実装に一切依存せず、**1回のメソッド呼び出しで表情・しぐさ・吹き出し感情を同期取得**できる不変DTOファサードです。

```java
T3ExpressionBridge bridge = new T3ExpressionBridge();
T3ExpressionBridge.ExpressionOutput out = bridge.evaluate(packet);
// out.presetKey()     -> 既存18種PSDプリセットキー (例: "big_smile", "jito_tsukkomi", "normal2_open")
// out.motionHint()    -> 既存Heliumモーション名 (例: "hop_happy", "tilt_side", "idle_slow")
// out.bubbleEmotion() -> 同期済み SpeechBubbleStyle.Emotion (吹き出し色・タグ・間)
// out.phase()         -> two_phase_verified | topic_reset_verified | dedup_suppressed | two_phase_abstain
// out.abstained()     -> 根拠不足・矛盾・重複抑止で棄権したか
// out.lagMs()         -> 推奨オンセット遅延 (0..180ms)
// out.holdMs()        -> 推奨保持時間 (0..2100ms)
// out.contributors()  -> 寄与システム一覧 (OCC, Mood, Continuity, Memory, Persona, Truth, Humor, Guard, Temporal)
// out.reason()        -> 選択理由トレース文字列
```

### 入力 `SignalPacket` フィールド一覧
| フィールド | 型 | 説明・範囲 |
|---|---|---|
| `nowMs` | `long` | 単調増加ミリ秒時計 |
| `activity` | `String` | `"雑談"`, `"ゲーム"`, `"アニメ"`, `"勉強"`, `"読書"` 等 |
| `userUtterance` | `String` | 直前のユーザー発話（**診断ログには絶対保存されない**） |
| `aiUtterance` | `String` | 確定したAI発話本文（否定・引用・第三者・皮肉・対比節の検査対象） |
| `occDominant` / `occIntensity` | `String` / `double` | OCC主感情と強度（`0..1`） |
| `occSecondary` / `occSecondaryIntensity` | `String` / `double` | 競合する副感情と強度（`0..1`） |
| `moodValence` / `moodArousal` / `moodEnergy` / `moodSleepiness` | `double` | 長期機嫌（`valence -1..1`, 他 `0..1`） |
| `continuityAfterglow` | `double` | `EmotionContinuity` 余韻強度（`0..1`） |
| `userDistress` | `boolean` | ユーザー困窮・悲嘆状態（最優先で共感保護） |
| `humorMode` / `humorSerious` | `String` / `boolean` | `"none"` / `"joke"` / `"irony"` / `"tsukkomi"` と真剣フラグ |
| `confidence` / `contested` | `double` / `boolean` | `TruthMaintenanceLayer` 確信度と矛盾フラグ（`<0.45` または `true` で棄権） |
| `topicChanged` | `boolean` | `true` で前話題の反復・余韻をリセット |
| `sharedHistoryValence` / `familiarity` | `double` | 共同記憶の好悪（`-1..1`）・親密度（`0..1`） |
| `personaExpressiveness` | `double` | 人格表現幅（`0.65` 控えめ / `1.0` 標準 / `1.35` 活発） |
| `embodiedActiveClip` | `String` | `EmbodiedBody` の現在クリップ（中立時の補助） |
| `evidenceId` / `duplicateEvidence` | `String` / `boolean` | `BodyEvidenceGate`（30s TTL / 64件）重複抑止キー |

## 2. 契約・保証事項（Invariants）

1. **スレッドセーフ＆Fail-Closed**: `evaluate()` / `reset()` は `synchronized`。`null`・`NaN`・範囲外値は安全にクランプ／中立フォールバック（`normal_close` / `idle` / `NORMAL`）。
2. **追加API呼び出しゼロ**: 全判定は端末内Javaルールのみ（ホストJVM `78.96 µs`/回、Android 15 実機エミュレーターで31分連続 7,035判定安定動作）。
3. **プライバシー**: `PsdEmotionDiagnostics` はメモリ内リングバッファ（最大40件・停止/終了時に自動消去）。AI発話要約（48文字以内）のみ保持し、**ユーザー発言・機密情報は一切保持・永続化しない**。
4. **著作権分離**: キャラクター素材はユーザーがローカル選択する `.zip` / `.psd` のみ（`PsdLayerPack` が端末内プライベート領域にWebPキャッシュ）。GitHub・APKには0バイト。
5. **既定OFF・完全互換**: `usePsdTachie` / `psdEmotionIntegration` ともに既定 `false`。OFF時は従来の `WebpMascot` が無改変で動作。

## 3. T3 Code 統合手順（GPU研究完了後）

1. GPU側で得た感情・意図・発話テキストを `T3ExpressionBridge.SignalPacket` に詰めて `evaluate()` を呼ぶ。
2. 返ってきた `presetKey()` を `PsdTachieDrawable.update(...)` へ、`bubbleEmotion()` を `SpeechBubbleStyle.visualFor(...)` へ渡す。
3. セッション停止・記憶削除・話題大転換時は `bridge.reset()` および `PsdEmotionDiagnostics.clear()` を呼ぶ。
4. 検証後、開発者向け設定トグル（`MainActivity.developerSettings()`）で人間評価・物理実機評価を実施してから `main` 統合を判断する。

## 4. 検証済みステータスサマリ

- 単体・統合・既存回帰テスト（7クラス）: **全PASS**
- V2 独立320場面（オラクルなし・Java/Python一致）: `fit=98.44%` / `contra=0.00%` / `nuance=98.13%` / `pair_authenticity=100.00%`
- Android 15 エミュレーター（`EngawaP17` / API 35）:
  - 実ファイル `東北イタコ立ち素材.zip`（23.0 MB）インポート **`5,258 ms`** / 18表情描画 **PASS**
  - 感情・発話・吹き出し・しぐさ同期 **PASS**
  - PSD⇄`WebpMascot` 20往復切替＋削除フォールバック **PASS**
  - **実時間31分間連続耐久試験**: `7,035` 判定 / `7,035` フレーム / `58` 切替 / 矛盾 **`0`** / クラッシュ **`0`** / 定常Javaヒープ **`2.3–4.3 MB`**（リークなし）
- **未実施（次担当で実施）**: 物理Android実機での長時間発熱/バッテリー評価、人間による主観評価

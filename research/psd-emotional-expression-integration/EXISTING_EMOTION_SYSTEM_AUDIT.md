# Engawa 既存感情・認知・身体表現システム監査報告（Phase A）

- 調査基準コミット: `0c02739`（`main` / `v0.6.0-preview`）
- 作業ブランチ: `research/psd-emotional-expression-integration`（隔離worktree）
- 調査方針: 設計文書や名称だけで判断せず、実ソースコード・入出力型・呼び出し経路・設定フラグ・テストを直接確認。

## 1. 実装ステータス分類一覧

| モジュール | 区分 | 有効化フラグ（既定値） | 主な入力 | 主な出力 | PSD立ち絵との接続状況 |
|---|---|---|---|---|---|
| `Appraisal.java` | **正式稼働** | 常時（`NarrativeMemory` 経路） | `StoryGraph`, scene text, `people[]`, `outcomes`, impressions, resolvedQuestion | `Feeling(event, label, intensity 0..1, target, targetName, reason)`, `valence()`, `arousal()` | **未接続**（`Mood`経由の粗い文字列化で原因・対象が消失） |
| `OccAppraisal.java` | **実験・オプトイン** | `cognitiveCompanion` + `cognitiveAppraisal`（既定 `false`） | `desirability`, `expected`, `certainty`, `agency`, `personEvaluation`, `sharedHistory`, `norm`, payoff/hit/miss/correction | 17種OCC感情マップ（0..1.25）、`dominant`, `intensity`, `valence`, `arousal`, `confidence`, `expectationGap`, `surprise`, `feeling()` | **未接続**（`SpeechBubbleStyle.fromOcc` は存在するがPSDに未到達） |
| `Mood.java` | **正式稼働** | 常時 | イベント文字列、任意 `(valence, arousal, intensity)` | 10次元値（0..1）、`MiruEmotionDynamics.State`、`EmotionContinuity.Snapshot`、`expression()`（単一文字列）、`label()` | **部分的接続**（`expression()` 文字列のみ。強度・持続・二次感情は消失） |
| `MiruEmotionDynamics.java` | **正式稼働** | 常時（`Mood` 内部） | `(valence, arousal, updatedAt)` | 慣性付き `valence(-1..1)`, `arousal(0..1)`（6分未満無減衰、以降 `0.9^(h)`） | **未接続** |
| `EmotionContinuity.java` | **正式稼働** | 常時（`Mood` / `EmbodiedBody` 内部） | `(nowMs, event, intensity)` | 10次元感情レベル、半減期（3.5s〜24s）、`dominant`, `intensity`, `afterglow(0..1)`, `expression` | **未接続**（`Mood.expression()` のホールド満了後のみ間接参照） |
| `AutonomyEmotion.java` | **実験・オプトイン** | `enable_emotion_dynamics`（自律エンジン設定） | `Packet`, `userValence/Arousal`, `userText`, `revised`, `hour` | `DriveState`（fast affect, slow mood, circadian, 6 drives, `userDistress`） | **未接続** |
| `WorldModelSession.java` | **正式稼働（一部オプトイン）** | `cognitiveCompanion` で Phase 13 接続 | 正規化 `Ev` イベント列 | `Highlight(type, target, animation, summary, priority, feeling)`, `Reflection` | **未接続** |
| `NarrativeMemory.java` | **正式稼働** | 常時 | 作品/エピソード観測、`StoryGraph` | `Applied(ops, feeling, valence, stored, detail)`, `Resume` | **未接続** |
| `AdaptiveProfile.java` | **実験・オプトイン** | `adaptationEnabled`（既定 `false`） | 明示設定・EMA観測 | `conversation_frequency`, `explanation_detail`, `focus_interaction`, topic好み | **未接続** |
| `TruthMaintenanceLayer.java` | **実験・オプトイン** | `cognitiveCompanion` + `cognitiveTruth`（既定 `false`） | `Ev`, retracts, supersedes | `State(variable, value, status, confidence, alternatives, contested)`, `Revision` | **未接続**（根拠不確実時の棄権判定に未活用） |
| `ReflectionIntegration.java` | **実験・オプトイン** | `phase16Reflection`（DEBUG限定、既定 `false`） | 証拠・反証・OCC・タイミング | `Outcome(record, speakEligible, timingBlockReason, derived, promptLine)` | **未接続** |
| `CognitiveCompanion.java` | **実験・オプトイン** | `cognitiveCompanion`（既定 `false`） | `Ev` ストリーム | `Reaction(type, target, animation, summary, priority, evidenceId, feeling)` | **未接続** |
| `JapaneseHumor.java` | **実験・オプトイン** | `phase16Humor` / `phase17Mode`（既定 `false`） | `Context`, `Signal(userDistress, serious, humorReceptivity, userSpeaking)` | `Decision(joke/normal/silent/refrain, humorType, bodyId, vetoes)` | **未接続**（本気の怒り・シリアス文脈の拒否判定を流用可能） |
| `EmbodiedBody.java` | **実験・オプトイン** | `bodyArbitration` (Mode B) / `bodyHybrid` (Mode HYBRID)、既定 `OFF` | `Event(atMs, evidenceId, kind, activity, semantic, emotion, side, vertical, thermal, userSpeaking, speaking, powerSave, observed)` | 53種既存アニメID、`residual(0..0.38)`、`lookActive`、`Stats` | **未接続**（`WebpMascot`/`MascotTrack` 専用。PSDへ未連携） |
| `BodyEvidenceGate.java` | **実験・オプトイン** | `EmbodiedBody` / `SpontaneousEmbodiedRouter` 内部 | `(nowMs, opaqueEvidenceId)` | 30s TTL / 上限64件の重複抑止判定 | **未接続**（PSD統合アダプターでそのまま再利用可能） |
| `BodyMotion.java` | **正式稼働** | 常時（`WebpMascot` 系） | `(event, now, reflex, freq, amp, expr, arousal, weight)` | `Cue` / `Pose`（350ms以内のloss→win上書き防止回帰ガード含む） | **未接続**（PSD描画側は `PsdTachieDrawable` の既存スプリングを使用） |
| `ExpressionPaceGuard.java` | **正式稼働（ローカル実装ベース）** | 常時 | `(nowMs, desired, immediate)`、`rawCapMs` | ヒステリシス安定化（reflex 3.5s / decision 2.2s / face 1.8s / crossfade 220ms） | **一部接続**（`smoothRenderIntervalMs` のみ利用、`stabilizeFace` は `MuseOverlay` 経由） |
| `SpeechBubbleStyle.java` | **正式稼働** | 常時 | `legacyBubbleStyle`, `moodExpression`, `replyText` | 11種 `Emotion`（cueTag, defaultBodyClip, beatDelayMs, afterglowMs） | **未接続**（しかも否定文・引用・第三者表現への保護が欠如） |
| `SpeechExpressionDirector.java` | **正式稼働** | 常時（`MuseOverlay` フィールド `uxDirector`） | `Scenario`, `Emotion`, `activeSpeechOutput`, `reducedMotion` | `EmbodiedUxCue(generation, immediateBodyClip, followUpBodyClip, delays, afterglowMs, lipsyncProtected)` | **未接続**（PSDの2段階オンセット・余韻設計に直結） |
| `SpontaneousSpeechIntegration.java` | **実験・オプトイン** | `spontaneousSpeechGateMode`（既定 `legacy`、DEBUGのみ `shadow`） | 22特徴量、`OccAppraisal.peek`、`ContextEngine.Situation` | 診断用カウンター（`LEGACY` / `SHADOW`） | **未接続** |
| `SpontaneousEmbodiedRouter.java` | **実験・オプトイン** | `phase16EmbodiedRouter`（DEBUG限定、既定 `legacy`） | `Input(features, legacyDecision, consent, stop, busy)` | `SPEAK \| SILENT_EMBODIED \| IGNORE` + `clip` + `evidenceKey` | **未接続** |
| `UnifiedExperienceController.java` | **実験・オプトイン** | `phase16Experience`（DEBUG限定、既定 `false`） | 知覚・身体・ユーモア・反射・エスカレーション | 単一契約 `Decision`（追加API原則0） | **未接続** |
| `Commentary.java` | **正式稼働** | 常時 | 発話案・直近発言・根拠 | 品質拒否理由・口癖抑制・`stance()` | **未接続** |
| `PsdTachieMapping.java` / `itako_layer_mapping.json` | **ベースライン実装** | `usePsdTachie`（既定 `false`） | `(expression, stage, speaking, mouth, blink)` | 18種プリセットキー（`engawa-psd-layer-mapping-v2`、画像0バイト） | **接続済み（単純）** |
| `PsdLayerPack.java` | **ベースライン実装** | `usePsdTachie` | ローカル `.zip` / `.psd` URI | `filesDir/psd_tachie/*.webp` + `meta.json`（足元ピボット計測済み） | **接続済み** |
| `PsdTachieDrawable.java` | **ベースライン実装（変更禁止）** | `usePsdTachie` | `(expression, stage, speaking, mouth, blink, breathing, saving, amplitude)` | 60fps 足元ピボット描画＋18種モーション | **接続済み（Helium描画維持）** |

## 2. 未統合研究ブランチ（`origin/research/*`）

`research/README.md` およびリモートブランチ一覧より確認された関連研究：
- `research/embodied-intelligence-lab`（Phase 12 で `EmbodiedBody` / `BodyEvidenceGate` として採用済み）
- `research/dynamic-world-belief-lab`（Phase 11/13 で `WorldModelSession` / `TruthMaintenanceLayer` として採用済み）
- `research/personality-conversation-lab` / `research/personality-shared-memory-lab`（人格・共同記憶。PSD表情強度変調に未活用）
- `research/stage12-japanese-humor`（`JapaneseHumor` として採用済み。冗談/本気の区別に未活用）
- `research/glimmer-nemotron-cognitive-distillation`（GPU待ち未実行）
- `research/gpu-character-animation-reconstruction`（描画方式方針転換によりPSD入力側制御へ優先度移行）

## 3. 特定された重大ギャップ（本研究で解消すべき点）

1. **情報の欠落**: `MuseOverlay.java:220` が `mood.expression()` の1文字列しか下流に渡しておらず、`Appraisal.Feeling`（原因・対象・強度）、`OccAppraisal.Reading`（17感情・確信度・期待差）、`EmotionContinuity.Snapshot`（二次感情・余韻）、`TruthMaintenanceLayer`（`contested`・根拠状態）がすべて捨てられている。
2. **PSDマッピングの欠損**: ベースライン `itako_layer_mapping.json` の `emotion_map` には `sad`, `worry`, `pout`, `tear`, `disappointed`, `frustrated`, `scared`, `moved`, `tense` が未定義であり、すべて無条件で `normal_close` に落ちる。
3. **発話内容との整合性ガード不在**: `SpeechBubbleStyle.classify()` は部分一致（`"嬉しい"`, `"やった"` 等）で即座に `JOY` を返すため、**否定文（「嬉しくない」）、引用（「『楽しい』って言ってた」）、第三者（「彼が怒っていた」）、冗談と本気の混同**を防げない。
4. **時間的2段階オンセット未活用**: `SpeechExpressionDirector` が持つ `beatDelayMs` / `afterglowMs` / `generation` キャンセル機構が PSD 立ち絵側と接続されていない。
5. **重複反応防止の未接続**: `BodyEvidenceGate`（30s TTL / 64件）と `BodyMotion` の `loss→win` 上書き抑止（350ms）が PSD 経路で未適用。
6. **不確実時の棄権（フォールバック）不在**: 信頼度低下・矛盾・認識訂正中の場面でもそのまま強い表情を出す危険性がある。

## 4. 本研究で「絶対に触らない」境界

- Helium 制作の `PsdTachieDrawable.java` 描画・18種モーション曲線・足元ピボット処理
- `PsdLayerPack.java` の PSD/ZIP パース処理・`itako_layer_mapping.json` の18種レイヤー番号
- 既存 `WebpMascot.java` の全アニメーション
- `C:\Users\junca\engawa-dev` の未コミット作業ツリー

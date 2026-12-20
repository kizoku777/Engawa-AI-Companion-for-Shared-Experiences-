# Phase 17 発話・身体アービトレーションレポート

- **実装:** `SpeechArbitration.java` + `Phase17Coordinator.withChannel` + `AutonomyHost.step` 接続
- **既定:** `LEGACY`（既存 v3 判断・`performDecision` をそのまま使用）。`SHADOW` は診断のみ。`EXPLICIT_OPT_IN` のみ差し替え可能。

## 1. 仲裁チャネル

| チャネル | 意味 | 主な条件 |
| --- | --- | --- |
| `NORMAL_CONVERSATION` | 通常会話（利用者ターンの返答、または Phase 17 候補が無い時の既存発話） | 利用者ターンは常に既存返答を保持（変更しない）。既存 `SPEAK/QUESTION/SHORT_REACTION/BUBBLE_ONLY` は候補が勝たなければそのまま |
| `SPONTANEOUS_REFLECTION` | 自発反省（構造化仮説） | 反省の `decideSpeech` が価値 ≥0.55、`ReflectionTiming` 通過、仲裁で最高値（反射価値は最大 0.72 に正規化） |
| `JOKE_TSUKKOMI` | 日本語ユーモア/ツッコミ | ルール/小型判定のジョーク決定（強度 1: 0.66、強度 2: 0.74）が最高値 |
| `INSIDE_JOKE` | 内輪ネタ | `InsideJokeStateMachine.consider` が eligible、価値 `0.52 + 0.42×freshness`（例: 0.9）が最高値 |
| `SILENT_BODY_REACTION` | 無言ツッコミ・身体反応 | 発話抑制時の既存身体表現、または無言ツッコミ（価値 ≥0.40）。`BODY_GESTURE` として既存アニメ ID を再生 |
| `QUIET_OBSERVATION` | 静かな観察 | 動画解説・集中・静か設定・深刻/緊迫・バブル中などで発話候補を抑制し、`SILENCE` または既存の非発話アニメを維持 |

## 2. 抑制ゲート（`SpeechArbitration.arbitrate`）

- **利用者ターン:** 最優先で `NORMAL_CONVERSATION`。反省・ジョーク・内輪ネタ候補は suppressed に記録されるが返答は変更しない（`Phase17DeviceTest` で同一オブジェクトを確認）。
- **利用者発話中（`userSpeaking`）:** 全候補を抑制し `SILENT_BODY_REACTION`（`emotional_silence`）。既存発話があれば suppressed に `legacy_speech:user_speaking`。
- **動画解説（`mediaExplanation` = `mediaDialogue` または 動画+解説/説明語）:** 全候補を抑制し `QUIET_OBSERVATION`（`curious_lean` または既存身体）。
- **集中（`focused` = 勉強/読書）:** 全候補を抑制し `QUIET_OBSERVATION`。
- **緊迫（`tense`）:** 全候補を抑制し `SILENT_BODY_REACTION`（`emotional_silence`）。
- **深刻（`serious`）:** ユーモア・内輪ネタを抑制し `QUIET_OBSERVATION`（反省も抑制）。
- **静か設定（`preferSilent`）/ バブル中:** 発話候補を抑制し `QUIET_OBSERVATION`（既存の非発話身体は保持）。
- 抑制されたユーモアは可能な範囲で既存の無言身体反応へフォールバックし、表情の豊かさを保つ。

## 3. 優先順位と値

- ハードゲート解除後の候補比較: `INSIDE_JOKE`（≥0.55 かつ最大値）> `SILENT_BODY_REACTION`（無言ツッコミ ≥0.40）> `JOKE_TSUKKOMI`（≥0.58 かつ最大値）> `SPONTANEOUS_REFLECTION`（≥0.55）。
- 候補が無い場合は既存判断を保持: 既存発話 → `NORMAL_CONVERSATION`、既存身体 → `SILENT_BODY_REACTION`、それ以外 → `QUIET_OBSERVATION`。
- `withChannel` は既存 `AutonomyTypes.Decision` の全フィールドをコピーし、action / voiceAllowed / reasonCode(`PHASE17_<CHANNEL>`) / reasons / text / emotion / animation / intent / usedMemoryIds / recalled のみ変更する。action 語彙は既存の `SPEAK/SHORT_REACTION/QUESTION/BUBBLE_ONLY/BODY_GESTURE/SILENCE` を再利用し、アニメーションは 53 個の出荷済み ID のみ（`AutonomyPersona.ALL_ANIMATIONS` で検証）。

## 4. ローリング（LEGACY / SHADOW / opt-in）

- **LEGACY（既定・リリース）:** `Phase17Coordinator.process` は即 `legacy` を返し、`SpeechArbitration` も呼ばない。`AutonomyHost` の既存フローは不変。
- **SHADOW（debug のみ）:** `shadow(...)` がルール評価と仲裁の仮計算を行い、`Phase17Flags.shadowObserved(legacySpeaks, proposedSpeaks, vetoed)` の数値カウンタのみ更新。ストア書き込み・想起・API・身体・予算・クールダウンには一切影響しない。Decision は同一オブジェクト。
- **EXPLICIT_OPT_IN（debug + 明示 pref）:** 上記の仲裁結果を必要時のみ Decision に反映。`Phase17Flags.optInAction(...)` に数値カウンタを記録。ユーザーターンは変更しない。例外時は `legacy` へ fail-closed。
- 納品時の検証（`Phase17DeviceTest`）: `LEGACY` で entries/derived/世代/Decision 不変、`SHADOW` で同じく不変かつ `shadow calls=1`、opt-in でのみ記憶・派生・差し替えが発生。

## 5. 検証結果

- `Phase17PureIntegrationTest.speechArbitrationPreservesUserTurnsAndSuppressesProactiveSpeechInHardGates`: 利用者ターン保持、発話中/動画解説/集中/緊迫/深刻の抑制、内輪ネタ優先、反省、無言ツッコミ、既存身体/発話保持を確認。
- `Phase17ExperienceReplayTest`（モック 63 ペア）: E 統合のチャネル内訳 = SPONTANEOUS_REFLECTION 25、JOKE_TSUKKOMI 23、QUIET_OBSERVATION 10、INSIDE_JOKE 4、SILENT_BODY_REACTION 1。真剣な勉強 7/7 と長い静かな鑑賞の一部で沈黙。
- 全端末スイート 97 tests OK、`Phase17DeviceTest` 6/6 PASS。

## 6. 限界

- `bubbleBusy` は `AutonomyHost` からは false 固定（実際のバブル表示中ガードは既存 `MuseOverlay.performDecision` 側で再確認される）。
- 「動画解説」判定は `mediaDialogue` と動画+解説/説明語のヒューリスティックで、実動画の解説シーンを完全には判別しない。
- 深い表情・身体の多様性（Antigravity 修正）は未統合であり、既存 53 アニメ ID と既存 `EmbodiedBody` 経路のみ使用。
- 発話タイミング・自然さの人間評価は未実施。

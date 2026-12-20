# Phase 17 発話・身体アービトレーションレポート

- **実装:** PR #24 の `UnifiedExperienceController` + `SpontaneousEmbodiedRouter` + `UnifiedPerceptionRouter` を `Phase17Coordinator` が呼び、結果を `withChannel` で既存 `AutonomyTypes.Decision` に写像する。Phase 17 独自の `SpeechArbitration` は削除済み。
- **既定:** `LEGACY`（既存 v3 判断・`performDecision` をそのまま使用）。`SHADOW` は診断のみ。`EXPLICIT_OPT_IN` のみ差し替え可能。追加の有料 API 呼び出しは 0 回。

## 1. 統一出力契約とチャネル

`UnifiedExperienceController.Decision` は `SPEAK | SILENT_EMBODIED | IGNORE` と分類 `normal | reflection | joke | inside_joke | nonverbal | silence` を返す。`Phase17Coordinator.channelOf` はこれを次の 6 チャネルへ写像する:

| チャネル | 意味 | 条件 |
| --- | --- | --- |
| `NORMAL_CONVERSATION` | 通常会話・安全な通常応答 | `SPEAK` かつ classification が reflection/joke/inside_joke 以外。利用者ターンの既存返答は変更しない |
| `SPONTANEOUS_REFLECTION` | 自発反省 | `ReflectionIntegration.Outcome` が `speakEligible` で `reflectionFirst` 選択時（`reflectionSpeakable` ガードも通過） |
| `JOKE_TSUKKOMI` | 日本語ユーモア/ツッコミ | `UnifiedHumorPolicy.decide` が `joke` を返し `UnifiedExperienceController` が `SPEAK` 選択 |
| `INSIDE_JOKE` | 内輪ネタ | `UnifiedHumorPolicy` が grounded な `inside_joke` を返し `SPEAK` 選択 |
| `SILENT_BODY_REACTION` | 無言ツッコミ・身体反応 | `SILENT_EMBODIED`（既存 53 アニメ ID の `bodyClip`） |
| `QUIET_OBSERVATION` | 静かな観察・沈黙 | `IGNORE` または既存発話の抑制時（`SILENCE`/`BODY_GESTURE`） |

## 2. 抑制・安全ゲート

- **LEGACY:** `Phase17Coordinator.process` は最初に `legacy` を返し、`UnifiedExperienceController` も呼ばない。ストア読み書き・検索・カウンタ更新なし。
- **SHADOW:** `UnifiedHumorPolicy.decide(hin)` と `SpontaneousEmbodiedRouter.route(...)` の仮計算のみを行い、`Phase17Flags.shadowObserved(...)` の数値カウンタだけを更新する。ストア書き込み・想起・API・Decision 差し替えなし。
- **EXPLICIT_OPT_IN:** `StepInput` に `UnifiedPerceptionRouter.Input`、`SpontaneousEmbodiedRouter.Input`（`Mode.UNIFIED`、`consent(true)`, `stop(false)`, `deletionPending`, `busy(false, actualUserTurn, false)`）、`merged` なユーモア入力と事前計算した `hr`（`humorResult(hr)`、TinyHumorModel の助言を反映）、`ReflectionIntegration.Outcome`、`reflectionFirst(!hr.isJoke())`、flags `(true, true, false)` を渡す。escalation を無効化しているため、ローカル本文が無い場合は `IGNORE` となり API は呼ばれない。
- **抑制条件:** `SpontaneousEmbodiedRouter` のハードガード（consent/stop/deletion/busy/重複証拠/利用者発話/緊張/予算）に加え、`Phase17Coordinator` が `focused`（勉強/読書）、`videoExplanation`、`distress`、`seriousTense`、`preferSilent`、`userSpeaking` を `SpontaneousSpeechGate.Features` に反映して抑制する。既存 `CompanionPolicy.Gate` は `legacyGate(legacySpeech)` として渡す。
- **外部候補の検査:** 既存 v3 発話（`legacy.emitsText()`）は `UnifiedHumorPolicy.Candidate.external(...)` として `hin.externalCandidates` に追加し、`UnifiedHumorPolicy.candidateVetoes(merged, legacyCandidate)` で拒否・削除・攻撃・根拠なし等を検査する。拒否時は `legacyVetoes++` とし、`withChannel` で置換または抑制する。
- **ユーザー発話ターン:** `actualUserTurn` では `Phase17Coordinator` は Decision を差し替えない（既存返答を保持）。`UnifiedExperienceController` には `busy(false, actualUserTurn, false)` を渡し、利用者ターン中の自発発話を防ぐ。
- **アニメーション:** `validAnimation` が `AutonomyPersona.ALL_ANIMATIONS`（既存 53 ID）のみを許可し、未知 ID は `idle_alive` 等へフォールバックする。

## 3. 既存 Decision への写像（`withChannel`）

`withChannel` は既存 `AutonomyTypes.Decision` の全フィールドをコピーし、action / voiceAllowed / reasonCode（`PHASE17_*`）/ reasons / text / emotion / animation / intent / usedMemoryIds / recalled のみ更新する。action 語彙は既存の `SPEAK / SHORT_REACTION / BODY_GESTURE / SILENCE` を再利用し、reasonCode は `PHASE17_SPONTANEOUS_REFLECTION` / `PHASE17_JOKE_TSUKKOMI` / `PHASE17_INSIDE_JOKE` / `PHASE17_UNIFIED` / `PHASE17_SILENT_BODY` / `PHASE17_QUIET_OBSERVATION` 等となる。想起した共有体験は `usedMemoryIds` / `recalled` に参考として付与される。

## 4. 検証結果

- `Phase17PureIntegrationTest.unifiedExperienceControllerAndRouterKeepLegacyDefaultAndNoApiPath`: `SpontaneousEmbodiedRouter.resolveMode` の LEGACY 既定、`UnifiedExperienceController` がローカル本文を API 呼び出しなしで返すこと、利用者発話中は発話しないことを確認。
- `Phase17DeviceTest.optInArbitrationUsesUnifiedControllerAndMakesNoPaidCall`: opt-in coordinator が統一コントローラ経由でローカル発話を返し、`UnifiedBudgetGuard.summaryJson` の calls が 0 のままであることを確認。
- `Phase17ExperienceReplayTest`（決定論的モック 63 組）: E 統合のチャネル内訳は `SPONTANEOUS_REFLECTION` 35、`JOKE_TSUKKOMI` 13、`SILENT_BODY_REACTION` 8、`INSIDE_JOKE` 4、`QUIET_OBSERVATION` 3（非空改善 52、意図的沈黙 11）。実 LLM 出力ではなく、面白さ・自然さの主張はしない。
- `Phase16UnifiedExperienceTest` / `Phase16EmbodiedRouterTest`: PR #24 の統一コントローラ・ルーター契約（重複抑制、ハードガード、停止/削除 fail-closed、既存 53 ID）を維持。

## 5. 限界

- `bubbleBusy` は `AutonomyHost` からは false 固定（実際のバブル表示中ガードは既存 `MuseOverlay.performDecision` 側で再確認される）。
- 「動画解説」判定は `mediaDialogue` と動画+解説/説明語のヒューリスティックで、実動画の解説シーンを完全には判別しない。
- 深い表情・身体の多様性（Antigravity 修正）は未統合であり、既存 53 アニメ ID と既存 `EmbodiedBody` 経路のみ使用。
- 発話タイミング・自然さの人間評価は未実施。

# Phase 17 自律反省（構造化仮説・証拠・不確実性）レポート

- **実装:** `Phase17Coordinator.optIn` の反省経路 + PR #24 の `ReflectionIntegration` / `StructuredReflectionLedger` / `UnifiedMemoryLedger`（Phase 17 独自の `StructuredReflection` は削除済み）
- **再利用:** `TruthMaintenanceLayer` / `NarrativeUnderstanding` / `OccAppraisal`（`CognitiveCompanion` 経由）、`WorldModelSession`、`AdaptiveProfile`、`ReflectionTiming`
- **既定:** `LEGACY` では動作しない。`EXPLICIT_OPT_IN` のみ。追加の有料 API 呼び出しは 0 回。

## 1. 実経路での統合

`AutonomyHost.step` → `Phase17Coordinator.process` → `optIn` で、画面/会話の共有体験記録と想起結果から反省を実行する。

1. **証拠収集:** 現在の観察と想起した過去記憶を `ReflectionIntegration.Input` の支持/反証証拠（`evidenceId` は `p17:obs:<entryId>` / `p17:mem:<entryId>:<seq>`）と `sourceIds`（`entry:<id>`）として渡す。
2. **TruthMaintenanceLayer / NarrativeUnderstanding / OccAppraisal:** 同じ証拠を `dev.engawa.world.Ev` に変換して `CognitiveCompanion.ingest(ev, now)` へ渡し、既存の真理維持・物語理解・OCC 感情を更新する。`ReflectionIntegration.reflect(...)` には `cognitive.truth()` / `cognitive.narrative()` / `world` / `cognitive.appraisal()` / `store.adaptation()` / `reflectionTiming` を渡す。
3. **WorldModelSession:** `MuseOverlay.autonomyStage.worldModelForPhase17()` が既存 `WorldModelSession` を渡し、`promptContext(now, now)` を反省の文脈に使う。`ReflectionIntegration` は確認済み事実・予測のみを WorldModel に転送する。
4. **ReflectionTiming:** 反省候補の永続化重複制御に `ReflectionTiming(60s, 120s, 600s, 4)`、発話可否に `ReflectionIntegration` 内の `ReflectionTiming.blockReason(...)` を使用。採用時のみ `reflectionTiming.spoken(...)`。
5. **仮説形成:** `ReflectionIntegration.Input.kind(...)` と証拠構成から `fact` / `inference` / `hypothesis` を分類する（`fact` は観察済み + 確認済み + 支持証拠のみ）。`Phase17Coordinator` は矛盾時は hypothesis、明示因果語がある場合は inference、それ以外は hypothesis を要求し、支持/反証証拠と prior/confidence を設定する。

## 2. 規則と発話価値ガード

- **未来証拠の不可視:** `StructuredReflectionLedger.live(p, now)` は `availableAt <= now` の記録のみ返す。未来の記録は過去時刻から見えない（テストで `NOW - 1` では 0 件）。
- **種類の分離:** `fact` は観察 + 確認 + 支持証拠のみ許可。支持のみは `inference`、反証ありは `hypothesis` 相当（`computeConfidence` で反証時は上限 0.49）。
- **支持/反証/確信度:** `ReflectionIntegration.computeConfidence` が prior + 支持/反証数から再計算。`TruthMaintenanceLayer` が争点状態を返す場合は `contested` として確信度を 0.49 以下に制限。
- **発話価値ガード（`Phase17Coordinator.reflectionSpeakable`）:** 6 文字未満/140 文字超、一般感想（「面白い」「なるほど」等のみ）、未来断定（「明日は…終わるはず」等）、現在画面との bigram 重複 ≥0.80 かつ疑問/推論マーカーなし（筋書き復唱）、「見た気がする」型の曖昧印象を拒否する。質問・推論マーカーを含む根拠付き仮説のみ発話候補にする。
- **ユーモアとの優先順位:** `UnifiedExperienceController.StepInput.reflectionFirst(!hr.isJoke())` により、安全なジョーク/内輪ネタが選ばれた場合はそちらを優先し、それ以外は反省候補を `reflection` 分類で採用する。

## 3. 永続化・削除・人格への接続

- 構造化記録は `StructuredReflectionLedger.upsert` が schema v6 `derived_memories`（`kind="reflection_record"`, `scope="memory"`, `data` に JSON）へ保存する。実 `Store` では `NarrativeMemory.Persistence.store()` 経由で SQLite を使用し、`save` は行をインプレース更新（削除が必要な行のみ削除）する。
- 反省本文は `UnifiedMemoryLedger.putDerived(p, "reflection", claim, sourceIds, workKey, now, importance, fact)` で `derived_memories(kind="reflection")` に保存される。`sourceIds` は必須で、ソース entry が削除されれば Store の派生連鎖で両方消える。
- `StructuredReflectionLedger.live` は Store 経路でも tombstone/ソース削除済み・本文削除済みの記録を除外し、不正な行だけを `Store.deleteDerived` で削除する（生存行を再書込して墓標化しない）。
- 反省成立時のみ、証拠元 entry を source として `PersonalityEvolution` の好奇心・自分の意見再考・余韻を有界に更新し、`UnifiedMemoryLedger.putDerived(p, "character_event", JSON, ...)` で保存する（閲覧回数は使わない）。
- 既存の v3 反省（`AutonomyEngine` の `model.reflect`）は変更していない。DeepSeek への反省委譲は未実装・0 回。

## 4. 検証結果

- `Phase17PureIntegrationTest.unifiedReflectionIntegrationSeparatesKindsAndDeletesWithSources`: `ReflectionIntegration` の inference/fact 分離、未来記録の不可視、`StructuredReflectionLedger` / `UnifiedMemoryLedger` の派生保存、ソース削除時の連鎖削除を確認。
- `Phase17PureIntegrationTest.reflectionSpeechGuardRejectsGenericRecapFutureAndUnsupported`: 一般感想・筋書き復唱・未来断定・曖昧印象・長文を拒否し、根拠付き疑問を許可することを確認。
- `Phase17DeviceTest.optInReflectionPersonalityDerivedRecordsAndSourceDeletionCascade`: 実 Store + 実 `WorldModelSession` で `reflection` / `reflection_record` / `character_event` 派生行、TruthMaintenanceLayer の派生、ソース削除後の再読込で基準値復帰を確認。
- `Phase16ReflectionIntegrationTest`: PR #24 の反省統合契約（種類・証拠・タイミング・削除）を維持。
- 既知の限界: 実 LLM による反省品質評価は未実施（有料 API 0 回）。共起と因果は明示語ベースで、意味理解は限定的。

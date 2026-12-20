# Phase 17 自律反省（構造化仮説・証拠・不確実性）レポート

- **実装:** `StructuredReflection.java` + `Phase17Coordinator.optIn` の反省経路 + `Phase17DeviceTest` / `Phase17PureIntegrationTest`
- **再利用:** `TruthMaintenanceLayer` / `NarrativeUnderstanding` / `OccAppraisal`（`CognitiveCompanion` 経由）、`WorldModelSession`、`ReflectionTiming`
- **既定:** `LEGACY` では動作しない。`EXPLICIT_OPT_IN` のみ。

## 1. 実経路での統合

`AutonomyHost.step` → `Phase17Coordinator.process` → `optIn` で、画面/会話の共有体験記録と想起結果から反省を実行する。

1. **証拠収集:** 現在の観察（`observed`, confidence 0.78）と想起した過去記憶（`recalled_memory`, confidence 0.66）を `StructuredReflection.Evidence` として追加。`evidenceId` は `p17:obs:<entryId>` / `p17:mem:<entryId>:<seq>`、`memoryId` は Phase 16 `entries.id`。
2. **TruthMaintenanceLayer / NarrativeUnderstanding / OccAppraisal:** 同じ証拠を `dev.engawa.world.Ev`（`eventType="observation"`, `attrs`: topic/work/subject/claim/polarity）に変換し、`CognitiveCompanion.ingest(ev, now)` へ渡す。これにより既存の `TruthMaintenanceLayer`（証拠・正当化・撤回・予測台帳）、`NarrativeUnderstanding`、`OccAppraisal` が同じイベント ID 系で更新される。仮説確定時は `cognitive.truth().derive("p17:" + hypothesisId, subject, claim, evidenceIds, confidence, "reflection", work)` も記録。
3. **WorldModelSession:** `MuseOverlay.autonomyStage.worldModelForPhase17()` が現在の `WorldModelSession`（`WorldModelSession.observeScreen` で更新済み）を読み取り専用で渡す。`Phase17Coordinator` は `world.promptContext(now, now)` と `world.eventCount()` を反省の文脈・筋書き復唱判定に使用し、`phase17.process` の `note` にも既存の world note が入る。WorldModelSession が無い場合も端末内仮説形成は継続する。
4. **ReflectionTiming:** 反省候補の発話可否を既存 `ReflectionTiming.blockReason(...)` で判定（busy/answering/userSpeaking/mediaDialogue/tense/power/cooldown/repeat/rate）。採用時のみ `reflectionTiming.spoken(...)`。永続化の重複制御にも別の `ReflectionTiming(60s, 120s, 600s, 4)` を使用。
5. **仮説形成:** 同一 subject/attribute の証拠から次の構造化仮説を `StructuredReflection.form(...)` で作る。
   - 共通性: 想起が存在する場合「『subject』では『keyword』の場面が続いている。気になるテーマなのかもしれない。」（prior 0.42）
   - 矛盾: 過去と現在で極性が逆の場合「前に『prev』、今回は『kw』。印象が変わったのかな？」（prior 0.44、`markCorrected`）
   - 新情報: 想起がない場合「『kw』は初めて見る。どういうものか気になる。」（prior 0.36）
   - 明示因果: 「だから/ので/のせいで/おかげで/が原因/という理由」がある場合のみ「『kw』には理由がありそう。原因を確かめたい。」（prior 0.50）。明示因果のない共起は因果と断定しない（association 扱い）。

## 2. 構造化仮説の規則（`StructuredReflection`）

| 規則 | 実装 | 検証 |
| --- | --- | --- |
| 未来証拠の拒否 | `addEvidence`: `atMs > now` は拒否し `rejectedFuture++` | `reflectionRejectsFutureEvidenceAndIsIdempotent` |
| 冪等な確信度 | `reflect()` は証拠集合から log-odds を再計算（prior + 支持/反証の重み、[0.02,0.98] に clamp）。同じ時刻で繰り返しても確信度・revision は不変 | 同テスト |
| 支持/反証/訂正 | `evidenceIds`（支持）/`counterIds`（反証）。`supported` が 0.5 未満に落ちると `corrected`、反証優勢で `refuted`、証拠ゼロで `open` に戻る | `reflectionDetectsCommonalityContradiction...` |
| 共起と因果の分離 | 因果は `explicitCausal` が真の証拠のみ。共起は因果と断定しない | 同テスト |
| 削除・撤回 | `forgetEvidence` / `forgetMemory` で証拠を除去し全仮説を再計算。証拠ゼロで prior に戻る | 同テスト + DeviceTest の派生連鎖削除 |
| 発話価値 | `decideSpeech` は userSpeaking / 動画解説 / 集中 / 深刻で null。証拠なし・未来証拠・古い証拠・6 文字未満/140 文字超・一般感想（「面白い」等のみ）・未来断定（「次回は…するだろう」）・筋書き復唱（現在画面との bigram 重複 ≥0.80 かつ疑問/推論マーカーなし）・捏造示唆・確信度 <0.2 を拒否。価値 = 0.34×具体性 + 0.26×(1−復唱度) + 0.20×根拠数 + 0.12×好奇心/疑問 + 0.08×不確実性適合、閾値 0.55 | `reflectionSpeechValueRejectsRecapGenericFutureAndUnsupported` |

## 3. 永続化・削除・人格への接続

- 採用された反省は `derived_memories(kind="reflection", scope="memory", work_key, text=読み下し文, source_ids=[entry:...])` に保存。ソース entry が必須で、削除されれば Phase 16 の派生連鎖で消える。
- `Phase17Coordinator` は Store の `deletionGeneration` 変化で `derived_memories` から再読込するため、削除済み記憶に基づく反省をキャッシュから復活させない。
- 反省が成立した場合のみ、証拠元 entry を source として `PersonalityEvolution` の好奇心・自分の意見再考・余韻を有界に更新し、`derived_memories(kind="character_event")` に保存する（閲覧回数は使わない）。
- 既存の v3 反省（`AutonomyEngine` の `model.reflect`）は変更していない。Phase 17 の端末内反省は追加の有料 API 呼び出しを行わない（DeepSeek への反省委譲は未実装・0 回）。

## 4. 検証結果

- JVM: `Phase17PureIntegrationTest` の反省 3 テスト（未来拒否・冪等・共起/因果/削除・発話価値ガード）PASS。
- 端末: `Phase17DeviceTest.optInReflectionPersonalityDerivedRecordsAndSourceDeletionCascade` PASS（実 Store + 実 `WorldModelSession.observeScreen`、`reflection` 派生行、`character_event`、TruthMaintenanceLayer の derive、ソース削除後の再読込で基準値復帰を確認）。
- 全 JVM: 127 classes / 670 tests / 0 failures。全端末スイート: 97 tests OK。

## 5. 限界・未検証

- 仮説生成はルール/ヒューリスティックで、実 LLM の深い因果推論・比喩理解ではない。
- 実 DeepSeek への反省委譲（品質・プロンプト長・コスト）は未検証（有料 API 0 回）。
- 矛盾・共通性の検出は同一 subject/attribute の極性・語彙に依存し、実画面の多様な表現では取りこぼし・誤検出があり得る。
- 反省の面白さ・有用さ・タイミングの人間評価は未実施。

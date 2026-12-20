# Phase 17 キャラクター人格進化レポート

- **実装:** `PersonalityEvolution.java` + `Phase17Coordinator` の event sourcing + `UnifiedMemoryLedger.putDerived("character_event", ...)`（実 `Store` では schema v6 `derived_memories`）
- **方針:** 利用者適応（`AdaptiveProfile` / `userPreferences` / `userObserved`）と、キャラクター自身の嗜好・意見・好奇心・余韻・再考・関係性を明確に分離する。既定は `LEGACY`、`EXPLICIT_OPT_IN` のみ。

## 1. 固定ベースライン

- **特性 6 種:** curiosity 0.82 / warmth 0.78 / playfulness 0.62 / directness 0.58 / conscientiousness 0.74 / openness 0.80
- **キャラ自身の嗜好 10 件:** genre:mystery +0.80、genre:horror −0.35、music:ambient +0.70、story:slow_burn +0.65、risk:caution +0.70、tea:calm +0.75、science:wonder +0.68、game:strategy +0.55、reading:essay +0.60、humor:observational +0.58
- **関係性 5 次元:** familiarity / topicSharedness / humorReceptivity / conversationalCloseness / comfortWithSilence（初期値 0.30、独立保持。単一好感度は追加しない）

## 2. 規則（有界・可逆・反迎合）

| 入力 | 対象 | 上限 | 備考 |
| --- | --- | --- | --- |
| 経験イベント（`EXPERIENCE`） | キャラ自身の嗜好・特性・意見 | 1 回あたり ±0.06（特性は ±0.045）、ベースラインから累計 ±0.30 | 逸脱は clamp し `driftResets` を記録。閲覧回数からは更新しない |
| 反省による再考 | `ownOpinions` | 1 回 ±0.08 | 矛盾・新情報の証拠がある時のみ |
| 余韻（afterglow） | `afterglows` / `valence` | 合計 ±0.35、半減期 30 分 | 時間で減衰。`derived` のイベントから再計算可能 |
| 利用者の明示発言 | `userPreferences` のみ | — | キャラの `ownPreferences` は変更しない |
| 利用者の反応観測 | `userObserved` のみ | ±0.1/回 | キャラの嗜好とは別マップ |
| ユーザー圧力（新規経験なし） | `ownOpinions` | トピック累計 ±0.04 | 上限超過分は `pressureResisted++`。`ownPreferences` は不変。過剰同調イベントは記録上 0 |
| 関係性の証拠 | 5 次元のいずれか | 1 回 ±0.05、[0,1] | 明示的反応がある時のみ。**不在・沈黙では劣化しない**（`onAbsence` は no-op） |

- すべての更新は `PersonalityEvolution.Event(id, kind, topic, delta, attribute, value, evidenceId, atMs)` として保持。
- `replay()` はベースラインから全イベントを再適用する event sourcing。`forgetEvidence(evidenceId)` で該当イベントを除去して再計算するため、ソース記憶削除で人格状態がベースラインへ戻る（可逆）。

## 3. 実製品経路への接続

- `Phase17Coordinator.optIn` の反省成立時（証拠元 entry がある場合のみ）:
  1. `applyTraitExperience("curiosity", ±, "entry:<id>")`
  2. `reconsiderOwnOpinion("work:<workKey>" または "app:<app>", ±0.02〜0.03)`
  3. `addAfterglowEvent(topic, ±, 0.6, "entry:<id>")`
  4. 各イベントを `UnifiedMemoryLedger.putDerived(store.narrative(), "character_event", JSON, ["entry:<id>"], work_key, now, 60, false)` で保存（実 `Store` では schema v6 `derived_memories(kind="character_event")`）。
- 利用者ターン（`handleUserTurn`）:
  - 「〜が好き/嫌い/得意/苦手」→ `observeUserStatement`（`userPreferences` のみ）を `character_event` に保存。
  - 明示的な肯定反応（ありがとう/助かった/面白かった 等、否定・拒否を除く）→ `conversationalCloseness +0.02`, `topicSharedness +0.015` を証拠付きで記録。
  - 明示拒否・否定・無反応は人格や関係性を罰しない（内輪ネタ/ユーモア側のフィードバックとして処理）。
- `PersonalityEvolution.promptFragment(now)` は「キャラクター自身の嗜好（利用者設定とは別）」として嗜好・自分の意見・余韻・関係性の数値を bounded に返し、`AutonomyHost.model().think` の既存プロンプト末尾と `ChatPanel` の既存コンテキストへ opt-in 時のみ追記される。
- 再起動・削除後: `Phase17Coordinator.ensureFresh()` が `Store.deletionGeneration()` 変化で `UnifiedMemoryLedger.liveDerived(store.narrative(), now)` から `character_event` を読み直し、`loadEvents` → `replay` で再構築する。ソース削除で派生行が連鎖削除されれば、次の再読込で基準値に戻る。

## 4. 検証結果

- `Phase17PureIntegrationTest.personalityEvolutionIsBoundedReversibleAndAntiSycophantic`:
  - genre:horror を 100 回経験 → −0.35 から +0.30 上限の −0.05 で clamp、最大ドリフト ≤0.30。
  - 100 回のユーザー圧力 → 自分の意見の移動は ±0.04 以内、`ownPreferences` は −0.35 のまま、`pressureResisted > 0`、`overSycophancyEvents == 0`。
  - ユーザー発言「genre:horror が好き」→ `userPreferences=0.95` だがキャラの嗜好は −0.35 のまま。
  - 証拠削除でベースラインへ復帰、特性のベースライン cosine は低下後も >0.90、削除で 0.82 に復帰。
- `personalitySeparatesAfterglowReconsiderationAndRelationshipFromAbsence`:
  - 余韻は半減期で半減、10 日でほぼ 0。
  - 再考は 1 回 ±0.08 に clamp。
  - 関係性は証拠で +0.05、365 日の不在後も不変、証拠削除で再計算。
- `Phase17DeviceTest.optInReflectionPersonalityDerivedRecordsAndSourceDeletionCascade`:
  - 実 Store で `character_event` 派生行が保存され、好奇心 >0.82、自分の意見・余韻が非ゼロ。
  - ソース entry 削除後、派生行が消え、新 coordinator で `genre:horror=-0.35`・curiosity=0.82 に復帰。

## 5. 限界

- 特性・嗜好の数値はキャラクター制御用の合成パラメータであり、心理測定や実ユーザーへの自然さの保証ではない。
- 実会話での長期的な人格変化・関係性の質は人間評価・長期実データ未検証。
- ベースライン嗜好にないトピックは基準 0.0 から ±0.30 の範囲で動く（実装上の単純化）。

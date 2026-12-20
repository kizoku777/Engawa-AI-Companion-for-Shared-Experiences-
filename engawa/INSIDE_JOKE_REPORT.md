# Phase 17 内輪ネタ（Inside Joke）レポート

- **実装:** PR #24 の `HumorStateStore`（状態永続化）+ `UnifiedHumorPolicy`（候補判断・クールダウン・拒否/削除閉包）+ `HumorIntegration`（Store ファサード）。Phase 17 独自の `InsideJokeStateMachine` は削除済みで、`Phase17Coordinator` はこれらを調停する。
- **保存:** `HumorStateStore` は既存 narrative キー `phase16:humor:state` に有界 JSON（最大 128 jokes / 128 feedback）を保存する。原記憶の `entry:<id>` を `sourceMemoryId` として保持し、新規 DB・テーブルは追加しない。
- **既定:** `LEGACY` では未使用。`EXPLICIT_OPT_IN` のみ。

## 1. ライフサイクル状態（`HumorStateStore`）

| 状態 | 意味 | 主な遷移 |
| --- | --- | --- |
| `candidate` | 初回利用/フィードバック前の状態 | 初回使用・肯定・否定 → `forming`、明示拒否 → `rejected`、ソース削除 → `deleted` |
| `forming` | 形成中 | 肯定 2 回以上 + 使用 3 回以上 + 初回使用から 30 日以上 → `mature`、21 日休止 → `dormant`、30 日以内に 4 回使用 → `saturated` |
| `mature` | 定着した内輪ネタ | 21 日休止 → `dormant`、30 日以内に 4 回使用 → `saturated` |
| `saturated` | 使い過ぎ | 21 日休止 → `dormant`（`UnifiedHumorPolicy` の cooldown で提案抑制） |
| `dormant` | 休止中 | 肯定フィードバックで `rediscovered` |
| `rediscovered` | 休止後の再発見 | 使用継続で `mature`/`saturated`、21 日休止で `dormant` |
| `rejected` | 明示拒否。永久（期限なし） | 終端。トピック・別名・ジョーク ID を拒否集合へ登録 |
| `deleted` | ソース記憶/作品の削除 | 終端。削除語として閉包へ登録し、復活禁止 |

## 2. 鮮度・連投防止・フィードバック

- **連投防止（`UnifiedHumorPolicy`）:** `JOKE_COOLDOWN_MS = 14 日`、`TOPIC_COOLDOWN_MS = 14 日`。`HumorStateStore.recentUses` が最終使用時刻を供給し、`duplicate_cooldown` / `topic_cooldown` で抑制する。`HumorStateStore.transition` は 30 日以内 4 回使用で `saturated`、21 日休止で `dormant` とする。
- **フィードバック:**
  - `positive`: `positiveCount++`、`feedbackEma` を更新、`candidate` は `forming`、`dormant` は `rediscovered` へ。
  - `negative`: `negativeCount++`、`feedbackEma` を減衰、`candidate` は `forming` へ。否定フィードバックは該当トピック/ジョークの候補のみを veto し、無関係な候補は許可される。
  - `reject`: 明示拒否。`rejected=true`、`state=rejected`、トピックを `rejectedTopics` に永続登録し、別名も保存。拒否は 365 日後も解除されない。
  - `unknown`（沈黙・笑いのみ等）: `unknownCount++` のみで状態・肯定数は不変。肯定フィードバックに数えない。
- **明示拒否の永続化:** `Phase17Coordinator.handleUserTurn` が拒否表現（「そのネタ嫌い」「もう言わないで」「笑えない」等）を検出すると `HumorIntegration.onExplicitReject(...)` を呼び、`HumorStateStore` に保存する。`HumorIntegration.mergeState` が `rejectedTopics` / `feedbackForPolicy` / `deletedTerms` / `deletedSources` を `UnifiedHumorPolicy.Input` へマージするため、新規 coordinator でも拒否・削除が維持される。
- **削除伝播:** `Store.delete(entry)` / `deleteWorkEntries` は `Phase16DeletionHooks.onEntryDeleted/onWorkDeleted` を呼び、`HumorStateStore.onMemoryDeleted/onWorkDeleted` が該当ジョークを `deleted` にし、短いラベル/トピックのみを閉包語として残す（生の記憶本文は保持しない）。`UnifiedMemoryLedger.deletedSources` の `entry:<id>` は `HumorIntegration.mergeState` で bare id にも展開され、`UnifiedHumorPolicy` の memory ref 照合と一致する。

## 3. 製品経路での使われ方

1. `Phase17Coordinator.optIn` は想起した共有体験と `HumorStateStore.jokes` から `UnifiedHumorPolicy.MemoryRef` を構築し、`UnifiedHumorPolicy.Input` に `insideJokeEnabled(true)` とともに渡す。
2. `HumorIntegration.mergeState` → `decideMerged` が `UnifiedHumorPolicy.decide(input, TinyHumorModel)` を実行し、安全な内輪ネタ候補（grounded source memory id 必須）が選ばれると、`UnifiedExperienceController` が `inside_joke` 分類の `SPEAK` を返す。
3. 表示後に `HumorIntegration.recordUseAndId` が `HumorStateStore.recordUse` を呼んで使用を記録し、`forming` 等へ遷移させる（拒否・削除済みの場合は復活させない）。
4. 採用発話は `withChannel` により既存 `AutonomyTypes.Decision`（action=`SPEAK`/`SHORT_REACTION`、reasonCode=`PHASE17_INSIDE_JOKE`、intent=`inside_joke`、animation=`laugh_shoulder` 等の既存 53 ID）へマップされる。

## 4. 検証結果

- `Phase17DeviceTest.unifiedInsideJokeStateRejectsAndDeletionPropagation`: 実 Store で `HumorStateStore.recordUse` → `forming`、unknown フィードバックは `unknownCount` のみ、明示拒否で `rejected` かつ `rejectedTopics` 登録、`UnifiedHumorPolicy` が拒否候補を veto、`Store.delete(entry)` で `deleted` になり削除語が登録され、削除ソースからの派生再作成が拒否されることを確認。
- `Phase17DeviceTest.optInArbitrationUsesUnifiedControllerAndMakesNoPaidCall`: opt-in coordinator が統一コントローラ経由でローカル発話を返し、有料 API 呼び出しを追加しないことを確認。
- `Phase16HumorIntegrationTest`: `HumorStateStore` の状態遷移（candidate→forming→mature→saturated→dormant→rediscovered→rejected/deleted）、明示拒否の永続性、unknown フィードバック、JSON 往復を検証。
- `Phase17DeletionRestartDeviceTest`（`phase17Kill=1`）: kill 前のマーカーコミット→再起動後に派生行・索引が消え復活 0 を確認。
- `Phase17ExperienceReplayTest`: 63 組の決定論的モック再生で `INSIDE_JOKE` 4 件（現在の場面が想起ラベルに言及したシナリオのみ）。実 LLM 出力・人間評価ではない。

## 5. 限界

- 実会話での内輪ネタの定着・面白さ・関係性への効果は人間評価・長期実データ未検証。
- 内輪ネタの想起・grounding は語彙検索と短いラベルに依存し、言い換えや文脈依存のユーモアは限界がある。
- 拒否・削除の永続化は `HumorStateStore` と Phase 16 の削除フック/派生連鎖に依存する（SQLite の物理消去は暗号学的消去ではない）。

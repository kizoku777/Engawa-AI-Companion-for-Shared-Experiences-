# Phase 17 内輪ネタ（Inside Joke）レポート

- **実装:** `InsideJokeStateMachine.java` + `Phase17Coordinator` の永続化/削除/拒否フック
- **保存:** Phase 16 `derived_memories`（`kind="inside_joke"` の状態 JSON、`kind="inside_joke_rejection"` の拒否 JSON）。原記憶の `entry:<id>` を必須 source とし、新規 DB・テーブルは追加しない。
- **既定:** `LEGACY` では未使用。`EXPLICIT_OPT_IN` のみ。

## 1. ライフサイクル状態

| 状態 | 意味 | 主な遷移 |
| --- | --- | --- |
| `candidate` | 共有記憶から候補として seed された初回状態（鮮度 0.92） | 初回使用 → `forming`、明示拒否 → `rejected`、ソース削除 → `deleted` |
| `forming` | 1 回使用/肯定フィードバックで形成中 | 肯定 2 回 → `mature`、14 日未使用 → `dormant`、4 回使用 → `saturated` |
| `mature` | 定着した内輪ネタ | 7 日クールダウン後に再利用可、14 日未使用 → `dormant`、4 回使用 → `saturated` |
| `saturated` | 使い過ぎ。鮮度 ≤0.15、提案停止 | 21 日休止 → `dormant` |
| `dormant` | 休止中（鮮度 ≤0.35） | 文脈一致 + 休止 14 日以上で `consider` → `rediscovered` |
| `rediscovered` | 休止後の再発見。鮮度を部分的に回復（≤0.72） | 使用で `revivalCount++`、肯定 2 回以上で `mature`、14 日未使用で `dormant` |
| `rejected` | 明示拒否。永久（クールダウンで解除しない） | 終端。ラベル/トピック/ジョーク ID を拒否集合へ登録 |
| `deleted` | ソース記憶削除。永久復活禁止 | 終端。ラベル/トピック/ジョーク ID を削除集合へ登録 |

## 2. 鮮度・連投防止・フィードバック

- **鮮度（`freshness(j, now)`）:** `0.92 × exp(-経過日数/45) × 0.90^(useCount-1)` を基本に、状態別に上限/回復を適用（candidate 0.92、forming ≤0.88、saturated ≤0.15、dormant ≤0.35、rediscovered は `base+0.18` を下限に ≤0.72）。時間経過と使用回数で低下し、休止後は部分回復する。
- **連投防止:** `forming`/`mature`/`rediscovered` は 7 日クールダウン。`saturated` は 21 日休止まで提案禁止。30 日以内に 4 回使用で `saturated`。日次/短期の連投を抑える。
- **フィードバック:**
  - `EXPLICIT_POSITIVE`: `positiveCount++`。candidate/forming は 1 回目 → `forming`、2 回目以降 → `mature`。
  - `EXPLICIT_NEGATIVE`: `negativeCount++`、3 日間の一時停止（`pausedUntilMs`）、状態は `dormant`。人格・関係性は罰しない。
  - `EXPLICIT_REJECT`: `rejected`、拒否集合へ永続登録。
  - `NO_RESPONSE`（沈黙・笑いのみ等）: `unknownCount++` のみ。**肯定にも否定にも数えない**（状態不変）。
- **明示拒否の永続化:** 利用者ターンで「そのネタ嫌い」「もう言わないで」「笑えない」等を検出すると `reject(...)` を実行し、`derived_memories(kind="inside_joke_rejection")` と状態 `rejected` の `inside_joke` 行を保存。次回起動（新 coordinator）でも `reloadState()` が拒否集合を復元し、`isBlocked(...)` と `JapaneseHumor` の `rejectedTopics` により同ラベル/トピックの再提案・再 seed を拒否する。
- **削除伝播:** `Store.delete(entry)` / `deleteWorkEntries` が `derived_sources` 逆辺で `inside_joke` と `inside_joke_rejection` 行を物理削除。coordinator は世代変化で再読込し、ソースの無い内輪ネタを再 seed しない（`recalls` が空なら seed 条件を満たさない）。kill/restart でも復活 0 を確認。

## 3. 製品経路での使われ方

1. 画面/字幕/利用者発言に「例の」「いつもの」「合言葉」「また」等の手がかり + 想起された共有体験 + `「...」` ラベル（なければ作品名/キーワード）があると、`seedId = "joke:" + hash(label|topic)` で `candidate` を seed し、`derived_memories(kind="inside_joke")` に保存。seed したティックでは発話しない。
2. 次回の該当文脈で `consider(topic, now)` が eligible な内輪ネタを返すと、`InsideJokeStateMachine.candidateTemplate` の短い日本語（例:「「星のスープ」、また出てきたね。」）を `insideJokeValue = 0.52 + 0.42×freshness` として `SpeechArbitration` に渡す。採用時のみ `markUsed` し、状態 JSON を `deleteDerived` → `addDerived` で置換保存（`forming`、useCount=1）。
3. 採用された発話は `AutonomyTypes.Decision` の action=`SHORT_REACTION`/`SPEAK`、reasonCode=`PHASE17_INSIDE_JOKE`、intent=`inside_joke`、emotion=`funny`、animation=`laugh_shoulder`（既存 53 ID）として既存提示経路へ渡る。
4. 利用者ターンの明示拒否・肯定・否定・無反応は `handleUserTurn` で処理され、上記フィードバックと永続化に反映される。

## 4. 検証結果

- `Phase17PureIntegrationTest.insideJokeLifecycleFreshnessSaturationDormancyAndRediscovery`: candidate→forming→mature→saturated→dormant→rediscovered の全遷移、鮮度低下/部分回復、7 日クールダウン、21 日休止を確認。
- `insideJokeRejectionDeletionUnknownFeedbackAndJsonRoundTrip`: NO_RESPONSE が unknown のみで肯定にならないこと、明示拒否が 365 日後も有効で再 seed 不可、ソース削除で `deleted` になり再 seed 不可、JSON 往復を確認。
- `Phase17DeviceTest.insideJokePersistsRejectsAndDeletionPreventsResurrection`: 実 SQLite で seed→発話→明示拒否→再読込後も拒否→全記憶削除で派生行消滅→再 seed なしを確認。
- `Phase17DeletionRestartDeviceTest`（`phase17Kill=1`）: kill 前のマーカーコミット→再起動後、`inside_joke` / `inside_joke_rejection` を含む派生行と索引が消え、復活 0。
- `Phase17ExperienceReplayTest`: E 統合で INSIDE_JOKE 4 件（ラベル付きシナリオ、モック再生）。

## 5. 限界

- 実会話での内輪ネタの定着・面白さ・関係性への効果は人間評価・長期実データ未検証。
- seed 条件は手がかり語と想起に依存し、すべての共有体験から自動的に内輪ネタが育つわけではない。
- 拒否・削除の永続化は Phase 16 派生テーブルと `Store` 削除連鎖に依存する（SQLite の物理消去は暗号学的消去ではない）。

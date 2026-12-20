# Cognition Integration Report — Phase 3

対象: `integration/unified-engawa-experience` / 基点 `147f6db` + Phase 1 fix `3af672f`
既定: **`unifiedCognition` は OFF**。既存 `cognitiveCompanion` / `adaptationEnabled` 等の既定も変更していない。

## 1. 再利用した既存モジュール（新規に作り直さない）

| モジュール | 由来 | 既存の役割 | 本ブランチでの接続 |
|---|---|---|---|
| `WorldModelSession` + `CognitiveCompanion` | Phase 11 / Phase 13 (`7058105`, `7f4e7ff`) | 共有 `Ev` ログ、事実/推測/予測、ハイライト | 既存 `MuseOverlay` 観測経路を維持。`CognitionIntegration` が Truth の状態・予測・訂正を会話プロンプトへ統合 |
| `TruthMaintenanceLayer` | Phase 13 (`7f4e7ff`) | 支持/反証、撤回、派生再評価、bi-temporal holdsAt、不変予測台帳 | 支持 `evidenceIds` と反証/別仮説 `alternatives` をプロンプトへ明示 |
| `NarrativeUnderstanding` | Phase 13 | 伏線・謎・目的・対立・緊張・予測修正 | 既存 `companion.promptContext` を統合ブロック内に含める |
| `OccAppraisal` | Phase 13 | OCC 17 感情、45 分半減、予測的中/外れ/訂正、World highlight への感情付与 | 既存のまま利用し、`CognitionIntegration.persistEmotion` / `emotionAt` で再起動を跨ぐ余韻の減衰を追加 |
| `StanceLedger` | Personality Conversation Lab (`251edd1`) | 根拠ベースの立場改訂、user_opinion/user_pressure を証拠として拒否 | `CognitionIntegration.recordOpinion` でキャラクター自身の意見の改訂に再利用 |
| `AdaptiveProfile` | Phase 12 / Phase 13 | ユーザーの明示設定・適応、journal/rollback/pause | 既存のユーザー嗜好・接続設定はそのまま。キャラクター自身の経験嗜好は別台帳に分離 |
| `ReflectionTiming` | Phase 11 | 自発考察の間隔・繰り返し・レート制限 | 既存 `MuseOverlay` の自発考察経路を維持（変更なし） |
| `WorldModelSession` / `Bond` / `AutonomyOpinion` | 既存 | 関係性・意見・物語状態 | 既存を置換せず、独立した関係性次元を追加 |

## 2. 新規 `CognitionIntegration` の機能

保存先は既存 `narrative` テーブルのみ（`unified:cognition:emotion`, `unified:cognition:relationship`）。意見・嗜好・考察は `MemoryLedger` の派生記録（`character_opinion`, `preference`, `reflection`）として `source_ids` と出典を持たせる。

1. **観測事実と仮説の分離:** Truth の状態を `[確定事実/観測]`、`[仮説・推測]`、`[対立・未確定]` に分類。確定と競合を混同しない。
2. **支持証拠と反証:** 各状態に `支持: …` と `反証/別仮説: …` を付与。`TruthMaintenanceLayer` の evidence ID をそのまま使う。
3. **予想と訂正:** 予測台帳を `[予測・未確定]`、`[予測的中]`、`[予測外れ→訂正]` として表示。撤回・訂正は既存 Truth の再評価結果に従う。
4. **キャラクター独自の意見:** `recordOpinion` は `observed` 等の観測証拠のみを受け入れ、`user_pressure` / `user_opinion` を拒否する。同一 evidence ID は冪等。新しい証拠で `StanceLedger.ingest` により立場を更新し、旧意見を retire。プロンプトには最新意見だけを出典付きで表示。
5. **経験に基づく嗜好形成:** `recordExperiencePreference` は `observed` / `fictional_observed` / `device_observed` / `reflection` のみ許可。ユーザー指示・推論・user_pressure は拒否。経験ごとに最大 ±0.28 の有界更新、確信度は根拠数に応じて上限 0.95。ユーザー設定 (`AdaptiveProfile`) とは別ラベルで表示。
6. **感情の持続と時間変化:** `persistEmotion` は `OccAppraisal.Reading` の dominant/intensity/valence/arousal/evidence/at を保存。`emotionAt` は 45 分半減で減衰し、閾値未満で neutral。再起動後も同じ減衰を再計算する。
7. **ユーザーとの関係性の発展:** 独立次元 `familiarity` / `sharedTopics` / `humorReceptivity` / `closeness` / `comfortWithSilence` を保存。共有体験で有界に増加し、**不在・時間経過で減点しない**（既存 `WorldModelSession` 観測の共有体験時に更新）。
8. **実製品経路への接続:**
   - `MuseOverlay`: 世界モデル観測後に `persistEmotion` + `recordSharedExperience` + `CognitionIntegration.promptContext` を `storyNote`（既存の観測・チャット文脈）へ追記。既存の `AutonomyHost.observe` 経路に渡る。
   - `ChatPanel`: ユーザーとのチャット文脈に統合認知ブロックを追記。追加 API 呼び出しなし。
   - `WorldModelSession` 側の既存 `promptContext` と `OccAppraisal` の既存反応経路は不変。
   - これにより「研究用数値だけ存在して会話に反映されない」状態を避け、フラグ ON 時に実際のプロンプトへ反映される。

## 3. 削除・同意・出典の契約

- 意見・嗜好・考察は `MemoryLedger` の `source_ids` を持ち、ソース記憶の削除・work 削除・全消去・narrative 同意撤回で削除される（JVM テストで確認）。
- 感情スナップショット・関係性次元は生の削除本文を保存せず、同意撤回・全消去で narrative キーごと消去される。
- すべての出力は `Rules.redact` を通す。

## 4. 検証結果（JVM）

`UnifiedCognitionIntegrationTest`（6 テスト）:
- Truth 支持/反証・対立・予測的中/予測外れ訂正がプロンプトに現れる。
- user_pressure / user_opinion が意見証拠として拒否され、重複 evidence が冪等、更新意見が出典付きで表示、削除で消える。
- 経験嗜好が user_pressure・inference を拒否し、有界更新・出典・削除連鎖を満たす。
- 感情余韻が 45 分で半減し、10 半減期後に neutral、再起動後の永続化でも同じ。
- 関係性次元が共有体験で増加し、90 日後の不在でも低下しない。
- reflection の出典表示と削除連鎖。

## 5. 未検証・残存課題

- 実 LLM を通した意見・嗜好・感情表現の自然さ、会話品質は未検証（有料 API 0 回）。
- 実ユーザーによる関係性・感情の主観評価は未実施。
- Truth/Taste の更新は明示的な構造化証拠・限定的な経験入力に基づく。自由会話からの自動抽出は既存 `AdaptiveProfile` の明示好み抽出に限定される。
- 関係性次元は既存 `Bond` を置き換えず、参考コンテキストとして併記する（単一好感度への統合はしない）。

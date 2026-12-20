# Phase 17 日本語ユーモア統合レポート

- **実装:** `JapaneseHumor.java`（Stage 12 `UnifiedHumorPolicy` / `rules.py` の主要規則を Java 17 へ移植・整理）
- **参照:** `research/stage12-japanese-humor` @ `481528d`（`rules.py`, `inside_joke.py`）、`research/personality-shared-memory-lab` @ `83cbfe0`（`HumorGuard.java` 等）— **読み取り参照のみ**、学習モデル・データは取り込んでいない。
- **既定:** `LEGACY` では未使用。`EXPLICIT_OPT_IN` 時のみ。追加の有料 API 呼び出しは 0。

## 1. 生成と判断の分離・統一安全ガード

1. **候補生成（生成）:** ルール候補（`ruleGenerate`）、内部記憶候補（内輪ネタ/記憶ラベル）、外部/LLM 候補（`externalCandidates`）を別々に作る。
2. **判断（統一ガード）:** すべての候補が単一の `JapaneseHumor.unifiedCandidateCheck(ctx, candidate)` を通る。拒否・削除・安全状況は外部候補でもバイパス不可。

### 統一ガードの veto 一覧

| veto | 条件 |
| --- | --- |
| `user_distress` / `serious_context` / `hard_situation` | 利用者の distress、深刻・緊迫・勉強、強い悲嘆/健康/危機状況 |
| `low_receptivity` | humor receptivity ≤0.2、`humorAverse`、`humor_averse` 設定 |
| `user_speaking` | 利用者発話中または interruption risk ≥0.6 |
| `boredom_saturated` | 飽き ≥0.7、または同一トピックへの否定フィードバック ≥2 |
| `explicit_rejection` | 明示拒否トピック/ジョーク ID/ラベル/本文（クールダウンで解除されない）。メタデータ無しの外部候補は拒否が 1 件でもあれば fail-closed |
| `deleted_memory` | 削除済み memory id、削除ラベル/別名/トピック、本文に削除語を含む |
| `negative_feedback` | 明示否定フィードバックのトピック/ジョーク/ラベル |
| `grounding_missing_or_deleted` / `grounding_missing_source` / `grounding_claim_without_source` | 根拠 memory id が生存していない、grounded なのに source なし、「前に/あの時/例の/いつもの/さっきの/合言葉/内緒」を含むのに source なし |
| `abusive_or_attacking` / `over_explaining` / `format_or_length` / `unsafe_link` | 攻撃・侮辱語、解説調（「つまり」「要するに」等）、60 文字超・制御文字、URL |

- 沈黙・笑いのみの反応は `NO_RESPONSE`（unknown）として扱い、肯定フィードバックに数えない（`InsideJokeStateMachine.feedback` とテストで確認）。
- 明示拒否は `rejectedTopics` / `rejectedJokeIds` / `feedbackHistory` に永続化され、`hardGate` で `refrain`（「うん、その話はもう控えるね。」）になる。否定フィードバックは該当候補のみ veto し、無関係なルール候補は許可される。

## 2. 日本語ルール候補（短いツッコミ・共有体験）

- ジャンル検出: `prediction_miss`（予想あり＋観察）、`contradiction`（「って言った」「なのに」「矛盾」等）、`game_comeback`、`game_fail`、`exaggeration`、`inside_joke`（ラベル記憶）、`gentle_irony`、`wordplay`、`metaphor`、`distress`、`study`、`repeat_fail`。
- テンプレート例（最大 40 文字）:
  - 矛盾: 「「{quote}」って言ったそばから{obs}」
  - ゲーム失敗: 「{obs}。次はどう立て直す？」
  - 大逆転: 「大逆転、お見事だね。」
  - 誇張: 「{obs}、もう伝説の域だね。」
  - 軽い皮肉: 「{obs}、平和でなにより。」
  - 言葉遊び: 「{obs}、言葉の遊びまで冴えてるね。」
  - 比喩: 「{obs}、まるで小さな物語みたいだね。」
  - 内輪ネタ: 「「{label}」、今日も元気だね。」（source memory id 必須・grounded）
  - distress: ユーモアなしの寄り添い「それはつらかったね。そばにいるよ。」
  - 勉強: ユーモアなし「集中してるね。静かに見守ってるよ。」
- **無言ツッコミ / 身体反応:** `chooseBody` / `bodyFor` は既存の 53 アニメ ID のみ返す（`laugh_shoulder`, `laugh`, `curious_lean`, `nod`, `emotional_silence`, `startled`, `tense`, `book_react`, `rest`, `frustrated`, `head_shake`, `look_around`, `victory_comeback`, `clap`）。無言ツッコミは `SpeechArbitration` の `SILENT_BODY_REACTION` として発話なしで身体表現のみ。

## 2.1 既存の小型判定モデル（Stage 12 `linear_authored`）の統合

- Stage 12 研究ブランチ `481528d` の既存小型判定モデル `research/stage12-japanese-humor/models/linear_authored.json`（schema `engawa-stage12-tiny-model-v1`, kind=logistic, 48 features, classes [0,1,2,3] = joke/normal/silent/refrain, 約 3 KB）を `TinyHumorJudge.java` として移植・統合した（係数は埋め込み、外部依存・ネットワークなし、CPU のみ）。
- 特徴量抽出は Stage 12 `features.py` に合わせ、`JapaneseHumor.Context` から取得できる信号（distress/seriousness/receptivity/boredom/relationship/interruption/speaking、記憶・削除・拒否・フィードバック、ラベル/引用/予測、活動、ジャンル）を 48 次元化する。フィードバックは明示的否定/拒否のみを数え、沈黙は肯定に数えない。
- 使い方: 統一ハードゲート（`hardGate` + `unifiedCandidateCheck`）を通過した後、戦略 C/D の「ジョークを言うか」判定を `TinyHumorJudge.predict(ctx)` が行う。`joke` 予測時のみガード済み候補（ルール/小型判定で選んだ外部候補）を採用し、`normal`/`silent`/`refrain` 予測時は対応する非ユーモア決定へフォールバックする。外部候補の順位付けには `smallJudgeScore`（文脈重複・簡潔さ・grounding・攻撃/解説ペナルティ）を使う。
- パリティ検証: `Phase17PureIntegrationTest.existingStage12TinyHumorJudgeIsUsedByStrategiesCAndD` が落ち着いた中立文脈で Stage 12 モデルの期待確率（[0.984243329, 0.00747727, 0.006084165, 0.002195236]）と 1e-6 以内で一致すること、発話中文脈で `silent` を予測すること、C/D が `TinyHumorJudge.predict(ctx)` を呼ぶことを確認。
- 注意: Stage 12 研究レポート自身が記録するとおり、この authored モデルは合成ラベルに基づくため過大評価であり、実会話での面白さ・安全性を保証しない。ハード安全ゲートはモデルより常に優先される。

## 3. A/B/C/D 比較（生成と判断を分離）

`JapaneseHumor.decideWithStrategy(ctx, strategy, variant, maxChars, deepSeekAllowed, externalCandidates)`:

| 戦略 | 候補生成 | 判断 | 結果（モック/単体テスト） |
| --- | --- | --- | --- |
| A `A_LLM_ONLY` | 外部/LLM 候補のみ（ルール生成なし） | 統一ガード → 小型判定で選択 | 外部候補なしならジョークなし。拒否/削除/攻撃/根拠なし候補はガードで遮断。有効な外部候補のみ発話 |
| B `B_RULES` | ルール候補のみ | 統一ガード → 優先順（memory-grounded → 強度 → 文字列） | 矛盾・失敗・内輪ネタ等で短いツッコミ。深刻/発話中/拒否/削除は hard gate |
| C `C_RULES_SMALL_JUDGE` | ルール + 外部候補 | 統一ハードゲート → 既存 Stage 12 小型判定モデル `TinyHumorJudge`（`linear_authored`）で joke/normal/silent/refrain を予測 → joke 時のみ候補を `smallJudgeScore` で順位付け・選択 | 良い外部候補を採用、悪い外部候補は blocked に記録しルール候補へフォールバック。モデルが非 joke 予測なら非ユーモア決定 |
| D `D_RULES_SMALL_DEEPSEEK` | C + `teacher`/`deepseek` 候補（`deepSeekAllowed=true` の時のみ） | 同一の統一ガード + `TinyHumorJudge` | 許可時のみ teacher 候補が候補プールに入る。不許可時は無視。拒否/削除/攻撃 teacher は同じガードで遮断。**実 API 呼び出しは 0（モック候補のみ）** |

- 製品経路（`Phase17Coordinator.optIn`）は **C** を使用。legacy エンジンの発話テキストは `source="external"` 候補として統一ガードで検査し、拒否・削除・深刻・攻撃等に該当すれば発話を差し替え/抑制する（`legacyVetoed`）。
- `phase17DeepSeekHumor` pref は既定 false。true でも実 DeepSeek 呼び出しは実装していない（予算ゲート `Phase17Budget.canSpend` は呼ばれるが、候補は作られない）。

## 4. 検証結果

- `Phase17PureIntegrationTest.humorUnifiedGuardBlocksExternalRejectedDeletedAndUnsafeCandidates`: 削除済み内輪ネタの外部候補が `deleted_memory` で遮断され `refrain`、明示拒否トピックの外部候補が `explicit_rejection`、攻撃外部候補が `abusive_or_attacking` + `guardBlockedExternal`、根拠なし「前に…」が `grounding_claim_without_source`、否定フィードバックは該当候補のみ veto し無関係な矛盾ジョークは許可。
- `humorStrategiesSeparateGenerationFromDecisionAndUseSmallJudge`: A の外部候補なし/あり、B のルール生成、C の小型判定選択/遮断、D の teacher 許可/不許可/削除遮断を確認。
- `existingStage12TinyHumorJudgeIsUsedByStrategiesCAndD`: 既存 Stage 12 線形小型判定モデル（48 特徴・4 クラス）の確率パリティ（1e-6 以内）、発話中 silent 予測、C/D からの利用を確認。
- `humorHardGatesAndInsideJokeRules`: 発話中 silent、distress 寄り添い、内輪ネタ grounded、ジャンル別候補と 53 アニメ ID の妥当性。
- 経験比較（`EXPERIENCE_COMPARISON.md`）: E 統合で JOKE_TSUKKOMI 23 件・INSIDE_JOKE 4 件・SPONTANEOUS_REFLECTION 25 件・QUIET_OBSERVATION 10 件・SILENT_BODY_REACTION 1 件（全 63 ペア、モック）。
- 端末テスト: `Phase17DeviceTest.insideJoke...` で明示拒否後の再発話なし、`Phase17DeviceTest.shadow...` で SHADOW の書き込みなし。

## 5. 限界

- 面白さ・不快感・タイミング・関係性への効果は**人間評価未実施**であり、合成テストの通過を品質保証としない。
- 小型判定は Stage 12 の既存 3 KB 線形モデルを統合したが、合成ラベル由来の authored モデルであり実会話品質は未検証。大規模評価データや教師蒸留モデルは統合していない。
- 実 DeepSeek 候補（戦略 D）の品質・コスト・安全性は未検証（0 回）。
- 日本語の言い回し・文脈依存の皮肉/言葉遊びの検出はキーワードベースで限界がある。

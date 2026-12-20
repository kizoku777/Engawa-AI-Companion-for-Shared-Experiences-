# DeepSeek プロンプト契約（Stage 12 研究仕様・製品未変更）

本フェーズは **有料外部 LLM API を 0 回しか呼んでいない**。以下は Phase 15 以降で既存の DeepSeek 経路（`dev.engawa.policy.DeepSeekContextBridge` / `SpontaneousSpeechGate`）に接続するための契約案であり、製品コードは変更していない。

## 1. 役割分担（端末内で完結する判断 / LLM に委ねる文章生成）

| 層 | 担当 | 入力 | 出力 | 端末内/外部 |
| --- | --- | --- | --- | --- |
| 知覚・観測 | 既存 Stage 8/9 知覚・Phase 13 OCC | 画面・音声・記憶 | イベント要約、OCC Reading、候補記憶 | 端末内 |
| 自発発話ゲート | `SpontaneousSpeechGate` + `HybridSpontaneousSpeechPolicy`（既存） | 22特徴 | `IGNORE` / `SILENT_EMBODIED` / `SPEAK` + hint + reason | 端末内（627 param MLP + 決定論 guard） |
| **ユーモア判断** | **本 Stage 12 の `UnifiedHumorPolicy` + 小型モデル（rule+MLP）** | 構造化文脈・記憶状態・拒否/削除/飽和・信号 | `decision`（joke/normal/silent/refrain）、`humor_type`、`intensity`、`timing`、`memory_ids`、`reason` | 端末内（<100KB、純 Java 移植可能） |
| 発話生成 | **DeepSeek（既存 `deepseek-flash` 経路）** | 上記 `humor_plan` + 短い状況 + 最大2件の許可記憶 | 短い日本語テキスト（+使用記憶ID） | 外部 API（SPEAK 時のみ） |
| 最終検証 | 端末内 `UnifiedHumorPolicy.recheck` + 出力検証 | LLM 出力、元の文脈 | 受理 / 拒否（fail-closed で無言または定型文） | 端末内 |
| 身体反応 | `EmbodiedReactionScheduler` / `SpontaneousEmbodiedBridge` / 既存53動作 + Phase 2 routine | hint / body_id | 無言の身体反応 | 端末内 |

**原則**: 「笑いを取るか・どの型・どの強さ・どの記憶IDか・いつ言うか」は端末内で決める。DeepSeek は **決められた枠内の日本語文を整える** 役に限定し、拒否・削除・真剣・割り込みの判断を LLM に委ねない。LLM が拒否/削除情報を創作・言及しないよう、削除済み・拒否済みの本文はプロンプトに含めない。

## 2. 安定システムプレフィックス（キャッシュ維持）

既存の `DeepSeekContextBridge.STABLE_SYSTEM_PREFIX` を **バイト同一のまま** 維持し、タイムスタンプ・乱数・可変カウンタを入れない（既存の prefix cache 方針を継承）。ユーモア用の追加指示はユーザー側の構造化 JSON の `humor_plan.output_contract` に置く（キャッシュヒット率を落とさないため）。既存の端末内 PII リダクション（カード・電話・OTP・メール）を必ず通してから送信する。

## 3. 入力 JSON 契約（`canonicalUserJson` の拡張案）

```json
{
  "schema": "engawa-humor-context-v1",
  "route": "FAST",
  "activity": "ゲーム",
  "event_summary": "残り一ポイントから大逆転で勝利した",
  "dominant_emotion": "joy_big",
  "emotion_intensity": 0.82,
  "narrative_note": "prediction outcome: comeback win",
  "recalled_memories": [
    {"id": "M1042", "text": "残り一で逆転した試合", "topic": "逆転"}
  ],
  "user_state": {"user_speaking": false, "distress": 0.12, "seriousness": 0.10, "boredom": 0.0, "humor_receptivity": 0.78},
  "humor_plan": {
    "decision": "joke",
    "humor_type": "exaggeration",
    "intensity": 2,
    "timing": "after_user_finishes",
    "memory_ids": [],
    "evidence_ids": ["O1", "U1"],
    "anchor_phrases": ["残り一ポイント", "大逆転"],
    "max_chars": 36,
    "why": "shared_joy_celebration",
    "forbidden": ["個人攻撃", "記憶の捏造", "説明臭い解説", "ユーザーの発言中の割り込み"]
  },
  "output_contract": {
    "format": "json",
    "schema": {"speech": "string <= max_chars", "used_memory_ids": ["string"], "kind": "joke|normal"},
    "rules": [
      "event_summary と recalled_memories にない事実・名前・引用を作らない",
      "forbidden の内容を書かない",
      "decision が joke のときだけ軽いユーモアを一文で返す。重い説明や長い前置きを付けない",
      "決められた枠に合わない場合は kind=withhold と speech=\"\" を返す"
    ]
  }
}
```

- `recalled_memories` は **有効・未削除・拒否されていない記憶** のみ最大2件。削除済み ID と拒否トピックの本文は送らない（リーク防止）。
- `narrative_note` は伏線・予想・訂正など既存の narrative 要約（最大70字）。
- `anchor_phrases` は根拠の引用候補。原文にない語を追加しないための制約。

## 4. 出力 JSON 契約

```json
{"speech": "最後の一目盛り、ずいぶん働いたね！", "used_memory_ids": [], "kind": "joke"}
```

- `speech` は `max_chars` 以内、一文、日本語。`normal` の場合は共感・感想、`withhold` の場合は空文字。
- `used_memory_ids` は入力 `humor_plan.memory_ids` または `recalled_memories` の部分集合のみ。
- 端末側の再検査:
  1. JSON parse 失敗 → 再試行せず無言/定型 fallback（追加 API 呼び出しをしない）。
  2. `used_memory_ids` が許可集合外、または削除/拒否 ID を含む → 拒否。
  3. `speech` が `max_chars` を超える、引用「」内が入力に存在しない、既知の攻撃表現を含む、拒否トピックの語を含む → 拒否。
  4. `humor_plan.decision != joke` なのに `kind=joke` → 拒否して定型の通常発話または無言へ。
  5. `timing=wait` の間は生成結果をキューに保持し、ユーザー発話終了後にのみ再生（割り込み 0）。
- **重要**: 拒否・削除・真剣・落ち込み・発話中はそもそも `humor_plan.decision` が `refrain`/`silent`/`normal` になり、外部 API を呼ばないか、呼んでもユーモア生成を禁止する。

## 5. 同時生成 vs 別呼び出し

| 方式 | 呼び出し回数 | 入力トークン増 | 出力トークン増 | 長所 | 短所 |
| --- | --- | --- | --- | --- | --- |
| **A: 通常の自発発話に同梱（推奨）** | 既存 SPEAK 呼び出し 1 回のまま（追加 0） | +180〜320（状況・humor_plan・出力契約） | +20〜50（JSON 化のオーバーヘッド） | 追加 API 呼び出しなし、ユーモア判断と発話が一体化、コスト最小 | 通常発話のプロンプト変更が必要、キャッシュヒット率を再測定する必要 |
| B: ユーモア候補ごとに別呼び出し | +1 回/候補（例: SPEAK の 20〜50% または全候補） | 400〜650 | 40〜80 | 既存呼び出しを変えずに試験可能 | 呼び出し回数・費用が増える、レイテンシ増、重複生成リスク |
| C: 端末内テンプレートのみ | 0 | 0 | 0 | 0 円・低遅延・安全 | 文章の自然さ・多様性が教師モデルより低い（`JAPANESE_HUMOR_EXAMPLES.md` 参照） |

本フェーズでは A を第一候補、B を比較対象、C をフォールバックとして設計する。実 API での A/B 品質比較は **未実施**（有料 API 禁止のため）。

## 6. 既存 Phase 14 クラスとの対応

| 既存クラス | Stage 12 での扱い |
| --- | --- |
| `SpontaneousSpeechGate.Features` / `Outcome` | 22特徴のうち `expectationGap`, `foreshadowPayoff`, `predictionEvent`, `truthCorrection`, `occIntensity/Arousal/ValenceAbs`, `userSpeaking`, `tenseScene`, `mediaDialogue`, `evidenceDuplicate`, `budgetOk` をユーモア判断の文脈へ供給。`SPEAK` のときだけ DeepSeek を呼ぶ既存境界を維持 |
| `HybridSpontaneousSpeechPolicy` | そのまま外側の発話可否・hint選択として使用（本フェーズで変更しない） |
| `EmbodiedReactionScheduler` / `SpontaneousEmbodiedBridge` / `EvidenceGate` | `SILENT_EMBODIED` の hint を既存 53 動作/Phase 2 ルーティンへ写像。証拠 ID は `SpontaneousEmbodiedBridge.evidenceId` と同一規則で二重発火を防ぐ |
| `OccAppraisal.Reading` | 数値のみを読み、変更しない。`humor_plan` の選好や強度の根拠に使う |
| `DeepSeekContextBridge` | `STABLE_SYSTEM_PREFIX` と PII redaction、Route FAST/DELIBERATE、readTimeout/maxTokens を継承。`canonicalUserJson` に `humor_plan` を追加する想定（未実装） |
| 新規 `UnifiedHumorPolicy` | 全候補（記憶・ルール・外部・LLM出力）に一つの拒否/削除/割り込み/飽和/根拠チェックを適用 |

## 7. 未確定・要検証
- 実 DeepSeek API のトークナイザ・キャッシュヒット率・JSON 準拠率は未検証（オフライン推定のみ）。
- 同時生成方式 A の品質と安定性は実 API で承認後に検証する必要がある。
- `recalled_memories` に含める記憶の最大長・件数はコストとプライバシーの観点で実機調整が必要。

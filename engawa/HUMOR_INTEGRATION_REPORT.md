# Humor Integration Report — Phase 4

対象: `integration/unified-engawa-experience` / 基点 `147f6db` + Phase 1 fix `3af672f`
既定: **`unifiedHumor` は OFF**。追加 API 呼び出しは行わない。

## 1. 参照研究と採否

| ソース | 固定コミット | 採用内容 |
|---|---|---|
| Stage 12 Japanese Contextual Humor | `research/stage12-japanese-humor` = `481528d` | `UnifiedHumorPolicy`（`rules.py` 移植）、`TinyHumorModel`（linear/MLP TSV 推論 + 48 特徴）、内部ネタ/拒否/反復/クールダウン方針、`DEEPSEEK_PROMPT_CONTRACT` の同時生成方式 A を採用。教師比較・蒸留モデルは未実行のため不採用 |
| Personality Shared Memory Lab | `research/personality-shared-memory-lab` = `83cbfe0` | 明示 FB のみで状態更新（laughter/silence は unknown）、内輪ネタ状態・topic cooldown、ユーザー拒否の永続化、安全ガードの設計を採用 |
| Astra Phase 15 Independent Review | `research/astra-phase15-independent-review` = `96346db` | 拒否済み話題 29/32 誤提案・外部候補の拒否回避・削除後再利用の指摘を統一ポリシーで解消 |
| Stage 12 `android/TinyHumorModel.java` | `481528d` | 製品パッケージへ移植し、assets 読み込み・48 特徴抽出を追加 |

## 2. 実装内容

### 2.1 `UnifiedHumorPolicy`（決定論的統一安全ゲート）

- 候補（記憶由来・ルール・外部・LLM 出力）すべてを単一の `unifiedCandidateCheck` に通す。
- ハード拒否: `user_speaking` / `interruption_risk >= .6`、`user_distress >= .6`、`seriousness >= .6`、`humor_receptivity <= .2`、`boredom >= .7`、明示拒否話題、削除記憶の推移閉包（派生要約・別名・topic 含む）。
- 外部候補の fail-closed: 拒否済み話題が1件でもあるとき topic metadata のない外部候補を拒否。
- 根拠: 記憶由来の候補は active memory ID 必須。引用「」は入力に存在しない語を拒否。`前に/あの時/例の/覚えてる/内輪` は source なしで拒否。
- 3方式: `joke` / `normal` / `silent` / `refrain`、無言時は既存 53 動作 ID への写像（`productBody`）と既存 `EmbodiedBody.known` 検証。
- LLM 出力再検査 `recheckGeneratedText`: 長さ・削除/拒否語・攻撃表現・引用の存在・used memory ID の許可集合を検証。失敗時は再試行 API なしで定型/無言へフォールバックする設計。

### 2.2 `TinyHumorModel`（100KB 未満の任意補助モデル）

- assets に `humor/mlp_authored.tsv`（7.5 KB）、`humor/linear_authored.tsv`（3.0 KB）を同梱。研究の authored（合成設計ラベル）モデルであり、実会話の面白さ・安全性の学習証明ではない。
- 48 次元特徴抽出は Stage 12 `features.py` と一致。決定論的ルールのハードゲートは MLP より優先され、モデル欠損時はルールのみにフォールバックする。
- 教師蒸留モデルは教師比較が GPU 割当ブロックで未実行だったため作成・同梱していない。

### 2.3 `HumorState` / `HumorIntegration`

- **永続状態:** `unified:humor:state`（既存 narrative テーブル）。
  - 明示拒否（`reject`）は失効なしで永続化。`user_opinion` ではなくユーザーの明示拒否として扱う。
  - 明示 FB は `positive` / `negative` / `reject` のみ記録。`laughter_only` / `silence` / `unknown` は状態・嗜好を更新しない。
  - negative 2回で話題飽和。positive で reject は解除しない。
  - topic cooldown 14日、30日使用上限 4、freshness floor 0.35、同一文言の再使用抑制。
- **内輪ネタ:** `MemoryLedger.derive("inside_joke", …)` で source memory IDs と出典を保持。ソース削除・work 削除・同意撤回で連鎖削除。
- **無言身体反応:** `deliverSilentBody` は `silent`/`refrain` の plan を既存 `EmbodiedBody` の shipped 53 ID にだけ送る。新規素材・新規 ID なし。証拠 ID は本文を含まない hash ベース。
- **プロンプト同梱（方式 A）:** `HumorIntegration.contextHint` は既存 DeepSeek 呼び出しの文脈へ短い `[ユーモア方針]` を追記するだけで、専用 API 呼び出しを増やさない。`MuseOverlay` と `ChatPanel` の既存文脈構築箇所にのみ接続（`unifiedHumor` 有効時）。
- **削除フック:** `Store.delete` / `deleteWorkEntries` で `HumorState.forgetText` を呼び、削除本文を含む topic/feedback/recent 状態を消去。`clearAll`/同意撤回はキーごと消去。

## 3. 検証結果（JVM）

`UnifiedHumorIntegrationTest`（6 テスト）:
- **凍結 eval 360 件パリティ:** 出力（decision/humor_type/intensity/timing/text/body_id/memory_ids/reason/vetoes）が Stage 12 参照ルールと **360/360 一致**。joke 163 件、内容不許可時 joke 0、割込み 0、明示拒否違反 0、削除記憶違反 0、真剣/落ち込み/飽和時 joke 0。
- **48 特徴パリティ:** 全 360 件で最大絶対誤差 < 1e-6。
- **小型モデルパリティ:** `parity_vectors.tsv` の MLP 12 ベクトル、`linear_parity_vectors.tsv` の linear 12 ベクトルで分類不一致 0・確率最大誤差 < 1e-5。
- **統一ガード:** 外部候補の拒否 fail-closed、派生要約を含む削除 closure、根拠なし記憶主張の拒否を確認。
- **永続状態:** reject 永続化、laughter/silence 無視、14日 cooldown、同一文言抑制、negative 2回飽和、reject 非解除、削除テキスト消去を確認。
- **内輪ネタ/身体:** source_ids と出典表示、ソース削除での消滅、再派生拒否、身体 ID が shipped 53 に存在。
- 評価ハーネス `UnifiedExperienceEvaluation` でも反復抑止・拒否・削除の安全不変条件を確認。

## 4. 未検証・残存不具合

1. **人間評価 0 名:** 面白さ・自然さ・タイミングの主観品質は未検証。合成 authored ラベルのパリティや安全性 0 は実会話の面白さを保証しない。
2. **教師モデル・蒸留:** GPU 割当ブロックで未実行。教師モデル重みは非同梱。
3. **実 LLM 生成:** DeepSeek 実 API での方式 A の JSON 準拠・キャッシュ影響・日本語の質は未検証（有料 API 0 回）。
4. **未知の言い換え削除:** 派生閉包・ラベル・別名・ハッシュまでは削除するが、意味的類似の未知言い換えは保証しない。
5. **Android 実機:** 実機での `EmbodiedBody` 表示・`HumorState` 永続化・遅延は未検証（JVM と既存端末回帰の範囲）。
6. **モデル循環性:** authored ラベル上の決定木/線形/MLP 1.000 は入力特徴とラベルの循環による過大評価であり、採用判断の根拠にしない。製品では決定論的安全ゲートを主、MLP/線形は補助に限定。

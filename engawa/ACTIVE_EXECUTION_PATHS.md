# Phase 17 アクティブ実行経路（Active Execution Paths）

- **ブランチ:** `integration/phase17-shared-experience`（未マージ・未公開）
- **基点:** `origin/main` @ `147f6db` + Phase 15.1 `650a21b` + Phase 16 `1c6428e` を統合
- **既定:** `LEGACY`（Phase 17 の新規機能は無効・読み書きなし）。有効化は **debug ビルド限定** の `phase17Mode=shadow`（診断のみ）または `phase17Mode=on` + `phase17ExplicitOptIn=true`（明示検証オプトイン）。release ビルドは常に `LEGACY` に解決される（`Phase17Flags.resolveMode`）。

## 1. 実製品実行経路（opt-in 時）

| 段階 | 実ファイル / メソッド | 呼び出し元 | 実行内容 | 既定 (LEGACY) |
| --- | --- | --- | --- | --- |
| 画面観察 | `MuseOverlay.rememberFrame` → `AutonomyHost.observe(obs, image, note)` | 観察ループ | 既存の v3 観察に `phase17.process` 用の note / world 参照を渡す | 変更なし |
| ワールド参照 | `MuseOverlay.autonomyStage.worldModelForPhase17()` | `AutonomyHost.step` | 既存 `WorldModelSession`（フレームごとに更新済み）を読み取り専用で渡す | `null` 可 |
| エンジン判断 | `AutonomyHost.step` → `engine.step(...)` → `coViewingReview` | worker thread | 既存 v3 判断（変更しない） | 同一 |
| Phase 17 統合 | `AutonomyHost.step` → `Phase17Coordinator.process(o, reviewed, userTurn, currentNote, world, wall)` | worker thread | LEGACY: 即 return。SHADOW: 数値診断のみ。opt-in: 記憶記録→検索→反省→人格→ユーモア/内輪ネタ→仲裁→必要時のみ Decision 差し替え | **即 return（副作用ゼロ）** |
| 記憶書き込み | `SharedExperienceMemory.record` → `Store.addDetailed(kind="episode", work_key, event_key, source_ids=[])` | coordinator opt-in | Phase 16 schema v6 の `entries` と SQLite 転置索引へ保存（新 DB なし）。同意フラグ `narrativeMemory` / `history` を尊重 | 呼ばれない |
| 記憶検索 | `SharedExperienceMemory.recall` → `Store.searchMemories(query, Filter, limit, true)` | coordinator opt-in / prompt | 非空クエリの語彙ヒットのみ。現在ティックの記憶は除外。使用分だけ `Store.noteRetrievals` | 呼ばれない |
| 反省 | `Phase17Coordinator.optIn` → `StructuredReflection` + `CognitiveCompanion.ingest(Ev)` + `WorldModelSession.promptContext/eventCount` + `ReflectionTiming` | coordinator opt-in | 仮説形成・支持/反証・不確実性・発話価値判断。`derived_memories(kind="reflection")` に source ids 付きで保存 | 呼ばれない |
| 人格進化 | `PersonalityEvolution` → `derived_memories(kind="character_event")` | coordinator opt-in | 経験・ユーザー発言・圧力・再考・余韻・関係性を event sourcing。ソース削除で連鎖削除＋再計算 | 呼ばれない |
| ユーモア | `JapaneseHumor.decideWithStrategy(..., C_RULES_SMALL_JUDGE, ...)` | coordinator opt-in | 統一安全ガード + ルール + 既存 Stage 12 小型判定モデル `TinyHumorJudge`（`linear_authored`）。製品経路は C（D の DeepSeek は pref 既定 false・モック検証のみ） | 呼ばれない |
| 内輪ネタ | `InsideJokeStateMachine` → `derived_memories(kind="inside_joke" / "inside_joke_rejection")` | coordinator opt-in | seed/consider/markUsed/feedback/advance/reject/delete。状態更新は旧派生行を `deleteDerived` して置換 | 呼ばれない |
| 発話・身体仲裁 | `SpeechArbitration.arbitrate` → `Phase17Coordinator.withChannel` | coordinator opt-in | 通常会話/反省/ジョーク/内輪ネタ/無言身体/静かな観察を選択。ユーザー発話ターンは既存返答を変更しない | 呼ばれない |
| 既存提示 | `main.post(stage.perform(delivered, o))` → `MuseOverlay.performDecision` | main thread | 既存の bubble/voice/Mood/MascotTrack/EmbodiedBody 経路をそのまま使用（新しいアニメ ID なし） | 同一 |
| 思考プロンプト | `AutonomyHost.model().think` 内で `phase17.promptContext(...)` を既存 **1 回** の think プロンプト末尾へ追記 | worker thread | 共有体験記憶・直近反省・キャラ自身の嗜好/関係・内輪ネタ要約を参考として追加。追加 API 呼び出しなし | 空文字 |
| チャット | `ChatPanel.request` → `Phase17Coordinator.chatPromptContext(store, query, work, now)` | main thread | opt-in 時のみ共有体験記憶とキャラ嗜好を既存 chat コンテキストへ追記 | 空文字 |
| 削除フック | `AutonomyHost.forgetWork` / `onMemoryDeleted` → `phase17.forgetWork/forgetText` | worker thread | セッション内キャッシュ・保留反射・最終ジョークを消去し、Store の派生連鎖削除後に再読込。LEGACY/SHADOW では no-op | no-op |
| 診断 | `AutonomyHost.summary` に `phase17.summary()` を追記 | worker thread | 数値のみ（画面本文なし） | `phase17 mode=legacy` |

## 2. フラグ解決と SHADOW / opt-in の分離

```text
Phase17Flags.resolveMode(raw, optIn, debugBuild):
  !debugBuild or null        -> LEGACY
  "shadow"                    -> SHADOW
  "on" and optIn == true      -> EXPLICIT_OPT_IN
  otherwise                   -> LEGACY
```

- `Phase17Coordinator.process` は `LEGACY` を最初に判定して即 `legacy` を返す。ストア読み書き・検索・反省・カウンタ更新なし。
- `SHADOW` は `shadow(...)` のみ呼び、ルール評価と `SpeechArbitration` の仮計算、`Phase17Flags.shadowObserved(...)` の数値カウンタ更新だけを行う。`Store.add*` / `addDerived` / `SharedExperienceMemory.recall` / `Ai` は呼ばない。Decision は同一オブジェクトを返す（`Phase17DeviceTest.shadowMode...` で検証）。
- `EXPLICIT_OPT_IN` のみが書き込み・派生保存・Decision 差し替えを行う。例外は `legacy` へ fail-closed（`process` 全体を try/catch）。
- 通常ユーザー向け設定 UI は追加していない。debug ビルドの開発者向けに `Phase17Flags.setDeveloperMode(store, mode)` を用意（release では false を返し変更しない）。

## 3. 既存コードへの変更点（最小限）

1. `AutonomyHost.java`: `Phase17Coordinator` フィールド、`Stage.worldModelForPhase17()` デフォルトメソッド、`observe` で note 保持、`step` で `phase17.process`、`forgetWork`/`onMemoryDeleted` フック、`model().think` の既存プロンプト末尾に `phase17.promptContext`、`summary` 追記。
2. `MuseOverlay.java`: `autonomyStage.worldModelForPhase17()` オーバーライドのみ。
3. `ChatPanel.java`: 既存 context 文字列へ `Phase17Coordinator.chatPromptContext` を追記（opt-in 時のみ非空）。
4. 新規クラス 9 個（`Phase17Flags`, `SharedExperienceMemory`, `StructuredReflection`, `PersonalityEvolution`, `JapaneseHumor`, `InsideJokeStateMachine`, `SpeechArbitration`, `Phase17Budget`, `Phase17Coordinator`）とテスト 5 クラス。
5. `Store` / schema / `Ai` / `DeepSeekProtocol` / `AutonomyEngine` の本体は Phase 17 で変更していない（Phase 16 基盤をそのまま再利用）。

## 4. アクティブでない経路（意図的）

- `Ai.run` を追加で呼ぶ経路はない（Phase 17 からの有料 API 呼び出し 0）。
- `phase17DeepSeekHumor=true` の pref を立てても、実 DeepSeek 呼び出しは実装していない（戦略 D は JVM ハーネスでモック teacher 候補のみ検証）。
- Colab Social & Web Understanding、Antigravity アニメーション/UX 修正、他セッションの学習モデルは統合していない。
- リリースビルドでは SHADOW / opt-in に到達できない。

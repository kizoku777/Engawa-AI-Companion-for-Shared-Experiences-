# Phase 18 正本集約レポート（PR #25 / #27 / #28 の整理）

ブランチ `integration/phase18-canonical-memory`（候補）。最新 `main`（`11cde2a` = PR #24 Phase 16 統合済み）を土台に、
**記憶基盤は PR #28 を単一の正本**として固定し、PR #27 のキャラクター/UX と、PR #25 のうち記憶基盤と重複しない
Phase 17 の人格・ユーモア・内輪ネタ・発話調停・予算部分だけを再適用した統合候補である。既定フラグはすべて OFF / LEGACY のまま。

## 1. 3 PR のトリアージ

| PR | ブランチ / commit | 扱い | 理由 |
|---|---|---|---|
| #28 | `integration/phase18-memory-intelligence` `5524fbd` | **記憶基盤の正本としてそのまま取り込み**（merge commit で履歴保持） | SQLite schema v6、永続 BM25 索引、`SharedExperienceMemory`、削除伝播、`MemoryCognitionBridge`、`UnifiedMemoryLedger` の schema v6 委譲、検索/会話評価を実装済み。`main` にクリーンにマージ可能。 |
| #27 | `integration/phase18-character-experience` `8b0f46e` | **そのまま取り込み**（README の追記部分のみ #28 と競合 → 両方保持） | 最新 `main` 起点で知能・記憶の重複なし。キャラクター描画・パック正規化（`.gitattributes` / LF manifest）・UX 統合。 |
| #25 | `integration/phase17-shared-experience` `01068d3` | **記憶部分は #28 に置換して破棄。非記憶の Phase 17 部分だけを正本 API に適応して再適用** | 旧 `main` 起点で `main` と大量コンフリクト。schema v6・永続検索・`SharedExperienceMemory`・`Store`・`CompanionMemory` 等 21 ファイルが #28 と重複。 |

## 2. 単一正本へ集約した記憶基盤（PR #28 のファイルは変更しない）

- `Store.java`（schema v6、`derived_memories` / `derived_sources` / `deletion_tombstones`、v6 移行・削除世代）
- `SqliteMemorySearch.java` / `MemorySearchIndex.java`（永続 postings + BM25 + 再ランク、カタカナ折り畳み、abstention floor）
- `SharedExperienceMemory.java`（構造化共有体験: 動画/アニメ/Web・X 発見/ゲーム/予想/結果/冗談/意見）
- `CompanionMemory.java` / `UnifiedMemoryLedger.java` / `NarrativeMemory.java` / `MemoryKeys.java` / `MemoryRetention.java` / `MemoryIndex.java`
- `MemoryCognitionBridge.java` / `Phase18Flags.java`（反省・ユーモアの記憶根拠付け）

上記のうち本統合で差分があるのは `SharedExperienceMemory.java` の `Kind` enum への **3 定数の追加のみ**:
`CONVERSATION("conversation", "会話")` / `READING("reading", "読書・勉強")` / `GAME_STREAM("game_stream", "ゲーム実況")`。
Phase 17 の観測分類（利用者発話・勉強/読書・ゲーム実況）を、並列の記憶クラスを作らずに同じ正本クラス・同じ
イベントキー接頭辞（`shared:<code>:`）・同じ v6 テーブル/索引に載せるための分類追加であり、保存・検索・削除の実装は増やしていない。

### #25 から破棄した重複（#28 正本と同一役割のもの）

- Java（21 ファイル）: `CompanionMemory.java`, `Store.java`, `SharedExperienceMemory.java`（旧版）, `SqliteMemorySearch.java`（旧版）,
  `MemoryKeys.java`, `MemoryRetention.java`, `MemorySearchIndex.java`, `Phase16MemoryFoundationTest.java`,
  `Phase16RetentionSimulationTest.java`, `Phase16DeletionRestartDeviceTest.java`, `Phase16MemorySchemaDeviceTest.java`,
  `Phase16MemorySearchBenchmarkDeviceTest.java` ほか（auto-merge された `CompanionMemory.java` も #28 版へ戻した）
- 文書・証跡: `SHARED_MEMORY_REPORT.md`, `PHASE16_MEMORY_RELIABILITY_REPORT.md`, `DELETION_PROPAGATION_REPORT.md`,
  `MEMORY_FORGETTING_EVALUATION.md`, `COGNITIVE_MEMORY_INTEGRATION_HANDOFF.md`, `PHASE17_INTEGRATION_REPORT.md`,
  `FAILURE_CASES.JSON`（`FAILURE_CASES.json` と重複）, `phase16_evidence/**`, `phase17_evidence/**`,
  `tools/phase16/build_memory_search_benchmark.py`, `tools/phase17/build_phase17_reports.py`
- 競合した既存文書（`README.md`, `README.en.md`, `engawa/README.md`, `engawa/PROGRESS.md`, `engawa/REPRODUCE.md`,
  `engawa/REGRESSION_REPORT.md`, `engawa/API_BUDGET_REPORT.md`, `engawa/SCHEMA_MIGRATION_REPORT.md`,
  `engawa/MEMORY_SEARCH_BENCHMARK.csv`, `engawa/ACTIVE_EXECUTION_PATHS.md`, `engawa/EXPERIENCE_COMPARISON.md`,
  `engawa/HUMOR_INTEGRATION_REPORT.md`, `engawa/MASTER_INTEGRATION_MATRIX.csv`, `engawa/RESEARCH_STATE.json`,
  `engawa/FAILURE_CASES.json`）は #28（+ #27）版を採用。

## 3. #25 から再適用した非記憶の Phase 17 差分

- 新規クラス: `Phase17Coordinator` / `Phase17Flags` / `Phase17Budget`, `StructuredReflection`, `PersonalityEvolution`,
  `JapaneseHumor` / `TinyHumorJudge`, `InsideJokeStateMachine`, `SpeechArbitration`
- 配線: `AutonomyHost`（tick/step/model フック、opt-in 時のみ）、`ChatPanel`（`chatPromptContext`、opt-in 時のみ）、
  `MuseOverlay`（`worldModelForPhase17` 読み取り）、`Rules.tokens` の正規表現最適化
- テスト: `Phase17PureIntegrationTest`（17 テスト）、`Phase17ExperienceReplayTest`、`Phase17DeviceTest`（instrumentation）,
  `Phase17SoakDeviceTest` / `Phase17DeletionRestartDeviceTest`（instrumentation）
- 文書: `AUTONOMOUS_REFLECTION_REPORT.md`, `INSIDE_JOKE_REPORT.md`, `JAPANESE_CONVERSATION_EXAMPLES.md`,
  `PERSONALITY_EVOLUTION_REPORT.md`, `SPEECH_AND_EMBODIED_REPORT.md`, `MODEL_COMPARISON.csv`, `ANDROID_REGRESSION_FIX_REPORT.md`

### 正本 API への適応内容

- `Phase17Coordinator` は旧 `SharedExperienceMemory.Type/Experience/Recall/fromObservation/record/recall` を廃止し、
  正本の `SharedExperienceMemory.record(store, Kind, workKey, eventId, summary, detail, importance, confidence, userShared, now, List.of())` と
  `SharedExperienceMemory.recall(store, query, "", now, limit)` を呼ぶ。検索カウンタ更新は正本 `recall` 内で行われるため重複更新を削除。
- 観測→`Kind` の対応（`Phase17Coordinator.canonicalKind`）: X 投稿 / ニュース・ブログ / 技術記事 → `WEB_FINDING`、
  YouTube/動画 → `WATCHED_VIDEO`、アニメ → `WATCHED_ANIME`、勉強・読書 → `READING`、ゲーム実況 → `GAME_STREAM`、
  利用者発話 → `CONVERSATION`。`looksLikeExplanation` は発話抑止用のローカル判定として Phase17Coordinator に残置。
- テストは正本 API に合わせて更新（`[Web]` 本文接頭辞、`shared:web:obs_*` イベントキー、`Recalled.memory()` 参照）。

## 4. 検証（この統合ブランチ上で実行）

- `./gradlew :app:testDebugUnitTest`（JVM）: **149 suites / 801 tests / 0 failures / 0 errors**（#27 単体時 144/775、#28・#25 分のテストを加算）。
  - 内訳の一部: `Phase17PureIntegrationTest` 17、`Phase17ExperienceReplayTest` 1、`Phase18SearchLogicTest` 3、既存 Phase16/18 JVM テスト。
- `./gradlew :app:compileDebugAndroidTestJavaWithJavac`: 成功（instrumentation テストはローカルでは未実行）。
- **CI 初回 android-tests の回帰と修正**: `ScreenObservationTest.autonomousEngineReactsOnTheDeviceWithoutAModel`
  （既定設定の保持契約: 画面テキストを保存しない）が失敗。原因は本番コードではなく、`Phase17DeviceTest` /
  `Phase17SoakDeviceTest` がプロセス共有の `muse` SharedPreferences に `narrativeMemory=true` / `history=true` 等を
  書き込み、テスト終了時に復元していなかったこと（後続テストへ漏洩）。両テストで全 SharedPreferences を
  スナップショット/復元するよう修正した（既定保持契約・本番コードは不変）。
- 実機・エミュレータ、有料 API、人間評価: **未実施**（既定 OFF/LEGACY、品質凍結継続）。
- Phase 19（YouTube・X・Web 画面理解の製品統合、別 worktree `integration/phase19-social-web-understanding`）:
  本ブランチには未取り込み。本ブランチは `Store` v6 / `UnifiedMemoryLedger` 互換 API（`putDerived` 等）を維持しているため、
  Phase 19 側の `SocialWebExperienceBridge` はそのまま正本メモリへ接続できる。

## 5. 残課題

- #25 のブランチ自体は本統合で置き換え（superseded）。PR #25 はクローズ、または本ブランチへの参照で整理するのが妥当。
- #27 は本ブランチに取り込み済みのため、#28 と本ブランチのマージ順（#28 → 本ブランチ）で競合は生じない。
- Phase 17 の文書（`AUTONOMOUS_REFLECTION_REPORT.md` 等）の一部数値は #25 ブランチ時点の実行結果であり、本統合ブランチでの
  再計測は JVM テスト範囲のみ。対外・リリース判断には実機再評価が必要。

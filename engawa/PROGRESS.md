# Phase 16 進捗（`feature/phase16-memory-reliability`）

- 基点: `main` @ `0aef4e9a86efe85d05f08396be54f376dc359e9d`
- 参照: Issue #21 / CI `50588679530` / Phase 15 `a30a2b8` / 研究 `83cbfe0`, `fa72c5b`, `96346db`, `23bd0be` / `d91009e` Stage3
- 制約: CPU のみ、GPU 0、有料 API 0、個人/Astra 封印データ 0、新規通常ユーザー設定 0、`LEGACY` 既定 / `DISTILLED` 未解禁、main・他ブランチ・他 worktree 未変更

## Phase 0: 既存実装監査 [完了]
- `PHASE16_MEMORY_RELIABILITY_REPORT.md` §2 に A/B/C 分類。
- Store/CompanionMemory/NarrativeMemory/NarrativeRecall/MemoryArchive/TruthMaintenanceLayer/PrivacySanitizer/deletion_state/clearEpoch/SQLite 索引/Stage3 を監査。
- 501 件問題の原因（`Store.rows/related` の最新 500 行上限）と v6 の必要性を確認。参照研究は読み取りのみ。

## Phase 1: Android 回帰 5 件の完全修正 [完了]
- Issue #21 の 5 失敗を専用 AVD `EngawaP7` で再現（修正前 7 passed / 5 failed）。
- 原因 1: Phase 15 で `CompanionMemory` の日本語 2 箇所が `?` に破損。
- 原因 2: `PrivacySanitizer` の My Number 判定が日本語直後の 12 桁 `System.nanoTime()` を誤検出し、`Store.write` の AI 行拒否・`importMemories` の redact を引き起こした。
- 修正: 文字列復元、Unicode トークン境界、合成陰性ベクター 2 件追加、JVM 回帰テスト追加。
- 修正後: 対象 3 クラス 12/12 PASS。テスト削除・スキップ・期待値変更なし。証拠 `phase16_evidence/regression_{before,after}.log`。
- `ANDROID_REGRESSION_FIX_REPORT.md` 作成。

## Phase 2: 削除基盤・schema v6 [完了]
- `Store.VERSION=6`。`entries` に `work_key`/`event_key`/`source_ids`/`pinned`/`archived`/retrieval 統計/`deletion_generation` 追加。
- `derived_memories` / `derived_sources` 逆辺、`deletion_tombstones`（ID + hash16 のみ）、検索索引テーブル、関連インデックス追加。
- `Store.addDetailed` / `addDerived(expectedGeneration,...)` / `derivedMemories` / `deleteDerived` / `deleteDerivedBySources` / `deleteWorkEntries` / `withdrawNarrativeConsent` / `clearAll` を世代・閉包・墓標付きに拡張。
- `Store.onOpen` の冪等補修、起動時 `recoverPendingFullWipe` / `recoverPendingStoreMutations` / `recoverPendingConsentWithdrawals`。
- 移行失敗はトランザクションでロールバックし v5 データ無傷を端末テストで確認。
- `SCHEMA_MIGRATION_REPORT.md` / `DELETION_PROPAGATION_REPORT.md` 作成。Phase16MemorySchemaDeviceTest **8/8 PASS**（v3=0.5.1 相当 DB 移行を追加）。

## Phase 3: 記憶検索の改善 [完了]
- `MemorySearchIndex`（postings + stats + docs + meta、term 上限 256、候補 2000、選択的ターム）と `SqliteMemorySearch`（BM25 + フィルタ + 軽量線形 reranker）を実装。
- `Store.related` / `Store.like` / `CompanionMemory.legacyPrompt` / `legacySearch` を新索引へ接続。旧 500 行上限を解消。
- `Rules.tokens` の正規表現再コンパイルを静的 Pattern 化。
- 専用 Android 15 エミュレーターで 1k / 10k / 100k / 300k を計測。100k p95 7.1–9.5ms、300k p95 7.0–11.2ms（フィルタ付き postings、合成、候補 2000）、recall@10=1.0、未知語棄権、削除復活 0。旧 rows500 は recall 0（501 件問題を再現）。
- `MEMORY_SEARCH_BENCHMARK.csv`（24 行）と証拠 JSON を作成。

## Phase 4: 記憶の整理と忘却 [完了]
- `MemoryRetention`（CURRENT/LRU/FIXED_TTL/ADAPTIVE/HIERARCHICAL）と `Store.applyRetention` / `noteRetrievals` / `setPinned` を実装。自動忘却は `archived=1` のみ、明示削除は別。
- `Phase16RetentionSimulationTest` で 30/90/365/1095 日 × 5 seed × 5 方式 = 100 runs。
- 結果: LRU/TTL は 1095 日重要 recall 0.0734/0.0275 で不採用。ADAPTIVE 1.0000 を既定、HIERARCHICAL 1.0000（容量 200、ダイジェスト 5 件、medium 0.25）を容量上限時のオプション採用。ピン損失 0・復活 0。
- `MODEL_COMPARISON.csv`（20 行）、`MEMORY_FORGETTING_EVALUATION.md`、`tools/phase16/build_model_comparison.py` 作成。

## Phase 5: 将来認知機能との接続契約 [完了]
- `COGNITIVE_MEMORY_INTEGRATION_HANDOFF.md` に安定 `work_key`/`source_ids`（entry/derived/event/work）、`derived_memories` 行契約、書き込み/読み出し/削除 API、8 機能（ゲーム履歴・内輪ネタ・ユーモア・予想答え合わせ・自発考察・キャラ嗜好・長期感情・関係性）の接続先と削除フックを明文化。
- 他セッションのユーモア/知覚モデル・研究モデルは未統合。実将来機能の UI/生成器も未実装であることを明記。

## Phase 6: 検証 [結果を下記に確定]
- JVM: **125 classes / 650 tests / 0 failures / 0 errors / 0 skipped**（既存 645 維持 + 新規 5）。
- 回帰 3 クラス: 修正前 7 passed/5 failed → 修正後 12 passed/0 failed。
- 専用 Android 15 エミュレーター（EngawaP7 / `emulator-5554`）:
  - Phase16MemorySchemaDeviceTest **8/8 PASS**（v3=0.5.1 相当 DB 移行を含む）
  - Phase16DeletionRestartDeviceTest **Phase 1 crash → Phase 2 OK (1 test)**
  - Phase15DeletionRestartDeviceTest **Phase 1 crash → Phase 2 OK (1 test)**
  - 旧 rows500 問題の回帰確認: `NarrativeTest` の長尾 like が `found=30/30`（p50 1.37ms / p95 3.12ms、20k 行）
  - 全端末テスト結果: 最終 production/test APK で **OK (88 tests)**（266.220s、`phase16_evidence/final_full_device_suite.log`）
- 既存プライバシー監査プローブ（Phase15 適応版）: **12/12 PASS**（`phase16_evidence/privacy_probes_summary.json`、実行コミット `fca78b5`）。
- ランタイム信頼性・リプレイ: **28 tests / 0 failures、25/25 fault probes PASS**（`phase16_evidence/runtime_replay_summary.json`、24h/72h 仮想含む、実行コミット `fca78b5`）。
- **実 0.5.1-preview 更新試験**: 公式 `ci/check-upgrade.sh` の 6 検査を既存の 0.5.1-preview APK/old test APK と専用エミュレーターで実行し **全 PASS**（別キー拒否×2、同一キー更新、force-stop 後の persona 一致、新規インストール+JSON インポートの重複なし）。`phase16_evidence/upgrade_from_051_check.log`。
- `lintDebug`: **0 errors / 40 warnings**（`phase16_evidence/lint_debug.txt`）。
- APK: Debug 110,736,566 B / SHA-256 `d82e02ef…3411a`、Test 2,301,006 B / SHA-256 `32e4dfb5…a1663`。`assembleDebug` / `assembleDebugAndroidTest` 成功。
- 有料 API **0 回**、GPU **0**、人間評価 **0 名**。物理端末未接続のため実機検証は未実施と記録。

## 実装コミット・最終更新

- `9676f28` Phase 16 implementation: fixes + schema v6 + search + retention + tests
- `d539733` work delete compatibility fix
- `fca78b5` final code/evidence/deliverables commit (JVM 650, device 88, lint 0 errors, 0.5.1 upgrade check 6/6, privacy probes 12/12, runtime 28/28 / 25 fault on this commit, 100k/300k search benchmark, retention simulation)
- 後続: 最終メタデータ更新コミット（本ファイル/`RESEARCH_STATE.json`/レポートのコミット記録更新）。最終 HEAD は git log / remote branch を参照。

## Phase 17: Shared Experience & Personality Integration [???????]

- ????: `integration/phase17-shared-experience`??? worktree???? `main` `11cde2a`?Phase 16 ???? PR #24???????Phase 17 ???????????`main` ??????????????????
- Phase 0 ???????: Phase 17 ????????`JapaneseHumor`, `InsideJokeStateMachine`, `StructuredReflection`, `SpeechArbitration`, `Phase17Budget`, `TinyHumorJudge`?????`Phase17Coordinator` ? PR #24 ????????????????`UnifiedMemoryLedger` / `StructuredReflectionLedger` ?? `Store` ?? schema v6 SQLite?`derived_memories` / `derived_sources` / `deletion_tombstones`?????????? JSON ???? JVM ?????????????????
- Phase 1: `SharedExperienceMemory`?8 ????Phase16 `Store.addDetailed`/`searchMemories`?????????????????????? DB ????
- Phase 2: `ReflectionIntegration` + `StructuredReflectionLedger` + `CognitiveCompanion`?TruthMaintenanceLayer / NarrativeUnderstanding / OccAppraisal?+ `WorldModelSession` + `ReflectionTiming`???????????????fact/inference/hypothesis????/??????????/????/????????`reflection_record` / `reflection` ???????????
- Phase 3: `PersonalityEvolution`??? 6??? 10???? 5 ????? ?0.06/???? ?0.30??? ?0.04???????? userPreferences ???????????`UnifiedMemoryLedger.putDerived("character_event", ...)`??????????
- Phase 4: `UnifiedHumorPolicy` + `HumorIntegration` + `HumorStateStore` + `TinyHumorModel`??? Stage 12 ????????????????A/B/C/D ??????????? API 0??`HumorIntegration.mergeState` / `decideMerged` / `recordUseAndId` ?????coordinator ? tiny model ???? `hr` ? `UnifiedExperienceController.StepInput.humorResult(hr)` ????
- Phase 5: ????? `HumorStateStore` ????????candidate/forming/mature/saturated/dormant/rediscovered/rejected/deleted?14 ????????30 ??? 4 ?????21 ???????????????????????`Phase17Coordinator` ????? `HumorIntegration.recordUseAndId` ????
- Phase 6: `UnifiedExperienceController` + `SpontaneousEmbodiedRouter` + `UnifiedPerceptionRouter`?`SPEAK | SILENT_EMBODIED | IGNORE` ? 6 ????????????????????? 53 ??? ID?LEGACY ?? + debug SHADOW + ?? opt-in `phase17Mode=on` + `phase17ExplicitOptIn=true`?release ??? LEGACY?escalation ????? API 0??
- Phase 7: `UnifiedBudgetGuard` / `UnifiedEscalationRouter`?deepseek-flash?? 500 ??60h???/?????/??/??/FX/20% ?????? worst 0.47196 ?/??17 ?/?=1020 ?/?=481.40 ???? 1059 ???Phase 17 ???? API ???? 0 ??
- Phase 8: `Phase17ExperienceReplayTest` 9 ???? ? 7 = 63 ?????? 52??? 11??A-E ??????????????????? LLM ??????????????`EXPERIENCE_COMPARISON.md` / `JAPANESE_CONVERSATION_EXAMPLES.md` / `phase17_evidence/experience_pairs.csv`?
- CI ????: `Phase17DeviceTest` / `Phase17SoakDeviceTest` ??? SharedPreferences ??????????????? prefs ?? `narrativeMemory`/`history` ??????`Phase17DeviceTest.defaultRetentionNeverPersistsScreenTextWithoutConsent` ????`ScreenObservationTest.autonomousEngineReactsOnTheDeviceWithoutAModel` ??????????? fixture ???? PASS?
- Phase 9 ??:
{{VERIFY_BULLETS}}
- ??: CPU ???GPU 0??? API 0???/Astra ??? 0??????? 0?`main` ?????????/worktree/??????????????????????Colab Social & Web Understanding?Antigravity ????????
- ???: `PHASE17_INTEGRATION_REPORT.md`, `MASTER_INTEGRATION_MATRIX.csv`, `ACTIVE_EXECUTION_PATHS.md`, `SHARED_MEMORY_REPORT.md`, `AUTONOMOUS_REFLECTION_REPORT.md`, `PERSONALITY_EVOLUTION_REPORT.md`, `HUMOR_INTEGRATION_REPORT.md`, `INSIDE_JOKE_REPORT.md`, `SPEECH_AND_EMBODIED_REPORT.md`, `EXPERIENCE_COMPARISON.md`, `JAPANESE_CONVERSATION_EXAMPLES.md`, `API_BUDGET_REPORT.md`, `REGRESSION_REPORT.md`, `FAILURE_CASES.json`, `REPRODUCE.md`, `PROGRESS.md`, `RESEARCH_STATE.json`, ?? README ???`tools/phase17/build_phase17_reports.py`?`phase17_evidence/`?
- ????: ??????????????????? `main` `11cde2a` ?????? Phase 17 ?????? `27e64b6` / `c991bae` / `f627f68` / `474acca` ?????????????????????????????????????

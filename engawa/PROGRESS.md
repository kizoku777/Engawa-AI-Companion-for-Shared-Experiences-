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

## Phase 17: Shared Experience & Personality Integration [完了・未マージ]

- ブランチ: `integration/phase17-shared-experience`（独立 worktree）。基点 `origin/main` @ `147f6db` に Phase 15.1 `650a21b` と Phase 16 `1c6428e` を統合（`b6c2e28`, `3ccf448`）。
- Phase 0: 競合 2 件（`PrivacySanitizer` MyNumber 文脈判定 / `CompanionMemory` の ABSTAIN・LEGACY 定数）を両立解決。schema v6・SQLite 索引・保持・削除基盤・既存 652 JVM テスト維持。
- Phase 1: `SharedExperienceMemory`（8 型分類、Phase16 `Store.addDetailed`/`searchMemories`、閲覧≠同意、未知語棄権、想起カウンタ、新規 DB なし）。
- Phase 2: `StructuredReflection` + `CognitiveCompanion`（TruthMaintenanceLayer / NarrativeUnderstanding / OccAppraisal）+ `WorldModelSession` + `ReflectionTiming`。未来証拠拒否・冪等・共起/因果分離・筋書き復唱/一般感想/未来リーク拒否・`reflection` 派生永続化。
- Phase 3: `PersonalityEvolution`（特性 6・嗜好 10・関係性 5 次元、経験 ±0.06/ドリフト ±0.30、圧力 ±0.04、ユーザー発言は userPreferences のみ、不在で劣化なし、event sourcing `character_event`、削除で基準復帰）。
- Phase 4: `JapaneseHumor`（Stage12 UnifiedHumorPolicy の Java 版、既存 Stage12 小型判定モデル `linear_authored@481528d` を `TinyHumorJudge` として統合、統一安全ガード、短いツッコミ/矛盾/誇張/比喩/言葉遊び/軽い皮肉/共有体験/無言ツッコミ、A/B/C/D 戦略のモック比較、追加 API 0）。
- Phase 5: `InsideJokeStateMachine`（candidate/forming/mature/saturated/dormant/rediscovered/rejected/deleted、鮮度、7 日 cooldown、4 回飽和、21 日休止、明示拒否永久、削除復活なし、`inside_joke`/`inside_joke_rejection` 派生）。
- Phase 6: `SpeechArbitration`（6 チャネル、動画解説/利用者発話/集中/緊迫/深刻/静かで抑制、既存 53 アニメ ID、LEGACY 既定 + debug SHADOW + 明示 opt-in `phase17Mode=on` + `phase17ExplicitOptIn=true`、release は常に LEGACY）。
- Phase 7: `Phase17Budget`（deepseek-flash、月 500 円・60h、画像/キャッシュ/出力/推論/FX/20% バッファ込み worst 0.47196 円/回、17 回/時=1020 回/月=481.40 円、最大 1059 回）。有料 API 0 回。
- Phase 8: `Phase17ExperienceReplayTest` 9 シナリオ × 7 = 63 組（改善非空 52、沈黙 11）、A-E モード比較。全出力は決定論的モックで実 LLM 出力・人間評価と明確に分離。`EXPERIENCE_COMPARISON.md` / `JAPANESE_CONVERSATION_EXAMPLES.md` / `phase17_evidence/experience_pairs.csv`。
- Phase 9 検証:
  - JVM: **127 classes / 670 tests / 0 failures / 0 errors / 0 skipped**（既存 652 + 新規 18）。
  - 専用 Android 15 エミュレーター AVD `EngawaP17`（`emulator-5596`）全端末テスト **OK (97 tests)**、283.106s。`Phase17DeviceTest` 6/6 PASS。
  - Phase16 schema/migration **8/8 PASS**。Phase17 kill/restart Phase 1 crash → Phase 2 **OK (1 test)**。Phase16 kill/restart 再実行 **OK (1 test)**。
  - Privacy probes **12/12 PASS**、Runtime replay **28 tests / 25/25 fault probes PASS**（実行コミット `f627f68`）。
  - `lintDebug` **0 errors / 40 warnings**、`assembleDebug` / `assembleDebugAndroidTest` / `compileReleaseJavaWithJavac` 成功。
  - Debug APK 111,101,594 B / SHA-256 `a6239edabbb2c2c8881c194b1c2e21c95326bea5476b34965685a36f0527f093`、Test APK 2,395,034 B / SHA-256 `a0f60135a8faf1ff43f13c2a1afb9995608ab44285f2298f6b507fcd98686d97`。
  - 31 分 soak: **OK (1 test)**、1861.9 秒、entries=9・derived=63・DB=144 KB・unknownHits=0（`phase17_evidence/phase17_soak.log` / `soak_summary.json`）。
- 制約: CPU のみ・GPU 0・有料 API 0・個人/Astra データ 0・新規通常設定 0・`main` 未変更・他ブランチ/worktree/他セッションのエミュレーター未変更。依存先（Colab Social & Web Understanding、Antigravity 修正）は未統合。
- 成果物: `PHASE17_INTEGRATION_REPORT.md`, `MASTER_INTEGRATION_MATRIX.csv`, `ACTIVE_EXECUTION_PATHS.md`, `SHARED_MEMORY_REPORT.md`, `AUTONOMOUS_REFLECTION_REPORT.md`, `PERSONALITY_EVOLUTION_REPORT.md`, `HUMOR_INTEGRATION_REPORT.md`, `INSIDE_JOKE_REPORT.md`, `SPEECH_AND_EMBODIED_REPORT.md`, `EXPERIENCE_COMPARISON.md`, `JAPANESE_CONVERSATION_EXAMPLES.md`, `API_BUDGET_REPORT.md`, `REGRESSION_REPORT.md`, `FAILURE_CASES.JSON`, `REPRODUCE.md`, `PROGRESS.md`, `RESEARCH_STATE.json`, 日英 README 更新、`tools/phase17/build_phase17_reports.py`、`phase17_evidence/`。
- コミット: `27e64b6`（実装）、`c991bae`（アービトレーション調整）、`f627f68`（Stage12 小型判定モデル統合）、`474acca`（soak 未知語クエリ修正・androidTest のみ）。文書・証跡コミット: `2db6af4`（初回成果物）、`bd5c0a7`（README/PROGRESS 修正・soak 初回記録）、`a95d57a`（31 分 soak 結果・最終証跡）。未マージ・未公開・停止状態（追加研究は自動開始しない）。

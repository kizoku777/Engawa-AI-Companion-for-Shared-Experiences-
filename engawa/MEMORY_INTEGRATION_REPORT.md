# Memory Integration Report — Phase 2

対象: `integration/unified-engawa-experience` / 基点 `147f6db` + Phase 1 fix `3af672f`
既定: 新規 `unifiedMemory` 機能は **OFF**。無効時も下記の安全修正（候補上限・削除連鎖・tombstone・出典欠落）の安全側契約は維持する。

## 1. 参照研究と採否

| ソース | 固定コミット | 確認した資料 | 採否 |
|---|---|---|---|
| Phase 11 Episodic Memory (Stage 2) | `research/episodic-memory-stage2` = `785f42f` / `episodic-memory-relationship` = `49727d0` | 既存 `EpisodicMemoryEngine` / `AndroidSqliteStore` / `LegacyMemoryMigrator` / `LightweightReranker` / `GroundingVerifier` | 既存エンジンと reranker を再利用。新規 embedding/大型 reranker は不採用 |
| Personality Shared Memory Lab (CPU) | `research/personality-shared-memory-lab` = `83cbfe0` | `ANDROID_INTEGRATION_HANDOFF.md`, `MEMORY_CONSOLIDATION_REPORT.md`, `FORGETTING_MODEL_REPORT.md`, Java `MemoryCard`/`ForgettingPolicy`/`DeletionGuard` 候補 | 設計を純 Java の `MemoryLedger` へ選択移植（階層・source_ids・適応忘却メタデータ・L6・内輪ネタ派生・tombstone）。Python 研究コード・小型モデルは非同梱 |
| Personality Shared Memory Lab (GPU / CPU pilot) | `research/personality-shared-memory-gpu-lab` = `fa72c5b` | `FINAL_REPORT.md`, `MEMORY_RETRIEVAL_REPORT.md`, `FORGETTING_MODEL_REPORT.md`, `LICENSE_AUDIT.md` | 小型 reranker/embedding は parity・CPU 予算・ライセンス課題のため不採用。設計上の論点のみ採用 |
| Astra Phase 15 Independent Review | `research/astra-phase15-independent-review` = `96346db` | `ADOPTION_MATRIX.csv`, `MEMORY_ADOPTION_MATRIX.csv`, `MEMORY_INDEPENDENT_EVALUATION.md`, `PHASE15_ARCHITECTURE.md`, `PHASE15_IMPLEMENTATION_PLAN.md` | 指摘された P0（候補500上限・削除済み復活・要約出典欠落）を修正。`second emotion engine`/`reranker`/`reflection selector`/大型教師は不採用 |
| Phase 15 Deletion Contract | `a30a2b8` / `PHASE15_MEMORY_DELETION_CONTRACT.md` | `Store` v5 `deletion_state` / `clearEpoch` / `narrativeConsentEpoch` / `MemoryArchive` tombstones | 契約を維持し、既存 `narrative` テーブルの JSON 行で拡張（schema v5 のまま、v6 化なし） |

## 2. 実装内容

### 2.1 `MemoryLedger`（新規、`dev.muse.plus`）

- **保存先:** 既存 `narrative` テーブルのみ（`unified:memory:ledger`, `unified:memory:tombstones`）。新規 DB・テーブル・schema v6 なし。
- **派生記憶:** `shared_digest`（共有体験要約）、`inside_joke`（内輪ネタ）、`character_opinion`、`preference`、`reflection` は必須フィールド `source_ids`、`citations`、`work_key`、`generation` を持つ。供給源が空・削除済み・無効・tombstone 済みなら**生成を拒否**し、ロード/検索時に死んだ供給源を持つ派生を自動削除する。
- **出典表示:** 派生記憶はプロンプトで `#D… [出典: #12, #15]` のように必ず出典を表示。要約の citation は entry ID 昇順で決定的。
- **tombstone:** scope（entry / work / derived / consent 等）、target ID、16-hex 正規化本文 SHA-256、generation、削除時刻、理由、work_key のみ保存。**生の削除本文は保存しない**。最大 4096 件に制限。
- **階層と保持:** L0–L6 の層番号をメタデータで管理。L6 pin（`pinned=true`）は自動忘却・要約アーカイブから保護。ただし明示削除・work 削除・全消去・同意撤回は pin でも削除する。
- **適応的忘却:** entry メタデータに対して power-law 時間減衰 + 重要度 + 感情価 + 信頼度 + 有界再想起 + 重要度 80 以上保護 + pin 保護で `archived` を判定。**メタデータのみ**をアーカイブし、元記憶やユーザーデータを削除しない（既定 OFF の `unifiedMemory` 配下で利用）。
- **再想起の扱い:** `touchRetrieval` は回数と最終想起時刻のみ更新し、confidence を変更しない（Astra の exposure feedback loop 指摘に対応）。
- **統合要約:** `consolidate` は 2 件以上の live source から `shared_digest` を作成し、旧要約を retire。`refreshDerivedLedger` は `作品指定「…」` でタグ付けされた記憶だけを対象にする。

### 2.2 Store / 検索 / プロンプト統合

- **候補500件上限の解消:** `Store.related()` は `rows("memory", 500)` をやめ、`allMemoryRows()` で最大 10,000 行を 500 件ずつ keyset ページングして全件をランキングする。最新 500 件より古い記憶・重要記憶も候補になる（`UnifiedStoreDeviceTest.relatedFindsOldMemoryBeyondTheLatest500Candidates` で 560 件超を検証）。
- **削除連鎖:** `Store.delete(id)` は Phase 15 の durable marker コミット後に `MemoryLedger.deleteEntry`（ID + hash tombstone、派生削除、メタ削除）を実行。`deleteWorkEntries(title, workKey)` はタグ付き entry 削除 + `MemoryLedger.deleteWork`（work tombstone、派生・メタ削除）+ 既存 `WorldModelSession` / `AutonomyHost` / `EventTimeline` / `KnowledgeGateway` / `AdaptiveProfile` 連鎖を維持。
- **起動時回復:** `Store` コンストラクタで Phase 15 の `entry_wipe` / `consent_withdraw` 回復後に `MemoryLedger.reconcileFrom` が未完了の entry/work 削除 marker を tombstone へ取り込む。
- **全消去・同意撤回:** `clearAll` は narrative 削除後に ledger をクリア。`withdrawNarrativeConsent` / 起動時回復は `unified:memory:ledger`・`unified:memory:tombstones`・`unified:humor:state`・`unified:cognition:*` を削除し、台帳をクリアする。
- **インポート復活防止（オプトイン）:** `unifiedMemory` 有効時、`Store.importMemories` は正規化本文 hash が tombstone にある行をスキップする。`unifiedMemory` 無効時は Phase 15 の既存バックアップ復元挙動（既存 `StoreTest` が期待する削除→インポート復元）を維持する。
- **編集時:** `Store.edit` は編集前の派生要約を無効化し（live source は tombstone 化しない）、メタデータを更新する。
- **プロンプト:** `CompanionMemory.promptContext` は `unifiedMemory` 有効時のみ `store.refreshDerivedLedger(work, now)` と `MemoryLedger.promptContext` を既存検索結果に追記する。既存 `memorySearchMode=legacy` 既定、episodic/shadow 切替、`GroundingVerifier` の棄権メッセージは不変。
- **StoryGraph 要約の出典:** `NarrativeRecall.Item` に任意の `sources` を追加。`NarrativeMemory.indexWork` は digest の元イベント ID を recall item ID に変換して保持し、`render()` が `[出典: #…]` を付与する。`forgetEvent` は digest を再構築するため削除済みテキストが要約に残らない。階層 digest の検索は既存 `NarrativeRecall.Options.hierarchy` が true のときのみ有効（既定 false は既存研究の ablation 通り）。

### 2.3 既存 reranker との関係

- 既定検索の `LightweightReranker`（`stage2_reranker_weights.json`、Stage 2 由来）と `EpisodicMemoryEngine` の grounding / abstention はそのまま利用する。新規 reranker 重みは追加していない。GPU 版の int8/float parity 問題（Astra 指摘）と CPU 予算のため、研究ラボの reranker モデルは同梱しない。

## 3. 解消した独立監査指摘

| 指摘 | 修正 | 検証 |
|---|---|---|
| 候補 500 件上限（`Store.related` が最新 500 件のみ） | `allMemoryRows()` 全件 keyset 走査（最大 10,000） | JVM `UnifiedMemoryIntegrationTest` / Android `UnifiedStoreDeviceTest` |
| 削除済み記憶の復活（派生要約・内輪ネタ・再インポート） | `MemoryLedger` tombstone + 派生 cascade + pending marker 取込 + opt-in hash import guard + `clearAll`/同意撤回クリア | JVM 削除→reload テスト、Android tombstone インポート・work 削除テスト |
| 要約の出典欠落 / summary string hit | `source_ids` 必須、citation 表示、StoryGraph digest の source recall item と `[出典: #…]`、削除時 rebuild | JVM `derivedSummaryRequiresLiveSourcesAndCarriesCitations`, `storyDigestHasCitationsAndDeletionRemovesSourceFromSummary` |
| 露出フィードバックループ（想起回数で confidence 上昇） | `touchRetrieval` は回数のみ、confidence 不変 | JVM retention テスト |
| 重要記憶消失（pin/重要度） | L6 pin + 重要度 80 以上 + 高重要度保持、メタデータのみアーカイブ | JVM `pinnedAndImportantMemoriesAreRetainedWhileLowValueIsArchived` |
| 2つ目の感情エンジン | `OccAppraisal` を継続利用し、Phase 3 では永続化・減衰のみ追加 | `UnifiedCognitionIntegrationTest.emotionAfterglowDecaysWithHalfLifeAndReachesConversation` |

## 4. 残存不具合・未検証・境界

1. **意味的言い換え削除:** 削除 tombstone は ID・本文 hash・派生 ID・ラベル/別名まで。未知の言い換えや意味的類似による復活は完全保証しない（研究ラボも同様の限界を明記）。
2. **schema v6 相当の正規列:** DB の既存 `entries` テーブルに `work_key` / `source_ids` 列は追加していない（品質凍結中の schema v6 禁止を遵守し、`narrative` JSON 台帳で管理）。既存行のうち `作品指定「…」` 形式でない共有体験は work 自動分類されない。
3. **実機性能:** 10,000 行走査の実機 SQLite 性能、PSS、電池は未測定。エミュレーターの `UnifiedStoreDeviceTest` と JVM テストのみ。
4. **既定の検索バックエンド:** `memorySearchMode=legacy` のまま。episodic 検索・新台帳の本格評価には実データと SHADOW 評価が必要。
5. **研究モデル:** Personality Lab の Python 実装・GPU 版モデル・reranker 重み・埋め込みモデルは同梱していない（監査指摘の再現性・ライセンス・容量理由）。

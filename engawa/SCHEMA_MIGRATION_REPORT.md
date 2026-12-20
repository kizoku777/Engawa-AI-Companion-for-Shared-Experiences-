# Phase 16 Schema v6 移行レポート

- **ブランチ:** `feature/phase16-memory-reliability`
- **Store schema:** v5（Phase 15）→ **v6**
- **新規 DB:** `Store.onCreate` が v6 テーブル・列・索引を一括作成。
- **既存 DB:** `onUpgrade`（v1〜v5 → v6）を SQLiteOpenHelper のトランザクション内で実行。失敗時は例外を投げ、DDL・バックフィルをロールバックする。
- **実装:** `engawa/app/src/main/java/dev/muse/plus/Store.java`, `MemorySearchIndex.java`, `MemoryKeys.java`
- **テスト:** `Phase16MemorySchemaDeviceTest`（Android 15 専用エミュレーター **8/8 PASS**）

## 1. 必要性の監査（Phase 0）

Phase 15 の `PHASE15_MEMORY_DELETION_CONTRACT.md` は、将来の階層記憶・内輪ネタ・考察・嗜好・関係性に向けて以下を要求していた:

1. 原記憶と派生レコードの安定した `source_ids` と `deletion_generation`
2. 作品単位の安定した `work_key`（題名部分一致だけに依存しない）
3. 削除墓標（本文を保持せず ID と 16-hex テキストハッシュのみ）と起動回復
4. 要約・索引・キャッシュの無効化、ピン留めでも明示削除可能
5. 遅延ライターの世代フェンス

v5 の実装（`deletion_state` の世代・マーカー、`Store.narrative()` のエポック、`CompanionMemory` のワーカー隔離、`MemoryArchive` の tombstone）は **A（再利用）** として維持した。一方、以下は v5 では未実装で、新規テーブル/列が必要だった:

| 項目 | v5 の状態 | v6 の対応 |
| --- | --- | --- |
| `entries.work_key` | なし（題名タグの文字列一致のみ） | 安定キー列 + 索引 + タグからのバックフィル |
| `entries.source_ids` / `event_key` | なし | JSON 配列 + イベントキー列 |
| `entries.pinned` / `archived` / retrieval 統計 | なし | 明示ピン保護、自動忘却の論理アーカイブ、再想起カウンタ |
| 派生レコードと逆辺 | なし | `derived_memories` + `derived_sources`（推移閉包） |
| 永続墓標 | 削除マーカーのみ | `deletion_tombstones`（ID + hash16 のみ） |
| 原記憶と派生の世代 | なし | `deletion_generation` / `generation` |
| >500 件検索の候補脱落 | `Store.related` が最新 500 行のみ | `memory_search_*` の永続転置索引 |
| 移行失敗時の保護 | 既存 DDL は最小限 | 全 DDL/バックフィルをトランザクション化し失敗時ロールバック |

## 2. v6 スキーマ差分

### 2.1 `entries` に追加した列（すべて既存行は安全な既定値）

```sql
work_key            TEXT    NOT NULL DEFAULT ''
event_key           TEXT    NOT NULL DEFAULT ''
source_ids          TEXT    NOT NULL DEFAULT '[]'
pinned              INTEGER NOT NULL DEFAULT 0
archived            INTEGER NOT NULL DEFAULT 0
retrieval_count     INTEGER NOT NULL DEFAULT 0
last_retrieved_at   INTEGER NOT NULL DEFAULT 0
deletion_generation INTEGER NOT NULL DEFAULT 0
```

追加索引: `idx_entries_work_key(work_key)`、`idx_entries_event_key(event_key)`、`idx_entries_updated(updated)`、`idx_entries_kind_updated(kind, updated)`。

### 2.2 新規テーブル

```sql
CREATE TABLE derived_memories (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  kind TEXT NOT NULL, scope TEXT NOT NULL DEFAULT 'memory',
  work_key TEXT NOT NULL DEFAULT '', source_ids TEXT NOT NULL,
  generation INTEGER NOT NULL, text TEXT NOT NULL DEFAULT '',
  data TEXT NOT NULL DEFAULT '{}', created_at INTEGER NOT NULL,
  updated_at INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'active');

CREATE TABLE derived_sources (
  source_id TEXT NOT NULL, derived_id INTEGER NOT NULL,
  PRIMARY KEY(source_id, derived_id)) WITHOUT ROWID;
CREATE INDEX idx_derived_sources_derived ON derived_sources(derived_id);

CREATE TABLE deletion_tombstones (
  generation INTEGER NOT NULL, scope TEXT NOT NULL, target_id TEXT NOT NULL,
  text_hash16 TEXT NOT NULL DEFAULT '', deleted_at INTEGER NOT NULL,
  reason TEXT NOT NULL, PRIMARY KEY(generation, scope, target_id)) WITHOUT ROWID;
CREATE INDEX idx_deletion_tombstones_target ON deletion_tombstones(scope, target_id);
CREATE INDEX idx_deletion_tombstones_hash   ON deletion_tombstones(text_hash16);
```

`deletion_state`（v5）はそのまま維持し、`generation` を単調増加させる。`episode_wipe_pending` / `work_delete:<gen>` / `entry_delete:<gen>` / `consent_withdraw:<gen>` に加え、派生単体削除・外部 source 削除のマーカーを同じ表に保存する。

### 2.3 検索索引テーブル（同一 `muse.db`、別 DB なし）

```sql
CREATE TABLE memory_search_docs (
  entry_id INTEGER PRIMARY KEY, length INTEGER NOT NULL);
CREATE TABLE memory_search_postings (
  term TEXT NOT NULL, entry_id INTEGER NOT NULL, tf INTEGER NOT NULL,
  PRIMARY KEY(term, entry_id)) WITHOUT ROWID;
CREATE INDEX idx_memory_search_postings_entry ON memory_search_postings(entry_id);
CREATE TABLE memory_search_stats (
  term TEXT PRIMARY KEY, df INTEGER NOT NULL) WITHOUT ROWID;
CREATE TABLE memory_search_meta (
  key TEXT PRIMARY KEY, value TEXT NOT NULL) WITHOUT ROWID;
```

- 形態素解析器や外部ライブラリは追加せず、既存 `MemoryIndex.terms`（日本語 bigram + 漢字 unigram + 欧文語）を再利用。
- `entry_id` は `entries.id` と同一。別途 FTS 仮想テーブルや巨大グラフ DB は作らない。

## 3. 移行手順（`onUpgrade`、v1〜v5 共通）

1. 既存の v1→v2（`confidence`/`disabled` 追加）、v2→v3（`narrative`）、v3→v4（`api_usage`）、v4→v5（`deletion_state`）を順に適用。
2. `oldVersion < 6` で `upgradeToSix(db)`:
   - `PRAGMA table_info(entries)` で列の有無を確認しつつ `ALTER TABLE entries ADD COLUMN ...`（再実行しても安全）。
   - v6 テーブル・索引を作成（`IF NOT EXISTS`）。
   - `deletion_state.generation` を読み取り、既存行の `deletion_generation` を現在世代でバックフィル。
   - `body LIKE '%作品指定「%'` の行だけ Java で `MemoryKeys.workKeyFromTaggedBody` を計算し、明示タグ由来の `work_key` をバックフィル（空白・話数サフィックスを正規化）。
   - 既存の全 memory 行（chat/log/feedback を除く）から `memory_search_docs/postings/stats` を一括構築。
3. 全処理は `SQLiteOpenHelper` のアップグレードトランザクション内。失敗すると例外が伝播し、バージョン・列・データは v5 のままロールバックされる。

### 3.1 起動時の冪等スキーマ補修

`Store.onOpen` は読み取り専用でない DB に対して `ensureV6Tables` を冪等に実行する。これは同一バージョン番号の開発中ビルドで補助索引テーブルが欠けた場合の安全な補修であり、既存行の削除・上書きは行わない（`IF NOT EXISTS` と `INSERT OR IGNORE` のみ）。

## 4. 移行テスト結果（専用 Android 15 エミュレーター）

`Phase16MemorySchemaDeviceTest` **8/8 PASS**:

0. `migratesVersion3DatabaseLikePublished051WithoutLosingData`
   - 公開 0.5.1-preview 相当の schema v3 DB（`entries` + `narrative` のみ、`api_usage`/`deletion_state` なし）を手作りし、v6 へ移行。
   - 本文・重み・narrative 行保持、`work_key` 復元、検索索引バックフィル、`api_usage`/`deletion_state`/派生/検索テーブル作成、0.5.1 JSON 風インポートの重複なしを確認。
1. `migratesV5DatabasePreservingRowsAndBuildsV6Structures`
   - 手作り v5 DB（2 行 + narrative + `deletion_state.generation=7`）を開く。
   - バージョン 6、行数 2、本文・重み・確信度保持、`work_key` タグ復元（`星降るアニメ`）、`deletion_generation=7`、`pinned/archived=0`、`source_ids=[]` を確認。
   - 検索索引がバックフィルされ、`灯台の鍵` の検索・`Store.related` がヒット。全 v6 テーブルと列が存在。
2. `failedMigrationRollsBackAndLeavesLegacyDatabaseReadable`
   - v5 DB に `BEFORE UPDATE ON entries` の `RAISE(ABORT)` トリガーを置いて移行を失敗させる。
   - 例外後、raw SQLite で `PRAGMA user_version=5`、既存 1 行の本文が無傷、`work_key` 列が追加されていないことを確認（破壊なしで安全停止）。
3. `entryDeleteCascadesDerivedClosureAndBlocksStaleWritersAfterRestart`
4. `workDeleteUsesStableKeyAndCascadesWithoutPrefixCollision`
5. `consentWithdrawalAndFullWipeClearDerivedStateAndTombstonesOnlyKeepIds`
6. `searchIndexFindsOldestRowBeyondFiveHundredAndRespectsFiltersAndDeletion`
7. `retentionArchivesSoftlyProtectsPinsAndExplicitDeleteStillWins`

- 既存の v1/v2 移行試験（`StoreTest.versionOneDatabaseUpgradesWithoutLosingMemories`、`NarrativeTest.versionTwoDatabaseGainsTheNarrativeTable`）も PASS。実 0.5.1-preview APK からの更新検査（公式 CI 6 検査）も専用エミュレーターで全 PASS（`phase16_evidence/upgrade_from_051_check.log`）。

## 5. 残課題・制約

- v6 は既存 DB を削除・再作成しない。列追加のみで、既存の `UNIQUE(kind, body, source)` 制約は変更していない。
- 過去の `entries` 行で安定 `work_key` が明示されていなかったものは、タグが無ければ `work_key=''` のまま（推測で別作品へ紐付けない）。タグがある行はバックフィルし、タグ由来と明示キーが異なる場合は `DELETION_PROPAGATION_REPORT.md` の規則で安全に扱う。
- 検索転置索引は本文の最大 256 ユニークターム/文書に制限する（長大文書の末尾は索引されない。候補は最大 2000 件で Java 再順位付け）。
- 実機（Motorola edge 40 等）での移行時間・ストレージ計測は未実施。Android 15 専用エミュレーターでのみ検証した。
- 物理フラッシュ上の暗号学的消去は保証しない（SQLite の `secure_delete`/`VACUUM` と tombstone による論理・通常消去）。

# Phase 16 削除伝播・記憶削除基盤レポート

- **ブランチ:** `feature/phase16-memory-reliability`
- **対象:** 原記憶・作品・同意撤回・全削除から、将来の要約/内輪ネタ/考察/嗜好/関係性を含む派生情報までを復活させない基盤
- **主要実装:** `Store.java`（schema v6, 削除マーカー/墓標/派生 API/回復）、`MemoryKeys.java`、`MemorySearchIndex.java`
- **検証:** `Phase16MemorySchemaDeviceTest` 8/8（v3=0.5.1 相当移行を含む）、Phase 16 kill/restart 専用端末試験 2/2、Phase 15 引き継ぎ kill/restart 試験 2/2、公式 0.5.1-preview 更新検査 6/6、監査プライバシープローブ 12/12、ランタイム障害プローブ 25/25。

## 1. 基本原則

1. **コミット先行:** 削除は SQLite トランザクションで
   - 単調増加 `deletion_state.generation`
   - 対象マーカー（`entry_delete:<gen>` / `work_delete:<gen>` / `consent_withdraw:<gen>` / `derived_delete:<gen>` / `source_delete:<gen>` / `episode_wipe_pending`）
   - `deletion_tombstones` 行
   を先にコミットしてから物理削除する。マーカー保存失敗時は例外を投げ、データを消さない。
2. **墓標に本文を残さない:** `deletion_tombstones` は `(generation, scope, target_id, text_hash16, deleted_at, reason)` のみ。`text_hash16` は `PrivacySanitizer.textHash16`（NFKC 後の空白正規化文字列の SHA-256 先頭 16 hex）。生の記憶本文はマーカー JSON・墓標・例外・ログへ入れない。
3. **安定 ID:** 原記憶は `entry:<id>`、派生は `derived:<id>`、イベントは `event:<id>`、作品は `work:<安定work_key>`。派生レコードは `source_ids` を必須とし、空・不正形式・不明接頭辞・現在生存しない source は `addDerived` が `-1` で拒否する（出典不明の冗談・要約を索引へ入れない）。
4. **推移閉包:** `derived_sources(source_id, derived_id)` の逆辺を BFS し、直接依存だけでなく「要約→内輪ネタ→考察」のような多段派生も一括削除する。循環は訪問済み集合で停止する。
5. **世代フェンス:** `addDerived(expectedGeneration, ...)` は書き込み時点の世代が呼び出し元の捕捉世代と一致しなければ拒否する。遅延ワーカーが削除前に捕捉した世代で書いても復活しない。
6. **ソフト忘却と明示削除の分離:** 自動保持ポリシーは `archived=1`（検索・想起から隠すが行は残る）だけを設定する。利用者の明示 `delete`/`deleteWorkEntries`/`clearAll`/同意撤回は物理削除・墓標・派生閉包を行う。ピン留め（`pinned=1`）は自動アーカイブから保護するが、明示削除は常に可能。

## 2. 操作別の伝播

| 操作 | 永続マーカー/墓標 | 原データ | 派生 | 検索索引・キャッシュ |
| --- | --- | --- | --- | --- |
| 個別記憶 `delete(id)` | `entry_delete:<gen>`、`scope=entry, target=entry:<id>, hash16` | `entries` 行削除 | `entry:<id>` と同一 `work_key` を起点に推移閉包削除。各派生に `scope=derived` 墓標 | `memory_search_postings/docs` から即時削除。`MemoryArchive` tombstone、Diary 由来文、Adaptation/World/Autonomy/KnowledgeGateway の本文フックも実行 |
| 作品削除 `deleteWorkEntries(title, workKey)` | `work_delete:<gen>`（title, workKey, entryIds）、`scope=work` 墓標 + 各 entry 墓標 | 安定 `work_key` 一致行 + 完全タグ一致行を削除 | `entry:<id>`、`work:<key>`、同一 `work_key` の派生を推移閉包削除 | postings 削除、Diary/Adaptation/Knowledge/World/Autonomy/EventTimeline に title と workKey を渡して無効化 |
| 同意撤回 `withdrawNarrativeConsent()` | `consent_withdraw:<gen>`、`scope=consent, target=narrativeMemory` | `narrative` の `work:*` / `bond` / `predictions` / `world:v1` を削除 | `scope='narrativeMemory'` の派生と逆辺依存を削除 | narrative ハンドルの `narrativeConsentEpoch` を進め、古いハンドルの write/delete を拒否。無関係な diary 等は残す |
| 全削除 `clearAll()` | `episode_wipe_pending=<gen>`、`scope=full_wipe, target=all`、既存マーカーを一括消去 | `entries`/`narrative`/`api_usage` を削除し `VACUUM` | `derived_memories`/`derived_sources` を全削除 | 検索4テーブルを削除し `VACUUM`、`clearEpoch` を進め、Episodic DB を同期消去。`deletion_tombstones` は full_wipe 1 行のみ再記録 |
| 派生単体削除 `deleteDerived(id)` | `derived_delete:<gen>` + 墓標 | — | 指定派生 + 逆辺依存を削除 | 関連キャッシュなし |
| 外部 source 削除 `deleteDerivedBySources(ids)` | `source_delete:<gen>` + 各 source 墓標 | — | source を参照する派生 + 推移閉包を削除 | `event:` 等は墓標により再利用を拒否 |

- `clearAll` は `MemorySink` がある場合、Episodic DB を `onClearedSynchronously(generation)` でワーカーとは別に同期消去する。マーカーは Episodic 側の消去完了まで残る（Phase 15 の契約を維持）。
- 同意撤回の `scope` は `applyConsentScope` が任意スコープ名に対応できる形に拡張しており、将来の `personality_memory` 等も同じマーカー方式で追加可能。

## 3. 起動回復と中断耐性

- **コンストラクタ回復:** `Store` は起動時に `episode_wipe_pending` → `recoverPendingFullWipe`、`recoverPendingStoreMutations`、`recoverPendingConsentWithdrawals` を実行する。
- `recoverPendingStoreMutations` は:
  - `entry_delete` マーカーの行を `entries` から削除、postings を削除、`entry:<id>` を起点に派生を閉包削除
  - `work_delete` マーカーの `title`/`workKey`/`entryIds` から該当行を削除し、`work:<key>` と各 entry を起点に派生を閉包削除
  - `derived_delete` / `source_delete` マーカーを処理してマーカーを完了
- entry/work マーカーは `CompanionMemory` が Episodic DB 側の消去を完了するまで残す（idempotent に再適用可能）。派生/source マーカーは Store 側で完結するため完了させる。
- **kill/restart 専用端末試験（Phase 16）:**
  - Phase 1: 原記憶 2 件 + 派生 3 件（直接・推移・work 由来）を作成し、物理削除前に `entry_delete:<gen>` と `work_delete:<gen>` をコミットした状態で `Runtime.halt(0)`。
  - Phase 2: 再起動した `Store` が原記憶・派生・検索索引をすべて除去し、マーカーを `CompanionMemory` 完了待ちとして保持することを確認（`OK (1 test)`、Phase 1 は `Process crashed`）。
  - 既存 Phase 15 の全削除 kill/restart 試験も再実行し PASS（`OK (1 test)`）。
  - 追加の Robolectric プライバシープローブ 12/12、ランタイム障害プローブ 25/25、API/長時間試験 28/28 が PASS。

## 4. 安定キー・出典検証

- `MemoryKeys.workKey(titleOrSetting)` は `NarrativeMemory.ref` で話数サフィックス（`第3話` 等）を除いた題名を `StoryGraph.normalize`（NFKC・小文字・空白/制御/括弧除去）した値を返す。
- 明示 `work_key` がある行は、題名タグの空白区切りヒューリスティックより明示キーを優先する。例: `星降るアニメ` と `星降るアニメ 続編` は別キー (`星降るアニメ` / `星降るアニメ続編`) として扱われ、接頭辞衝突で巻き込まれない。
- ただし Phase 15 の互換契約として、行の保存済み `work_key` が題名からタグ推定したキーと一致する場合は、呼び出し側が別のカスタム `workKey` を渡しても題名タグ削除で消える（監査プローブ `probe_workDeleteDurableBeforeBlockedWorkerAndStartupRecovery` を維持）。
- `MemoryKeys.validSourceId` は `entry:<数字>`、`derived:<数字>`、`event:<非空>`、`work:<非空>` のみ許可し、長さ 200・最大 64 個に制限。`addDerived` は `sourceLive` で原記憶/派生/作品の生存を SQLite で確認し、`event:` は墓標が無いことを確認する。

## 5. 検証結果（専用 Android 15 エミュレーター）

`Phase16MemorySchemaDeviceTest`:

- `entryDeleteCascadesDerivedClosureAndBlocksStaleWritersAfterRestart`: 直接要約・推移内輪ネタ・work 由来考察が消え、別作品の派生は残る。空/不正/不明 source、旧世代書き込み、削除済み source 再利用はすべて `-1`。墓標に本文なし。再起動後も復活なし。明示ピン行も `delete` で消える。
- `workDeleteUsesStableKeyAndCascadesWithoutPrefixCollision`: 安定キー一致 2 行（タグ行 + 明示キーのみ行）を削除、別作品 `続編` は保持、work 由来派生は削除、他作品派生は保持、再起動後も保持。
- `consentWithdrawalAndFullWipeClearDerivedStateAndTombstonesOnlyKeepIds`: 同意撤回で narrative 行と `narrativeMemory` 派生のみ削除、diary と memory スコープ派生は保持。全削除で全テーブル・検索空、墓標は full_wipe 1 行のみ、旧世代書き込み拒否、新規行/派生は新世代で成功、再起動後も空/新規維持。
- `retentionArchivesSoftlyProtectsPinsAndExplicitDeleteStillWins`: 自動アーカイブは `archived=1` のみで検索・関連から非表示、行は残る。ピンは自動アーカイブされず、明示削除で消える。階層ダイジェストは元記憶削除で連鎖削除。

## 6. 残存リスク・未実施

- SQLite の協調的制御であり、別プロセスや root/adb による直接 DB 書き換えは防御対象外。`secure_delete`/`VACUUM` は物理フラッシュの暗号学的消去を保証しない。
- 将来の製品機能（内輪ネタ、反省、嗜好、関係性の各 UI/生成器）はまだこの基盤に接続していない。接続時は `COGNITIVE_MEMORY_INTEGRATION_HANDOFF.md` の API と削除フックに従う必要がある。
- `EventTimeline` のイベント削除から自動で `deleteDerivedBySources` を呼ぶ製品配線は未実装（フック API と墓標検証は実装・試験済み）。将来の機能側が呼ぶ契約。
- 検索索引のうち 12 桁 PII 境界などは Phase 15 のプライバシー契約を維持しているが、実機（Motorola edge 40）での削除・kill/restart は未実施。専用エミュレーターでの検証値である。

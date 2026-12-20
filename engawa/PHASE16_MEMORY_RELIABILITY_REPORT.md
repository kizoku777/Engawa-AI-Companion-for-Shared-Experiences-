# Phase 16 Memory Reliability & Persistence 最終レポート

- **リポジトリ:** `kizoku777/Engawa-AI-Companion-for-Shared-Experiences-`
- **ブランチ:** `feature/phase16-memory-reliability`
- **独立 worktree:** `C:\Users\junca\AppData\Local\Temp\opencode\phase16-memory`
- **基点:** 最新 `main` @ `0aef4e9a86efe85d05f08396be54f376dc359e9d`（`0aef4e9`、Issue #21 と Phase 15 回帰の文書化コミットを含む）
- **主要参照:** Phase 15 `a30a2b8`、Issue #21、CI run `50588679530`、`research/personality-shared-memory-lab` @ `83cbfe0`、`research/personality-shared-memory-gpu-lab` @ `fa72c5b`、`research/astra-phase15-independent-review` @ `96346db`、`research/runtime-reliability-replay` @ `23bd0be`、`PHASE15_MEMORY_DELETION_CONTRACT.md`、`research/continuous-cognition-stage3` @ `d91009e`
- **制約遵守:** CPU のみ（GPU 0）、有料 API 0、個人データ/Astra 封印データ 0、新規通常ユーザー設定 0、`LEGACY` 既定 / `DISTILLED` 未解禁を維持。`main`・他ブランチ・他 worktree・Android 製品 UI は変更していない。参照研究ブランチは読み取り専用（`git show` / 一時 extraction）のみ。

## 1. 完了要約

1. **Android 回帰 5 件を完全修正**（Issue #21 / CI 50588679530）。テスト削除・スキップ・期待値変更なし。対象 3 クラスは修正前 7 passed / 5 failed → 修正後 **12 passed / 0 failed**。詳細は `ANDROID_REGRESSION_FIX_REPORT.md`。
2. **Store schema v6** を安全な移行付きで実装。安定 `work_key` / `event_key` / `source_ids` / `generation` / `pinned` / `archived`、派生 `derived_memories` + `derived_sources`、`deletion_tombstones`（ID と hash16 のみ）、起動回復、遅延ライター世代フェンス、検索索引テーブルを追加。移行失敗時はロールバックし既存 DB を破壊しない。詳細は `SCHEMA_MIGRATION_REPORT.md`・`DELETION_PROPAGATION_REPORT.md`。
3. **501 件目以降の古い記憶の候補脱落を修正**。最新 500 行だけを読む旧 `Store.related` を廃止し、既存 Java/SQLite 上に永続転置索引 `MemorySearchIndex` + 有界候補（2000）+ BM25 + 軽量再順位付け `SqliteMemorySearch` を実装。`Store.related` / `like` / `CompanionMemory.legacyPrompt` を接続。
4. **忘却・保持方式を仮想 30/90/365/1095 日で比較**。LRU・固定 TTL は重要 recall が崩壊し不採用。`ADAPTIVE` を明示保守の既定、`HIERARCHICAL` を容量上限が必要な場合のオプションとして実装。自動スケジューラと通常ユーザー設定は増やしていない。詳細は `MEMORY_FORGETTING_EVALUATION.md` / `MODEL_COMPARISON.csv`。
5. **将来認知機能との記憶インターフェース契約**を `COGNITIVE_MEMORY_INTEGRATION_HANDOFF.md` に固定。他セッションのユーモア/知覚モデルは統合していない。
6. **検証**: JVM 全 **650 tests / 125 classes / 0 failures / 0 errors / 0 skipped**（既存 645 維持 + 新規 5）。Android 専用エミュレーター EngawaP7 で回帰・スキーマ・kill/restart 試験 PASS。既存プライバシープローブ 12/12、ランタイム障害プローブ 25/25（28/28 JUnit）PASS。100k・300k 検索ベンチマークも完了（§4）。

## 2. Phase 0 既存実装監査（A/B/C 分類）

| 対象 | 分類 | 監査結果と扱い |
| --- | --- | --- |
| `Store` schema v5 / `deletion_state` / `clearEpoch` | **A（再利用）+ B（拡張）** | Phase 15 の世代・マーカー・失敗時 throw・`episode_wipe_pending` は維持。v6 で列・派生表・墓標・検索索引を追加 |
| `CompanionMemory` | **A + B** | ワーカー隔離・Episodic 同期消去・起動回復を維持。破損した日本語 2 箇所を修正し、旧 `MemoryArchive` 先読みを廃止して SQLite 索引検索へ接続 |
| `NarrativeMemory` / `NarrativeRecall` | **A（再利用）** | 既存の物語グラフ・予測・関係・想起を変更せず維持。`NarrativeRecall` は容量 5000 の比較ベースラインとして計測。長尾は `Store.like` の索引前置フィルタを利用 |
| `MemoryArchive` | **A（互換維持）** | クラス・既存テストは維持。製品既定検索からは外し、全行 JVM 常駐を避けた。gzip archive/tombstone の互換試験は PASS |
| `TruthMaintenanceLayer` | **A（再利用）** | 証拠・正当化・撤回・予測の in-memory 台帳を維持。将来の永続派生は `derived_memories` の `source_ids` に `Ev.eventId` を入れる契約を handoff に記載（未統合） |
| `PrivacySanitizer` / `Rules` | **B（修正して再利用）** | Phase 15 の PII/secret 検出と wildcard パッケージ制限を維持。12 桁タイムスタンプ風数字の My Number 誤検出を境界修正。`Rules.tokens` の正規表現再コンパイルを静的 Pattern 化（性能改善） |
| `work_key` / `source_ids` / 安定出典 | **B（新規実装）** | Phase 15 契約の未実装項目。`MemoryKeys`、`entries` 列、`derived_*` 逆辺、`deletion_tombstones` で実装 |
| SQLite 索引 / 501 件問題 | **B（新規実装）** | `Store.rows/related` の最新 500 行上限が原因。永続 postings + stats + 有界候補で修正し、100k 記憶で recall 1.00 / p95 7–10ms（エミュレーター） |
| Stage 3 研究エンジン（Python, 階層/Graph/FTS/埋め込み） | **C（再実装しない）** | 研究参照のみ。巨大グラフ DB・外部埋め込み・大規模モデルは Android 単体に不適なため不採用。既存 Java/SQLite の転置索引で必要性能を確認 |
| Phase 15 研究の忘却（hybrid adaptive） | **B（製品向け軽量実装）** | 研究の考え方を `MemoryRetention` に小さい定数で実装し、合成 100 runs で LRU と比較。複雑方式が勝つことを確認して採用 |
| 他セッションのユーモア/知覚モデル・GPU 研究 | **C（統合しない）** | `fa72c5b` 等は読み取り参照のみ。学習モデル・個人データ・Astra 封印データは不利用。有料 API・GPU も 0 |
| 既存 `MemoryArchive` / `Phase15` プライバシー修正 | **A（回帰なし）** | 監査プローブ 12/12、`Phase15DeletionRestartDeviceTest` 再実行 PASS |

## 3. 実装内容

### 3.1 記憶削除基盤（schema v6）

- `entries`: `work_key`, `event_key`, `source_ids`, `pinned`, `archived`, `retrieval_count`, `last_retrieved_at`, `deletion_generation` を追加。
- `derived_memories` + `derived_sources`: `kind`, `scope`, `work_key`, `source_ids`, `generation`, `text`, `status`。出典必須・生存確認・世代一致を `Store.addDerived(expectedGeneration, ...)` で強制。`derived:<id>` を辿る推移閉包削除。
- `deletion_tombstones`: generation/scope/target_id/text_hash16/deleted_at/reason のみ。生本文は保存しない。
- 個別記憶・作品・同意撤回・全削除・派生単体・外部 source のすべてで「マーカー/墓標コミット → 物理削除 → 索引/キャッシュ無効化」を実施。
- ピン留めは自動アーカイブから保護するが、明示 `delete` は可能。
- 起動時 `recoverPendingFullWipe` / `recoverPendingStoreMutations` / `recoverPendingConsentWithdrawals` が中断した削除を完了。entry/work マーカーは `CompanionMemory` の Episodic 消去完了まで保持。
- `Store.onOpen` で v6 補助テーブルを冪等補修（既存行は変更しない）。

### 3.2 検索

- `MemorySearchIndex`: `muse.db` 内の `memory_search_docs` / `memory_search_postings` / `memory_search_stats` / `memory_search_meta`。既存 `MemoryIndex.terms` の日本語 bigram + 漢字 unigram + 欧文語。1 文書 256 ユニークターム上限、逆索引 `entry_id`、統計 `df`。
- `SqliteMemorySearch`: 選択的ターム（統計で希少語優先、最大 12）で候補を SQLite から最大 2000 件に有界化し、Java で正確な BM25 + 重要度・新しさ・確信度・作品/イベント一致・ピン・user ボーナス・完全一致の軽量線形再順位付け。`Filter(workKey, eventKey, fromMs, toMs, minWeight, kind)` に対応。未知語は空（棄権）。
- `Store.related` は旧 `MemoryRank` スコアを維持したまま候補を索引から取得（501 件目以降も候補）。`Store.like` も索引前置フィルタ。`CompanionMemory.legacyPrompt` / `legacySearch` は `Store.searchMemories` を使用。
- 検索結果 silo は削除と同一トランザクション/同期処理で postings を除去。削除済み復活 0。

### 3.3 忘却・保持

- `MemoryRetention.Policy`: `CURRENT`, `LRU`, `FIXED_TTL`, `ADAPTIVE`, `HIERARCHICAL`。
- `Store.applyRetention` は明示呼び出し時のみ `archived=1` を設定（ソフト）。ピンは対象外。`HIERARCHICAL` は work/kind ごとに最大 1 件のダイジェスト派生（最大 32 出典、旧ダイジェスト置換）を作成し、元記憶の削除で連鎖削除。
- `Store.noteRetrievals` は `retrieval_count` / `last_retrieved_at` のみ更新（確信度は不変）。

### 3.4 回帰修正

`ANDROID_REGRESSION_FIX_REPORT.md` を参照。要点: (1) 破損した `CompanionMemory` 日本語文字列の復元、(2) 日本語直後の 12 桁数字を My Number と誤認しない境界修正。合成陰性ベクターは 28→30 件、プライバシープローブは 12/12。

## 4. 検索ベンチマーク（専用 Android 15 エミュレーター、合成 20 クエリ × 2 pass）

`MEMORY_SEARCH_BENCHMARK.csv` / `phase16_evidence/memory_search_benchmark_*.json`。数値は Android フレームワーク SQLite + Java の実測（物理端末の PSS/電池ではない）。

| 件数 | 方式 | Recall@10 | p50 ms | p95 ms | 最大 ms |
| ---: | --- | ---: | ---: | ---: | ---: |
| 1,000 | A `NarrativeRecall` cap5000 | 1.0000 | 12.684 | 24.823 | 28.469 |
| 1,000 | B 旧 `related` rows500 | **0.0000** | 134.539 | 210.929 | 286.317 |
| 1,000 | C SQLite LIKE scan | 1.0000 | 2.416 | 6.602 | 10.843 |
| 1,000 | D postings lexical | 1.0000 | 5.804 | 13.731 | 23.107 |
| 1,000 | E postings + filters | 1.0000 | 4.501 | 10.143 | 23.108 |
| 1,000 | F filters + lightweight reranker | 1.0000 | 4.277 | 17.487 | 27.378 |
| 10,000 | A `NarrativeRecall` cap5000 | 1.0000 | 18.553 | 51.788 | 97.383 |
| 10,000 | B 旧 `related` rows500 | **0.0000** | 167.637 | 397.175 | 454.346 |
| 10,000 | C SQLite LIKE scan | 1.0000 | 19.050 | 29.962 | 41.026 |
| 10,000 | D postings lexical | 1.0000 | 4.810 | 6.974 | 8.108 |
| 10,000 | E postings + filters | 1.0000 | 3.883 | 6.643 | 11.579 |
| 10,000 | F filters + lightweight reranker | 1.0000 | 3.777 | 7.382 | 388.604* |
| 100,000 | A `NarrativeRecall` cap5000 | 1.0000 | 13.137 | 29.931 | 76.216 |
| 100,000 | B 旧 `related` rows500 | **0.0000** | 119.459 | 233.163 | 290.983 |
| 100,000 | C SQLite LIKE scan | 1.0000 | 196.413 | 231.653 | 293.283 |
| 100,000 | D postings lexical | 1.0000 | 5.796 | 9.452 | 10.442 |
| 100,000 | E postings + filters | 1.0000 | 3.959 | 7.107 | 7.779 |
| 100,000 | F filters + lightweight reranker | 1.0000 | 4.125 | 7.725 | 9.952 |
| 300,000 | A `NarrativeRecall` cap5000 | 1.0000 | 15.258 | 20.132 | 56.234 |
| 300,000 | B 旧 `related` rows500 | **0.0000** | 135.027 | 231.146 | 234.262 |
| 300,000 | C SQLite LIKE scan | 1.0000 | 731.577 | 1188.373 | 1410.171 |
| 300,000 | D postings lexical | 1.0000 | 5.047 | 6.947 | 7.571 |
| 300,000 | E postings + filters | 1.0000 | 4.772 | 7.022 | 9.514 |
| 300,000 | F filters + lightweight reranker | 1.0000 | 7.196 | 11.205 | 36.164 |

- \*1 サンプルの GC/スケジューリング外れ値。p50/p95 は安定。300k は任意目標も完了（所要 662s、索引構築 409.922s、データ投入 92.2s）。
- 100k: DB 171,573,248 bytes、postings 4,199,940 行、候補上限 2000、JVM heap 使用 33.4MB（構築込み、GC 前のため参考値）、索引構築 118.951s、データ投入 29.695s。300k: DB 521,756,672 bytes（約 498 MiB）、postings 12,599,940 行、heap 32.6MB、未知語棄権 true、削除後復活 0。ディスクは件数比例で増えるため実機では要監視（メモリ常駐は候補 2000 件に有界）。
- 目標（重要 Recall@10 ≥ 0.90、100k p95 ≤ 50ms）は合成データ・エミュレーター上で D/E/F が達成。ただし **実機・実データ・電池/FPS の保証ではない**。また旧 B は最新 500 行に金標記憶が入らないため recall 0（まさに 501 件目問題）。A は高重要・承認済み gold が容量 5000 内に残る設定のため recall 1 だが、29.9ms p95 と容量依存、古い低重要記憶は落ちる。

## 5. 忘却評価（5 seed × 4 ホライズン = 100 runs）

`MEMORY_FORGETTING_EVALUATION.md` / `MODEL_COMPARISON.csv`。要点:

| 方式 | 365d 重要 recall | 1095d 重要 recall | 1095d active | 古いノイズ保持 (1095d) | 採否 |
| --- | ---: | ---: | ---: | ---: | --- |
| CURRENT | 1.0000 | 1.0000 | 2391.0 | 1.0000 | 不採用（増え続ける） |
| LRU | 0.2222 | 0.0734 | 208.0 | 0.0006 | 不採用 |
| FIXED_TTL | 0.0833 | 0.0275 | 77.0 | 0.0000 | 不採用 |
| ADAPTIVE | 1.0000 | 1.0000 | 445.8 | 0.0000 | **既定（明示保守）** |
| HIERARCHICAL | 1.0000 | 1.0000 (medium 0.25) | 208.0 | 0.0000 | 容量上限時のオプション |

全 100 runs でピン損失 0、明示削除復活 0。合成シナリオの結果であり実ユーザーの忘却を証明しない。

## 6. 検証結果

| 検証 | 結果 |
| --- | --- |
| JVM 単体テスト全件（`testDebugUnitTest`） | **125 classes / 650 tests / 0 failures / 0 errors / 0 skipped**（既存 645 維持 + 新規 5） |
| 回帰対象 3 クラス（修正前 → 修正後） | 7 passed / **5 failed** → **12 passed / 0 failed** |
| `Phase16MemorySchemaDeviceTest`（Android 15 専用エミュレーター） | **8/8 PASS**（v3=0.5.1 相当移行、v5→v6 移行、失敗ロールバック、派生閉包、work 削除、同意/全削除、501+ 検索、保持） |
| 実 0.5.1-preview 更新チェック（公式 CI 6 検査の専用エミュレーター適応実行） | **6/6 PASS**（別キー拒否 2、同一キー更新、force-stop 復元、新規インストール+JSON インポート。`phase16_evidence/upgrade_from_051_check.log`） |
| `Phase16DeletionRestartDeviceTest`（`phase16Kill=1`、専用エミュレーター） | Phase 1 `Process crashed`（`Runtime.halt(0)`）→ Phase 2 **OK (1 test)**、復活 0 |
| `Phase15DeletionRestartDeviceTest`（`phase15Kill=1`）再実行 | Phase 1 crash → Phase 2 **OK (1 test)** |
| 既存プライバシー監査プローブ（Phase 15 適応版 12 tests） | **12/12 PASS**（実行コミット `fca78b5`、`phase16_evidence/privacy_probes_summary.json`） |
| ランタイム信頼性・リプレイ（`RuntimeReplayTest` / `LongRunStressTest` / `ApiRouteEvalTest` / `FaultInjectionTest`） | **28 tests / 25 fault probes PASS**（実行コミット `fca78b5`、障害プローブ 25/25、24h/72h 仮想含む、`phase16_evidence/runtime_replay_summary.json`） |
| `UpgradeFrom051Test`（0.5.1 移行） | 通常全端末スイートでは CI 専用引数のためスキップ。公式 CI 相当の 6 検査を専用エミュレーターで実行し **全 PASS**（§6 上表）、v3 DB 移行端末テストも PASS |
| Android 全端末テスト（専用エミュレーター、全クラス） | **OK (88 tests)**（最終 production/test APK、266.220s、`phase16_evidence/final_full_device_suite.log`）。オプトインの kill/ベンチは別途実行し PASS |
| `lintDebug` | **0 errors / 40 warnings**（`phase16_evidence/lint_debug.txt`） |
| `assembleDebug` / `assembleDebugAndroidTest` | 成功。Debug APK 110,736,566 B / SHA-256 `d82e02ef6634e42c780b61e44065daef383ec58685b7f093ca980a87fd83411a`。Test APK 2,301,006 B / SHA-256 `32e4dfb5b9510921a73572fae819e53f7bacf01ef43359afb8770925860a1663` |
| 有料 API / GPU | **0 回 / 0 CU** |
| 人間評価 | 未実施（0 名） |

## 7. 成果物一覧（`engawa/`）

必須 12 成果物:

1. `PHASE16_MEMORY_RELIABILITY_REPORT.md`（本書）
2. `ANDROID_REGRESSION_FIX_REPORT.md`
3. `MEMORY_SEARCH_BENCHMARK.csv`
4. `MEMORY_FORGETTING_EVALUATION.md`
5. `DELETION_PROPAGATION_REPORT.md`
6. `SCHEMA_MIGRATION_REPORT.md`
7. `MODEL_COMPARISON.csv`
8. `FAILURE_CASES.json`
9. `COGNITIVE_MEMORY_INTEGRATION_HANDOFF.md`
10. `REPRODUCE.md`
11. `PROGRESS.md`
12. `RESEARCH_STATE.json`

補助: `phase16_evidence/`（修正前後ログ、ベンチ JSON、保持シミュレーション JSON、プローブ要約）、`tools/phase16/`（CSV 再生成スクリプト）。

## 8. 残存リスク・未検証

- **実機未接続:** 検証は専用 Android 15 エミュレーターとホスト JVM のみ。Motorola edge 40 等の実機、電池・発熱・PSS・実ストレージ速度は未計測。
- **ストレージ増:** 100k で DB 約 171.6MB、300k で約 521.8MB（転置索引込み）。Android のメモリ常駐は候補 2000 件に有界だが、ディスク容量は実機で要監視。必要なら将来 postings 圧縮を検討。
- **検索品質:** 合成クエリ・合成コーパスでの recall 1.0。実会話の表記ゆれ・同義語・長文クエリでは語彙検索の限界がある。未知語は棄権するが、実データ評価は未実施。
- **将来機能の未接続:** 内輪ネタ・ユーモア・反省・嗜好・関係性の製品 UI/生成器は未実装。`derived_memories` と handoff 契約のみ。`EventTimeline` 削除からの自動フックも未配線。他セッションのモデルは統合しない。
- **物理消去:** SQLite の削除・墓標・`VACUUM` は暗号学的フラッシュ消去ではない。別プロセス/root による直接 DB 改変は協調的制御の範囲外。
- **Issue #21 のリリース保留:** ユーザー指示の通り、CI 再実行・実機確認・署名鍵登録が済むまで 0.6.0 リリースは保留。本ブランチの修正・検証結果は push まで行う。

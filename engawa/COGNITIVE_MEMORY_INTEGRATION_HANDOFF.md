# Phase 16 将来認知機能への記憶基盤 引継ぎ契約

- **ブランチ:** `feature/phase16-memory-reliability` @ `d539733`（最終 HEAD は push 後に `RESEARCH_STATE.json` / `PROGRESS.md` を参照）
- **状態:** 基盤実装・検証済み。**内輪ネタ/ユーモア/知覚/反省などの製品機能そのものや、他セッション研究のモデルは統合していない。**
- **対象:** 今後のゲームプレイ履歴、内輪ネタ、ユーモア・ツッコミ、過去の予想と答え合わせ、自発的考察、キャラクター独自嗜好、長期的感情変化、ユーザーとの関係性。
- **根拠:** `DELETION_PROPAGATION_REPORT.md`, `SCHEMA_MIGRATION_REPORT.md`, `MEMORY_FORGETTING_EVALUATION.md`, `PHASE15_MEMORY_DELETION_CONTRACT.md`

## 1. 既存基盤（再利用するもの）

| 層 | 役割 | 今回の変更 |
| --- | --- | --- |
| `Store` (`muse.db`, schema v6) | 承認記憶 `entries`、派生 `derived_memories`/`derived_sources`、墓標、検索索引、削除マーカー | 安定 `work_key`/`event_key`/`source_ids`/`pinned`/`archived`/`generation` を追加 |
| `Store` 検索 (`MemorySearchIndex` + `SqliteMemorySearch`) | 永続 SQLite 転置索引、候補 2000 件上限、BM25 + 軽量線形再順位付け、フィルタ | 新規。既定の `related` / `CompanionMemory.legacyPrompt` / `like` が使用 |
| `CompanionMemory` | Episodic DB ミラー、モード切替、作業ワーカー | 旧 `MemoryArchive` の先読みを廃止し SQLite 索引へ接続。フェンスは維持 |
| `NarrativeMemory` / `NarrativeRecall` | 物語グラフ、既存の関係・予測・イベント記憶 | 変更なし（既存の機能テスト維持） |
| `MemoryArchive` | gzip アーカイブ互換 | クラス・テスト維持。製品既定検索からは外した |
| `TruthMaintenanceLayer` | 証拠・正当化・撤回・予測台帳 | 変更なし。将来の考察は既存 `Ev` ID を source に使う |
| `Diary` / `AdaptiveProfile` / `WorldModelSession` / `EventTimeline` / `AutonomyHost` / `KnowledgeGateway` | 既存派生・台帳 | 既存削除フックを `Store` の tombstone/削除連鎖から引き続き呼ぶ |
| `PrivacySanitizer` / `Rules` | PII/秘密検出・redact | My Number の 12 桁トークン境界を修正。既存検出は維持 |

## 2. 安定 ID と出典契約

### 2.1 作品キー

```java
String wk = MemoryKeys.workKey("星降るアニメ 第3話"); // => "星降るアニメ"
```

- NFKC 正規化、話数サフィックス除去、小文字化、空白・制御・`「」` 除去。タイトルの部分一致では検索・削除しない。
- 明示保存は `Store.addDetailed(..., workKey, ...)` または `entry.work_key`。未指定時のみ題名タグ `作品指定「…」` から推定する。
- 既存の旧行は v6 移行時にタグからバックフィル。タグが無ければ空のまま（推測で紐付けない）。

### 2.2 source ID（`source_ids` JSON 配列）

| 接頭辞 | 形式 | 生存確認 |
| --- | --- | --- |
| `entry:<id>` | `Store.entries.id` | `entries` に行が存在（disabled でも生存） |
| `derived:<id>` | `derived_memories.id` | `status='active'` の行が存在 |
| `event:<id>` | `EventTimeline` のイベント ID | `deletion_tombstones` に `event:<id>` が無いこと（削除時は `deleteDerivedBySources`） |
| `work:<workKey>` | 正規化済み作品キー | その `work_key` の生存 `entries` または active 派生が存在すること |

- 1 レコード最大 64 source、各 ID 最大 200 文字。空・不明接頭辞・不正形式は `IllegalArgumentException` または `-1` で拒否する。
- 本文は source ID に埋め込まない。墓標にも本文を入れない。

## 3. 書き込み・読み出し・削除 API

```java
// 明示ピン / メタデータ付き原記憶
long id = store.addDetailed(kind, body, source, weight, confidence,
        workKey, eventKey, List.of("event:evt-1"), pinned);

// 将来機能の派生レコード（呼び出し側で捕捉した世代を必須で渡す）
long gen = store.deletionGeneration();
long derivedId = store.addDerived(gen, "summary", "memory",
        workKey, "要約本文", List.of("entry:" + id, "event:evt-1"));
// 世代不一致・出典不明/削除済み・本文空なら -1

List<JSONObject> rows = store.derivedMemories("inside_joke", workKey, "memory");
List<SqliteMemorySearch.Hit> hits = store.searchMemories(query,
        new SqliteMemorySearch.Filter(workKey, eventKey, fromMs, toMs, minWeight, kind),
        6, true /* lightweight rerank */);
// 空クエリは browse。未知語は空リスト（棄権）で捏造しない。

store.noteRetrievals(List.of(id), now);      // 再想起カウンタのみ。確信度は上げない
store.setPinned(id, true);                   // 自動忘却から保護。明示削除は可能
store.applyRetention(MemoryRetention.Policy.ADAPTIVE, now, 0, 30); // 明示保守時のみ
store.delete(id);                            // 原記憶 + 派生閉包 + 索引 + 墓標
store.deleteWorkEntries(title, workKey);     // 安定キー/作品タグ + 派生閉包
store.deleteDerivedBySources(List.of("event:evt-1"), "event_delete"); // 外部 source 削除フック
store.withdrawNarrativeConsent();            // narrativeMemory スコープ
store.clearAll();                            // 全削除
```

### 3.1 `derived_memories` の行契約

| 列 | 必須/意味 |
| --- | --- |
| `kind` | `summary` / `inside_joke` / `reflection` / `preference` / `relationship` / `emotion` / `digest` 等（64 文字以内・制御文字不可。将来名を追加してよい） |
| `scope` | 既定 `memory`。同意撤回単位（例: `narrativeMemory`）を指定できる |
| `work_key` | 作品に紐づく場合は安定キー。無関係なら空 |
| `source_ids` / `derived_sources` | 必須（1 個以上）。逆引きは `derived_sources(source_id, derived_id)` |
| `generation` | 書き込み時の `deletion_state.generation`。古い世代の遅延書き込みは拒否 |
| `text` / `data` | redact 済み本文と将来の構造化 JSON。削除時は物理削除 |
| `status` | `active`。削除は物理削除 + 墓標（一覧からは消える） |

### 3.2 読み出し時の必須検査

1. 返す前に `Store.deletionGeneration()` / 同意撤回エポック / `episode_wipe_pending` を確認し、保留中は空・棄権を返す。
2. 候補は `disabled=0 AND archived=0` のみ。削除済み ID・墓標対象 ID を再混入させない。
3. プロンプト/API へ渡す直前に `Rules.redact` を通す。共有同意・予算・停止ゲートは既存経路を必ず通す。
4. 根拠が薄い/不明な場合は棄権し、事実や内輪ネタを捏造しない。削除済み原記憶の本文を要約から再生成しない。

## 4. 将来機能ごとの接続先（未実装・契約のみ）

| 将来機能 | 書き込む場所 | 主な `kind` / `scope` | source 例 | 削除フック |
| --- | --- | --- | --- | --- |
| ゲームプレイ履歴 | `entries`（kind=episode/project）+ 必要なら派生 | `summary` / `memory` | `entry:<id>`, `event:<id>` | `Store.delete` / `deleteWorkEntries` |
| 内輪ネタ | `derived_memories` | `inside_joke` / `memory` | 元の `entry:<id>` / `event:<id>` 必須 | 原記憶削除で推移閉包削除。明示拒否は将来 `HumorGuard` 側で tombstone |
| ユーモア・ツッコミ | 生成候補は派生に保存可、採用時のみ永続化 | `humor_candidate` / `memory` | 根拠 `entry`/`event` 必須 | 根拠削除で候補消去。安全状況・明示拒否は `HumorGuard` 契約に従う |
| 過去の予想と答え合わせ | 既存 `Predictions` / `WorldModelSession` の ID を参照 | `prediction_note` / `memory` | `event:<id>` または既存台帳 ID | 予想元/結果イベント削除時に `deleteDerivedSources` |
| 自発的考察 | `TruthMaintenanceLayer` の `Ev` 証拠 ID + 派生 | `reflection` / `memory` | `event:<id>`, `entry:<id>` | 反証・撤回・原記憶削除で再評価/削除。未確認を断定しない |
| キャラクター独自嗜好 | `entry`/`derived`（ユーザー嗜好と別キー） | `character_preference` / `memory` | 経験 `entry`/`event` | 経験削除時に再計算または削除。ユーザー設定を上書きしない |
| 長期的感情変化 | 既存 `EmotionContinuity`/`Mood` + 要約派生 | `emotion_summary` / `memory` | `entry`/`event`/`work` | 元イベント削除で派生削除。数値はクランプし confidence を水増ししない |
| ユーザーとの関係性 | 既存 `Bond`/`AdaptiveProfile` + 派生 | `relationship` / `narrativeMemory` | `work:<key>`, `event:<id>` | 作品削除・同意撤回・全削除で消去。不在日数だけで劣化させない |

- **他セッションのユーモア・知覚モデル（研究ブランチの学習済みモデル/データ/個人データ/Astra 封印データ）は、この基盤へ勝手に import・統合しない。** 接続する場合は別タスクで独立評価・同意・ライセンス監査を行う。
- 既存の `NarrativeMemory` / `NarrativeRecall` / `MemoryArchive` を置き換えず、新機能は上記の `Store` 安定 ID/派生/検索 API を使う。既存 `TruthMaintenanceLayer` は in-memory の証拠台帳として残し、永続化が必要になった時点で `derived_memories` の source に `Ev.eventId` を保存する。

## 5. 保持・忘却の接続

- 自動保守は `Store.applyRetention(MemoryRetention.Policy.ADAPTIVE, now, capacity, ttlDays)` を明示ジョブからのみ呼ぶ。既定の自動スケジューラや通常ユーザー設定は追加していない。
- 既定推奨は `ADAPTIVE`。厳格な active 上限が必要な場合のみ `HIERARCHICAL`（例: capacity=200、ダイジェストは `kind=digest` で work ごとに置換、最大 32 出典）。LRU / 固定 TTL は重要記憶 recall が長期的に崩壊するため不採用。
- `archived=1` は自動忘却のソフト状態であり、明示削除ではない。明示 `delete` はアーカイブ済み・ピン済みでも物理削除し、派生ダイジェストも連鎖削除する。

## 6. 検索性能・棄権の接続

- 既定検索は `Store.searchMemories` / `Store.related` / `Store.like` / `CompanionMemory.legacyPrompt`。`MemorySearchIndex` は同じ `muse.db` 内に保存し、巨大埋め込みモデル・グラフ DB・FTS 仮想テーブルは追加しない。
- 100k 記憶の専用 Android 15 エミュレーター計測（合成、20 クエリ×2 pass）: フィルタ付き postings + 軽量再順位付けで recall@10=1.0、p50 4.125ms / p95 7.725ms / p99 9.952ms、削除済み復活 0、未知語棄権。詳細は `MEMORY_SEARCH_BENCHMARK.csv`。
- 候補上限は 2000、クエリタームは最大 32、1 文書の索引タームは最大 256。長大文書・超長文クエリでは末尾の語が候補から漏れる可能性があるため、将来機能は短い安定した本文・重要語を使う。
- 表記ゆれ・同義語・意味検索は既存 `MemoryIndex.terms` の範囲。大型埋め込みや研究 Stage3 Python エンジンは製品へ持ち込まない。

## 7. 既知の未接続・移行上の注意

- `EventTimeline` のイベント削除から `Store.deleteDerivedBySources` を自動で呼ぶ製品配線は未実装。将来 `EventTimeline.retract`/`forgetWork` の呼び出し側でフックする。
- 各将来機能の UI、明示拒否 tombstone、同意スコープ UI、熟考/ユーモアの人間評価は未実装。合成指標だけで面白さ・関係性の質を合格扱いしない。
- 実機（Motorola edge 40 等）検証は未実施。専用 Android 15 エミュレーターの結果であり、電池・PSS・実ユーザー長期データは未検証。
- 有料 API 呼び出し 0、GPU 0、個人データ/Astra 封印データ 0。`LEGACY` 既定と `DISTILLED` 未解禁は維持。

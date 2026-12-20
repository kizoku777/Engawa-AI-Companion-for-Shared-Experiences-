# Phase 17 共有体験記憶レポート

- **実装:** `SharedExperienceMemory.java` + `Phase17Coordinator` の記録/検索経路
- **基盤:** Phase 16 schema v6 `Store`（`entries` / `derived_memories` / SQLite 転置索引）。**新しい DB・テーブル・大規模埋め込み・グラフ DB は追加していない。**
- **既定:** `LEGACY`（記録も検索も行わない）。`EXPLICIT_OPT_IN` の debug 検証時のみ動作。

## 1. 8 種の記憶型分類

| 型 | ラベル | 主な判定手がかり（アプリ / 作品 / 操作 / 画面・字幕） |
| --- | --- | --- |
| `X_POST` | X投稿 | twitter / x.com / ポスト・リポスト・ツイート等 |
| `YOUTUBE_VIDEO` | YouTube | youtube / ニコニコ / チャンネル・再生・動画（ニュース記事より後、汎用「動画」より前） |
| `NEWS_BLOG` | ニュース・ブログ | ニュース / 記事 / ブログ / 解説 / コラム / 報道 / サイト等（既定フォールバック） |
| `TECHNICAL_ARTICLE` | 技術記事 | python / java / api / github / 論文 / コード / 実装 / アルゴリズム / データベース / 機械学習等 |
| `STUDY_READING` | 勉強・読書 | 操作=勉強/読書、kindle/reader、章/ページ/問題集/復習/試験等 |
| `ANIME` | アニメ | アニメ/anime/第N話/オープニング/エンディング等 |
| `GAME_STREAM` | ゲーム実況 | 操作=ゲーム、ゲーム/実況/プレイ/ボス/クエスト/全滅/勝利等 |
| `USER_CONVERSATION` | 利用者との会話 | 利用者ターン（明示フラグ） |

- 判定は `SharedExperienceMemory.classify(app, work, activity, screenText, subtitle, userTurn)` の決定論的ルール。実 LLM 分類は使わない。
- 保存本文は `[共有体験:<ラベル>] <redact 済み本文>`。`Store.addDetailed(kind="episode", source="ai", work_key=MemoryKeys.workKey(work), event_key="obs:<wall36>:<hash>", source_ids=[])` で保存。
- 重複は Phase 16 `Store.write` の `(kind, body, source)` 一意性で既存行更新。Phase 17 側でも同一本文の 20 秒以内の再記録をスキップ。

## 2. 閲覧 ≠ 同意（viewing is not endorsement）

- `Experience.endorsement` は観察・会話とも常に `false`。画面を見たことや閲覧回数をキャラクターの好み・同意として扱わない。
- 嗜好・意見の更新は `PersonalityEvolution` の経験イベント（反省の証拠・明示反応）のみで、閲覧回数は入力に使わない。
- 画面由来の記録は `narrativeMemory` 同意が有効な場合のみ、会話由来は `history` 同意が有効な場合のみ保存。`Rules.confidential` に該当する画面・字幕は記録しない（`Store.write` も自動 source を拒否）。

## 3. 書き込み・検索・棄権・想起カウンタ

- 記録は `AutonomyHost.step` の実経路（opt-in 時）で、`Phase17Coordinator.optIn` が現在の観察または利用者発言を 1 件記録する。
- 検索は `SharedExperienceMemory.recall(store, query, workKey, limit, now, touch)`:
  - クエリが空または 2 文字未満なら空（棄権）。
  - `Store.searchMemories(query, Filter(workKey, "", 0, Long.MAX_VALUE, 0, "episode"), limit*4, rerank=true)` の語彙ヒットから `[共有体験:` 接頭辞のみ採用。
  - 現在ティックで記録した entry は結果から除外（自分自身を過去記憶として想起しない）。
  - 未知語・ヒットなしは空リスト（捏造しない）。
  - 使用した記憶は `Store.noteRetrievals(ids, now)` で `retrieval_count` / `last_retrieved_at` のみ更新（確信度は上げない）。
- 想起結果は (1) opt-in 時の反省証拠（`ReflectionIntegration` / `StructuredReflectionLedger` / `CognitiveCompanion`）、(2) 既存 think プロンプト末尾の参考ブロック（`AutonomyHost.model().think` の既存 1 回呼び出し内）、(3) `ChatPanel` の既存 chat コンテキスト、にのみ使う。追加 API 呼び出しはない。

## 4. 削除・同意撤回・保持

- 原記憶の削除は Phase 16 `Store.delete(id)` / `deleteWorkEntries` / `withdrawNarrativeConsent` / `clearAll` がそのまま適用される。派生記録（`reflection` / `reflection_record` / `character_event`）は schema v6 `derived_sources` 逆辺で連鎖削除され、内輪ネタ状態は `HumorStateStore` の削除フックで `deleted` になる。
- `Phase17Coordinator` は `Store.deletionGeneration()` の変化を検知して `derived_memories` から状態を再読込するため、削除済み記憶を古いキャッシュから復活させない。`Store.clearEpoch()` が変わった場合は `process` が即 `legacy` を返す。
- 自動忘却は Phase 16 `MemoryRetention` の明示保守（`ADAPTIVE` 既定 / `HIERARCHICAL` 任意）をそのまま利用し、Phase 17 から新しい自動スケジューラは追加していない。

## 5. 検証

- `Phase17PureIntegrationTest.sharedExperienceClassifiesEightTypesAndNeverTreatsViewingAsEndorsement`（8 型・endorsement=false・ラベル/接頭辞）
- `Phase17DeviceTest.optInWritesSharedExperienceToPhase16SqliteAndRecallsOnlyRelevantMemories`（実 SQLite 索引検索、関連 1 件のみ、未知語棄権、`retrieval_count` 増加）
- `Phase17DeviceTest.legacyDefault...` / `shadowMode...`（LEGACY/SHADOW で `entries`・`derived_memories`・世代が不変）
- `Phase17DeviceTest.optInReflectionPersonalityDerivedRecordsAndSourceDeletionCascade`（ソース削除で `reflection` / `reflection_record` / `character_event` が消え、再起動相当の新 coordinator で基準値復帰）
- `Phase17DeviceTest.unifiedInsideJokeStateRejectsAndDeletionPropagation`（明示拒否・削除語の永続化と復活禁止）
- `Phase17DeletionRestartDeviceTest`（プロセス kill → 再起動で entries/derived/index 復活 0）
- `Phase17SoakDeviceTest`（opt-in の連続実行で entries/derived/DB サイズ有界、未知語棄権）— 結果は `REGRESSION_REPORT.md` / `phase17_evidence/phase17_soak.log`。

## 6. 限界

- 分類はルールベースで、アプリ名や本文に手がかりがない画面は `NEWS_BLOG` にフォールバックする。
- 検索は Phase 16 の語彙（日本語 bigram/漢字 unigram/欧文語）ベースで、同義語・表記ゆれ・意味検索は限界がある。
- 実機・実ユーザーデータ・電池/PSS は未検証（専用 Android 15 エミュレーターと合成データのみ）。
- スクリーン本文の完全な機密検出は保証しない（既存 PrivacySanitizer の範囲）。

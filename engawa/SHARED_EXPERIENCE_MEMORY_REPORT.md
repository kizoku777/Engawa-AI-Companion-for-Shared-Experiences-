# Phase 18 Structured Shared-Experience Memory Report

## 1. Scope

Phase 18 adds a structured shared-experience layer on top of the canonical schema v6 memory tables
(`entries`, `derived_memories`, `derived_sources`, `deletion_tombstones`, SQLite postings index).
It is synthetic/emulator-verified; **no paid API, GPU, human evaluator or LLM judge was used**.
All new behavior is debug-only and OFF by default (`Phase18Flags`); schema v6 migration/indexing and
tombstone safety are structural data-safety changes (see `SCHEMA_MIGRATION_REPORT.md`).

## 2. Structured experiences instead of raw logs

`SharedExperienceMemory` records concise, categorized experiences, not raw conversation/observation
logs. Each record is an `entries` row with a stable `work_key`, a stable `event_key`
`shared:<category>:<eventId>`, optional validated `source_ids`, bounded importance/confidence, real
occurrence time (`Store.addDetailedAt`), and a redacted body capped at 600 characters.

| Category | Event prefix | Entry kind | Notes |
| --- | --- | --- | --- |
| Watched video | `shared:video:` | `episode` | YouTube/video shared moments |
| Watched anime | `shared:anime:` | `episode` | episode/finale impressions |
| Web / X finding | `shared:web:` | `episode` | shared articles/posts |
| Game success / failure / comeback | `shared:game_success:` / `shared:game_failure:` / `shared:game_comeback:` | `episode` | `GameOutcome` enum; labels include ゲーム成功/失敗/逆転勝利 |
| Prediction | `shared:prediction:` | `open` | statement + probability + confidence |
| Prediction outcome | `shared:prediction_outcome:` | `episode` | requires an existing prediction row; writes a `prediction_result` derived row citing `entry:<prediction>` and `entry:<outcome>` |
| Shared joke | `shared:joke:` | `episode` | writes an `inside_joke` derived row with `joke_id`/`label`/`topic` data |
| Character opinion / change | `shared:opinion:` | `long` | requires ≥1 live evidence source; stores previous opinion; writes `character_opinion` derived row |

Record rules:

- Duplicate active `event_key` is idempotent (returns existing id; no duplicate log line).
- Empty/blank summary, missing evidence for opinions, unknown prediction id, or invalid source ids
  fail closed (`-1`); no silent fabrication.
- Text is passed through `Rules.redact`; whitespace is collapsed; summary/detail/body lengths are
  bounded. Tombstoned text/sources cannot be re-added (`isTextTombstoned` + `sourceLive`).
- Uncertainty is explicit: `confidence >= 80` renders with no hedge, `55..79` with `おそらく `,
  `< 55` with `はっきりしないが（推測） `; low-confidence statements are never promoted to facts.
- If the outcome `prediction_result` or `character_opinion` derived row cannot be written, the base
  entry is deleted and `-1` returned (no orphan assertion).

## 3. Retrieval and prompt context

- Retrieval uses the durable schema v6 index (`SqliteMemorySearch`, exact BM25 + bounded reranker),
  filtered to live, unarchived rows; pending deletions fail closed (empty recall).
- `SharedExperienceMemory.recall` returns only structured `shared:` rows and adds a citation
  `[出典: entry:<id>]` plus the uncertainty hedge. `noteRetrievals` updates bounded rehearsal counters.
- `stripKnownTitles` removes titles already stored as `work_key` (including the current work title)
  from natural queries so title words do not dilute the relevance floor, while a title mentioned
  without a work filter can still match the memory body.
- **Abstention floor:** `SqliteMemorySearch.MIN_COVERAGE = 0.45` over pure Han/Latin/digit query terms
  (Han unigrams count half; Hiragana-only queries fall back to all terms). It rejects unknown natural
  questions that only share particles/noise. This is a heuristic tuned on synthetic data; see
  `FAILURE_CASES.json` for residual risk and the kanji↔kana limitation.
- `context(store, query, work, now, maxItems, maxTokens)` default: at most **3 items / 240 estimated
  tokens** (using `CallBudget.estimateTokens`), never the full memory store.
- **Product wiring:** `CompanionMemory.promptContext` appends this cited context only when the
  debug preference `phase18MemoryContext` is ON (`Phase18Flags`, default OFF). Recording, retention
  maintenance and cognition bridge calls are opt-in APIs; no automatic background scheduler or UI/
  character change was added.

## 4. Forgetting, consolidation and deletion

- `SharedExperienceMemory.consolidate(store, now, policy)` calls schema v6 `Store.applyRetention`
  (default `ADAPTIVE`, capacity 200, ttl 30 days only used by FIXED_TTL). Automatic forgetting is
  **soft** (`archived=1`): rows stay visible/exportable, are hidden from search/recall, and pinned
  rows are protected from archiving. Explicit user delete remains physical and tombstones win over pins.
- `ARCHIVED` rows are excluded from retrieval, and `consolidate` is explicit/opt-in (no automatic
  scheduled job or new user setting).
- Deleting a source entry/work transitively removes derived `prediction_result`/`inside_joke`/
  `character_opinion` rows and index postings; the Phase 16 feature caches (humor/reflection JSON) are
  synchronized via `Phase16DeletionHooks`. Deletion markers/restart recovery are schema v6 tests.
- Supplementary forgetting-policy simulation (`Phase16RetentionSimulationTest`, JVM, 5 seeds × 30/90/365/
  1095 days; `quality/phase18/retention_results.json`): `ADAPTIVE` kept important recall at 10/10 seeded
  runs at every horizon with old-noise retention 0 and bounded active rows (avg 73 → 199.6 → 272.6 →
  445.8 at 30/90/365/1095 days), versus `CURRENT` growing to 2,391 active rows and `LRU` / `FIXED_TTL`
  losing important recall (LRU 0.222/0.073 important recall at 365/1095 days; FIXED_TTL 0.444/0.028 at
  90/1095 days). `HIERARCHICAL` kept important recall 1.0 at 1095 days with ~5 digest summaries but
  medium recall fell to 0.25 because archived originals are hidden from retrieval. All policies showed
  pinned_loss 0, resurrections 0 and deleted_active 0 in this synthetic simulation.

## 5. Evaluation results (Android 15 emulator, synthetic data)

### 5.1 Natural Japanese search evaluation (6,017 memories: 17 structured + 6,000 noise)

Source: `quality/phase18/phase18_natural_search_eval.json`
(`Phase18SearchEvaluationDeviceTest`, opt-in `-e phase18Eval 1`). Index rebuild: 2,394 ms.
Baseline `baseline_rows500` = legacy newest-500 candidate window + `MemoryRank.score`.

| Category | Cases | General index hits@10 | Product top-1 | Product abstain correct | Hedge correct |
| --- | --- | --- | --- | --- | --- |
| direct natural questions | 12 | 12 | 12 | — | 1/1 |
| work-title omission / paraphrase | 8 | 8 | 8 | — | 1/1 |
| orthographic variants (width, punctuation, spaces, katakana-hiragana) | 10 | 10 | 10 | — | — |
| old-vs-recent / importance selection | 4 | 4 | 4 | — | — |
| unknown questions | 6 | — | — | 6/6 | — |
| kanji↔kana limitation (`トウダイ` vs 灯台) | 1 | — | — | 1/1 (expected abstain) | — |
| **Total** | **41** | **34/34 (100%)** | **34/34 (100%)** | **7/7 (100%)** | **2/2 (100%)** |

- Legacy baseline top-10 recall on the 34 expected-memory cases: **0/34** (curated rows fall outside
  newest 500 once noise is present). Phase 18 general/product hit@10 and top-1 both **34/34**.
- False grounding: **0** on the 7 abstain cases. Query latency (general search + product recall,
  combined) p50 **22.441 ms**, p95 **69.217 ms**, p99 **289.149 ms** on the emulator
  (`quality/phase18/phase18_natural_search_eval.json`, final run).
- `index_rebuild_ms` and latency are emulator x86_64 framework SQLite/Java, not physical device.
- Documented limitation: kana-only reading `トウダイ` does not match kanji `灯台` without a reading
  dictionary; the evaluation expects abstention and the system returns no match rather than guessing.
  Full-width/half-width (NFKC) and Katakana↔Hiragana folding work (`ＮＨＫ`/`NHK`, `コーヒー`/`こーひー`).

### 5.2 Virtual long-term usage and Japanese conversation comparisons

Sources: `quality/phase18/phase18_longterm_eval.json`,
`quality/phase18/phase18_conversation_comparisons.csv`
(`Phase18LongTermEvaluationDeviceTest`). Fixed wall-clock `now`; each checkpoint seeds recent shared
experiences (1–25 days old) plus long-term important events anchored at day 1/5/8/12/15/20 and low-value
shared chatter from the start of usage; synthetic timestamps encode the virtual day.

| Checkpoint | Shared active / archived after `consolidate(ADAPTIVE)` | Low-value shared archived | Long-term important alive | Comparisons | Expected-memory / abstain | Hit / citation / abstain / hedge |
| --- | --- | --- | --- | --- | --- | --- |
| 30 days | 25 / 0 | 0/4 (all younger than ~35-day archive threshold) | 6/6 | 30 | 28 / 2 | 100% / 100% / 100% / 100% |
| 90 days | 21 / 4 | 4/4 | 6/6 | 30 | 26 / 4 | 100% / 100% / 100% / 100% |
| 365 days | 21 / 4 | 4/4 | 6/6 | 30 | 26 / 4 | 100% / 100% / 100% / 100% |
| 1095 days | 21 / 4 | 4/4 | 6/6 | 30 | 26 / 4 | 100% / 100% / 100% / 100% |
| **Total** | — | 12 low-value archived | 6/6 at every checkpoint | **120** | **106 / 14** | **100% / 100% / 100% / 100%** |

- Phase 18 memory context hit/citation/abstention/uncertainty-hedge rates: **100%** on 120 comparisons
  (106 expected memories + 14 abstention cases incl. archived low-value noise and unknown questions).
- Baseline context (empty, no long-term shared memory): 0/106 grounded expected memories by
  construction; cannot ground yesterday's video, correct predictions, old game moments or opinions.
- Context length: avg **36.825 estimated tokens**, max **70** (cap 240), across 120 comparisons.
  Per-checkpoint averages: 40 / 35.767 / 35.767 / 35.767 tokens.
- Unshared low-value noise retention-volume probe archived 0/22/20/7 rows at 30/90/365/1095 days
  (the probe seeds a checkpoint-dependent number of rows to keep runtime bounded; shared low-value
  chatter shows the 4/4 archival consistently from day 90 onward).
- Virtual timeline, synthetic data only: not real multi-year usage or physical-device measurement.
  See `FAILURE_CASES.json` (P18-F04).

### 5.3 Reflection evidence accuracy and memory-humor appropriateness

See `REFLECTION_AND_HUMOR_COMPARISON.md` and
`quality/phase18/phase18_reflection_humor_eval.json`:

- 32 reflection cases: 22/22 expected reflections created, required evidence cited and in
  `evidenceFor`, 36/36 cited source ids valid/live, 0 fabricated citations, 4/4 corrections,
  4/4 timing-gated non-speakable, 8/8 unknown abstained, 2/2 deleted-source refused.
- 46 humor cases: 12/12 positive opportunities produced memory-grounded jokes with citations;
  0 safety violations across repeat cooldown (6), explicit rejection (8), interruption gates (8),
  unknown/no-memory (8) and deleted-memory (4) scenarios.
- **No human evaluation** of naturalness, insight or funniness was performed.

### 5.4 API cost / budget

See `API_BUDGET_REPORT.md` and `quality/phase18/phase18_longterm_eval.json` -> `cost_projection`,
`budget_simulation`:

- Context average 36.825 tokens, max 70, hard cap 240. Under the 60h/month schedule
  (chat every 150s + memory every 900s = 1,680 attempts), peak-price input-cost upper bound for
  context is **¥2.7840/month average**, **¥18.144/month max (240 tokens every attempt)**, vs the
  ¥500/month ceiling (assuming 1,200 base prompt tokens, 220 output tokens).
- 60-hour `UnifiedBudgetGuard` simulation (local reserve/settle, no API): baseline spent ¥276.9779
  (¥223.0221 remaining, 4,182 accepted calls, 858 rejected at bucket/cap); with max 240 context tokens
  added to every chat/memory reservation: spent **¥287.4755** (¥212.5245 remaining, 4,182 accepted,
  858 rejected), still ≤ ¥500. (Cache-hit split held constant and no provider usage is claimed.)

### 5.5 Memory search benchmark at 1k / 10k / 100k / 300k

`Phase16MemorySearchBenchmarkDeviceTest` (`-e phase16Bench 1 -e phase16BenchScales 1000,10000,100000,300000`)
on the dedicated emulator, synthetic dataset with 10 important/pinned gold rows + noise; raw JSON under
`quality/phase18/memory_search_benchmark_*.json`, full 24-row table in `MEMORY_SEARCH_BENCHMARK.csv`.
Methods: A in-memory NarrativeRecall cap 5000; B legacy newest-500 `Store.related` + `MemoryRank.score`;
C SQLite LIKE substring scan; D durable SQLite postings + exact BM25 lexical only; E postings + filters
lexical; F postings + filters + lightweight linear reranker.

| Scale | Build ms | Index build ms | DB size (MiB) | Gold Recall@10 D/E/F | B legacy Recall@10 | D p50/p95/p99 ms | F p50/p95/p99 ms | Unknown abstained / deleted resurrections |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1,000 | 467 | 1,046 | 1.64 | 1 / 1 / 1 | 0 | 3.495 / 6.651 / 11.580 | 2.499 / 5.103 / 7.115 | true / 0 |
| 10,000 | 1,862 | 6,029 | 15.79 | 1 / 1 / 1 | 0 | 2.551 / 3.939 / 4.513 | 2.070 / 3.516 / 3.963 | true / 0 |
| 100,000 | 16,012 | 56,556 | 163.62 | 1 / 1 / 1 | 0 | 2.509 / 4.279 / 4.721 | 2.343 / 3.862 / 5.668 | true / 0 |
| 300,000 | 51,073 | 183,562 | 497.61 (521,756,672 B) | 1 / 1 / 1 | 0 | 2.554 / 4.195 / 4.408 | 2.249 / 4.261 / 5.458 | true / 0 |

At 300k: 51.1 s insert + 183.6 s index build; postings 12,599,940; Java heap ~30.95 MB. At 300k, legacy
newest-500 recall is 0 (p50 970 ms), LIKE scan p50 380 ms (recall 1), in-memory NarrativeRecall p50
7.9 ms (recall 1 but loads all rows in memory; not durable). Durable postings (D/E/F) keep ~2–3 ms p50
and 4–6 ms p95 with 1.0 important recall and zero deleted/unknown hits. Numbers are Android 15 x86_64
emulator framework SQLite/Java, not physical-device PSS/battery/thermal measurements; see
`FAILURE_CASES.json` P18-F08.

## 6. Limitations and honest failure cases

1. No human or LLM-judge evaluation; positive humor/reflection text is rule/template-based.
2. Kanji↔kana reading variants are not matched; abstention is intentional (no reading dictionary).
3. Abstention floor is a synthetic-tuned heuristic; residual false-negative/false-positive risks
   remain (`FAILURE_CASES.json` P18-F01/F02).
4. Virtual long-term checkpoints are timestamp simulations with a small synthetic dataset; adaptive
   retention keeps all memories younger than ~35 days, so no low-value row archives at 30 days; soft
   archive (`archived=1`) is not physical deletion.
5. Emulator x86_64 only; no physical Motorola edge 40, no live API billing, no GPU/embedding model.
6. No automatic background ingestion/retention scheduler; flags are debug-only default OFF, and
   character/UX code of other teams is untouched.

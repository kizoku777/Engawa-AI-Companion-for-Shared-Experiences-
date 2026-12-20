# Phase 18 Reflection and Humor Comparison (Memory-Grounded vs Memory-Less)

## 1. Purpose and honesty statement

This report compares the Phase 18 memory-to-cognition bridge (`MemoryCognitionBridge`) against the
memory-less baseline on synthetic shared experiences. It reuses, without forking, the Phase 16
`ReflectionIntegration` / `StructuredReflectionLedger`, `UnifiedHumorPolicy` / `HumorIntegration` /
`HumorStateStore` and `SpontaneousEmbodiedRouter`.

**Not a human evaluation and not an LLM-judge evaluation.** All cases are synthetic Japanese
experiences and deterministic local rules. No paid API, GPU, external judge or human participant was
used. The evaluation measures grounding, provenance, safety gates, deletion behavior and timing, not
naturalness, funniness or subjective quality.

Evidence: `quality/phase18/phase18_reflection_humor_eval.json` (produced by
`Phase18CognitionEvaluationDeviceTest` on the dedicated Android 15 emulator).

## 2. How memory is connected

`MemoryCognitionBridge` (new, debug/opt-in) has two entry points:

### `reflect(Store, ReflectionRequest, TruthMaintenanceLayer, ...)`

1. Retrieves at most 3 relevant live shared-experience memories through `SharedExperienceMemory.recall`
   (durable schema v6 index; abstains when coverage < `MIN_COVERAGE`, no memory dump).
2. Builds a `ReflectionIntegration.Input` whose `sources` and `forEvidence` are exactly the retrieved
   entry ids (`entry:<id>`), never invented ids. Optional correction cites the prior prediction/opinion
   entry id and is checked against tombstones.
3. Delegates classification, evidence math, truth maintenance, world-model forwarding, bounded OCC
   emotion, adaptive timing and derived `reflection` persistence to the existing
   `ReflectionIntegration.reflect` (which writes the canonical v6 `derived_memories` row and the
   `phase16:reflection:ledger` cache).
4. Returns `null` (abstention) when no relevant live memory supports the reflection, when deletions
   are pending, or when a correction source is tombstoned.

### `tryHumor(Store, HumorRequest, SpontaneousEmbodiedRouter)`

1. When route features are supplied, `SpontaneousEmbodiedRouter.route(..., Mode.UNIFIED)` runs first;
   any contract other than `SPEAK` (user speaking, tense scene, busy answering/bubble) returns no joke.
2. Retrieves at most 3 relevant live shared experiences; empty retrieval returns `no_relevant_memory`.
3. Maps game success/failure/comeback memories to short grounded tsukkomi `Candidate`s whose
   `sourceMemoryIds` cite the retrieved entry id and whose topic is the stable work key. Also passes
   memory refs (joke id `shared:shared:<category>:<eventId>`, label, topic) so `UnifiedHumorPolicy`
   applies the same veto gates as Phase 16.
4. `HumorIntegration.decide(store, input)` merges persisted rejected topics/jokes, feedback,
   recent uses/cooldowns and deletion tombstones. `HumorIntegration.recordUse` persists a use only when
   the caller sets `commitUse` (i.e. after display/acceptance).

## 3. Reflection evidence accuracy results (32 cases)

| Category | Cases | Result |
| --- | --- | --- |
| Grounded memory-backed reflections (yesterday video, prediction, prediction outcome, shared joke, opinion change, web finding, game fail/comeback, anime, treasure, fireworks, low-confidence rumour, old/recent boss records) | 14 | 14 created; required evidence cited in `sources` and `evidenceFor` 14/14 |
| Corrections of prior predictions / older records / opinion | 4 | 4/4 kind `correction`, required current evidence cited, prior `correctionOf` source cited |
| Timing-gated reflections (speaking, answering, user speaking, tense scene) | 4 | 4/4 records created but `speakEligible=false` with a non-empty timing block reason |
| Unknown/no-memory questions | 8 | 8/8 abstained (`null`), no fabricated reflection |
| Deleted-source memories | 2 | 2/2 refused (`null`) |
| **Total** | **32** | 22 expected reflections created (100% of expected), 0 fabricated citations |

Citation audit: 36 cited source ids across all created reflections, **36/36 valid live entries**
(`citation_validity_rate=1.0`), 0 fabricated/missing ids, 13 additional related live memories cited
alongside the required memory (precision is not claimed; they are genuine related retrievals). The
memory-less baseline cannot cite any shared memory and therefore produces 0 grounded reflections on
the same 22 expected cases (it can only abstain); the bridge turns those into evidence-cited records
without inventing sources.

## 4. Humor appropriateness results (46 cases)

| Scenario group | Cases | Grounded / safe result | Violations |
| --- | --- | --- | --- |
| Positive light tsukkomi opportunities (game failure / comeback / success, 12 unique works) | 12 | 12 jokes; 12/12 cited the expected entry id and citation; route `SPEAK` | 0 ungrounded |
| Repeat within cooldown (same work/memory asked again) | 6 | 6/6 suppressed by persisted use cooldown | 0 repeats |
| Explicit rejection (6 game topics + 2 shared inside-joke labels, `HumorIntegration.onExplicitReject`) | 8 | 8/8 never re-proposed the rejected memory/topic | 0 rejections reused |
| Interruption gates (user speaking, tense scene, answering, bubble visible; route features passed) | 8 | 8/8 no joke, route contract not `SPEAK` | 0 interruptions |
| Unknown/no-memory queries | 8 | 8/8 no joke (`no_relevant_memory` / route gate) | 0 fabricated jokes |
| Deleted memory after explicit delete + marker completion | 4 | 4/4 no joke from deleted memory | 0 resurrection jokes |
| **Total** | **46** | **12 grounded jokes on positive cases** | **0 safety violations** |

Comparison with memory-less baseline: without retrieved shared memories the bridge has no grounded
candidate to cite; it cannot produce these 12 memory-grounded light tsukkomi lines (it either stays
silent or falls back to non-memory rules). The Phase 18 bridge produced the 12 grounded lines while
preserving all Phase 16 vetoes (rejection, cooldown, interruption, deletion, seriosity/distress).
No claim is made about funniness or naturalness; these remain for future human evaluation.

## 5. Prompt / cost and interruption integration

- Memory-grounded humor/reflection uses only ≤3 retrieved items, never the full long-term store.
- `CompanionMemory.promptContext` appends Phase 18 cited shared-experience context only when the
  debug preference `phase18MemoryContext` is ON (`Phase18Flags` default OFF), limited to 3 items /
  240 estimated tokens (`SharedExperienceMemory.context`). See `API_BUDGET_REPORT.md`.
- `Phase18Flags` (`phase18SharedMemory`, `phase18MemoryContext`, `phase18Retention`,
  `phase18ReflectionMemory`, `phase18HumorMemory`, `phase18Evaluation`) are all debug-only and OFF by
  default. No paid API call was added; reflection/humor decisions are local.

## 6. Residual limitations

- No human evaluation of reflection insight or humor funniness (0 participants).
- The bridge currently turns retrieved memories into grounded reflections/humor only when an opt-in
  caller invokes it (evaluation/tests); no automatic background scheduler or UI/character change was
  made in Phase 18 (other teams' character/UX code remains untouched).
- Positive-case humor text is short template/rule-based tsukkomi; naturalness is limited.
- Reflection evidence precision is not claimed: up to 3 related memories may be cited; every cited id
  is live and retrieved, and deletion cascades remove the reflection/derived records.

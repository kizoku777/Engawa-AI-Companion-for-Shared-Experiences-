# Phase 16 Unified Architecture

## 1. Design principle

Phase 16 is an **integration layer, not a new subsystem**. It reuses existing product modules, SQLite, narrative key/value storage, animation assets and consent/budget gates. No new database, schema version bump, embedding model, native library, Android permission or default behavior was added. Every new capability is behind an independent debug-only flag defaulting OFF; `LEGACY` and the existing 53-action rendering path remain the fallback.

## 2. Component map

```
                 ┌────────────────────────────────────────────────────────────┐
                 │                         MuseOverlay                         │
                 │  observation loop / acoustic callback / DecisionTrace      │
                 └───────┬─────────────────────┬──────────────────┬───────────┘
                         │ (debug opt-in)      │ (debug opt-in)   │ (always)
                         ▼                     ▼                  ▼
             UnifiedExperienceController   Stage11AcousticGate   Store deletion
             │  perception router           (YAMNet hits gate)   hooks → ledgers
             │  embodied router                    │
             │  humor policy                       ▼
             │  reflection outcome         Stage8/AcousticEvents
             │  escalation plan
             ▼
   ┌────────────────────────────── existing reused modules ──────────────────────────────┐
   │ SpontaneousSpeechGate + HybridSpontaneousSpeechPolicy + EmbodiedReactionScheduler   │
   │ BodyEvidenceGate + SpontaneousEmbodiedBridge + EmbodiedBody (53 existing clips)      │
   │ UnifiedPerceptionRouter (ML Kit OCR/accessibility text, ScreenChangeAnalyzer flags, │
   │   RuntimeBudget tier, consent prefs) — no model weights bundled                     │
   │ UnifiedHumorPolicy ── TinyHumorModel (advisory TSV assets) ── HumorStateStore        │
   │ ReflectionIntegration ── TruthMaintenanceLayer, NarrativeUnderstanding,             │
   │   WorldModelSession, OccAppraisal, AdaptiveProfile, ReflectionTiming                 │
   │ UnifiedEscalationRouter ── DeepSeekContextBridge prefix / DeepSeekProtocol contract  │
   │ UnifiedBudgetGuard ── ApiUsage price/FX, UsageBudget settlement in Ai              │
   │ UnifiedMemoryLedger / StructuredReflectionLedger / HumorStateStore                  │
   │ NarrativeMemory / NarrativeRecall / CompanionMemory / MemoryArchive / Store         │
   └─────────────────────────────────────────────────────────────────────────────────────┘
                         │
                         ▼
        Existing narrative key/value table in muse.db (no schema change)
          phase16:memory:ledger     derived records + source_ids + tombstones/hashes
          phase16:reflection:ledger structured reflection records (max 64)
          phase16:humor:state       inside-joke states, rejections, feedback
          phase16:budget:ledger     monthly bucket spend/holds/token dimensions
```

## 3. Data contracts

### 3.1 Persistence keys (existing `narrative` table only)

| Key | Owner | Bound | Contents |
| --- | --- | --- | --- |
| `phase16:memory:ledger` | `UnifiedMemoryLedger` | 512 derived, 4096 deleted sources/hashes/works | derived id/kind/text/source_ids/work/generation/importance/pinned; deleted source ids, 16-hex text hashes, deleted works. Never raw deleted text. |
| `phase16:reflection:ledger` | `StructuredReflectionLedger` | 64 records | id/kind/claim/status/truth_status/confidence/prior/evidenceFor/evidenceAgainst/sourceIds/relatedQuestions/comparisons/alternatives/prediction/correction/bounded emotion/preference/relationship dims/createdAt/availableAt/revision. |
| `phase16:humor:state` | `HumorStateStore` | 128 jokes, 128 feedback, rejection set | joke id/topic/label/sourceMemoryId/workKey/state/useCount/positive/negative/reject/unknown/feedbackEma/recentUses/rejected/deleted; permanent rejected topics + aliases. |
| `phase16:budget:ledger` | `UnifiedBudgetGuard` | 4 buckets, current month holds | month, spent micro-yen, per-bucket spent, holds (callId/bucket/model/hold/at/estimates), call/rejected/unknown counts, token totals (input/output/reasoning/image/cacheHit), clamped overflow. |

All four keys are deleted with `Store.clearAll`/pending wipe because `narrative` is deleted; stale narrative handles are already epoch-guarded by `Store.narrative()`. Deletion hooks receive the Store's own narrative handle, not another Store singleton.

### 3.2 Source id convention

`entry:<Store row id>` (numeric strings canonicalize to this), `work:<key>`, `title:<title>`, `derived:<ledger derived id>`, `ep:<episodic id>` or other opaque ids. `putDerived` requires non-empty canonical source ids; a tombstoned source or deleted text hash blocks creation. Deleting `entry:N` transitively removes records whose `source_ids` reference `entry:N` or any removed `derived:<id>`; removed derived text hashes are also tombstoned. `onWorkDeleted` additionally removes records bound to the work key/title.

### 3.3 Deletion contract

1. `Store.delete(id)`/`deleteWorkEntries`/`deleteWorkEntries(title)` commit existing durable deletion markers and then delete rows.
2. Ledger tombstone (id + hash only) is written; derived chain is purged; humor/reflection hook purges their records and marks inside jokes deleted.
3. `Store.importMemories` and `Store.write(source=import)` reject tombstoned text hashes (no backup resurrection). This intentionally updates the former `StoreTest` expectation that a deleted row could be re-imported; the Phase 15 deletion contract states re-importing deleted text is tombstoned by hash.
4. `Store.clearAll`/startup recovery clears narrative (all Phase 16 ledgers), prefs, usage, entries, episodic DB; budget ledger test confirms zeroed summary.
5. `NarrativeMemory.forgetStoredText` also removes matching story events/facts and rebuilds digests from surviving leaves.

### 3.4 Vector / reranker integrity

`EpisodicMemoryEngine.loadChunkVectorsValidated` checks every persisted chunk vector: finite values, length 1..4096, dimension equal to `textCfg.embeddingDim` (or dominant valid dimension when an external `DenseEmbeddingProvider` is configured). Invalid/mismatched vectors are deleted (`deleteChunkVector`) and counted in `invalidVectorsDropped()`. Vector scoring skips non-finite/mismatched query or stored vectors. The GPU lab reranker/embeddings are NOT imported.

## 4. Runtime flow contracts

- **Spontaneous/embodied:** `SpontaneousEmbodiedRouter.route(Input, Mode)` returns one `Output` with `contract ∈ {SPEAK, SILENT_EMBODIED, IGNORE}`. LEGACY returns the supplied legacy decision untouched with zero side effects. SHADOW compares counters only and returns legacy. UNIFIED applies hard guards (consent/stop/deletion/busy/user speaking/duplicate evidence/budget/tense-without-narrative) before Hybrid policy; a SILENT_EMBODIED result is only emitted if a scheduled clip exists in `EmbodiedBody.known()` and the evidence id is not already in `BodyEvidenceGate`; `confirmDisplayed` commits only after real display.
- **Humor:** `UnifiedHumorPolicy.decide(Input, TinyHumorModel)` runs rule candidates + external/LLM candidates through `candidateVetoes` (single path). Hard gates: consent/stop/deleted context, user speaking, distress ≥.6, seriousness ≥.6, low receptivity ≤.2, boredom ≥.7, explicit rejection (incl. missing metadata fail-closed), deletion closure, negative feedback/boredom, grounding (memory source required; quote cues require source), fabricated quotes, toxic/injection candidates, duplicate/topic 14-day cooldown. A tiny model can only abstain (`model_abstain_safe`) after hard gates; it can never lift a veto.
- **Reflection:** `ReflectionIntegration.reflect(...)` requires live sources and separates fact/inference/hypothesis; evidence for/against are fed to `TruthMaintenanceLayer.derive` (counter under separate derived id), corrections call `truth.retract(correctionOf)`, facts/predictions are forwarded to `WorldModelSession`, open mysteries and bounded `OccAppraisal` reading are included, `AdaptiveProfile` supplies preference/timing scale, `ReflectionTiming.blockReason` gates display, and both `StructuredReflectionLedger` and `UnifiedMemoryLedger.putDerived` persist cited records. Pure local, zero network.
- **Perception:** `UnifiedPerceptionRouter.plan` detects X/YouTube/Web/ReadingStudy/Anime/Game, extracts/filters lines (ads/nav/comments skipped, handles redacted, PII `Rules.redact`), computes 64-bit simhash dedupe within 5 s after extraction, and gates cloud text/image/multi-frame by observe/share/vision consent, offline/device-only, and `RuntimeBudget.Tier`. Platform contracts for X/Web are explicitly `social_web:*_contract_v1` because the research branch is `in_progress` (no research extractor/model integrated). `Stage11AcousticGate` drops all audio contribution when audio is unavailable, uses high .56/low .28 thresholds, 160 ms min, 400 ms merge gap, 1500 ms refractory, and ASR opens only with audio+VAD speech+≥600 ms gap; `speechReactionAllowed()` is always false.
- **Escalation:** `UnifiedEscalationRouter.plan` picks exactly one of `LOCAL_ONLY`, `TEXT_ONLY`, `IMAGE_TEXT`, `MULTI_FRAME_TEXT`, `NO_SEND`. It never relaxes consent/offline/device/tier/budget; multi-frame requires high importance/ambiguity/budget/tier FULL/supported video. Screen data is wrapped as `untrusted_screen_data` with injection markers neutralized and PII redacted; system prefix is the existing `DeepSeekContextBridge.STABLE_SYSTEM_PREFIX`; single-flight helper and existing `Ai.current` remain.
- **Budget:** `UnifiedBudgetGuard` uses micro-yen integers, `MONTHLY_CAP_MICRO_YEN = 500 * 10^6`, buckets `IMAGE_CONTEXT=250`, `CHAT_SPONTANEOUS=120`, `MEMORY_REFLECTION=80`, `RESERVE=50` (reserve not chargeable by normal calls). `reserve` computes conservative peak-price hold including 1024 image tokens + max output and rejects if bucket or monthly cap would be exceeded **before** persisting a hold; `settle` charges reported tokens using `ApiUsage.price(time)` and `ApiUsage.JPY_PER_USD=150`, records input/output/reasoning/image/cache-hit dimensions, releases rejected/not-sent holds, keeps conservative hold for unreported post-send attempts, clamps provider overflow to the cap and records `clamped_overflow_micro_yen`.

## 5. Rollout / release safety

- All 10 flags default false; `Phase16Flags.enabled/set` require `BuildConfig.DEBUG`. Device test verifies default OFF and LEGACY modes.
- `SpontaneousEmbodiedRouter.resolveMode`: only `shadow`/`unified` in debug + flag; anything else -> `LEGACY`. `SpontaneousSpeechIntegration` remains LEGACY default, debug-only SHADOW; `DISTILLED` is unreachable.
- Existing `BuildConfig` release compile succeeds; no signing secrets were added and release APK signing remains unconfigured (CI release job skipped as before).
- Character/UX integration (`fix/portable-character-visual-quality`, `feature/immersive-veranda-ux`) is intentionally **held**: no changes to bubble/veranda/onboarding/settings, no assets imported, no interference with other worktrees. The existing 53 actions and animation stack are untouched and asserted.

## 6. Known limits

- Tombstones store hashes/ids, not raw text. Exact deleted text and derived records are reliably blocked; a semantically paraphrased new memory that does not contain the deleted text/labels cannot be detected without an embedding model (not permitted in this phase).
- A corrupt ledger JSON fails closed for derived creation and hides derived records; deletion hooks still append new tombstones, losing unreadable historical tombstones.
- `Store.relatedCandidates` is capped at 2000; query-word matches are prioritized, then newest rows. Extremely large stores with zero query-token matches cannot surface arbitrary old rows (latency bound trade-off).
- `UnifiedBudgetGuard` is an estimate/guard using provider-reported token counts and pinned FX; actual billing may differ. Provider usage above the conservative hold is clamped to the cap and surfaced as overflow metadata rather than exceeding ¥500 in the ledger.
- No human evaluation, no real-device run, no paid API verification; see `FAILURE_CASES.json`.

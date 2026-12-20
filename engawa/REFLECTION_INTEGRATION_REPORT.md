# Phase 16 Structured Reflection Integration Report

## 1. Scope and decision

Phase 2 connects the existing cognition modules into a single local structured reflection pipeline instead of adding a second world model, emotion engine or database. Classification in `MASTER_INTEGRATION_MATRIX.csv`: existing truth/narrative/OCC/profile/timing modules remain **A** (already product, unchanged behavior when flags off); the new `ReflectionIntegration` path is **B** (debug opt-in `phase16Reflection`).

No always-on DeepSeek/AI call is made. Reflection is local, deterministic, bounded, source-cited and deletion-propagated.

## 2. Implemented modules

### `StructuredReflectionLedger` (`phase16:reflection:ledger`)
- Stored in existing `narrative` key/value table, max 64 records (oldest trimmed), corrupt JSON loads empty.
- Each record separates kind: `fact`, `inference`, `hypothesis`, `question`, `comparison`, `opinion`, `prediction`, `correction`.
- Fields: `evidence_for`, `evidence_against`, `source_ids`, `related_questions`, `comparisons`, `alternatives`, confidence/prior, status, `truth_status`, prediction/outcome/correctionOf, world record/prediction ids, bounded emotion (dominant, intensity 0..1, valence -1..1, arousal 0..1), preference metadata, relationship dimensions (familiarity/sharedTopics/humorReceptivity/closeness/comfortWithSilence each 0..1), `created_at`, `available_at`, revision.
- `live(p, now)` only returns `available_at <= now` and purges records whose sources/text were deleted.
- `onSourceDeleted` / `onWorkDeleted` remove records citing the deleted entry/work or matching deleted work/title.

### `ReflectionIntegration.reflect(...)`
Connects every required module:
- **Fact/inference/hypothesis separation:** `classifyKind` returns `fact` only when observed AND user-confirmed AND has supporting evidence AND no counter-evidence; observed without confirmation remains inference/hypothesis; evidence on both sides is hypothesis/contested. Requested question/comparison/opinion/prediction/correction kinds preserved.
- **Evidence for/against and confidence:** confidence = prior + .12×min(4,for) − .18×min(4,against), clamped 0..1; fact ≥0.90; contested ≤0.49. `TruthMaintenanceLayer.derive` registers supporting justification; counter-evidence registers separate derived node; truth layer state read via `truthOf`/`holdsAt` and contested state clamps confidence ≤0.49. Correction retracts `correctionOf` in the truth layer.
- **Questions/comparisons/opinions/predictions:** structured alternatives/comparisons stored; open `NarrativeUnderstanding` mysteries appended to `relatedQuestions` (local, availability respected); prediction forwarded to `WorldModelSession.recordPrediction` with id retained; confirmed fact forwarded to `WorldModelSession.recordFact` with event id retained; opinion/relationship dimensions retained and bounded.
- **Bounded emotion:** optional `OccAppraisal.Input` appraises through existing `OccAppraisal` or reads decayed `peek(now)`; dominant/intensity/valence/arousal clamped; neutral when low. No second emotion engine and no unbounded accumulation.
- **Preferences/relationship:** reads existing `AdaptiveProfile.resolvedValue(DOMAIN_FREQ/DOMAIN_FOCUS)` (explicit user settings only), records preference domain/label/value metadata and derives `PersonalAdaptationPort.timingScale` for `ReflectionTiming` (quiet focus 1.5×, brief 1.25×, else 1.0×); unknown values are not invented. Include familiarity/shared topics/humor receptivity/closeness/comfort with silence bounds.
- **Timing:** `ReflectionTiming.blockReason(now, targetKey, speaking, answering, bubbleVisible, userSpeaking, mediaDialogue, tense, conservePower, port)` gates `speakEligible`; `spoken` recorded when caller marks actual display. Busy/speaking/tense/power/cooldown/repeat/rate limit reasons returned as numeric-safe codes.
- **Persistence and deletion:** requires at least one non-empty source id; refuses tombstoned source/text; `StructuredReflectionLedger.upsert` + `UnifiedMemoryLedger.putDerived("reflection", claim, sourceIds, ...)`; Store deletion removes both records via ledger hook (`onSourceDeleted` + transitive derived closure). The derived record sits in the memory ledger with the same `source_ids`.

### `ReflectionIntegration.promptContext(p, now, limit)`
Returns bounded cited lines for live records (`[kind] claim (confidence, status, truth, evidence for/against, bounded emotion, preference, sources)`); appended to the autonomous observation `storyNote` in `MuseOverlay` only when `phase16Reflection` is enabled. Raw text is passed through `Rules.redact` on display; persisted claims go through callers' sanitized sources in product hook (tests use synthetic Japanese strings).

## 3. Tests executed

`Phase16ReflectionIntegrationTest` (5 tests):
1. fact/inference/hypothesis classification; ungrounded reflection (no source) rejected.
2. full connection of TruthMaintenanceLayer, NarrativeUnderstanding, WorldModelSession, OccAppraisal, AdaptiveProfile, ReflectionTiming; open mystery becomes question; appraisal bounded; adaptive preference recorded; timing 1.5× quiet scale blocks second attempt at 100 s with `COOLDOWN` (neutral timing allows); prompt context contains claim/evidence/source citation.
3. confirmed fact forwarded to `WorldModelSession.recordFact`, prediction forwarded to `recordPrediction`, correction retracts evidence in truth layer (`UNRESOLVED`).
4. evidence against contests truth state and clamps confidence ≤0.49; deletion removes reflection + derived memory record; new reflection with deleted source/text refused; work deletion purges work-bound record.
5. timing blocks busy/user speaking/tense/power-save; corrupt JSON falls back empty.

Related tests: `Phase16UnifiedExperienceTest` selects local reflection as SPEAK (`classification=reflection`, `apiCall=false`, deletion eligibility contains `entry:1`); full JVM suite and Android runtime pass (see `REGRESSION_REPORT.md`).

## 4. Limitations

- Reflection quality/naturalness is not human-evaluated; only structural, safety, bound, timing and deletion invariants are verified.
- Truth layer integration depends on the shared Ev log having matching evidence ids; missing antecedent claims leave `truthStatus` unresolved without inventing support (intended).
- No deep LLM deliberation is called; complex narrative interpretation remains future opt-in and must reuse consent/budget/escalation.
- Emulator/Linux JVM only; no physical device battery/thermal measurement of reflection path separately (covered by general emulator soak only).

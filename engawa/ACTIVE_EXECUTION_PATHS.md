# Phase 16 Active Execution Paths

This document proves that Phase 16 is not a set of unreferenced classes: every capability has one real entry point, input contract, decision module, output, next step, user-visible result, activation condition, fallback, and deletion-eligibility rule. All Phase 16 activation flags default **OFF** and are debug-only; with flags OFF the pre-existing LEGACY paths run unchanged.

## 1. Observation / unified experience path (`phase16Experience`)

```
MuseOverlay.evaluate(frame, attempt)
  ├─ (flags OFF default) -> existing CompanionPolicy.Gate/SpontaneousSpeechIntegration/Ai path unchanged
  └─ (phase16Experience=true, debug only)
       -> unifiedExperienceStep(frame, situation, gateSignals, gate, gateBudget, gateQuiet, gateAt, wallNow)
            StepInput {
              perception: UnifiedPerceptionRouter.Input (frame.app/activity/title/text/image, consent, tier)
              embodied:   SpontaneousEmbodiedRouter.Input.of(gateAt, features, gate, activity).busy(...)
              humor:      UnifiedHumorPolicy.Input (scene/work title, frame text, userSpeaking, tense signals)
              escalation: UnifiedEscalationRouter.Input (importance, novelty, tier, consent, offline, device mode)
              flags:      perception/humor/escalation sub-flags
            }
       -> UnifiedExperienceController.step(StepInput)
            1. UnifiedPerceptionRouter.plan:
                 platform detect (X/YouTube/Web/ReadingStudy/Anime/Game/Unknown)
                 role extraction (heading/body/subtitle/dialogue; filters nav/ad/comment)
                 PII redaction + @handle -> [user]; 64-bit simhash near-dup suppression
                 local-only duplicate of last 5 s content -> lines=[] + duplicate_suppressed
                 audio gate: Stage11AcousticGate (no audio alone reactions; ASR only after >=0.6 s gap)
                 cloud consent/tier flags for text/image/multi-frame
            2. SpontaneousEmbodiedRouter.route(input, mode=UNIFIED):
                 hard guards: consent/stop/deletion/busy; duplicate evidence; user speaking;
                              budget_ok<0.15; tense >0.55 without narrative cue
                 HybridSpontaneousSpeechPolicy.infer(features) -> candidate decision
                 SPEAK/SILENT_EMBODIED/IGNORE mapping
                 SILENT_EMBODIED -> BodyEvidenceGate duplicate check
                                   -> EmbodiedReactionScheduler.offer -> existing EmbodiedBody clip id
            3. If perception duplicate + SPEAK -> IGNORE (duplicate_screen)
            4. If IGNORE -> output IGNORE, classification silence
            5. If SILENT_EMBODIED -> Decision(SILENT_EMBODIED, nonverbal, clip, evidenceKey)
            6. If SPEAK:
                 a. reflectionFirst && ReflectionIntegration.Outcome.speakEligible -> classification reflection, text=promptLine
                 b. else UnifiedHumorPolicy.decide(humorInput) [optional TinyHumorModel advisory]
                      joke/normal with local text -> classification joke/inside_joke/normal/reflection
                      silent/refrain -> SILENT_EMBODIED (known body id) or IGNORE
                 c. UnifiedEscalationRouter.plan(escalationInput) -> level LOCAL_ONLY/TEXT_ONLY/IMAGE_TEXT/
                                                                      MULTI_FRAME_TEXT/NO_SEND
                 d. apiCall = no local text AND escalation.shouldCallApi()
                    no local text AND !apiCall -> IGNORE (silence)
            7. Decision output contract:
                 SPEAK | SILENT_EMBODIED | IGNORE
                 + classification normal|reflection|joke|inside_joke|nonverbal|silence
                 + text/bodyClip/reason/deletionEligibility/trace
       -> back in MuseOverlay.evaluate (after legacy gate observation / storeRefs):
            Decision.speaks && !apiCall && text nonblank:
                 sayFromMemory(text, frame.app, "統合経験") -> user-visible bubble/TTS
                 decisions.add(DecisionTrace.Entry("統合経験", text, "SPEAK・端末内判断（追加 API なし）"))
                 scheduleReplay(...) ; return
            Decision.embodiedOnly:
                 express(bodyClip, .7) -> existing WebP/EmbodiedBody animation
                 confirmDisplayed(decision) -> BodyEvidenceGate.commit(evidenceKey)
                 DecisionTrace "SILENT_EMBODIED・clip / reason" ; return
            Decision.ignored:
                 no bubble/body/API; DecisionTrace "IGNORE・reason" ; return
            Decision.speaks && apiCall:
                 continues to existing single-flight/Ai path below (gate.consult authoritative)
  └─ exception or null -> unifiedExperienceStep returns null -> untouched legacy path continues
```

- **Activation condition:** `Phase16Flags.enabled(store, "phase16Experience")` (debug build + pref) in `MuseOverlay.unifiedExperienceStep`; fallback on any RuntimeException/null is legacy. All new flags default OFF (`Phase16Flags`), verified by `Phase16UnifiedDeviceTest.flagsAreOffByDefaultAndRolloutModesAreLegacy`.
- **Output user-visible result:** `sayFromMemory` spoken/bubble text, `express` existing clip, or silence; `DebugReport`/`DecisionTrace` numeric/classification trace only.
- **Deletion eligibility:** `Decision.deletionEligibility` is `none_generated` when no grounded memory is cited, otherwise `derived:sources=<ids>` taken from humor `memoryIds` or reflection `record.sourceIds`; the derived record is stored through `UnifiedMemoryLedger` with those `source_ids`, so Store deletion removes it transitively.
- **Trace proof:** `UnifiedExperienceController.Decision.trace` contains `activation:unifiedExperience=true`, `perception:...`, `embodied:mode=...`, `humor:decision=...`, `escalation:level=...`, `output:SPEAK|SILENT_EMBODIED|IGNORE...` (asserted in `Phase16UnifiedExperienceTest`, `Phase16EvaluationTest`).

## 2. Prompt/context path (memory, reflection, humor)

```
MuseOverlay autonomous observation (worldModel context)
  ├─ (phase16Humor=true) HumorIntegration.contextHint(...)
  │       -> UnifiedHumorPolicy.decide -> local only; returns short safe joke candidate or ""
  ├─ (phase16Reflection=true) ReflectionIntegration.promptContext(store.narrative(), now, 2)
  │       -> StructuredReflectionLedger.live (availableAt<=now, live sources) -> formatted cited lines
  └─ autonomy.observe(obs.withPacket(...), frame.image(), storyNote)

CompanionMemory.promptContext(query, work, personId, now, limit, legacyFallback)  [legacy backend default]
  ├─ promptContextBase(...) -> legacy path unchanged by default
  └─ (phase16Memory=true) append UnifiedMemoryIntegration.derivedContext -> UnifiedMemoryLedger.liveDerived
       lines: [kind][出典: source_ids] text (Rules.redact; max 3; work-filtered; live only)

ReflectionIntegration.reflect(persistence, input, TruthMaintenanceLayer, NarrativeUnderstanding,
                              WorldModelSession, OccAppraisal, AdaptiveProfile, ReflectionTiming)
  -> classifyKind (fact only observed+confirmed+for; inference for-only; else hypothesis)
  -> narrative.openMysteries(now) -> relatedQuestions
  -> OccAppraisal.appraise/peek -> bounded emotion (clamped)
  -> AdaptiveProfile.resolvedValue(freq/focus) -> preference metadata + timing scale
  -> truth.derive(record.id,...evidenceFor...), truth.derive(id+".counter",...,evidenceAgainst...),
     truth.retract(correctionOf); truth.truthOf/ holdsAt -> contested clamp <=0.49
  -> world.recordFact (confirmed fact) / world.recordPrediction (prediction)
  -> StructuredReflectionLedger.upsert + UnifiedMemoryLedger.putDerived("reflection", claim, sources)
  -> ReflectionTiming.blockReason(...) -> speakEligible; markSpoken optional
  -> no network/API anywhere
```

## 3. Deletion / privacy path (always active, independent of feature flags)

```
Store.delete(id)
  -> SQLite row deleted
  -> UnifiedMemoryLedger.onEntryDeleted(narrative, id, deletedBody, now)
       generation++, tombstone entry:<id> + 16-hex text hash (never raw text)
       transitive remove derived records (summary/reflection/joke/preference...) by source_ids/derived ids
       add removed derived text hashes as tombstones
  -> Phase16DeletionHooks.onEntryDeleted(narrative, id, deletedBody, now)
       HumorStateStore.onMemoryDeleted -> source/label topics mark inside joke deleted (state deleted)
       StructuredReflectionLedger.onSourceDeleted -> reflection records evidence/source removed
  -> MemoryArchive/Diary/NarrativeMemory.forgetStoredText/WorldModel/Adaptation/Autonomy/EventTimeline unchanged
  -> MemorySink removes episodic mirror (existing)
Store.deleteWorkEntries(title, workKey)
  -> per-row ledger/hook deletion + onWorkDeleted(workKey,title) for ledger/humor/reflection derived
Store.importMemories / write(source=import)
  -> UnifiedMemoryLedger.isTextDeleted(narrative, body) -> skip/return -1 (no backup resurrection)
Store.clearAll / recoverPendingFullWipe
  -> existing durable wipe markers + narrative/api_usage/entries drop; Phase 16 ledgers live only in
     narrative table so they are erased with it (device test budgetLedger... full wipe asserts empty)
Store.related(query)
  -> relatedCandidates: SQL LIKE prefilter (up to 2 words, weight/updated/id order, limit 2000)
     then newest-row fill up to 2000 -> MemoryRank score -> top RECALL_LIMIT; 501st+ reachable
NarrativeMemory digest summaries
  -> NarrativeRecall.Item.sources = source event item ids; NarrativeRecall.allowed rejects missing sources;
     NarrativeMemory.forgetStoredText purges matching events/facts + rebuildDigests
EpisodicMemoryEngine.loadState
  -> loadChunkVectorsValidated: finite/dimension check (expected text embeddingDim 256 or dominant stored dim
     for external provider); invalid vectors deleted via deleteChunkVector + invalidVectorsDropped counter
```

## 4. Acoustic path (`phase16Perception`)

```
MuseOverlay.acoustic(app, at, hits)
  -> (phase16Perception=true) hits = Stage11AcousticGate.accept(at, hits)
       audio_available=false -> empty output; weak < high(.56)/min duration(160ms) dropped;
       refractory 1500ms suppresses duplicates; same-category merge gap 400ms;
       speechReactionAllowed() always false (audio alone never triggers speech/body)
  -> existing stage8GateSignals.acceptYamnet(at, hits) and downstream unchanged
```

## 5. API / budget path (`phase16Escalation`, `phase16Budget`)

```
Ai.online(...) [deepseek]
  if phase16Budget=true:
    UnifiedBudgetGuard.reserve(store.narrative(), callId, bucket, model, estTokens, maxTokens, images, at, FX)
      -> reject before cap (bucket or monthly 500 JPY) -> IllegalArgumentException (no request opened)
    UsageBudget.reserve(...) legacy unchanged; failure releases guard hold
  ... HTTP request (single-flight existing Ai.current serial executor) ...
  response parsing:
    reportedDetail = UnifiedBudgetGuard.parseUsage(response, imageCount)
  finally:
    UsageBudget.settle(...) legacy unchanged
    UnifiedBudgetGuard.settle(...): reported -> actual price/FX/cache/reasoning/image tokens;
      rejected/not-sent -> release; unreported -> keep conservative hold; atomic cap clamp
  no actual network was called by tests (mock/estimate verification only)

UnifiedEscalationRouter.plan(Input)
  NO_SEND if localOnly/offline/deviceOnly/!consented/!shareContext/SEVERE/budget<=0
  LOCAL_ONLY if not important and not ambiguous/novel
  TEXT_ONLY default; IMAGE_TEXT only if image consent + observeVision + budget>=0.20 + ambiguous/important
  MULTI_FRAME_TEXT only if multiFrame available+supported, video platform, importance>=0.85, ambiguity>=0.70,
                   budget>=0.45, tier FULL
  data wrapping: wrapUntrustedScreen sanitizes injection markers + PII and separates untrusted_screen_data;
  stable system prefix = DeepSeekContextBridge.STABLE_SYSTEM_PREFIX (prefix-cache preserved)
```

## 6. Fallback chain summary

| Failure / condition | Result | User-visible effect |
| --- | --- | --- |
| Any Phase 16 flag false (default) | Existing LEGACY / product code path | Unchanged legacy behavior |
| `phase16Experience` step throws or returns null | `MuseOverlay` continues legacy path | Legacy output; no partial state written by controller |
| `phase16Experience` controller returns IGNORE | No speech, no body | Silence (only trace row) |
| User speaking / tense / busy / stop / consent / deletion pending / duplicate evidence | IGNORE or SILENT_EMBODIED (never SPEAK) | Silence or existing body clip |
| No local text and escalation NO_SEND | IGNORE | Silence, no API call |
| Humor model missing/corrupt | Rules-only policy (model=null) | Safe rule result |
| Ledger JSON corrupt | Creation fails closed; live derived empty; deletion hooks still write tombstones | No derived content shown; chain remains safe |
| Budget reservation rejected | Exception before request in `Ai.online` | Existing Japanese budget error, no request bytes |
| New invalid saved vector | Dropped + deleted from episodic store | Search uses remaining valid vectors/lexical |

Deletion eligibility is always derived from `source_ids`; utterances without sources are marked `none_generated` (no memory citation claims). See `UNIFIED_ARCHITECTURE.md` for data contracts and `quality/phase16/` for runtime evidence.

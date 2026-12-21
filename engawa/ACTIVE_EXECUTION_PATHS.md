# Phase 16/18/19 Active Execution Paths (updated for merged PR #33 / main 38c044b and PR #29 P0 repairs)

Updated 2026-12-21 (round 2 review reflected). This document is the source-of-truth call-path map for the current main baseline `38c044baf6055791f667dd92d2d71b284ea43e3b` (PR #33 merged 2026-12-21T04:36:37Z; merge source head `470708d`; parent `3a5ba66` = PR #29 merged). All experimental
Phase 16/17/18/19 features default **OFF** / `LEGACY` and are debug-only (classification **B** on main); existing default paths are classification **A** and run unchanged with flags OFF. Phase 19 Method C (`SocialWebScreenEngine` / `SocialWebExperienceBridge` / `Phase19Flags`) is integrated on main, uses the existing schema v6 canonical memory (`source=screen19`, `event_key=shared:<kind>:obs_*`) with no new tables/columns/schema changes, and is debug-only `EXPLICIT_OPT_IN` / `SHADOW`; release resolves to `LEGACY` fail-closed. No new dependencies, no paid API calls (0), no GPU, no physical-device execution. Main CI run `50729300988` (head `38c044b`) passed `debug-apk` / `upgrade-from-051` / `android-tests` (106 passed / 0 failed / 21 skipped on Android 15 emulator-5556); `release-signed-apk` job success but no signed APK because signing-key Secrets are unregistered (PR checks rollup shows skipped). Pre-merge PR #33 run `50695173604` (head `470708d`) also passed debug-apk/upgrade-from-051/android-tests; separate `eval` run `50695169754` was skipped. Local verification (JDK17): 153 suites / 852 tests / 0 failures / 0 errors / 0 skipped, lint 0 errors / 51 warnings, AndroidTest compile only. Physical device, real-screen Accessibility/ML Kit OCR, human evaluation, real DeepSeek API billing reconciliation and Issue #26 formal acceptance remain unexecuted. This docs-only reconciliation branch `t3/pr33-ci-integration-readiness` is unmerged. A–G integration classification is defined in `MAIN_MERGE_READINESS.md` §5 and `MASTER_INTEGRATION_MATRIX.csv` R59–R72.

## 1. Observation / unified experience path (`phase16Experience`)

```
MuseOverlay frame observation (autonomous() true in device and cloud+deepseek modes)
  -> autonomy.observe(obs.withPacket(...), frame.image(), storyNote)   // AutonomyHost
       -> AutonomyHost.step (single worker thread)
            1. recordObservationMemory(o)               // existing CompanionMemory mirror, unchanged
            2. base decision from engine.step(...)       // v3 engine, existing model cost gate
            3. (not unified, Phase17 explicit opt-in only)
                 phase17.process(...)                    // compatibility path; mutually exclusive with EXPERIENCE
            4. canonical runtime memory writer (debug opt-in phase18SharedMemory):
                 SharedExperienceMemory.record(...) -> schema v6 entries + SqliteMemorySearch index
                 optional SharedExperienceMemory.consolidate(...) when phase18Retention is on
            5. canonical reflection writer (debug opt-in phase16Reflection / phase18ReflectionMemory):
                 MemoryCognitionBridge.reflect -> ReflectionIntegration.reflect
                 (fallback: direct ReflectionIntegration.reflect cited to entry:<id>)
                 one changed observation signature per 60 s; persistent ReflectionTiming
            6. canonical unified arbitration (debug opt-in phase16Experience):
                 UnifiedExperienceController(new UnifiedPerceptionRouter(stage.acousticGate()),
                                             new SpontaneousEmbodiedRouter())
                 buildUnifiedBundle:
                   perception: UnifiedPerceptionRouter.Input (app/activity/title/screen/image/consent/tier,
                               audio consent + real playback availability + VAD speech, shared Stage11AcousticGate)
                   embodied:   SpontaneousEmbodiedRouter.Input.of(now, features, legacyGate, activity).busy(...)
                               features from SpontaneousSpeechIntegration.features (real remaining budget fraction,
                               OCC reading from stage.worldModelForPhase17)
                   humor:      MemoryCognitionBridge.runtimeHumor -> UnifiedHumorPolicy.Input + HumorIntegration.decide
                   escalation: UnifiedEscalationRouter.Input (importance/novelty/tier/consent/offline/deviceOnly,
                               real UnifiedBudgetGuard.remainingFraction)
                   flags:      phase16Perception / phase16Humor / phase16Escalation sub-flags
                 SpontaneousSpeechIntegration.observe(...)   // numeric/diagnostic gate observation
                 unified.step(StepInput) -> SPEAK | SILENT_EMBODIED | IGNORE
                   - UnifiedPerceptionRouter.plan (platform/role/redaction/dedupe/audio gate/consent)
                   - SpontaneousEmbodiedRouter.route(UNIFIED)
                   - reflectionFirst && ReflectionIntegration.Outcome.speakEligible -> reflection local text
                   - else UnifiedHumorPolicy.Result from HumorIntegration ->-joke/normal local text
                   - UnifiedEscalationRouter.plan -> NO_SEND/LOCAL_ONLY/TEXT_ONLY/IMAGE_TEXT/MULTI_FRAME
                   - no local text and no API -> IGNORE; local text -> SPEAK without API call
                 if SPEAK && humor joke was actually delivered:
                   HumorIntegration.recordUse(...) -> HumorStateStore (phase16:humor:state)
                 if SILENT_EMBODIED: unified.confirmDisplayed(d) -> BodyEvidenceGate commit
                 user-typed turns are never overridden by this proactive path
                 applyUnifiedDecision maps SPEAK/SILENT_EMBODIED/IGNORE onto AutonomyTypes.Decision
                 (reasonCode PHASE16_UNIFIED) and hands it to Stage.perform on the main thread
            7. canonical feedback writer (debug opt-in phase16Humor / phase18HumorMemory):
                 JapaneseHumor explicit positive/negative/reject detection on user turns
                 -> HumorIntegration.onFeedback(...) / HumorIntegration.onExplicitReject(...)
                 -> HumorStateStore (use history, feedback, rejected topics/jokes)
            8. Stage.perform -> MuseOverlay.performDecision (existing bubble/voice/body/mood path)
            9. save() throttled narrative state
```

- **Activation condition:** `Phase16Flags.enabled(store, "phase16Experience")` (debug build + preference) for
  unified arbitration; each writer has its own debug-only default-OFF flag above. With flags OFF none of steps
  4-7 run; the v3 base decision is delivered unchanged.
- **Single owner:** `MuseOverlay.evaluate()` still early-returns for the autonomous v3 path; unified orchestration
  now runs inside `AutonomyHost`. The former duplicate `MuseOverlay.unifiedExperienceStep()` and its second
  `UnifiedExperienceController` instance were removed. Mock/legacy companion modes keep their existing path.
- **Acoustic sharing:** `MuseOverlay.vad()` and `MuseOverlay.acoustic()` feed playback availability
  (`store.flag("audioContext") && PlaybackService.active != null`) and Silero VAD speech state into one
  `Stage11AcousticGate`, which is also injected into the `UnifiedPerceptionRouter` owned by `AutonomyHost`
  (`Stage.acousticGate()`). `AcousticEventStateMachine` moved to unit-test sources only.
- **Deletion eligibility:** `Decision.deletionEligibility` is `none_generated` when no grounded memory is cited,
  otherwise `derived:sources=<ids>` from humor `memoryIds` or reflection `record.sourceIds`; derived rows are
  written through `UnifiedMemoryLedger.putDerived` with those `source_ids` so Store deletion cascades.
- **Evidence:** `CoreProductP0RepairTest.p0RuntimeCallPathsAndRemovedHardcodedBudgetAreWired` and
  `Phase18CanonicalRuntimeDeviceTest` (device + cloud/deepseek offline modes; opt-in writes and default-off inertness).

## 1b. Phase 19 Method C screen-understanding path (main integrated via PR #33 38c044b; classification B: default LEGACY / debug-only opt-in)

```
Phase19Flags.mode(store)  // PREF_MODE=phase19Mode, PREF_OPT_IN=phase19ExplicitOptIn
  |-- LEGACY (default, and always in release: BuildConfig.DEBUG required) -> no Phase19 work; existing path unchanged
  |-- SHADOW (debug only) -> AutonomyHost Phase19 shadow engine observes and updates numeric/short-code counters only
  |     (no decision/memory/budget/API/body/DecisionTrace write, no API call)
  |-- EXPLICIT_OPT_IN (debug + explicit opt-in) ->
        MuseOverlay observation -> AutonomyHost (single v3 worker path)
          -> phase19Input(observation): AX nodes + OCR lines + title/URL candidates + consent flags
          -> UnifiedPerceptionRouter.Plan (phase19 mode + SocialWebScreenEngine.Observation)
          -> UnifiedExperienceController:
               SocialWebExperienceBridge.localReaction -> local SPEAK or SILENT/IGNORE
               DEVICE_ONLY / SILENT consultation blocks extra API escalation
          -> SocialWebExperienceBridge.remember(store, sw, work, now):
               only when observe consent + narrativeMemory consent + permitted app + non-duplicate
               Store.addDetailedAt(..., "episode", summary, "screen19",
                                    eventKey = shared:<kind>:obs_*, ...)
               (existing schema v6 entries; no new tables/columns/schema)
          -> SocialWebExperienceBridge localReaction / promptHint / memorySummary
             (Rules.redact, handle anonymization, ad/nav/comment exclusion, duplicateSuppressed suppression)
Consent withdrawal / deletion:
  Store.applyConsentScope -> deletes source=screen19 and shared:<kind>:obs_* rows,
  derived closure, postings index, episodic mirror, entry-derived diary/adaptation (manual/out-of-scope/history preserved)
  SocialWebExperienceBridge.forgetScreenMemories = best-effort UI path cleanup
Consent OFF: SocialWebScreenEngine returns blockedObservation (no content, Consult.SILENT, sw_consent_denied);
  UnifiedPerceptionRouter / bridge / controller emit no Phase19 speech, API call or memory write (fail-closed).
```

- **Not executed / limits:** proxy evaluation only on fixed JVM DOM-proxy fixture: X `132/140 = 0.9429`, YouTube `131/139 = 0.9424`, Web `134/140 = 0.9571`, abstain `32/32` each, revisit suppression `84/84`. This is not real-screen Accessibility/ML Kit OCR, human labels, human evaluation, real API, physical-device validation, or Issue #26 formal acceptance. `MAX_CONSULTS_PER_HOUR = 120` is an in-engine session consult cap, not a real API-call cap. C2-F03 `CONSENT_UI_LABEL` is a label-shape heuristic; real banner coverage is unverified.
- **Non-merged other branch:** `origin/engawa/t3-backend` `d9591b3` (tip `1e79e0a`; Stage 15 temporal context / memory search adapter and alternate JDK21 cue fix) is not an ancestor of main `38c044b` / PR #33 and is classified D (other branch) in the matrix; it is not part of the main execution path. `origin/engawa/t3-qa` `bdf18d1` is docs/QA-only other branch (D).

## 2. Prompt/context path (memory, reflection, humor)

```
MuseOverlay autonomous observation (worldModel context)
  |-- (phase16Humor=true) HumorIntegration.contextHint(...) -> unified policy local hint (canonical stack)
  |-- (phase16Reflection=true) ReflectionIntegration.promptContext(narrative, now, 2)
  |-- autonomy.observe(...)

CompanionMemory.promptContext(query, work, personId, now, limit, legacyFallback)
  |-- promptContextBase(...) -> legacy/episodic backend unchanged by default
  |-- (phase18MemoryContext=true, debug only) SharedExperienceMemory.context -> schema v6 cited context
  |     (takes precedence; Phase 16 JSON-ledger derived context is NOT concatenated)
  |-- else (phase16Memory=true) UnifiedMemoryIntegration.derivedContext -> UnifiedMemoryLedger.liveDerived
```

Canonical reflection writes (`ReflectionIntegration.reflect`) still run classifyKind, mystery/questions,
OccAppraisal, AdaptiveProfile, TruthMaintenanceLayer truth derive/retract, WorldModel fact/prediction log,
StructuredReflectionLedger.upsert, UnifiedMemoryLedger.putDerived("reflection", ...), and ReflectionTiming.
When Phase 16/18 canonical reflection flags are on, the legacy Phase 11 `worldModelReflect` spontaneous speech
is suppressed so reflection speech is not emitted twice; the structured record remains single-sourced.

## 3. Deletion / privacy path (always active, independent of feature flags)

```
Store.delete(id)
  -> SQLite row deleted
  -> UnifiedMemoryLedger.onEntryDeleted(narrative, id, deletedBody, now)
       generation++, tombstone entry:<id> + 16-hex text hash (never raw text)
       transitive remove derived records by source_ids/derived ids + add removed text hashes
  -> Phase16DeletionHooks.onEntryDeleted(narrative, id, deletedBody, now)
       HumorStateStore.onMemoryDeleted; StructuredReflectionLedger.onSourceDeleted
  -> MemoryArchive/Diary/NarrativeMemory/WorldModel/Adaptation/Autonomy/EventTimeline unchanged
  -> MemorySink removes episodic mirror (existing)
Store.deleteWorkEntries(title, workKey) -> per-row cascade + onWorkDeleted
Store.applyConsentScope (narrative consent withdrawal) -> entry tombstones + derived closure +
  search index / episodic mirror / entry-derived diary & adaptation; Phase 19 rows identified by
  source=screen19 and event_key=shared:<kind>:obs_*
Store.importMemories / write(source=import) -> tombstoned text skipped/rejected (no resurrection)
Store.clearAll / recoverPendingFullWipe -> durable wipe markers; v6 derived/Ledger erased
EpisodicMemoryEngine.loadState -> finite/dimension-validated vectors only
```

Runtime episodic memory writes are consent-gated (narrativeMemory/observe flags); ChatPanel local-save OFF does not write `AdaptiveProfile` observations (on main via PR #29 and PR #33 `38c044b`). No schema change was introduced by PR #33; schema v6 on main is reused.

`PrivacySanitizer.addCardFindings` rescans from `m.start() + 1` after a rejected candidate so a phone number
immediately followed by a card number still redacts the PAN (`PrivacySanitizerTest.phoneFollowedByCardStillRedactsCardNumber`).

## 4. Acoustic path (`phase16Perception`)

```
PlaybackService.active + store.flag("audioContext") --\
SileroVadGate.State (available && speech) -------------> single Stage11AcousticGate
MuseOverlay.acoustic(app, at, hits) -------------------/   (shared via AutonomyHost.Stage.acousticGate())
  |-- audioAvailable(playbackAudioAvailable()) / vadFrame(uptime, vadSpeech)
  |-- (phase16Perception=true) hits = gate.accept(at, hits)
  |     audio_available=false -> empty output; weak < .56 / <160ms dropped; refractory 1500ms;
  |     same-category merge 400ms; audio alone never triggers speech/body
  |-- existing stage8GateSignals.acceptYamnet + downstream unchanged

UnifiedPerceptionRouter.plan (canonical unified path)
  |-- audio(consent, playbackAudioAvailable(), vadSpeechNow()) -> shared Stage11AcousticGate
  |-- asrGateOpen only when audio consent + real availability + VAD speech + >=0.6 s phrase gap
```

## 5. API / budget path (`phase16Escalation`, unified budget)

```
Ai.online(...) [DeepSeek]
  guardOn = deepseek (always enforced for DeepSeek; no debug flag required)
  UnifiedBudgetGuard.reserve(narrative, callId, bucket, model, estTokens+image, maxOutput, images, at, 165 JPY/USD)
    -> reject before cap (bucket or monthly 500 JPY incl. held/unsettled) -> exception before connection
  UsageBudget.reserve(...) legacy monthly default 303 cents (~$3.03 = <=500 JPY at 165); daily 100 cents
  ... HTTP request ...
  finally:
    UsageBudget.settle(...)
    UnifiedBudgetGuard.settle(..., 165 JPY/USD): reported -> peak/off-peak price + max(output,reasoning) +
      image/cache tokens; rejected/not-sent -> release; unreported post-send -> keep conservative hold;
      provider overflow clamped to remaining cap and recorded

UnifiedBudgetGuard.remainingFraction(store, wallNow)
  = min(guard remaining micro-yen / 500 JPY [includes holds/unknown spend],
        UsageBudget remaining fraction from current month])
  -> fed to UnifiedEscalationRouter.budgetRemainingFraction and SpontaneousSpeechIntegration/embodied features
     in both AutonomyHost and legacy MuseOverlay paths (no hardcoded 0.8)

Legacy compatibility: ApiUsage.JPY_PER_USD stays 150.0 for legacy usage rows/display compatibility;
enforcement, reservation, settlement and planning use ApiUsage.BUDGET_JPY_PER_USD = 165.0.
Phase17Budget compatibility planner uses 165.0 and also checks UnifiedBudgetGuard remaining balance.
```

## 6. Fallback chain summary

| Failure / condition | Result | User-visible effect |
| --- | --- | --- |
| Any experimental flag false (default) | Existing product/LEGACY path; no canonical writes | Unchanged behavior |
| No flags / default device & DeepSeek mode | Base v3 decision delivered; no unified writes | Unchanged behavior |
| `phase16Experience` step throws or returns null | Base v3 decision delivered | No partial controller output |
| Unified controller returns IGNORE | No speech/body; reason PHASE16_UNIFIED silence | Silence |
| User speaking / tense / busy / stop / consent / deletion pending / duplicate evidence | IGNORE or SILENT_EMBODIED (never SPEAK) | Silence or existing body clip |
| User-typed turn | Conversation panel reply is authoritative; proactive unified path skipped | Existing chat response |
| No local text and escalation NO_SEND | IGNORE | Silence, no API call |
| Humor model missing/corrupt | Rules-only policy (model=null) | Safe rule result |
| Deleted/rejected memory or topic | Deletion/rejection closure vetoes humor; tombstone cascade | No resurrection / no rejected joke |
| Ledger JSON corrupt | Creation fails closed; live derived empty; tombstones still written | No derived content shown |
| Budget reservation rejected | Exception before request in `Ai.online` | Existing Japanese budget error, no request bytes |
| New invalid saved vector | Dropped + deleted from episodic store | Search uses remaining valid vectors/lexical |

Deletion eligibility is always derived from `source_ids`; utterances without sources are marked `none_generated`.
See `CORE_PRODUCT_INTEGRATION_REPORT.md` for P0 before/after evidence and `quality/phase18/p0-repair/` for logs.
See `MAIN_MERGE_READINESS.md` for main integrated state (PR #33 `38c044b`), main CI run `50729300988`, unexecuted gates and approval status; `REAL_DEVICE_CHECKLIST.md` for the unchecked physical-device/human-evaluation items; `API_BUDGET_REPORT.md` for estimated (not billed) token/cost figures; and `MASTER_INTEGRATION_MATRIX.csv` R59–R72 for A–G classification (A main executable / B main default OFF / C PR #33上（履歴・現在該当なし） / D other branch / E research / F not adopted / G unwired).

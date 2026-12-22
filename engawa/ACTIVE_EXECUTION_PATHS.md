# Phase 16/18 Active Execution Paths (updated for PR #29 P0 repairs)

> Latest verified: PR #36 docs head `e05cf68` CI run `50783874133` success (debug-apk/android-tests/upgrade-from-051 pass; android-tests 130 tests = 109 passed / 0 failed / 21 skipped; eval/release skipped). Earlier post-repair runs `50756399997` (head `5f73dba`) and `50759799424` (head `cd367f2`) also succeeded. Trailing whitespace in the three new readiness docs was stripped in the final follow-up commit so `git diff --check origin/main..HEAD` exits 0. See [MAIN_MERGE_READINESS.md](MAIN_MERGE_READINESS.md).
>
> Current as of 2026-12-21 JST: main is `0c02739` (PR #33/#34/#35/#37 merged; PR #36 OPEN Draft; #3 OPEN; #30/#25/#23/#32 CLOSED). Latest main CI run 50734115746 (`cf5f455`, PR #35 merge) failed on Maven Central HTTP 429 dependency fetch in `upgrade-from-051` and `android-tests` (external transient, not code/test cause); last successful main runs are 50732462153 (`c361391`) and 50729300988 (`38c044b`). Pre-repair PR #36 heads: run 50734277569 (`63c6e04`) failed `android-tests` 106 passed / 1 failed / 21 skipped; run 50753853721 (`16dc342`) failed `android-tests` 108 passed / 1 failed / 21 skipped (`Phase19SocialWebDeviceTest.mockOverlayV3PathRunsPhase19OnStoresCanonicalMemoryAndShadowIsWriteFree` timeout), with `debug-apk`/`upgrade-from-051` success and `release-signed-apk`/eval skipped. Cycle 2 documentation had claimed `t3/fix-android-tests-timeout-1` 525562c was merged into `16dc342`, but ancestry and tree checks showed it was not. Cycle 3 repair (2026-12-21) merged approved `t3/fix-android-tests-timeout-1` `525562c` (`0996d41` + `525562c`) with `--no-ff` merge commit `3d19e4f` onto `16dc342` without rewriting/force-pushing the existing head, stripped trailing whitespace from four cycle-2 logs (`5f73dba`), and confirmed `git merge-base --is-ancestor 525562c HEAD` exit 0 and `git diff --check origin/main..HEAD` exit 0. The mockOverlay v3 fixture now uses `Reader` `separateLines` with visible 出典 URL/Web category and adds a grounded-body assertion; existing assertions and Stage15 uncertain suppression/product code are unchanged. Local verification on `5f73dba`: JDK17 full JVM 154 suites / 868 tests / 0 failures / 0 errors / 0 skipped + `compileDebugAndroidTestJavaWithJavac` success; JDK21 targeted 5 suites / 71 tests / 0 failures + AndroidTest compile success; screen-fixture `assembleDebug` success; Android instrumentation compile-only locally. Post-repair PR #36 CI run `50756399997` (head `5f73dba`): **success**, `debug-apk`/`upgrade-from-051`/`android-tests` pass (130 tests: 109 passed / 0 failed / 21 skipped; screen fixture and periodic captions passed), `release-signed-apk`/eval skipped. Older branch/draft descriptions are historical. Real-device/human acceptance and release gates remain pending. See [current status](DEVELOPMENT_STATUS.md).


This document records the call-path map after the core-product P0 repairs; for the subsequent Phase 19 changes, see [Phase 19 integration](PHASE19_INTEGRATION_REPORT.md) and [acceptance](SCREEN_UNDERSTANDING_ACCEPTANCE.md). All experimental
Phase 16/17/18 features default **OFF** and are debug-only. With every flag OFF, the existing LEGACY/product
paths run unchanged.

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

## 2. Prompt/context path (memory, reflection, humor)

```
MuseOverlay autonomous observation (worldModel context)
  |-- (phase16Humor=true) HumorIntegration.contextHint(...) -> unified policy local hint (canonical stack)
  |-- (phase16Reflection=true) ReflectionIntegration.promptContext(narrative, now, 2)
  |-- autonomy.observe(...)

CompanionMemory.promptContext(query, work, personId, now, limit, legacyFallback)
  |-- promptContextBase(...) -> legacy/episodic backend unchanged by default
  |-- (phase18MemoryContext=true, debug only) SharedExperienceMemory.context -> schema v6 cited context
  |-- (Phase17 explicit opt-in) Phase17Coordinator.chatPromptContext(store, query, workKey, nowMs): normalized workKey scoped recall first, bounded unscoped cross-work fallback, same 4-item/560/800-char caps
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
Store.importMemories / write(source=import) -> tombstoned text skipped/rejected (no resurrection)
Store.clearAll / recoverPendingFullWipe -> durable wipe markers; v6 derived/Ledger erased
EpisodicMemoryEngine.loadState -> finite/dimension-validated vectors only
```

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

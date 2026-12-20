# Active Execution Paths — Phase 19 Social & Web Screen Understanding (with Phase 16 baseline)

この文書は Phase 19 の画面理解が未参照クラス群ではなく、実際の製品実行経路に接続されていることを示す。Phase 19 の新機能は **既定 LEGACY（OFF）**、SHADOW / 明示オプトインは **debug ビルドのみ**、Release は常に LEGACY。LEGACY/SHADOW では既存の Phase 16/15 経路が不変。Phase 16 の元の記述は §Phase16 以降に保持している。

## Phase 19 — Social & Web（`phase19Mode`）

### 19.1 Activation / flags

- `Phase19Flags.mode(store)` は `phase19Mode`（既定 `legacy`）+ `phase19ExplicitOptIn` を `BuildConfig.DEBUG` で解決する。`legacy` → LEGACY、`shadow` → SHADOW、`on` かつ opt-in → EXPLICIT_OPT_IN。Release/不明値は LEGACY に fail-closed。通常設定 UI なし。
- 既定値は `Phase19Flags.resolveMode(null, false, true) = LEGACY`、`Phase19SocialWebDeviceTest` の sandbox Store で既定 LEGACY / debug opt-in を確認。

### 19.2 入力経路（既存 AX + 既存 ML Kit OCR）

```
MuseOverlay.observeScreen -> ScreenAccess.capture
  (既存 AccessibilityService 可視ノード -> Frame.Layout.nodes: AxNode[text,viewId,class,bounds,clickable,heading])
  (既存 ML Kit OCR 結果 -> Frame.Layout.ocrLines: OcrLine[text,bbox,confidence]; 既存 ocr reuse も同じ行を保持)
  (window title, 非パスワード address-bar 状ノードのみ strict URL candidate; query/fragment 除去 + Rules.redact)
  Frame(app,text,hash,image,capturedAt,lower,stats,grid,layout)  // 旧コンストラクタは Layout.EMPTY で互換
```

- パスワード/フォーカス中編集欄は既存どおり `treeText` が null を返し capture 失敗（fail-closed）。新規 OCR/ASR/依存なし。DOM は仮定しない。

### 19.3 レガシー/モック経路（`MuseOverlay.evaluate`）

```
MuseOverlay.evaluate(frame, attempt)
  -> rememberFrame(frame) / 既存観測・gate・budget 計算
  -> (mode==SHADOW) phase19ShadowProbe:
         SocialWebExperienceBridge.fromFrame -> UnifiedPerceptionRouter.Input.phase19(SHADOW, input)
         -> SocialWebScreenEngine.observe -> Phase19Flags.shadowObserved(numeric only)
         -> Plan.socialWeb attached, Plan fields/decisions/memory/API unchanged
  -> (mode==LEGACY) 既存経路のみ（Phase19 は即 return、Plan.socialWeb=null）
  -> (mode==EXPLICIT_OPT_IN) unifiedExperienceStep:
         if (!phase16Experience && mode!=ON) return null;
         Phase16 StepInput.perception = UnifiedPerceptionRouter.Input(..., phase19(ON, structured))
         flags: perception=true, humor=phase16Humor, escalation=phase16Escalation
         -> UnifiedExperienceController.step:
              p = UnifiedPerceptionRouter.plan(...)
                   -> SocialWebScreenEngine.observe (AX+OCR+title/URL+layout, sanitize/redact/anonymize)
                   -> Plan(socialWeb=obs, socialWebActive=true, lines/roles/duplicate/cloud flags refined)
              sw = p.socialWeb()
              duplicateSuppressed && (SPEAK|SILENT_EMBODIED) -> IGNORE duplicate_suppressed
              embodied = SpontaneousEmbodiedRouter.route(SpontaneousSpeechGate + EmbodiedBody 53 IDs)
              IGNORE -> Decision IGNORE
              SILENT_EMBODIED -> Decision SILENT_EMBODIED (existing clip)
              SPEAK:
                reflectionFirst? -> reflection
                else humor? -> UnifiedHumorPolicy
                else sw && localReaction(sw) nonblank -> classification/actionType=screen_understanding, text=grounded local line
                else reflection? -> reflection
                esc = UnifiedEscalationRouter.plan(existing gates)
                swBlocksApi = sw.consultation in {DEVICE_ONLY,SILENT}
                apiCall = no local text && esc.shouldCallApi && !swBlocksApi
                no local text && !apiCall -> IGNORE
         -> phase19AfterDecision:
              lastPhase19Report = "mode=on platform=... category=... attr=... consult=... dup=... missing=N"
              SocialWebExperienceBridge.remember(store, sw, wallNow)
                (only ON + store.flag("observe") + !duplicate + content; ads/nav/comments excluded)
                -> store.add("memory", summary, "screen19", weight)  [existing entries v5]
                -> UnifiedMemoryLedger.putDerived(store.narrative(), "screen_understanding", summary, ["entry:<id>"], ...)
              decisions.add(DecisionTrace "画面理解 Phase19", title, "保存 #id / 出典 ... / consult ...")
         -> back in evaluate:
              Decision.speaks && !apiCall && text -> sayFromMemory(text, app, "統合経験") [bubble/TTS]
              Decision.embodiedOnly -> express(existing clip)
              Decision.ignored -> no bubble/body/API
              Decision.speaks && apiCall -> existing single-flight Ai path (only when Phase16 escalation enabled & consent etc.)
```

### 19.4 自律 v3 経路（`MuseOverlay.rememberFrame` の `if (autonomous() && eligible())`）

```
rememberFrame(frame)
  -> existing observation/packet/world/storyNote 構築
  -> phase19AutonomousObservation(frame, worldNow, worldUptime):
       LEGACY -> return null (即終了、完全に不変)
       SHADOW -> UnifiedPerceptionRouter.plan(..., phase19(SHADOW, engineInput))
                 -> Phase19Flags.shadowObserved(numeric only); lastPhase19Report = shadow summary; return null
       ON     -> UnifiedPerceptionRouter.plan(..., phase19(ON, engineInput)) -> observation
                 lastPhase19Report = phase19Report(obs); return obs
  -> ON かつ non-duplicate && hasContent:
       storyNote += "\n" + SocialWebExperienceBridge.promptHint(obs)   // untrusted-data framed, redacted, cited [L#]
       SocialWebExperienceBridge.remember(store, obs, worldNow)        // existing Store v5 + ledger
       decisions.add("画面理解 Phase19", ...)
     ON かつ duplicate: decisions.add("重複観測のため記憶・文脈を抑制")
  -> autonomy.observe(obs.withPacket(packet), frame.image(), storyNote)   // existing v3 engine / gates / EmbodiedBody / API budget unchanged
```

### 19.5 SHADOW / LEGACY の不変条件と削除契約

- **SHADOW:** 上記の数値カウンタ（`Phase19Flags.summaryJson`: calls/attributed/duplicate/uncertain/deviceOnly/text/image/silent/injection/last codes）のみ。`MuseOverlay.debugReport()` に `画面理解19` 行。記憶書込み・吹き出し・身体・API 呼び出し・決定は一切変更しない。
- **LEGACY（既定）:** `phase19Mode` 未設定で `mode==LEGACY`。`UnifiedPerceptionRouter.plan` の Phase19 ブロックは実行されず、既存フィールド/挙動は Phase 16 と同一（既存 Phase 16 JVM tests 全通過）。
- **削除・同意:** 記憶要約は既存 `entries`（`source=screen19`）と `UnifiedMemoryLedger` 派生（`kind=screen_understanding`, `source_ids=[entry:<id>]`）。`Store.delete(id)` / `deleteWorkEntries` / `clearAll` / `withdrawNarrativeConsent` の既存連鎖で entry・派生・tombstone が処理される（`Phase19SocialWebDeviceTest` 実 Store で確認）。tombstone は ID と 16-hex hash のみで生本文を保持しない。
- **プライバシー:** 全行 `Rules.redact`、注入文は `AutonomyPerception.sanitize` で隔離、handle は `@[user]` 置換 + 匿名ハッシュのみ。URL は query/fragment 除去、X/Twitter のユーザーパスは `/i/` に置換。生画面テキストは既定 LEGACY/SHADOW では保存しない。
- **クラウド:** Phase 19 は新しい API 呼び出し経路を作らない。`consultation=DEVICE_ONLY/SILENT` は既存 escalation をさらに制限し、TEXT_ONLY/ONE_IMAGE_PLUS_TEXT の場合のみ既存 consent/observe/shareContext/offline/deviceOnly/tier/budget/single-flight の内側で相談候補になる。120 回/時上限 + 既存 `CallBudget`（既定 40/60 回/時） + `UnifiedBudgetGuard`（月 500 円）を維持。

---

# Phase 16 Active Execution Paths（baseline、変更なし）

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

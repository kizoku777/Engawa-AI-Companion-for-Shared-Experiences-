# Unified Engawa Experience — Architecture

- **Integration branch:** `integration/unified-engawa-experience`
- **Baseline:** `origin/main` = `147f6db` (Phase 15 product baseline + quality freeze)
- **Phase 1 fix:** `3af672f` (cherry-pick of `39e8cb0`, Issue #21 Android 15 regressions; documents/evidence from `650a21b` referenced/copied)
- **Phase 7 sources merged:** `feature/immersive-veranda-ux` = `21ebee4`, `fix/portable-character-visual-quality` = `f0780a3` (on `feature/portable-character-animation` = `5b66cfe`)
- **Constraints honored:** no push to `main`, no force push, no release/tag, no GPU, **0 paid API calls**, no new Gradle dependencies, DB schema stays v5, all new unified capabilities opt-in and default OFF.
- **Quality freeze:** `QUALITY_FREEZE.md` gates are not declared lifted here. Signing key, Motorola edge 40 real-device run, human evaluation and public 0.6 release remain owner decisions.

## 1. Layer map

```
┌──────────────────────────────────────────────────────────────────────────────┐
│ UI / Character (adopted UX + opt-in portable rendering)                      │
│ Veranda / TimeTheme / Onboarding / SpeechBubble (21ebee4)                    │
│ PortableCharacter* / Stage4CharacterRenderer / Character packs (5b66cfe +    │
│ f0780a3 P0 fixes) — Debug developer opt-in only; Release fails closed LEGACY │
└───────────────▲──────────────────────────────────────────────────────────────┘
                │ bubble/body hints, prompt context, silent/body schedules
┌───────────────┴──────────────────────────────────────────────────────────────┐
│ Unified Feature Layer (all default OFF via UnifiedFeatureFlags)              │
│  unifiedMemory   MemoryLedger: source_ids, work_key, deletion_generation,    │
│                  hash tombstones, cited summaries, pinned L6, adaptive       │
│                  retention metadata, inside-joke derived links               │
│  unifiedCognition CognitionIntegration: observed vs hypothesis, support /    │
│                  counter evidence, predictions/corrections, StanceLedger     │
│                  opinions, experience tastes, emotion afterglow, relation    │
│  unifiedHumor    UnifiedHumorPolicy (Stage 12 port) + HumorState +           │
│                  TinyHumorModel (linear/MLP TSV) + HumorIntegration          │
│  unifiedPerception PerceptionRouter (X/YouTube/Web/Anime/Study) +            │
│                  AcousticEventStateMachine + Stage11AcousticGate             │
│  unifiedBudgetGuard UnifiedBudgetGuard: 60h/month ≤500 JPY estimates and     │
│                  priority suppression before hard budget cap                 │
│  (unifiedExperience flag reserved; evaluation is offline JVM harness)        │
└───────────────▲──────────────────────────────────────────────────────────────┘
                │ existing hooks only (no parallel stores / no second event bus)
┌───────────────┴──────────────────────────────────────────────────────────────┐
│ Existing Phase 10–15 product foundation (unchanged defaults)                 │
│ Store v5 / MemoryArchive / NarrativeMemory / NarrativeRecall / CompanionMemory│
│ EpisodicMemoryEngine + LightweightReranker + AndroidSqliteStore               │
│ WorldModelSession / TruthMaintenanceLayer / NarrativeUnderstanding /         │
│ OccAppraisal / AdaptiveProfile / ReflectionTiming / StanceLedger              │
│ CompanionPolicy / SpontaneousSpeechIntegration (LEGACY default, SHADOW debug) │
│ EmbodiedBody v3 / EmbodiedReactionScheduler / SpontaneousEmbodiedBridge       │
│ Ai / DeepSeekProtocol / ApiPayload / DeepSeekContextBridge / UsageBudget /    │
│ ApiUsage / ApiCostGate / CallBudget / RuntimeBudget / PrivacySanitizer        │
│ ScreenAccess (ML Kit OCR) / Accessibility / SenseVoice / Silero VAD / YAMNet /│
│ ScreenChangeAnalyzer / Stage8GateSignalState / EventTimeline                  │
└──────────────────────────────────────────────────────────────────────────────┘
```

## 2. Added and modified modules

### Added (main source, `dev.muse.plus`)

| Class | Purpose | Wiring / default |
|---|---|---|
| `UnifiedFeatureFlags` | Opt-in master/sub flags; all false unless explicitly enabled | `Store.prefs` keys; no new settings UI |
| `MemoryLedger` | Derived records with `source_ids`/citations, durable ID+hash tombstones, entry metadata, adaptive retention metadata, consolidation, inside-joke links | `Store.ledger()`; `CompanionMemory.promptContext` appends when `unifiedMemory`; deletion hooks run regardless so no resurrection |
| `CognitionIntegration` | Prompt block and cited ledgers for truth/prediction, character opinions, experience tastes, emotion afterglow, relationship dimensions | `MuseOverlay` world context + `ChatPanel` context when `unifiedCognition` |
| `UnifiedHumorPolicy` | Deterministic Stage 12 unified safety/decision policy (one path for memory/rule/external/LLM candidates) | `HumorIntegration`; `unifiedHumor` |
| `TinyHumorModel` | Pure-Java linear/MLP TSV inference and 48-feature extractor | Assets `assets/humor/{mlp,linear}_authored.tsv` (~12 KB total) |
| `HumorState` | Persistent explicit rejections, explicit feedback only, 14-day topic cooldown, usage cap, freshness, identical-text suppression | `Store.narrative()` key `unified:humor:state`; deletion/wipe hooks |
| `HumorIntegration` | Glue for decision/state/inside jokes/silent body/prompt hint; no extra API call | `MuseOverlay`/`ChatPanel` prompt context when `unifiedHumor` |
| `PerceptionRouter` | Domain classifier/routing for X, YouTube, web, anime, study/reading with consent/offline/screen/thermal/budget modes | `MuseOverlay.evaluate` image-send gating when `unifiedPerception` |
| `AcousticEventStateMachine` | Stage 11 pure-Java hysteresis/min-duration/merge/refractory decoder + audio availability gate | Used by tests and `Stage11AcousticGate`; **no weights** |
| `Stage11AcousticGate` | Product adapter for YAMNet hit dedupe/merge + audio gate | `MuseOverlay.acoustic` when `unifiedPerception` |
| `UnifiedBudgetGuard` | 60h/month ≤500 JPY estimator + priority-aware call guard | `UsageBudget.reserveFor` called from `Ai.online` when `unifiedBudgetGuard` |
| `UnifiedExperienceEvaluation` | Offline deterministic 5-activity ×15min legacy/unified comparison harness | JVM test/build output; not a production runtime path |

### Modified existing files (minimal hooks)

- `Store.java`: `allMemoryRows()` keyset scan removes latest-500 candidate cap in `related()`; ledger creation/recovery/deletion/consent hooks; opt-in import tombstone guard; `refreshDerivedLedger`.
- `CompanionMemory.java`: optional cited ledger context appended to prompt search results.
- `NarrativeRecall.java` / `NarrativeMemory.java`: optional `sources` on recall items; digest lines render `[出典: #…]` when hierarchy digests are enabled; deleted events rebuild digests.
- `Ai.java` / `UsageBudget.java`: optional `reserveFor(...)` budget guard using existing reservation/settlement/single-flight (`Ai.current`).
- `MuseOverlay.java` / `ChatPanel.java`: optional perception routing, acoustic post-processing, cognition/humor prompt hints, emotion snapshot persistence; bubble presentation combines adopted UX styles with f0780a3 tone sync and width cap.
- `PrivacySanitizer.java`: card candidate boundary fix (a card immediately after a phone number is no longer partially consumed and missed).
- Merged Phase 7 files from `21ebee4` and `f0780a3` (UX modules, portable character packs, Stage 4 renderer, canvas, controller, tests, assets). Existing `engawa/webp512` artwork unchanged.

## 3. Data and deletion architecture (schema remains v5)

- **No new database, no schema version bump, no new Gradle dependency.** Control data lives in the existing `narrative(key, body)` table under `unified:memory:ledger`, `unified:memory:tombstones`, `unified:humor:state`, `unified:cognition:*`.
- **Derived memory rule:** every derived record requires at least one live source ID; missing/deleted/disabled/tombstoned sources cause rejection at creation and purge on load/search. Citation strings are stored and rendered with the record.
- **Deletion propagation:** `Store.delete` and `Store.deleteWorkEntries` add ID + 16-hex hash tombstones and cascade derived records; `MemoryArchive` tombstones remain; startup adopts Phase 15 pending markers (`reconcileFrom`); full wipe clears `entries/narrative/api_usage/knowledge_index/prefs` and in-memory ledger; narrative consent withdrawal clears the unified ledger/humor/cognition keys. L6 pinned records never auto-archive but explicit delete/work delete/wipe still removes them.
- **Consent / privacy:** unified outbound prompts use existing `Rules.redact`/`PrivacySanitizer`; `ApiPayload` remains the shared outbound builder; no raw PII is added to logs/state; tombstones never store raw deleted text.
- **Budget / lifecycle:** existing `UsageBudget`/`ApiUsage`/`ApiCostGate`/`CallBudget`/`RuntimeBudget` remain authoritative; the new guard can only defer/deny, never bypass offline/consent/screen-off/thermal/stop restrictions.

## 4. Runtime mode boundaries

| Area | Default | Opt-in path | Release fail-closed? |
|---|---|---|---|
| Unified memory / cognition / humor / perception / budget | **OFF** | prefs boolean `unifiedMemory`, `unifiedCognition`, `unifiedHumor`, `unifiedPerception`, `unifiedBudgetGuard` | New code is inert when false; no new setting UI |
| Spontaneous speech gate | `LEGACY` | debug developer SHADOW (diagnostic only); `DISTILLED` unreachable | Yes (existing Phase 14) |
| Portable character animation / portable packs | `LEGACY` | debug developer opt-in via `CharacterAnimationFlags` | Yes (`mode()` returns LEGACY in release) |
| Adopted veranda/onboarding/bubble UX (`21ebee4`) | Active per adopted Issue #5 design | n/a (existing adopted UX contract; no normal-setting increase) | Uses existing consent/privacy/stop gates |
| P0 visual recovery (`f0780a3`) | Included in merged sources; engine remains opt-in OFF | Developer toggle DEBUG only | Yes |

## 5. Verification levels (see `REGRESSION_REPORT.md`)

- Real-pixel Java2D + before/after PNG + 36 s GIF/MP4 evidence exists in `research/portable-character-visual-recovery/` (merged from `f0780a3`) and `research/character-experience-visual-qa/` (`2d8694b`); Android 15 screenshots exist in `engawa/AFTER_SCREENSHOTS/` (merged from `21ebee4`).
- This branch adds automated JVM/instrumentation checks; no physical Motorola edge 40, real DeepSeek call, human rating, or paid API verification is claimed. See final regression report for exact counts.

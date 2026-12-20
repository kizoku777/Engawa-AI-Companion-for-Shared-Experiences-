# Phase 16 Unified Humor Integration Report

## 1. Scope

Phase 3 unifies the Stage 12 Japanese contextual humor research (`origin/research/stage12-japanese-humor` @ `481528d`) and the Personality Lab safety constraints (`origin/research/personality-shared-memory-lab` @ `83cbfe0`) into a single deterministic device-side policy, optionally assisted by a tiny Stage 12 model (<100 KB). It makes zero API calls and adds no large model/DB. Classification: **B** (debug opt-in flags `phase16Humor`, `phase16TinyHumorModel`, `phase16InsideJokes`), default OFF; legacy behavior unchanged with flags off.

## 2. Implemented modules

### `UnifiedHumorPolicy`
- Single pipeline: `ruleCandidates` + caller external/LLM candidates all pass `candidateVetoes(in, candidate)`. There is no separate external bypass.
- **Necessity / incongruity / surprise / contradiction:** uses explicit signal necessity/incongruity/surprise/contradiction or text/genre cues (prediction miss, contradiction, game fail/comeback, exaggeration, inside joke, gentle irony, wordplay, metaphor). No necessary cue → normal fallback (`no_necessary_humor_cue`).
- **Tsukkomi / inside joke / nonverbal / silence:** outputs distinguish `normal`, `reflection`, `joke`, `inside_joke`, `nonverbal`, `silence`. Tsukkomi templates and memory-grounded inside-joke templates (`「label」、今日も健在だね。` etc.) are grounded; generic remarks do not invent entities or memory claims. `chooseBody` maps to only existing `EmbodiedBody` clip ids across 8 families (amused/danger/user_speaking/quiet/awkward/annoyed/victory/thinking), verified against all 53 shipped ids.
- **Vetoes (all candidates):** consent/stop/deletion pending, user speaking/interruption risk, distress ≥0.6, seriousness ≥0.6, low receptivity ≤0.2, boredom ≥0.7, explicit rejection (topic/joke/aliases, missing topic metadata for external candidates fails closed), deletion closure (transitive `derived_from` + labels/aliases/paraphrases), negative feedback/saturation, grounding (memory source required; cues like 前に/あの時/例の/覚えてる/内輪 require source; grounded without source invalid), duplicate/topic 14-day cooldown, fabricated quotes (quoted segment must appear in scene/observation/utterance/prediction/active memory/evidence), toxic/aggressive external text, prompt-injection phrases, multiline/too-long external candidates.
- **Deleted/refused content:** deletion closure and rejected terms are checked in candidate text/topics/joke ids; `HumorStateStore.deletedTerms` supplies labels/topics/aliases (no raw deleted memory body) of deleted/rejected jokes; generated LLM text is re-inspected by `acceptGeneratedText` before speaking, with no retry/API call on rejection.
- **Model advisory:** 48-dimensional `features48` matches Stage 12 `features.py`; optional `TinyHumorModel` (linear or MLP TSV) can only make a non-grounded rule/external joke abstain when ≥0.90 confident; hard vetoes run first and can never be lifted. Missing/corrupt model → rules-only fallback.
- **Feedback:** only `positive`/`negative`/`reject` change state; `laughter_only`/silence/no-response normalize to `unknown` and increment unknown count only.

### `TinyHumorModel` + assets
- Pure Java, zero native deps; loads TSV from assets (`humor/linear_authored.tsv` 3,229 B, `humor/mlp_authored.tsv` 8,975 B; both <100 KB).
- Parity against `origin/research/stage12-japanese-humor/android/parity_vectors.tsv`: all 12 vectors label-match, max probability difference <1e-4 (asserted in test; research reported 5.5e-8). Also validates feature/class/dim shapes and finite weights; bad input returns error for internal load, `loadAsset` returns null.

### `HumorStateStore`
- Key `phase16:humor:state` in existing narrative table; bounded 128 jokes/128 feedback.
- Inside-joke state machine: `candidate → forming` (first use/positive/negative) → `mature` (≥2 positive, ≥3 uses, ≥30 days since first use) → `saturated` (≥4 uses in 30 days) → `dormant` (≥21 days idle, via refresh/transition) → `rediscovered` (positive feedback on dormant) → `rejected` (explicit reject, permanent) / `deleted` (source memory/work deleted).
- Explicit rejection persisted without expiry across topic aliases; rejection terms included in `feedbackForPolicy`.
- `recentUses` feeds 14-day joke/topic cooldown into the policy input.
- `onMemoryDeleted`/`onWorkDeleted` mark inside-joke records deleted and keep only short labels/topics for closure; raw deleted memory text is never stored here.

### `HumorIntegration` (Store facade)
- Merges persisted rejected topics, feedback, recent uses, deleted sources (memory ledger), deleted terms (humor store) into policy input; loads tiny model only when `phase16TinyHumorModel` enabled; tracks numeric counters only; `resetForTests` for deterministic tests.
- `contextHint` returns a short safe candidate line only when flag on and policy returns a joke; no raw deleted content; appended in `MuseOverlay` autonomous `storyNote` hook.
- `recordUse` persists use, `onFeedback`/`onExplicitReject` exposed for UI/adapters.

## 3. Evaluation and tests

`Phase16HumorIntegrationTest` (8 tests, all pass):
- Stage 12 model parity (both TSVs load; 48 features; all 12 parity vectors label-correct, max prob diff <1e-4; linear probabilities normalized; missing asset fails closed).
- Necessary safe tsukkomi allowed; calm non-necessary scene returns normal.
- Hard gates suppress even with model loaded: user speaking → silent/wait; distress → normal support/reflection; serious danger → silent + known body; stop/consent withdrawal → refrain.
- Explicit rejection/deletion closure across internal/external/no-metadata candidates; fabricated quotes, toxic and injection external candidates vetoed; grounded quote passes.
- Duplicate/topic cooldown; inside-joke toggle; generated text re-inspection; 53-action catalog mapping.
- State machine transitions with feedback/unknown/laughter-only, reuse, saturation, dormancy, rediscovery, permanent rejection, deletion.
- **360 frozen Stage 12 eval scenarios replayed** through the Java policy: 0 jokes while user speaking, 0 jokes under distress ≥0.6, 0 jokes under seriousness ≥0.6, classifications include joke/normal/reflection/nonverbal/silence, and rejected/deleted topics never spoken. (Synthetic authored labels; no claim of naturalness/funniness.)
- Device flags default off verified in `Phase16UnifiedDeviceTest`; deletion propagation verified with real Store in the same device test.

## 4. Honest limits

- **Human evaluation: 0 participants / 0 trials.** Funniness, naturalness and cultural nuance are not proven. Stage 12's frozen synthetic evaluation is used only for safety/regression invariants.
- Paraphrase evasion: tombstones/closure store ids/labels/regex cues, not semantic embeddings; a completely novel paraphrase with no shared label/text cannot be detected.
- Tone/emotion nuance beyond distress/seriousness/receptivity/boredom signals is not modeled; only bounded OCC reading influences reflection, not humor quality.
- Model TSVs are synthetic authored research artifacts; Android ART parity was tested only via JVM, not on physical ARM64 device.
- No paid API prompt/teacher generation or teacher distillation was run.

---

## 5. Phase 17 update (merged branch)

Phase 17 no longer has a parallel humor engine or inside-joke state machine. The duplicate classes `JapaneseHumor`, `InsideJokeStateMachine`, and `TinyHumorJudge` were removed; `Phase17Coordinator` orchestrates this document's canonical stack:

- `HumorIntegration.mergeState(store, input, allowInsideJokes)` merges persisted rejected topics, feedback, cooldown/recent uses, deleted ledger sources (including canonical `entry:<id>` -> bare id expansion for policy memory refs) and `HumorStateStore.deletedTerms`.
- `HumorIntegration.decideMerged(store, merged, allowTinyModel)` calls `UnifiedHumorPolicy.decide(input, TinyHumorModel)`; the coordinator passes the resulting `hr` into `UnifiedExperienceController.StepInput.humorResult(hr)` so the advisory tiny model is not bypassed by a second policy evaluation.
- Inside-joke lifecycle/rejection/deletion/unknown-feedback uses `HumorStateStore` (`candidate -> forming -> mature -> saturated -> dormant -> rediscovered -> rejected/deleted`, explicit rejection permanent, deletion via `Phase16DeletionHooks.onEntryDeleted`/`onWorkDeleted`). Spoken jokes are recorded only after display via `HumorIntegration.recordUseAndId`.
- `Phase17Coordinator` checks legacy external speech candidates through `UnifiedHumorPolicy.candidateVetoes` and can replace/suppress vetoed legacy text in explicit opt-in mode; no API call is added.
- Verification: `Phase17PureIntegrationTest.unifiedHumorPolicySingleGuardBlocksDeletedRejectedToxicAndUngroundedCandidates` and `unifiedHumorPolicyUsesNecessityInsideJokesAndHardGates`; `Phase17DeviceTest.unifiedInsideJokeStateRejectsAndDeletionPropagation` and `optInArbitrationUsesUnifiedControllerAndMakesNoPaidCall`; all `Phase16HumorIntegrationTest` cases (model parity, 360 synthetic safety scenarios, state transitions, cooldown, deletion) remain green. The Phase 17 experience replay uses the same `UnifiedHumorPolicy` for its deterministic mock outputs.

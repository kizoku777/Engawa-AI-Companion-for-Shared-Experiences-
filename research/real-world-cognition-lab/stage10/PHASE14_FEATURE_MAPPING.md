# Stage 10 — Phase 5: Emotional Importance & Phase 14 Feature Mapping

- Code: `scripts/importance.py`, `scripts/phase14_adapter.py`; outputs `results/importance_results.json`, `results/temporal_results.json` (importance summary).
- Product interfaces were read **read-only** from `fix/phase14-privacy-persistence @ a30a2b8` (`engawa/app/src/main/java/dev/...`). No product code was modified; the adapter is a Python design/validation artifact for the Android handoff.

## 1. Nine required output signals

`importance.score_event(event, state=None, temporal=None)` returns every signal in [0,1] plus evidence/observed/inferred flags:

| Signal | How it is computed (summary) |
|---|---|
| `importance` | Event base weight + observable context modifiers (HP after hit, boss active, near-victory, repeat streak, sudden change, time-to-victory, streak) + `0.04*surprise + 0.03*urgency`; damped ×0.75 if `uncertainty > 0.75`; clamped. |
| `novelty` | `0.95 * exp(-0.45 * seen_count)` (repeated events lose novelty); 0 for unknown events. |
| `urgency` | `0.55*base` + danger modifiers (low HP, near-death, boss, near-victory, streak≥2, fatal), damped ×0.9 for positive events. |
| `surprise` | `0.25 + 0.55*sudden_change`; +0.2 if sudden_change > 0.5. |
| `uncertainty` | `0.15 + 0.85*(1 - confidence) + 0.15*pattern_break`; 1.0 for unknown event. |
| `success` | **Evidence-gated:** 1.0 only for `victory, reward, heal, mission_progress, revive` or `comeback` when `comeback_evidence ≥ 0.5`; otherwise 0. |
| `failure` | **Evidence-gated:** 1.0 only for `death, defeat, hp_low, repeated_failure`; otherwise 0. |
| `comeback` | `clamp01(temporal.comeback_evidence)` for `comeback`; if `< 0.5` it is forced to 0.0 and importance demoted to ≤ .55 with evidence `comeback_evidence_insufficient`; 0 for other events. |
| `repeated_attempt` | `clamp01(streak / 5)` when `streak > 0`, else 0. |

**Hard rule honored:** no evidence-free win/loss/comeback claims. `score_event("portal_glitch", event_known=False)` returns unknown=true, importance 0, uncertainty 1.0, success/failure/comeback 0. `comeback` with `comeback_evidence=0.2` returns comeback=0, success=0, importance 0.5749, evidence `comeback_evidence_insufficient`.

## 2. Context-dependent importance (same `attack`, different context; synthetic designed scenarios)

| Context variant | State / temporal inputs (summary) | Importance | Urgency | Surprise | Notes |
|---|---|---|---|---|---|
| normal_small_damage | HP 82→70, no boss, conf .92, sudden .20 | **.3953** | .2310 | .3600 | baseline hit |
| boss_damage | HP 70→58, boss, sudden .35 | **.5016** | .3310 | .4425 | + boss evidence |
| low_hp_damage | HP 22→10, sudden .55 | **.7714** | .7110 | .7525 | `hp_after<=22`, `hp_after<=10`, sudden_change |
| repeated_failure_hit | HP 18→6, boss, streak 3, seen 2, sudden .60 | **1.0000** | .8110 | .7800 | novelty drops to .3862, repeated_attempt .6 |
| near_victory_crisis | HP 14→5, boss, near_victory, sudden .70 | **1.0000** | .9710 | .8350 | capped at 1.0 |
| fatal_hit | HP 12→0, boss, near_victory, streak 1, sudden .80 | **1.0000** | 1.0000 | .8900 | fatal_damage evidence; capped |

- Ordering vs designed severity rank: **Spearman ρ = .9411** (ties at the 1.0 ceiling for the three most severe variants); the fixed-prior baseline gives constant importance for `"attack"` (ρ = 0 by construction / undefined constant).
- **Caveat:** these are designed synthetic scenarios, not human-annotated emotional importance. The top three variants saturate at 1.0, so fine ordinal resolution above near-victory is absent.
- **Conservative failure flag:** all six variants use event `"attack"`, so `failure` stays 0.0 even for `hp_after=0` (only `death/defeat/hp_low/repeated_failure` set failure=1.0). A fatal hit raises importance/urgency and adds `fatal_damage` evidence, but downstream OCC desirability remains neutral until a death/defeat event is asserted. This avoids evidence-free failure claims but is a known semantic gap to revisit with a dedicated death event.

### 2.1 Default-context event scores (synthetic defaults: HP 70, conf .9, sudden .4 if important else .15)

| Event | Importance | Urgency | Success | Failure | Comeback |
|---|---|---|---|---|---|
| normal_play | .0336 | .0110 | 0 | 0 | 0 |
| benign_change | .0641 | .0275 | 0 | 0 | 0 |
| loading | .1759 | .0880 | 0 | 0 | 0 |
| menu | .2979 | .1540 | 0 | 0 | 0 |
| reward | .6074 | .2871 | 1 | 0 | 0 |
| heal (HP 24→62) | .6970 | .2723 | 1 | 0 | 0 |
| hp_low | .8191 | .6760 | 0 | 1 | 0 |
| boss_spawn | .8598 | .7010 | 0 | 0 | 0 |
| repeated_failure (streak 1) | .9081 | .6420 | 0 | 1 | 0 |
| defeat | .9585 | .6560 | 0 | 1 | 0 |
| comeback (evidence .85) | .9797 | .6950 | 1 | 0 | .85 |
| victory | 1.0000 | .4752 | 1 | 0 | 0 |
| unknown (`portal_glitch`) | 0 | 0 | 0 | 0 | 0 |

## 3. Mapping to Phase 14 interfaces (`phase14_adapter.py`)

Targets (read-only): `dev.engawa.policy.SpontaneousSpeechGate` (`Features` record has 22 floats; `evaluate(Features, Mode, Decision)` returns `IGNORE / SILENT_EMBODIED / SPEAK` and `EmbodiedHint`), `dev.muse.plus.EmbodiedReactionScheduler` (5 s game cooldown, hint→existing clip mapping, activityKey "game"), `dev.muse.plus.OccAppraisal` (`Input` desirability/expected/certainty/agency/foreshadowPayoff/predictionHit/surprise; `Reading`/`feeling()`).

### 3.1 `SpontaneousSpeechGate.Features` 22-float order → Stage 10 source

| # | Phase 14 field | Stage 10 source (from 9 signals) |
|---|---|---|
| 0 | visualEventScore | `importance` |
| 1 | sceneTransition | `min(1, 0.6*surprise + 0.4*importance)` |
| 2 | audioCueConf | 0.0 (visual-only Stage 10; owned by audio pipeline) |
| 3 | audioAvailable | 0.0 |
| 4 | mediaDialogue | 0.0 |
| 5 | occIntensity | `min(1, 0.4*importance + 0.6*max(success, 0.9*failure, comeback))` |
| 6 | occArousal | `min(1, 0.55*importance + 0.35*urgency + 0.15*surprise)` |
| 7 | occValenceAbs | `max(success, 0.9*failure, comeback)` |
| 8 | expectationGap | `min(1, 0.5*surprise + 0.5*novelty)` |
| 9 | foreshadowPayoff | `comeback` (proxy, only with comeback evidence) |
| 10 | predictionEvent | 1 if `success>0` or `comeback>0`, else 0 |
| 11 | truthCorrection | 0.0 (not a Stage 10 claim) |
| 12 | userSpeaking | 0.0 (Phase 14 runtime owns it) |
| 13 | tenseScene | `min(1, 0.5*failure + 0.3*urgency + 0.4*(1-uncertainty))` |
| 14–16 | activityVideo / activityGame / activityReading | 0/1/0 for `activity="game"` |
| 17 | recencyNorm | runtime arg default 0.2 |
| 18 | utteranceLoad10m | 0.0 (Phase 14 runtime) |
| 19 | embodiedReady | 1.0 (runtime gate flag) |
| 20 | evidenceDuplicate | adapter arg default 0.0 (runtime sets from dedup) |
| 21 | budgetOk | adapter arg default 1.0 (runtime budget) |

- Validation (in `tests/test_stage10_temporal.py` and `results/importance_results.json` `phase14_adapter_checks`): **gate_dim_ok = true**, all values finite, all in [0,1].

### 3.2 `EmbodiedReactionScheduler` hint proposal (`to_embodied_hint`)

- Unknown event → `{"activity":"game","hint":"NONE","intensity":0.0,"reason":"unknown_event_abstain"}`.
- comeback > .5 or (success > .5 and importance ≥ .6) → `SURPRISE_GLANCE` (victory_or_comeback); example victory → intensity .4687.
- failure > .5 and importance ≥ .7 → `QUIET_EMPATHY` (loss_or_low_hp); example defeat → intensity .7549.
- importance ≥ .65 → `ATTENTIVE_TENSE`; surprise ≥ .5 and importance ≥ .4 → `SURPRISE_GLANCE`; else `COOLDOWN_PRESENCE`.
- The scheduler itself enforces the 5 s game cooldown and rotates existing clips (`tense/nervous`, `emotional_silence/moved/book_sad`, `surprise/curious_lean/look_around`). Stage 10 does not bypass it and emits no clips/actions directly.

### 3.3 `OccAppraisal.Input` proposal (`to_occ_input`)

- `desirability = clamp(success + comeback - failure, -1, 1)`; `expected = 0`; `certainty = 1 - uncertainty` (min .05); `agency = -0.5` (circumstance/other, not the companion's own act); `outcome_known = not unknown and (success>0 or failure>0 or comeback>0)`.
- Examples: victory → desirability +1.0, certainty .8075, outcome_known true; defeat → −1.0, true; unknown → desirability 0, certainty .05, outcome_known false. Adapter does not set foreshadowPayoff/predictionHit on OCC except as documented above; the Android integrator must wire those flags explicitly and only when evidence exists.

## 4. Integration contract and cautions

1. Phase 14 flags (`cognitiveCompanion`, legacy release behavior of spontaneous speech per Astra Phase 15 review) stay authoritative; Stage 10's signals are features, not a decision to speak. SpeechGate threshold/cooldown/dedup logic remains in Phase 14.
2. Do not feed non-zero audio/dialogue/userSpeaking fields from Stage 10 (visual-only).
3. Evidence must travel with the event: each importance score carries `evidence[]`, `observed`, `inferred`, `unknown`; persist opaque evidence IDs rather than raw game frames/text (privacy).
4. `unknown=true` events must be ignored/abstained (`NONE`, outcome_known=false) and must never trigger win/loss/comeback claims.
5. Multi-frame guard: a single frame's importance should be gated by temporal persistence/cooldown in the runtime (see `TEMPORAL_REASONING_REPORT.md` duplicate-rate measurements on synthetic streams).

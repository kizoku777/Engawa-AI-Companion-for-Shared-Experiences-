# Stage 10.6 — Humor Engine & Inside-Joke Candidate Integration Spec (Phase 5)

- Branch `research/stage10.6-semantic-game-distillation`. **Specification only; no product or Stage 12 code changed.** Stage 12 Japanese Humor research (`origin/research/stage12-japanese-humor`, read-only) and existing `EmbodiedBody` / `SpontaneousSpeechGate` / `EmbodiedReactionScheduler` APIs were consulted.
- Purpose: define how **evidence-grounded game events** may become *candidates* for the Stage 12 Humor Engine (including shared inside jokes and spontaneous reflection), without repeating Astra Phase 15 failures (joke proposed after rejection, deleted-content resurrection, unsupported claims, user-distress insensitivity). No joke generation is enabled or claimed in Stage 10.6; no paid API call.

## 1. What game understanding can contribute (structured inputs only)

Humor candidates must come from the same structured `GameEvent` records as `MEMORY_INTEGRATION_SPEC.md` (time, type, subject, state=observed/inferred, confidence, importance, relations, evidence IDs, work_id). Raw screenshots/OCR text are not passed to humor prompts; only minimal neutral summaries + opaque evidence IDs + numeric signals.

| Game event pattern (requires accepted, non-unknown events with evidence) | Candidate humor mechanism (Stage 12 taxonomy) | Guardrails |
|---|---|---|
| Repeated failure (`retry` ×≥2 with same cause) followed by success (`victory`) in same work | `callback` → `inside_joke` seed ("the boss that took N tries") | Only after observed victory + retries; never mock user distress; no claim before victory. Share as memory-linked inside-joke candidate only with user opt-in and if user engages positively. |
| Explicit prediction in memory ("this try will fail/win") contradicted by observed outcome | `prediction_miss_joke` (self-deprecation / gentle irony about Engawa's expectation, not the user) | Prediction must be stored as prediction (not fact); outcome observed; no user blame. |
| Dramatic comeback (`hp_low`/low health → `heal` → `victory` with evidence) | `gentle_irony`/`exaggeration` ("that was almost a full dramatic arc") | Only if user appears amused/not stressed; no levity during distress/serious flags. |
| Sudden reversal (`advantage`→`defeat` or `boss_spawn`→`death`) | `wry_chuckle` / `tsukkomi` at the game situation | Target the game situation/absurdity, never the player's skill; abstain if user high-distress. |
| OCR-confirmed absurd number/score (e.g., huge combo/score with visible evidence) | `exaggeration` / `wordplay` | OCR-only numbers are proxy; require visual confirmation and low stakes; never leak HUD text/private names. |
| Prior inside joke from Stage 12 memory + matching observed game pattern (e.g., same "boss" again) | `callback`/`inside_joke` | Reuse Stage 12 `active_memories()` + `allowed_memory_ids`; deletion closure mandatory (no resurrection). |
| Unknown/ambiguous/low-confidence (`unknown`/abstain) | **none** (silence / `COOLDOWN_PRESENCE`) | No joke on speculative or inferred events. |

## 2. Integration hooks (read-only references)

1. **Stage 12 Humor Engine API surface (as documented in `origin/research/stage12-japanese-humor/HUMOR_GATE_REPORT.md`):**
   - `UnifiedHumorPolicy` / `rules.decide()` and `models.rule_plus_mlp_decide()` — hard safety vetoes (user speaking, distress, seriousness, rejection, saturation, deletion, low receptivity), `unified_candidate_check()`, candidate types (`tsukkomi, gentle_tease, self_deprecation, gentle_irony, wordplay, metaphor, exaggeration, prediction_miss_joke, callback, inside_joke`), outputs `joke | normal | silent | refrain | wait`, body choice via `choose_body()`.
   - `active_memories()`, `deletion_closure()`, `rejection_terms()` — Stage 10.6 `GameEvent` records must not bypass these; `work_id` + opaque evidence IDs must be included in deletion closure so deleting game memory/session removes any derived humor candidate/inside joke.
   - Frozen evaluation set of Stage 12 (360 cases) and human evaluation protocol remain the evaluation authority; Stage 10.6 does not claim to evaluate Japanese humor quality.
2. **Phase 14 / EmbodiedBody:** silent/nonverbal humor candidates map only to existing Stage 12/Phase 2 routines and existing 53 behavior IDs (`wry_chuckle`, `inside_joke_smile`, `laugh_shoulder`, `laugh_hard`, `victory_comeback`, `tense`, `lose`, etc.); no new animations/assets. `EmbodiedReactionScheduler` remains responsible for activity cooldowns (game 5 s) and hint→clip mapping.
3. **SpontaneousSpeechGate:** humor utterances still go through `SpontaneousSpeechGate` (`SPEAK` only when gate allows); `SpontaneousSpeechGate.Features` fields (`visualEventScore`, `occArousal`, `activityGame`, `recencyNorm`, `evidenceDuplicate`, `budgetOk`, etc.) come from Stage 10.5 adapter; Stage 10.6 does not invent extra gate channels.
4. **CompanionMemory / inside-joke storage:** shared inside jokes are written only via Stage 12's accepted memory path after user-positive interaction, with provenance `source_event_ids`, `work_id`, `created_at`, and `deletable=true`; never auto-created from a single game event or unverified OCR proxy.

## 3. Safety and truth contract (must be enforced before any candidate is emitted)

1. **No fact invention:** game events carry `observed` vs `inferred`; humor prompts may mention only observed facts (or explicitly marked predictions for `prediction_miss_joke`). Causal candidates remain speculative.
2. **No future information:** candidate generation at wall time `now` uses only events with evidence time ≤ now; predictions have target time and are not resolved until outcome evidence arrives.
3. **Deletion closure:** when `WorldModelSession.forgetWork(work)` or `CompanionMemory.deleteMemory/forgetWork` runs, all derived humor candidates, inside-joke seeds, and proactive prompts referencing those events must be removed; no archive/cache rehydration (Phase 15 invariant).
4. **User state priority:** user speaking, distress, seriousness, rejection history, low receptivity, and SEVERE device/runtime state veto humor before generation (Stage 12 hard gates); unknown game state → no joke.
5. **Inside jokes are shared memories, not mockery:** never create an inside joke that targets a person's failure, real identity, private OCR text, or user error; only game-world absurdities/Engawa's own prediction misses, and only after mutual positive interaction.
6. **Rate/cooldown:** rely on Stage 12 budget + Phase 14 cooldowns; Stage 10.6 event dedup prevents double-triggering (OCR + visual) of the same joke candidate.
7. **No generative evaluation claim:** Stage 10.6 provides candidate triggers and evidence schema only; naturalness/quality/human reception are unverified and require Stage 12 human evaluation.

## 4. Candidate-self-test plan (not executed in product)

- Unit-test `GameEvent → humor candidate` rules with synthetic structured events: repeated_failure→victory yields `callback` seed only when ≥2 retries + observed victory; `unknown` yields none; future-dated evidence rejected; deletion of work cascades to candidate list; distress flag vetoes all; rejected phrase veto preserved.
- No real user data, no real API call, no new character assets.

## 5. Status

- **Not enabled / not integrated.** Spec only; current semantic detectors miss acceptance targets, the VLM teacher comparison executed on L4 in bounded scope showed no usable teacher win (see `FINAL_REPORT.md`, `TEACHER_FAILURE_ANALYSIS.md`), and Stage 12 human evaluation has not been run with game events. Integrators should implement after Stage 12 + Phase 15 tests pass and shadow mode is clean.

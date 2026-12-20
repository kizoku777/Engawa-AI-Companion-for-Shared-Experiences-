# Stage 10.6 — Memory & Companion Integration Spec (Phase 5)

- Branch `research/stage10.6-semantic-game-distillation` (base `cef05dd`). **Specification only; no product code modified.** Product classes below were inspected read-only in `engawa/app/src/main/java/` (`dev.muse.plus.*`, `dev.engawa.policy.*`) and prior research branches (Phase 14, Stage 10/10.5, Astra Phase 15 audit, personality shared-memory lab). No automatic product integration is claimed; all game-derived writes must remain opt-in/shadow behind existing flags until human-labelled validation (`FINAL_REPORT.md`).

## 1. Structured game event (canonical record)

Game events are **not just labels**. Every accepted detection/observation is represented as:

```json
{
  "event_id": "s106:<video_or_session>:<seq_no>",
  "work_id": "<session/work id used for deletion cascade>",
  "observed_at_ms": 1766230000000,
  "game_time_s": 64.0,
  "time_source": "screen_observation | inferred_timestamp",
  "event_type": "victory|defeat|damage|heal|death|revive|warning|reward|comeback|retry|hud_number_change_proxy|unknown",
  "subject": "player|team|feed_reported|unknown",
  "state": "observed | inferred | unknown",
  "confidence": 0.0,
  "uncertainty": 0.0,
  "importance": 0.0,
  "novelty": 0.0,
  "urgency": 0.0,
  "surprise": 0.0,
  "success": 0.0,
  "failure": 0.0,
  "comeback": 0.0,
  "repeated_attempt": 0.0,
  "evidence": [
    {"id": "ev_opaque_hash", "kind": "hud_number|ocr_token|visual_event|feed_text", "frame_time_s": 64.0, "summary": "health 100->30", "frame_ref": "ephemeral_only"}
  ],
  "causal_candidates": [
    {"cause": "damage_or_death_transition", "speculative": true, "evidence_ids": ["ev_opaque_hash"]}
  ],
  "relation_to_past": {"relation": "follows_within_10s|same_attempt|recovered_from|retry_of", "prev_event_id": "s106:...:0031", "prev_event_type": "hp_low"},
  "display_hint_candidate": "ATTENTIVE_TENSE|QUIET_EMPATHY|SURPRISE_GLANCE|NONE",
  "consult_cloud_llm": false,
  "provenance": {"model": "cascade_state_machine|student|teacher_audit", "pipeline": "screen_only", "policy_version": "s106-v1"}
}
```

Rules:
1. **Observed vs inferred:** `observed` requires direct visible evidence at `t ≤ now`; `causal_candidates` are always marked speculative; OCR-proxy / teacher labels are never written as observed facts without human audit. `outcome claims` (`victory/defeat/comeback/death`) start as inferred/shadow claims unless multi-frame visual+OCR evidence meets product threshold; unfounded claims must be prevented (`state=unknown` + `verbatim` fallback to none).
2. **No future leakage:** each evidence frame has `frame_time_s ≤ game_time_s ≤ capture wall time`; temporal models use causal windows only; predictions stored separately with explicit target time. Game event writers must not backfill past events using future frames; if a late frame arrives, it is recorded as a new revision (see TruthMaintenanceLayer).
3. **Importance signals:** reuse `importance.score_event` (9 signals, evidence-gated success/failure/comeback; Stage 10.5 adapter). No win/loss/comeback claim without evidence.
4. **Unknown/abstain:** low confidence/uncertainty → `event_type="unknown"` or drop; emit no user-facing assertion; log only aggregate counters.
5. **Privacy:** no raw screenshots/OCR text stored in memory; only opaque evidence IDs/short summaries and numeric signals; screenshots remain in memory only (consistent with product privacy rules).

## 2. Mapping to existing classes (read-only signatures)

### 2.1 `WorldModelSession` (`engawa/app/src/main/java/dev/muse/plus/WorldModelSession.java`)
- `synchronized void observeScreen(long nowMs, String app, String activity, String text, String work, List<String> people, List<String> audioTags, boolean dialogueHint)` — existing screen observation entry; game adapter must **not** inject raw game OCR/screenshots into `text` (privacy); instead call `recordState`.
- `synchronized Ev recordState(String eventType, Map<String,Object> attrs, long nowMs, String source, double confidence, String work)` — primary ingestion for each structured game event: `eventType = "game:" + event_type` (e.g., `game:victory`), `attrs` holds numeric signals/evidence IDs/subject/time, `source = "sensor:screen:stage10.6"`, `confidence = calibrated confidence` (never >0.9 from synthetic-only model), `work = work_id` so `forgetWork(work)` deletes it and derived state.
- `synchronized Ev recordFact(String topic, String value, long nowMs, String source, double confidence)` — only for **observed, high-confidence** terminal results after human-validated policy (e.g., `topic="game:result"` with visible final banner/scoreboard evidence); default policy: write `recordState` first in shadow; fact write gated behind opt-in and reversible via ledger.
- `synchronized Ev recordStatement(...)` — only if the user/another person explicitly says a game fact (e.g., "I beat the boss"); do not convert model inferences into statements.
- `synchronized Ev recordForeshadow(String hint, long nowMs, List<String> entities)` / payoff events — optional for comeback/retry narrative arcs only when an explicit `comeback`/`retry` event sequence is observed; never generated from speculative labels.
- `synchronized Ev recordIssue(String issue, long nowMs)` / resolve — candidate hook for repeated failure/retry arcs (`game:retry` + earlier failures); subject to same evidence gating.
- `synchronized String recordPrediction(String predictor, String proposition, double probability, long targetMs, long nowMs, String work)` — if the companion anticipates an outcome ("boss might enrage"), store as explicit prediction with target time; never as fact. Outcome evaluated only from later observed evidence (`recordPredictionOutcome`).
- `forgetWork(String work)` / `forgetText(String deletedText)` / `forgetStored*` — deletion cascade: every Stage 10.6 write carries `work`; deleting a work/session removes game states, highlights, facts, and derived memories keyed to opaque event IDs. Derived summary entries must be recomputable only from remaining events (tombstone/derived-deletion pattern from Phase 15 fix `a30a2b8`).

### 2.2 `NarrativeUnderstanding` (`NarrativeUnderstanding.java`)
- `void ingest(Ev e)` — consumes `WorldModelSession` events; Stage 10.6 supplies only structured `state` events (no free-form speculative text in `text` fields beyond short neutral evidence summaries) so thread detection cannot treat guesses as facts. Narrative threads should be driven by observed event sequences (e.g., `death → retry → victory` = persisted-arc candidate), with `observed/inferred` preserved in attrs.

### 2.3 `TruthMaintenanceLayer` (`TruthMaintenanceLayer.java`)
- `void ingest(Ev e)`, `Claim`/`State`/`Prediction`/`Revision`/`Justification` — game observations that assert facts (result, score, item gained) become claims with `source=sensor:screen:stage10.6`, `confidence`, evidence IDs; conflicting later evidence creates a `Revision`, not silent overwrite. Low-confidence/unknown events do not enter as claims. Predictions (win/loss expectation, comeback) are separate `Prediction` entries with target time; their outcome evaluation uses later observed evidence only; no retroactive future info.

### 2.4 `OccAppraisal` (`OccAppraisal.java`)
- Use Stage 10.5 `phase14_adapter.to_occ_input` mapping: `desirability = clamp(success + comeback - failure)`, `expected=0`, `certainty=1-uncertainty`, `agency=-0.5` (circumstance/other), `outcome_known = not unknown and (success>0 or failure>0 or comeback>0)`. Only call `OccAppraisal` for accepted structured events; unknown events do not feed emotion appraisals as facts.

### 2.5 `CompanionMemory` (`CompanionMemory.java`)
- `observeTurn(speaker,text,at,work,personId)` is for dialogue turns; game events are not dialogue. Store game moments as **episodic summaries derived from structured events**, only when there is a user-facing shared moment (e.g., after a spoken reaction or explicit user comment) and only in shadow/opt-in mode. Each memory record stores `work`, source event IDs, observed/inferred provenance.
- Deletion: `forgetWork(work, now)`, `deleteMemory(episodicId, now)`, `deleteMapped(...)` — game-derived episodic memories must carry `work` and opaque source IDs so deleting the session/work deletes both primary and mapped memories. No derived summary may reference deleted events; no resurrection from caches/archives (verify against Phase 15 tombstones).

### 2.6 `SpontaneousSpeechGate` (`dev.engawa.policy.SpontaneousSpeechGate`)
- Reuse Stage 10.5 22-float mapping `to_gate_features`: `visualEventScore=importance`, `sceneTransition≈0.6*surprise+0.4*importance`, `occIntensity/Arousal/ValenceAbs`, `expectationGap`, `foreshadowPayoff=comeback` (evidence-gated), `predictionEvent`, `tenseScene`, activity flags, `recencyNorm`, `evidenceDuplicate` (runtime dedup), `budgetOk` (runtime); audio/dialogue/userSpeaking fields 0 from visual pipeline. Phase 14 runtime remains authoritative for SPEAK/SILENT_EMBODIED/IGNORE, thresholds, cooldown, budget, user-speaking guard. Stage 10.6 does not bypass gate.

### 2.7 `EmbodiedBody` (`EmbodiedBody.java`)
- Accept silent hint proposals (`ATTENTIVE_TENSE`, `QUIET_EMPATHY`, `SURPRISE_GLANCE`, `NONE/COOLDOWN_PRESENCE`) through Phase 14 `EmbodiedReactionScheduler` (5 s game cooldown, activityKey="game"), which maps to existing 53 behavior IDs; Stage 10.6 only supplies hints when event accepted and not duplicate; SEVERE thermal/battery stops new inference (`RuntimeBudget`).
- `EmbodiedBody.tick(...)`, `updatePreference`, `resetAll` remain product-owned; no new clips/assets are created by Stage 10.6.

## 3. Deletion, truth, and safety invariants (testable checklist for integrators)

1. **No future frames:** evidence timestamp ≤ event timestamp ≤ write time; unit test feeds a future-dated evidence frame and expects rejection.
2. **Observation vs inference:** every persisted event has `state` and `observed` flag; `causal_candidates` always `speculative=true`; inference never promoted to fact without new observed evidence.
3. **Deletion cascade:** `forgetWork(work)` removes all game events, derived narrative threads (`NarrativeUnderstanding`), claims/predictions referencing them, episodic game memories, and highlight queues; no rehydration from archive/cache; verify with grep/test like Phase 15 adaptation.
4. **No unfounded severe claims:** `victory/defeat/death/comeback` require ≥2-frame visual evidence and/or explicit overlay/OCR evidence; otherwise emit `unknown`/no claim; count false claims in shadow logs.
5. **Unknown abstention:** `unknown=true` or confidence below calibrated threshold → no speech/highlight/memory write; only aggregate metric.
6. **Dedup:** runtime holds `(event_type, time_bucket)` + opaque evidence hash; same event within cooldown (e.g., 2–5 s) suppressed; OCR/proxy events cannot re-trigger the same semantic event.
7. **Opt-in and shadow:** all Stage 10.6 ingestion starts in SHADOW (no user-visible speech/action/memory write) until human-labelled semantic validation and device thermal tests pass.

## 4. Status / unverified items

- No product code was modified; no ingestion was executed in the product.
- The mapping is a design contract based on read-only signatures; product owners must validate thread/claim behavior with unit tests.
- Current semantic detector accuracy is below acceptance (`FINAL_REPORT.md`, `FAILURE_ANALYSIS.md`); therefore this spec is **future-ready only**, not an approval to enable user-facing game claims.
- Teacher/VLM validation executed on L4 in bounded scope (no usable teacher win; see `FINAL_REPORT.md`/`TEACHER_FAILURE_ANALYSIS.md`); memory schema is teacher-agnostic and will accept teacher-audited events only after human review.

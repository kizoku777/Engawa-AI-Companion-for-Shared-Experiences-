# G18 Deadline-Bounded Hybrid Composer (2026-12-23)

Status: **CPU-only cycle; GPU disabled; no Colab calls; no model inference;
no paid API.** `achievedClaim=false`, `gpuUsed=false`, `gpuSession=none`,
paid API `$0`. G18 remains **NOT ACHIEVED**.

## 1. Why this is a different approach

Prior cycles spent their work on frozen preregistration/launch hardening and on
a fixed-template local composer baseline (`A4-G18-LOCAL-COMPOSER-001`). The
local baseline trivially met latency but failed the frozen 32-row heuristic
screen check on `screen_grounded_rate` (0.75 < 0.80), and no owned GPU was
available to run the frozen LLM screen. Another prereg or another fixed-cap
LLM CPU run would not change that evidence gap.

This cycle instead tests an architecture that addresses the top-priority
directive directly: **deadline-bounded hybrid generation with an always-ready
local fallback**. The controller treats the LLM stream as an opportunistic
quality source that is accepted only if it produces validated complete
utterances before hard deadlines; otherwise the local grounded plan fills the
missing slots. This gives a hard upper bound on first/full latency and display
gaps without depending on a fast GPU, while preserving the LLM path when it is
fast enough.

Experiment ID: **`A4-G18-DEADLINE-HYBRID-001`**

## 2. Implementation

- Script: `stage_a4/scripts/a4_g18_deadline_hybrid.py`
- Tests: `stage_a4/scripts/test_g18_deadline_hybrid.py` (15 tests)
- Preregistration (written before execution):
  `stage_a4/results/g18_deadline_hybrid_prereg.json`
- Results: `stage_a4/results/g18_deadline_hybrid_results.json`
- Raw rows:
  - `stage_a4/results/g18_deadline_hybrid_local_rows.jsonl` (360 rows)
  - `stage_a4/results/g18_deadline_hybrid_controller_rows.jsonl` (432 rows)
- Blind review packet/key for the 32-row heuristic screen:
  `stage_a4/results/g18_deadline_hybrid_blind_review.json`,
  `stage_a4/results/g18_deadline_hybrid_blind_key.json` (human review
  `NOT_RUN`).

### 2.1 Local grounded composer v2

`local_grounded_composer_v2` composes three short utterances per scenario
with zero LLM decode. It keeps the strict format serializers/parsers and local
metadata/display pacing of `a4_latency_core.py`, and adds:

- event-grounded lines for all 12 frozen scenarios, including a user-question
  answer in the first line for the 6 scenarios that contain a question;
- single-mode A-only speaker enforcement;
- a generic fallback plan for unknown events for future scenarios (not used by
  the frozen 12 scenarios);
- explicit dedupe/echo logic shared with the hybrid controller.

### 2.2 Deadline controller

Constants (inside the G18 gates):

- first meaningful deadline: **950 ms** (gate: <= 1000 ms)
- full generation deadline: **2800 ms** (gate: <= 3000 ms)
- display gap target: **150-600 ms**
- target utterances: **3**
- interrupt processing budget: **<= 100 ms**

Behavior:

1. At request start the local plan is prepared immediately (~0.1 ms on CPU).
2. Candidate LLM utterances are accepted only if they are meaningful,
   semantically complete, use an allowed speaker for the mode, are <= 35 chars,
   are not a verbatim user-question echo, and are not an exact normalized
   duplicate of an already selected utterance (LLM or local).
3. Slot 0: if no valid complete LLM utterance arrives before 950 ms, the
   controller cancels the stream and commits the entire local plan. If one
   arrives, it is used and the controller continues slot-by-slot.
4. Later slots: slot deadline is `min(full_deadline, previous display + 600 ms)`.
   If no valid LLM utterance is available by that deadline, the next unused
   local line fills only that slot; future LLM events remain eligible for later
   slots. This keeps every normal display gap within 150-600 ms.
5. User interrupt: pending LLM work is cancelled synchronously and remaining
   slots are filled locally; handling time is measured in CPU time.
6. Final selected utterances are serialized to the requested format and parsed
   by the real strict parser; parse latency is conservatively added to arrivals.

### 2.3 Controller trace validation (NOT model evidence)

Because GPU/model execution is disabled, controller behavior is tested with
six deterministic synthetic complete-event arrival traces over 12 scenarios x
2 modes x 3 formats (432 rows):

| Profile | Synthetic arrivals | Purpose |
|---|---|---|
| `fast_gpu_like` | 350, 700, 1050 ms; done 1100 | all-LLM path |
| `borderline_gpu_like` | 850, 1500, 2200 ms; done 2300 | per-slot hybrid fill |
| `slow_cpu_like` | 13560, 15000, 17000 ms; stream open | first-deadline fallback |
| `invalid_first_then_valid` | invalid echo/filler at 200 ms, then valid 700/1000/1300 | candidate filtering |
| `stream_ended_empty` | no events; done 120 ms | early stream-end fallback |
| `interrupt_at_600` | events 300/700/1100 ms; interrupt at 600 ms | cancel + interrupt latency |

These traces are **synthetic controller inputs**. They are not LLM outputs and
cannot support G18 achievement.

## 3. Results (CPU-only, not research evidence)

### 3.1 Local grounded composer v2 (360 real CPU rows)

- Matrix: 12 scenarios x 2 modes x 3 formats x 5 repeats after 24 warmups.
- Strict success: **360/360 (1.0)**; failures/timeouts/truncations: **0**.
- First meaningful / full generation:
  - P50 **0.1372 ms**, P95 **0.2047 ms**, P99 **0.3519 ms**
  - prefill/decode = 0 ms, `tokens_out=0` (zero-decode local path).
- Display pacing: gap-within-150-600 rate **1.0**, mean gap **422.67 ms**;
  full display start P50 **849.7 ms**, P95 **1056.2 ms**.
- Heuristics: user reply **1.0**, screen grounded **1.0**, repetition flag
  **0.0**, mean chars **11.9**; single-mode violations **0**.

### 3.2 Frozen 32-row screen heuristic check

`G.evaluate_screen(..., research_evidence=False)` verdict: **PASS** (all 10
gates pass; every row heuristic-clean).

- first meaningful P50 **0.1186 ms**; full generation P95 **0.2193 ms**
- failure rate **0.0**; strict success **1.0**; thinking leak **0.0**
- display gap within 150-600 **1.0**
- screen grounded **1.0**; user reply **1.0**; repetition **0.0**; mean chars
  **11.42**

Honest boundary: this PASS is a **heuristic gate check only** on a hand-authored
non-LLM composer. It does not certify naturalness/interest/screen fit, is not
an OSS model/GPU result, and `G.final_achieved(..., research_evidence=False)`
still returns `achieved_claim=false` with
`not_real_owned_gpu_research_evidence`, `e2_not_pass_on_winning_config`,
`e2_interrupt_evidence_not_demonstrated`, and `human_blind_review_not_pass`.
The 32-item blind packet is written; human review is `NOT_RUN`.

### 3.3 Controller trace replay (432 synthetic rows)

All 432 rows: **0 failures, 0 hard-deadline violations, 0 design-deadline
violations**, display gaps all within 150-600 ms.

| Profile | n | Used mode | First P95 ms | Full P95 ms | Gap rate | Notes |
|---|---:|---|---:|---:|---:|---|
| `fast_gpu_like` | 72 | LLM-only 72 | 350.16 | 1050.16 | 1.0 | all 3 LLM events |
| `borderline_gpu_like` | 72 | hybrid 72 | 850.16 | 2050.16 | 1.0 | 1 LLM + 2 local; duplicate candidate skipped; mean gap 600 ms |
| `slow_cpu_like` | 72 | local-only 72 | 950.17 | 950.17 | 1.0 | first-deadline fallback; 3 pending discarded |
| `invalid_first_then_valid` | 72 | LLM-only 72 | 700.16 | 1300.16 | 1.0 | 1 invalid echo/filler ignored per row |
| `stream_ended_empty` | 72 | local-only 72 | 120.17 | 120.17 | 1.0 | immediate fallback on stream end |
| `interrupt_at_600` | 72 | hybrid 72 | 300.17 | 600.17 | 1.0 | 1 LLM + 2 local; 2 pending discarded; interrupt P95 **0.085 ms**, max **0.092 ms** |

### 3.4 Operating envelope (analytical, controller only)

From the TTFT x inter-event interval grid (4 scenarios, 35 cells), the LLM
stream is used for all three utterances only when first-token arrival is
<= 950 ms and every subsequent complete utterance is available within each
600 ms display window (in this three-utterance grid, TTFT <= 950 ms and
interval <= 600 ms). TTFT > 950 ms falls back to local at 950 ms; interval
> 600 ms produces hybrid filling rather than waiting and violating gaps.

This gives a concrete GPU acceptance target for the future owned-GPU screen:
the model must deliver a first complete utterance within 950 ms and maintain
at most 600 ms between complete utterance arrivals to stay on the pure-LLM
path; otherwise the hybrid degrades gracefully instead of failing the 2-3 s
target.

## 4. Tests run (CPU only, no model/GPU/API)

- `test_g18_deadline_hybrid.py`: **15/15 PASS** (local composer across all
  scenarios/formats, frozen screen heuristic PASS + non-achievement boundary,
  fast/borderline/slow/empty/echo/interrupt traces, duplicate/speaker
  rejection, 180 randomized controller traces, operating envelope, prereg
  hash/results boundary).
- All `test_g18_*.py`: **97/97 PASS**.
- Full `stage_a4/scripts` suite (`test_*.py`): **157/157 PASS**.
- No GPU, Colab call, model load, or paid API occurred.

## 5. Unresolved / next step

- No real owned-GPU OSS latency/quality data exists yet; frozen v2 primary
  `A4-LAT-GPU-SCREEN-001` (or the separate FP16 micro-screen only if primary
  remains blocked/fails) is still the next real experiment when a GPU-enabled
  cycle and fresh owned slot exist.
- Synthetic trace results are not model evidence; real streaming arrival
  distributions on G4/A100/L4/T4 remain unknown.
- Local composer v2 quality is heuristic-only and awaits independent blind
  human review.
- Candidate canonical ledger files (`CURRENT_EXPERIMENT.md`,
  `GOAL_REGISTRY.json`, `EXPERIMENT_LEDGER.json`, GPU/token ledgers) were not
  modified by this cycle.

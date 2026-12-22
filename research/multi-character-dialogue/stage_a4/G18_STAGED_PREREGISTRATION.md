# G18 Staged Fast+Quality Pre-Registration & CPU-Only Implementation (2026-12-22)

Status: **PRE-REGISTERED, NOT YET GPU-RUN**. This cycle is CPU-only (GPU disabled; no Colab calls).
No paid API was used. No G18 ACHIEVED claim is made.

## Files

- Frozen preregistration (machine-readable, source of all thresholds/plans):
  `stage_a4/results/g18_staged_preregistration.json`
  (`sha256: 3f0556773a81c0d8b55000e932c559bcb969be48bd800f56cd17f9cf866e2a66`)
- Pure planner / gate / early-stop / review logic: `stage_a4/scripts/g18_staged.py`
- Stage runner: `stage_a4/scripts/run_a4_g18_staged.py`
- Unit tests (CPU, no model/API): `stage_a4/scripts/test_g18_staged.py`
- Worker plan updated to launch **only the staged screen first** (`a4_gpu_worker.build_plan`,
  schema `engawa-a4-latency-plan-v2`); the previous broad 150-request sweep is no longer
  auto-launched before the screen verdict is reviewed.

## Rationale (why this differs from the previous broad sweep)

- G18 is the TOP-priority end-to-end latency gate: first meaningful utterance P50 <= 1s,
  request-start -> all-utterance full generation P95 <= 3s (stretch <= 2s), normal display gap
  0.15-0.60s, user interrupt processing <= 100ms, **quality alongside speed**.
- A4-E1 T4 Qwen3-8B 4bit achieved only ~13.8 tok/s with mixed quality (judge C 3.50 vs
  D_A3/D_A4 3.25). No real GPU latency/E2 measurement exists yet.
- Prior controller-only CPU work (A4-G3) failed unreplied rate / gap P95 / starvation gates.
- Therefore we first test the cheapest falsifiable hypothesis on an owned GPU, with hard wall
  caps and early stopping, before any 150-request sweep, E2 run, or static dialogue generation.

## Staged design (all frozen in the JSON)

### Stage 1 — A4-LAT-GPU-SCREEN-001 (primary: `Qwen/Qwen3-1.7B`, 4bit NF4, non-thinking, streaming)

- **2-request smoke** (excluded from gates; abort stage if load/error/timeout):
  `lat_001` custom/duo + `lat_002` ndjson/single, seed 20261222, cap 48.
  Smoke request keys are prefixed `smoke|` so they never collide with gate keys.
- **32 gate requests**: cap **48**; formats **ndjson, custom**; modes **single, duo**;
  scenarios **lat_001, lat_002, lat_009, lat_010**; seeds **20261222, 20261223**;
  order seed -> format -> mode -> scenario (first 16 rows cover all 4 format/mode cells).
- Each request: temp 0.75, top_p 0.9, timeout 8s, 2-4 short utterances (target 3),
  emotion/gesture/display/priority/ttl/cancel inferred locally (`local_rules_v1_no_llm`).
- **Hard caps**: wall <= 420s including load+smoke+gate requests; stage CU <= 1.0 CU
  (verified by worker via owned-session balance delta); owned GPU only, never stop unowned sessions.
- **Early stop** (checked at n=16, 24, 32): stop if full_generation P95 > 3000ms or
  failure rate > 25%. Partial results are kept and classified `FAIL_EARLY_STOP`.
- **Gates (PASS requires complete n=32 and all pass)**:
  - speed: first_meaningful P50 <= 1000ms; full_generation P95 <= 3000ms (stretch 2000ms)
  - pacing: display gap within 150-600ms rate >= 90%
  - reliability: failure rate <= 10%; strict success >= 90%; thinking-tag leak rate == 0%
  - quality heuristics: repetition flag <= 10%; screen-grounded >= 80%;
    user-question reply heuristic >= 80%; mean utterance chars <= 25
  - timeouts, truncation, forced/invalid JSON, filler-only, <2 meaningful utterances,
    incomplete last utterance, and ` thinking` leaks all count as failures.
- **NEAR_MISS** (complete n=32, all non-speed gates pass, full P95 <= 3300ms,
  first P50 <= 1100ms) permits Expand but cannot alone support ACHIEVED.
- **Fallback trigger**: primary FAIL due to full P95 > 3s, failure rate > 10%, or load/OOM.
  Fallback models in order: `Qwen/Qwen2.5-1.5B-Instruct` (Apache-2.0), then cached
  `Qwen/Qwen2.5-0.5B-Instruct`; same screen design, wall <= 360s each, stage CU <= 1.0 each;
  stop at first PASS/NEAR_MISS.

### Stage 2 — A4-LAT-GPU-EXPAND-001 (only if Stage 1 PASS/NEAR_MISS)

- Winning model; caps **24/48/64/96/128** x formats **json_min/ndjson/custom** x modes
  **single/duo** x 5 scenarios (`lat_001,002,003,009,010`) x 1 seed = **150 requests**,
  prefix/KV cache warmed once per format before measurement.
- Rows per config = 5; per cap block = 30. After each cap block, if that cap's full P95 > 3000ms,
  **skip all higher caps** (expected early stop). Wall <= 900s, stage CU <= 2.5.
- Best config selection: complete 5/5 config passing all gates; rank by
  (full P95 asc, first P50 asc, cap asc, format preference ndjson/custom/json_min, mode preference
  single/duo). Passing the sweep requires at least one passing config.

### Stage 3 — A4-E2-FAST-AG-001 (only on winning fast+quality config)

- Winner model/format, cap **64**, event **600ms**, methods **A-G**, 4 scenarios
  (`lat_001,002,003,009`) x single/duo = **56 rows** (8 per method).
- Gates for eligible methods: method success >= 90%; event methods (E/F/G) must have
  interrupt processing **P95 <= 100ms** (max <= 250ms tail guard), user response from interrupt
  P50 <= 1500ms; full generation P95 <= 3000ms; heuristic quality gates as Stage 1.
- Winner selection: eligible methods only (must have interrupt samples); rank by
  (success desc, interrupt P95 asc, user-response P50 asc, full P95 asc, calls asc, tokens asc,
  method preference G,F,E,D,C,B,A).
- E2 is **provisional** unless human review has passed; provisional E2 never counts as ACHIEVED.
- Wall <= 720s, stage CU <= 2.0.

### Human / independent blind review (required for ACHIEVED)

- Sample: all completed screen gate rows (up to 32) + completed expand winning-config rows
  (up to 10) + completed E2 winning-method rows (up to 8). Blind packet hides model, format,
  mode, cap, seed, request key, timing and heuristic scores; deterministic shuffle salt
  `g18-review-20261222`; mapping kept in `blind_key.json` (not given to reviewer).
- Reviewer must be independent, no conflict of interest, id not in
  `a4_latency_author/implementer/agent`.
- Gates: naturalness mean >= 3.5/5; interest mean >= 3.0/5; screen fit mean >= 3.5/5;
  major-issue rate <= 10%; user-answer-correct rate >= 90%; coverage >= 90%;
  zero invalid ratings; at least one valid independent reviewer.
- Double-review >= 20% is recommended; within-1 agreement is reported.

### ACHIEVED rule

`achievedClaim=true` ONLY if all of:
1. real owned-GPU OSS run (`research_evidence=true`; CPU/mock/load-failed runs are false),
2. screen PASS or expand PASS with a passing `best_config`,
3. E2 PASS on winning config (not provisional), and
4. human blind review PASS.
Otherwise `false` with explicit reasons. Budget: total G18 staged <= 8 CU, reserve >= 30 CU,
paid API $0, no CU purchase.

## Commands (for a future owned-GPU cycle; do NOT run on CPU as research evidence)

```bash
# Plan only (no torch/model/GPU):
python stage_a4/scripts/run_a4_g18_staged.py --stage plan

# Stage 1: smoke (2) + 32 screen requests; auto fallback only on primary failure
python stage_a4/scripts/run_a4_g18_staged.py --stage screen --load-4bit \
  --out-dir stage_a4/data/a4_lat_gpu_screen_001/<run_id>

# Score independent human review of the blind packet
python stage_a4/scripts/run_a4_g18_staged.py --stage review-score \
  --review-packet <attempt_dir>/blind_review.json --ratings <ratings.json> --out <review_verdict.json>

# Stage 2 (only if screen PASS/NEAR_MISS + human quality review appropriate):
python stage_a4/scripts/run_a4_g18_staged.py --stage expand --load-4bit \
  --model <winning_model> --out-dir stage_a4/data/a4_lat_gpu_expand_001/<run_id>

# Stage 3 (only on winning fast+quality config; --provisional if human review pending):
python stage_a4/scripts/run_a4_g18_staged.py --stage e2 --load-4bit \
  --model <winning_model> --format <winning_format> \
  --out-dir stage_a4/data/a4_e2_fast_ag_001/<run_id>

# Final claim decision from artifacts:
python stage_a4/scripts/run_a4_g18_staged.py --stage final \
  --screen-summary <attempt_dir>/summary.json --expand-summary <...>/summary.json \
  --e2-summary <...>/summary.json --review-verdict <...>/review_verdict.json --out <final_status.json>
```

## Runner artifacts

- Each screen attempt directory: `results.jsonl` (raw outputs + split timings + failures),
  `summary.json` (evaluation + meta), `blind_review.json`, `blind_key.json`, `progress.log`.
- Top-level screen run: `screen_verdict.json` with attempts, selected model/dir, next action.
- Every meta records `research_evidence` / `evidence_kind`, prereg SHA-256, non-thinking mode,
  precision/quantization, GPU, wall times, early-stop/stopped-by-budget flags.
- CPU runs (`--allow-cpu`) are always `research_evidence=false` and cannot achieve G18.

## Verification done this CPU-only cycle

- `test_a4_latency.py`: 16 tests PASS (existing suite unchanged).
- `test_g18_staged.py`: 20 tests PASS — plan counts (34 smoke+gate, 150 expand, 56 E2),
  gate/near-miss/fail, filler/thinking-leak failure, early stop + fallback trigger,
  incomplete/CPU cannot achieve, expand cap early stop and winner selection, E2 interrupt
  gate/winner/provisional/incomplete, blind packet hides config, review scoring/forbidden
  reviewer/missing ratings, final achieved rule, CLI plan, worker plan is staged screen only,
  runner smoke/gate/budget/early-stop/smoke-abort/evidence-flag behavior with a fake engine.
- Local CPU pipeline validation with cached `Qwen2.5-0.5B-Instruct` (float32 CPU, `--allow-cpu`,
  `--max-requests 4`, 8s pre-registered timeout):
  saved under `stage_a4/data/g18_cpu_pipeline_validation_20261222/`.
  Both smoke requests timed out on CPU (`timeout>8.0s`, 0 tokens each; load 11.69s, wall 47.70s),
  smoke-abort path triggered, no gate requests ran, `verdict=SMOKE_FAILED`,
  `research_evidence=false`. This validates the real tokenizer/engine/artifact/failure path only;
  it is **not** latency or quality evidence for G18.

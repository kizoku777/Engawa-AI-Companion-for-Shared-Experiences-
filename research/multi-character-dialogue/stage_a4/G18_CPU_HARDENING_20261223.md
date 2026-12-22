# G18 CPU-Only Promotion + Staged-Runner Hardening (2026-12-23)

Status: **CPU-only cycle; GPU disabled; no Colab calls; no model inference run.**
`achievedClaim=false`, `gpuUsed=false`, `gpuSession=none`, paid API `$0`.
G18 remains **IMPLEMENTED, not ACHIEVED**: there are still zero owned-GPU OSS latency
measurements for the staged G18 screen.

## 1. Promotion (A4-LAT-PROMOTE-001)

- Fast-forwarded work branch `t3/g18-conversation-speed-2` to the verified
  `t3/g18-conversation-speed-1` head `f85709d` (which already contains the
  `research/multi-character-dialogue` base `027060a`).
- Frozen preregistration JSON unchanged:
  `stage_a4/results/g18_staged_preregistration.json`
  SHA-256 `3f0556773a81c0d8b55000e932c559bcb969be48bd800f56cd17f9cf866e2a66`.
- Plan check (`run_a4_g18_staged.py --stage plan`): screen 34 (2 smoke + 32 gate),
  expand 150, E2 56; no model/torch import performed.
- Canonical ledgers (`GOAL_REGISTRY.json`, `EXPERIMENT_LEDGER.json`,
  `GPU_RESOURCE_LEDGER.json`, `TOKEN_USAGE_LEDGER.json`) were not modified.
- Worker staging writes the screen output under `stage_a4/data/a4_latency_<run_id>/g18_screen`
  on the local side and `/content/a4_latency/<run_id>/g18_screen` remotely; runner unit tests use
  temporary directories only.

## 2. Concrete staged-runner defects fixed before the next GPU slot

These were found by auditing the code path that the GPU screen/expand/E2 would actually execute.
They are CPU-side code/test fixes only and do not change any preregistered threshold.

1. **E2 method-id mismatch (would have made every real E2 INCOMPLETE).**
   `run_a4_e2_bench` rows are labelled `A_serial`, `B_batch`, ..., `G_variable_prefetch`,
   while the staged plan/evaluator expects `A`..`G`. Real GPU E2 rows would have been grouped
   under unknown labels, yielding `INCOMPLETE`, no winner, and an empty blind-review packet.
   Fixed by normalizing `e2_method` to the plan id in `run_a4_g18_staged.run_e2`
   (preserving the original label as `e2_method_label`) and by alias normalization in
   `g18_staged.summarize_e2_methods`.
2. **Resume bypassed early stop.**
   `--resume` re-entered the request loops without re-checking the already-recorded rows:
   a screen that early-stopped at n=16 could add 8 more requests before stopping again, and an
   expand that early-stopped at cap 24 could continue to higher caps. Fixed by pre-checking
   existing rows (`should_early_stop(..., force_check=True)` for screen;
   `should_stop_higher_caps` for expand) and skipping further requests when already stopped.
3. **Smoke soft-failure did not abort gates.**
   Smoke abort only checked `error`/`timeout`; a smoke row with `failure=true` but no error
   (e.g. zero/empty/unparseable output) proceeded to spend 32 gate requests. Now smoke aborts
   on `error`, `failure`, `timeout`, or `strict_success is False`, matching the prereg rule
   that smoke failures abort the stage and trigger fallback evaluation.
4. **Uncaught exceptions were missing from latency distributions.**
   Exception fallback rows lacked `full_generation_ms`, so request crashes were counted as
   failures but excluded from full-generation P95. They now record the elapsed wall time from
   request start (and `tokens_out=0`, `strict_parse_valid=false`) in screen/expand/E2 paths.

## 3. Tests (CPU only, no model/API/GPU)

- `test_g18_staged.py`: **26/26 PASS** (was 20; added runner E2 normalization/PASS test with
  fake engine, method-alias summary test, screen/expand resume early-stop tests, smoke
  soft-failure abort test, unhandled-exception latency test).
- Full stage-A4 + stage-A3 + MCD suite: **97/97 PASS**:
  - `test_a4_latency.py` 19, `test_a4_prefetch.py` 6, `test_a4_rt.py` 18,
    `test_g18_staged.py` 26, `test_g18_e0_preflight.py` 8 (stage A4 = 77)
  - `stage_a3/scripts/test_a3_engine.py` 6
  - `tests/test_mcd.py` 14

## 4. Honest boundary and next step

No GPU, Colab, model load, or paid API call was made. The only remaining blocker for G18
achievement is a verified-free **owned** Colab GPU slot (never touching the unowned
`engawa-psd-emotion-gpu` session); then execute frozen `A4-LAT-GPU-SCREEN-001`
(`run_a4_g18_staged.py --stage screen --load-4bit`), and only on PASS/NEAR_MISS proceed to
expand, E2, and independent human blind review.

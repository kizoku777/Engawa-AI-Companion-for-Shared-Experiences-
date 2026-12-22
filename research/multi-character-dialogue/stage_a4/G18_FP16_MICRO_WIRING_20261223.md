# G18 FP16 Micro-Screen End-to-End Wiring Audit (2026-12-23)

- **Goal:** G18 (whole conversation generation 2-3s target)
- **Experiment ID:** `A4-G18-FP16-MICRO-WIRING-AUDIT-001`
- **Status:** CPU-only implementation/audit cycle; GPU disabled; no Colab call; no model load/inference; no paid API.
- **Claim boundary:** `achievedClaim=false`, `research_evidence=false`, `gpuUsed=false`, `gpuSession=none`, paid API `$0`.
- **Result artifact:** `stage_a4/results/g18_fp16_micro_wiring_audit.json`

## 1. Why this is a different approach

Prior G18 cycles already validated parser/scheduler contracts, launch-gate
preconditions, a CPU local composer, a deadline-bounded hybrid trace replay, and
a CPU contract stress audit. Those cannot satisfy G18; the blocking gap is a
real owned-GPU OSS measurement. Triage identifies the already-frozen FP16
batch-1 micro-screen `A4-LAT-GPU-SCREEN-FP16-MICRO-001` (LF SHA-256
`8b13a75a35c65f7d2ec1e49af6a7ab1ed8325f2074759240e7dc545c9b034b8a`) as the
concrete alternative when the NF4 primary remains blocked or fails.

This cycle does not add another synthetic contract run. Instead it closes the
execution-path gap that would have prevented the pre-registered alternative
from ever running or would have wasted a prepared owned GPU slot:

1. `a4_gpu_worker.py` only built, uploaded, gated, and downloaded the primary
   v2 screen. The FP16 micro runner existed on disk but was not wired into the
   worker, launch gate, upload list, or artifact download paths.
2. `a4_remote_driver.py` always imported/installed `bitsandbytes` during setup.
   A bitsandbytes/NF4 failure is one of the explicit triggers for switching to
   the non-quantized FP16 micro alternative, so that setup path could have
   blocked the alternative at setup time before its runner ever started.
3. The offline launch gate only knew the frozen v2 pin and 34/150/56 plan
   counts, not the separate FP16 micro pin and 2 smoke + 24 gate counts.

No GPU was started, no Colab command was invoked, and no canonical ledger
(`GOAL_REGISTRY.json`, `CURRENT_EXPERIMENT.md`, `EXPERIMENT_LEDGER.json`, GPU or
token ledgers) was modified.

## 2. Changes

- `stage_a4/scripts/g18_launch_gate.py`
  - `evaluate_launch_gate(..., screen_variant="fp16_micro")` validates:
    FP16 micro prereg SHA-256 `8b13a75a...`, prereg design invariants
    (`2 smoke + 24 gate`, caps 24/48, ndjson/custom, single/duo, 3 scenarios,
    seeds, hard caps <=420s/<=1.0 CU, unchanged strict gates), and that the
    frozen v2 prereg file still hashes to `7a68784b...`.
  - Preserves primary v2 output and status semantics; CLI adds
    `--screen-variant primary|fp16_micro`.
- `stage_a4/scripts/a4_gpu_worker.py`
  - `select_screen_variant`: primary runs first. After a failed primary screen
    verdict (or a downloaded primary `DONE.json` without a screen verdict, e.g.
    setup failure) the next fresh owned slot selects `fp16_micro`; if an FP16
    micro verdict already exists it stops auto-chaining and requires manual
    review. Explicit `GPU_ACQUISITION.json["screen_variant"]` or
    `G18_SCREEN_VARIANT` override is supported for an operator-approved trigger.
  - `build_plan(..., screen_variant="fp16_micro")`: one command running
    `run_a4_g18_fp16_micro.py --stage screen --prereg .../g18_fp16_micro_preregistration.json
    --expected-prereg-sha256 8b13a75a... --out-dir {OUT_DIR}` (no `--load-4bit`,
    no extra candidate/Expand/E2 commands).
  - Launch gate and pin re-verification are variant-aware (pin checked before
    upload and again immediately before launch); uploads include
    `g18_fp16_micro.py`, `run_a4_g18_fp16_micro.py`, and the FP16 micro prereg;
    downloads/probe/summary paths include `g18_screen_fp16_micro` and its two
    attempt directories (`Qwen25_15B_Instruct`, `Qwen25_05B_Instruct`).
  - Primary plan remains `g18_screen` (`run_a4_g18_staged.py`, v2 SHA, 34 rows,
    `--load-4bit`).
- `stage_a4/scripts/a4_remote_driver.py`
  - Setup requires/imports/installs `bitsandbytes` only when a planned command
    passes `--load-4bit`. FP16 micro setup skips bitsandbytes entirely and logs
    `bitsandbytes: not_required_skipped`.
- `stage_a4/scripts/test_g18_fp16_wiring.py`
  - 17 CPU-only tests with temporary/mocked fixtures (no Colab/GPU/model).

## 3. Verification (CPU only)

- Frozen pins re-verified:
  - v2 primary: `7a68784b8c0b4cba2bd58c3c61333307a303839f6b59c3cb6f8d818dfabc0e4c`
  - FP16 micro: `8b13a75a35c65f7d2ec1e49af6a7ab1ed8325f2074759240e7dc545c9b034b8a`
- Plan counts: primary screen 2 smoke + 32 gate (expand 150, E2 56 unchanged);
  FP16 micro 2 smoke + 24 gate = 26.
- Launch gate (current workspace, no fresh owned slot):
  - primary: `BLOCKED_NO_OWNED_GPU_SLOT`, `launch_allowed=false`
  - FP16 micro: `BLOCKED_NO_OWNED_GPU_SLOT`, `launch_allowed=false`,
    `pin_ok=true`, `plan_counts_ok=true`, `frozen_v2_unchanged=true`
  - Budget recompute: owned 14.19 / 80 CU, room 65.81 CU, 30 CU reserve intact.
- Offline worker checks: default selection remains `primary` (no prior screen
  verdict); failed primary verdict / failed primary DONE without verdict selects
  `fp16_micro`; FP16 plan has no `--load-4bit`; fresh-slot and tampered-prereg
  fail-closed paths tested with mocked Colab only.
- Remote setup code executed under `python -S` with stub `torch`,
  `transformers`, `accelerate`, `packaging` and **no bitsandbytes module**:
  FP16 plan setup exited 0 and logged `require_bitsandbytes=false`,
  `bitsandbytes=not_required_skipped`.
- Tests:
  - `test_g18_fp16_wiring.py`: **17/17 PASS**
  - all `test_g18_*.py`: **119/119 PASS**
  - full `stage_a4/scripts/test_*.py`: **179/179 PASS**

## 4. Evidence boundary and next step

This is CPU-only wiring/audit evidence with **zero real GPU latency or quality
measurements** and no human/independent review. It cannot support
`achievedClaim=true`; G18 remains **RESEARCHING / NOT ACHIEVED**.

Next GPU-enabled cycle with a fresh owned AVAILABLE slot: run the frozen primary
`A4-LAT-GPU-SCREEN-001` first (verify v2 SHA `7a68784b...`, wall<=420s, stage
CU<=1.0). Only if it is blocked/fails (load/OOM, NF4/bitsandbytes, speed,
pacing, failure gates), the wired alternative `A4-LAT-GPU-SCREEN-FP16-MICRO-001`
can run on the next fresh owned slot (verify LF SHA `8b13a75a...`, Qwen2.5-1.5B
FP16 batch 1, 2 smoke + 24 gate, cap 24/48, wall<=420s, cumulative stage
CU<=1.0; 0.5B fallback only on its preregistered trigger). Expand/E2 and blind
review remain gated on screen PASS/NEAR_MISS.

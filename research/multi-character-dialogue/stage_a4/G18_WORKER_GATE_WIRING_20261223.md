# G18 Worker Launch-Gate Wiring (2026-12-23)

Status: **CPU-only cycle; GPU disabled; NO Colab call, NO GPU run, NO paid API, 0 CU spent.**
`achievedClaim=false`, `gpuUsed=false`, `gpuSession=none`, `research_evidence=false`.
G18 remains **RESEARCHING / NOT ACHIEVED**: there are still zero real owned-GPU
request-start-to-all-utterance latency, quality, display-gap, or interrupt samples.

## 1. What changed

1. **Synced the latest G18 GPU-screen branch.** Merged
   `t3/g18-gpu-latency-screen-2` (commit `6bcff09ab1896b1ec6a968188bd121af663e6212`,
   pre-GPU audit 005) into this work branch so the hardened launch gate, frozen v2
   preregistration, runner, and tests are present with the rest of the research branch.
2. **Wired the hardened gate into `a4_gpu_worker.start_job`.** Upload/launch now
   requires `g18_launch_gate.evaluate_launch_gate` to return
   `status=READY_FOR_OWNED_GPU_LAUNCH` with `launch_allowed=true`, all required checks
   true, a fresh owned `engawa-` AVAILABLE slot, and the frozen v2 SHA-256
   `7a68784b8c0b4cba2bd58c3c61333307a303839f6b59c3cb6f8d818dfabc0e4c` independently
   re-verified. `start_job`:
   - fails closed before any Colab upload/exec with state `BLOCKED_LAUNCH_GATE`
     (or `FAILED_PREREG_HASH_MISMATCH` for a pin mismatch) and persists the gate
     status/checks into the status and acquisition artifacts;
   - stops the owned session on blocked launches, as the existing pin/budget paths did;
   - re-verifies the frozen v2 pin immediately before remote launch (after uploads),
     failing closed as `FAILED_PREREG_HASH_MISMATCH` if it changed;
   - keeps the plan limited to frozen `g18_screen` (`run_a4_g18_staged.py --stage screen
     --expected-prereg-sha256 <v2 pin> --load-4bit`).
3. **Reconciled the misleading goal label.** `GOAL_REGISTRY.json` G18 is now
   `status=RESEARCHING` with `achieved=false` and a refreshed `current_measurement`
   recording the verified tests/plan and the remaining external blocker. It had been
   left as `IMPLEMENTED` because the workflow marked passed CPU audits as IMPLEMENTED
   even when `achieved=false`.
4. **Added 6 worker-gate regression tests** in `test_g18_launch_gate.py`:
   current-workspace gate is blocked; blocked gate performs no upload/exec/usage;
   stale acquisition gate is blocked; tampered prereg fails before Colab; pin becoming
   invalid after uploads blocks the remote launch; a ready gate uploads the v2 prereg
   and launches only `g18_screen`.

## 2. Verification (CPU-only; no model/GPU/API)

- `python -m unittest test_g18_launch_gate.py`: **15 tests OK**.
- `python -m unittest test_g18_launch_gate.py test_g18_staged.py`: **51 tests OK**.
- `python -m unittest discover -p "test_*.py"` in `stage_a4/scripts`: **129 tests OK**
  (prior cycle: 123; +6 worker-gate tests).
- `python run_a4_g18_staged.py --stage plan`: prereg SHA-256 verified
  `true`; screen primary **34** (2 smoke + 32 gate), expand **150**, e2 **56**.
- Offline gate on the current workspace: `BLOCKED_NO_OWNED_GPU_SLOT`
  (`launch_allowed=false`, `waiting_session_slot`, `gpu_used=false`,
  `research_evidence=false`), `pin_ok=true`, `plan_counts_ok=true`,
  `spend_recompute_ok=true`, `budget_cap_ok=true`, `budget_reserve_ok=true`.
- No Colab command, scout allocation, model load, or paid API call was made.

## 3. Honest boundary and next action

The only remaining blocker is external: `GPU_ACQUISITION.json` is
`WAITING_SESSION_SLOT` (no owned fresh AVAILABLE slot; unowned sessions must not be
stopped) and this cycle has GPU disabled. When GPU work is enabled and a fresh owned
slot makes the gate return `READY_FOR_OWNED_GPU_LAUNCH`, `a4_gpu_worker.py` may launch
only frozen `A4-LAT-GPU-SCREEN-001` (2 smoke + 32 gate, wall <= 420 s, stage <= 1.0 CU,
v2 hash verified at launch). Expand/E2 A-G and blind human review follow only on
PASS/NEAR_MISS. If the frozen 4-bit/T4 primary remains unrunnable or fails speed, a new
pre-registration (never editing frozen v2) for a tiny non-quantized FP16 batch-1
micro-screen is the next tool; do not treat CPU runs as G18 research evidence.

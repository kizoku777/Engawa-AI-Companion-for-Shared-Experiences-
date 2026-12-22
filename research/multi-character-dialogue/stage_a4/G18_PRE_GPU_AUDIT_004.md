# G18 Pre-GPU Audit 004: Interrupt-Evidence Claim Guard + Offline Launch Gate (2026-12-23)

Status: **BLOCKED_NO_OWNED_GPU_SLOT; CPU-only; NO GPU run, NO Colab call, NO paid API, 0 CU spent.**
`achievedClaim=false`, `gpuUsed=false`, `gpuSession=none`, `research_evidence=false`.
G18 remains NOT ACHIEVED: there are still **zero** real owned-GPU request-start-to-all-utterance
latency samples, quality samples, display-gap samples, or interrupt-latency samples for the
frozen staged screen.

## 1. Why this cycle is blocked

- Cycle rule: GPU disabled; current Colab session NONE; do not start GPU or call Colab.
- `stage_a4/GPU_ACQUISITION.json` status `WAITING_SESSION_SLOT`, `session=null`, `gpu=null`;
  an unowned session (`engawa-psd-emotion-gpu`) occupied the account slot and was not touched.
- `GPU_RESOURCE_LEDGER.json`: owned cumulative `14.19/80 CU` used, `65.81 CU` room, 30 CU reserve
  intact, paid API `$0`. No G18 GPU spend occurred.
- Offline launch gate reproducer (no network/Colab):
  `python stage_a4/scripts/g18_launch_gate.py --out stage_a4/results/g18_launch_gate_readiness.json`
  records `status=BLOCKED_NO_OWNED_GPU_SLOT`, `launch_allowed=false`, `gpu_used=false`,
  `research_evidence=false`, pin OK, and plan counts screen 34 (2 smoke + 32 gate), expand 150, e2 56.

## 2. Genuine correctness gap fixed: non-event E2 PASS could satisfy final claim without interrupt evidence

The frozen v2 E2 verdict rule permits a non-event method (A-D) to win E2 when every event method
(E/F/G) fails its interrupt gate, and the evaluator correctly reports that E2 as PASS with the
non-event winner. However, `final_achieved()` only checked `e2.verdict == "PASS"`. As a result, a
future run where E/F/G missed the `<=100 ms` interrupt target but D passed could have produced
`achievedClaim=true` (given a passing screen/expand, human review, and GPU evidence) with **no
explicit interrupt evidence at all**. That contradicts G18's achievement criteria and the top
directive: "a non-event winner does not by itself satisfy G18 interrupt evidence."

Fix (achievement-claim guard only; frozen thresholds, E2 PASS/FAIL semantics and prereg hash are
unchanged):

- `evaluate_e2()` now emits `event_methods` (`["E","F","G"]`).
- New `e2_has_event_interrupt_evidence(e2_eval)` requires at least one eligible event method with
  actual interrupt samples > 0, `interrupt_processing_p95_ms <= 100`, `interrupt_processing_max_ms
  <= 250`, and `method_success_rate >= 0.9`, all verified from the recorded method stats. Missing
  or malformed summaries fail closed.
- `final_achieved()` now reports `interrupt_evidence_ok` and adds reason
  `e2_interrupt_evidence_not_demonstrated` when the guard fails.
- Regression tests cover: D winning a PASS E2 when E/F/G have 180 ms interrupt latency -> final
  achieved false; event methods with no interrupt samples -> false; minimal `{"verdict":"PASS"}`
  summary -> false; eligible event evidence (60 ms) -> true.

## 3. Launch-gate and pin hardening (CPU-only non-blocking code)

- Added `stage_a4/scripts/g18_launch_gate.py` and `test_g18_launch_gate.py`: offline check of the
  frozen v2 SHA-256, plan counts, 80 CU budget guard, and owned-session presence in
  `GPU_ACQUISITION.json`. It never calls Colab, never stops unowned sessions, and never produces
  research evidence.
- Added generated artifact `stage_a4/results/g18_launch_gate_readiness.json` with
  `BLOCKED_NO_OWNED_GPU_SLOT`.
- Worker `build_plan()` now passes `--expected-prereg-sha256 <frozen v2 sha>` explicitly to the
  Stage-1 screen runner (in addition to the worker's local pin check and the runner's filename
  default). Test asserts the pin argument is present in the uploaded plan.

## 4. Frozen preregistration preserved

`stage_a4/results/g18_staged_preregistration_v2.json` was not edited. SHA-256 remains
`7a68784b8c0b4cba2bd58c3c61333307a303839f6b59c3cb6f8d818dfabc0e4c`.
`python stage_a4/scripts/run_a4_g18_staged.py --stage plan` reports
`preregistration_sha256_verified=true`, screen 34 (2 smoke + 32 gate), expand 150, e2 56.

## 5. Verification (CPU-only; no model/GPU/API)

- `python -m unittest test_g18_launch_gate.py test_g18_staged.py`: **41 tests OK**
  (`test_g18_staged.py` now 36 tests).
- `python -m unittest discover -p "test_*.py"` in `stage_a4/scripts`: **119 tests OK**.
- `python g18_launch_gate.py --out stage_a4/results/g18_launch_gate_readiness.json`:
  `BLOCKED_NO_OWNED_GPU_SLOT`, pin OK, plan counts 34/150/56.
- Canonical ledgers (`GOAL_REGISTRY.json`, `EXPERIMENT_LEDGER.json`, `GPU_RESOURCE_LEDGER.json`,
  `TOKEN_USAGE_LEDGER.json`) were not modified.

## 6. Honest boundary and next action

No real OSS GPU screen, Expand, E2, or human review was run. The launch gate artifact is a
CPU-only precondition check, not latency/quality evidence. When an owned Colab GPU slot exists and
GPU work is enabled, run **only** frozen `A4-LAT-GPU-SCREEN-001` via `a4_gpu_worker.py`
(Qwen/Qwen3-1.7B NF4 non-thinking streaming, 2 smoke + 32 gate, v2 hash verified at launch,
wall <= 420 s, stage CU <= 1.0). Proceed to Expand/E2 only on PASS or NEAR_MISS, and do not set
`achievedClaim=true` without real GPU evidence, an eligible event method demonstrating interrupt
processing <= 100 ms, display-gap evidence, and independent blind human review PASS.

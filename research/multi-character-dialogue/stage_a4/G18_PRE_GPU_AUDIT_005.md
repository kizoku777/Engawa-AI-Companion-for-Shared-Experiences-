# G18 Pre-GPU Audit 005: Hardened Offline Launch Gate (2026-12-23)

Status: **BLOCKED_NO_OWNED_GPU_SLOT; CPU-only; NO GPU run, NO Colab call, NO paid API, 0 CU spent.**
`achievedClaim=false`, `gpuUsed=false`, `gpuSession=none`, `research_evidence=false`.
G18 remains NOT ACHIEVED: there are still **zero** real owned-GPU request-start-to-all-utterance
latency samples, quality samples, display-gap samples, or interrupt-latency samples for the
frozen staged screen.

## 1. Why this cycle is blocked

- Cycle rule: GPU disabled; current Colab session NONE; do not start GPU or call Colab.
- `stage_a4/GPU_ACQUISITION.json` status `WAITING_SESSION_SLOT`, `session=null`, `gpu=null`;
  an unowned session (`engawa-psd-emotion-gpu`) occupies the account slot and was not touched.
- `GPU_RESOURCE_LEDGER.json`: reported owned cumulative `14.19/80 CU`, `65.81 CU` room,
  30 CU reserve intact, paid API `$0`. G18 dedicated GPU spend remains `0 CU`.
- Offline launch gate command (no network/Colab):
  `python stage_a4/scripts/g18_launch_gate.py --out stage_a4/results/g18_launch_gate_readiness_v2.json`
  records `status=BLOCKED_NO_OWNED_GPU_SLOT`, `launch_allowed=false`, `gpu_used=false`,
  `research_evidence=false`, `checks={pin_ok:true, plan_counts_ok:true, spend_recompute_ok:true,
  budget_cap_ok:true, budget_reserve_ok:true, acquisition_fresh:false, owned_slot_present:false}`,
  blocking reason `waiting_session_slot`.

## 2. Launch-gate hardening added this cycle (CPU-only, fail-closed)

Previous gate (`g18_launch_gate_v1`) verified only the pin, coarse budget totals, and presence
of an AVAILABLE session. It did not reject a stale acquisition, did not enforce plan counts,
did not enforce the 30 CU reserve, and trusted `usage.total_used_cu` instead of recomputing
owned spend. The hardened `g18_launch_gate_v2` now fails closed on all of these:

1. **Frozen v2 SHA-256 pin**: must equal
   `7a68784b8c0b4cba2bd58c3c61333307a303839f6b59c3cb6f8d818dfabc0e4c`; tamper ->
   `BLOCKED_PREREG_HASH_MISMATCH`.
2. **Exact plan counts**: screen primary 34 (2 smoke + 32 gate), expand 150, e2 56; any
   mismatch/error -> `BLOCKED_PLAN_COUNT_MISMATCH`.
3. **Recomputed owned spend** (`recompute_owned_spend`): independently sums stage A2
   `cu_used_total` (7.89), stage A3 `a3_additional_cu` (4.21), stage A4 attempt session deltas
   (0.36), the stage-A3-end -> A4-E1-start owned residual (0.44 workflow spend, cross-checked
   against `cu_usage_log.jsonl`), and stage A4 E1 balance delta (1.29), and cross-checks the
   result against the primary balance chain `271.07 -> 256.88` (= 14.19). Reported
   `usage.total_used_cu` is displayed for comparison only; unowned account-side drift is not
   charged to G18. Unreadable/inconsistent primary sources -> `BLOCKED_BUDGET_UNVERIFIABLE`.
4. **80 CU cap and 30 CU reserve**: owned room `80 - recomputed` must be >= 30 CU, account
   balance (minimum of ledger and acquisition snapshots) must be >= 30 CU, reported remaining
   must be >= 30 CU, and recomputed/reported totals must stay below 80 CU; any violation ->
   `BLOCKED_BUDGET`.
5. **Fresh owned AVAILABLE acquisition**: `status=AVAILABLE`, session id with owned
   `engawa-` prefix, non-empty GPU type, and acquisition timestamp (`acquired_at_jst`, else
   `checked_at_jst`) age within `[ -300s skew, 1200s ]` (20 min matches scout `HOLD_LIMIT_MIN`);
   missing/unparseable/stale/far-future timestamp -> `BLOCKED_STALE_ACQUISITION`.
   `WAITING_SESSION_SLOT` / missing session / missing GPU / claimed slot remain blocked with
   the existing statuses.

`g18_staged_preregistration_v2.json`, `GPU_ACQUISITION.json`, and all canonical ledgers were
not edited.

## 3. Verification (CPU-only; no model/GPU/API)

- `python -m unittest test_g18_launch_gate.py test_g18_staged.py`: **45 tests OK**
  (launch gate grew from 5 to 9 tests covering fresh/stale/future/missing timestamps,
  plan mismatch, prereg tamper, recomputed owned spend vs reported drift, reserve/cap/
  unverifiable budget, owned-prefix check, and CLI artifact).
- `python -m unittest discover -p "test_*.py"` in `stage_a4/scripts`: **123 tests OK**
  (prior cycle was 119).
- `python stage_a4/scripts/run_a4_g18_staged.py --stage plan`: pin verified, screen 34
  (2 smoke + 32 gate), expand 150, e2 56.
- Generated artifact: `stage_a4/results/g18_launch_gate_readiness_v2.json` (CPU-only
  precondition check, explicitly `research_evidence=false`).

## 4. Honest boundary and next action

No real OSS GPU screen, Expand, E2, or human review was run; no latency/quality/interrupt
evidence exists and G18 is not achieved. Once an owned Colab GPU slot exists (fresh AVAILABLE
acquisition passing the hardened gate) and GPU work is enabled, run **only** frozen
`A4-LAT-GPU-SCREEN-001` via `a4_gpu_worker.py` (Qwen/Qwen3-1.7B NF4 non-thinking streaming,
2 smoke + 32 gate rows, v2 hash verified at launch, wall <= 420 s, stage CU <= 1.0). Proceed to
Expand/E2 only on PASS/NEAR_MISS, and keep `achievedClaim=true` off until real GPU latency,
quality, event-method interrupt evidence (E/F/G P95 <= 100 ms, max <= 250 ms), and independent
blind human review (`g18_blind_review_v1`) all pass.

# G1-PROTOCOL-REAUDIT-001 + G1-A4-E1-RERUN-001 Authorization Request

- Date: 2026-12-22 (JST)
- Goal: **G1 自然な日本語会話**
- Status: **RESEARCHING / passed=false / achieved=false / achieved_claim=false / g1_evidence=false**
- Resources this turn: **CPU only, 0 GPU CU, 0 model calls, 0 paid API**
- Canonical ledgers untouched; `G1-DATA-002` remains **PARKED_FOR_SFT_PENDING_INDEPENDENT_HUMAN_REVIEW** (`sft_blocked=true`).

## Independent read-only re-audit

Artifact: `results/g1_protocol_reaudit.json`

- Audited patch commit: `6885d14033ead4d877b98ca0a519226f0ea65edc` (parent merge `040c38cee8bd082cfe178e3fd9299c0ab26310bb`)
- Role: independent read-only subagent audit (`ses_d61f17c0dffeJfppg7O0Ct1TQw`), no repo files modified
- Verdict: **PASS_WITH_CAVEATS**
- Verified:
  - 15 changed paths strictly under `research/multi-character-dialogue/stage_a4/`, POSIX paths, 0 canonical ledger edits in patch diff.
  - All changed files LF-only; JSON/Python valid; no Windows paths in artifact path fields.
  - Contract 7/7 target SHA-256 hashes match; self-audit 18/18 artifact hashes match.
  - Full stage_a4 unit suite: **83/83 tests OK**; pure calibration rerun: **17 checks passed, failed_checks=[]**.
  - Code-level fixes verified for runner state/prompt, D_A4 0.80 guard, J4 fail-closed screening, exact context coverage, H2/H3, CLI freeze requirement, rerank evidence/sort/prereg 336-call accounting.
  - 0 GPU CU, 0 model calls, 0 paid API calls; worktree clean before/after.
- Caveats recorded honestly:
  - Branch-vs-`origin/main` canonical ledger diff is non-empty only because `origin/main` does not contain `research/multi-character-dialogue` (all 7 appear as additions, not modifications).
  - `g1_ledger_reconciliation.json` reflects the later canonical `GPU_LIVE_STATUS.json` values (`14.97/65.03/256.11`, `gpu_live_status_matches=false`) while summary remains `14.19/65.81/256.88` from `GPU_RESOURCE_LEDGER.json`/`LIVE_STATUS.json`.

## Bounded rerun authorization request

Artifact: `results/g1_a4_e1_rerun_preregistration.json`

- Experiment: **G1-A4-E1-RERUN-001**, status **PREREGISTERED_PENDING_EXPLICIT_AUTHORIZATION**
- Not executed: 0 GPU CU, 0 model calls, 0 paid API.
- Scope: 16 fresh authored contexts `g1_c001..g1_c016` × 3 conditions (`C_normal`, `D_A3`, `D_A4`) × 3 turns = **144 single-utterance calls**; `events_per_call=1`, no JSON events wrapper, no SchemaFsm/multi-event oneshot, float16 compute only, `max_new_tokens<=160`, pilot max 2 contexts / batch 1–2, requested GPU cap 5.0 CU, stop before remaining research CU < 0.5 or balance < 30 CU.
- Evaluation contract: independent non-Qwen judge J1–J5 (including fail-closed J4 screening_flags with caps 0.05 / 0.02 / 0.05 and relative ≤ 0.05 vs `C_normal`, exact 48-item context coverage) and blind human H1–H3 (≥2 raters, ≥90% coverage, all six non-blank rating columns per rater, explicit CLI human-freeze flag/hash).
- Requires **explicit authorization** before any model load. Even on a future passing run, G1 remains `RESEARCHING` unless both judge and blind human gates pass.

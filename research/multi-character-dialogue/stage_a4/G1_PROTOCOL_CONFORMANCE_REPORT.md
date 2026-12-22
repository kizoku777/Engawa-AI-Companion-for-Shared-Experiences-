# G1 Protocol Conformance + Adversarial Calibration Report

- Date: 2026-12-22 (JST)
- Goal: **G1 自然な日本語会話**
- Status: **RESEARCHING / passed=false / achieved=false / achieved_claim=false / g1_evidence=false**
- Resources this turn: **CPU only, 0 GPU CU, 0 model calls, 0 judge calls, 0 human ratings, $0 paid API**
- Canonical ledgers (`GOAL_REGISTRY.json`, `EXPERIMENT_LEDGER.json`, `RESEARCH_STATE.json`, `GPU_RESOURCE_LEDGER.json`, `TOKEN_USAGE_LEDGER.json`, `LIVE_STATUS.json`, `GPU_LIVE_STATUS.json`) were not edited by this branch. All patch changes are under `stage_a4/`.
- `G1-DATA-002` remains **PARKED_FOR_SFT_PENDING_INDEPENDENT_HUMAN_REVIEW** (`sft_blocked=true`); no SFT/LoRA/DPO was run.

## 1. G1-PROTOCOL-CONFORMANCE-001

Machine-checkable contract: `results/g1_protocol_conformance_contract.json`.

### `g1_run_single_event.py`
- `C_normal` renders **without** relationship, shared-memory or history scaffolding and is stateless across turns 0→1→2.
- `D_A3` and `D_A4` are stateful and receive accumulated prior-turn dialogue history across turns 0→1→2, plus relationship and shared memory.
- `D_A4` enforces the preregistered near-duplicate 0.80 guard (bigram Jaccard ≥ 0.80 or containment ≥ 0.90) with bounded rejection sampling; unresolved duplicates are fail-closed hidden from displayed output.
- Pure CPU helpers (`simulate_prompt_state_snapshots`, `near_duplicate_violation`, `record_turn`, `history_utterance_texts`) make prompt/state behavior unit-testable without model calls.

### `g1_eval_indep.py`
- **J4** now consumes `screening_flags` for `C_normal` and `D_A4` with all three keys (`semantic_repetition`, `mid_utterance_truncation`, `user_echo`), enforcing absolute caps 0.05 / 0.02 / 0.05 and relative ≤ 0.05 vs `C_normal`. Omitted or malformed payloads raise `ValueError` (fail-closed).
- Judge items must cover exactly `g1_c001..g1_c016` × `{C_normal, D_A3, D_A4}` = 48 items with no duplicate `(context_id, method)`.
- **H2** parses int/float/str numeric ratings robustly and tests only `D_A4 ≤ 0.10` and `(D_A4 − C_normal) ≤ 0.10`; a poor `C_normal` no longer penalizes `D_A4`.
- **H3** validates all six required human rating columns per rater, non-blank numeric values, ≥2 raters, ≥90% coverage, and no duplicate/missing rater rows.
- CLI requires explicit `--human-frozen` or matching `--human-frozen-sha256` whenever `--human-ratings` is supplied.

### `g1_rerank_policy.py` + `results/g1_rerank_alt_preregistration.json`
- `explicit_reply_signal()` rejects Japanese particle/function-character-only overlaps and requires content-morpheme / kanji / katakana / question-type evidence.
- Rerank order is exactly preregistered: **score desc → accepted first → longer text first → lexical ascending**.
- Precondition-violating candidates are never selected; rejected fallback is suppressed and `hard_reply_first_postcondition_satisfied` is false for user-present turns.
- Preregistration now records `events_per_call=1`, `single_utterance_per_call=true`, `no_multi_event_oneshot=true`, `no_json_events_wrapper=true`, `no_schema_fsm=true`, and call accounting:
  - `C_normal` 16×3×1 = 48
  - `D_A3` 16×3×1 = 48
  - `D_A4` 16×3×1 = 48
  - `D_RERANK_ALT` 16×3×4 = 192
  - **`max_total_calls_if_scaled = 336`**

## 2. G1-GATE-ADVERSARIAL-CALIBRATION-001

Artifact: `results/g1_adversarial_calibration.json` (`passed=true`, `failed_checks=[]`, 17/17 checks, CPU/no model calls).

Covers:
- Turn 0/1/2 prompt-and-state snapshots for `C_normal` / `D_A3` / `D_A4` (representative full prompts + aggregate digests).
- Near-duplicate boundaries 0.79 (pass), 0.80 (reject), 0.81 (reject).
- Golden judge fixture passes J1–J5; complete screening failure flips J4 false; omitted screening flags fail closed.
- Float/string `1.0`/`2.0` human ratings; `D_A4` perfect with `C_normal` >10% rejected passes H2; blank/incomplete rater rows fail H3.
- Precondition-violating rerank candidates rejected and not selected; sort order verified.
- CLI missing human-freeze flag/hash fails closed.
- Replay of saved negative outputs (no generation):
  - A3 realtime: semantic repetition 0.098765 > 0.05 → J4 false.
  - A4-E1 partial (git `288f859`, 8 C_normal records, 32 utterances): screening rates 0 → J4 true under golden judge (honest replay, not quality evidence).
  - A4-G10-REPAIR-001 constrained schema FSM: semantic 0.45, truncation 0.45, user echo 0.095238 → J4 false (excluded diagnostic material).
  - Blank human sheet: H3 false / human gate false.

## 3. Tests and self-audit

- Full stage_a4 unit suite (CPU, `PYTHONDONTWRITEBYTECODE=1`): **83/83 tests OK**
  - Includes `test_g1_protocol_conformance.py` (20 tests) and updated `test_g1_protocol_rerank.py`.
- Self-audit: `results/g1_self_audit.json` — **42/42 checks passed**, `failed_checks=[]`, `gpu_allowed_before_independent_audit=false`, `audit_role=SELF_AUDIT_NOT_INDEPENDENT`.
- Note: `g1_ledger_reconciliation.json` was regenerated read-only to reflect the later canonical `GPU_LIVE_STATUS.json` update on main; summary values remain 14.19 CU used / 65.81 remaining / 256.88 balance, and no canonical ledger was modified.

## 4. Next step (bounded, not run)

Independent read-only re-audit of the patch commit is required before any GPU spend. Even if it passes, G1 stays `RESEARCHING` with `passed=false` and `achieved=false`; a separately preregistered bounded A4-E1 rerun must be explicitly authorized, and `G1-DATA-002` remains parked pending independent human review.

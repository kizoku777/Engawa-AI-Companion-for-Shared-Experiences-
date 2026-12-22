# G1 Protocol-Freeze Renderer/Gate Closure Report

- Date: 2026-12-22 (JST)
- Goal: **G1 自然な日本語会話**
- Status: **RESEARCHING / passed=false / achieved=false / achieved_claim=false / g1_evidence=false**
- Resources this turn: **CPU only, 0 GPU CU, 0 model calls, 0 judge ratings, 0 human ratings, $0 paid API**
- Canonical ledgers untouched; `G1-DATA-002` remains **PARKED_FOR_SFT_PENDING_INDEPENDENT_HUMAN_REVIEW** (`sft_blocked=true`).
- Scope: feature/protocol expansion frozen; only the minimal renderer/gate closure patch was applied.

## 1. G1-PROTOCOL-FREEZE-001 — one sentinel-aware visibility selector

- Added `stage_a4/scripts/g1_visibility.py:visible_events_for_row()` as the single implementation.
- Both blind renderers now call it:
  - `stage_a4/scripts/g1_run_single_event.py:render_blinded_dialogue()`
  - `stage_a4/scripts/g1_eval_prep.py:visible_events_for_row()` / `render_conversation()`
- Selector rule: if `'displayed_this_turn' in row and row['displayed_this_turn'] is not None`, that field is authoritative. An explicit `[]` (unresolved D_A4 duplicate suppressed fail-closed) renders **no assistant utterance** and never falls back to `accepted` or `parsed`.
- Legacy rows without `displayed_this_turn` may use `accepted` when explicitly present, then `parsed`.
- Regression tests cover:
  - D_A4 `displayed_this_turn=[]` with non-empty `parsed` through both renderers;
  - mocked `main()` retry/suppression loop with an unresolved duplicate (2 rejections per unresolved turn, hidden duplicate absent from blind output and not added to later D_A4 history prompts).

## 2. G1-HUMAN-GATE-FREEZE-001 — fail-closed human gate edges

In `stage_a4/scripts/g1_eval_indep.py:apply_human_gates()`:

- `example_mimicry_0_1` is enforced as binary `{0, 1}`; `0.5` is rejected (`non_binary_value`) and fails H3.
- H2 now counts a **combined per-rater rejection** as `naturalness_jp_1to5 <= 2.0 or example_mimicry_0_1 >= 1.0`. A 2-rater split (one rejecting on naturalness, one on mimicry) counts as two rejecting raters (2/2 majority) instead of passing.
- H3 is item-aware: `user_reply_quality_1to5` is required only on items whose hidden key metadata has `has_user_turn=true` (`user_turns=[1,2]` for every third authored context). Blank / `N/A` / absent is allowed on non-user items; blank / `N/A` / missing on user items fails H3. Unknown/missing metadata fails closed by requiring the column.
- `stage_a4/scripts/g1_eval_prep.py` now writes `has_user_turn` and `user_turns` into each hidden key sample; the public rating sheet stays byte-identical and blinded.

## 3. G1-RENDER-E2E-001 — deterministic stub-model end-to-end

- Added `stage_a4/scripts/test_g1_protocol_freeze.py` (9 tests) including a deterministic in-process stub through `main()` with 16 contexts (`144` rows):
  - D_A4 unresolved duplicates: `32` suppressed, `64` guard rejections;
  - `main()` rows → both blind renderers agree and unresolved duplicates never appear in blind transcripts/visible-event views;
  - generated blind items pass structural judge contract (`J1–J5` fixture, non-Qwen judge model string) and item-aware human contract fixture;
  - mocked single-context retry/suppression loop plus all three human-gate edge cases and metadata fail-closed test.
- Full stage_a4 unit suite: **92/92 tests OK** (`python -B -m unittest discover -s research/multi-character-dialogue/stage_a4/scripts -p "test_*.py"`).
- Recalibrated artifacts:
  - `results/g1_adversarial_calibration.json`: **21/21 checks**, `failed_checks=[]`, `passed=true` (CPU/no model calls).
  - `results/g1_protocol_conformance_contract.json`: locked SHA-256 hashes updated (10 artifacts, including `g1_visibility.py`, `g1_eval_prep.py`, and the hidden human key).
  - `results/g1_self_audit.json`: **42/42 checks passed**, `failed_checks=[]`, `audit_role=SELF_AUDIT_NOT_INDEPENDENT`, `gpu_spend_authorized=false`.
  - `results/g1_eval_indep_status.json`: still `BLOCKED_NO_INDEPENDENT_JUDGE_OR_HUMAN_RATINGS`, `goal_status=RESEARCHING`.
- Verification artifact: `results/g1_protocol_freeze_verification.json` records SHA-256 hashes, LF-only check (`crlf_files=[]`), and zero canonical-ledger edits/dirty state.

## 4. G1-REAUDIT-GATE-001 — GPU remains blocked

- `results/g1_a4_e1_rerun_preregistration.json` remains `PREREGISTERED_PENDING_EXPLICIT_AUTHORIZATION`, `explicit_authorization_granted=false`, with updated runner/selector/eval-prep hashes.
- The prior `results/g1_protocol_reaudit.json` PASS_WITH_CAVEATS applies only to superseded commit `6885d14033ead4d877b98ca0a519226f0ea65edc`; it is explicitly marked superseded in the rerun preregistration.
- A fresh independent read-only audit using direct code-execution probes against the current closure patch is still required before any GPU authorization request. G1 remains `RESEARCHING` with `passed=false`, `achieved=false`, zero independent judge ratings, and zero blind human ratings.

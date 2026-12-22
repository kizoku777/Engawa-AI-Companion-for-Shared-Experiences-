# G18-E0 CPU-only Preflight — Prompt Dedup, Token Regression, CU Reconciliation

Date: 2026-12-23 JST
Goal: **G18** (whole conversation generation 2–3s)
Experiment: `A4-G18-E0-CPU-PREFLIGHT-001`
Status: **E0 COMPLETE (CPU only). G18 NOT ACHIEVED.** `achievedClaim=false`, `gpuUsed=false`, `gpuSession=none`, paid API `$0`.

## 1. Scope and honest boundary

GPU was disabled for this cycle and the current Colab session was NONE, so no Colab call, GPU allocation, model inference, E1 micro-screen, E2 A–G comparison, E3 ablation, E4 quality review, or bulk dialogue generation was run. This cycle fixes the prompt-duplication confound that made prior E1 planning invalid and makes the CU ledger auditable before any owned-GPU G18 spend.

Canonical ledgers (`GPU_RESOURCE_LEDGER.json`, `GOAL_REGISTRY.json`, `EXPERIMENT_LEDGER.json`, `TOKEN_USAGE_LEDGER.json`) were **not modified**; workflow owns those updates.

## 2. Prompt fix (`a4_latency_core.py`)

`build_prompt()` previously appended `FORMAT_INSTRUCTIONS[fmt]` to the user turn for every format and appended it **again** to the system turn for `ndjson` and `custom`. It now emits `FORMAT_INSTRUCTIONS[fmt]` **exactly once, in the user turn, for all three formats**; the system block is always the shared `SYSTEM_PROMPT`. `json_min` prompt text is unchanged.

### Equalization verification

- Matrix: 12 `lat_*` scenarios × 2 modes (`single`, `duo`) × 3 formats (`json_min`, `ndjson`, `custom`) × 4 utterance counts (1–4) × 5 caps (24/48/64/96/128) = **1,440 configs** (288 cap-independent prompt keys).
- For every key, the prompt fingerprint and token count are **identical across caps 24/48/64/96/128** (cap is a decode budget, not a prompt input).
- System prompt is identical across all formats and modes; format instruction appears 0 times in system and exactly **1** time in the combined prompt (`【出力形式】` heading count = 1).
- Mode rules preserved: `single` omits `【キャラクターB】`/persona B and says A-only; `duo` includes persona B and A/B.
- Deterministic `prompt_matrix_sha256`: `9b4ba81b1366adc268d76b29be536ab7ed7cc6382b9abf88d7ff1bafaee567ad`.

### Actual tokenizer token-count regression (local tokenizers only, no model weights/network)

The `tokenizer_system_tokens_equal_across_formats` check now asserts **cross-format equality** per `(tokenizer, scenario, mode, n_utterances)` (`fixed_system_tokens` for json_min/ndjson/custom must be identical; missing format fails), instead of only checking per-format `min == max`. Verified: 192 groups × 3 formats, 0 mismatches; a synthetic per-format-constant but cross-format-different matrix fails as expected (`test_system_token_equality_is_cross_format_not_per_format_min_max`).

Measured over the 288 prompt keys per tokenizer, before (legacy duplicate) vs after (fixed):

| Tokenizer | Format | Legacy total mean | Fixed total mean | Removed tokens (mean, min–max) | Legacy system mean | Fixed system mean |
|---|---|---:|---:|---:|---:|---:|
| Qwen3-8B | json_min | 492.25 | 492.25 | 0 | 145 | 145 |
| Qwen3-8B | ndjson | 593.25 | 479.25 | **114** (114–114) | 259 | 145 |
| Qwen3-8B | custom | 605.25 | 485.25 | **120** (120–120) | 265 | 145 |
| Qwen2.5-0.5B-Instruct | json_min | 488.25 | 488.25 | 0 | 141 | 141 |
| Qwen2.5-0.5B-Instruct | ndjson | 589.25 | 475.25 | **114** (114–114) | 255 | 141 |
| Qwen2.5-0.5B-Instruct | custom | 601.25 | 481.25 | **120** (120–120) | 261 | 141 |

The fixed ndjson/custom prompts are now shorter than `json_min` in total prompt tokens (by 7–13 tokens) and share the same 145-token (Qwen3-8B) / 141-token (Qwen2.5) system block, so future format comparisons are no longer confounded by duplicated instructions.

## 3. GPU CU reconciliation (`reconcile_g18_gpu_ledger.py`, schema v2)

Full machine-readable audit: `stage_a4/results/g18_gpu_cu_reconciliation.json`; all **9/9** arithmetic checks PASS. Owned spend is recomputed **independently** of `usage.total_used_cu`:
- `missing_0_44_explained_by_cu_log` compares the owned balance-chain residual (0.44) to the CU log entry, not to the account-side ledger total.
- `owned_balance_chain_matches` verifies the owned chain `271.07 → 256.88 = 14.19 CU` against the recomputed owned components.
- `ledger_total_reconciles_owned_plus_drift` accepts either owned-only `usage.total_used_cu = 14.19` or account-side `usage.total_used_cu = 16.01` when the extra `1.82 CU` matches the observed unowned-session drift; an unexplained ledger total still fails (covered by unit test with mutated temp ledger copy).

- **Attributable (owned/research) cumulative = 14.19 CU**:
  - A2 7.89 (271.07 → 263.18)
  - A3 4.21 (263.18 → 258.97)
  - A4-E1 attempt 0.36 (258.97 → 258.61)
  - A4 workflow-v2 cycle-1 G3 **0.44** (258.61 → 258.17), recorded in `stage_a4/logs/cu_usage_log.jsonl` but omitted from the ledger's named stage fields — this explains the prior discrepancy (`7.89 + 4.21 + 0.36 + 1.29 = 13.75` vs `total_used_cu = 14.19`)
  - A4-E1 GPU 1.29 (258.17 → 256.88)
  - A4 attributable subtotal = **2.09 CU**.
- **Unowned concurrent drift** (separate, not attributed to G18): account cumulative from 271.07 start minus owned 14.19.
  - 23:05 JST snapshot (balance 255.40): 1.48 CU
  - 23:14 JST snapshot (balance 255.28, account cumulative 15.79): 1.60 CU
  - Latest supplied snapshot (balance 255.06, account cumulative 16.01): **1.82 CU** (not re-probed because Colab/GPU was disabled). Active unowned session `engawa-psd-emotion-gpu` was not stopped.
- **G18 dedicated spend = 0.00 CU** (no owned G18 latency GPU run yet). Future owned G18 session balance deltas are the only amounts to charge to G18; unowned drift stays in this separate reconciliation.
- **Budget room**: owned-only `80 − 14.19 = 65.81 CU`; account-side latest `80 − 16.01 = 63.99 CU`; balance 255.06 CU ≥ 30 CU reserve floor. Paid API 0 calls / `$0`.

## 4. Tests

- Pre-existing A4 suite: **40/40 PASS** (`test_a4_latency`, `test_a4_prefetch`, `test_a4_rt`).
- Added prompt tests in `test_a4_latency.py`; `test_g18_e0_preflight.py` covers ledger drift separation, owned-only vs 16.01 account-side ledger reconciliation, unexplained-drift rejection, preflight without tokenizer cache, determinism, and cross-format system-token equality.
- Full stage-A4 suite: **69/69 PASS** (`test_a4_latency`, `test_a4_prefetch`, `test_a4_rt`, `test_g18_staged`, `test_g18_e0_preflight`). Stage-A3 engine: 6/6 PASS; MCD tests: 14/14 PASS.
- Rebased `t3/g18-latency-microscreen` (b75f370) and `t3/g18-conversation-latency` (472988c) onto `research/multi-character-dialogue` within work branch `t3/g18-conversation-speed`, preserving the staged G18 screen runner/preregistration and the auxiliary OSS judge upload/analyzer hooks.

Artifacts:
- `stage_a4/results/g18_e0_preflight.json`
- `stage_a4/results/g18_gpu_cu_reconciliation.json`
- `stage_a4/scripts/a4_g18_e0_preflight.py`
- `stage_a4/scripts/reconcile_g18_gpu_ledger.py`
- `stage_a4/scripts/test_g18_e0_preflight.py`
- `stage_a4/scripts/test_a4_latency.py`

## 5. Next experiment (not run this cycle)

When a verified-free **owned** Colab GPU slot is available, run the pre-registered staged Stage-1 micro-screen (`run_a4_g18_staged.py --stage screen --load-4bit`): 2-request smoke + 32 requests, `Qwen/Qwen3-1.7B` 4-bit NF4 non-thinking streaming first, shared prefix KV cache, cap 48, ndjson/custom, single/duo, 4 scenarios × 2 seeds, timeout ≤8s, with early stop at n=16/24/32 if full-generation P95 > 3000ms or failure > 25% and fallback only on failure. Expand/E2/human review remain conditional follow-ons; do not run E2/E3/E4 or bulk dialogue generation until Stage 1 passes. This cycle did not call Colab or allocate GPU.

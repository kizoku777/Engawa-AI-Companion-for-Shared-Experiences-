# G18 CPU-Only Local Composer Baseline + Pre-GPU Hardening (2026-12-23)

Status: **CPU-only cycle; GPU disabled; no Colab calls; no model inference run.**
`achievedClaim=false`, `gpuUsed=false`, `gpuSession=none`, paid API `$0`.
G18 remains **RESEARCHING / NOT ACHIEVED**: there are still zero owned-GPU OSS
latency/quality measurements for the frozen staged screen.

## 1. What changed this cycle

This cycle deliberately avoided another CPU 0.5B prompt sweep and avoided bulk
dialogue-data generation. Two bounded CPU-only pieces were done:

### A. New genuinely different baseline: `A4-G18-LOCAL-COMPOSER-001`

- Preregistration: `stage_a4/results/g18_local_composer_prereg.json`
- Script: `stage_a4/scripts/a4_g18_local_composer.py`
- Tests: `stage_a4/scripts/test_g18_local_composer.py` (5 tests)
- Results: `stage_a4/results/g18_local_composer_results.json`
- Raw rows: `stage_a4/results/g18_local_composer_rows.jsonl` (360 rows)
- Blind packet/key (human review NOT run): `stage_a4/results/g18_local_composer_blind_review.json`,
  `stage_a4/results/g18_local_composer_blind_key.json`

Method: a deterministic on-device rule-based composer (no LLM, no GPU, no API)
produces 3 short event-grounded utterances from 12 small hand-authored
templates, serializes them to `json_min` / `ndjson` / `custom`, parses them with
the real strict parsers, schedules display pacing via the existing local
metadata rules (`local_rules_v1_no_llm`), and is scored by the frozen v2
heuristic gates. Matrix: 12 scenarios x 2 modes x 3 formats x 5 repeats = 360
measured requests after 24 warmups.

Results (CPU-only, NOT research evidence):

- first meaningful / full generation: P50 `0.131 ms`, P95 `0.232 ms`,
  P99 `0.714 ms`; prefill/decode = `0 ms`, `tokens_out=0`.
- strict success `360/360`; failure rate `0.0`; timeouts/truncations `0`.
- display gap within 150-600 ms rate `1.0`; mean gap `426 ms`;
  full display start P50 `867.7 ms`, P95 `1056.2 ms`.
- heuristic quality overall: user reply `1.0` (all user-question rows),
  repetition flag `0.0`, screen grounded `0.9167` (11/12 scenarios),
  mean utterance chars `11.9`.
- **Frozen 32-row screen-gate heuristic check**: verdict **FAIL** because
  `screen_grounded_rate = 0.75` (24/32; only `lat_001` rows fail the grounding
  heuristic), while every other gate (speed, pacing, reliability, user reply,
  repetition, mean chars) passes. This is an honest negative result retained as
  measured; templates were not tuned after seeing the result.
- Blind review packet built (32 items) but human review status = `NOT_RUN`;
  `research_evidence=false`; final achieved decision = `false`.

Interpretation: zero-decode local composition trivially satisfies the latency
and pacing targets on CPU, but heuristic quality is still non-trivial and
heuristic gates alone cannot certify naturalness/interest/screen fit. The
mandatory independent human blind review remains the real quality gate, and
this baseline cannot support a G18 achieved claim (it is not an OSS model / GPU
result).

### B. Pre-GPU hardening for the frozen v2 screen

- Pinned `g18_staged_preregistration_v2.json` SHA-256
  `7a68784b8c0b4cba2bd58c3c61333307a303839f6b59c3cb6f8d818dfabc0e4c` in
  `g18_staged.py` and `a4_gpu_worker.py`; worker refuses upload/launch and
  records `FAILED_PREREG_HASH_MISMATCH` on mismatch; runner refuses to run on
  a hash mismatch and reports `preregistration_sha256_verified=true` in
  `--stage plan`.
- Added `event_not_triggered_count` to E2 per-method summaries so fast
  generations that finish before the synthetic 600 ms event are visible.
- Merged the staged G18 prereg/runner branch into this work branch and kept
  the additional C1/C2/C3 candidate scripts and H/I/J E2 methods available
  without auto-launching them. The worker plan still launches **only**
  `g18_screen` first (2 smoke + 32 gate requests, v2 prereg).
- Canonical ledgers (`GOAL_REGISTRY.json`, `EXPERIMENT_LEDGER.json`,
  `GPU_RESOURCE_LEDGER.json`, `TOKEN_USAGE_LEDGER.json`) were not modified.

## 2. Tests executed (CPU only, no model/GPU/API)

- `python -m unittest discover -p "test_*.py"` in `stage_a4/scripts`:
  **110 tests OK** (includes `test_g18_staged.py` 32, `test_a4_latency.py` 27,
  `test_g18_local_composer.py` 5, and all other stage_a4 suites).
- `python run_a4_g18_staged.py --stage plan`:
  screen `34` (2 smoke + 32 gate), expand `150`, e2 `56`,
  v2 SHA-256 verified `true`.

## 3. Honest boundary and unresolved items

- No GPU, Colab call, model weight load/inference, or paid API was used.
- No real OSS latency/quality metrics exist yet for G18; the frozen owned-GPU
  Stage-1 screen `A4-LAT-GPU-SCREEN-001` is still the mandated next experiment
  when an owned GPU slot and GPU-enabled cycle are available.
- Potential edge case to watch in E2: if an event-method row completes before
  the 600 ms synthetic event (`event_not_triggered`), it has no interrupt
  sample; the current evaluator requires at least one interrupt sample for a
  winner-eligible method. This is now counted/reported but not changed, since
  G18 requires demonstrated interrupt processing <= 100 ms.
- Local composer quality is heuristic-only and failed the 0.80 screen-grounding
  gate on `lat_001`; naturalness/interest are unverified and human blind review
  was not run.

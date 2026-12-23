# Stage A7.3 — G19 CPU-only retry (metric contract + combined-config feasibility)

- **Goal:** G19, Stage A7 DeepSeek-first conversation research.
- **Model:** `opencode-go/deepseek-v4.1-flash` (DeepSeek V4.1 Flash 1214).
- **Retry trigger:** primary research agent failed because its turn was stopped as not done after 15 minutes.
- **Alternative method:** deterministic CPU-only re-audit of committed Stage A7.2 actual DeepSeek rows under a split `attempt_outcome` / intended-silence contract, plus arithmetic ceiling analysis of the proposed combined configuration (U/user-priority + line format + one retry).
- **Budget:** 0 GPU CU, 0 paid API calls/$0, 0 new model generations/tokens, 0 canonical ledger edits, no network.
- **Outcome:** G19 remains `RESEARCHING`, `achieved=false`. No new dialogue generations or human/API/device evidence was produced.

## Main result

- Re-verified 161 Stage A7.2 rows: stored `strict_parse` fields 161/161 match; stored analyses 35/35 match; meta row/token totals 5/5 match.
- Zero explicitly intended silence rows; all non-strict rows are parse/empty/timeout failures.
- Best raw format strict 0.750 → 0.859 with 1 measured-rate retry; best normalized format 0.875 → 0.930. Target 0.995 not met.
- User-priority: strict 37/61 (0.6066), strict-conditional refined reply 36/37 (0.9730), all-attempt refined 36/61 (0.5902). Projected with one retry ≈0.7576; unlimited-retry ceiling stays 0.9730 < 0.98.
- 9 of 15 non-empty U parse failures contain an exact-schema JSON object recoverable non-destructively; wrapper prelude is the dominant failure shape.

See [`A7_3_CPU_RETRY_REPORT.md`](A7_3_CPU_RETRY_REPORT.md) for tables, boundaries, and next steps.

## Files

- `scripts/a73_metric_contract.py` — pure deterministic contract/projection helpers.
- `scripts/run_a73_analysis.py` — read-only analysis runner.
- `results/a73_input_sha256.json` — SHA-256 manifest of 19 input files.
- `results/a73_metric_contract_audit.json` — per-experiment outcomes, quality, failure shapes, cross-checks.
- `results/a73_combined_feasibility.json` — projection / required-rate analysis.
- `tests/test_a73_metric_contract.py` — 27 unit/artifact tests.

## Reproduce

```powershell
python research/multi-character-dialogue/stage_a7_3/scripts/run_a73_analysis.py
python -m unittest discover -s research/multi-character-dialogue/stage_a7_3/tests -v
```

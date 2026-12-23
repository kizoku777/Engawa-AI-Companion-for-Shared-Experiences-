# Stage A8-API — Direct DeepSeek API Real-World Pilot

- Branch: `research/a8-deepseek-api-pilot` (separate worktree from GPU research; not merged to main).
- Owner-approved budget: **absolute cap ¥10**, usable guard ¥8.5 (safety margin ¥1.5), FX guard 170 JPY/USD, FX accounting 161.6 JPY/USD. Ledger: `API_BUDGET_LEDGER.json` (cumulative, never reset).
- Model: `deepseek-flash` (DeepSeek-V4.1-Flash-1214), non-thinking, direct `https://api.deepseek.com/chat/completions`. Synthetic scenarios only (13 themes × single/duo = 26).
- API key loaded from existing safe local settings/env; never logged/committed. No real user screen/chat/personal data sent.
- Result snapshot: **176 calls, $0.01677960 / ¥2.7116 usage-calculated (¥2.8525 at conservative guard FX)**; absolute cap not breached; remaining usable ¥5.6475.
- Headline latency (PC, off-peak, non-thinking): first meaningful utterance P50 V 797.67 ms / Y 667.29 ms; full generation P50 V 969.1 ms / P95 1364.11 ms; 4-line target full P50 1270.92 ms / P95 1433.54 ms (small n).
- Verification status: real direct API calls + measured usage/latency; **human naturalness evaluation not performed**, **Android device not tested**, **actual invoice not reconciled**, image-input cost not measured. Do not treat PC numbers as Android/API guarantees.
- Reports: `DIRECT_API_FINAL_REPORT.md`, `REAL_LATENCY_REPORT.md`, `REAL_API_COST_REPORT.md`, `CACHE_HIT_REPORT.md`, `PROMPT_COMPARISON.md`, `OUTPUT_FORMAT_REPORT.md`, `SINGLE_DUO_COMPARISON.md`, `SAMPLE_DIALOGUES.md`, `GPU_RESEARCH_HANDOFF.md`, `ANDROID_INTEGRATION_HANDOFF.md`, `REPRODUCE.md`, `REAL_TOKEN_USAGE.csv`, `MONTHLY_COST_SIMULATION.csv`, `API_BUDGET_LEDGER.json`, `FAILURE_CASES.json`.
- Tests: `python -X utf8 -m unittest discover -s tests -p "test_*.py"` (19 tests PASS, mock/no network).


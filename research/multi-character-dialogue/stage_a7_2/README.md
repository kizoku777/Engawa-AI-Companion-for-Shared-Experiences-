# Stage A7.2 — DeepSeek-first conversation research contract, direct-API prereg, evaluation package

- Goal: **G19** — DeepSeek-first real-time companion conversation research (Stage A7/A7.2).
- Status: **RESEARCHING / achieved=false**. CPU-only cycle: **0 new generations, 0 GPU CU, 0 paid API calls/$0, 0 new tokens**.
- Work is confined to `stage_a7_2/`; `stage_a7/` artifacts and canonical parent ledgers are read-only inputs and were not modified.
- Model context: Stage A7 generations used `opencode-go/deepseek-v4.1-flash` via isolated OpenCode Go sessions; T3/OpenCode wall time is not direct API latency.

## Experiments executed (CPU-only)

1. **A7-CONTRACT-001** — split `attempt_outcome` + explicit `intended_silence` + all-attempt/strict-conditional contract recomputed on the frozen 920 latest-wins rows (`CONTRACT_REPORT.md`, `results/a7_2_contract_metrics.json`, `results/a7_2_leak_diagnostic.json`, `scripts/contract_eval_a7_2.py`, `scripts/test_contract_a7_2.py`).
2. **A7-DIRECT-API-PREREG-001** — separately gated direct DeepSeek API protocol + mock-only adapter/dry-run harness covering every branch; paid API remains 0 (`DIRECT_API_PREREG.md`, `results/direct_api_protocol.json`, `results/direct_api_dry_run_report.json`, `scripts/direct_api_prereg_a7_2.py`, `scripts/test_direct_api_a7_2.py`).
3. **A7-EVAL-PACKAGE-001** — frozen 920-row screening audit, 48-item blind human sheet + offline UI, non-DeepSeek independent judge protocol; 0 ratings (`EVALUATION_PACKAGE_REPORT.md`, `evaluation/`, `scripts/build_eval_package_a7_2.py`, `scripts/test_eval_package_a7_2.py`).
4. **Android handoff** — contract-aware vectors and handoff referencing the unchanged Stage A7 Java candidate; device E2E still UNVERIFIED (`ANDROID_HANDOFF.md`, `android/`).
5. **GPU control models** — not run (GPU disabled + data hold); plan/status in `GPU_CONTROL_MODEL_PLAN.md`, `results/gpu_control_status.json`.

## Key measured results (existing data only)

- 920 latest-wins rows (41 duplicates ignored); existing measured tokens 1,653,888 (not re-billed).
- Strict success 644/920 = 70.00%; non-strict 276 = parse_failure 38 + timeout 5 + empty_output 151 + contamination/meta_leak 82 + hit_cap 0 + other 0.
- Explicit intended silence = 0; all 276 zero-line rows are non-strict failures (never silence).
- All-attempt → strict-conditional: screen grounded 63.04% → 90.06%; user reply 43.75% → 60.87%; duo both speakers 69.35% → 100.00%; mean rule score 65.26 → 93.08.
- Raw-text leak/meta diagnostic: 82 rows (8.91% all attempts; 29.71% non-strict) = 17 system-prompt leaks + 3 tool/DSML + 62 meta/dev prose; deterministic heuristic, **non-human-adjudicated**.
- Direct API mock dry-run: 324 mock requests, 0 paid calls/$0, planning estimate $0.030–$0.177 (not billed); all targets met = false (mock injected failures only, not evidence).
- Human ratings 0; independent judge ratings 0; Android device E2E UNVERIFIED; 2–3s direct-API target UNVERIFIED.

## Budgets (from canonical ledgers, unchanged)

- GPU cumulative: 30.32 / 80 CU (remaining 49.68; reserve min 30; balance 240.75 CU); A7.2 GPU spend 0.00 CU; no active sessions.
- Research tokens: 7,386,612 / 1,000,000,000 (A7 existing 1,653,888 already counted; A7.2 adds 0).
- Paid API: 0 calls / $0; additional CU purchase: false; main merge: not done.

## Reproduce

```powershell
python -X utf8 research/multi-character-dialogue/stage_a7_2/scripts/contract_eval_a7_2.py
python -X utf8 research/multi-character-dialogue/stage_a7_2/scripts/direct_api_prereg_a7_2.py --write-dry-run
python -X utf8 research/multi-character-dialogue/stage_a7_2/scripts/build_eval_package_a7_2.py
python -X utf8 research/multi-character-dialogue/stage_a7_2/scripts/build_android_handoff_a7_2.py
python -X utf8 research/multi-character-dialogue/stage_a7_2/scripts/build_reports_a7_2.py
python -X utf8 -m unittest discover -s research/multi-character-dialogue/stage_a7_2/scripts -p "test_*_a7_2.py" -v
python -X utf8 research/multi-character-dialogue/stage_a7_2/scripts/check_a7_2_deliverables.py
```

## Honest limits

- Rule/heuristic metrics are not human or independent evaluation.
- T3/OpenCode wall time is not direct DeepSeek API latency; no direct API call was made.
- Mock dry-run is harness verification only, never speed/quality/cost evidence.
- No Android device E2E; no PSD/product/main changes; no Irodori TTS.

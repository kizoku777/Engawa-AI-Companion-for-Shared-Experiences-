# CURRENT_EXPERIMENT — Stage A7.2 (2026-12-23T12:49:23)

## Active experiment
- **None running** (CPU-only preparation cycle complete). GPU disabled; no Colab session; paid API 0 calls/$0.

## Completed this cycle (measured, CPU-only, 0 new generations / 0 GPU CU / 0 new tokens)
- **A7-CONTRACT-001**: corrected contract on frozen 920 latest-wins Stage A7 rows. Strict 644/920 (70.00%); outcomes {'strict_success': 644, 'parse_failure': 38, 'timeout': 5, 'empty_output': 151, 'contamination/meta_leak': 82, 'hit_cap': 0, 'other': 0}; explicit intended silence 0; zero-line non-strict failures 276; raw leak/meta diagnostic 82 (non-human-adjudicated); all-attempt→strict-conditional screen 63.04%→90.06%, user reply 43.75%→60.87%, duo both 69.35%→100.00%, rule score 65.26→93.08; stored metrics reproduced=True.
- **A7-DIRECT-API-PREREG-001**: frozen 324-request protocol (single/duo, D/G + H/E, custom first + json_min/ndjson, caps 64/96 + bounded 24/48/128, streaming/non-thinking/prefix-cache, 5 phases); mock dry-run exercised all branches with 0 paid calls/$0; live transport hard-blocked; planning estimate $0.030–$0.177 (not billed).
- **A7-EVAL-PACKAGE-001**: 920-row screening audit; 48-item blind human sheet + offline UI + hidden key; non-DeepSeek independent judge protocol/rubric; 0 human ratings, 0 judge ratings; A6 and DeepSeek training-use data held.
- **Android handoff**: 926 contract vectors (920 + 6 synthetic), contract-aware handoff; device E2E UNVERIFIED.
- **GPU control models**: blocked (GPU disabled + data hold); 0 CU; existing Stage A7 0.07 CU artifacts preserved.

## Budget (canonical ledgers unchanged; proposal in LEDGER_UPDATE_PROPOSAL.json)
- GPU cumulative 30.32 / 80 CU (remaining 49.68; reserve ≥30; balance 240.75 CU); A7.2 added 0.00 CU.
- Research tokens 7,386,612 / 1,000,000,000; A7.2 added 0; A7 existing 1,653,888 already counted.
- Paid API 0 calls/$0; additional CU purchase false; main merge false.

## Unverified / gated
- Direct DeepSeek API TTFT/full/usage/cache/cost and 2–3s target: **UNVERIFIED / BLOCKED** (0 calls/$0; separate approval required).
- Human blind evaluation: **NOT RUN** (0 ratings). Independent non-DeepSeek judge: **NOT RUN** (0 ratings).
- Android device/emulator E2E, PSD/T3ExpressionBridge regression: **UNVERIFIED**.
- OpenCode Go/DeepSeek training use: **HELD** pending terms; A6 commentary data: **HELD** pending rights.
- T3/OpenCode wall time is not direct API latency; mock dry-run is not live evidence.

## Main artifacts
`CONTRACT_REPORT.md`, `DIRECT_API_PREREG.md`, `EVALUATION_PACKAGE_REPORT.md`, `ANDROID_HANDOFF.md`, `GPU_CONTROL_MODEL_PLAN.md`, `RESEARCH_STATE.json`, `LEDGER_UPDATE_PROPOSAL.json`, `data_freeze_manifest.json`, `results/`, `evaluation/`, `android/`, `scripts/`, `state/`.

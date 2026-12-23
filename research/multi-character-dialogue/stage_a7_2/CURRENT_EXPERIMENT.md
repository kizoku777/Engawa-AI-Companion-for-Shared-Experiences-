# CURRENT_EXPERIMENT — Stage A7.2 (updated 2026-12-23)

## Active experiment
- **None running** now. The preregistered G19-ALT-002 protocol pilot was stopped early after 8/48 serial attempts per its frozen early-stop rule and is closed as a **negative result**. GPU disabled/0 CU; paid direct API 0 calls/$0.

## Completed this cycle (measured, CPU-only + isolated OpenCode Go; 0 GPU CU; 0 paid API)
- **G19-ALT-001 (frozen baseline / preregistration)**: 24 frozen protocol scenes (12 single / 12 duo; 8 paired format scenes + 16 held-out, seed 20261223, SHA-256 `bc04ba93f59d445b332e9071f5e16463dd83531dc1c046f77a68a2ae52005e15`). Frozen same-scene baseline: FMT_pipe 6/8 strict, FMT_json_full 6/8 strict.
- **G19-ALT-002 (actual DeepSeek pilot, 8 serial isolated OpenCode Go calls)**: P0_plain_lines vs P1_labeled_lines, one attempt per row, no retries. After first 8 attempts (4 paired scenes x P0/P1) early-stop guard triggered: empty_output 3 + timeout 0 + contamination/meta_leak 1 = **4/8 = 50.0% >= 50%**, so **remaining 40 rows were NOT run** (`stopped_early=true`). Strict successes 4/8 overall (P0 2/4, P1 2/4). Outcomes: strict_success 4, parse_failure 0, timeout 0, empty_output 3, contamination/meta_leak 1, hit_cap 0, other 0.
- **G19-ALT-003 (frozen gate)**: **FAIL** — early-stop triggered; pilot incomplete 8/48; paired strict fail-closed P0 2/8, P1 2/8 (only 4/8 paired scenes attempted, missing rows fail closed) vs required >=7/8; overall failure guard 4/8 = 0.50 not < 0.50; proxy guard failed (screen 0.50<0.70, user 0.3333/0.6667<0.95, banter 60.0<67.5, single 85.0<87.5 or None, P1 tokens/valid line 27.14>25.56; P0 10.8 pass); incremental replay partial pass on strict rows only. **Decision: stop prompt-only format iteration, preserve negative result.** Details `PROTOCOL_PILOT_REPORT.md`, `results/protocol_pilot_results.json`, `results/protocol_pilot_rows.csv`.
- **Measured pilot tokens (all 8 attempts incl. failures/empty outputs)**: input 12,489 + output 244 + reasoning 4,761 = **17,494**; cache_read 46,848 (separate); rows 8 (new DeepSeek rows including retries: 161 + 8 = 169; A7.2 tokens 389,326 + 17,494 = 406,820).
- **Wall time (T3/OpenCode CLI, harness-inclusive — NOT direct API latency/TTFT)**: all 8 attempts P50 18,412.44 ms, P95 30,431.82 ms; strict-only n=4 P50 16,748.49 ms, P95 20,422.01 ms.
- Prior same-stage measured artifacts preserved: failure root cause/contract, user priority, formats, single/banter, GPU T4 control-model study (0.08 CU), API cost simulation, human blind UI (0 ratings), direct-API dry-run adapter (0 paid calls), Android host-JVM candidate (0 device E2E).

## Budget (canonical parent ledgers unchanged; workflow owns canonical updates)
- GPU cumulative 30.4 / 80 CU (remaining 49.6; reserve >=30; balance 240.67 CU); A7.2 added 0.00 CU this cycle; GPU disabled.
- Research tokens 9,121,182 / 1,000,000,000 (remaining 990,878,818); A7.2 added 406,820 total (this pilot added 17,494 measured incl. failures/empty outputs).
- Paid API 0 calls/$0; additional CU purchase false; main merge false.

## Unverified / gated
- Direct DeepSeek API TTFT/full/usage/cache/cost and 2-3s target: **UNVERIFIED / BLOCKED** (0 calls/$0; separate approval required).
- Human blind evaluation: **NOT RUN** (0 ratings; 60-pair prep UI exists with duplicate/reuse audit caveat). Independent non-DeepSeek judge: **NOT RUN** (0 ratings).
- Android device/emulator E2E, PSD/T3ExpressionBridge regression: **UNVERIFIED**.
- OpenCode Go/DeepSeek training use: **HELD** pending terms; A6 commentary data: **HELD** pending rights.
- T3/OpenCode wall time is not direct API latency; proxies are deterministic heuristics not human ratings.

## Next allowed work (separately gated only)
Human-evaluation package repair/ratings; independent non-DeepSeek judge; owner-approved direct-API latency/cost measurement; Android real-device E2E. No further prompt-only format iteration after the failed preregistered gate.

## Main artifacts
`PROTOCOL_PILOT_PREREGISTRATION.md`, `PROTOCOL_PILOT_REPORT.md`, `data/deepseek_protocol.jsonl`, `results/protocol_pilot_results.json`, `results/protocol_pilot_rows.csv`, `RESEARCH_STATE.json`, `PROGRESS.md`, `FINAL_REPORT.md`, plus prior A7.2 reports and `state/`.

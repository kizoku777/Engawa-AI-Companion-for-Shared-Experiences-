# DIRECT_API_PREREG — Stage A7.2 separately gated direct DeepSeek API protocol (A7-DIRECT-API-PREREG-001)

- Status: **FROZEN PREREGISTERED / NOT EXECUTED**. Paid API: **0 calls / $0**. No network client exists in the harness; live transport is hard-blocked.
- Mock dry-run: 324 mock requests through `MockTransport`; **paid_api_calls=0**, **paid_api_usd=0**; labeled `MOCK_ONLY_NOT_LIVE_EVIDENCE`.
- T3/OpenCode wall time is **never** used as direct DeepSeek API latency.

## 1. G18 target definitions carried forward

| target | definition |
|---|---|
| first meaningful complete utterance | P50 ≤ 1000 ms |
| all complete utterances | P95 ≤ 3000 ms (aim ≤ 2000 ms) |
| normal utterance display gap | 150–600 ms |
| user interrupt processing | ≤ 100 ms |
| format strict success | ≥ 99.5% (all attempts) |
| quality gates | no contamination/meta-leak, no filler/forced closure, screen grounded ≥85% strict-conditional, user reply ≥60% strict-conditional, duo both speakers ≥95% strict-conditional |

## 2. Reduced matrix (324 requests)

| phase | requests | notes |
|---|---:|---|
| core_custom | 96 | prefix_cache=False |
| format_compare | 96 | prefix_cache=False |
| alt_methods | 48 | prefix_cache=False |
| cap_exploration | 36 | prefix_cache=False |
| prefix_cache | 48 | prefix_cache=True |

- Scenes: 24 balanced single/duo (12+12) drawn deterministically from the 100 Stage A7 scenes; scene ids frozen in `results/direct_api_protocol.json`.
- Methods: primary ['D', 'G']; alternatives ['H', 'E'].
- Formats: custom first (`custom_a7_json`), comparison ['json_min', 'ndjson'].
- Caps: primary [64, 96]; bounded exploration [24, 48, 128].
- Settings: streaming, non-thinking, prefix/cache where provider supports; max_retries=1; timeout 3000 ms; provider cache hit/miss recorded from usage (never assumed).
- Timing fields separated: request-start → TTFT → first meaningful complete utterance → all complete utterances → parse → display; interrupt ack; timeout; truncation; filler/forced closure; retries; cancellations; usage; cache hit/miss; cost.

## 3. Cost model and planning estimate (NOT billed)

- Official DeepSeek Flash pricing snapshot 2026-12-23 (USD per 1M tokens): off-peak hit $0.003 / miss $0.15 / output $0.6; peak hit $0.006 / miss $0.3 / output $1.2; FX 165 JPY/USD. Verify at approval time.
- Formula: `cost_usd = hit/1e6*price_hit + (input-hit)/1e6*price_miss + output/1e6*price_out`; reasoning-token billing treatment recorded separately as a sensitivity.
- Stage A7 measured per-row token means used only for planning: input 1368.6, output 113.6, reasoning 315.5.

| cache-hit assumption / tier | planning estimate USD (324 requests) |
|---|---:|
| hit_0pct_off_peak | $0.088597 |
| hit_0pct_peak | $0.177195 |
| hit_50pct_off_peak | $0.056006 |
| hit_50pct_peak | $0.112011 |
| hit_90pct_off_peak | $0.029932 |
| hit_90pct_peak | $0.059864 |

- Proposed approval envelope: max_calls **373**, max_usd **$1.00**; requires separate approval file with `approved=true`, `approver`, `approved_at`, `max_calls`, `max_usd`.
- No approval file exists (only `approval/PAID_API_APPROVAL.example.json` with `approved=false`). Paid API remains **0 calls / $0**.

## 4. Mock-only dry-run branch coverage (NOT live evidence)

- Mock requests: 324; mock transport calls (incl. retries): 326; paid calls: 0; paid USD: 0.0.
- Injected mock outcomes: {'strict_success': 316, 'parse_failure': 1, 'timeout': 1, 'empty_output': 1, 'contamination/meta_leak': 1, 'hit_cap': 1, 'filler_forced_closure': 1, 'cancelled': 1, 'other': 1}.
- Mock timing split (ms): TTFT P50/P95 150.0/150.0; first meaningful P50/P95 360.0/360.0; all complete P50/P95 820.0/820.0; display-last P50/P95 1062.012/1062.03.
- Mock cache status counts: {'partial': 66, 'miss': 258}; mock cost (off-peak, not billed): $0.073642.
- Mock target checks: {'first_meaningful_utterance_p50_ms_le_1000': True, 'all_utterances_complete_p95_ms_le_3000': True, 'all_utterances_complete_p95_ms_aim_le_2000': True, 'normal_utterance_gap_within_150_600ms': True, 'interrupt_ack_all_le_100ms': False, 'interrupt_ack_p95_le_100ms': True, 'format_strict_success_rate_ge_0_995': False, 'no_contamination_meta_leak': False, 'no_filler_forced_closure': False, 'screen_grounded_rate_given_strict_ge_0_85': False, 'user_reply_rate_given_strict_ge_0_60': True, 'duo_both_speakers_rate_given_strict_ge_0_95': False}. Mock `all_targets_met=False` is **not** a live result and never an achievement claim.
- Branches mock-tested by unit tests: success fast, success cache-hit, slow first-meaningful, slow full, timeout, empty output, parse failure, contamination/meta-leak, truncated/hit-cap, filler/forced closure, retry→success, retry exhausted, cancelled, late interrupt ack, user-priority miss, approval gate, live-transport hard block.

## 5. Execution gate

- `run_benchmark(live=True)` returns `BLOCKED_PAID_API` without approval and `BLOCKED_LIVE_TRANSPORT_NOT_IMPLEMENTED` even with a fake approval; it never makes a network call.
- A later implementation cycle must add the approved live transport and budget guard before any paid call. Until then: **0 calls / $0**.

## 6. Reproduction

```powershell
python -X utf8 research/multi-character-dialogue/stage_a7_2/scripts/direct_api_prereg_a7_2.py --write-dry-run
python -X utf8 -m unittest discover -s research/multi-character-dialogue/stage_a7_2/scripts -p "test_direct_api_a7_2.py" -v
```

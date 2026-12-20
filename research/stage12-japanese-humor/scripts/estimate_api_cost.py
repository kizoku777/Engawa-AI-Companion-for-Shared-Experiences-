#!/usr/bin/env python3
"""Offline API cost estimation for DeepSeek inline (A) vs extra-call (B) humor generation.

Uses the documented DeepSeek price table from spontaneous-speech-gate/evaluation/api_cost_report.json.
No paid API calls are made or implied.
"""
from __future__ import annotations

import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT.parents[1] / "spontaneous-speech-gate" / "evaluation" / "api_cost_report.json"
if not SRC.exists():
    SRC = ROOT.parents[1] / "spontaneous-speech-gate" / "evaluation" / "api_cost_report.json"
PRICES = {
    "peak": {"hit": 0.006, "miss": 0.30, "out": 1.20},
    "off_peak": {"hit": 0.003, "miss": 0.15, "out": 0.60},
}
JPY = 150.0


def cost(inp, out, hit_rate, period):
    p = PRICES[period]
    hit = inp * hit_rate
    miss = inp * (1.0 - hit_rate)
    return (hit * p["hit"] + miss * p["miss"] + out * p["out"]) / 1e6


def main():
    # Token assumptions (conservative ranges; real tokenizer unverified)
    A_in, A_out = 250.0, 35.0        # incremental tokens on an existing SPEAK call
    B_in, B_out = 525.0, 60.0        # extra separate humor call
    hit = 0.8214                     # existing bridge_short profile cache-hit assumption
    res = {
        "schema": "engawa-stage12-api-cost-estimate-v1",
        "warning": "Offline estimates only. Actual paid API calls: 0 ($0). Real provider billing/tokenizer/cache hit rate unverified.",
        "price_table_source": "spontaneous-speech-gate/evaluation/api_cost_report.json (ApiUsage.java deepseek-flash table, checked 2026-12-16)",
        "price_table_usd_per_million": PRICES,
        "jpy_per_usd_provisional": JPY,
        "assumptions": {
            "A_inline_incremental_input_tokens": [180, 320], "A_inline_incremental_output_tokens": [20, 50],
            "A_used_value": [A_in, A_out],
            "B_extra_call_input_tokens": [400, 650], "B_extra_call_output_tokens": [40, 80],
            "B_used_value": [B_in, B_out], "cache_hit_rate_assumption": hit,
            "note": "A adds tokens to an existing SPEAK call; B is an additional call per humor opportunity. Numbers below are per-call and illustrative volumes, not real traffic.",
        },
        "per_call_usd": {
            "A_inline_peak": round(cost(A_in, A_out, 0.0, "peak"), 8), "A_inline_off_peak": round(cost(A_in, A_out, 0.0, "off_peak"), 8),
            "A_inline_extra_note": "incremental user payload is treated as cache-miss tokens",
            "B_extra_call_peak_82pct_hit": round(cost(B_in, B_out, hit, "peak"), 8),
            "B_extra_call_off_peak_82pct_hit": round(cost(B_in, B_out, hit, "off_peak"), 8),
            "B_extra_call_peak_no_cache": round(cost(B_in, B_out, 0.0, "peak"), 8),
            "B_extra_call_off_peak_no_cache": round(cost(B_in, B_out, 0.0, "off_peak"), 8),
        },
        "illustrative_daily": [],
    }
    for calls in (1000, 10000, 100000):
        row = {"gated_speak_calls_per_day": calls}
        for period in ("peak", "off_peak"):
            a = cost(A_in, A_out, 0.0, period)
            b = cost(B_in, B_out, hit, period)
            row[period] = {
                "A_inline_extra_usd_all_calls": round(calls * a, 4),
                "B_extra_call_usd_25pct_calls": round(calls * 0.25 * b, 4),
                "B_extra_call_usd_all_calls": round(calls * b, 4),
                "A_inline_extra_jpy_all_calls": round(calls * a * JPY, 2),
                "B_extra_jpy_25pct_calls": round(calls * 0.25 * b * JPY, 2),
            }
        res["illustrative_daily"].append(row)
    # Apply to existing gate benchmark call counts (synthetic)
    benches = {"legacy_24h_virtual_calls": 12178, "distilled_24h_virtual_calls": 2051,
               "independent_2500_events_distilled_calls": 607}
    res["synthetic_benchmarks"] = {}
    for k, calls in benches.items():
        res["synthetic_benchmarks"][k] = {
            "calls": calls,
            "A_inline_extra_peak_usd": round(calls * cost(A_in, A_out, 0.0, "peak"), 4),
            "B_25pct_extra_peak_usd": round(calls * 0.25 * cost(B_in, B_out, hit, "peak"), 4),
            "B_all_extra_peak_usd": round(calls * cost(B_in, B_out, hit, "peak"), 4),
            "existing_bridge_short_profile_peak_usd_reference": round(calls * 0.00016074, 4),
        }
    out = ROOT / "results" / "api_cost_estimate.json"
    out.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(res["per_call_usd"], indent=2))
    print(json.dumps(res["synthetic_benchmarks"], indent=2))


if __name__ == "__main__":
    main()

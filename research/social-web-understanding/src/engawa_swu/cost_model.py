"""API_COST_REPORT computation: zero real API calls; published prices + measured replay mock tokens."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# Published list prices fetched 2026-12-20 from https://api-docs.deepseek.com/quick_start/pricing.md
PRICES = {
    "deepseek-flash": {
        "input_cache_hit_offpeak": 0.003, "input_cache_hit_peak": 0.006,
        "input_cache_miss_offpeak": 0.15, "input_cache_miss_peak": 0.30,
        "output_offpeak": 0.60, "output_peak": 1.20,
    },
    "deepseek-v4-pro": {
        "input_cache_hit_offpeak": 0.022, "input_cache_hit_peak": 0.044,
        "input_cache_miss_offpeak": 0.66, "input_cache_miss_peak": 1.32,
        "output_offpeak": 1.98, "output_peak": 3.96,
    },
}
FX_JPY_PER_USD = 161.5  # Frankfurter/ECB 2026-12-18 snapshot
BUDGET_JPY = 500.0
HOURS_PER_MONTH = 60.0
OBSERVED_REPLAY_MINUTES = 40.0  # 4 domains x 10 min


def scenario_cost(input_mtok: float, output_mtok: float, price: dict, peak: bool) -> dict:
    pin = price["input_cache_miss_peak" if peak else "input_cache_miss_offpeak"]
    pout = price["output_peak" if peak else "output_offpeak"]
    usd = input_mtok * pin + output_mtok * pout
    return {"input_mtok": input_mtok, "output_mtok": output_mtok, "usd": usd, "jpy": usd * FX_JPY_PER_USD}


def main():
    replay_path = ROOT / "results" / "replay_results.json"
    replay = json.loads(replay_path.read_text(encoding="utf-8")) if replay_path.exists() else None
    e = (replay or {}).get("aggregate", {}).get("E", {}) if replay else {}
    sim_calls_obs = int(e.get("sim_cloud_calls_total", 0))
    sim_tokens_obs = int(e.get("sim_cloud_tokens_total", 0))
    scale = HOURS_PER_MONTH * 60.0 / OBSERVED_REPLAY_MINUTES  # 40 min observed -> 3600 min/month = x90
    # split heuristic: assume input 72% / output 28% of measured mock tokens (conservative rounding)
    in_tok_obs = sim_tokens_obs * 0.72
    out_tok_obs = sim_tokens_obs * 0.28
    scenarios = []

    def add(name: str, calls_per_hour: float, input_tokens_per_call: float, output_tokens_per_call: float, basis: str):
        calls_m = calls_per_hour * HOURS_PER_MONTH
        in_m = calls_m * input_tokens_per_call / 1e6
        out_m = calls_m * output_tokens_per_call / 1e6
        row = {"scenario": name, "calls_per_hour": calls_per_hour, "calls_per_month": calls_m,
               "input_tokens_per_call": input_tokens_per_call, "output_tokens_per_call": output_tokens_per_call, "basis": basis}
        for model, price in PRICES.items():
            row[model] = {
                "peak": scenario_cost(in_m, out_m, price, True),
                "offpeak": scenario_cost(in_m, out_m, price, False),
            }
        scenarios.append(row)

    # 1) Measured replay mock coordinator rate (Text-only, sanitized; 0 real API calls)
    if sim_calls_obs:
        calls_per_hour = sim_calls_obs / (OBSERVED_REPLAY_MINUTES / 60.0)
        in_pc = (in_tok_obs / sim_calls_obs) if sim_calls_obs else 0
        out_pc = (out_tok_obs / sim_calls_obs) if sim_calls_obs else 0
        add("E_measured_replay_mock (scaled x90 to 60h)", calls_per_hour, in_pc, out_pc,
            f"observed over 40 min replay: {sim_calls_obs} mock calls, {sim_tokens_obs} estimated tokens; 0 real calls")
    # 2) Conservative capped policy: max 1 request / 15 s (240/h), input 120 tok, output 48 tok
    add("capped_policy_240ph_in120_out48", 240, 120, 48, "1 request / 15 s cap; sanitized text-only summaries")
    # 3) Stress: 1 request / 6 s (600/h), input 240, output 80
    add("stress_600ph_in240_out80", 600, 240, 80, "every-6s worst-case stress with larger context")
    # 4) Naive per 10s frame upload: 360/h, input 600 (OCR text), output 120
    add("naive_per_frame_360ph_in600_out120", 360, 600, 120, "naive every-frame upload (not the design; for comparison)")
    # 5) Daily budget guard example: 2 hours/day with capped 240/h
    out = {
        "schema": "engawa_swu_api_cost_v1",
        "real_api_calls_executed": 0,
        "api_usage": "No DeepSeek or other paid API was called. Method E cloud coordinator is a deterministic local mock.",
        "pricing_source": "https://api-docs.deepseek.com/quick_start/pricing.md (fetched 2026-12-20; prices per 1M tokens)",
        "pricing_models": {"deepseek-flash": "DeepSeek-V4.1-Flash-1214", "deepseek-v4-pro": "DeepSeek-V4-Pro-0813"},
        "prices_usd_per_mtok": PRICES,
        "assumptions": {
            "fx_jpy_per_usd": FX_JPY_PER_USD, "fx_source": "Frankfurter/ECB 2026-12-18 snapshot",
            "product_usage": "2 hours/day x 30 days = 60 hours/month",
            "token_estimate": "CJK ~1.1 tokens/char, ASCII ~1.3 tokens/word + 18 prompt overhead; input 72% / output 28% split for replay scaling",
            "peak_pricing_used": "peak rates are used as conservative worst case",
            "image_upload": "Not assumed; only sanitized text summaries are uploaded. Raw images/audio would require separate approval and different pricing.",
            "cache_hit": "Not assumed (cache-miss pricing used)",
        },
        "observed_replay": {"observed_minutes": OBSERVED_REPLAY_MINUTES, "sim_calls": sim_calls_obs, "sim_tokens": sim_tokens_obs,
                            "scale_to_60h": scale},
        "scenarios": scenarios,
        "budget_jpy": BUDGET_JPY,
        "acceptance": {},
        "notes": [
            "Cost acceptance is an estimate based on published prices and simulated token estimates, not a provider invoice.",
            "E mock calls are counted every processed frame in replay; this over-counts duplicates relative to an on-device duplicate gate, so the estimate is conservative.",
        ],
    }
    # acceptance for each scenario under deepseek-flash peak
    for row in scenarios:
        jpy = row["deepseek-flash"]["peak"]["jpy"]
        row["within_500_jpy_flash_peak"] = jpy <= BUDGET_JPY
        row["within_500_jpy_flash_offpeak"] = row["deepseek-flash"]["offpeak"]["jpy"] <= BUDGET_JPY
    # choose the design policy = measured replay mock if present else capped policy
    design = scenarios[0] if sim_calls_obs else scenarios[0]
    out["design_policy"] = design["scenario"]
    out["design_monthly_cost"] = {
        "deepseek-flash_peak_jpy": design["deepseek-flash"]["peak"]["jpy"],
        "deepseek-flash_offpeak_jpy": design["deepseek-flash"]["offpeak"]["jpy"],
        "deepseek-v4-pro_peak_jpy": design["deepseek-v4-pro"]["peak"]["jpy"],
    }
    out["acceptance"] = {
        "monthly_60h_cost_jpy_flash_peak": out["design_monthly_cost"]["deepseek-flash_peak_jpy"],
        "target_jpy": BUDGET_JPY,
        "passes": out["design_monthly_cost"]["deepseek-flash_peak_jpy"] <= BUDGET_JPY,
        "real_api_unverified": True,
    }
    (ROOT / "results" / "api_cost.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"design": out["design_policy"], "cost": out["design_monthly_cost"], "passes": out["acceptance"]["passes"]}, ensure_ascii=False, indent=1))
    for row in scenarios:
        print(row["scenario"], "flash peak JPY", round(row["deepseek-flash"]["peak"]["jpy"], 1), "offpeak", round(row["deepseek-flash"]["offpeak"]["jpy"], 1), "pro peak", round(row["deepseek-v4-pro"]["peak"]["jpy"], 1))


if __name__ == "__main__":
    main()

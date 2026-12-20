#!/usr/bin/env python3
"""Phase 8: DeepSeek collaboration API cost scenarios (price-list based estimate; NO API calls were made).

Pricing source (verified via https://api-docs.deepseek.com/quick_start/pricing on 2026-12-20 JST):
  DeepSeek-V4.1-Flash-1214 (`deepseek-flash`), per 1M tokens:
    input cache hit : off-peak $0.003  / peak $0.006
    input cache miss: off-peak $0.15   / peak $0.30
    output          : off-peak $0.60   / peak $1.20
  Vision supported. Off-peak = all hours except 01:00-04:00 and 06:00-10:00 UTC Mon-Fri (excluding holidays).
Assumptions (clearly labeled): FX 1 USD = 150 JPY; image tokens 1,000 per screenshot (vision tokenizer estimate, not
measured); static system prefix 900 tokens with variable cache hit rate; output tokens per call 150 (text) / 180 (vision).
Outputs: results/api_cost_scenarios.json
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FX = 150.0  # JPY per USD (assumption)
PRICES = {
    "offpeak": {"hit": 0.003, "miss": 0.15, "out": 0.60},
    "peak": {"hit": 0.006, "miss": 0.30, "out": 1.20},
}


def call_cost(period, cached_prefix=900, new_text_in=300, img_tokens=0, out_tokens=150, prefix_cache_hit=0.8):
    p = PRICES[period]
    hit_tok = cached_prefix * prefix_cache_hit
    miss_tok = cached_prefix * (1 - prefix_cache_hit) + new_text_in + img_tokens
    c = (hit_tok * p["hit"] + miss_tok * p["miss"] + out_tokens * p["out"]) / 1e6
    return c


def scenario(name, text_per_hr, img1_per_hr, img3_per_hr, hours_per_day=2.0, days=30):
    rows = {}
    for period in ("offpeak", "peak", "blend_70_30"):
        if period == "blend_70_30":
            c_text = 0.7 * call_cost("offpeak") + 0.3 * call_cost("peak")
            c_i1 = 0.7 * call_cost("offpeak", img_tokens=1000, out_tokens=180) + 0.3 * call_cost("peak", img_tokens=1000, out_tokens=180)
            c_i3 = 0.7 * call_cost("offpeak", img_tokens=3000, out_tokens=260) + 0.3 * call_cost("peak", img_tokens=3000, out_tokens=260)
        else:
            c_text = call_cost(period)
            c_i1 = call_cost(period, img_tokens=1000, out_tokens=180)
            c_i3 = call_cost(period, img_tokens=3000, out_tokens=260)
        n_text = text_per_hr * hours_per_day * days
        n_i1 = img1_per_hr * hours_per_day * days
        n_i3 = img3_per_hr * hours_per_day * days
        usd = n_text * c_text + n_i1 * c_i1 + n_i3 * c_i3
        rows[period] = {"usd_per_month": round(usd, 4), "jpy_per_month": round(usd * FX, 1),
                        "calls_per_month": {"text": int(n_text), "image1": int(n_i1), "image3": int(n_i3)},
                        "usd_per_call": {"text": round(c_text, 6), "image1": round(c_i1, 6), "image3": round(c_i3, 6)}}
    # no-cache-hit sensitivity (blend)
    c_text = 0.7 * call_cost("offpeak", prefix_cache_hit=0.0) + 0.3 * call_cost("peak", prefix_cache_hit=0.0)
    c_i1 = 0.7 * call_cost("offpeak", img_tokens=1000, out_tokens=180, prefix_cache_hit=0.0) + 0.3 * call_cost("peak", img_tokens=1000, out_tokens=180, prefix_cache_hit=0.0)
    c_i3 = 0.7 * call_cost("offpeak", img_tokens=3000, out_tokens=260, prefix_cache_hit=0.0) + 0.3 * call_cost("peak", img_tokens=3000, out_tokens=260, prefix_cache_hit=0.0)
    usd_nc = (text_per_hr * hours_per_day * days * c_text + img1_per_hr * hours_per_day * days * c_i1 + img3_per_hr * hours_per_day * days * c_i3)
    return {"name": name, "usage_per_hour": {"text_calls": text_per_hr, "single_image_calls": img1_per_hr, "multi_image_3_calls": img3_per_hr},
            "hours_per_day": hours_per_day, "days": days, "by_period": rows,
            "no_cache_hit_sensitivity": {"usd_per_month": round(usd_nc, 4), "jpy_per_month": round(usd_nc * FX, 1)}}


def main():
    sc = [
        scenario("light_6text_1img_per_hour", 6, 1, 0),
        scenario("moderate_10text_3img_per_hour", 10, 3, 0),
        scenario("heavy_20text_6img_1multi3_per_hour", 20, 6, 1),
        scenario("text_only_20_per_hour", 20, 0, 0),
    ]
    out = {"schema": "engawa-sweb-api-cost-v1", "fx_jpy_per_usd_assumption": FX,
           "pricing_source": "https://api-docs.deepseek.com/quick_start/pricing (fetched 2026-12-20 JST)",
           "model": "deepseek-flash (DeepSeek-V4.1-Flash-1214); vision supported",
           "prices_usd_per_1m_tokens": PRICES,
           "assumptions": {"cached_system_prefix_tokens": 900, "prefix_cache_hit_rate": 0.8, "new_text_input_tokens": 300,
                           "image_tokens_per_screenshot_estimate": 1000, "output_tokens_text": 150,
                           "output_tokens_vision": 180, "output_tokens_multi3": 260,
                           "daily_hours": 2.0, "days": 30, "api_calls_made_actual": 0},
           "budget_jpy_per_month": 500, "budget_usd_per_month_at_fx": round(500 / FX, 3),
           "scenarios": sc}
    # max text calls/month within 500 JPY if only text calls (blend, with cache hit)
    c_text = 0.7 * call_cost("offpeak") + 0.3 * call_cost("peak")
    out["max_text_only_calls_per_month_within_500jpy"] = int((500 / FX) / c_text)
    (ROOT / "results" / "api_cost_scenarios.json").parent.mkdir(exist_ok=True)
    (ROOT / "results" / "api_cost_scenarios.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for s in sc:
        b = s["by_period"]["blend_70_30"]
        print(f"{s['name']:36s} blend: ${b['usd_per_month']}/mo  {b['jpy_per_month']} JPY  no-cache: {s['no_cache_hit_sensitivity']['jpy_per_month']} JPY")
    print("max text-only calls within 500 JPY:", out["max_text_only_calls_per_month_within_500jpy"])


if __name__ == "__main__":
    main()

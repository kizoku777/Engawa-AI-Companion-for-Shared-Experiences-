"""Phase 9 API cost estimate for real-screen consultation policy (0 paid API calls)."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"
FX = 161.5
PRICES = {
    "deepseek-flash": {"in_peak": 0.30, "in_off": 0.15, "out_peak": 1.20, "out_off": 0.60, "vision": True},
    "deepseek-v4-pro": {"in_peak": 1.32, "in_off": 0.66, "out_peak": 3.96, "out_off": 1.98, "vision": False},
}
HOURS = 60.0


def cost(calls, image_share, text_in=300, out=120, image_tok=1024, model="deepseek-flash"):
    img_calls = calls * image_share
    img_in = img_calls * image_tok
    text_in_tok = calls * text_in
    out_tok = calls * out
    total_in = img_in + text_in_tok
    p = PRICES[model]
    def usd(rate_in, rate_out):
        return (total_in / 1e6) * rate_in + (out_tok / 1e6) * rate_out
    return {"calls": calls, "image_calls": int(round(img_calls)), "input_tokens": int(round(total_in)),
            "output_tokens": int(round(out_tok)), "usd_peak": usd(p["in_peak"], p["out_peak"]),
            "jpy_peak": usd(p["in_peak"], p["out_peak"]) * FX,
            "usd_off": usd(p["in_off"], p["out_off"]), "jpy_off": usd(p["in_off"], p["out_off"]) * FX}


def main():
    exp = json.loads((RES / "real_experience.json").read_text(encoding="utf-8"))
    tot_calls = 0; img_calls = 0; text_calls = 0; total_sec = 0; tokens_policy = 0
    for cat, v in exp["domains"].items():
        e = v["stats"]["E"]
        tot_calls += e["deepseek_consult_decisions"]
        img_calls += e["decision_3_one_image"] + e["decision_4_multi_image"]
        text_calls += e["decision_2_text"]
        total_sec += v["duration_s"]
        tokens_policy += e["consult_tokens_est_total"]
    mins = total_sec / 60.0
    scale = (HOURS * 60.0) / mins
    calls_month = tot_calls * scale
    image_share = img_calls / max(1, tot_calls)
    rows = []
    rows.append({"scenario": "E_real_replay_policy (scaled to 60h)", "calls_per_hour": tot_calls / (mins / 60.0),
                 **cost(calls_month, image_share), "basis": f"measured simulated policy over {total_sec}s real-screen timeline: {tot_calls} consultations ({text_calls} text, {img_calls} image); scale x{scale:.2f}"})
    for name, cph, share in [("cap_120ph_1_per_30s", 120, image_share), ("cap_240ph_1_per_15s", 240, image_share),
                             ("stress_600ph_1_per_6s", 600, image_share), ("naive_360ph_every_10s", 360, 0.5)]:
        rows.append({"scenario": name, "calls_per_hour": cph, **cost(cph * HOURS, share), "basis": f"cap/stress assumption image share {share:.2%}; text_in 300, out 120, image 1024 tok max (DeepSeek vision guide)"})
    for r in rows:
        r["within_500_flash_peak"] = r["jpy_peak"] <= 500.0
        r["within_500_flash_offpeak"] = r["jpy_off"] <= 500.0
        r["contributions_usd"] = {"text_input": r["input_tokens"] * 0.0}  # placeholder not used
    out = {
        "schema": "engawa_s2_api_cost_v1", "real_api_calls": 0,
        "pricing_source": "https://api-docs.deepseek.com/quick_start/pricing.md and /guides/vision.md fetched 2026-12-20",
        "assumptions": {
            "fx_jpy_per_usd": FX, "fx_source": "Frankfurter/ECB snapshot 2026-12-18",
            "monthly_usage": "60 hours = 2h/day x 30 days",
            "prices_usd_per_mtok": PRICES,
            "text_input_tokens_per_consult": 300, "output_tokens_per_consult": 120,
            "image_tokens_per_image": 1024, "image_token_note": "DeepSeek Vision guide: images resized, upper bound 1024 image tokens per image; low detail 512x512; exact token count depends on dimensions.",
            "cache_assumption": "no cache hits assumed (cache-miss prices, conservative)",
            "peak_hours_note": "official peak = 01:00-04:00 and 06:00-10:00 UTC Mon-Fri excluding Chinese holidays; off-peak is half price",
            "no_vision_for_v4_pro": "DeepSeek pricing table lists Vision only for deepseek-flash; v4-pro image consults not assumed possible.",
        },
        "observed_real_screen_policy": {"timeline_seconds": total_sec, "consultations": tot_calls, "text_consults": text_calls,
                                        "image_consults": img_calls, "policy_token_estimate": tokens_policy,
                                        "scale_to_60h": scale, "calls_per_hour": tot_calls / (mins / 60.0)},
        "scenarios": rows,
        "previous_stage1_comparison": {
            "stage1_E_measured_scaled_flash_peak_jpy": 323.6, "stage1_high_load_scaled_flash_peak_jpy": 976.8,
            "analysis": f"Stage1 counted mock calls per processed frame (528/40min = 792/h equivalent) leading to 323.6 JPY; its stress scenario (600/h, larger tokens) was 976.8 JPY. Stage2 gates consultations to uncertain/other/oversized cases ({tot_calls / (mins / 60.0):.2f}/h in the 55-minute real-screen timeline, image share {image_share:.1%}), cutting calls ~{792.0 / (tot_calls / (mins / 60.0)):.0f}x vs Stage1; scenario cost is {rows[0]['jpy_peak']:.1f} JPY peak. At the observed image share, a 120/h cap costs {rows[1]['jpy_peak']:.1f} JPY peak (within 500 JPY) while 240/h costs {rows[2]['jpy_peak']:.1f} JPY (fails), so hard cap <=120/h with suppression at high load is required. If image share rises toward 20%, re-check the cap.",
        },
        "recommended_guard": {"model": "deepseek-flash only (Vision-capable); no v4-pro", "max_calls_per_hour": 120,
                              "max_image_share": 0.2, "max_text_input_tokens": 300, "max_output_tokens": 120,
                              "monthly_hard_cap_jpy": 500, "warn_threshold_jpy": 400, "daily_soft_cap_jpy": 16.6,
                              "no_raw_video_or_audio_upload": True, "no_upload_when_privacy_or_budget_blocks": True,
                              "suppression": "if projected month cost > 400 JPY or queue/backpressure high: downgrade image consults to text-only, then device-only/silent; never exceed 500 JPY"},
        "limitations": ["No real DeepSeek API call or billing was measured; prices/FX can change; image token count is approximate.",
                        f"The real-screen consultation frequency ({tot_calls / (mins / 60.0):.2f}/h) comes from a 55-minute simulated timeline of real static screens, not a live 60-hour session; image share was {image_share:.1%} under the real-screen E policy.",
                        "Latency/quality of DeepSeek flash on these consults is unverified; public teacher outputs are not a substitute for DeepSeek."],
    }
    (RES / "api_cost_real.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"observed": out["observed_real_screen_policy"], "scenarios": [{k: (round(v, 2) if isinstance(v, float) else v) for k, v in r.items() if k in ("scenario", "calls_per_hour", "jpy_peak", "jpy_off", "within_500_flash_peak")} for r in rows]}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()

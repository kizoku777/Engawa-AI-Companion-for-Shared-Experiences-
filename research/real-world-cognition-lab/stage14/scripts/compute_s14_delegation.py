#!/usr/bin/env python3
"""Stage 14 Phase 4: DeepSeek division-of-labor model: routing policy, token/latency/cost estimates under 60h/month & <=500 JPY.

NO paid API calls. Prices are official list prices (DeepSeek V4.1-Flash-1214; fetched 2026-12-20 JST) with FX 1 USD=150 JPY assumption.
Local latency is measured (heuristic headline selection over cached OCR lines, ms/line-set); cloud latency is an explicit assumption (not measured).
Outputs results/s14_delegation_cost.json
"""
from __future__ import annotations

import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import s14_features as F  # noqa: E402

FX = 150.0
PRICES = {"offpeak": {"hit": 0.003, "miss": 0.15, "out": 0.60}, "peak": {"hit": 0.006, "miss": 0.30, "out": 1.20}}
DATA = json.loads((ROOT / "data" / "s14_dataset_manifest.json").read_text(encoding="utf-8"))


def measure_local_latency():
    """Measured local CPU latency: heuristic heading pick on cached OCR lines (proxy for on-device layout rule)."""
    lats = []
    for p in DATA["web"]:
        if not p.get("screenshot_ok"):
            continue
        jid = ("web__" if p["origin"] == "prior_b38293d" else "s14web__") + p["id"]
        rec = F.ocr_load(jid)
        if not rec or rec.get("error"):
            continue
        lines = F.ocr_lines_norm(rec)
        if not lines:
            continue
        t0 = time.perf_counter()
        for _ in range(20):
            F.heading_heuristic(lines, 824.0, 1830.0)
        lats.append((time.perf_counter() - t0) / 20 * 1000.0)
    return {"n_pages": len(lats), "heading_rule_ms_mean": round(statistics.mean(lats), 3) if lats else None,
            "heading_rule_ms_p95": round(sorted(lats)[int(0.95 * (len(lats) - 1))], 3) if lats else None}


def call_cost(period, cached_prefix=900, new_text_in=250, img_tokens=0, out_tokens=160, hit_rate=0.8):
    p = PRICES[period]
    hit = cached_prefix * hit_rate; miss = cached_prefix * (1 - hit_rate) + new_text_in + img_tokens
    return (hit * p["hit"] + miss * p["miss"] + out_tokens * p["out"]) / 1e6


def main():
    local = measure_local_latency()
    # teacher latency proxies from eval files (measured on T4)
    tlat = {}
    for f in sorted((ROOT / "results").glob("s14_teacher_eval_*.json")):
        ev = json.loads(f.read_text(encoding="utf-8")); tag = ev.get("tag")
        per_task = {}
        for t in ("web_structure", "sns_structure", "yt_thumbnail", "yt_attribution"):
            pass
        tlat[tag] = {"n_valid": ev.get("n_valid")}
    # cloud latency assumptions (ESTIMATES; not measured)
    cloud_lat = {"text_only_s": [1.5, 3.0], "image1_s": [4.0, 8.0], "multi_image_s": [8.0, 15.0], "note": "ASSUMPTION ranges; no paid API calls were made"}
    # cost per call profiles (blend offpeak 70% / peak 30%)
    profiles = {
        "text_only": {"cached_prefix": 900, "new_text_in": 250, "img_tokens": 0, "out_tokens": 160},
        "image1": {"cached_prefix": 900, "new_text_in": 180, "img_tokens": 1000, "out_tokens": 180},
        "multi_image3": {"cached_prefix": 900, "new_text_in": 220, "img_tokens": 3000, "out_tokens": 260},
    }
    unit = {}
    for nm, pr in profiles.items():
        c_off = call_cost("offpeak", **pr); c_pk = call_cost("peak", **pr); c_bl = 0.7 * c_off + 0.3 * c_pk
        c_nc = 0.7 * call_cost("offpeak", hit_rate=0.0, **pr) + 0.3 * call_cost("peak", hit_rate=0.0, **pr)
        unit[nm] = {"usd_per_call_blend_with_80pct_cache": round(c_bl, 6), "jpy_per_call_blend": round(c_bl * FX, 4),
                    "jpy_per_call_no_cache": round(c_nc * FX, 4)}
    # routing policy: expected local vs delegated share measured / designed
    # Measured evidence: tesseract OCR+layout headline hit on eval_web 0.08 / eval_unknown 0.20; prior 2B teacher headline hit 0.30 / 0.33;
    # => low-confidence cases (local headline miss) are the natural delegation set. Estimate delegation share from prior 2B comparison:
    #   if local hit = 0.08..0.20 and teacher hit = 0.30..0.33 => local can skip delegation only on confident hits; use explicit scenario shares.
    scenarios = []
    for name, text_per_hr, img1_per_hr, img3_per_hr, notes in [
        ("local_first_light_delegation", 2.0, 0.5, 0.0, "few ambiguous/important screens delegated to text (2/h) or 1 screenshot (0.5/h)"),
        ("moderate_delegation", 6.0, 2.0, 0.0, "text 6/h + single image 2/h"),
        ("heavy_delegation", 12.0, 4.0, 0.5, "text 12/h + single image 4/h + 3-image 0.5/h"),
        ("text_only_20_per_hour", 20.0, 0.0, 0.0, "no images sent (OCR text only)"),
    ]:
        hrs = 2.0 * 30.0  # 60 h/month
        usd = (text_per_hr * unit["text_only"]["usd_per_call_blend_with_80pct_cache"] + img1_per_hr * unit["image1"]["usd_per_call_blend_with_80pct_cache"] + img3_per_hr * unit["multi_image3"]["usd_per_call_blend_with_80pct_cache"]) * hrs
        scenarios.append({"name": name, "per_hour": {"text": text_per_hr, "image1": img1_per_hr, "multi_image3": img3_per_hr},
                          "per_month_calls": {"text": int(text_per_hr * hrs), "image1": int(img1_per_hr * hrs), "multi_image3": int(img3_per_hr * hrs)},
                          "usd_per_month": round(usd, 4), "jpy_per_month": round(usd * FX, 1), "within_500jpy": usd * FX <= 500, "notes": notes})
    # max text-only calls/month within 500 JPY
    max_text_calls = int((500 / FX) / unit["text_only"]["usd_per_call_blend_with_80pct_cache"])
    max_img_calls = int((500 / FX) / unit["image1"]["usd_per_call_blend_with_80pct_cache"])
    out = {"schema": "engawa-s14-delegation-cost-v1", "api_calls_made": 0, "fx_jpy_per_usd_assumption": FX,
           "pricing_source": "https://api-docs.deepseek.com/quick_start/pricing (fetched 2026-12-20 JST); model deepseek-flash (V4.1-Flash-1214)",
           "prices_usd_per_1m_tokens": PRICES, "local_latency_measured": local, "cloud_latency_assumptions": cloud_lat,
           "unit_costs": unit, "scenarios_60h_per_month": scenarios,
           "max_calls_within_500jpy_with_80pct_cache": {"text_only_per_month": max_text_calls, "single_image_per_month": max_img_calls},
           "routing_policy": {
               "local_only": ["screen structure (OCR lines + layout rules + tiny models)", "headline selection when confidence high", "dedupe (SimHash/MinHash on extracted body text)", "memory retrieval (BM25 + reranker)", "prompt-injection quarantine", "cache-hit-heavy routine updates"],
               "delegate_text_to_deepseek": ["low local confidence / unknown site type", "contradiction with memory or between sources", "open-ended reflection or humor generation", "multi-source synthesis / explanation"],
               "delegate_image1_to_deepseek": ["local OCR unreadable or headline/attribution miss", "meme/diagram/chart interpretation", "ambiguous layout requiring visual grounding", "user asks about image content"],
               "delegate_multi_image_to_deepseek": ["temporal video/scrolling understanding where frames differ semantically", "complex visual comparison across screens"],
               "silent_no_send": ["boring/repeated content", "user focused/serious/distressed", "rejected/deleted topics", "budget exhausted or unconsented"]},
           "note": "costs are list-price based estimates, not billed amounts. Local latency measured for heading rule only; cloud latency is assumed."}
    (ROOT / "results" / "s14_delegation_cost.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("local", local)
    for s in scenarios:
        print(f"{s['name']:30s} {s['jpy_per_month']:7.1f} JPY/mo (within500={s['within_500jpy']})")
    print("max text calls/mo within 500:", max_text_calls, "max image calls/mo:", max_img_calls)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""A4-E2-API-01: fixed Pilot-1 direct-API manifest and GATED runner (dry-run by default).

DEFAULT MODE = dry-run plan only: checks budget feasibility, writes manifest, 0 paid calls.
Real paid execution requires ALL of:
  --execute-approved-pilot1
  env ENGAWA_PILOT1_APPROVED=I_UNDERSTAND_PAID_API_MAX_10JPY
  env DEEPSEEK_API_KEY
  current UTC time is off-peak (or --allow-peak explicitly for plan inspection only; live refuses peak)
No paid API call is made in this cycle (owner approval absent).
"""
from __future__ import annotations
import argparse
import datetime
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = ROOT / "data"
OUT = ROOT / "results" / "a4_e2"
sys.path.insert(0, str(HERE))
import a72_core as C
import prompts_a72 as P
import direct_api_adapter as D

BUDGET_JPY = 10.0
FORMATS = [("custom", "pipe", "FMT_pipe"), ("ndjson", "ndjson", "FMT_ndjson"), ("json_full", "json_full", "FMT_json_full")]
CAPS = [48, 96]


def build_manifest():
    scs = C.load_scenarios(str(DATA / "scenarios_a72_format.jsonl"))
    configs = []
    for sid in sorted(scs.keys()):
        sc = scs[sid]
        for fam, parser_fmt, prompt_method in FORMATS:
            for cap in CAPS:
                configs.append({"scenario_id": sid, "mode": sc["mode"], "genre": sc["genre"],
                                "format_family": fam, "parser_format": parser_fmt,
                                "prompt_method": prompt_method, "cap": cap})
    # conservative cost estimate from frozen A7 measured tokens (off-peak cache0 and cache50)
    rows = list(C.load_a7_unique_rows().values())
    avg_in = sum(int((r.get("tokens") or {}).get("input") or 0) for r in rows) / max(1, len(rows))
    avg_out = sum(int((r.get("tokens") or {}).get("output") or 0) + int((r.get("tokens") or {}).get("reasoning") or 0) for r in rows) / max(1, len(rows))
    pricing = D.load_pricing()
    n = len(configs)
    def est(cache_hit_frac, cap_tokens=None):
        out_tok = min(avg_out, cap_tokens) if cap_tokens else avg_out
        usage = {"input_tokens": n * avg_in, "cache_hit_input_tokens": n * avg_in * cache_hit_frac,
                 "cache_miss_input_tokens": n * avg_in * (1 - cache_hit_frac), "output_tokens": n * out_tok}
        usd = D.compute_cost_usd(usage, pricing, peak=False)
        return {"usd": round(usd, 6), "jpy_at_150": round(usd * D.JPY_PER_USD_PLANNING, 4),
                "input_tokens_est": int(n * avg_in), "output_tokens_est": int(n * out_tok)}
    worst = est(0.0, cap_tokens=96)
    half = est(0.5, cap_tokens=96)
    manifest = {
        "schema": "engawa-a4-e2-api-01-plan-v1",
        "experiment": "A4-E2-API-01",
        "generated_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "status": "GATED_NOT_EXECUTED_OWNER_APPROVAL_REQUIRED",
        "paid_api_calls": 0, "paid_api_usd": 0.0, "gpu_used": False,
        "approval_required": {
            "owner_approval": True, "budget_cap_jpy": BUDGET_JPY,
            "env_token": "ENGAWA_PILOT1_APPROVED=I_UNDERSTAND_PAID_API_MAX_10JPY",
            "env_key": "DEEPSEEK_API_KEY (not stored in repo)",
            "cli_flag": "--execute-approved-pilot1",
            "off_peak_required": True,
            "kill_switch_file": "results/a4_e2/PILOT1_KILL_SWITCH",
        },
        "design": {
            "scenes": sorted(scs.keys()), "scene_modes": {k: v["mode"] for k, v in scs.items()},
            "formats": [f[0] for f in FORMATS], "caps": CAPS,
            "calls_planned": n, "call_matrix": "8 scenes (4 single, 4 duo) x 3 formats x 2 caps",
            "metrics_target": ["request_start_to_first_token_ms(T3->T4)", "request_start_to_first_complete_utterance_ms(T3->T5)",
                               "request_start_to_all_utterance_ms(T3->T7)", "usage/cache/cost", "strict parse & quality pass rate"],
            "quality_gate": "A4-E2-QUAL-03 human blind + independent non-DeepSeek judge required before acceptability claim",
        },
        "guards": {
            "max_calls": n, "jpy_allocated": BUDGET_JPY, "max_usd": round(BUDGET_JPY / D.JPY_PER_USD_PLANNING, 6),
            "max_tokens_per_request_cap_max": max(CAPS), "timeout_s": 30.0, "retry_max": 1,
            "stop_conditions": ["BudgetExceeded (calls/USD/kill-switch)", "peak UTC window", "missing key",
                                "more than 20% timeouts/API errors in first 10 calls", "usage/billing not recorded"],
        },
        "budget_feasibility": {
            "pricing_source": pricing.get("source_url"), "jpy_per_usd_assumption": D.JPY_PER_USD_PLANNING,
            "measured_a7_avg_input_tokens": round(avg_in, 1), "measured_a7_avg_output_plus_reasoning_tokens": round(avg_out, 1),
            "offpeak_cache0_cap96": worst, "offpeak_cache50_cap96": half,
            "worst_case_within_10jpy": worst["jpy_at_150"] <= BUDGET_JPY,
            "caveat": "Estimates only; live usage/reasoning/cache/billing must be recorded; no claim before live measurement.",
        },
        "configs": configs,
        "execution": "NOT EXECUTED (dry-run only)",
    }
    return manifest, scs, configs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--execute-approved-pilot1", action="store_true")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    manifest, scs, configs = build_manifest()
    if not args.execute_approved_pilot1:
        # dry-run: also verify default adapter refuses paid call
        g = D.BudgetGuard(max_calls=len(configs), jpy_allocated=BUDGET_JPY)
        blocked = False
        try:
            D.DeepSeekDirectAdapter(g, base_url=D.BASE_URL).stream_chat("dry-run")
        except D.PaidApiDisabled:
            blocked = True
        manifest["dry_run_checks"] = {"adapter_dry_run_blocked": blocked, "guard_calls": g.calls,
                                      "guard_max_usd": round(g.max_usd, 6)}
        (OUT / "A4_E2_API_01_PLAN.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("A4_E2_API_01_PLAN", json.dumps({"status": manifest["status"], "calls_planned": len(configs),
                                               "worst_case_jpy": manifest["budget_feasibility"]["offpeak_cache0_cap96"]["jpy_at_150"],
                                               "dry_run_blocked": blocked, "paid_api_calls": 0}, ensure_ascii=False))
        return 0
    # ---- gated live path (never reached without explicit flags) ----
    if os.environ.get("ENGAWA_PILOT1_APPROVED") != "I_UNDERSTAND_PAID_API_MAX_10JPY":
        print("REFUSED: missing ENGAWA_PILOT1_APPROVED approval token"); return 2
    if not os.environ.get("DEEPSEEK_API_KEY"):
        print("REFUSED: missing DEEPSEEK_API_KEY"); return 2
    if D.is_peak_utc():
        print("REFUSED: peak UTC window; off-peak required"); return 2
    kill = OUT / "PILOT1_KILL_SWITCH"
    if kill.exists():
        print("REFUSED: kill switch file present"); return 2
    ledger = OUT / "A4_E2_API_01_LIVE_LEDGER.jsonl"
    g = D.BudgetGuard(max_calls=len(configs), jpy_allocated=BUDGET_JPY, kill_switch_path=str(kill), ledger_path=str(ledger))
    ad = D.DeepSeekDirectAdapter(g, dry_run=False, ledger_path=str(ledger))
    out_path = OUT / "A4_E2_API_01_LIVE_RESULTS.jsonl"
    t_start = datetime.datetime.now(datetime.timezone.utc).isoformat()
    errors = 0
    with out_path.open("w", encoding="utf-8") as fh:
        for i, cfg in enumerate(configs):
            sc = scs[cfg["scenario_id"]]
            prompt = P.build_prompt(sc, cfg["prompt_method"])
            res = ad.stream_chat(prompt, mode=cfg["mode"], fmt=cfg["parser_format"], max_tokens=cfg["cap"], timeout_s=30.0)
            rec = {"call_index": i, "config": cfg, "status": res.status, "ttft_ms": res.ttft_ms,
                   "first_complete_utterance_ms": res.first_complete_utterance_ms, "full_ms": res.full_ms,
                   "usage": {k: v for k, v in res.usage.items() if k != "raw"}, "error": res.error,
                   "request_start_utc": res.request_start_utc, "utterance_lines": res.utterance_lines}
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n"); fh.flush()
            if res.status != "ok":
                errors += 1
            if i == 9 and errors > 2:
                break
            if g.calls >= g.max_calls:
                break
    (OUT / "A4_E2_API_01_GUARD_SNAPSHOT.json").write_text(json.dumps(
        {"started_utc": t_start, "finished_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
         "guard": g.snapshot(), "paid_api_live": True}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("A4_E2_API_01_LIVE_DONE", json.dumps(g.snapshot(), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

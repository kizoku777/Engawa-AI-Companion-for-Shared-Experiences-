#!/usr/bin/env python3
"""Reconcile Stage A8-API direct API tokens/spend into the canonical root TOKEN_USAGE_LEDGER.

Additive and idempotent: preserves all prior stage entries; updates paid_api only with actual
Stage A8-API measured usage (176 calls) and spend; never resets the 1B research token cap.
"""
from __future__ import annotations
import datetime
import json
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE = HERE.parent
ROOT = STAGE.parent


def now_jst():
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat(timespec="seconds")


def main():
    raw = STAGE / "data" / "raw_calls.jsonl"
    rows = [json.loads(l) for l in open(raw, encoding="utf-8") if l.strip()]
    ledger = json.loads((STAGE / "API_BUDGET_LEDGER.json").read_text(encoding="utf-8"))
    inp = sum(int((r.get("usage") or {}).get("input_tokens") or 0) for r in rows)
    comp = sum(int((r.get("usage") or {}).get("completion_tokens") or 0) for r in rows)
    rea = sum(int((r.get("usage") or {}).get("reasoning_tokens") or 0) for r in rows)
    hit = sum(int((r.get("usage") or {}).get("cache_hit_input_tokens") or 0) for r in rows)
    miss = sum(int((r.get("usage") or {}).get("cache_miss_input_tokens") or 0) for r in rows)
    total_tokens = inp + comp
    usd = float(ledger["totals"]["committed_usd"])
    jpy_accounting = float(ledger["totals"]["committed_jpy_accounting"])
    jpy_guard = float(ledger["totals"]["committed_jpy_guard"])
    path = ROOT / "TOKEN_USAGE_LEDGER.json"
    t = json.loads(path.read_text(encoding="utf-8"))
    prev = t.get("stage_a8_api") or {}
    prev_tokens = int(prev.get("total_tokens") or 0)
    delta_tokens = total_tokens - prev_tokens
    t["usage"]["total_measured_tokens"] = int(t["usage"]["total_measured_tokens"]) + delta_tokens
    t["usage"]["remaining_measured_tokens"] = max(0, int(t["budget"]["research_token_cap"]) - int(t["usage"]["total_measured_tokens"]))
    t["paid_api"] = {
        "calls": len(rows),
        "usd_spent": usd,
        "jpy_accounting_estimate": round(jpy_accounting, 4),
        "jpy_guard_conservative": round(jpy_guard, 4),
        "approval": "Stage A8-API only: direct DeepSeek API approved with absolute cap 10 JPY",
        "budget_cap_jpy": 10.0,
        "note": "Measured direct DeepSeek API usage; actual invoice not reconciled; no paid API beyond Stage A8-API.",
    }
    t["stage_a8_api"] = {
        "schema": "engawa-a8-direct-api-usage-v1",
        "model": "deepseek-flash (DeepSeek-V4.1-Flash-1214)",
        "direct_api_calls": len(rows),
        "total_tokens": total_tokens,
        "tokens_breakdown": {"input_tokens": inp, "completion_tokens": comp, "reasoning_tokens": rea,
                             "cache_hit_input_tokens": hit, "cache_miss_input_tokens": miss},
        "cost_usd": usd, "cost_jpy_accounting": round(jpy_accounting, 4),
        "cost_jpy_guard_conservative": round(jpy_guard, 4),
        "absolute_cap_jpy": 10.0, "usable_cap_jpy": ledger.get("usable_cap_jpy"),
        "remaining_usable_jpy": round(float(ledger.get("usable_cap_jpy") or 8.5) - float(ledger["totals"]["committed_jpy_guard"]) - float(ledger["totals"]["open_reserved_jpy_guard"]), 4),
        "source_files": ["stage_a8_api/data/raw_calls.jsonl", "stage_a8_api/API_BUDGET_LEDGER.json", "stage_a8_api/REAL_TOKEN_USAGE.csv"],
        "note": "All direct API attempts (including corrected realtime rerun) counted conservatively; API key/balance not stored. DeepSeek outputs held for training use pending terms confirmation.",
    }
    arts = list(t.get("artifacts") or [])
    for a in ["stage_a8_api/API_BUDGET_LEDGER.json", "stage_a8_api/REAL_TOKEN_USAGE.csv",
              "stage_a8_api/DIRECT_API_FINAL_REPORT.md", "stage_a8_api/MONTHLY_COST_SIMULATION.csv"]:
        if a not in arts:
            arts.append(a)
    t["artifacts"] = arts
    t["updated"] = now_jst(); t["updated_jst"] = now_jst()
    tmp = path.with_suffix(path.suffix + f".tmp{os.getpid()}")
    tmp.write_text(json.dumps(t, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    print("A8_RECONCILE_DONE", json.dumps({"total_tokens_added_delta": delta_tokens, "stage_a8_api_total_tokens": total_tokens,
                                          "paid_api_calls": len(rows), "usd": usd, "jpy": jpy_accounting,
                                          "ledger_total_tokens": t["usage"]["total_measured_tokens"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()

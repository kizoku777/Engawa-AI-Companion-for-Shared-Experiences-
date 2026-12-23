#!/usr/bin/env python3
"""Analyze actual one-retry experiment on 16 previously failed A7 method-H rows."""
from __future__ import annotations
import json
from pathlib import Path
import a72_core as C

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "results"


def main():
    targets = json.loads((OUT / "retry_targets.json").read_text(encoding="utf-8"))
    scs = C.load_scenarios(str(ROOT / "data" / "scenarios_a72_retry.jsonl"))
    retry_rows = {}
    for r in C.load_jsonl(ROOT / "data" / "deepseek_retry_h.jsonl"):
        if r.get("scenario_id") and r.get("method"):
            retry_rows[(r["scenario_id"], r["method"])] = r
    rows = []
    success = 0; tokens = 0; timeout = 0; empty = 0
    for t in targets:
        r = retry_rows.get((t["scenario_id"], "H"))
        sc = scs.get(t["scenario_id"])
        if not r or not sc:
            rows.append({**t, "retry_found": False})
            continue
        p = C.canonical_parse(r, sc["mode"])
        ok = p["strict_parse"]
        success += 1 if ok else 0
        tokens += int((r.get("tokens") or {}).get("total_accounted") or 0)
        timeout += 1 if r.get("timed_out") else 0
        empty += 1 if not (r.get("assistant_text") or "").strip() else 0
        rows.append({**t, "retry_found": True, "retry_strict_parse": ok, "retry_parse_error": p.get("error") or r.get("parse_error"),
                     "retry_timed_out": bool(r.get("timed_out")), "retry_line_count": p["line_count"],
                     "retry_tokens": int((r.get("tokens") or {}).get("total_accounted") or 0),
                     "retry_wall_ms": r.get("wall_ms"),
                     "retry_texts": [x["text"] for x in p["lines"]],
                     "converted_failure_to_success": bool(ok)})
    out = {
        "schema": "engawa-a72-retry-analysis-v1",
        "n_targets": len(targets), "n_retried_found": sum(1 for x in rows if x.get("retry_found")),
        "success_count": success, "success_rate": round(success / max(1, len(targets)), 4),
        "timeouts": timeout, "empty_outputs": empty, "tokens_spent_on_retry": tokens,
        "converted_rows": [x["scenario_id"] for x in rows if x.get("converted_failure_to_success")],
        "rows": rows,
        "note": "Actual one retry of the same H prompt on 16 previously strict-failed scenarios; T3/OpenCode Go usage, not direct API; retry spend counted in token ledger.",
    }
    (OUT / "retry_analysis.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("A72_RETRY_ANALYSIS_DONE", json.dumps({k: out[k] for k in ["n_targets", "success_count", "success_rate", "timeouts", "empty_outputs", "tokens_spent_on_retry", "converted_rows"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()

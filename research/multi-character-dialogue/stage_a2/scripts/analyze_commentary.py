#!/usr/bin/env python3
"""Aggregate commentary experiment logs (virtual/rendered/realtime) into report tables."""
from __future__ import annotations
import argparse, json
from collections import defaultdict
from pathlib import Path
import numpy as np


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results-dir", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    rd = Path(args.results_dir); out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    report = {}
    # virtual ideal
    for name in ("commentary_virtual", "commentary_rendered"):
        sm = rd / f"{name}.summary.json"; jl = rd / f"{name}.jsonl"
        if not sm.exists(): continue
        d = json.loads(sm.read_text(encoding="utf-8"))
        runs = d.get("runs", [])
        # post-process lookahead_stream: D speculative lines (event==1) should only display on cache hit; recompute comment-level metrics if jsonl present
        comments = []
        if jl.exists():
            for l in open(jl, encoding="utf-8"):
                if l.strip():
                    try: comments.append(json.loads(l))
                    except Exception: pass
        by_scheme = defaultdict(list)
        for r in runs: by_scheme[r["scheme"]].append(r)
        table = {}
        for scheme, rs in by_scheme.items():
            agg = {"runs": len(rs), "virtual_minutes_total": round(sum(x["virtual_minutes"] for x in rs), 1),
                   "n_events_total": sum(x["n_events"] for x in rs), "teacher_calls_total": sum(x["n_works_teacher_calls"] for x in rs),
                   "tokens_in_total": sum(x["tokens_in"] for x in rs), "tokens_out_total": sum(x["tokens_out"] for x in rs),
                   "teacher_seconds_total": round(sum(x["teacher_seconds"] for x in rs), 1),
                   "mean_parse_work_rate": round(float(np.mean([x["parse_work_rate"] for x in rs])), 4),
                   "mean_simulated_reaction_p50_s": round(float(np.mean([x["simulated_reaction_p50_s"] for x in rs])), 3),
                   "mean_simulated_reaction_p95_s": round(float(np.mean([x["simulated_reaction_p95_s"] for x in rs])), 3),
                   "mean_stale_rate": round(float(np.mean([x["stale_rate"] for x in rs])), 4),
                   "mean_screen_consistency_keyword_proxy": round(float(np.mean([x["screen_consistency_keyword_proxy"] for x in rs])), 4),
                   "lookahead_cache_hits_total": sum(x.get("lookahead_cache_hits", 0) for x in rs),
                   "student_suppressed_comments_total": sum(x.get("student_suppressed_comments", 0) for x in rs),
                   "perceived_event_match_rate": round(float(np.mean([x.get("perceived_event_match_rate", 1.0) for x in rs])), 4),
                   "ocr_mean_conf": round(float(np.mean([x.get("ocr_mean_conf", 1.0) for x in rs])), 4),
                   "api_proxy_yen_total_20min_runs": round(sum(x["api_proxy_yen"] for x in rs), 4),
                   "api_proxy_yen_per_virtual_hour": round(sum(x["api_proxy_yen"] for x in rs) / max(1e-9, sum(x["virtual_minutes"] for x in rs) / 60.0), 4),
                   "n_comments_total": sum(x["n_comments"] for x in rs)}
            # recompute from jsonl if available
            cs = [c for c in comments if c.get("scheme") == scheme]
            if cs:
                # drop speculative non-cache-hit comments for lookahead_stream (they should not be displayed)
                if scheme == "lookahead_stream":
                    cs_disp = [c for c in cs if not (c.get("event") == 1 and not c.get("cache_hit"))]
                else:
                    cs_disp = cs
                agg["n_comments_displayed_recomputed"] = len(cs_disp)
                # per 20min-run stale recompute using event times unavailable here; keep run-level summary as primary
                agg["comments_with_cache_hit"] = sum(1 for c in cs_disp if c.get("cache_hit"))
                agg["avg_timing_ms"] = round(float(np.mean([c.get("timing_ms", 250) for c in cs_disp])), 1) if cs_disp else None
            table[scheme] = agg
        report[name] = {"summary_meta": {k: d.get(k) for k in ("mode", "condition", "virtual_hours_total")}, "by_scheme": table}
    # realtime
    sm = rd / "commentary_realtime.summary.json"
    if sm.exists():
        report["commentary_realtime"] = json.loads(sm.read_text(encoding="utf-8"))
    (out / "commentary_analysis.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2)[:2500])


if __name__ == "__main__":
    main()

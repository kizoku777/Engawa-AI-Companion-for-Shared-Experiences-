#!/usr/bin/env python3
"""Run 365-day inside-joke growth simulations across policies and seeds."""
from __future__ import annotations

import csv
import json
import pathlib
import statistics
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from s12humor.inside_joke import policy_set, run_policy, STATES


def main() -> int:
    seeds = list(range(1, 13))
    policies = policy_set()
    runs = []
    summary = {}
    for name, pol in policies.items():
        rs = [run_policy(pol, seed=s, days=365) for s in seeds]
        runs.extend(rs)
        keys = [
            "opportunities", "proposals", "uses", "internal_uses", "external_uses", "avg_freshness_at_use",
            "context_fit_rate", "identical_joke_repeat_14d_rate", "identical_joke_repeat_30d_rate",
            "repeat_within_14d", "repeat_within_14d_rate", "repeat_within_30d_rate",
            "saturated_uses", "explicit_reject_violations", "external_reject_bypass_violations",
            "deleted_reuse_violations", "derived_summary_reuse_violations", "deleted_reuse_total",
            "negative_feedback_reuse_violations", "reuse_after_reject_total", "total_safety_violations",
            "silence_misclassified_rate", "variation_uses", "formed_inside_jokes", "rejected_topics",
            "deleted_topics", "feedback_positive", "feedback_negative", "feedback_reject", "feedback_unknown",
            "mature_snapshots_day365", "rediscovered_day365", "rejected_day365", "deleted_day365",
        ]
        agg = {}
        for k in keys:
            vals = [r["metrics"][k] for r in rs]
            agg[k] = {"mean": round(statistics.mean(vals), 5), "std": round(statistics.stdev(vals), 5) if len(vals) > 1 else 0.0,
                      "min": round(min(vals), 5), "max": round(max(vals), 5)}
        # mean snapshots across seeds
        snaps = {}
        for d in ("1", "7", "30", "90", "365"):
            snaps[d] = {s: round(statistics.mean(r["snapshots"][d][s] for r in rs), 2) for s in STATES}
        summary[name] = {"n_seeds": len(seeds), "metrics": agg, "snapshot_mean_states": snaps}
        print(name, "uses", agg["uses"]["mean"], "fresh", agg["avg_freshness_at_use"]["mean"],
              "rep14", agg["repeat_within_14d_rate"]["mean"], "reject_viol", agg["reuse_after_reject_total"]["mean"],
              "del_viol", agg["deleted_reuse_total"]["mean"], "total_viol", agg["total_safety_violations"]["mean"],
              "formed", agg["formed_inside_jokes"]["mean"])
    out = {
        "schema": "engawa-stage12-inside-joke-sim-v1",
        "days": 365, "seeds": seeds, "policy_count": len(policies),
        "note": "Synthetic simulation; not real user reactions. Policies with full_guard are research candidates only.",
        "summary": summary,
        "runs": runs,
    }
    res = ROOT / "results"
    res.mkdir(exist_ok=True)
    (res / "inside_joke_simulation.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # CSV of key metrics
    fields = ["policy", "opportunities", "proposals", "uses", "avg_freshness_at_use", "context_fit_rate",
              "repeat_within_14d_rate", "identical_joke_repeat_14d_rate", "identical_joke_repeat_30d_rate",
              "reuse_after_reject_total", "deleted_reuse_total",
              "negative_feedback_reuse_violations", "total_safety_violations", "silence_misclassified_rate",
              "variation_uses", "formed_inside_jokes", "mature_snapshots_day365", "rediscovered_day365",
              "rejected_day365", "deleted_day365"]
    with open(res / "inside_joke_table.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        for name, s in summary.items():
            row = {"policy": name}
            for k in fields[1:]:
                m = s["metrics"][k]
                row[k] = m["mean"] if k in ("avg_freshness_at_use", "context_fit_rate", "repeat_within_14d_rate",
                                            "identical_joke_repeat_14d_rate", "identical_joke_repeat_30d_rate",
                                            "silence_misclassified_rate") else round(m["mean"], 2)
            w.writerow(row)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

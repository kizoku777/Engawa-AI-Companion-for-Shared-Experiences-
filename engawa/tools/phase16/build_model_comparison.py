#!/usr/bin/env python3
"""Regenerate MODEL_COMPARISON.csv from the frozen synthetic retention simulation JSON."""
from __future__ import annotations
import csv, json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "phase16_evidence" / "retention_simulation_results.json"
OUT = ROOT / "MODEL_COMPARISON.csv"
POLICIES = ["CURRENT", "LRU", "FIXED_TTL", "ADAPTIVE", "HIERARCHICAL"]
DECISION = {
    "CURRENT": "not_adopted (unbounded growth; baseline only)",
    "LRU": "not_adopted (important recall collapses at 365/1095d)",
    "FIXED_TTL": "not_adopted (archives old important memories)",
    "ADAPTIVE": "adopted_default_for_explicit_retention_maintenance",
    "HIERARCHICAL": "adopted_optional_when_hard_active_capacity_required",
}

def mean(rows, key):
    return sum(float(r.get(key, 0)) for r in rows) / len(rows) if rows else 0.0

def main():
    data = json.loads(EVIDENCE.read_text(encoding="utf-8"))
    agg = defaultdict(lambda: defaultdict(list))
    for row in data["rows"]:
        agg[row["policy"]][int(row["days"])].append(row)
    fields = ["policy", "horizon_days", "seeds", "important_recall_at_10", "medium_recall",
              "noise_retention", "old_noise_retention", "active_end_mean", "max_active_mean",
              "derived_digests_mean", "pinned_loss", "resurrections", "deleted_active",
              "storage_bytes_estimate_mean", "decision"]
    with OUT.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for policy in POLICIES:
            for days in sorted(agg[policy]):
                rows = agg[policy][days]
                w.writerow({
                    "policy": policy, "horizon_days": days, "seeds": len(rows),
                    "important_recall_at_10": round(mean(rows, "important_recall_at_10"), 4),
                    "medium_recall": round(mean(rows, "medium_recall"), 4),
                    "noise_retention": round(mean(rows, "noise_retention"), 4),
                    "old_noise_retention": round(mean(rows, "old_noise_retention"), 4),
                    "active_end_mean": round(mean(rows, "active_end"), 2),
                    "max_active_mean": round(mean(rows, "max_active"), 2),
                    "derived_digests_mean": round(mean(rows, "derived_digests"), 2),
                    "pinned_loss": round(mean(rows, "pinned_loss"), 4),
                    "resurrections": round(mean(rows, "resurrections"), 4),
                    "deleted_active": round(mean(rows, "deleted_active"), 4),
                    "storage_bytes_estimate_mean": round(mean(rows, "storage_bytes_estimate"), 1),
                    "decision": DECISION[policy],
                })
    print(f"wrote {OUT} rows={sum(len(v) for v in agg.values())}")

if __name__ == "__main__":
    main()

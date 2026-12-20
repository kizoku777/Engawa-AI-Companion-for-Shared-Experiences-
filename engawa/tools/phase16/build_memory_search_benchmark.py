#!/usr/bin/env python3
"""Regenerate MEMORY_SEARCH_BENCHMARK.csv from Phase 16 on-device benchmark JSON evidence."""
from __future__ import annotations
import csv, json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVID = ROOT / "phase16_evidence"
OUT = ROOT / "MEMORY_SEARCH_BENCHMARK.csv"

def main():
    rows = {}
    for name in ("memory_search_benchmark_1k_10k.json", "memory_search_benchmark_100k.json",
                 "memory_search_benchmark_300k.json"):
        p = EVID / name
        if not p.exists():
            continue
        data = json.loads(p.read_text(encoding="utf-8"))
        post = {str(k).replace("postcheck_", ""): v for k, v in data.get("meta", {}).items()
                if str(k).startswith("postcheck_")}
        for row in data.get("rows", []):
            scale = str(row["scale"])
            pc = post.get(scale, {})
            row = dict(row)
            row["unknown_abstained"] = pc.get("unknown_abstained", "")
            row["deleted_resurrections"] = pc.get("deleted_resurrections", "")
            row["db_bytes"] = pc.get("db_bytes", row.get("db_bytes", ""))
            row["java_heap_used_mb"] = pc.get("java_heap_used_mb", "")
            row["status"] = "measured"
            key = (scale, row["method"])
            rows[key] = row
    fields = ["method", "scale", "queries", "passes", "recall_at_10", "p50_ms", "p95_ms", "p99_ms",
              "max_ms", "build_ms", "index_build_ms", "db_bytes", "doc_count", "candidate_limit",
              "unknown_abstained", "deleted_resurrections", "java_heap_used_mb", "status", "notes"]
    def sort_key(r):
        order = {"A_stage3_narrative_recall_cap5000": 0, "B_legacy_store_related_rows500": 1,
                 "C_sqlite_like_scan": 2, "D_sqlite_postings_lexical": 3,
                 "E_sqlite_postings_filtered_lexical": 4, "F_sqlite_postings_filtered_reranked": 5}
        return (int(r["scale"]), order.get(r["method"], 99))
    with OUT.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in sorted(rows.values(), key=sort_key):
            w.writerow(r)
    print(f"wrote {OUT} rows={len(rows)}")

if __name__ == "__main__":
    main()

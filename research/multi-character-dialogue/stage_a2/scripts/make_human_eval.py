#!/usr/bin/env python3
"""Create a blind human-scoring sample sheet (scores intentionally empty; human GT not collected)."""
from __future__ import annotations
import argparse, csv, json, random
from pathlib import Path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--n", type=int, default=40)
    args = ap.parse_args()
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    rows = []
    for split in ("dev",):  # never use sealed test for human sample leakage of test exposure
        p = Path(args.data_dir) / f"{split}.jsonl"
        if p.exists(): rows.extend(json.loads(l) for l in open(p, encoding="utf-8") if l.strip())
    rng = random.Random(20261222)
    good = [r for r in rows if r["is_good"]]; bad = [r for r in rows if not r["is_good"]]
    rng.shuffle(good); rng.shuffle(bad)
    pick = good[: args.n // 2] + bad[: args.n - args.n // 2]
    rng.shuffle(pick)
    sheet = out / "human_scoring_sheet.csv"
    with open(sheet, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["sample_id", "scenario", "context_world", "context_event", "dialogue",
                    "naturalness_1to5", "banter_fun_1to5", "context_fit_1to5", "persona_consistency_1to5", "memory_use_1to5", "overall_1to5", "comments"])
        for i, r in enumerate(pick):
            ctx = r["context"]
            w.writerow([f"H{i+1:03d}", ctx.get("scenario"), ctx.get("world"), ctx.get("event"), r["dialogue_text"],
                        "", "", "", "", "", "", ""])
    key = [{"sample_id": f"H{i+1:03d}", "id": r["id"], "condition": r["condition"], "bad_style": r.get("bad_style"), "is_good": r["is_good"]}
           for i, r in enumerate(pick)]
    (out / "human_scoring_key.json").write_text(json.dumps({"note": "Unfilled human evaluation; scores in CSV are blank. This key must not be shown to raters.", "samples": key}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("HUMAN_SHEET", sheet, "n", len(pick))


if __name__ == "__main__":
    main()

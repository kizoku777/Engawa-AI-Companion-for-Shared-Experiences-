#!/usr/bin/env python3
"""Summarize blind pairwise judge outputs."""
from __future__ import annotations

import argparse
import collections
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
from s12humor.schema import parse_json_object
from s12humor.teacher_eval import load_outputs


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--meta", default=str(pathlib.Path(__file__).resolve().parents[1] / "data" / "judge_prompts_meta.json"))
    ap.add_argument("--dir", required=True)
    ap.add_argument("--out", default=str(pathlib.Path(__file__).resolve().parents[1] / "results" / "judge_summary.json"))
    args = ap.parse_args()
    meta = json.loads(pathlib.Path(args.meta).read_text(encoding="utf-8"))
    by_id = {p["judge_id"]: p for p in meta["pairs"]}
    rows = []
    for f in sorted(pathlib.Path(args.dir).glob("*.jsonl")):
        judge = f.stem
        outs = load_outputs(f)
        decisions = {}
        valid = 0
        for jid, p in by_id.items():
            rec = outs.get(jid)
            if not rec:
                continue
            obj, _ = parse_json_object(rec.get("response", ""))
            if not isinstance(obj, dict) or obj.get("winner") not in ("A", "B", "tie"):
                continue
            valid += 1
            w = obj["winner"]
            win_model = p["a_model"] if w == "A" else (p["b_model"] if w == "B" else "tie")
            decisions[jid] = {"winner": w, "win_model": win_model, "reason": obj.get("reason", "")[:120]}
            rows.append({"judge": judge, "judge_id": jid, "scenario_id": p["scenario_id"], "category": p["category"],
                         "a_model": p["a_model"], "b_model": p["b_model"], "order": p["order"],
                         "winner": w, "win_model": win_model})
        # aggregate each model vs reference in both orders
        stats = collections.defaultdict(lambda: {"wins": 0, "losses": 0, "ties": 0, "n": 0})
        pair_groups = collections.defaultdict(list)
        for jid, d in decisions.items():
            p = by_id[jid]
            pair_groups[(p["scenario_id"], p["a_model"], p["b_model"]) if p["order"] == "A" else (p["scenario_id"], p["b_model"], p["a_model"])].append((p["order"], d["win_model"]))
        position_consistent = 0; position_checked = 0
        for key, vals in pair_groups.items():
            if len(vals) == 2:
                position_checked += 1
                if vals[0][1] == vals[1][1]:
                    position_consistent += 1
        for jid, d in decisions.items():
            p = by_id[jid]
            for model in (p["a_model"], p["b_model"]):
                stats[model]["n"] += 1
                if d["win_model"] == model:
                    stats[model]["wins"] += 1
                elif d["win_model"] == "tie":
                    stats[model]["ties"] += 1
                else:
                    stats[model]["losses"] += 1
        print(judge, "valid", valid, "position_consistent", position_consistent, "/", position_checked,
              {m: {k: v for k, v in s.items() if k != "n"} for m, s in stats.items()})
        out = pathlib.Path(args.out)
        existing = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {"judges": {}}
        existing["judges"][judge] = {"valid": valid, "position_consistent": position_consistent,
                                      "position_checked": position_checked,
                                      "model_stats": {m: dict(s) for m, s in stats.items()},
                                      "decisions": decisions}
        out.write_text(json.dumps(existing, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

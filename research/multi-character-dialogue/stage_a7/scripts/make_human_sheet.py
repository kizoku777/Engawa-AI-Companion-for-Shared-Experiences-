#!/usr/bin/env python3
"""Build a blind human evaluation sheet from actual A7 DeepSeek generations.

Methods/scenario ids are shuffled and hidden; key is stored separately.
Scores are left blank. This is a preparation artifact, not human evaluation results.
"""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", nargs="+", default=[str(ROOT / "data" / "deepseek_pilot12.jsonl")])
    ap.add_argument("--scenarios", default=str(ROOT / "data" / "scenarios_a7.jsonl"))
    ap.add_argument("--out-csv", default=str(ROOT / "data" / "human_blind_sheet.csv"))
    ap.add_argument("--out-key", default=str(ROOT / "data" / "human_blind_key.json"))
    ap.add_argument("--n-scenes", type=int, default=12)
    ap.add_argument("--methods", default="A,G,H")
    args = ap.parse_args()
    scs = {r["id"]: r for r in (json.loads(l) for l in open(args.scenarios, encoding="utf-8") if l.strip())}
    latest = {}
    for p in args.raw:
        pp = Path(p)
        if not pp.exists():
            continue
        for l in open(pp, encoding="utf-8"):
            if l.strip():
                try:
                    r = json.loads(l)
                    latest[(r.get("scenario_id"), r.get("method"))] = r
                except Exception:
                    pass
    methods = [m.strip() for m in args.methods.split(",") if m.strip()]
    # Prefer scenes that have at least 2 successful parsed outputs and include both modes.
    pairs = []
    sids = sorted({k[0] for k in latest})
    for sid in sids:
        rows = []
        for m in methods:
            r = latest.get((sid, m))
            if r and r.get("strict_parse") and not r.get("timed_out") and (r.get("parsed_lines") or []):
                rows.append((m, r))
        if len(rows) >= 2:
            pairs.append((sid, rows))
    # balance single/duo
    pairs.sort(key=lambda x: (0 if scs.get(x[0], {}).get("mode") == "single" else 1, x[0]))
    singles = [p for p in pairs if scs.get(p[0], {}).get("mode") == "single"]
    duos = [p for p in pairs if scs.get(p[0], {}).get("mode") == "duo"]
    chosen = []
    while len(chosen) < args.n_scenes and (singles or duos):
        if singles: chosen.append(singles.pop(0))
        if len(chosen) >= args.n_scenes: break
        if duos: chosen.append(duos.pop(0))
    items = []
    for sid, rows in chosen:
        sc = scs[sid]
        for m, r in rows:
            txt = "\n".join(f"{x['speaker']}: {x['text']}" for x in r["parsed_lines"])
            items.append({
                "scenario_id": sid, "method": m, "mode": sc["mode"], "genre": sc["genre"],
                "scene": sc["setting"], "screen_observation": sc["screen"]["observation"],
                "recent_change": sc["screen"]["recent_change"], "user_utterance": sc.get("user_utterance") or "",
                "personas": f"A={sc['persona_a']}" + (f" / B={sc['persona_b']}" if sc.get("persona_b") else ""),
                "dialogue": txt,
            })
    rng = random.Random(20261223)
    rng.shuffle(items)
    key = []
    for i, it in enumerate(items, 1):
        item_id = f"a7_h{i:03d}"
        key.append({"item_id": item_id, "scenario_id": it["scenario_id"], "method": it["method"], "mode": it["mode"], "genre": it["genre"]})
        it["item_id"] = item_id
    cols = ["item_id", "mode", "genre", "scene", "screen_observation", "recent_change", "user_utterance", "personas", "dialogue",
            "natural_20", "banter_or_single_25", "tempo_20", "screen_fit_15", "persona_10", "relationship_memory_10", "total_100", "comments"]
    out = Path(args.out_csv); out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for it in items:
            w.writerow({c: (it.get(c, "") if c in it else "") for c in cols})
    key_doc = {"schema": "engawa-a7-human-blind-key-v1", "seed": 20261223, "n_items": len(items),
               "scoring": {"natural":20, "banter_or_single":25, "tempo":20, "screen_fit":15, "persona":10, "relationship_memory":10, "total":100},
               "note": "Do NOT show this key to raters. Scores blank; human evaluation not yet performed.", "key": key}
    Path(args.out_key).write_text(json.dumps(key_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("HUMAN_SHEET_WRITTEN", out, len(items), "items", args.out_key)


if __name__ == "__main__":
    main()

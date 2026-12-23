#!/usr/bin/env python3
"""Create a blind human-review packet for Stage A7.1 (samples only; scores blank).

No human raters have scored these samples. Method names are hidden in the sheet and
stored only in the separate key file intended for the evaluation coordinator.
"""
from __future__ import annotations
import argparse
import csv
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
STAGE = HERE.parent
ROOT = STAGE.parent
sys.path.insert(0, str(ROOT / "stage_a7" / "scripts"))
import evaluate_a7 as EV  # noqa: E402

SEED = 20261223


def load_jsonl(path: Path):
    out = []
    if not path.exists():
        return out
    for line in path.open(encoding="utf-8"):
        if line.strip():
            try:
                out.append(json.loads(line))
            except Exception:
                pass
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenarios", default=str(ROOT / "stage_a7" / "data" / "scenarios_a7.jsonl"))
    ap.add_argument("--raw", nargs="+", default=[
        str(ROOT / "stage_a7" / "data" / "deepseek_raw.jsonl"),
        str(ROOT / "stage_a7" / "data" / "deepseek_extension.jsonl"),
        str(STAGE / "data" / "deepseek_mr_full.jsonl"),
    ])
    ap.add_argument("--out-dir", default=str(STAGE / "HUMAN_REVIEW"))
    ap.add_argument("--n-single", type=int, default=30)
    ap.add_argument("--n-duo", type=int, default=30)
    args = ap.parse_args()
    out_dir = Path(args.out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    scs = EV.load_scenarios(Path(args.scenarios))
    latest = {}
    for p in args.raw:
        for r in load_jsonl(Path(p)):
            latest[(r.get("scenario_id"), r.get("method"))] = r
    # Candidate methods: integrated / quality-first baselines + compact new methods
    preferred = ["D", "H", "Q", "R", "G", "A"]
    available_methods = sorted({m for (_, m) in latest})
    methods = [m for m in preferred if m in available_methods]
    if not methods:
        raise SystemExit("no rows available")
    rng = random.Random(SEED)
    samples = []
    for mode, want in (("single", args.n_single), ("duo", args.n_duo)):
        pool = []
        for (sid, m), r in sorted(latest.items()):
            sc = scs.get(sid)
            if not sc or sc["mode"] != mode or m not in methods:
                continue
            lines = [x for x in (r.get("parsed_lines") or []) if isinstance(x, dict) and str(x.get("text", "")).strip()]
            if not lines:
                continue  # human review of readable dialogue; parse failures are captured in FAILURE_CASES
            pool.append((sid, m, r, sc, lines))
        # balance across methods: round-robin sample scenes deterministically
        by_m = {}
        for item in pool:
            by_m.setdefault(item[1], []).append(item)
        for m in by_m:
            rng.shuffle(by_m[m])
        chosen = []
        mi = 0
        while len(chosen) < want:
            progressed = False
            for m in methods:
                if len(chosen) >= want:
                    break
                lst = by_m.get(m, [])
                if mi < len(lst):
                    chosen.append(lst[mi]); progressed = True
            if not progressed:
                break
            mi += 1
        rng.shuffle(chosen)
        samples.extend(chosen[:want])
    rng.shuffle(samples)
    rows = []
    key = {"schema": "engawa-a7-1-human-blind-key-v1", "seed": SEED,
           "note": "KEY FILE: do not show to raters. No scores have been collected.", "samples": []}
    for i, (sid, m, r, sc, lines) in enumerate(samples, 1):
        sample_id = f"A71-H{i:03d}"
        rendered = "\n".join(f"{x.get('speaker', '?')}: {x.get('text', '')}" for x in lines)
        rows.append({
            "sample_id": sample_id, "mode": sc["mode"], "genre": sc["genre"],
            "setting": sc.get("setting", ""), "persona_a": sc.get("persona_a", ""),
            "persona_b": sc.get("persona_b", ""), "relationship": json.dumps(sc.get("relationship", {}), ensure_ascii=False),
            "screen_observation": sc.get("screen", {}).get("observation", ""),
            "screen_recent_change": sc.get("screen", {}).get("recent_change", ""),
            "hud": json.dumps(sc.get("screen", {}).get("hud", {}), ensure_ascii=False),
            "history": " / ".join(sc.get("history", []) or []),
            "user_utterance": sc.get("user_utterance") or "",
            "dialogue_text": rendered,
            "rater_id": "", "naturalness_20": "", "banter_or_engagement_25": "",
            "tempo_20": "", "screen_grounding_15": "", "persona_10": "",
            "relationship_memory_10": "", "notes": "", "confidence_1to5": "",
        })
        key["samples"].append({
            "sample_id": sample_id, "scenario_id": sid, "method": m,
            "method_name": r.get("method_name"), "strict_parse": bool(r.get("strict_parse")),
            "model_requested": r.get("model_requested"), "prompt_sha256": r.get("prompt_sha256"),
            "line_count": len(lines), "tokens": r.get("tokens"), "wall_ms": r.get("wall_ms"),
            "texts": [x.get("text", "") for x in lines],
        })
    sheet = out_dir / "blind_sheet_A7_1.csv"
    with open(sheet, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    (out_dir / "blind_key_A7_1.json").write_text(json.dumps(key, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out_dir / "STATUS.json").write_text(json.dumps({
        "schema": "engawa-a7-1-human-review-status-v1",
        "status": "UNVALIDATED_NOT_PERFORMED",
        "samples_created": len(rows),
        "scores_collected": 0,
        "raters": 0,
        "sheet": "HUMAN_REVIEW/blind_sheet_A7_1.csv",
        "key": "HUMAN_REVIEW/blind_key_A7_1.json",
        "methods_included": methods,
        "note": "Scores are blank. Human blind evaluation has NOT been performed; rule/LLM scores are not substitutes.",
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("A71_HUMAN_REVIEW_CREATED", json.dumps({"samples": len(rows), "methods": methods, "sheet": str(sheet)}, ensure_ascii=False))


if __name__ == "__main__":
    main()

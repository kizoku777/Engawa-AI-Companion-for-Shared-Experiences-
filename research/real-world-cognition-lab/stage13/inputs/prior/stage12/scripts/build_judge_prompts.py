#!/usr/bin/env python3
"""Build blind AB/BA judge prompts from teacher compare outputs (model names hidden)."""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import random
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from s12humor.schema import read_jsonl
from s12humor.teacher_eval import load_outputs, normalize_response
from s12humor.prompt import render_judge_user_prompt


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=str(ROOT / "results" / "teacher_compare"))
    ap.add_argument("--prompts", default=str(ROOT / "data" / "teacher_prompts_compare.jsonl"))
    ap.add_argument("--out", default=str(ROOT / "data" / "judge_prompts.jsonl"))
    ap.add_argument("--meta", default=str(ROOT / "data" / "judge_prompts_meta.json"))
    ap.add_argument("--per-category", type=int, default=2)
    ap.add_argument("--reference", default="qwen3_32b")
    args = ap.parse_args()
    rows = {r["id"]: r for r in read_jsonl(ROOT / "data" / "train_scenarios.jsonl")}
    prompts = read_jsonl(args.prompts)
    by_cat = {}
    for p in prompts:
        by_cat.setdefault(p["category"], []).append(p["id"])
    selected = []
    for cat, ids in sorted(by_cat.items()):
        selected.extend(ids[: args.per_category])
    outs_by_model = {}
    d = pathlib.Path(args.dir)
    for f in sorted(d.glob("*.jsonl")):
        outs_by_model[f.stem] = load_outputs(f)
    candidates = {}
    for sid in selected:
        cands = {}
        for model, outs in outs_by_model.items():
            rec = outs.get(sid)
            if not rec:
                continue
            n = normalize_response(rec.get("response", ""))
            if n["valid"] and n["decision"] == "joke" and n["tsukkomi"]:
                cands[model] = n["tsukkomi"]
        candidates[sid] = cands
    available_models = sorted({m for c in candidates.values() for m in c})
    ref = args.reference if args.reference in available_models else (available_models[0] if available_models else None)
    rng = random.Random(20261220)
    out_rows = []
    meta = {"reference": ref, "pairs": [], "models_available": available_models, "per_category": args.per_category}
    if ref:
        for sid in selected:
            cands = candidates[sid]
            if len(cands) < 2:
                continue
            others = [m for m in available_models if m != ref and m in cands]
            ref_text = cands.get(ref)
            if ref_text is None:
                continue
            for other in others:
                other_text = cands[other]
                if other_text.strip() == ref_text.strip():
                    continue
                pair_orders = [("A", ref, other_text, ref_text), ("B", ref, other_text, ref_text)]
                # order 1: A=other, B=ref; order 2: A=ref, B=other
                variants = [
                    ("A", other, ref, other_text, ref_text),
                    ("B", ref, other, ref_text, other_text),
                ]
                for tag, a_model, b_model, a_text, b_text in variants:
                    if tag == "A":
                        a_model, b_model, a_text, b_text = other, ref, other_text, ref_text
                    else:
                        a_model, b_model, a_text, b_text = ref, other, ref_text, other_text
                    jid = f"J-{sid}-{other}__vs__{ref}-{tag}"
                    tmp = {"id": sid, "messages": [{"role": "user", "content": render_judge_user_prompt(rows[sid]["input"], a_text, b_text)}]}
                    out_rows.append({"id": jid, "category": rows[sid]["category"], "kind": "judge", "messages": tmp["messages"]})
                    meta["pairs"].append({"judge_id": jid, "scenario_id": sid, "category": rows[sid]["category"],
                                          "a_model": a_model, "b_model": b_model, "order": tag,
                                          "a_text": a_text, "b_text": b_text})
    pathlib.Path(args.out).write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in out_rows) + "\n", encoding="utf-8")
    pathlib.Path(args.meta).write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("judge prompts", len(out_rows), "reference", ref, "scenarios", len(selected), "models", available_models)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

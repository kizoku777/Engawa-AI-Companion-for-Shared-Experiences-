#!/usr/bin/env python3
"""Export parity vectors for TinyHumorModel.java from an exported JSON model + feature vectors."""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from s12humor.features import featurize
from s12humor.schema import read_jsonl
from s12humor.models import load_exported, predict_from_json


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--out", default=str(ROOT / "android" / "parity_vectors.tsv"))
    ap.add_argument("--limit", type=int, default=12)
    args = ap.parse_args()
    obj = load_exported(pathlib.Path(args.model))
    rows = read_jsonl(ROOT / "data" / "eval_scenarios.jsonl")[: args.limit]
    lines = ["# model\\tfeatures\\tprobs\\tpred_class"]
    for sc in rows:
        x = featurize(sc["input"])
        pred, probs = predict_from_json(obj, x)
        lines.append("\t".join([
            obj["name"], ",".join(format(v, ".12g") for v in x),
            ",".join(format(v, ".9g") for v in probs), str(pred),
        ]))
    pathlib.Path(args.out).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("wrote", args.out, "vectors", len(rows), "model", obj["name"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

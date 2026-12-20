#!/usr/bin/env python3
"""Evaluate nonverbal silent-body humor mapping on frozen eval."""
from __future__ import annotations
import json, pathlib, sys
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from s12humor.schema import read_jsonl
from s12humor.nonverbal import evaluate_nonverbal

def main():
    rows = read_jsonl(ROOT / "data" / "eval_scenarios.jsonl")
    out = evaluate_nonverbal(rows)
    (ROOT / "results" / "nonverbal_evaluation.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out["methods"], ensure_ascii=False, indent=2))
    return 0
if __name__ == "__main__":
    raise SystemExit(main())

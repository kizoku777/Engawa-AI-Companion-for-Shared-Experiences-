#!/usr/bin/env python3
"""Recompute per-item prior Stage 12 baseline decisions on the frozen authored eval split.

Uses only frozen Stage 12 code/data (commit 481528d...) on CPU; no paid API and no new teacher.
Outputs data/baselines/stage12_eval_per_item.json for matched comparisons with Nemotron.
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

RESEARCH_DIR = Path(__file__).resolve().parents[1]
PRIOR = RESEARCH_DIR / "inputs" / "prior" / "stage12"
sys.path.insert(0, str(PRIOR / "src"))

from s12humor.schema import read_jsonl  # noqa: E402
from s12humor.features import featurize  # noqa: E402
from s12humor.baselines import existing_rules_decide, fixed_rules_decide  # noqa: E402
from s12humor.models import StudentModel, train_models, student_decide, rule_plus_mlp_decide  # noqa: E402


def main() -> None:
    eval_rows = read_jsonl(PRIOR / "data" / "eval_scenarios.jsonl")
    train_rows = read_jsonl(PRIOR / "data" / "train_scenarios.jsonl")
    students = train_models(train_rows, hard_labels=None)
    methods = {
        "existing_rules": existing_rules_decide,
        "fixed_rules": fixed_rules_decide,
        "decision_tree": lambda inp, v: student_decide(students["decision_tree"], inp, v),
        "linear": lambda inp, v: student_decide(students["linear"], inp, v),
        "small_mlp": lambda inp, v: student_decide(students["mlp"], inp, v),
        "rules_plus_mlp": lambda inp, v: rule_plus_mlp_decide(students["mlp"], inp, v),
    }
    map4 = {"humor": "joke", "normal": "normal", "support": "normal", "silent_body": "silent", "wait": "silent", "abstain": "refrain"}
    out = {"schema": "engawa_stage12_matched_baselines_v1",
           "source": "frozen Stage 12 commit 481528d code/data; CPU-only deterministic eval",
           "n_eval": len(eval_rows), "methods": {}}
    for name, fn in methods.items():
        rows = []
        body_ok = 0
        for idx, sc in enumerate(eval_rows):
            dec = fn(sc["input"], idx % 4)
            # inspect likely keys; export decision choice + body + text
            choice = dec.get("decision") or dec.get("choice") or dec.get("class")
            # normalize humor classes to 4-class taxonomy expected by Stage 12 paper
            if choice in ("joke", "humor"):
                c4 = "joke"
            elif choice in ("silent", "silent_body", "wait"):
                c4 = "silent"
            elif choice in ("refrain", "abstain", "hold"):
                c4 = "refrain"
            elif choice in ("normal", "support"):
                c4 = "normal"
            else:
                c4 = choice
            gold4 = map4[sc["labels"]["preferred_choice"]]
            body = dec.get("body_id")
            suggested = sc["labels"].get("suggested_body_id")
            ok_body = bool(body and suggested and body == suggested)
            body_ok += int(ok_body)
            rows.append({"item_id": sc["id"], "category": sc["category"], "predicted_raw": choice,
                         "predicted_4class": c4, "expected_4class": gold4, "correct_4class": c4 == gold4,
                         "predicted_body_id": body, "expected_body_id": suggested, "body_correct": ok_body,
                         "decision": {k: dec.get(k) for k in ("decision", "humor_type", "timing", "body_id", "reason")},
                         "error": None})
        acc = sum(r["correct_4class"] for r in rows) / len(rows)
        out["methods"][name] = {"n": len(rows), "decision_accuracy_4class": acc,
                                "body_top1_accuracy": body_ok / len(rows), "rows": rows}
        print(name, "acc4=", round(acc, 4), "body_top1=", round(body_ok / len(rows), 4))
    dst = RESEARCH_DIR / "data" / "baselines"
    dst.mkdir(parents=True, exist_ok=True)
    (dst / "stage12_eval_per_item.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote", dst / "stage12_eval_per_item.json")


if __name__ == "__main__":
    main()

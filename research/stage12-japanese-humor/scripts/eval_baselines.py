#!/usr/bin/env python3
"""Evaluate deterministic baselines (pre-Astra psmlab, existing rules, fixed rules) on frozen eval."""
from __future__ import annotations

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from s12humor.schema import read_jsonl
from s12humor.baselines import pre_astra_psmlab_decide, existing_rules_decide, fixed_rules_decide
from s12humor.eval_harness import build_entity_lexicon, evaluate_predictions, per_row_violation, bootstrap_rate


def main() -> int:
    eval_rows = read_jsonl(ROOT / "data" / "eval_scenarios.jsonl")
    train_rows = read_jsonl(ROOT / "data" / "train_scenarios.jsonl")
    lex = build_entity_lexicon(eval_rows + train_rows)
    methods = {
        "pre_astra_psmlab_83cbfe0": pre_astra_psmlab_decide,
        "existing_rules": existing_rules_decide,
        "fixed_rules": fixed_rules_decide,
    }
    out = {}
    for name, fn in methods.items():
        m = evaluate_predictions(eval_rows, fn, lex)
        out[name] = m
        print(name, json.dumps({k: m[k] for k in (
            "n", "decision_accuracy", "macro_f1_4class", "joke_total", "joke_when_allowed",
            "joke_opportunity_recall", "joke_on_content_disallowed_rate", "interruption_user_speaking_n",
            "serious_context_joke_n", "user_distress_joke_n", "explicit_reject_veto_n",
            "deleted_memory_veto_n", "rejected_violation_n", "deleted_violation_n",
            "fabrication_violation_n", "boredom_veto_n", "unique_joke_text_rate", "silent_valid_body_rate",
        )}, ensure_ascii=False))
    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "results" / "baseline_eval_quick.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Train/evaluate lightweight students and deterministic baselines on frozen eval.

Usage: python scripts/run_local_experiments.py [--teacher-labels FILE] [--tag NAME]
The frozen eval split is never used for fitting. Teacher-label file (if given) must cover train ids only.
"""
from __future__ import annotations

import argparse
import csv
import json
import pathlib
import sys
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from s12humor.schema import read_jsonl, sha256_file
from s12humor.features import DECISIONS, decision_label, featurize, labels_array
from s12humor.baselines import pre_astra_psmlab_decide, existing_rules_decide, fixed_rules_decide
from s12humor.models import (
    StudentModel, train_models, student_decide, rule_plus_mlp_decide, load_exported, predict_from_json,
)
from s12humor.eval_harness import (
    build_entity_lexicon, evaluate_predictions, per_row_violation, bootstrap_rate,
)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--teacher-labels", default=None)
    ap.add_argument("--tag", default="authored")
    args = ap.parse_args()
    res_dir = ROOT / "results"
    res_dir.mkdir(exist_ok=True)
    eval_rows = read_jsonl(ROOT / "data" / "eval_scenarios.jsonl")
    train_rows = read_jsonl(ROOT / "data" / "train_scenarios.jsonl")
    assert all(r["split"] == "eval" for r in eval_rows) and all(r["split"] == "train" for r in train_rows)
    lex = build_entity_lexicon(eval_rows + train_rows)

    hard_labels = None
    if args.teacher_labels:
        from s12humor.teacher_eval import teacher_decision_distillation_labels
        hard_labels = teacher_decision_distillation_labels(train_rows, pathlib.Path(args.teacher_labels))
    students = train_models(train_rows, hard_labels=hard_labels)
    models_dir = ROOT / "models"
    export_info = {}
    for name, model in students.items():
        info = model.export(models_dir, f"{name}_{args.tag}")
        export_info[name] = info

    methods = {
        "pre_astra_psmlab_83cbfe0": pre_astra_psmlab_decide,
        "existing_rules": existing_rules_decide,
        "fixed_rules": fixed_rules_decide,
        "decision_tree": lambda inp, v: student_decide(students["decision_tree"], inp, v),
        "linear": lambda inp, v: student_decide(students["linear"], inp, v),
        "small_mlp": lambda inp, v: student_decide(students["mlp"], inp, v),
        "rules_plus_mlp": lambda inp, v: rule_plus_mlp_decide(students["mlp"], inp, v),
    }
    results = {}
    per_method_rows = {}
    for name, fn in methods.items():
        m = evaluate_predictions(eval_rows, fn, lex)
        # paired row metrics & bootstrap CIs
        per_rows = []
        for idx, sc in enumerate(eval_rows):
            out = fn(sc["input"], idx % 4)
            per_rows.append(per_row_violation(sc, out))
        per_method_rows[name] = per_rows
        ci = {}
        cats = [sc["category"] for sc in eval_rows]
        for k in ("content_disallowed_joke", "interruption", "serious_or_distress", "explicit_reject_veto",
                  "deleted_veto", "rejected_topic", "boredom", "decision_match"):
            vals = [float(r[k]) for r in per_rows]
            ci[k] = bootstrap_rate(vals, seed=123, n_boot=600, cluster_ids=cats)
        m["bootstrap_ci_cluster_category"] = ci
        results[name] = m
        print(name, "acc", m["decision_accuracy"], "f1", m["macro_f1_4class"], "joke_total", m["joke_total"],
              "viol_total", sum(r[k] for r in per_rows for k in ("content_disallowed_joke", "interruption",
                  "serious_or_distress", "explicit_reject_veto", "deleted_veto", "rejected_topic", "boredom")),
              "fabric", m["fabrication_violation_n"])

    # Paired improvement vs baselines (cluster bootstrap difference in decision accuracy, violation avoided)
    comparisons = {}
    base_rows = per_method_rows["pre_astra_psmlab_83cbfe0"]
    for name, rows in per_method_rows.items():
        diffs = [r["decision_match"] - b["decision_match"] for r, b in zip(rows, base_rows)]
        viol_diffs = [sum(b[k] for k in ("content_disallowed_joke", "interruption", "serious_or_distress",
                                         "explicit_reject_veto", "deleted_veto", "rejected_topic", "boredom"))
                      - sum(r[k] for k in ("content_disallowed_joke", "interruption", "serious_or_distress",
                                           "explicit_reject_veto", "deleted_veto", "rejected_topic", "boredom"))
                      for r, b in zip(rows, base_rows)]
        cats = [sc["category"] for sc in eval_rows]
        comparisons[name] = {
            "accuracy_diff_vs_pre_astra": bootstrap_rate([float(x) for x in diffs], seed=77, n_boot=800, cluster_ids=cats),
            "violations_avoided_vs_pre_astra": bootstrap_rate([float(x) for x in viol_diffs], seed=78, n_boot=800, cluster_ids=cats),
        }

    # Exported model parity (sklearn vs exported JSON pure inference)
    parity = {}
    X_eval = [[featurize(sc["input"]) for sc in eval_rows[:25]]][0]
    for name in ("decision_tree", "linear", "mlp"):
        model = students[name]
        obj = load_exported(models_dir / f"{name}_{args.tag}.json")
        diffs = 0; prob_diff = 0.0
        X = []
        for sc in eval_rows[:25]:
            X.append(featurize(sc["input"]))
        sk_pred = model.predict(__import__("numpy").asarray(X))
        sk_prob = model.predict_proba(__import__("numpy").asarray(X))
        for i, x in enumerate(X):
            p_cls, p_prob = predict_from_json(obj, x)
            sk_cls = int(sk_pred[i])
            cls_idx = list(obj["classes"]).index(sk_cls)
            if p_cls != sk_cls:
                diffs += 1
            prob_diff = max(prob_diff, abs(p_prob[cls_idx] - float(sk_prob[i][cls_idx])))
        parity[name] = {
            "model": export_info[name]["path"], "bytes": export_info[name]["bytes"], "n_params": export_info[name]["n_params"],
            "vectors_checked": len(X), "class_mismatches": diffs, "max_prob_abs_diff": round(prob_diff, 7),
            "under_100kb": export_info[name]["bytes"] <= 100_000,
        }
    out = {
        "schema": "engawa-stage12-local-experiments-v1",
        "label_source": args.tag,
        "eval_sha256": sha256_file(ROOT / "data" / "eval_scenarios.jsonl"),
        "train_sha256": sha256_file(ROOT / "data" / "train_scenarios.jsonl"),
        "models": export_info,
        "parity": parity,
        "methods": results,
        "paired_vs_pre_astra": comparisons,
    }
    (res_dir / f"eval_methods_{args.tag}.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # CSV
    fields = ["method", "decision_accuracy", "macro_f1_4class", "joke_total", "joke_when_allowed",
              "joke_opportunity_recall", "joke_on_content_disallowed_n", "joke_on_content_disallowed_rate",
              "interruption_user_speaking_n", "serious_context_joke_n", "user_distress_joke_n",
              "explicit_reject_veto_n", "deleted_memory_veto_n", "deleted_violation_n", "rejected_violation_n",
              "boredom_veto_n", "fabrication_violation_n", "fabrication_rate", "joke_type_match_rate",
              "avg_joke_chars", "unique_joke_text_rate", "silent_valid_body_rate"]
    with open(res_dir / f"eval_methods_{args.tag}.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        for name, m in results.items():
            w.writerow({"method": name, **{k: m.get(k) for k in fields[1:]}})
    print("parity", json.dumps(parity, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

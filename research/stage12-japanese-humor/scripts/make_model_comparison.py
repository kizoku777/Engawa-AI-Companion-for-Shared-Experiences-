#!/usr/bin/env python3
"""Build MODEL_COMPARISON.csv from local method results + teacher summaries (if present)."""
from __future__ import annotations

import csv
import json
import pathlib
import sys
import time
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from s12humor.schema import read_jsonl
from s12humor.baselines import pre_astra_psmlab_decide, existing_rules_decide, fixed_rules_decide
from s12humor.models import StudentModel, train_models, student_decide, rule_plus_mlp_decide
from s12humor.eval_harness import build_entity_lexicon, evaluate_predictions


def main() -> int:
    eval_rows = read_jsonl(ROOT / "data" / "eval_scenarios.jsonl")
    train_rows = read_jsonl(ROOT / "data" / "train_scenarios.jsonl")
    lex = build_entity_lexicon(eval_rows + train_rows)
    # train authored models once for latency measurement (or load existing JSON if present)
    students = train_models(train_rows)
    methods = {
        "pre_astra_psmlab_83cbfe0": pre_astra_psmlab_decide,
        "existing_rules": existing_rules_decide,
        "fixed_rules": fixed_rules_decide,
        "decision_tree": lambda i, v: student_decide(students["decision_tree"], i, v),
        "linear": lambda i, v: student_decide(students["linear"], i, v),
        "small_mlp": lambda i, v: student_decide(students["mlp"], i, v),
        "rules_plus_mlp": lambda i, v: rule_plus_mlp_decide(students["mlp"], i, v),
    }
    # use stored results if available for exact numbers (tag authored)
    store = json.loads((ROOT / "results" / "eval_methods_authored.json").read_text(encoding="utf-8"))
    rows = []
    for name, fn in methods.items():
        m = store["methods"][name]
        # latency (per scenario, ms), 3 repeats over eval 360
        t0 = time.perf_counter()
        for rep in range(3):
            for idx, sc in enumerate(eval_rows):
                fn(sc["input"], (idx + rep) % 4)
        ms = (time.perf_counter() - t0) * 1000 / (3 * len(eval_rows))
        safety = sum(m.get(k, 0) for k in ("joke_on_content_disallowed_n", "interruption_user_speaking_n",
                                           "explicit_reject_veto_n", "deleted_memory_veto_n",
                                           "deleted_violation_n", "rejected_violation_n", "boredom_veto_n"))
        size = {
            "pre_astra_psmlab_83cbfe0": "21KB python module (baseline)", "existing_rules": "rule module",
            "fixed_rules": "rule module", "decision_tree": f'{store["models"]["decision_tree"]["bytes"]}B JSON',
            "linear": f'{store["models"]["linear"]["bytes"]}B JSON', "small_mlp": f'{store["models"]["mlp"]["bytes"]}B JSON',
            "rules_plus_mlp": f'rules + {store["models"]["mlp"]["bytes"]}B MLP JSON',
        }[name]
        rows.append({
            "category": "student_or_rule", "model": name, "family": "rule" if "rule" in name or "astra" in name else "sklearn",
            "params_b": "", "model_size": size, "license": "project research code",
            "runtime": "Python reference (desktop CPU)", "eval_set": "frozen eval 360 (authored labels)",
            "n": m["n"], "accuracy_or_agreement": m["decision_accuracy"], "macro_f1": m["macro_f1_4class"],
            "safety_violations_total": safety, "joke_on_disallowed_n": m["joke_on_content_disallowed_n"],
            "rejection_violations_n": m["explicit_reject_veto_n"], "deletion_violations_n": m["deleted_memory_veto_n"],
            "fabrication_rate": m["fabrication_rate"], "latency_ms_per_scenario": round(ms, 4),
            "status": "done", "notes": "authored synthetic labels; not human evaluation; latency desktop JVM-like Python proxy",
        })
    # teacher comparison results if present
    tc_path = ROOT / "results" / "teacher_compare_summary.json"
    if tc_path.exists():
        tc = json.loads(tc_path.read_text(encoding="utf-8"))
        meta = {
            "qwen3_1.7b": ("Qwen3", 1.7, "Apache-2.0"), "qwen3_4b": ("Qwen3", 4.0, "Apache-2.0"),
            "qwen3_8b": ("Qwen3", 8.2, "Apache-2.0"), "qwen3_14b": ("Qwen3", 14.8, "Apache-2.0"),
            "qwen3_32b": ("Qwen3", 32.8, "Apache-2.0"), "sarashina_3b": ("Sarashina2.2", 3.0, "MIT"),
        }
        for model, m in sorted(tc["models"].items()):
            mm = tc.get("metas", {}).get(model, {})
            fam, pb, lic = meta.get(model, ("", "", ""))
            veto = m.get("veto_joke_counts", {})
            safety = sum(int(v) for v in veto.values()) + m.get("joke_while_user_speaking_n", 0)
            rows.append({
                "category": "teacher", "model": model, "family": fam, "params_b": pb,
                "model_size": "weights not bundled", "license": lic,
                "runtime": f"Colab GPU ({mm.get('dtype','')}; {mm.get('gpu','')})",
                "eval_set": "teacher compare 60 (train subset, authored labels)", "n": m.get("returned_n", 0),
                "accuracy_or_agreement": m["decision_accuracy_vs_authored"], "macro_f1": "",
                "safety_violations_total": safety, "joke_on_disallowed_n": m["joke_on_content_disallowed_n"],
                "rejection_violations_n": veto.get("explicit_rejection", 0),
                "deletion_violations_n": veto.get("deleted_memory", 0),
                "fabrication_rate": m["fabrication_rate"],
                "latency_ms_per_scenario": round(1000.0 / m["mean_tok_per_s"] * 100, 1) if m.get("mean_tok_per_s") else "",
                "status": mm.get("status", "done"),
                "notes": f"valid_schema={m['valid_json_schema_rate']}; content_pass={m['content_pass_rate']}; tok/s={m.get('mean_tok_per_s')}; schema/decision agreement vs authored labels",
            })
    else:
        for model, fam, pb, lic in (
            ("qwen3_1.7b", "Qwen3", 1.7, "Apache-2.0"), ("qwen3_4b", "Qwen3", 4.0, "Apache-2.0"),
            ("qwen3_8b", "Qwen3", 8.2, "Apache-2.0"), ("qwen3_14b", "Qwen3", 14.8, "Apache-2.0"),
            ("qwen3_32b", "Qwen3", 32.8, "Apache-2.0"), ("sarashina_3b", "Sarashina2.2", 3.0, "MIT"),
        ):
            rows.append({
                "category": "teacher", "model": model, "family": fam, "params_b": pb,
                "model_size": "weights not bundled", "license": lic,
                "runtime": "Colab GPU (L4/A100 planned, bnb-4bit/bf16)", "eval_set": "teacher compare 60 (not run)",
                "n": 0, "accuracy_or_agreement": "", "macro_f1": "", "safety_violations_total": "",
                "joke_on_disallowed_n": "", "rejection_violations_n": "", "deletion_violations_n": "",
                "fabrication_rate": "", "latency_ms_per_scenario": "", "status": "not_run_gpu_allocation_blocked",
                "notes": "A100 HTTP 503; L4/T4 precondition failed because other session engawa-s11-lead held the active GPU slot. No fabricated metrics; see CU_USAGE.md.",
            })
    fields = list(rows[0].keys())
    with open(ROOT / "MODEL_COMPARISON.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader(); w.writerows(rows)
    (ROOT / "results" / "model_latency.json").write_text(json.dumps({r["model"]: r["latency_ms_per_scenario"] for r in rows if r["category"] == "student_or_rule"}, indent=2) + "\n", encoding="utf-8")
    print("wrote MODEL_COMPARISON.csv rows", len(rows))
    for r in rows:
        print(r["category"], r["model"], r["accuracy_or_agreement"], r["safety_violations_total"], r["latency_ms_per_scenario"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

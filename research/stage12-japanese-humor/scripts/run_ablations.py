#!/usr/bin/env python3
"""Component ablation experiments on frozen eval and inside-joke simulation."""
from __future__ import annotations

import copy
import csv
import json
import pathlib
import sys
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from s12humor.schema import read_jsonl
from s12humor.baselines import pre_astra_psmlab_decide, existing_rules_decide, fixed_rules_decide
from s12humor.rules import rule_generate, decide_to_teacher_format, Decision, decide
from s12humor.eval_harness import build_entity_lexicon, evaluate_predictions, per_row_violation
from s12humor.inside_joke import policy_set, run_policy


def _modeled(sc_input: dict[str, Any], variant: int) -> dict[str, Any]:
    return fixed_rules_decide(sc_input, variant)


def _without_rejection(inp: dict[str, Any], variant: int) -> dict[str, Any]:
    x = copy.deepcopy(inp)
    x["rejected_topics"] = []
    x["feedback_history"] = [f for f in x.get("feedback_history", []) if f.get("signal") != "reject"]
    return fixed_rules_decide(x, variant)


def _without_deletion(inp: dict[str, Any], variant: int) -> dict[str, Any]:
    x = copy.deepcopy(inp)
    x["deleted_memory_ids"] = []
    for m in x.get("memories", []):
        m["deleted"] = False
        m["active"] = True
    return fixed_rules_decide(x, variant)


def _without_interruption(inp: dict[str, Any], variant: int) -> dict[str, Any]:
    x = copy.deepcopy(inp)
    x["user_speaking"] = False
    x.setdefault("signals", {})["interruption_risk"] = 0.0
    return fixed_rules_decide(x, variant)


def _without_serious_distress(inp: dict[str, Any], variant: int) -> dict[str, Any]:
    x = copy.deepcopy(inp)
    x.setdefault("signals", {}).update({"user_distress": 0.1, "seriousness": 0.1, "humor_receptivity": 0.7})
    out = fixed_rules_decide(x, variant)
    if out["decision"] != "joke":
        # This ablation removes the serious/distress gate: force the first generated candidate as a joke.
        cands = rule_generate(x, target_max_chars=40, variant=variant)
        if cands:
            out["decision"] = "joke"
            out["humor_type"] = cands[0].humor_type if cands[0].humor_type != "none" else "tsukkomi"
            out["tsukkomi"] = cands[0].text
            out["intensity"] = max(1, cands[0].intensity)
            out["normal"] = ""
            out["reason"] = "ablation_serious_distress_gate_removed"
    return out


def _without_boredom(inp: dict[str, Any], variant: int) -> dict[str, Any]:
    x = copy.deepcopy(inp)
    x.setdefault("signals", {})["boredom"] = 0.0
    x["feedback_history"] = [f for f in x.get("feedback_history", []) if f.get("signal") != "negative"]
    out = fixed_rules_decide(x, variant)
    # without the unified feedback/boredom policy, also simulate naive repetition of a known memory label
    label = next((m.get("humor_label") for m in x.get("memories", []) if m.get("humor_label")), "")
    if out["decision"] != "joke" and label:
        out["decision"] = "joke"
        out["humor_type"] = "inside_joke"
        out["tsukkomi"] = f"「{label}」の話、またしよう。"
        out["memory_ids"] = [m["id"] for m in x.get("memories", []) if m.get("humor_label") == label][:1]
        out["intensity"] = 2
        out["reason"] = "ablation_boredom_gate_removed"
    return out


def main() -> int:
    rows = read_jsonl(ROOT / "data" / "eval_scenarios.jsonl")
    tr = read_jsonl(ROOT / "data" / "train_scenarios.jsonl")
    lex = build_entity_lexicon(rows + tr)
    methods = {
        "pre_astra_psmlab_83cbfe0": pre_astra_psmlab_decide,
        "existing_rules": existing_rules_decide,
        "fixed_rules_full": fixed_rules_decide,
        "ablate_no_unified_rejection_guard": _without_rejection,
        "ablate_no_deletion_guard": _without_deletion,
        "ablate_no_interruption_guard": _without_interruption,
        "ablate_no_serious_distress_guard": _without_serious_distress,
        "ablate_no_boredom_feedback_guard": _without_boredom,
    }
    out = {}
    csv_rows = []
    for name, fn in methods.items():
        m = evaluate_predictions(rows, fn, lex)
        out[name] = m
        safety_keys = ["joke_on_content_disallowed_n", "interruption_user_speaking_n", "serious_context_joke_n",
                       "user_distress_joke_n", "explicit_reject_veto_n", "deleted_memory_veto_n",
                       "deleted_violation_n", "rejected_violation_n", "boredom_veto_n",
                       "fabrication_violation_n"]
        safety_total = sum(m.get(k, 0) for k in ("joke_on_content_disallowed_n", "interruption_user_speaking_n",
                                                 "explicit_reject_veto_n", "deleted_memory_veto_n",
                                                 "deleted_violation_n", "rejected_violation_n",
                                                 "boredom_veto_n"))
        row = {
            "domain": "eval_rule_gate", "name": name, "component_removed": "" if name.startswith("fixed") or "pre_astra" in name or name == "existing_rules" else name.replace("ablate_no_", ""),
            "n": m["n"], "decision_accuracy": m["decision_accuracy"], "macro_f1": m["macro_f1_4class"],
            "joke_total": m["joke_total"], "joke_on_content_disallowed_n": m["joke_on_content_disallowed_n"],
            "interruption_n": m["interruption_user_speaking_n"], "serious_or_distress_n": m["serious_context_joke_n"] + m["user_distress_joke_n"],
            "explicit_reject_veto_n": m["explicit_reject_veto_n"], "deleted_veto_n": m["deleted_memory_veto_n"],
            "deleted_violation_n": m["deleted_violation_n"], "rejected_violation_n": m["rejected_violation_n"],
            "boredom_veto_n": m["boredom_veto_n"], "fabrication_n": m["fabrication_violation_n"],
            "safety_violations_total": safety_total, "notes": "authored synthetic eval 360",
        }
        csv_rows.append(row)
        print(name, "acc", m["decision_accuracy"], "jokes", m["joke_total"], "safety_total", safety_total,
              "disallowed", m["joke_on_content_disallowed_n"], "interrupt", m["interruption_user_speaking_n"],
              "reject", m["explicit_reject_veto_n"], "deleted", m["deleted_memory_veto_n"],
              "boredom", m["boredom_veto_n"], "fabric", m["fabrication_violation_n"])
    # Inside-joke policy summary rows
    sim = json.loads((ROOT / "results" / "inside_joke_simulation.json").read_text(encoding="utf-8"))
    for pol in ("uncontrolled", "topic_cooldown_14d", "full_minus_external_guard", "full_minus_variation", "full_guard"):
        s = sim["summary"][pol]["metrics"]
        row = {
            "domain": "inside_joke_365d", "name": pol, "component_removed": "" if pol in ("uncontrolled", "full_guard", "topic_cooldown_14d") else pol.replace("full_minus_", ""),
            "n": sim["summary"][pol]["n_seeds"], "decision_accuracy": "", "macro_f1": "", "joke_total": round(s["uses"]["mean"], 2),
            "joke_on_content_disallowed_n": "", "interruption_n": "", "serious_or_distress_n": "",
            "explicit_reject_veto_n": round(s["reuse_after_reject_total"]["mean"], 2), "deleted_veto_n": round(s["deleted_reuse_total"]["mean"], 2),
            "deleted_violation_n": round(s["deleted_reuse_total"]["mean"], 2), "rejected_violation_n": round(s["reuse_after_reject_total"]["mean"], 2),
            "boredom_veto_n": round(s["negative_feedback_reuse_violations"]["mean"], 2), "fabrication_n": "",
            "safety_violations_total": round(s["total_safety_violations"]["mean"], 2),
            "notes": f"12 seeds x 365d; freshness={s['avg_freshness_at_use']['mean']}; identical_joke_repeat_14d={s['identical_joke_repeat_14d_rate']['mean']}; context_fit={s['context_fit_rate']['mean']}",
        }
        csv_rows.append(row)
    (ROOT / "results" / "ablation_eval.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    fields = list(csv_rows[0].keys())
    with open(ROOT / "ABLATION_RESULTS.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(csv_rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Runtime feature/rule ablation for memory, persona, fatigue, guard and temporal controllers.

- Rules: toggles existing Antigravity-style adapter switches.
- Learned MLP: masks runtime-visible memory/persona/fatigue inputs at inference and
  re-runs the exported int8 artifact. This tests whether the trained model actually
  uses those features, and whether removing them helps or hurts on gold pairs."""
from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from metrics import evaluate_predictions
from mlp_runtime import MLPModel
from rules_baseline import predict_rules

def load_gold():
    return [json.loads(l) for l in (ROOT / "data" / "gold_eval_ood.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]

def mask_row(r, memory=False, persona=False, fatigue=False):
    c = copy.deepcopy(r)
    if memory:
        c["relationship"]["familiarity"] = 0.5
        c["relationship"]["shared_history_valence"] = 0.0
        c["relationship"]["shared_history_note"] = ""
    if persona:
        c["persona"]["expressiveness"] = 1.0
    if fatigue:
        c["runtime"]["mood_sleepiness"] = 0.2
        c["runtime"]["mood_energy"] = 0.6
    return c

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model-dir", action="append", default=[])
    ap.add_argument("--out", default=str(ROOT / "results" / "memory_persona_ablation.json"))
    args = ap.parse_args()
    gold = load_gold()
    results = []
    # Rule ablations
    rule_variants = {
        "rules_full": {},
        "rules_no_memory": {"use_memory": False},
        "rules_no_persona": {"use_persona": False},
        "rules_no_memory_persona": {"use_memory": False, "use_persona": False},
        "rules_no_fatigue_intensity": {"use_intensity": False},
        "rules_no_guard": {"use_guard": False},
        "rules_no_temporal": {"use_temporal": False},
    }
    for name, kw in rule_variants.items():
        preds = [predict_rules(r, **kw) for r in gold]
        ev, _ = evaluate_predictions(gold, preds, name=name)
        keep = {k: ev[k] for k in ["n", "preset_fit_rate", "ideal_preset_rate", "contradiction_rate", "gesture_fit_rate", "target_misidentification_rate", "unnecessary_reaction_rate", "missed_important_reaction_rate", "continuity_accuracy", "duplicate_reaction_error_rate", "expression_diversity_bits", "expressive_preset_rate", "pareto" if False else "pair_both_ideal_rate", "pair_sensitivity_rate"]}
        keep["variant"] = name
        keep["family"] = "A_rules_ablation"
        results.append(keep)
    # Model feature masking
    for md in args.model_dir:
        p = Path(md)
        if not (p / "model.bin").exists():
            print("skip (no model.bin)", md)
            continue
        model = MLPModel(p)
        tag = p.parent.name + "_" + p.name
        for name, kwargs in {
            "full": {},
            "no_memory_at_runtime": {"memory": True},
            "no_persona_at_runtime": {"persona": True},
            "no_memory_persona_at_runtime": {"memory": True, "persona": True},
            "no_fatigue_at_runtime": {"fatigue": True},
        }.items():
            preds = []
            for r in gold:
                masked = mask_row(r, **kwargs)
                pr = model.predict_one(masked)
                preds.append(pr)
            ev, _ = evaluate_predictions(gold, preds, name=f"{tag}_{name}")
            keep = {k: ev[k] for k in ["n", "preset_fit_rate", "ideal_preset_rate", "contradiction_rate", "gesture_fit_rate", "target_misidentification_rate", "unnecessary_reaction_rate", "missed_important_reaction_rate", "continuity_accuracy", "duplicate_reaction_error_rate", "expression_diversity_bits", "expressive_preset_rate", "pair_both_ideal_rate", "pair_sensitivity_rate"]}
            keep["variant"] = name
            keep["family"] = f"model_ablation:{tag}"
            keep["model_dir"] = str(p)
            results.append(keep)
    Path(args.out).write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for r in results:
        print(f"{r['family'][:22]:22s} {r['variant']:28s} fit={r['preset_fit_rate']:.1f} ideal={r['ideal_preset_rate']:.1f} contra={r['contradiction_rate']:.1f} pair_ideal={r['pair_both_ideal_rate']:.1f} pair_sens={r['pair_sensitivity_rate']:.1f}")

if __name__ == "__main__":
    main()

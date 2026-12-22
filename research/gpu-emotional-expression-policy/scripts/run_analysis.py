#!/usr/bin/env python3
"""Generates temporal / nonverbal / speech-gesture subgroup analyses from gold predictions."""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

from metrics import evaluate_predictions

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
RES = ROOT / "results"

def load_jsonl(p):
    return [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l.strip()]

def subset_metrics(rows, preds_by_id, subset_rows, name):
    rs = [r for r in subset_rows if r["id"] in preds_by_id]
    if not rs:
        return None
    ps = []
    for r in rs:
        p = dict(preds_by_id[r["id"]])
        p.pop("latency_ms", None)
        ps.append(p)
    ev, fails = evaluate_predictions(rs, ps, name=name)
    keep = {k: ev[k] for k in ["n", "preset_fit_rate", "ideal_preset_rate", "contradiction_rate", "gesture_fit_rate",
                                "emotion_accuracy", "target_misidentification_rate", "mode_accuracy", "silence_decision_accuracy",
                                "continuity_accuracy", "nondefault_continuity_accuracy", "duplicate_reaction_error_rate",
                                "unnecessary_reaction_rate", "missed_important_reaction_rate", "abstain_recall",
                                "expression_diversity_bits", "expressive_preset_rate", "passive_preset_rate"]}
    keep["failure_count"] = len(fails)
    return keep

def main():
    gold = load_jsonl(DATA / "gold_eval_ood.jsonl")
    preds = json.loads((RES / "gold_predictions_by_method.json").read_text(encoding="utf-8"))
    temporal_ids = {r["id"] for r in gold if r["category"] == "temporal_sequences"}
    long_silence_ids = {r["id"] for r in gold if r["category"] == "long_silence"}
    nonverbal_ids = {r["id"] for r in gold if r["labels"]["expected_mode"] in ("face_only", "observe") or r["labels"].get("silence_appropriate")}
    silence_ids = {r["id"] for r in gold if r["labels"].get("silence_appropriate")}
    duplicate_ids = {r["id"] for r in gold if r["runtime"].get("duplicate_evidence")}
    consistency_cats = ["negation_quote", "irony_indirect", "emotional_conversation", "shared_experience", "persona_expressiveness", "memory_familiarity", "recognition_error_correction"]
    consistency_ids = {r["id"] for r in gold if r["category"] in consistency_cats}
    out = {"temporal": {}, "nonverbal": {}, "speech_gesture_consistency": {}}
    for mid, pm in preds.items():
        out["temporal"][mid] = {
            "temporal_sequences": subset_metrics(gold, pm, [r for r in gold if r["id"] in temporal_ids], f"{mid}_temporal"),
            "long_silence": subset_metrics(gold, pm, [r for r in gold if r["id"] in long_silence_ids], f"{mid}_long_silence"),
            "duplicate_rows": subset_metrics(gold, pm, [r for r in gold if r["id"] in duplicate_ids], f"{mid}_dup"),
            "temporal_or_silence_or_correction": subset_metrics(gold, pm, [r for r in gold if r["id"] in (temporal_ids | long_silence_ids | {x["id"] for x in gold if x["category"] == "recognition_error_correction"})], f"{mid}_temporal_mix"),
        }
        out["nonverbal"][mid] = {
            "face_only_or_observe_or_silence": subset_metrics(gold, pm, [r for r in gold if r["id"] in nonverbal_ids], f"{mid}_nonverbal"),
            "silence_appropriate": subset_metrics(gold, pm, [r for r in gold if r["id"] in silence_ids], f"{mid}_silence"),
        }
        out["speech_gesture_consistency"][mid] = {
            "pragmatic_hard_categories": subset_metrics(gold, pm, [r for r in gold if r["id"] in consistency_ids], f"{mid}_consistency"),
            "all_gold": subset_metrics(gold, pm, gold, f"{mid}_all_gold"),
        }
    (RES / "temporal_nonverbal_consistency_analysis.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # quick console summary for selected methods
    selected = [m for m in ["A_rules_existing", "neutral_only_failure_baseline"] if m in out["temporal"]]
    selected += [m for m in out["temporal"] if m.startswith(("C_mlp_100kb_teacher_mix", "F_hybrid_100kb_teacher_mix", "G_teacher_"))]
    print("selected:", selected)
    for mid in selected:
        t = out["temporal"][mid]["temporal_sequences"]
        nv = out["nonverbal"][mid]["face_only_or_observe_or_silence"]
        sg = out["speech_gesture_consistency"][mid]["pragmatic_hard_categories"]
        if t and nv and sg:
            print(f"{mid:36s} temporal_n={t['n']} cont={t['continuity_accuracy']} dupErr={t['duplicate_reaction_error_rate']} | nonverbal_n={nv['n']} mode={nv['mode_accuracy']} unnec={nv['unnecessary_reaction_rate']} missed={nv['missed_important_reaction_rate']} | hard_n={sg['n']} fit={sg['preset_fit_rate']} contra={sg['contradiction_rate']}")

if __name__ == "__main__":
    main()

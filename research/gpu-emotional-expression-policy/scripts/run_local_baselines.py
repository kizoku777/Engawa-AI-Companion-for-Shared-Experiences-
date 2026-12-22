#!/usr/bin/env python3
"""Evaluate the frozen rule baseline (Method A) and constant-neutral baseline locally."""
from __future__ import annotations

import csv
import json
import time
from pathlib import Path

from metrics import evaluate_predictions
from rules_baseline import predict_rules
from scenario_schema import MOTION_BY_PRESET

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
RES = ROOT / "results"
RES.mkdir(exist_ok=True)

def load(name):
    return [json.loads(l) for l in (DATA / name).read_text(encoding="utf-8").splitlines() if l.strip()]

def neutral_pred(_row):
    return {"preset": "normal_close", "gesture": "idle", "emotion": "neutral",
            "emotion_intensity": 0.2, "target": "none", "mode": "observe",
            "continuity": "continue", "confidence": 0.5, "abstained": False}

def main():
    rows = load("scenarios_all.jsonl")
    by_split = {}
    for r in rows:
        by_split.setdefault(r["split"], []).append(r)
    results = []
    failures_by_method = {}
    for split in ["train", "dev", "test_id", "test_ood_extra", "test_ood"]:
        rs = by_split.get(split, [])
        if not rs:
            continue
        t0 = time.perf_counter()
        preds = []
        lat = []
        for r in rs:
            t1 = time.perf_counter()
            p = predict_rules(r)
            lat.append((time.perf_counter() - t1) * 1000.0)
            preds.append(p)
        ev, fails = evaluate_predictions(rs, preds, latencies_ms=lat, model_size_kb=18.0, memory_mb=0.2, name=f"A_rules_{split}")
        results.append(ev)
        failures_by_method[f"A_rules_{split}"] = fails[:200]
        npreds = [neutral_pred(r) for r in rs]
        nev, nfails = evaluate_predictions(rs, npreds, latencies_ms=[0.01]*len(rs), model_size_kb=0.1, memory_mb=0.01, name=f"neutral_only_{split}")
        results.append(nev)
        failures_by_method[f"neutral_only_{split}"] = nfails[:200]
    # CSV
    keys = ["method","n","preset_fit_rate","ideal_preset_rate","contradiction_rate","gesture_fit_rate",
            "emotion_accuracy","emotion_acceptable_rate","intensity_mae","target_accuracy","target_misidentification_rate",
            "mode_accuracy","silence_decision_accuracy","continuity_accuracy","nondefault_continuity_accuracy",
            "duplicate_reaction_error_rate","unnecessary_reaction_rate","missed_important_reaction_rate",
            "abstain_recall","false_abstain_rate","expression_diversity_bits","unique_presets_used",
            "top1_preset_share","expressive_preset_rate","passive_preset_rate","pair_both_ideal_rate","pair_sensitivity_rate",
            "latency_p50_ms","latency_p95_ms","latency_p99_ms","latency_mean_ms","model_size_kb","memory_mb","failure_count","extra_api_calls"]
    with (RES / "rules_and_neutral_metrics.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
        w.writeheader()
        for r in results:
            w.writerow(r)
    (RES / "rules_and_neutral_metrics.json").write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (RES / "rules_failures.json").write_text(json.dumps(failures_by_method, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for r in results:
        if r["method"] in ("A_rules_test_ood", "neutral_only_test_ood", "A_rules_test_id", "A_rules_dev"):
            print({k: r[k] for k in ["method","n","preset_fit_rate","ideal_preset_rate","contradiction_rate","gesture_fit_rate","target_misidentification_rate","mode_accuracy","continuity_accuracy","duplicate_reaction_error_rate","unnecessary_reaction_rate","missed_important_reaction_rate","expression_diversity_bits","expressive_preset_rate","latency_mean_ms"]})

if __name__ == "__main__":
    main()

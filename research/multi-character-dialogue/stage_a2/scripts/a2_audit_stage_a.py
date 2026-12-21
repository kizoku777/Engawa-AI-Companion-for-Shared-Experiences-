#!/usr/bin/env python3
"""Stage A2-0 independent audit checks for the frozen Stage A multi-character pilot.
Reads Stage A artifacts (read-only), checks leakage, statistical direction, template dependence,
and measures local CPU inference latency (not Android). Writes results/stage_a_audit.json.
"""
from __future__ import annotations
import json, math, sys, time
from collections import Counter
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]  # research/multi-character-dialogue
OUT = ROOT / "stage_a2/results"
sys.path.insert(0, str(ROOT / "src"))

def load_jsonl(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    tr = load_jsonl(ROOT / "data/pilot/train.jsonl"); dv = load_jsonl(ROOT / "data/pilot/dev.jsonl"); te = load_jsonl(ROOT / "data/pilot/test.jsonl")
    g = [{x["group_key"] for x in s} for s in (tr, dv, te)]
    sc = [{x["scenario"] for x in s} for s in (tr, dv, te)]
    future_leaks = 0; deleted_leaks = 0
    for split in (tr, dv, te):
        for it in split:
            c = it["cutoff_ms"]
            future_leaks += sum(1 for e in it["world"]["recent_events"] if e["t_ms"] > c)
            future_leaks += sum(1 for h in it["history"] if h["t_ms"] > c)
            pool = {m["id"] for m in it["shared_memory"]}
            deleted_leaks += len(pool & set(it["deleted_memory_ids"]))
            deleted_leaks += len(set(it["teacher"]["relationship"]["recall_ids"]) & set(it["deleted_memory_ids"]))
    metrics = json.loads((ROOT / "results/model_metrics.json").read_text(encoding="utf-8"))
    # Correct McNemar direction: n01 = rule wrong & student right = student-only correct
    corrections = {}
    for task, key in (("turn_control", "mcnemar_mlp_vs_rule"), ("lookahead_replanning", "mcnemar_mlp_vs_rule")):
        t = metrics["tasks"][task]; saved = t[key]
        rule_acc = t["baseline_rule"]["acc"]; mlp_acc = t["mlp_best_seed_test"]["acc"]; n = t["mlp_best_seed_test"]["n"]
        diff_correct = round((mlp_acc - rule_acc) * n)
        # saved fields were mislabeled: saved['rule_only_correct'] actually held MLP-only count
        mlp_only = saved["rule_only_correct"]; rule_only = saved["mlp_only_correct"]
        assert abs((mlp_only - rule_only) - diff_correct) <= 1, (task, mlp_only, rule_only, diff_correct)
        p_correct = saved["p"]
        corrections[task] = {"saved_labels_swapped": True, "p_value_unchanged": p_correct,
                             "corrected_mlp_only_correct": mlp_only, "corrected_rule_only_correct": rule_only,
                             "corrected_delta_correct": diff_correct,
                             "note": "Stage A JSON labels rule_only_correct/mlp_only_correct were swapped; p-value is symmetric and unchanged. A2 reports use corrected labels."}
    # Template dependence in Stage A commentary lines
    sys.path.insert(0, str(ROOT / "scripts"))
    import simulate_stage_a as sim
    lines = [x for pool in sim.LINES.values() for x in pool]
    test_unique = Counter()
    for it in te:
        test_unique.update(it["scenario"] for _ in range(1))
    # Local CPU latency measurement for Stage A turn MLP (FP32 and dynamic int8); NOT Android
    import torch
    sys.path.insert(0, str(ROOT / "scripts"))
    from train_eval import MLP, MLPWithScaler, predict_torch
    from mcd.core import turn_vector
    b = torch.load(ROOT / "models/turn_control_mlp.pt", weights_only=False); sd = b["state_dict"]
    lins = sorted([(k, v) for k, v in sd.items() if k.startswith("mlp.net.") and k.endswith(".weight")], key=lambda kv: int(kv[0].split(".")[2]))
    d_in = lins[0][1].shape[1]; hidden = lins[0][1].shape[0]; out_dim = lins[-1][1].shape[0]
    m = MLP(d_in, out_dim, hidden); m.load_state_dict({k.replace("mlp.", ""): v for k, v in sd.items() if k.startswith("mlp.")})
    w = MLPWithScaler(m, sd["mean"].numpy(), sd["scale"].numpy()).eval()
    X = torch.tensor(np.array([turn_vector(it) for it in te[:64]], dtype=np.float32))
    def bench(model, n=300):
        with torch.no_grad():
            for _ in range(20): model(X)
            t0 = time.perf_counter()
            for _ in range(n): model(X)
            return (time.perf_counter() - t0) / n * 1000.0
    fp32_ms = bench(w)
    q = torch.ao.quantization.quantize_dynamic(w, {torch.nn.Linear}, dtype=torch.qint8)
    int8_ms = bench(q)
    # feature-label circularity evidence: oracle labels are exact deterministic function of the same features
    # shown to students; scenario-only majority baseline vs teacher accuracy on oracle indicates circularity.
    scen_major = {}
    for s in ("train",):
        by = {}
        for it in tr: by.setdefault(it["scenario"], Counter())[it["teacher"]["turn"]["speaker"]] += 1
        for k, c in by.items(): scen_major[k] = c.most_common(1)[0][0]
    scen_acc = np.mean([scen_major.get(it["scenario"], "A_SPEAK") == it["teacher"]["turn"]["speaker"] for it in te])
    audit = {
        "stage_a_baseline_commit": "7af0417af0a36014837e0b8879abf4941d20d0b1",
        "dataset": {"train": len(tr), "dev": len(dv), "test": len(te), "group_overlaps": [len(g[0] & g[1]), len(g[0] & g[2]), len(g[1] & g[2])],
                    "all_scenarios_in_all_splits": all(len(s) == 16 for s in sc), "future_leaks": future_leaks, "deleted_memory_leaks": deleted_leaks},
        "mcnemar_corrections": corrections,
        "template_dependence": {"stage_a_line_templates_unique": len(set(lines)), "total_template_lines": len(lines),
                                "mean_chars": round(float(np.mean([len(x) for x in lines])), 1),
                                "note": "Stage A generated commentary from a small authored template bank, not from a language model; not evidence of natural language quality."},
        "feature_label_circularity": {"scenario_only_majority_acc_on_oracle_test": round(float(scen_acc), 4),
                                      "note": "Authored oracle labels are deterministic formulas over the exact 42 features given to students; high scores measure oracle imitation, not real dialogue capability."},
        "baseline_gap": {"stage_a_rule": "Python heuristic approximation (baseline_turn_rule) using 5 classes and 10 simplified features",
                         "actual_engawa": "SpontaneousSpeechGate 22-feature 3-class distilled MLP + deterministic safety guard (research/spontaneous-speech-gate/weights.json); MLP weights and input distribution differ; Stage A numbers are NOT actual Engawa baseline performance.",
                         "action": "A2 adds separate actual-gate reference check and evaluates models on teacher-generated text data."},
        "capacity_vs_speed": {"stage_a_reported": "ONNX size 12-22KB and INT8 compression 2.15x/1.79x with accuracy; no latency measured except compression ratio",
                              "local_cpu_fp32_ms_per_64_batch": round(fp32_ms, 4), "local_cpu_int8_ms_per_64_batch": round(int8_ms, 4),
                              "note": "Local desktop CPU microbenchmark only; not Android device latency and not a claim of speedup from model size alone."},
        "fixes_for_a2": ["Use teacher LM-generated Japanese dialogue as primary data, not authored oracle features",
                         "Keep final test sealed during iterations; use dev/fresh-dev only; evaluate test once at end",
                         "Report corrected McNemar direction and n01/n10 explicitly",
                         "Include stronger actual-gate baseline or clearly separate it from simplified heuristic",
                         "Evaluate text-native models (TF-IDF/embedding/cross-encoder) with independent judge/human sample",
                         "Do not claim Android runtime from ONNX export/size; measure local CPU and mark device unmeasured",
                         "Include human-evaluation sample file and leave human scores empty until user rates"],
    }
    (OUT / "stage_a_audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(audit, ensure_ascii=False, indent=2)[:1800])

if __name__ == "__main__":
    main()

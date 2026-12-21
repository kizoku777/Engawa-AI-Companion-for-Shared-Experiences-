#!/usr/bin/env python3
"""Export trained lightweight MLP heads to ONNX (legacy TorchScript exporter), verify with ONNX
ReferenceEvaluator, test dynamic int8 quantization size/accuracy, and compute transparent
adoption decisions from frozen test metrics. CPU only; no paid API."""
from __future__ import annotations
import io, json, math, sys
from pathlib import Path
import numpy as np
import torch
import onnx
from onnx.reference import ReferenceEvaluator

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT / "scripts"))
from mcd.core import load_jsonl, turn_vector, scene_feature_vector, DECISIONS, REPLAN_ACTIONS
from train_eval import MLP, MLPWithScaler, predict_torch, metrics_class, mcnemar_exact

MODELS = ROOT / "models"; RES = ROOT / "results"

def load_bundle(path):
    b = torch.load(path, weights_only=False); sd = b["state_dict"]; meta = b["meta"]
    lins = sorted([(k, v) for k, v in sd.items() if k.startswith("mlp.net.") and k.endswith(".weight")], key=lambda kv: int(kv[0].split(".")[2]))
    d_in = lins[0][1].shape[1]; hidden = lins[0][1].shape[0]; out_dim = lins[-1][1].shape[0]
    m = MLP(d_in, out_dim, hidden); m.load_state_dict({k.replace("mlp.", ""): v for k, v in sd.items() if k.startswith("mlp.")})
    return MLPWithScaler(m, sd["mean"].numpy(), sd["scale"].numpy()).eval(), meta

def export(name, wrapper, d_in, x_sample):
    path = MODELS / f"{name}.onnx"
    torch.onnx.export(wrapper, torch.tensor(x_sample[:1], dtype=torch.float32), str(path), dynamo=False,
                      input_names=["features"], output_names=["output"], dynamic_axes={"features": {0: "batch"}, "output": {0: "batch"}}, opset_version=17)
    model = onnx.load(str(path)); onnx.checker.check_model(model)
    sess = ReferenceEvaluator(model)
    ort_out = sess.run(None, {"features": np.asarray(x_sample[:8], dtype=np.float32)})[0]
    with torch.no_grad():
        t_out = wrapper(torch.tensor(np.asarray(x_sample[:8], dtype=np.float32))).numpy()
    return {"file": path.name, "bytes": path.stat().st_size, "checker": "ok", "max_abs_diff_vs_torch": float(np.abs(ort_out - t_out).max())}

def main():
    te = load_jsonl(ROOT / "data/pilot/test.jsonl")
    Xte_t = np.array([turn_vector(x) for x in te], np.float32)
    export_list = ["turn_control_mlp", "turn_response_type_mlp", "dialogue_quality_ranker_mlp", "lookahead_replanning_mlp",
                   "replan_prep_next_api_mlp", "memory_recall_ranker_mlp", "char_A_emotion_mlp", "char_A_stance_mlp",
                   "char_B_emotion_mlp", "char_B_stance_mlp", "relationship_delta_mlp", "turn_start_delay_mlp", "turn_gap_after_mlp"]
    report = {"onnx": {}, "quantization": {}, "adoption": {}}
    wrappers = {}
    for name in export_list:
        p = MODELS / f"{name}.pt"
        if not p.exists():
            continue
        w, meta = load_bundle(p)
        d_in = w.mean.shape[0]
        # pick matching sample input
        if name.startswith("char_A") or name.startswith("char_B"):
            # build char feature sample dims matching
            d = scene_feature_vector(te[0]); trt = te[0]["characters"]["A" if name.startswith("char_A") else "B"]["traits"]
            x = [d[k] for k in ["importance","novelty","semantic_delta","valence","arousal","unknown","quiet","disagreement","funny","rare","expectation_broken","correction","inside_joke","shared_memory_days","repetition","long_conversation"]] + [trt[k] for k in ["extraversion","curiosity","humor","directness","warmth","detail_focus","teasing","caution"]] + list(te[0]["relationship"]["u_a" if name.startswith("char_A") else "u_b"].values()) + [te[0]["relationship"]["a_b"]["closeness"]]
            xs = np.tile(np.asarray(x[:d_in], np.float32), (8, 1))
        elif name == "memory_recall_ranker_mlp":
            xs = np.random.RandomState(0).randn(8, d_in).astype(np.float32)
        elif name == "dialogue_quality_ranker_mlp":
            xs = np.random.RandomState(0).randn(8, d_in).astype(np.float32)
        elif name == "lookahead_replanning_mlp" or name == "replan_prep_next_api_mlp":
            keys = ["semantic_delta","user_interrupt","deleted_or_consent","contradiction","correction","repetition","importance","novelty","quiet","unknown","pending_candidates","remaining_budget_fraction","turns_since_api","arousal"]
            xs = np.tile(np.array([[scene_feature_vector(te[0])[k] for k in keys]], np.float32), (8, 1))
        else:
            xs = Xte_t[:8, :d_in] if Xte_t.shape[1] >= d_in else np.random.RandomState(0).randn(8, d_in).astype(np.float32)
        try:
            report["onnx"][name] = export(name, w, d_in, xs)
            print("ONNX_OK", name, report["onnx"][name]["bytes"], report["onnx"][name]["max_abs_diff_vs_torch"])
        except Exception as e:
            report["onnx"][name] = {"ok": False, "error": f"{type(e).__name__}: {str(e)[:300]}"}
            print("ONNX_FAIL", name, report["onnx"][name])
        wrappers[name] = (w, meta, d_in)
    # dynamic int8 quantization on turn_control + quality ranker, evaluate test accuracy delta
    for name, labels in [("turn_control_mlp", DECISIONS), ("lookahead_replanning_mlp", REPLAN_ACTIONS)]:
        if name not in wrappers: continue
        w, meta, d_in = wrappers[name]
        torch.manual_seed(0)
        q = torch.ao.quantization.quantize_dynamic(w.cpu(), {torch.nn.Linear}, dtype=torch.qint8)
        # compare raw tensor storage bytes
        b1 = io.BytesIO(); torch.save(w.state_dict(), b1); base_bytes = len(b1.getvalue())
        b2 = io.BytesIO(); torch.save(q.state_dict(), b2); q_bytes = len(b2.getvalue())
        y = np.array([labels.index(x["teacher"]["turn"]["speaker"] if name == "turn_control_mlp" else x["teacher"]["replanning"]["action"]) for x in te])
        if name == "turn_control_mlp":
            Xeval = Xte_t[:, :d_in]
        else:
            keys = ["semantic_delta","user_interrupt","deleted_or_consent","contradiction","correction","repetition","importance","novelty","quiet","unknown","pending_candidates","remaining_budget_fraction","turns_since_api","arousal"]
            Xeval = np.array([[scene_feature_vector(x)[k] for k in keys] for x in te], np.float32)
        with torch.no_grad():
            pred_fp = w(torch.tensor(Xeval)).argmax(dim=1).numpy()
            pred_q = q(torch.tensor(Xeval)).argmax(dim=1).numpy()
        report["quantization"][name] = {"fp32_param_bytes": int(base_bytes), "int8_state_bytes": int(q_bytes), "compression_x": round(base_bytes / max(1, q_bytes), 2),
                                        "fp32_acc": round(float((pred_fp == y).mean()), 4), "int8_acc": round(float((pred_q == y).mean()), 4)}
        print("QUANT", name, report["quantization"][name])
    # Adoption decisions from frozen test metrics: compare MLP student against existing rule.
    m = json.loads((RES / "model_metrics.json").read_text(encoding="utf-8"))
    t = m["tasks"]
    def dec_class(task, rule_key, mlp_key, rule_pred_key):
        a = t[task][rule_key]; b = t[task][mlp_key]
        return {"rule_acc": round(a["acc"], 4), "mlp_acc": round(b["acc"], 4), "delta_pp": round((b["acc"] - a["acc"]) * 100, 2),
                "rule_macro_f1": round(a["macro_f1"], 4), "mlp_macro_f1": round(b["macro_f1"], 4),
                "adopt": bool((b["acc"] - a["acc"]) >= 0.02)}
    report["adoption"]["turn_control"] = dec_class("turn_control", "baseline_rule", "mlp_best_seed_test", None)
    report["adoption"]["turn_control"]["mcnemar_p"] = t["turn_control"]["mcnemar_mlp_vs_rule"]["p"]
    q = t["dialogue_quality_ranker"]
    report["adoption"]["dialogue_quality_ranker"] = {"rule_top1": q["baseline_rule"]["top1_acc"], "mlp_top1": q["mlp_test"]["top1_acc"], "ridge_top1": q["ridge"]["top1_acc"], "gbdt_top1": q["gbdt"]["top1_acc"],
                                                      "best_student": max([("ridge", q["ridge"]["top1_acc"]), ("gbdt", q["gbdt"]["top1_acc"]), ("mlp", q["mlp_test"]["top1_acc"])], key=lambda x: x[1])[0],
                                                      "mlp_adopt": bool(q["mlp_test"]["top1_acc"] - q["baseline_rule"]["top1_acc"] >= 0.02)}
    r = t["lookahead_replanning"]
    report["adoption"]["lookahead_replanning"] = {"rule_acc": r["baseline_rule"]["acc"], "mlp_acc": r["mlp_best_seed_test"]["acc"], "gbdt_acc": r["gbdt"]["acc"], "logistic_acc": r["logistic"]["acc"],
                                                  "mcnemar_p": r["mcnemar_mlp_vs_rule"]["p"], "adopt": bool(r["mlp_best_seed_test"]["acc"] - r["baseline_rule"]["acc"] >= 0.02)}
    rp = t["relationship_personality"]
    report["adoption"]["memory_recall"] = {"rule_f1": rp["memory_recall"]["rule"]["f1"], "mlp_f1": rp["memory_recall"]["mlp_test"]["f1"], "gbdt_f1": rp["memory_recall"]["gbdt"]["f1"],
                                           "ridge_f1": rp["memory_recall"]["ridge"]["f1"], "mlp_adopt": bool(rp["memory_recall"]["mlp_test"]["f1"] - rp["memory_recall"]["rule"]["f1"] >= 0.02)}
    for side in ("A", "B"):
        c = rp["character_" + side]
        report["adoption"][f"char_{side}_emotion"] = {"rule_acc": c["emotion_rule"]["acc"], "mlp_acc": c["emotion_mlp_best"]["acc"], "gbdt_acc": c["emotion_gbdt"]["acc"], "delta_pp": round((c["emotion_mlp_best"]["acc"] - c["emotion_rule"]["acc"]) * 100, 2)}
        report["adoption"][f"char_{side}_stance"] = {"rule_acc": c["stance_rule"]["acc"], "mlp_acc": c["stance_mlp_best"]["acc"], "gbdt_acc": c["stance_gbdt"]["acc"], "delta_pp": round((c["stance_mlp_best"]["acc"] - c["stance_rule"]["acc"]) * 100, 2)}
    report["adoption"]["relationship_delta"] = {"zero_mae": rp["relationship_delta"]["mlp_test"]["zero_baseline_mae"], "ridge_mae": rp["relationship_delta"]["ridge"]["mae"], "mlp_mae": rp["relationship_delta"]["mlp_test"]["mae"],
                                                 "ridge_sign_acc": rp["relationship_delta"]["ridge"]["sign_acc"], "mlp_sign_acc": rp["relationship_delta"]["mlp_test"]["sign_acc"]}
    (RES / "onnx_quant_adoption_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("EXPORT_DONE")

if __name__ == "__main__":
    main()

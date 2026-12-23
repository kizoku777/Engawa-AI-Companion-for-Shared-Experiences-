#!/usr/bin/env python3
"""Export trained A8 MLP (24->64->64->20 task heads) to plain-text weights and
Python reference vectors for a pure-Java Android integration candidate.
Also computes symmetric per-output-row int8 weight quantization accuracy on eval states.
"""
from __future__ import annotations
import json, sys
from pathlib import Path
import numpy as np
import torch
import torch.nn as nn

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import a8_data as D

RES = ROOT / "results" / "engawa_a8_out"
AND = ROOT / "android"


def main():
    ck = torch.load(RES / "models" / "mlp_h64_a8.pt", map_location="cpu", weights_only=False)
    sd = ck["state_dict"]; tasks = ck["tasks"]
    W1 = sd["trunk.0.weight"].numpy().astype(np.float32); b1 = sd["trunk.0.bias"].numpy().astype(np.float32)
    W2 = sd["trunk.2.weight"].numpy().astype(np.float32); b2 = sd["trunk.2.bias"].numpy().astype(np.float32)
    heads = [(sd[f"heads.{i}.weight"].numpy().astype(np.float32), sd[f"heads.{i}.bias"].numpy().astype(np.float32)) for i in range(20)]
    # plain text weights format (row-major)
    outp = AND / "weights" / "a8_mlp_h64"; outp.mkdir(parents=True, exist_ok=True)
    lines = []
    def mat(name, W, b):
        lines.append(f"MAT {name} {W.shape[0]} {W.shape[1]}")
        lines.append("B " + " ".join(f"{float(x):.9g}" for x in b))
        for row in W:
            lines.append("W " + " ".join(f"{float(x):.9g}" for x in row))
    mat("h1", W1, b1); mat("h2", W2, b2)
    lines.append(f"HEADS {len(heads)}")
    for i, (W, b) in enumerate(heads):
        lines.append(f"HEAD {i} {W.shape[0]} {W.shape[1]}")
        lines.append("B " + " ".join(f"{float(x):.9g}" for x in b))
        for row in W:
            lines.append("W " + " ".join(f"{float(x):.9g}" for x in row))
    (outp / "mlp_h64_a8.weights.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    # int8 per-row symmetric quantization (for size/accuracy report)
    def qrow(W, b):
        scale = np.maximum(np.max(np.abs(W), axis=1, keepdims=True), 1e-8) / 127.0
        Wq = np.clip(np.round(W / scale), -127, 127).astype(np.int8)
        return Wq.astype(np.float32) * scale, scale
    W1q, s1 = qrow(W1, b1); W2q, s2 = qrow(W2, b2)
    headsq = [(qrow(W, b)[0], b) for W, b in heads]
    # reference states (same 50 eval states: 25 iid + 25 ood)
    states = D.gen_states(25, 88002, "iid") + D.gen_states(25, 88003, "ood")
    X = np.array([s["features"] for s in states], dtype=np.float32)
    def forward(X, W1_, b1_, W2_, b2_, hs):
        h1 = np.maximum(0, X @ W1_.T + b1_)
        h2 = np.maximum(0, h1 @ W2_.T + b2_)
        return [h2 @ W.T + b for W, b in hs], h2
    logits, h2 = forward(X, W1, b1, W2, b2, heads)
    logitsq, _ = forward(X, W1q, b1, W2q, b2, headsq)
    # vector TSV: features + expected class ids (20)
    vecpath = AND / "weights" / "a8_mlp_vectors.tsv"
    with open(vecpath, "w", encoding="utf-8", newline="\n") as f:
        for si, sc in enumerate(states):
            exp = [int(l[si].argmax()) for l in logits]
            f.write("\t".join([f"{x:.7g}" for x in sc["features"]] + [str(e) for e in exp]) + "\n")
    # accuracy comparison on full 50-state (1000 task predictions)
    true_y = {t: [D.LABELS_BY_TASK[t].index(s["labels"][t]) for s in states] for t in tasks}
    acc_fp = np.mean([l[si].argmax() == true_y[t][si] for ti, (t, l) in enumerate(zip(tasks, logits)) for si in range(len(states))])
    acc_q = np.mean([l[si].argmax() == true_y[t][si] for ti, (t, l) in enumerate(zip(tasks, logitsq)) for si in range(len(states))])
    int8_weight_bytes = W1.size + W2.size + sum(W.size for W, _ in heads)
    fp32_aux_bytes = (b1.size + b2.size + sum(b.size for _, b in heads) + s1.size + s2.size) * 4
    int8_bytes = int(int8_weight_bytes + fp32_aux_bytes)
    meta = {"schema": "engawa-a8-android-mlp-weights-v1", "input_dim": 24, "hidden1": 64, "hidden2": 64, "heads": [{"task": t, "classes": len(D.LABELS_BY_TASK[t])} for t in tasks],
            "params": int(W1.size + b1.size + W2.size + b2.size + sum(W.size + b.size for W, b in heads)),
            "fp32_weights_bytes": int(W1.nbytes + b1.nbytes + W2.nbytes + b2.nbytes + sum(W.nbytes + b.nbytes for W, b in heads)),
            "int8_est_bytes": int(int8_bytes), "quantization": "per-output-row symmetric int8 weights + fp32 bias",
            "eval_states": len(states), "task_predictions": 20 * len(states), "fp32_accuracy": round(float(acc_fp), 4), "int8_accuracy": round(float(acc_q), 4),
            "python_reference_file": vecpath.name, "weights_file": "mlp_h64_a8.weights.txt"}
    (outp / "weights_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("ANDROID_MLP_EXPORT_DONE", json.dumps(meta, ensure_ascii=False))


if __name__ == "__main__":
    main()

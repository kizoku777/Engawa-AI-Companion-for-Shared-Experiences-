#!/usr/bin/env python3
"""Train/export a tiny dense text-feature quality student for lightweight/ONNX/Android-reference use.
Inputs are 21 surface text features computed from the dialogue text only (no labels/context metadata).
Also writes logistic coefficients+scaler JSON for pure-Java debug integration."""
from __future__ import annotations
import argparse, json, sys, time
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from quality_models import features, FEATURE_NAMES, rule_score, load_split, eval_scores, tune_threshold


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--evaluate-test", action="store_true")
    args = ap.parse_args()
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    tr, dv, te = load_split(Path(args.data_dir), "train"), load_split(Path(args.data_dir), "dev"), load_split(Path(args.data_dir), "test")
    def X(rows): return np.array([[features(r)[k] for k in FEATURE_NAMES] for r in rows], dtype=np.float32)
    Xtr, Xdv, Xte = X(tr), X(dv), X(te)
    ytr = np.array([1 if r["is_good"] else 0 for r in tr], dtype=np.float32)
    from sklearn.preprocessing import StandardScaler
    from sklearn.linear_model import LogisticRegression
    import torch, torch.nn as nn
    sc = StandardScaler().fit(Xtr)
    lr = LogisticRegression(max_iter=3000, class_weight="balanced").fit(sc.transform(Xtr), ytr)
    p_dv = lr.predict_proba(sc.transform(Xdv))[:, 1]; p_te = lr.predict_proba(sc.transform(Xte))[:, 1]
    th = tune_threshold(dv, p_dv)
    logit = {"model": "quality_dense_logistic_21textfeats", "dev": eval_scores(dv, p_dv, th), "dev_threshold": th, "kind": "dense_text_student",
             "params": int(Xtr.shape[1] + 1), "feature_names": FEATURE_NAMES,
             "coef": lr.coef_[0].tolist(), "intercept": float(lr.intercept_[0]), "mean": sc.mean_.tolist(), "scale": sc.scale_.tolist()}
    if args.evaluate_test: logit["test_sealed_once"] = eval_scores(te, p_te, th)
    (out / "quality_dense_logistic.json").write_text(json.dumps(logit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # torch MLP
    torch.manual_seed(42); np.random.seed(42)
    d_in = Xtr.shape[1]
    net = nn.Sequential(nn.Linear(d_in, 48), nn.ReLU(), nn.Dropout(0.1), nn.Linear(48, 24), nn.ReLU(), nn.Linear(24, 1))
    opt = torch.optim.AdamW(net.parameters(), lr=3e-3, weight_decay=1e-4)
    Xt = torch.tensor(Xtr); yt = torch.tensor(ytr).reshape(-1, 1)
    for ep in range(180):
        net.train(); opt.zero_grad(); loss = nn.functional.binary_cross_entropy_with_logits(net(Xt), yt); loss.backward(); opt.step()
    net.eval()
    with torch.no_grad():
        s_dv = torch.sigmoid(net(torch.tensor(Xdv))).numpy().reshape(-1)
        s_te = torch.sigmoid(net(torch.tensor(Xte))).numpy().reshape(-1)
    th = tune_threshold(dv, s_dv)
    mlp = {"model": "quality_dense_mlp_21textfeats", "dev": eval_scores(dv, s_dv, th), "dev_threshold": th, "kind": "dense_text_student",
           "params": int(sum(p.numel() for p in net.parameters())), "feature_names": FEATURE_NAMES}
    if args.evaluate_test: mlp["test_sealed_once"] = eval_scores(te, s_te, th)
    torch.save({"state_dict": net.state_dict(), "mean": sc.mean_, "scale": sc.scale_, "feature_names": FEATURE_NAMES}, out / "quality_dense_mlp.pt")
    # ONNX export with scaler wrapper
    import torch as T, onnx
    from onnx.reference import ReferenceEvaluator
    class Wrap(T.nn.Module):
        def __init__(self, net, mean, scale):
            super().__init__(); self.net = net
            self.register_buffer("mean", T.tensor(mean, dtype=T.float32)); self.register_buffer("scale", T.tensor(scale, dtype=T.float32))
        def forward(self, x): return self.net((x - self.mean) / self.scale)
    wrap = Wrap(net, sc.mean_, sc.scale_).eval()
    path = out / "a2_quality_dense_mlp.onnx"
    T.onnx.export(wrap, T.tensor(Xte[:1]), str(path), dynamo=False, input_names=["features"], output_names=["logit"],
                  dynamic_axes={"features": {0: "batch"}, "logit": {0: "batch"}}, opset_version=17)
    onnx.checker.check_model(onnx.load(str(path)))
    ref = ReferenceEvaluator(onnx.load(str(path)))
    o1 = ref.run(None, {"features": Xte[:8].astype(np.float32)})[0]
    with T.no_grad(): o2 = wrap(T.tensor(Xte[:8])).numpy()
    mlp["onnx"] = {"file": path.name, "bytes": path.stat().st_size, "max_abs_diff": float(np.abs(o1 - o2).max())}
    (out / "quality_dense_student.json").write_text(json.dumps({"logistic": logit, "mlp": mlp}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("QUALITY_DENSE_DONE", json.dumps({"logistic_dev": logit["dev"], "mlp_dev": mlp["dev"], "onnx": mlp["onnx"]}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""CPU GBDT baseline for Stage A7.2 GPU model comparison (same frozen synthetic data).

Reads results/gpu/gbdt_dataset.npz downloaded from T4 run (or regenerates identical
data deterministically) and compares per-task HistGradientBoosting + rule fallback.
"""
from __future__ import annotations
import json
import pickle
import time
from pathlib import Path
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = ROOT / "results" / "gpu"
OUT.mkdir(parents=True, exist_ok=True)
import gpu_improve_models_a72 as G


def bin_metrics(y, prob):
    pred = (prob >= 0.5).astype(int)
    acc = float(np.mean(pred == y))
    tp = int(((pred == 1) & (y == 1)).sum()); fp = int(((pred == 1) & (y == 0)).sum()); fn = int(((pred == 0) & (y == 1)).sum())
    p = tp / max(1, tp + fp); r = tp / max(1, tp + fn); f1 = 2 * p * r / max(1e-9, p + r)
    return acc, f1, p, r


def macro_f1(y, pred, classes):
    f1s = []
    for c in range(classes):
        tp = int(((pred == c) & (y == c)).sum()); fp = int(((pred == c) & (y != c)).sum()); fn = int(((pred != c) & (y == c)).sum())
        if tp + fp + fn == 0: continue
        p = tp / max(1, tp + fp); r = tp / max(1, tp + fn); f1s.append(2 * p * r / max(1e-9, p + r))
    return float(np.mean(f1s)) if f1s else 0.0


def main():
    npz_path = OUT / "gbdt_dataset.npz"
    if npz_path.exists():
        z = np.load(npz_path)
        x_tr = z["x_tr"]; x_iid = z["x_iid"]; x_ood = z["x_ood"]
        y_tr = {n: z[f"ytr_{n}"] for n, _ in G.TASKS}
        y_iid = {n: z[f"yiid_{n}"] for n, _ in G.TASKS}
        y_ood = {n: z[f"yood_{n}"] for n, _ in G.TASKS}
        source = str(npz_path)
    else:
        x_tr, y_tr = G.gen_dataset(50000, G.SEED + 1, False)
        x_iid, y_iid = G.gen_dataset(5000, G.SEED + 3, False)
        x_ood, y_ood = G.gen_dataset(5000, G.SEED + 4, True)
        source = "regenerated deterministic same seed (npz unavailable)"
    # Use a 10k stratified-like subset for CPU GBDT (50k x 14 tasks would take >5min on this CPU); note vs scaling curve.
    x_tr = x_tr[:10000]
    y_tr = {k: v[:10000] for k, v in y_tr.items()}
    rule_iid = G.rule_predict(x_iid); rule_ood = G.rule_predict(x_ood)
    t0 = time.time()
    per_task = {}; iid_accs = []; iid_f1s = []; ood_accs = []; ood_f1s = []; fb_accs = []; fb_covs = []
    total_bytes = 0
    sample_model_bytes = {}
    for name, kind in G.TASKS:
        yt = y_tr[name]
        if kind == "binary":
            # ensure both classes
            clf = HistGradientBoostingClassifier(max_iter=35, max_depth=4, learning_rate=0.10, max_bins=64, l2_regularization=1e-3, random_state=G.SEED)
        else:
            clf = HistGradientBoostingClassifier(max_iter=35, max_depth=4, learning_rate=0.10, max_bins=64, l2_regularization=1e-3, random_state=G.SEED)
        import time as _t
        _ts=_t.time(); clf.fit(x_tr, yt); print(f"GBDT_TASK {name} {round(_t.time()-_ts,2)}s", flush=True)
        pi = clf.predict_proba(x_iid); po = clf.predict_proba(x_ood)
        classes = list(clf.classes_)
        if kind == "binary":
            p1_i = pi[:, classes.index(1)] if 1 in classes else np.zeros(len(x_iid))
            p1_o = po[:, classes.index(1)] if 1 in classes else np.zeros(len(x_ood))
            ai = bin_metrics(y_iid[name], p1_i); ao = bin_metrics(y_ood[name], p1_o)
            pred_o = (p1_o >= 0.5).astype(int)
            conf_o = np.maximum(p1_o, 1 - p1_o)
            rp = rule_ood[name]; cover = conf_o >= 0.6; fb = np.where(cover, pred_o, rp)
            fb_acc = float(np.mean(fb == y_ood[name])); cov = float(cover.mean())
            per_task[name] = {"kind": kind, "iid_accuracy": round(ai[0], 4), "iid_f1": round(ai[1], 4),
                              "ood_accuracy": round(ao[0], 4), "ood_f1": round(ao[1], 4),
                              "rule_ood_accuracy": round(float(np.mean(rp == y_ood[name])), 4),
                              "fallback_ood_accuracy": round(fb_acc, 4), "fallback_coverage": round(cov, 4),
                              "false_negative_rate_positive": round(float(np.mean(pred_o[y_ood[name] == 1] == 0)), 4) if (y_ood[name] == 1).sum() else None}
            iid_accs.append(ai[0]); iid_f1s.append(ai[1]); ood_accs.append(ao[0]); ood_f1s.append(ao[1]); fb_accs.append(fb_acc); fb_covs.append(cov)
        else:
            pred_i = clf.classes_[pi.argmax(1)]; pred_o = clf.classes_[po.argmax(1)]
            ai_acc = float(np.mean(pred_i == y_iid[name])); ao_acc = float(np.mean(pred_o == y_ood[name]))
            ai_f1 = macro_f1(y_iid[name], pred_i, 4); ao_f1 = macro_f1(y_ood[name], pred_o, 4)
            conf_o = po.max(1); cover = conf_o >= 0.6; rp = rule_ood[name]; fb = np.where(cover, pred_o, rp)
            fb_acc = float(np.mean(fb == y_ood[name])); cov = float(cover.mean())
            per_task[name] = {"kind": kind, "iid_accuracy": round(ai_acc, 4), "iid_macro_f1": round(ai_f1, 4),
                              "ood_accuracy": round(ao_acc, 4), "ood_macro_f1": round(ao_f1, 4),
                              "rule_ood_accuracy": round(float(np.mean(rp == y_ood[name])), 4),
                              "fallback_ood_accuracy": round(fb_acc, 4), "fallback_coverage": round(cov, 4)}
            iid_accs.append(ai_acc); iid_f1s.append(ai_f1); ood_accs.append(ao_acc); ood_f1s.append(ao_f1); fb_accs.append(fb_acc); fb_covs.append(cov)
        blob = pickle.dumps(clf)
        total_bytes += len(blob)
        if len(sample_model_bytes) < 3 or name.startswith("R1_"):
            sample_model_bytes[name] = len(blob)
    wall = round(time.time() - t0, 2)
    result = {
        "model": "gbdt_per_task_hist_gradient_boosting",
        "dataset_source": source,
        "n_train": len(x_tr), "n_train_original_50k": 50000, "n_iid": len(x_iid), "n_ood": len(x_ood),
        "config_note": "GBDT trained on 10k subset (max_iter=35, max_depth=4, max_bins=64) for CPU runtime; compare with MLP scaling 5k/20k.",
        "train_wall_s": wall,
        "iid_mean_accuracy": round(float(np.mean(iid_accs)), 4), "iid_mean_f1": round(float(np.mean(iid_f1s)), 4),
        "ood_mean_accuracy": round(float(np.mean(ood_accs)), 4), "ood_mean_f1": round(float(np.mean(ood_f1s)), 4),
        "fallback_ood_mean_accuracy": round(float(np.mean(fb_accs)), 4), "fallback_ood_mean_coverage": round(float(np.mean(fb_covs)), 4),
        "serialized_bytes_total_all_14_tasks": total_bytes, "serialized_mb_total": round(total_bytes / (1024 * 1024), 2),
        "note": "CPU sklearn HistGradientBoosting per task; large non-compact model (pickle) and not yet exported to Android; baseline comparison only. Synthetic weak labels, not DeepSeek/A6 labels.",
        "per_task": per_task,
    }
    (OUT / "gbdt_metrics.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("GBDT_A72_DONE", json.dumps({"wall_s": wall, "iid": result["iid_mean_accuracy"], "ood": result["ood_mean_accuracy"],
                                       "fb_ood": result["fallback_ood_mean_accuracy"], "size_mb": result["serialized_mb_total"], "source": source}, ensure_ascii=False))


if __name__ == "__main__":
    main()

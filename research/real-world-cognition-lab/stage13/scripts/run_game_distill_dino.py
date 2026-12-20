#!/usr/bin/env python3
"""Stage 13 Phase 3 (CPU): selective distillation of the DINOv2-small embedding-change teacher into a tiny
on-device-compatible linear model on 4-frame pixel-difference features.

Teacher: DINOv2-small (22.1M params, Apache-2.0) + logistic probe on (mean frame embedding, |e4-e3|) trained on
train-title semantic windows only. Teacher advantage vs best existing baseline was confirmed on held-out titles
(AUROC .9269 vs .7429 frame-diff in results/game_dino_baseline.json).
Student: linear/softmax logistic on block-pooled color-agnostic frame-difference maps (24x12 x 3 transitions) + 16
global stats -> exported as JSON/NPZ (float32 & int8 per-feature quantized) with parity vectors.
Methods compared (A..G family):
  E_student_hard       logistic on raw-pixel diff features, hard teacher pseudo-labels (train-title windows only)
  F_student_soft       same features, soft teacher probabilities (distillation)
  F_local_confident    local distillation: teacher-confident windows only (|p-0.5|>0.35), hard labels
  G_gated_fusion       logistic gate combining student logit + frame-diff (A) score (train-title only)
Labels for evaluation remain analyst/OCR-assisted annotations (NOT human GT). Teacher pseudo-labels are never GT.
Outputs: results/game_distill_dino.json / .csv, models/student_image_linear.{npz,json}, models/parity_vectors.tsv
"""
from __future__ import annotations

import csv
import io
import json
import os
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.optimize import minimize
from sklearn.linear_model import LogisticRegression

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "inputs" / "prior" / "stage10" / "scripts"))
import s10_common as C  # noqa: E402

TRAIN_SPLIT = "train_title"
GW, GH = 24, 12


def soft_logistic(X, y_soft, l2=1.0, maxiter=400):
    n, d = X.shape
    mu = X.mean(0); sd = X.std(0) + 1e-6
    Xs = (X - mu) / sd

    def f(theta):
        w = theta[:-1]; b = theta[-1]
        z = np.clip(Xs @ w + b, -30, 30)
        p = 1 / (1 + np.exp(-z))
        # stable BCE with soft targets
        ll = -np.mean(y_soft * np.log(p + 1e-12) + (1 - y_soft) * np.log(1 - p + 1e-12))
        reg = 0.5 * l2 / n * float(w @ w)
        g = (p - y_soft) / n
        gw = Xs.T @ g + (l2 / n) * w
        gb = g.sum()
        return ll + reg, np.concatenate([gw, [gb]])

    res = minimize(f, np.zeros(d + 1), jac=True, method="L-BFGS-B", options={"maxiter": maxiter})
    w = res.x[:-1]; b = res.x[-1]
    return {"w": w, "b": b, "mu": mu, "sd": sd}


def predict(model, X):
    Xs = (X - model["mu"]) / model["sd"]
    return 1 / (1 + np.exp(-np.clip(Xs @ model["w"] + model["b"], -30, 30)))


def quantize_int8(model):
    """Symmetric per-vector int8 quantization of standardized weights (mu/sd stay float32)."""
    w = model["w"]
    scale = float(np.max(np.abs(w)) / 127.0 + 1e-12)
    wq = np.clip(np.round(w / scale), -127, 127).astype(np.int8)
    return {"wq": wq, "scale": scale, "b": model["b"], "mu": model["mu"], "sd": model["sd"]}


def predict_q(qmodel, X):
    Xs = (X - qmodel["mu"]) / qmodel["sd"]
    w = qmodel["wq"].astype(np.float32) * qmodel["scale"]
    return 1 / (1 + np.exp(-np.clip(Xs @ w + qmodel["b"], -30, 30)))


def pool_map(diff):  # diff: HxW float -> GHxGW block mean
    H, W = diff.shape
    ys = np.linspace(0, H, GH + 1).astype(int); xs = np.linspace(0, W, GW + 1).astype(int)
    out = np.zeros((GH, GW), np.float32)
    for i in range(GH):
        for j in range(GW):
            blk = diff[ys[i]:max(ys[i] + 1, ys[i + 1]), xs[j]:max(xs[j] + 1, xs[j + 1])]
            out[i, j] = float(blk.mean())
    return out.reshape(-1)


def img_feats(frames4):
    fr = []
    for jb in frames4:
        im = Image.open(io.BytesIO(jb)).convert("RGB").resize((160, 90), Image.BICUBIC)
        fr.append(np.asarray(im).astype(np.float32) / 255.0)
    maps = []
    for a, b in ((0, 1), (1, 2), (2, 3)):
        d = np.abs(fr[b] - fr[a]).mean(2)
        maps.append(d)
    pooled = [pool_map(d) for d in maps]  # 3 x 288
    d34, d23, d12 = maps[2], maps[1], maps[0]
    H, W = d34.shape
    top = float(d34[: int(H * 0.28)].mean()); bot = float(d34[int(H * 0.64):].mean()); cen = float(d34[int(H * 0.28): int(H * 0.64), int(W * 0.2): int(W * 0.8)].mean())
    def edge(x):
        g = x.mean(2)
        return float(np.abs(np.diff(g, axis=1)).mean() + np.abs(np.diff(g, axis=0)).mean())
    col = lambda x: x.max(2) - x.min(2)
    stats = np.array([
        d34.mean(), d34.std(), np.percentile(d34, 95), d23.mean(), d12.mean(), d23.std(), d12.std(),
        top, bot, cen, top - cen, bot - cen,
        edge(fr[3]) - edge(fr[2]), float(np.abs(fr[3].mean((0, 1)) - fr[2].mean((0, 1))).sum()),
        float(np.abs(col(fr[3]).mean() - col(fr[2]).mean())), float(np.abs(col(fr[3]) - col(fr[2])).mean()),
    ], np.float32)
    return np.concatenate(pooled + [stats]).astype(np.float32)


def metrics(y, s, th):
    a = C.auroc(y, s) if len(set(y.tolist())) == 2 else None
    ci = C.bootstrap_ci(y, s, lambda a_, b_: C.auroc(a_, b_), n_boot=400) if a is not None else None
    pred = (s >= th).astype(int)
    tp = int(((pred == 1) & (y == 1)).sum()); fp = int(((pred == 1) & (y == 0)).sum())
    fn = int(((pred == 0) & (y == 1)).sum()); tn = int(((pred == 0) & (y == 0)).sum())
    pr = tp / max(1, tp + fp); rc = tp / max(1, tp + fn); sp = tn / max(1, tn + fp)
    f1 = 2 * pr * rc / max(1e-9, pr + rc)
    return {"n": int(len(y)), "n_pos": int(y.sum()), "auroc": None if a is None else round(float(a), 4),
            "auroc_ci95": ci, "threshold": round(float(th), 5), "precision": round(pr, 4), "recall": round(rc, 4),
            "specificity": round(sp, 4), "f1": round(f1, 4), "tp": tp, "fp": fp, "fn": fn, "tn": tn}


def best_thr(y, s):
    best = (-1.0, 0.5)
    for t in np.unique(s):
        pred = (s >= t).astype(int)
        tp = int(((pred == 1) & (y == 1)).sum()); fp = int(((pred == 1) & (y == 0)).sum()); fn = int(((pred == 0) & (y == 1)).sum())
        pr = tp / max(1, tp + fp); rc = tp / max(1, tp + fn); f1 = 2 * pr * rc / max(1e-9, pr + rc)
        if f1 > best[0]:
            best = (f1, float(t))
    return best[1], best[0]


def main():
    t0 = __import__("time").time()
    z = np.load(ROOT / "fixtures" / "game_windows_v13.npz", allow_pickle=True)
    metas = json.loads(str(z["meta_json"])); frames = z["frames_jpeg"]
    n = len(metas)
    dino = np.load(ROOT / "results" / "game_dino_features.npz", allow_pickle=True)
    E = dino["embeddings"].astype(np.float32)
    En = E / (np.linalg.norm(E, axis=-1, keepdims=True) + 1e-8)
    Xe = np.concatenate([En.mean(1), np.abs(En[:, 3] - En[:, 2])], 1)  # 768 dims
    wf = np.load(ROOT / "results" / "game_window_features_4frame.npz", allow_pickle=True)
    X4 = wf["X"]; FEATS4 = [str(x) for x in wf["feats"]]
    a_idx = FEATS4.index("A_framediff")
    src = np.array([m["source"] for m in metas], dtype=object)
    split = np.array([m.get("split", "") for m in metas], dtype=object)
    lab_ev = np.array([str(m.get("label_event", "")) for m in metas], dtype=object)
    y = np.array([-1 if m.get("label_important") is None else int(m["label_important"]) for m in metas], int)
    sem = (src == "semantic_event") | (src == "semantic_negative")
    tr = sem & (split == TRAIN_SPLIT)
    ho = sem & (split != TRAIN_SPLIT)

    # --- teacher probe (same as run_dinov2_game.py) ---
    clf_t = LogisticRegression(max_iter=3000, class_weight="balanced", C=0.2).fit(Xe[tr], y[tr])
    p_teacher = clf_t.predict_proba(Xe)[:, 1]
    teacher_ho = metrics(y[ho], p_teacher[ho], best_thr(y[tr], p_teacher[tr])[0])
    # teacher AUC on train (for reference)
    teacher_tr_auc = C.auroc(y[tr], p_teacher[tr])

    # --- student pixel features ---
    print("building student features...", flush=True)
    Xs = np.stack([img_feats(frames[i]) for i in range(n)], 0)
    print("student features", Xs.shape, "elapsed", round(__import__("time").time() - t0, 1), flush=True)

    results = {"schema": "engawa-stage13-game-distill-dino-v1",
               "teacher": {"name": "DINOv2-small embedding-change + LR probe", "params": 22056576,
                           "heldout": teacher_ho, "train_auroc": round(float(teacher_tr_auc), 4)},
               "student_features": {"dim": int(Xs.shape[1]), "block_maps": f"3 x {GH}x{GW} pooled abs frame diffs", "global_stats": 16},
               "methods": {}, "note": "Teacher= DINOv2-small change probe; student trained ONLY on train_title windows using teacher pseudo-labels (soft/hard). Evaluation labels are analyst/OCR-assisted annotations (NOT human GT)."}
    thresholds = np.unique(p_teacher[tr])

    def eval_student(name, score, thr):
        m = {"heldout_semantic": metrics(y[ho], score[ho], thr)}
        m["test_title"] = metrics(y[sem & (split == "test_title")], score[sem & (split == "test_title")], thr)
        m["unseen_extra"] = metrics(y[sem & (split == "unseen_extra_title")], score[sem & (split == "unseen_extra_title")], thr)
        synth = src == "synthetic_onset"
        m["synthetic"] = metrics(y[synth], score[synth], thr)
        nat = src == "natural_proxy"
        m["natural_proxy"] = metrics(y[nat], score[nat], thr)
        cand = src == "candidate_unlabeled"
        m["candidates_above_thr"] = {"n": int(cand.sum()), "n_above": int((score[cand] >= thr).sum())}
        results["methods"][name] = m
        h = m["heldout_semantic"]
        print(f"{name:26s} heldout AUROC={h['auroc']} CI={h['auroc_ci95']} P/R/F1={h['precision']}/{h['recall']}/{h['f1']} thr={h['threshold']}", flush=True)

    def tune_on_train(score):
        return best_thr(y[tr], score[tr])[0]

    # E: student hard-label distillation (teacher hard pseudo-labels on train_title)
    y_hard = (p_teacher[tr] >= 0.5).astype(int)
    clf_h = LogisticRegression(max_iter=3000, class_weight="balanced", C=0.05).fit(Xs[tr], y_hard)
    score_h = clf_h.predict_proba(Xs)[:, 1]
    eval_student("E_student_hard_teacher", score_h, tune_on_train(score_h))

    # F: soft-label distillation
    best_soft = None
    for l2 in (0.5, 2.0, 8.0, 32.0):
        mm = soft_logistic(Xs[tr], p_teacher[tr], l2=l2)
        sc = predict(mm, Xs)
        auc_tr = C.auroc(y[tr], sc[tr])
        if best_soft is None or auc_tr > best_soft[0]:
            best_soft = (auc_tr, l2, mm, sc)
    _, l2_best, mm, score_s = best_soft
    results["soft_l2_selected"] = l2_best
    eval_student("F_student_soft_teacher", score_s, tune_on_train(score_s))

    # F-local: teacher-confident windows only, hard labels
    conf = np.abs(p_teacher[tr] - 0.5) > 0.35
    if conf.sum() >= 10 and len(set(y_hard[conf].tolist())) == 2:
        clf_loc = LogisticRegression(max_iter=3000, class_weight="balanced", C=0.05).fit(Xs[tr][conf], y_hard[conf])
        score_loc = clf_loc.predict_proba(Xs)[:, 1]
        eval_student("F_local_confident_teacher", score_loc, tune_on_train(score_loc))
        results["local_confident_n_train"] = int(conf.sum())

    # G: gated fusion of student soft logit + frame-diff (A) score; gate trained on train-title labels only
    s_logit = np.log(np.clip(score_s, 1e-6, 1 - 1e-6) / (1 - np.clip(score_s, 1e-6, 1 - 1e-6)))
    a_std = (X4[:, a_idx] - X4[tr, a_idx].mean()) / (X4[tr, a_idx].std() + 1e-6)
    Xg = np.stack([s_logit, a_std], 1)
    clf_g = LogisticRegression(max_iter=2000, class_weight="balanced", C=1.0).fit(Xg[tr], y[tr])
    score_g = clf_g.predict_proba(Xg)[:, 1]
    eval_student("G_gated_fusion_student_plus_framediff", score_g, tune_on_train(score_g))
    results["gate_coef"] = {"student_logit": round(float(clf_g.coef_[0][0]), 4), "framediff_z": round(float(clf_g.coef_[0][1]), 4),
                            "intercept": round(float(clf_g.intercept_[0]), 4)}

    # reference baselines (from prior results)
    dino_b = json.loads((ROOT / "results" / "game_dino_baseline.json").read_text(encoding="utf-8"))
    base = json.loads((ROOT / "results" / "game_baselines_4frame.json").read_text(encoding="utf-8"))
    results["references"] = {"A_framediff_heldout": base["baselines"]["A_framediff"]["semantic_heldout"],
                             "C_s8cnn_heldout": base["baselines"]["C_s8cnn"]["semantic_heldout"],
                             "LR8_4frame_probe_heldout": base["baselines"]["LR8_4frame_probe"]["semantic_heldout"],
                             "DINOv2_LR_emb_diff_probe_heldout": dino_b["probe"]["LR_emb_diff_probe"]["semantic_heldout"]}

    # export best student (soft model) as float32 npz + int8 quantized + JSON metadata with parity vectors
    models_dir = ROOT / "models"; models_dir.mkdir(exist_ok=True)
    np.savez_compressed(models_dir / "student_image_linear_fp32.npz", w=mm["w"].astype(np.float32), b=np.float32(mm["b"]),
                        mu=mm["mu"].astype(np.float32), sd=mm["sd"].astype(np.float32))
    qm = quantize_int8(mm)
    np.savez_compressed(models_dir / "student_image_linear_int8.npz", wq=qm["wq"], scale=np.float32(qm["scale"]),
                        b=np.float32(mm["b"]), mu=qm["mu"].astype(np.float32), sd=qm["sd"].astype(np.float32))
    p_fp = predict(mm, Xs); p_q = predict_q(qm, Xs)
    # parity vectors: 16 held-out windows
    ho_idx = np.where(ho)[0][:16]
    rows = []
    for i in ho_idx:
        rows.append({"window_id": metas[i]["window_id"], "prob_fp32": float(p_fp[i]), "prob_int8": float(p_q[i]),
                     "abs_diff": abs(float(p_fp[i]) - float(p_q[i]))})
    with (models_dir / "parity_vectors.tsv").open("w", encoding="utf-8") as f:
        f.write("window_id\tprob_fp32\tprob_int8\tabs_diff\n")
        for r in rows:
            f.write(f"{r['window_id']}\t{r['prob_fp32']:.7f}\t{r['prob_int8']:.7f}\t{r['abs_diff']:.7f}\n")
    fp_bytes = (models_dir / "student_image_linear_fp32.npz").stat().st_size
    q_bytes = (models_dir / "student_image_linear_int8.npz").stat().st_size
    results["student_model"] = {"dim": int(Xs.shape[1]), "fp32_npz_bytes": fp_bytes, "int8_npz_bytes": q_bytes,
                                "fp32_float_bytes": int(4 * (len(mm["w"]) + 2 + 2 * len(mm["w"]))),
                                "int8_float_bytes": int(len(qm["wq"]) + 4 * (1 + 2 + 2 * len(mm["w"]))),
                                "parity_vectors": len(rows), "max_abs_prob_diff_fp32_vs_int8": round(max(r["abs_diff"] for r in rows), 6),
                                "under_10mb": True, "dtype": "linear model on pooled frame-diff features",
                                "feature_extraction": f"3 transitions x {GH}x{GW} pooled abs RGB diff + 16 global stats from 4 frames (160x90 resize)"}
    (ROOT / "results" / "game_distill_dino.json").write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with (ROOT / "results" / "game_distill_dino.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["method", "subset", "n", "n_pos", "auroc", "auroc_ci95", "threshold", "precision", "recall", "specificity", "f1"])
        for mname, m in results["methods"].items():
            for sub in ("heldout_semantic", "test_title", "unseen_extra", "synthetic", "natural_proxy"):
                r = m[sub]
                w.writerow([mname, sub, r["n"], r["n_pos"], r["auroc"], json.dumps(r["auroc_ci95"]), r["threshold"], r["precision"], r["recall"], r["specificity"], r["f1"]])
        t = results["teacher"]["heldout"]
        w.writerow(["TEACHER_DINOv2_probe", "heldout_semantic", t["n"], t["n_pos"], t["auroc"], json.dumps(t["auroc_ci95"]), t["threshold"], t["precision"], t["recall"], t["specificity"], t["f1"]])
    print("DONE", round(__import__("time").time() - t0, 1), "s; model bytes fp32", fp_bytes, "int8", q_bytes, "max parity diff", results["student_model"]["max_abs_prob_diff_fp32_vs_int8"])


if __name__ == "__main__":
    main()

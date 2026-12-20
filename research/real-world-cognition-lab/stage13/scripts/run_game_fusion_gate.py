#!/usr/bin/env python3
"""Stage 13 Phase 3 (G family): gated fusion of the DINOv2-small embedding-change teacher with existing 4-frame cues.

Teacher: LR probe on [mean(DINOv2 emb), |e4-e3|] trained on train_title semantic windows (C=0.2 primary; C sweep sensitivity).
Gate: logistic regression on [teacher logit, z(frame-diff A), optionally z(S8-CNN C), z(ScreenChange B), z(LR8)].
Selection: gate C chosen by TRAIN-title F1 only (held-out never used for selection); held-out metrics reported for the selected gate.
Outputs: results/game_fusion_gate.json (+ rows printed for ABLATION_RESULTS.csv).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "inputs" / "prior" / "stage10" / "scripts"))
import s10_common as C  # noqa: E402


def best_f1_thr(y, s):
    best = (-1.0, 0.5)
    for t in np.unique(s):
        pr = (s >= t).astype(int)
        tp = int(((pr == 1) & (y == 1)).sum()); fp = int(((pr == 1) & (y == 0)).sum()); fn = int(((pr == 0) & (y == 1)).sum())
        f1 = 2 * tp / max(1, 2 * tp + fp + fn)
        if f1 > best[0]:
            best = (f1, float(t))
    return best


def metrics(y, s, t):
    pred = (s >= t).astype(int)
    tp = int(((pred == 1) & (y == 1)).sum()); fp = int(((pred == 1) & (y == 0)).sum())
    fn = int(((pred == 0) & (y == 1)).sum()); tn = int(((pred == 0) & (y == 0)).sum())
    p = tp / max(1, tp + fp); r = tp / max(1, tp + fn); sp = tn / max(1, tn + fp)
    return {"n": int(len(y)), "n_pos": int(y.sum()), "auroc": round(float(C.auroc(y, s)), 4), "threshold": round(float(t), 5),
            "precision": round(p, 4), "recall": round(r, 4), "specificity": round(sp, 4),
            "f1": round(2 * p * r / max(1e-9, p + r), 4), "tp": tp, "fp": fp, "fn": fn, "tn": tn}


def main():
    z = np.load(ROOT / "fixtures" / "game_windows_v13.npz", allow_pickle=True)
    metas = json.loads(str(z["meta_json"]))
    dino = np.load(ROOT / "results" / "game_dino_features.npz", allow_pickle=True)
    E = dino["embeddings"].astype(np.float32)
    En = E / (np.linalg.norm(E, axis=-1, keepdims=True) + 1e-8)
    Xe = np.concatenate([En.mean(1), np.abs(En[:, 3] - En[:, 2])], 1)
    wf = np.load(ROOT / "results" / "game_window_features_4frame.npz", allow_pickle=True)
    X4 = wf["X"]; F4 = [str(x) for x in wf["feats"]]
    src = np.array([m["source"] for m in metas], dtype=object); split = np.array([m.get("split", "") for m in metas], dtype=object)
    y = np.array([-1 if m.get("label_important") is None else int(m["label_important"]) for m in metas], int)
    sem = (src == "semantic_event") | (src == "semantic_negative"); tr = sem & (split == "train_title"); ho = sem & (split != "train_title")

    def zs(x):
        return (x - x[tr].mean()) / (x[tr].std() + 1e-6)

    a = zs(X4[:, F4.index("A_framediff")]); c_ = zs(X4[:, F4.index("C_s8cnn")]); b_ = zs(X4[:, F4.index("B_screenchange")])
    base_idx = [F4.index(k) for k in ["A_framediff", "B_screenchange", "F_hud", "C_s8cnn", "D_s9cnn", "E_gameui_imp", "P_ocr_cue", "N_ocr_nchg"]]
    Xb = X4[:, base_idx]; mu = Xb[tr].mean(0); sd = Xb[tr].std(0) + 1e-6
    lr8 = LogisticRegression(max_iter=2000, class_weight="balanced", C=1.0).fit((Xb[tr] - mu) / sd, y[tr]).predict_proba((Xb - mu) / sd)[:, 1]
    lr8z = zs(lr8)

    res = {"schema": "engawa-stage13-game-fusion-gate-v1", "n_heldout": int(ho.sum()), "n_train": int(tr.sum()),
           "teacher_c_sweep": {}, "gates": {}, "selected_by_train_f1": None,
           "note": "Gate selection by train_title F1 only; held-out (test_title+unseen_extra) never used for selection. Labels analyst/OCR-assisted, NOT human GT."}
    # teacher C sweep
    teacher_probs = {}
    for c in (0.05, 0.1, 0.2, 0.5, 1.0, 2.0):
        clf = LogisticRegression(max_iter=4000, class_weight="balanced", C=c).fit(Xe[tr], y[tr])
        p = clf.predict_proba(Xe)[:, 1]
        tf1, tt = best_f1_thr(y[tr], p[tr])
        res["teacher_c_sweep"][f"C={c}"] = {"train_f1": round(tf1, 4), "heldout": metrics(y[ho], p[ho], tt)}
        teacher_probs[c] = p
    p = teacher_probs[0.2]
    plog = np.log(np.clip(p, 1e-6, 1 - 1e-6) / (1 - np.clip(p, 1e-6, 1 - 1e-6)))
    res["teacher_primary_C0.2"] = res["teacher_c_sweep"]["C=0.2"]
    candidates = []
    for name, cols in [("teacher+frame_diff", [plog, a]), ("teacher+frame_diff+s8cnn", [plog, a, c_]),
                       ("teacher+frame_diff+s8cnn+B", [plog, a, c_, b_]), ("teacher+LR8", [plog, lr8z])]:
        Xg = np.stack(cols, 1)
        for cg in (0.05, 0.2, 0.5, 1.0, 2.0):
            g = LogisticRegression(max_iter=3000, class_weight="balanced", C=cg).fit(Xg[tr], y[tr])
            s = g.predict_proba(Xg)[:, 1]
            tf1, tt = best_f1_thr(y[tr], s[tr])
            rec = {"name": name, "gate_C": cg, "train_f1": round(tf1, 4), "gate_coef": [round(float(x), 4) for x in g.coef_[0]],
                   "gate_intercept": round(float(g.intercept_[0]), 4), "heldout": metrics(y[ho], s[ho], tt)}
            res["gates"][f"{name}|C={cg}"] = rec
            candidates.append((tf1, rec))
    best = max(candidates, key=lambda x: x[0])[1]
    res["selected_by_train_f1"] = {"key": f"{best['name']}|C={best['gate_C']}", **best}
    (ROOT / "results" / "game_fusion_gate.json").write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for k, v in res["teacher_c_sweep"].items():
        print("teacher", k, "heldout", v["heldout"]["auroc"], v["heldout"]["precision"], v["heldout"]["recall"], v["heldout"]["f1"])
    print("SELECTED (train F1):", res["selected_by_train_f1"]["key"], "-> heldout", res["selected_by_train_f1"]["heldout"])
    for k, v in sorted(res["gates"].items(), key=lambda kv: -kv[1]["train_f1"])[:6]:
        print(" gate", k, "trainF1", v["train_f1"], "heldout", v["heldout"]["auroc"], v["heldout"]["precision"], v["heldout"]["recall"], v["heldout"]["f1"])


if __name__ == "__main__":
    main()

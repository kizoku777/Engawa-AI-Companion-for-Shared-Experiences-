"""Stage 10.6 Phase 4/5 CPU evaluation on teacher_windows_v2 (294 windows):
cheap frame features A/B/F + Stage10 C/D/G + OCR cues computed uniformly from each window's 4 stored JPEG frames
(resized to 160x90) -> baseline evaluation + supervised student candidates (no VLM teacher distillation).

Splits: train (73 windows) for fitting, val (58) for threshold selection, final_test (93) report-only untouched.
Outputs: results/v2_window_eval.json, results/v2_window_rows.json (compact window feature rows; no images)
"""
from __future__ import annotations
import io, json, os, sys, time
from pathlib import Path
import numpy as np
from PIL import Image
import torch
from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.neural_network import MLPClassifier
from sklearn.linear_model import LogisticRegression
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import s10_6_common as S
import s10_common as C
from stage10_gpu_core import frame_feature_row, S8FrameCNN, load_s9_cnn, s8_cnn_input_pair, s8_predict_pairs, GameUINet, device

FEATURES = ["A_max", "A_last", "B_max", "F_max", "C_max", "D_max", "G_imp_max", "G_imp_last", "G_maxprob_last", "G_entropy_last", "ocr_cue", "ocr_nnum"]


def metrics(y, s, th):
    pred = (s >= th).astype(int); bm = C.binary_metrics(y, pred)
    a = C.auroc(y, s)
    return {"n": int(len(y)), "pos": int(y.sum()), "auroc": None if a is None else round(float(a), 4),
            "auroc_ci95": C.bootstrap_ci(y, s, lambda a_, b_: C.auroc(a_, b_), n_boot=300) if a is not None else [None, None],
            "precision": bm["precision"], "recall": bm["recall"], "f1": bm["f1"], "tp": bm["tp"], "fp": bm["fp"], "fn": bm["fn"], "tn": bm["tn"], "threshold": round(float(th), 4)}


def main():
    t0 = time.time(); torch.set_num_threads(max(1, os.cpu_count() or 1))
    z = np.load(S.FIX / "teacher_windows_v2.npz", allow_pickle=True); metas = json.loads(str(z["meta_json"])); frames = z["frames_jpeg"]
    s8 = S8FrameCNN(); ck = torch.load(S.S10 / "inputs/reused_stage9/s8_vis_cnn.pt", map_location="cpu", weights_only=False); s8.load_state_dict(ck["state_dict"]); s8.to(device).eval()
    s9 = load_s9_cnn(S.S10 / "inputs/reused_stage9/s9_vis_cnn.pt")
    gck = torch.load(S.S10 / "weights/gameui_net_fp32.pt", map_location="cpu", weights_only=False); g = GameUINet(int(gck.get("n_classes", len(C.EVENTS))), int(gck.get("base", 24))).to(device).eval(); g.load_state_dict(gck["state_dict"])
    rows = []
    # Synthetic & natural proxy windows in fixture have no video_key/t_s and use Stage10 4-frame sequences; semantic/proxy use 4 JPEGs.
    for wi, m in enumerate(metas):
        ims = [np.asarray(Image.open(io.BytesIO(bytes(frames[wi, t]))).convert("RGB").resize((160, 90), Image.BICUBIC)) for t in range(4)]
        pairs = np.stack([s8_cnn_input_pair(ims[t - 1], ims[t]) for t in (1, 2, 3)], 0)
        C_ = s8_predict_pairs(s8, pairs)
        A_ = []; B_ = []; F_ = []; D_ = []; Gimp = []; Gmax = []; Gent = []
        for t in (1, 2, 3):
            r = frame_feature_row(ims[t - 1], ims[t], ocr_text=None)
            A_.append(r["frame_diff"]); B_.append(r["sc_conf"] if r["sc_important"] else r["sc_conf"] * 0.35); F_.append(r["hud_border_minus_center"] * 4.0 + r["hud_edge_delta"] * 1.5)
            cur = torch.from_numpy(ims[t].astype(np.float32) / 255.0).permute(2, 0, 1)[None].to(device); prev = torch.from_numpy(ims[t - 1].astype(np.float32) / 255.0).permute(2, 0, 1)[None].to(device)
            df = (cur - prev).abs().mean(1, keepdim=True)
            with torch.no_grad():
                dprob = float(torch.sigmoid(s9(torch.cat([cur, prev, df], 1))).reshape(-1).item())
                cl, imp, _ = g(torch.cat([cur, prev, df], 1)); pr = torch.softmax(cl.float(), -1)[0].cpu().numpy(); ip = float(torch.sigmoid(imp.float()).reshape(-1).item())
            D_.append(dprob); Gimp.append(ip); Gmax.append(float(pr.max())); Gent.append(float(-(pr * np.log(np.clip(pr, 1e-6, 1.0))).sum()))
        # OCR features from last OCR text + previous
        ocr_last = " ".join((m.get("ocr_texts") or ["", "", "", ""])[-2:]) if m.get("ocr_texts") else ""
        of = C.ocr_rule_features(ocr_last)
        feat = {"A_max": max(A_), "A_last": A_[-1], "B_max": max(B_), "F_max": max(F_), "C_max": float(np.max(C_)), "D_max": max(D_), "G_imp_max": max(Gimp), "G_imp_last": Gimp[-1],
                "G_maxprob_last": Gmax[-1], "G_entropy_last": Gent[-1], "ocr_cue": float(of["cue_count"]), "ocr_nnum": float(of["n_numbers"])}
        rows.append({"window_id": m["window_id"], "source": m.get("source"), "split": m.get("split"), "tier": m.get("tier", ""), "video_key": m.get("video_key"), "game": m.get("game"),
                     "label": int(m.get("label_important", 0)), "label_event": m.get("label_event", "none"), **feat})
        if len(rows) % 50 == 0: print("processed", len(rows), flush=True)
    S.sj(S.RES / "v2_window_rows.json", rows)
    print("feature extraction done", round(time.time() - t0, 1), "s", flush=True)
    # ---------- baseline / candidate evaluation ----------
    def masks():
        tr = np.array([r["split"] == "train" for r in rows]); va = np.array([r["split"] == "val" for r in rows]); te = np.array([r["split"] == "final_test" for r in rows])
        return tr, va, te
    tr, va, te = masks(); y = np.array([r["label"] for r in rows], int)
    src = np.array([r["source"] for r in rows], dtype=object); sp = np.array([r["split"] for r in rows], dtype=object)
    out = {"schema": "engawa-stage10_6-v2-window-eval", "n_windows": len(rows), "counts": {s: int((sp == s).sum()) for s in sorted(set(sp))},
           "features": FEATURES, "baselines": {}, "candidates": {}, "protocol": "features computed uniformly from 4 stored JPEG frames per window resized 160x90; train split fits, val selects threshold, final_test report-only; labels are analyst/proxy (not human GT)"}
    def tune_thr(yv, sv):
        th, _, _ = C.best_threshold(yv, sv, "f1"); return th
    # evaluation subsets: final_test analyst semantic (semantic_event vs semantic_negative), final_test all, final_test proxy (proxy_event vs semantic_negative)
    def eval_set(scores, name, kind="baseline", **extra):
        res = {}
        subsets = {
            "final_test_analyst": te & np.isin(src, ["semantic_event", "semantic_negative"]),
            "final_test_all": te,
            "final_test_proxy": te & np.isin(src, ["proxy_event", "semantic_negative"]),
            "val_analyst": va & np.isin(src, ["semantic_event", "semantic_negative"]),
            "synthetic": sp == "synthetic_unknown_template",
        }
        for sname, m in subsets.items():
            if m.sum() == 0 or len(set(y[m].tolist())) < 2:
                res[sname] = {"n": int(m.sum()), "pos": int(y[m].sum())}; continue
            res[sname] = metrics(y[m], scores[m], extra.get("threshold", 0.5))
        return res
    # Baselines: threshold tuned on val (all val windows, both tiers), unless constant
    val_mask = va
    for f in ["A_max", "A_last", "B_max", "F_max", "C_max", "D_max", "G_imp_max", "G_imp_last", "ocr_cue", "ocr_nnum"]:
        s = np.array([r[f] for r in rows], float)
        th = tune_thr(y[val_mask], s[val_mask]) if len(set(y[val_mask].tolist())) > 1 else 0.5
        out["baselines"][f] = eval_set(s, f, threshold=th)
    # Rule state machine: score = max(normalized A_max, F_max, G_imp_max) using train quantiles
    qt = lambda arr: float(np.quantile(arr, 0.95) + 1e-9)
    A = np.array([r["A_max"] for r in rows]); F = np.array([r["F_max"] for r in rows]); Gp = np.array([r["G_imp_max"] for r in rows])
    qa = qt(A[tr]); qf = qt(F[tr]); rule_score = np.maximum.reduce([A / qa, F / qf, Gp])
    th_rule = tune_thr(y[val_mask], rule_score[val_mask]); out["candidates"]["state_machine_maxAFG"] = eval_set(rule_score, "rule", threshold=th_rule)
    # supervised candidates
    X = np.stack([[r[f] for f in FEATURES] for r in rows], 0); yall = y
    # normalize using train
    mu = X[tr].mean(0); sd = X[tr].std(0) + 1e-6; Xn = (X - mu) / sd
    candidates = {
        "decision_tree": DecisionTreeClassifier(max_depth=4, min_samples_leaf=4, class_weight="balanced", random_state=1),
        "hist_gbdt": HistGradientBoostingClassifier(max_iter=80, max_leaf_nodes=15, learning_rate=0.08, l2_regularization=1.0, random_state=2, early_stopping=False),
        "mlp_32_16": MLPClassifier(hidden_layer_sizes=(32, 16), max_iter=600, random_state=3, alpha=1e-3),
        "logistic_l2": LogisticRegression(max_iter=1000, C=0.5, class_weight="balanced"),
    }
    for name, clf in candidates.items():
        try:
            Xin = np.nan_to_num(Xn) if name != "hist_gbdt" else np.nan_to_num(X)
            clf.fit(Xin[tr], yall[tr])
            p = clf.predict_proba(Xin)[:, 1]; th = tune_thr(yall[va], p[va])
            out["candidates"][name] = eval_set(p, name, threshold=th)
            out["candidates"][name]["params_estimate"] = (int(sum(np.prod(w.shape) for w in [clf.coefs_[i] for i in range(len(clf.coefs_))])) if name == "mlp_32_16" else None)
            print(name, "val AUROC", round(float(C.auroc(yall[va], p[va])), 4), "final_test_all AUROC", out["candidates"][name]["final_test_all"].get("auroc"), "final analyst", out["candidates"][name]["final_test_analyst"].get("auroc"), flush=True)
        except Exception as e:
            out["candidates"][name] = {"error": repr(e)[:250]}
    for k, v in out["baselines"].items():
        print("base", k, "final analyst AUROC", v["final_test_analyst"].get("auroc"), "final all", v["final_test_all"].get("auroc"), "val", v["val_analyst"].get("auroc"), flush=True)
    out["elapsed_s"] = round(time.time() - t0, 1); S.sj(S.RES / "v2_window_eval.json", out)
    print("V2_EVAL_DONE", out["elapsed_s"], flush=True)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Stage 13 Phase 1/2: baseline features on the expanded 4-frame game window fixture (377 windows) and held-out scoring.

Compares existing cheap baselines on the SAME 4-frame evidence given to teachers:
  A frame-diff | B ScreenChangeAnalyzer | F HUD region tracking | C S8-CNN | D S9-CNN | E GameUI-Net
  P OCR keyword cue (Phase 1 OCR cache) | N OCR numeric-change
  LR logistic-regression probe on train-title semantic windows (NOT a teacher-distilled model)
Protocol: train on train_title semantic windows (threshold at max F1), evaluate on held-out titles.
Labels are analyst/OCR-assisted annotations (NOT human GT); synthetic labels come from the Stage 10 simulator and
natural_proxy labels are OCR numeric-change proxies (NOT human GT).

Outputs: results/game_baselines_4frame.json, results/game_baselines_4frame.csv, results/game_window_features_4frame.npz
"""
from __future__ import annotations

import collections
import csv
import io
import json
import os
import sys
import time
from pathlib import Path

import numpy as np
import torch
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
PRIOR10 = ROOT / "inputs" / "prior" / "stage10"
os.environ.setdefault("S10_ROOT", str(PRIOR10))
sys.path.insert(0, str(PRIOR10 / "scripts"))
import s10_common as C  # noqa: E402
from stage10_gpu_core import (  # noqa: E402
    GameUINet, S8FrameCNN, load_s9_cnn, s8_cnn_input_pair, s8_predict_pairs,
)

torch.set_num_threads(max(1, os.cpu_count() or 1))
TRAIN_SPLIT = "train_title"
FEATS = ["A_framediff", "B_screenchange", "F_hud", "C_s8cnn", "D_s9cnn", "E_gameui_imp",
         "P_ocr_cue", "N_ocr_nchg", "A_framediff_max3"]


def decode_frames(row):
    out = []
    for jb in row:
        im = Image.open(io.BytesIO(jb)).convert("RGB").resize((160, 96), Image.BICUBIC)
        out.append(np.asarray(im))
    return out


@torch.no_grad()
def main():
    t0 = time.time()
    z = np.load(ROOT / "fixtures" / "game_windows_v13.npz", allow_pickle=True)
    metas = json.loads(str(z["meta_json"]))
    frames = z["frames_jpeg"]
    s8 = S8FrameCNN()
    ck8 = torch.load(PRIOR10 / "weights" / "s8_vis_cnn.pt", map_location="cpu", weights_only=False)
    s8.load_state_dict(ck8["state_dict"])
    s8.eval()
    s9 = load_s9_cnn(str(PRIOR10 / "weights" / "s9_vis_cnn.pt"))
    ckg = torch.load(PRIOR10 / "weights" / "gameui_net_fp32.pt", map_location="cpu", weights_only=False)
    gnet = GameUINet(int(ckg.get("n_classes", len(C.EVENTS))), int(ckg.get("base", 24)))
    gnet.load_state_dict(ckg["state_dict"])
    gnet.eval()
    reverse = {"attack": "damage", "repeated_failure": "retry"}

    n = len(metas)
    X = np.zeros((n, len(FEATS)), np.float32)
    extra = {"g_pred_event": [], "g_max_prob": [], "ocr_cues": []}
    for i in range(n):
        fr = decode_frames(frames[i])
        pairs = [(fr[k], fr[k + 1]) for k in range(3)]
        # per-transition classic features
        scs = []
        huds = []
        fds = []
        for prev, cur in pairs:
            pf = prev.astype(np.float32) / 255.0
            cf = cur.astype(np.float32) / 255.0
            fds.append(float(np.abs(cf - pf).mean()))
            gp = C._luma_grid(prev, 64, 36)
            gc = C._luma_grid(cur, 64, 36)
            scs.append(C.screen_change_analyze(gp, gc))
            huds.append(C.hud_region_features(prev, cur))
        pA = pairs[2]
        # last-transition features
        sc = scs[2]
        hud = huds[2]
        B = float(sc["confidence"] if sc["important"] else sc["confidence"] * 0.35)
        F = float(hud["border_minus_center"] * 4.0 + hud["edge_delta"] * 1.5)
        pair8 = s8_cnn_input_pair(pA[0], pA[1])[None]
        Cscore = float(s8_predict_pairs(s8, pair8)[0])
        cur = torch.from_numpy(pA[1].astype(np.float32) / 255.0).permute(2, 0, 1)[None]
        prev = torch.from_numpy(pA[0].astype(np.float32) / 255.0).permute(2, 0, 1)[None]
        df = (cur - prev).abs().mean(1, keepdim=True)
        Dscore = float(torch.sigmoid(s9(torch.cat([cur, prev, df], 1))).reshape(-1)[0])
        cl, imp, _ = gnet(torch.cat([cur, prev, df], 1))
        pr = torch.softmax(cl.float(), -1)[0].numpy()
        g_imp = float(torch.sigmoid(imp.float()).reshape(-1)[0])
        g_cls = int(pr.argmax())
        m = metas[i]
        texts = m.get("ocr_texts") or []
        cues = []
        nums = []
        for txt in texts:
            of = C.ocr_rule_features(txt or "")
            cues.append(float(of["cue_count"]))
            nums.append(tuple(sorted(of["numbers"])))
        P = max(cues) if cues else 0.0
        Nchg = 1.0 if len(nums) >= 2 and nums[-1] != nums[-2] else 0.0
        X[i] = [fds[2], B, F, Cscore, Dscore, g_imp, P, Nchg, max(fds)]
        extra["g_pred_event"].append(reverse.get(C.EVENTS[g_cls], C.EVENTS[g_cls]))
        extra["g_max_prob"].append(float(pr.max()))
        extra["ocr_cues"].append(cues)
        if (i + 1) % 50 == 0:
            print(f"[baselines] {i + 1}/{n} elapsed={time.time() - t0:.1f}s", flush=True)

    src = np.array([m["source"] for m in metas], dtype=object)
    split = np.array([m.get("split", "") for m in metas], dtype=object)
    lab_ev = np.array([str(m.get("label_event", "")) for m in metas], dtype=object)
    y = np.array([-1 if m.get("label_important") is None else int(m["label_important"]) for m in metas], int)
    sem = (src == "semantic_event") | (src == "semantic_negative")
    tr = sem & (split == TRAIN_SPLIT)
    ho = sem & (split != TRAIN_SPLIT)
    y_all = y.copy()
    lab_imp = np.array([m.get("label_important") for m in metas], dtype=object)
    np.savez_compressed(ROOT / "results" / "game_window_features_4frame.npz", X=X, feats=np.array(FEATS),
                        window_id=np.array([m["window_id"] for m in metas]),
                        source=src, split=split, label_event=lab_ev, label_important=lab_imp, y=y,
                        g_pred_event=np.array(extra["g_pred_event"]), g_max_prob=np.array(extra["g_max_prob"], np.float32))

    def eval_scores(name, s):
        out = {"method": name}
        # threshold tuning on train-title semantic windows
        th, vf1 = None, None
        best = (-1.0, None)
        for t in np.unique(s[tr]):
            pred = (s[tr] >= t).astype(int)
            tp = int(((pred == 1) & (y[tr] == 1)).sum()); fp = int(((pred == 1) & (y[tr] == 0)).sum())
            fn = int(((pred == 0) & (y[tr] == 1)).sum())
            prec = tp / max(1, tp + fp); rec = tp / max(1, tp + fn)
            f1 = 2 * prec * rec / max(1e-9, prec + rec)
            if f1 > best[0]:
                best = (f1, float(t))
        th, vf1 = best[1], best[0]
        out["threshold_train_title"] = th
        out["train_f1_at_thr"] = round(vf1, 4)

        def subset(mask, label=""):
            yy = y[mask]; ss = s[mask]
            pred = (ss >= th).astype(int)
            tp = int(((pred == 1) & (yy == 1)).sum()); fp = int(((pred == 1) & (yy == 0)).sum())
            fn = int(((pred == 0) & (yy == 1)).sum()); tn = int(((pred == 0) & (yy == 0)).sum())
            prec = tp / max(1, tp + fp); rec = tp / max(1, tp + fn); spec = tn / max(1, tn + fp)
            f1 = 2 * prec * rec / max(1e-9, prec + rec)
            au = C.auroc(yy, ss) if len(set(yy.tolist())) == 2 else None
            ci = None
            if au is not None:
                ci = C.bootstrap_ci(yy, ss, lambda a_, b_: C.auroc(a_, b_), n_boot=300)
            return {"subset": label, "n": int(mask.sum()), "n_pos": int(yy.sum()), "n_neg": int((yy == 0).sum()),
                    "auroc": None if au is None else round(float(au), 4), "auroc_ci95": ci,
                    "precision": round(prec, 4), "recall": round(rec, 4), "specificity": round(spec, 4),
                    "f1": round(f1, 4), "tp": tp, "fp": fp, "fn": fn, "tn": tn}
        out["semantic_heldout"] = subset(ho, "semantic_heldout (test_title+unseen_extra)")
        out["semantic_test_title"] = subset(sem & (split == "test_title"), "semantic_test_title")
        out["semantic_unseen_extra"] = subset(sem & (split == "unseen_extra_title"), "semantic_unseen_extra")
        out["semantic_train_title"] = subset(tr, "semantic_train_title")
        out["synthetic"] = subset(src == "synthetic_onset", "synthetic_unknown_template")
        out["natural_proxy"] = subset(src == "natural_proxy", "natural_proxy")
        cand = src == "candidate_unlabeled"
        out["candidates_above_threshold"] = {"n": int(cand.sum()), "n_above": int((s[cand] >= th).sum()),
                                              "mean_score": round(float(s[cand].mean()), 4) if cand.any() else None}
        # per-event-type recall on held-out semantic events at train threshold
        per_type = {}
        for et in sorted(set(lab_ev[sem & (y == 1)])):
            msk = sem & (y == 1) & (lab_ev == et) & (split != TRAIN_SPLIT)
            if msk.any():
                per_type[str(et)] = {"n": int(msk.sum()), "recall_at_thr": round(float((s[msk] >= th).mean()), 3)}
        out["per_event_type_recall_heldout"] = per_type
        return out

    results = {"schema": "engawa-stage13-game-baselines-4frame-v1",
               "fixture_windows": n, "feature_names": FEATS,
               "label_source": "analyst/OCR-assisted annotations (NOT human GT); synthetic simulator labels; natural_proxy OCR numeric-change proxies",
               "protocol": "threshold chosen on train_title semantic windows (max F1); held-out = test_title + unseen_extra_title",
               "baselines": {}, "prior_stage10_5_reference": {}}
    for j, f in enumerate(FEATS):
        results["baselines"][f] = eval_scores(f, X[:, j])
        h = results["baselines"][f]["semantic_heldout"]
        print(f"{f:18s} heldout AUROC={h['auroc']} P/R/F1={h['precision']}/{h['recall']}/{h['f1']} file")
    # LR probe on train-title semantic windows using 8 base features (no teacher labels)
    from sklearn.linear_model import LogisticRegression
    base_idx = [FEATS.index(k) for k in ["A_framediff", "B_screenchange", "F_hud", "C_s8cnn", "D_s9cnn", "E_gameui_imp", "P_ocr_cue", "N_ocr_nchg"]]
    Xb = X[:, base_idx]
    mu = Xb[tr].mean(0); sd = Xb[tr].std(0) + 1e-6
    clf = LogisticRegression(max_iter=2000, class_weight="balanced", C=1.0).fit((Xb[tr] - mu) / sd, y[tr])
    s_lr = np.zeros(n, np.float32)
    s_lr[:] = clf.predict_proba((Xb - mu) / sd)[:, 1]
    results["baselines"]["LR8_4frame_probe"] = eval_scores("LR8_4frame_probe", s_lr)
    results["baselines"]["LR8_4frame_probe"]["features"] = [FEATS[k] for k in base_idx]
    h = results["baselines"]["LR8_4frame_probe"]["semantic_heldout"]
    print(f"LR8_4frame_probe  heldout AUROC={h['auroc']} P/R/F1={h['precision']}/{h['recall']}/{h['f1']}")
    # prior Stage 10.5 reference numbers
    prior_path = ROOT / "inputs" / "prior" / "stage10_5" / "results" / "semantic_eval.json"
    if prior_path.exists():
        p = json.loads(prior_path.read_text(encoding="utf-8"))
        for k, v in p.get("baselines_heldout", {}).items():
            results["prior_stage10_5_reference"][k] = {kk: v.get(kk) for kk in
                ("auroc_heldout", "auroc_heldout_ci95", "precision", "recall", "f1", "threshold_train_title")}
        if "student_probe" in p:
            results["prior_stage10_5_reference"]["student_LR_semantic"] = {
                kk: p["student_probe"]["LR_8feat_semantic_train_titles"].get(kk) for kk in
                ("auroc_heldout", "precision", "recall", "f1", "threshold_train_title")}
        results["prior_stage10_5_context"] = {"n_windows_used": p.get("n_windows_used"), "n_events_used": p.get("n_events_used"),
                                              "n_negatives_used": p.get("n_negatives_used")}
    (ROOT / "results" / "game_baselines_4frame.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    fields = ["method", "subset", "n", "n_pos", "n_neg", "auroc", "auroc_ci95", "precision", "recall", "specificity", "f1", "tp", "fp", "fn", "tn"]
    with (ROOT / "results" / "game_baselines_4frame.csv").open("w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        wr.writeheader()
        for m, r in results["baselines"].items():
            for sk in ("semantic_heldout", "semantic_test_title", "semantic_unseen_extra", "semantic_train_title", "synthetic", "natural_proxy"):
                s = dict(r[sk]); s["method"] = m; s["auroc_ci95"] = json.dumps(s["auroc_ci95"]) if s.get("auroc_ci95") else ""
                wr.writerow({k: ("" if s.get(k) is None else s.get(k)) for k in fields})
    print("done elapsed", round(time.time() - t0, 1), "s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Fusion feature-subset ablation for H (synthetic test_known + test_unknown).

Recomputes the deterministic calibration/eval clips, GameUI-Net probabilities, A/B/F/E features, and trains the
same clip-level logistic regression used for H with subsets of the 11 fusion features.
Run after stage10_gpu_core.py (uses weights/gameui_net_fp32.pt):
  python -X utf8 scripts/ablation_fusion.py
Writes results/fusion_ablation.json.
"""
from __future__ import annotations
import json, os, sys, time
from pathlib import Path
import numpy as np
ROOT = Path(os.environ.get("S10_ROOT", Path(__file__).resolve().parent.parent))
SCRIPTS = ROOT / "scripts"; sys.path.insert(0, str(SCRIPTS))
import s10_common as C
from stage10_gpu_core import (generate_clips, ocr_image, extract_frame_features, GameUINet, clip_predictions, log)
from sklearn.linear_model import LogisticRegression
import torch

FEATURE_NAMES = ["imp_g", "cls_max_g", "cls_ent_g", "frame_diff", "sc_conf", "sc_hud", "hud_border_minus_center",
                 "hud_edge_delta", "hud_global_mae", "ocr_cue_x0.1", "ocr_num_count_x0.05"]
VARIANTS = {
    "G_only": [0, 1, 2],
    "G+A_frame_diff": [0, 1, 2, 3],
    "G+B_screen_change": [0, 1, 2, 4, 5],
    "G+F_hud_tracking": [0, 1, 2, 6, 7, 8],
    "G+E_ocr": [0, 1, 2, 9, 10],
    "G+A+B+F": list(range(0, 9)),
    "G+A+B+F+E_full_H": list(range(0, 11)),
    "no_G_A+B+F+E": list(range(3, 11)),
}


def feats(rows, cls_all, imp_all):
    out = []
    for rr, cp, ip in zip(rows, cls_all, imp_all):
        ent = float(-(cp * np.log(np.clip(cp, 1e-6, 1.0))).sum())
        out.append([float(ip), float(cp.max()), ent, rr["frame_diff"], rr["sc_conf"], rr["sc_hud"],
                    rr["hud_border_minus_center"], rr["hud_edge_delta"], rr["hud_global_mae"],
                    rr.get("ocr_cue_count", 0) * 0.1, rr.get("ocr_n_numbers", 0) * 0.05])
    return np.array(out, dtype=np.float32)


def main():
    t0 = time.time()
    torch.set_num_threads(max(1, os.cpu_count() or 1))
    ck = torch.load(ROOT / "weights" / "gameui_net_fp32.pt", map_location="cpu", weights_only=False)
    model = GameUINet(int(ck.get("n_classes", len(C.EVENTS))), int(ck.get("base", 24))).eval(); model.load_state_dict(ck["state_dict"])
    splits = {}
    for name, split, per_ev, off in [("val", "val", 4, 0), ("known", "test_known", 6, 0), ("unknown", "test_unknown", 8, 0), ("calib", "train", 4, 5000)]:
        clips, meta = generate_clips(split, per_ev, seed_offset=off)
        texts = [ocr_image(clips[ci, t]) if t in (6, 12) else "" for ci in range(len(clips)) for t in range(clips.shape[1])]
        rows = extract_frame_features(clips, texts=texts)
        _, imp_post, cls_all, imp_all, _ = clip_predictions(model, clips)
        F = feats([r for rr in rows for r in rr], cls_all.reshape(-1, len(C.EVENTS)), imp_all.reshape(-1)).reshape(len(clips), clips.shape[1], 11)
        Xc = F[:, C.ONSET:C.ONSET + 4].max(1)
        y = np.array([m["important"] for m in meta], int)
        splits[name] = (Xc, y)
        log(f"{name}: clips={len(clips)} pos={int(y.sum())} feat={Xc.shape}")
    # evaluation: threshold tuned on val, metrics on known+unknown (and per split)
    Xva, yva = splits["val"]; Xev = np.concatenate([splits["known"][0], splits["unknown"][0]], 0); yev = np.concatenate([splits["known"][1], splits["unknown"][1]], 0)
    Xc, yc = splits["calib"]
    out = {"schema": "engawa-stage10-fusion-ablation-v1", "feature_names": FEATURE_NAMES, "variants": {},
           "y_eval": yev.tolist(), "note": "Synthetic test_known+test_unknown clips; threshold tuned on synthetic val clips; same calibration clips/seed as H_fusion; OCR backend " + str(os.environ.get("S10_OCR_NOTE", "see core"))}
    for name, cols in VARIANTS.items():
        clf = LogisticRegression(max_iter=500, C=1.0, class_weight="balanced").fit(Xc[:, cols], yc)
        sva = clf.predict_proba(Xva[:, cols])[:, 1]; sev = clf.predict_proba(Xev[:, cols])[:, 1]
        th, _, _ = C.best_threshold(yva, sva, "f1")
        bm = C.binary_metrics(yev, (sev >= th).astype(int))
        out["variants"][name] = {"features": [FEATURE_NAMES[i] for i in cols], "n_features": len(cols), "threshold_val_f1": round(th, 4),
                                 "precision": bm["precision"], "recall": bm["recall"], "f1": bm["f1"], "tp": bm["tp"], "fp": bm["fp"], "fn": bm["fn"], "tn": bm["tn"],
                                 "auroc": None if C.auroc(yev, sev) is None else round(C.auroc(yev, sev), 4),
                                 "known_f1": C.binary_metrics(splits["known"][1], (sev[:len(splits["known"][1])] >= th).astype(int))["f1"],
                                 "unknown_f1": C.binary_metrics(splits["unknown"][1], (sev[len(splits["known"][1]):] >= th).astype(int))["f1"]}
        log(f"{name}: P={bm['precision']} R={bm['recall']} F1={bm['f1']} AUROC={out['variants'][name]['auroc']}")
    out["elapsed_s"] = round(time.time() - t0, 1)
    (ROOT / "results" / "fusion_ablation.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    log("fusion ablation done")


if __name__ == "__main__":
    main()

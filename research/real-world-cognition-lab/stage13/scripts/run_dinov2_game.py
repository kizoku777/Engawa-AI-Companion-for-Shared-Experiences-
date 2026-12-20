#!/usr/bin/env python3
"""Stage 13 Phase 1: DINOv2-small (self-supervised, ImageNet-free) frame-change teacher feature extraction.

Runs on CPU or GPU. Computes embeddings of the same 4 frames per window as the VLM teacher and derives frame-change
features (cosine distances / L2 distances between consecutive frames). A linear probe (LogReg) trained on
train_title semantic windows is scored with the same protocol as eval_game_baselines.py (NOT a teacher-distilled model).

Outputs:
  results/game_dino_features.npz   (embeddings N x 4 x D, scalar change features, labels/meta)
  results/game_dino_baseline.json  (+ CSV rows)
  results/dino_env.json
"""
from __future__ import annotations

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
sys.path.insert(0, str(ROOT / "inputs" / "prior" / "stage10" / "scripts"))
import s10_common as C  # noqa: E402

MODEL_ID = "facebook/dinov2-small"
TRAIN_SPLIT = "train_title"
SCALAR = ["dino_cos_dist_last", "dino_cos_dist_max3", "dino_cos_dist_mean3", "dino_l2_last", "dino_l2_max3", "dino_l2_mean3"]


def decode_frames(row):
    out = []
    for jb in row:
        im = Image.open(io.BytesIO(jb)).convert("RGB").resize((224, 224), Image.BICUBIC)
        out.append(im)
    return out


@torch.inference_mode()
def main():
    t0 = time.time()
    device = "cuda" if torch.cuda.is_available() else "cpu"
    from transformers import AutoImageProcessor, AutoModel
    proc = AutoImageProcessor.from_pretrained(MODEL_ID)
    model = AutoModel.from_pretrained(MODEL_ID).to(device).eval()
    env = {"model": MODEL_ID, "device": device, "torch": torch.__version__, "params": sum(p.numel() for p in model.parameters()),
           "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "note": "DINOv2-small embeddings of the 4 fixture frames"}
    (ROOT / "results" / "dino_env.json").write_text(json.dumps(env, indent=2), encoding="utf-8")

    z = np.load(ROOT / "fixtures" / "game_windows_v13.npz", allow_pickle=True)
    metas = json.loads(str(z["meta_json"]))
    frames = z["frames_jpeg"]
    n = len(metas)
    embs = []
    bs = 32
    for s in range(0, n, bs):
        batch_imgs = []
        for i in range(s, min(n, s + bs)):
            batch_imgs.extend(decode_frames(frames[i]))
        inputs = proc(images=batch_imgs, return_tensors="pt")
        inputs = {k: v.to(device) for k, v in inputs.items()}
        out = model(**inputs)
        e = out.pooler_output if getattr(out, "pooler_output", None) is not None else out.last_hidden_state[:, 0]
        e = e.float().cpu().numpy().reshape(-1, 4, e.shape[-1])
        embs.append(e)
        if ((s // bs) + 1) % 5 == 0 or s + bs >= n:
            print(f"[dino] {min(n, s + bs)}/{n} elapsed={time.time() - t0:.1f}s", flush=True)
    E = np.concatenate(embs, 0).astype(np.float32)
    En = E / (np.linalg.norm(E, axis=-1, keepdims=True) + 1e-8)
    cos = np.sum(En[:, 1:] * En[:, :-1], axis=-1)  # n x 3 (pairs 1-2, 2-3, 3-4)
    cosd = 1.0 - cos
    l2 = np.linalg.norm(E[:, 1:] - E[:, :-1], axis=-1)
    Xs = np.stack([cosd[:, 2], cosd.max(1), cosd.mean(1), l2[:, 2], l2.max(1), l2.mean(1)], 1).astype(np.float32)

    src = np.array([m["source"] for m in metas], dtype=object)
    split = np.array([m.get("split", "") for m in metas], dtype=object)
    lab_ev = np.array([str(m.get("label_event", "")) for m in metas], dtype=object)
    lab_imp = np.array([m.get("label_important") for m in metas], dtype=object)
    y = np.array([-1 if m.get("label_important") is None else int(m["label_important"]) for m in metas], int)
    np.savez_compressed(ROOT / "results" / "game_dino_features.npz", embeddings=E, scalar=Xs, scalar_names=np.array(SCALAR),
                        window_id=np.array([m["window_id"] for m in metas]), source=src, split=split,
                        label_event=lab_ev, label_important=lab_imp, y=y)

    from sklearn.linear_model import LogisticRegression
    sem = (src == "semantic_event") | (src == "semantic_negative")
    tr = sem & (split == TRAIN_SPLIT)
    ho = sem & (split != TRAIN_SPLIT)

    def eval_scores(name, s):
        best = (-1.0, None)
        for t in np.unique(s[tr]):
            pred = (s[tr] >= t).astype(int)
            tp = int(((pred == 1) & (y[tr] == 1)).sum()); fp = int(((pred == 1) & (y[tr] == 0)).sum())
            fn = int(((pred == 0) & (y[tr] == 1)).sum())
            prec = tp / max(1, tp + fp); rec = tp / max(1, tp + fn)
            f1 = 2 * prec * rec / max(1e-9, prec + rec)
            if f1 > best[0]:
                best = (f1, float(t))
        th = best[1]
        out = {"method": name, "threshold_train_title": th, "train_f1_at_thr": round(best[0], 4)}
        def subset(mask, label):
            yy = y[mask]; ss = s[mask]; pred = (ss >= th).astype(int)
            tp = int(((pred == 1) & (yy == 1)).sum()); fp = int(((pred == 1) & (yy == 0)).sum())
            fn = int(((pred == 0) & (yy == 1)).sum()); tn = int(((pred == 0) & (yy == 0)).sum())
            prec = tp / max(1, tp + fp); rec = tp / max(1, tp + fn); spec = tn / max(1, tn + fp)
            f1 = 2 * prec * rec / max(1e-9, prec + rec)
            au = C.auroc(yy, ss) if len(set(yy.tolist())) == 2 else None
            ci = C.bootstrap_ci(yy, ss, lambda a_, b_: C.auroc(a_, b_), n_boot=300) if au is not None else None
            return {"subset": label, "n": int(mask.sum()), "n_pos": int(yy.sum()), "n_neg": int((yy == 0).sum()),
                    "auroc": None if au is None else round(float(au), 4), "auroc_ci95": ci,
                    "precision": round(prec, 4), "recall": round(rec, 4), "specificity": round(spec, 4), "f1": round(f1, 4),
                    "tp": tp, "fp": fp, "fn": fn, "tn": tn}
        out["semantic_heldout"] = subset(ho, "semantic_heldout (test_title+unseen_extra)")
        out["semantic_test_title"] = subset(sem & (split == "test_title"), "semantic_test_title")
        out["semantic_unseen_extra"] = subset(sem & (split == "unseen_extra_title"), "semantic_unseen_extra")
        out["semantic_train_title"] = subset(tr, "semantic_train_title")
        out["synthetic"] = subset(src == "synthetic_onset", "synthetic_unknown_template")
        out["natural_proxy"] = subset(src == "natural_proxy", "natural_proxy")
        cand = src == "candidate_unlabeled"
        out["candidates_above_threshold"] = {"n": int(cand.sum()), "n_above": int((s[cand] >= th).sum())}
        per_type = {}
        for et in sorted(set(lab_ev[sem & (y == 1)])):
            msk = sem & (y == 1) & (lab_ev == et) & (split != TRAIN_SPLIT)
            if msk.any():
                per_type[str(et)] = {"n": int(msk.sum()), "recall_at_thr": round(float((s[msk] >= th).mean()), 3)}
        out["per_event_type_recall_heldout"] = per_type
        return out

    res = {"schema": "engawa-stage13-dino-baseline-v1", "model": MODEL_ID, "env": env,
           "scalar_features": {}, "probe": {}}
    for j, f in enumerate(SCALAR):
        res["scalar_features"][f] = eval_scores(f, Xs[:, j])
        h = res["scalar_features"][f]["semantic_heldout"]
        print(f"{f:22s} heldout AUROC={h['auroc']} P/R/F1={h['precision']}/{h['recall']}/{h['f1']}", flush=True)
    # linear probe on 6 scalar DINO features (train_title only)
    mu = Xs[tr].mean(0); sd = Xs[tr].std(0) + 1e-6
    clf = LogisticRegression(max_iter=2000, class_weight="balanced", C=1.0).fit((Xs[tr] - mu) / sd, y[tr])
    s_lr = clf.predict_proba((Xs - mu) / sd)[:, 1]
    res["probe"]["LR6_dino_scalar"] = eval_scores("LR6_dino_scalar", s_lr)
    res["probe"]["LR6_dino_scalar"]["features"] = SCALAR
    h = res["probe"]["LR6_dino_scalar"]["semantic_heldout"]
    print(f"LR6_dino_scalar heldout AUROC={h['auroc']} P/R/F1={h['precision']}/{h['recall']}/{h['f1']}", flush=True)
    # linear probe on concatenated frame embeddings (mean of 4 frames + abs diff of last pair)
    Xe = np.concatenate([En.mean(1), np.abs(En[:, 3] - En[:, 2])], 1)
    clf2 = LogisticRegression(max_iter=3000, class_weight="balanced", C=0.2).fit(Xe[tr], y[tr])
    s_e = clf2.predict_proba(Xe)[:, 1]
    res["probe"]["LR_emb_diff_probe"] = eval_scores("LR_emb_diff_probe", s_e)
    h = res["probe"]["LR_emb_diff_probe"]["semantic_heldout"]
    print(f"LR_emb_diff_probe heldout AUROC={h['auroc']} P/R/F1={h['precision']}/{h['recall']}/{h['f1']}", flush=True)
    (ROOT / "results" / "game_dino_baseline.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    fields = ["method", "subset", "n", "n_pos", "n_neg", "auroc", "auroc_ci95", "precision", "recall", "specificity", "f1", "tp", "fp", "fn", "tn"]
    with (ROOT / "results" / "game_dino_baseline.csv").open("w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
        wr.writeheader()
        for grp in ("scalar_features", "probe"):
            for m, r in res[grp].items():
                for sk in ("semantic_heldout", "semantic_test_title", "semantic_unseen_extra", "semantic_train_title", "synthetic", "natural_proxy"):
                    s = dict(r[sk]); s["method"] = m; s["auroc_ci95"] = json.dumps(s["auroc_ci95"]) if s.get("auroc_ci95") else ""
                    wr.writerow({k: ("" if s.get(k) is None else s.get(k)) for k in fields})
    print("done elapsed", round(time.time() - t0, 1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Stage 10.6 Phase 2 (feature-extractor teachers, CPU-feasible): DINOv2-small and SigLIP2-base patch features.

For each teacher window (fixtures/teacher_windows_v2.npz) compute frame embeddings, consecutive/endpoint cosine distances,
then evaluate event detection (AUROC and thresholded P/R/F1) against analyst semantic events/negatives and OCR-proxy windows.
CPU run is explicitly a CPU proxy (no GPU VRAM; latency is CPU); it still executes the actual pretrained feature extractors.
Outputs: results/feature_teacher_eval.json
"""
from __future__ import annotations
import argparse, io, json, sys, time
from pathlib import Path
import numpy as np
import torch
from PIL import Image
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import s10_6_common as S
import s10_common as C


def embed_model(mid, batches, proc, model):
    model_name = mid
    outs = []
    for imgs in batches:
        inp = proc(images=imgs, return_tensors="pt")
        with torch.no_grad():
            if "siglip" in mid.lower():
                v = model.vision_model(pixel_values=inp["pixel_values"])
                e = v.pooler_output if getattr(v, "pooler_output", None) is not None else v.last_hidden_state[:, 0]
            else:
                v = model(pixel_values=inp["pixel_values"])
                e = v.pooler_output if getattr(v, "pooler_output", None) is not None else v.last_hidden_state[:, 0]
        e = torch.nn.functional.normalize(e.float(), dim=-1)
        outs.append(e.cpu().numpy())
    return np.concatenate(outs, 0)


def auroc_score(y, s):
    v = C.auroc(y, s); return None if v is None else round(float(v), 4)


def eval_subset(rows, mask, score_key, th=None):
    ys = np.array([rows[i]["label"] for i in range(len(rows)) if mask[i]], int)
    ss = np.array([rows[i][score_key] for i in range(len(rows)) if mask[i]], float)
    if len(ys) == 0 or len(set(ys.tolist())) < 2: return {"n": int(len(ys)), "pos": int(ys.sum())}
    out = {"n": int(len(ys)), "pos": int(ys.sum()), "auroc": auroc_score(ys, ss), "auroc_ci95": C.bootstrap_ci(ys, ss, lambda a, b: C.auroc(a, b), n_boot=300)}
    if th is not None:
        bm = C.binary_metrics(ys, (ss >= th).astype(int)); out.update({"precision": bm["precision"], "recall": bm["recall"], "f1": bm["f1"], "threshold": round(float(th), 4)})
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--models", default="facebook/dinov2-small,google/siglip2-base-patch16-224"); ap.add_argument("--max-windows", type=int, default=0); ap.add_argument("--batch", type=int, default=16)
    a = ap.parse_args()
    z = np.load(S.FIX / "teacher_windows_v2.npz", allow_pickle=True); metas = json.loads(str(z["meta_json"])); frames = z["frames_jpeg"]
    idxs = list(range(len(metas)))
    if a.max_windows: idxs = idxs[:a.max_windows]
    from transformers import AutoImageProcessor, AutoModel
    out = {"schema": "engawa-stage10.6-feature-teacher-eval-v1", "device": "cpu", "note": "CPU run on local laptop; latency is CPU proxy, no GPU VRAM; pretrained feature extractors executed as-is", "models": {}}
    for mid in [m.strip() for m in a.models.split(",") if m.strip()]:
        tag = mid.split("/")[-1]
        print("[feature-teacher] loading", mid, flush=True); t0 = time.time()
        try:
            proc = AutoImageProcessor.from_pretrained(mid); model = AutoModel.from_pretrained(mid).eval()
        except Exception as e:
            print("load failed", mid, repr(e)[:200], flush=True); out["models"][tag] = {"error": repr(e)[:300]}; continue
        nparams = sum(p.numel() for p in model.parameters())
        # flatten all images for batching (window by window order)
        all_imgs = []; owner = []
        for wi in idxs:
            for t in range(4):
                all_imgs.append(Image.open(io.BytesIO(bytes(frames[wi, t]))).convert("RGB")); owner.append((wi, t))
        batches = [all_imgs[i:i + a.batch] for i in range(0, len(all_imgs), a.batch)]
        t1 = time.time(); embs = embed_model(mid, batches, proc, model); t_emb = time.time() - t1
        # group by window
        E = {}
        for k, (wi, t) in enumerate(owner):
            E.setdefault(wi, np.zeros((4, embs.shape[1]), np.float32))[t] = embs[k]
        rows = []
        for wi in idxs:
            e = E[wi]; m = metas[wi]
            cos = e @ e.T
            d = 1.0 - cos
            consec = [float(d[i, i + 1]) for i in range(3)]
            rows.append({"window_id": m["window_id"], "source": m["source"], "split": m["split"], "tier": m.get("tier", ""), "label": int(m.get("label_important", 0)),
                         "label_event": m.get("label_event", "none"), "dist_last": consec[-1], "dist_max": max(consec), "dist_41": float(d[0, 3]),
                         "dispersion": float((d.sum() - np.trace(d)) / 12.0)})
        res = {"hf_id": mid, "params": int(nparams), "n_windows": len(rows), "n_images": len(all_imgs), "load_s": round(t1 - t0, 1), "embed_elapsed_s": round(t_emb, 1),
               "latency_ms_per_image_cpu": round(t_emb * 1000.0 / max(1, len(all_imgs)), 2), "metrics": {}}
        for sk in ("dist_last", "dist_max", "dist_41", "dispersion"):
            res["metrics"][sk] = {}
            def mask_for(split, sources=None):
                mm = []
                for r in rows:
                    ok = (r["split"] == split) if split != "synthetic_unknown_template" else (r["split"] == split)
                    if sources is not None: ok = ok and (r["source"] in sources)
                    mm.append(ok)
                return np.array(mm)
            # analyst semantic vs negatives by split
            for sp in ("train", "val", "final_test"):
                mm = np.array([(r["split"] == sp and r["source"] in ("semantic_event", "semantic_negative")) for r in rows])
                res["metrics"][sk][f"analyst_{sp}"] = eval_subset(rows, mm, sk)
            # threshold tuned on val analyst windows (val_spaced too small? use train+val if available; choose train)
            tr_m = np.array([(r["split"] == "train" and r["source"] in ("semantic_event", "semantic_negative")) for r in rows]); te_m = np.array([(r["split"] == "final_test" and r["source"] in ("semantic_event", "semantic_negative")) for r in rows])
            ytr = np.array([r["label"] for r in rows if tr_m.any() and (r["split"] == "train" and r["source"] in ("semantic_event", "semantic_negative"))], int)
            str_ = np.array([r[sk] for r in rows if r["split"] == "train" and r["source"] in ("semantic_event", "semantic_negative")], float)
            if len(set(ytr.tolist())) > 1:
                th, _, _ = C.best_threshold(ytr, str_, "f1")
                res["metrics"][sk]["analyst_final_test_thr_train"] = eval_subset(rows, te_m, sk, th)
            # proxy final_test windows (proxy_event vs semantic/proxy negatives)
            pm = np.array([(r["split"] == "final_test" and r["source"] in ("proxy_event", "semantic_negative")) for r in rows])
            res["metrics"][sk]["proxy_final_test"] = eval_subset(rows, pm, sk)
            sm = np.array([r["split"] == "synthetic_unknown_template" for r in rows]); res["metrics"][sk]["synthetic"] = eval_subset(rows, sm, sk)
        out["models"][tag] = res
        print("[feature-teacher]", tag, "params", nparams, "images", len(all_imgs), "embed_s", round(t_emb, 1), "metrics", json.dumps({k: {kk: vv.get("auroc") for kk, vv in v.items()} for k, v in res["metrics"].items()}), flush=True)
        del model; import gc; gc.collect()
    S.sj(S.RES / "feature_teacher_eval.json", out)
    print("FEATURE_TEACHER_DONE", flush=True)


if __name__ == "__main__":
    main()

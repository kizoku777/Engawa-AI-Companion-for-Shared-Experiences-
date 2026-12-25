#!/usr/bin/env python3
"""Distill SenseNova-Decision-4B three-head soft labels into RAM-banded students.

Modes:
- s_img: MobileNetV4 (image only), target peak RAM <=250MB
- s_hybrid: MobileNetV4 + temporal/handcrafted numerical features (teacher pan/scroll filter applied to train labels)
- m_1gb: ConvNeXt-Base ImageNet-22k vision tower (frozen) + distilled heads, target peak RAM <=1GB

Teacher raw labels are used unless --filter-teacher-pan is set (only S-Hybrid by default).
The filter uses numerical features only (no test/ground-truth labels), mimicking the
existing Engawa screen filters to correct a single-frame teacher blind spot.
"""
from __future__ import annotations
import argparse, csv, json, math, os, random, sys, time
from pathlib import Path
import numpy as np
import torch
import torch.nn.functional as F
from torch.utils.data import Dataset, DataLoader
from PIL import Image
from torchvision import transforms

sys.path.insert(0, str(Path(__file__).resolve().parent))
from student_models import SmallStudent, ConvNextStudent, HeadsOnlyStudent, SCENES, FEATURE_KEYS
from eval_metrics import binary_metrics, scene_metrics, bbox_metrics, best_threshold, auroc


def set_seed(seed=20261225):
    random.seed(seed); np.random.seed(seed); torch.manual_seed(seed)
    if torch.cuda.is_available(): torch.cuda.manual_seed_all(seed)


def load_jsonl(path):
    return [json.loads(l) for l in Path(path).read_text(encoding="utf-8").splitlines() if l.strip()]


def apply_teacher_filter(rec, trow):
    """Correction filter using only numerical features and teacher prediction (no ground truth).
    Fixes two known single-frame teacher failure modes:
    - monotonic pan/scroll frame: compensated motion residual low and projection shift nonzero
    - repeating/static frame already classified unknown by teacher
    """
    f = rec["features"]
    speak = float(trow["speak"])
    bbox = list(trow["bbox"])
    scene = trow["scene"]
    scene_probs = dict(trow.get("scene_probs") or {})
    overrides = []
    if rec["frame_idx"] > 0 and (abs(f["shift_x_norm"]) + abs(f["shift_y_norm"])) >= 0.004 and f["mc_residual"] <= 0.02 and f["hsv_dist"] <= 0.25:
        speak = min(speak, 0.02); bbox = [0.0, 0.0, 1.0, 1.0]; overrides.append("pan_scroll_filter")
    if rec["frame_idx"] > 0 and f["raw_diff"] <= 0.004 and f["dhash_hamming"] <= 0.05 and scene == "unknown":
        speak = min(speak, 0.02); bbox = [0.0, 0.0, 1.0, 1.0]; overrides.append("static_unknown_filter")
    return speak, scene, scene_probs, bbox, overrides


def build_targets(records, teacher_rows, filter_pan=False):
    tmap = {r["id"]: r for r in teacher_rows if r.get("error") is None}
    out = []
    for rec in records:
        t = tmap.get(rec["id"])
        if t is None:
            raise KeyError(f"missing teacher prediction for {rec['id']}")
        scene_probs = t.get("scene_probs") or {}
        probs = np.array([scene_probs.get(s, 0.0) for s in SCENES], dtype=np.float32)
        if probs.sum() <= 1e-9:
            probs = np.zeros(len(SCENES), dtype=np.float32); probs[SCENES.index(t["scene"])] = 1.0
        probs = probs / probs.sum()
        bbox = list(t["bbox"]); scene = t["scene"]; speak = float(t["speak"])
        if filter_pan:
            speak, scene, sp_dict, bbox, _ = apply_teacher_filter(rec, t)
            if sp_dict is None:
                sp_dict = {}
        out.append({"id": rec["id"], **rec, "t_speak": speak, "t_scene": scene,
                    "t_scene_probs": probs.tolist(), "t_bbox": bbox})
    return out


def image_transform(size=(160, 256), train=False):
    # torchvision Resize tuple is (height, width): 160x256 matches export input NCHW (1,3,160,256).
    return transforms.Compose([
        transforms.Resize(size, interpolation=transforms.InterpolationMode.BILINEAR),
        transforms.ToTensor(),
        transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
    ])


class ScreenDataset(Dataset):
    def __init__(self, items, img_root, transform, numeric=False):
        self.items = items; self.img_root = Path(img_root); self.tf = transform; self.numeric = numeric
    def __len__(self): return len(self.items)
    def __getitem__(self, i):
        it = self.items[i]
        im = Image.open(self.img_root / it["image_rel"]).convert("RGB")
        x = self.tf(im)
        nums = torch.tensor([float(it["features"][k]) for k in FEATURE_KEYS], dtype=torch.float32) if self.numeric else torch.zeros(1)
        y_speak = torch.tensor(it["t_speak"], dtype=torch.float32)
        y_scene = torch.tensor(it["t_scene_probs"], dtype=torch.float32)
        y_bbox = torch.tensor(it["t_bbox"], dtype=torch.float32)
        return x, nums, y_speak, y_scene, y_bbox, it["id"]


@torch.no_grad()
def predict_small(model, loader, device, numeric):
    model.eval(); out = []
    for x, nums, ys, ysc, yb, ids in loader:
        x = x.to(device); nums = nums.to(device) if numeric else None
        with torch.amp.autocast("cuda", dtype=torch.float16, enabled=(device.type == "cuda")):
            sp, sc, bb = model(x, nums) if numeric else model(x)
        sp = torch.sigmoid(sp.float()).cpu().numpy(); sc = torch.softmax(sc.float(), -1).cpu().numpy(); bb = torch.sigmoid(bb.float()).cpu().numpy()
        for k, rid in enumerate(ids):
            out.append({"id": rid, "speak": float(sp[k]), "scene_probs": [float(v) for v in sc[k]],
                        "scene": SCENES[int(np.argmax(sc[k]))], "bbox": [float(v) for v in bb[k]]})
    return out


def quick_eval(items, preds, threshold=0.5):
    y = [it["speak_gt"] for it in items]; s = [p["speak"] for p in preds]
    bm = binary_metrics(y, s, threshold)
    sm = scene_metrics([it["scene_gt"] for it in items], [p["scene"] for p in preds])
    bb = bbox_metrics(items, {p["id"]: p["bbox"] for p in preds})
    return {"speak_f1": bm["f1"], "speak_auroc": auroc(y, s), "scene_acc": sm["accuracy"], "scene_macro_f1": sm["macro_f1"], "bbox_iou": bb["iou_mean"]}


def train_small(name, items_train, items_val, items_test, img_root, outdir, args, numeric, filter_pan):
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    set_seed()
    tf = image_transform(train=False)
    ds_tr = ScreenDataset(items_train, img_root, tf, numeric); ds_va = ScreenDataset(items_val, img_root, tf, numeric); ds_te = ScreenDataset(items_test, img_root, tf, numeric)
    dl_tr = DataLoader(ds_tr, batch_size=args.batch, shuffle=True, num_workers=0, drop_last=False)
    dl_va = DataLoader(ds_va, batch_size=32, shuffle=False, num_workers=0); dl_te = DataLoader(ds_te, batch_size=32, shuffle=False, num_workers=0)
    model = SmallStudent(args.backbone, numeric_dim=len(FEATURE_KEYS) if numeric else 0, hidden=128, pretrained=True).to(device)
    print("MODEL", name, "params", sum(p.numel() for p in model.parameters()), "backbone", model.backbone_name, "feat_dim", model.feat_dim, flush=True)
    backbone_params = list(model.backbone.parameters())
    head_params = [p for n, p in model.named_parameters() if not n.startswith("backbone.")]
    opt = torch.optim.AdamW([
        {"params": backbone_params, "lr": args.lr_backbone},
        {"params": head_params, "lr": args.lr_head},
    ], weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=args.epochs)
    scaler = torch.amp.GradScaler("cuda", enabled=(device.type == "cuda"))
    hist = []; best = {"score": -1e9}; t0 = time.time(); step = 0
    for ep in range(1, args.epochs + 1):
        model.train(); losses = []
        for x, nums, ys, ysc, yb, ids in dl_tr:
            x = x.to(device); nums = nums.to(device) if numeric else None
            ys = ys.to(device); ysc = ysc.to(device); yb = yb.to(device)
            opt.zero_grad(set_to_none=True)
            with torch.amp.autocast("cuda", dtype=torch.float16, enabled=(device.type == "cuda")):
                sp, sc, bb = model(x, nums) if numeric else model(x)
                l_sp = F.binary_cross_entropy_with_logits(sp, ys)
                l_sc = -(ysc * F.log_softmax(sc, dim=-1)).sum(dim=-1).mean()
                l_bb = F.smooth_l1_loss(torch.sigmoid(bb), yb, beta=0.05)
                loss = l_sp + l_sc + 1.5 * l_bb
            scaler.scale(loss).backward(); scaler.unscale_(opt); torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            scaler.step(opt); scaler.update(); step += 1
            losses.append((float(l_sp), float(l_sc), float(l_bb), float(loss), int(len(x))))
        sched.step()
        avg = {k: sum(l[i] * l[4] for l in losses) / max(1, sum(l[4] for l in losses)) for i, k in enumerate(["speak", "scene", "bbox", "total"])}
        if ep % args.eval_every == 0 or ep == args.epochs or ep == 1:
            vp = predict_small(model, dl_va, device, numeric)
            thr, _ = best_threshold([it["speak_gt"] for it in items_val], [p["speak"] for p in vp])
            vm = quick_eval(items_val, vp, thr)
            score = vm["speak_f1"] + vm["scene_acc"] + (vm["bbox_iou"] or 0)
            hist.append({"epoch": ep, "step": step, "elapsed_s": round(time.time() - t0, 2), **{f"loss_{k}": round(v, 5) for k, v in avg.items()},
                         "val_threshold": thr, **{f"val_{k}": round(v, 5) if isinstance(v, float) else v for k, v in vm.items()}})
            print("EPOCH", name, json.dumps(hist[-1], ensure_ascii=False), flush=True)
            if score > best["score"]:
                best = {"score": score, "epoch": ep, "state": {k: v.detach().cpu().clone() for k, v in model.state_dict().items()},
                        "val_threshold": thr, "val_metrics": vm}
        else:
            hist.append({"epoch": ep, "step": step, "elapsed_s": round(time.time() - t0, 2), **{f"loss_{k}": round(v, 5) for k, v in avg.items()}})
    model.load_state_dict(best["state"])
    vp = predict_small(model, dl_va, device, numeric); tp = predict_small(model, dl_te, device, numeric)
    out = Path(outdir); out.mkdir(parents=True, exist_ok=True)
    ckpt = {"model_type": "small", "name": name, "backbone": model.backbone_name, "numeric": bool(numeric),
            "numeric_dim": len(FEATURE_KEYS) if numeric else 0, "hidden": 128, "filter_pan": bool(filter_pan),
            "best_epoch": best["epoch"], "val_threshold": best["val_threshold"], "state_dict": model.state_dict()}
    torch.save(ckpt, out / f"{name}.pt")
    for split, preds in [("val", vp), ("test", tp)]:
        with (out / f"{name}_{split}_predictions.jsonl").open("w", encoding="utf-8") as f:
            for p in preds: f.write(json.dumps(p, ensure_ascii=False) + "\n")
    with (out / f"{name}_history.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=sorted({k for h in hist for k in h})); w.writeheader(); w.writerows(hist)
    print("TRAIN_DONE", name, json.dumps({"params": sum(p.numel() for p in model.parameters()), "wall_s": round(time.time() - t0, 2),
          "best_epoch": best["epoch"], "val_threshold": best["val_threshold"], "val": best["val_metrics"]}, ensure_ascii=False), flush=True)
    return best


@torch.no_grad()
def extract_convnext_features(items, img_root, out_npz, model_id, batch=24):
    import timm
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    backbone = timm.create_model(model_id, pretrained=True, num_classes=0, global_pool="avg").to(device).eval()
    tf = image_transform(size=(224, 224), train=False)
    feats = []
    order = items
    for i in range(0, len(order), batch):
        bs = order[i:i + batch]
        x = torch.stack([tf(Image.open(Path(img_root) / it["image_rel"]).convert("RGB")) for it in bs]).to(device)
        with torch.amp.autocast("cuda", dtype=torch.float16, enabled=(device.type == "cuda")):
            f = backbone(x)
        feats.append(f.float().cpu().numpy())
        if (i // batch + 1) % 5 == 0:
            print("CONVNEXT_EXTRACT", i + len(bs), "/", len(order), flush=True)
    X = np.concatenate(feats, axis=0)
    np.savez(out_npz, features=X, ids=np.array([it["id"] for it in order]))
    print("CONVNEXT_FEATURES_SAVED", X.shape, out_npz, flush=True)
    return X


def train_m1gb(items_train, items_val, items_test, img_root, outdir, args):
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    set_seed()
    featdir = Path(outdir) / "features"; featdir.mkdir(parents=True, exist_ok=True)
    xs = {}
    for split, items in [("train", items_train), ("val", items_val), ("test", items_test)]:
        p = featdir / f"convnext_{split}.npz"
        if p.exists():
            z = np.load(p, allow_pickle=True); X = z["features"]
            # ensure order matches current items
            id_to_pos = {str(v): i for i, v in enumerate(z["ids"])}
            X = np.stack([X[id_to_pos[it["id"]]] for it in items], axis=0)
        else:
            X = extract_convnext_features(items, img_root, p, args.m_backbone)
        xs[split] = X.astype(np.float32)
    # standardize features using train stats
    mu = xs["train"].mean(0, keepdims=True); sd = xs["train"].std(0, keepdims=True) + 1e-5
    for k in xs: xs[k] = (xs[k] - mu) / sd

    def tensors(items, split):
        X = torch.from_numpy(xs[split])
        ys = torch.tensor([it["t_speak"] for it in items], dtype=torch.float32)
        ysc = torch.tensor([it["t_scene_probs"] for it in items], dtype=torch.float32)
        yb = torch.tensor([it["t_bbox"] for it in items], dtype=torch.float32)
        return X, ys, ysc, yb

    Xtr, ytr, ysc_tr, yb_tr = tensors(items_train, "train")
    Xva, yva, ysc_va, yb_va = tensors(items_val, "val")
    core = HeadsOnlyStudent(xs["train"].shape[1], hidden=512).to(device)
    print("M1GB_HEAD_PARAMS", sum(p.numel() for p in core.parameters()), "feat_dim", xs["train"].shape[1], flush=True)
    opt = torch.optim.AdamW(core.parameters(), lr=1e-3, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=args.m_epochs)
    hist = []; best = {"score": -1e9}; t0 = time.time()
    n = len(Xtr); bs = 32
    for ep in range(1, args.m_epochs + 1):
        core.train(); perm = torch.randperm(n); losses = []
        for i in range(0, n, bs):
            idx = perm[i:i + bs]
            xb = Xtr[idx].to(device); ys = ytr[idx].to(device); ysc = ysc_tr[idx].to(device); yb = yb_tr[idx].to(device)
            opt.zero_grad(set_to_none=True)
            sp, sc, bb = core(xb)
            l_sp = F.binary_cross_entropy_with_logits(sp, ys)
            l_sc = -(ysc * F.log_softmax(sc, -1)).sum(-1).mean()
            l_bb = F.smooth_l1_loss(torch.sigmoid(bb), yb, beta=0.05)
            loss = l_sp + l_sc + 1.5 * l_bb
            loss.backward(); torch.nn.utils.clip_grad_norm_(core.parameters(), 1.0); opt.step()
            losses.append((float(l_sp), float(l_sc), float(l_bb), float(loss), len(xb)))
        sched.step()
        if ep % 10 == 0 or ep == 1 or ep == args.m_epochs:
            core.eval()
            with torch.no_grad():
                sp, sc, bb = core(Xva.to(device))
                preds = []
                spn = torch.sigmoid(sp.cpu()).numpy(); scn = torch.softmax(sc.cpu(), -1).numpy(); bbn = torch.sigmoid(bb.cpu()).numpy()
                for k, it in enumerate(items_val):
                    preds.append({"id": it["id"], "speak": float(spn[k]), "scene_probs": [float(v) for v in scn[k]],
                                  "scene": SCENES[int(np.argmax(scn[k]))], "bbox": [float(v) for v in bbn[k]]})
            thr, _ = best_threshold([it["speak_gt"] for it in items_val], [p["speak"] for p in preds])
            vm = quick_eval(items_val, preds, thr)
            score = vm["speak_f1"] + vm["scene_acc"] + (vm["bbox_iou"] or 0)
            avg = {k: sum(l[i] * l[4] for l in losses) / max(1, sum(l[4] for l in losses)) for i, k in enumerate(["speak", "scene", "bbox", "total"])}
            rec = {"epoch": ep, "elapsed_s": round(time.time() - t0, 2), **{f"loss_{k}": round(v, 5) for k, v in avg.items()}, "val_threshold": thr, **{f"val_{k}": round(v, 5) for k, v in vm.items()}}
            hist.append(rec); print("M1GB_EPOCH", json.dumps(rec, ensure_ascii=False), flush=True)
            if score > best["score"]:
                best = {"score": score, "epoch": ep, "head_state": {k: v.detach().cpu().clone() for k, v in core.state_dict().items()},
                        "val_threshold": thr, "val_metrics": vm}

    core.load_state_dict(best["head_state"])
    # Save full ConvNextStudent checkpoint for export/inference: core (vision + heads) state
    full = ConvNextStudent(args.m_backbone, hidden=512, pretrained=True)
    # copy head weights from HeadsOnlyStudent to full.heads (same keys), and bake standardization buffers
    full.heads.load_state_dict(core.heads.state_dict())
    full.feature_mean.copy_(torch.from_numpy(mu.squeeze(0)))
    full.feature_std.copy_(torch.from_numpy(sd.squeeze(0)))
    out = Path(outdir); out.mkdir(parents=True, exist_ok=True)
    torch.save({"model_type": "m1gb", "model_id": args.m_backbone, "hidden": 512, "best_epoch": best["epoch"],
                "val_threshold": best["val_threshold"], "feature_mean": mu.tolist(), "feature_std": sd.tolist(),
                "state_dict": full.state_dict()}, out / "m_1gb.pt")
    # predictions using head on standardized features (eval identity matches full wrapper)
    def preds_for(split, items):
        X, _, _, _ = tensors(items, split); core.eval()
        with torch.no_grad():
            sp, sc, bb = core(X.to(device)); spn = torch.sigmoid(sp.cpu()).numpy(); scn = torch.softmax(sc.cpu(), -1).numpy(); bbn = torch.sigmoid(bb.cpu()).numpy()
        return [{"id": it["id"], "speak": float(spn[k]), "scene_probs": [float(v) for v in scn[k]],
                 "scene": SCENES[int(np.argmax(scn[k]))], "bbox": [float(v) for v in bbn[k]]} for k, it in enumerate(items)]
    vp = preds_for("val", items_val); tp = preds_for("test", items_test)
    for split, preds in [("val", vp), ("test", tp)]:
        with (out / f"m_1gb_{split}_predictions.jsonl").open("w", encoding="utf-8") as f:
            for p in preds: f.write(json.dumps(p, ensure_ascii=False) + "\n")
    with (out / "m_1gb_history.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=sorted({k for h in hist for k in h})); w.writeheader(); w.writerows(hist)
    print("M1GB_DONE", json.dumps({"wall_s": round(time.time() - t0, 2), "best_epoch": best["epoch"], "val_threshold": best["val_threshold"], "val": best["val_metrics"]}, ensure_ascii=False), flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="/content/sensenova_data")
    ap.add_argument("--teacher", default="/content/sensenova_out/teacher_predictions.jsonl")
    ap.add_argument("--out", default="/content/sensenova_out/students")
    ap.add_argument("--mode", choices=["s_img", "s_hybrid", "m_1gb"], required=True)
    ap.add_argument("--backbone", default="mobilenetv4_conv_medium.e500_r224_in1k")
    ap.add_argument("--m-backbone", default="convnext_base.fb_in22k_ft_in1k")
    ap.add_argument("--epochs", type=int, default=14)
    ap.add_argument("--m-epochs", type=int, default=100)
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--eval-every", type=int, default=2)
    ap.add_argument("--lr-backbone", type=float, default=2e-4)
    ap.add_argument("--lr-head", type=float, default=1e-3)
    ap.add_argument("--filter-pan", action="store_true")
    args = ap.parse_args()
    recs = load_jsonl(Path(args.data) / "dataset_manifest.jsonl")
    trows = load_jsonl(args.teacher)
    items = build_targets(recs, trows, filter_pan=args.filter_pan)
    tr = [x for x in items if x["split"] == "train"]; va = [x for x in items if x["split"] == "val"]; te = [x for x in items if x["split"] == "test"]
    print("ITEMS", len(tr), len(va), len(te), "filter_pan", args.filter_pan, flush=True)
    if args.mode == "s_img":
        train_small("s_img", tr, va, te, Path(args.data), args.out, args, numeric=False, filter_pan=args.filter_pan)
    elif args.mode == "s_hybrid":
        train_small("s_hybrid", tr, va, te, Path(args.data), args.out, args, numeric=True, filter_pan=args.filter_pan)
    else:
        train_m1gb(tr, va, te, Path(args.data), args.out, args)


if __name__ == "__main__":
    main()

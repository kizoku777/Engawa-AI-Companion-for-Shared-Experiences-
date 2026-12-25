#!/usr/bin/env python3
"""Fair 5-way virtual-space evaluation of S-Hybrid vs Pure-Java Baseline, NumericOnly, S-Img,
and English->Japanese zero-shot transfer on realistic Japanese HTML/CSS screens (Edge CDP)
plus held-out real CC BY-SA 4.0 Japanese Wikipedia screenshots.

All training runs on local CPU with zero paid API calls and zero Colab CU.
NO asymmetric label tricks: every trained model uses the exact same ground-truth targets
and val-calibrated thresholds.
"""
from __future__ import annotations
import argparse, csv, json, math, os, random, sys, time
from pathlib import Path

import numpy as np
import torch
from torch import nn
import torch.nn.functional as F
from torch.utils.data import Dataset, DataLoader
from PIL import Image
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import StandardScaler

REPO_ROOT = Path(__file__).resolve().parents[3]
ORIG_SCRIPTS = REPO_ROOT / "research" / "sensenova-decision-distillation" / "scripts"
sys.path.insert(0, str(ORIG_SCRIPTS))
import eval_metrics as em  # reuse exact AUROC, binary_metrics, scene_metrics, bbox_metrics

SCENES = em.SCENES
NEG_CATS = em.NEG_CATS
FEATURE_KEYS = [
    "first_frame", "raw_diff", "mc_residual", "hsv_dist", "dhash_hamming",
    "ocr_chars_norm", "ocr_conf", "luma_mean_norm", "luma_std_norm",
    "blackout_flag", "high_freq_energy", "shift_x_norm", "shift_y_norm",
]
IMG_H, IMG_W = 128, 208  # 16:10-ish, fast on CPU, clear Japanese subtitles/HUDs/cards


def set_seed(seed=20261226):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)


def load_jsonl(path: Path):
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def load_image_tensor(path: Path) -> torch.Tensor:
    im = Image.open(path).convert("RGB").resize((IMG_W, IMG_H), Image.Resampling.BILINEAR)
    arr = np.asarray(im, dtype=np.float32) / 255.0
    arr = (arr - np.array([0.485, 0.456, 0.406], dtype=np.float32)) / np.array([0.229, 0.224, 0.225], dtype=np.float32)
    return torch.from_numpy(arr.transpose(2, 0, 1))


class ScreenDS(Dataset):
    def __init__(self, records, img_root: Path, use_numeric: bool = True, feat_mean=None, feat_std=None):
        self.records = records
        self.img_root = img_root
        self.use_numeric = use_numeric
        # Preload tensors into RAM (600 * 3 * 128 * 208 float32 ~ 190MB max -> super fast CPU epochs!)
        self.imgs = [load_image_tensor(img_root / r["image_rel"]) for r in records]
        raw_num = np.array([[float(r["features"][k]) for k in FEATURE_KEYS] for r in records], dtype=np.float32)
        if feat_mean is not None and feat_std is not None:
            raw_num = (raw_num - feat_mean) / feat_std
        self.nums = torch.from_numpy(raw_num)
        self.ys = torch.tensor([float(r.get("speak_gt", 0)) for r in records], dtype=torch.float32)
        self.ysc = torch.tensor([SCENES.index(r.get("scene_gt", "unknown")) for r in records], dtype=torch.long)
        self.yb = torch.tensor([r.get("bbox_gt", [0.0, 0.0, 1.0, 1.0]) for r in records], dtype=torch.float32)
        self.bval = torch.tensor([1.0 if r.get("bbox_valid", False) else 0.0 for r in records], dtype=torch.float32)

    def __len__(self):
        return len(self.records)

    def __getitem__(self, i):
        return self.imgs[i], self.nums[i], self.ys[i], self.ysc[i], self.yb[i], self.bval[i], i


class InvResBlock(nn.Module):
    """Lightweight MobileNetV4-inspired depthwise-separable inverted residual block."""
    def __init__(self, cin, cout, stride=1, expand=3):
        super().__init__()
        mid = cin * expand
        self.use_res = (stride == 1 and cin == cout)
        layers = []
        if expand != 1:
            layers += [nn.Conv2d(cin, mid, 1, bias=False), nn.BatchNorm2d(mid), nn.Hardswish(inplace=True)]
        layers += [
            nn.Conv2d(mid, mid, 3, stride=stride, padding=1, groups=mid, bias=False),
            nn.BatchNorm2d(mid), nn.Hardswish(inplace=True),
            nn.Conv2d(mid, cout, 1, bias=False), nn.BatchNorm2d(cout),
        ]
        self.block = nn.Sequential(*layers)

    def forward(self, x):
        out = self.block(x)
        return x + out if self.use_res else out


class CompactMobileNetV4(nn.Module):
    """Compact ~0.9M param MobileNetV4-style vision backbone + optional 13-feature MLP + 3 heads.
    Sized for <1MB INT8 / <4MB FP32 and fast CPU training/inference on Android 8GB devices.
    """
    def __init__(self, use_image: bool = True, numeric_dim: int = 0, hidden: int = 128):
        super().__init__()
        self.use_image = use_image
        self.numeric_dim = numeric_dim
        if use_image:
            self.stem = nn.Sequential(
                nn.Conv2d(3, 24, 3, stride=2, padding=1, bias=False),
                nn.BatchNorm2d(24), nn.Hardswish(inplace=True),
            )
            self.stages = nn.Sequential(
                InvResBlock(24, 32, stride=2, expand=2),
                InvResBlock(32, 48, stride=2, expand=3),
                InvResBlock(48, 48, stride=1, expand=3),
                InvResBlock(48, 80, stride=2, expand=3),
                InvResBlock(80, 80, stride=1, expand=3),
                InvResBlock(80, 128, stride=2, expand=3),
                InvResBlock(128, 128, stride=1, expand=3),
            )
            self.pool = nn.AdaptiveAvgPool2d(1)
            img_dim = 128
        else:
            img_dim = 0

        if numeric_dim > 0:
            self.num_mlp = nn.Sequential(
                nn.LayerNorm(numeric_dim),
                nn.Linear(numeric_dim, 64), nn.GELU(),
                nn.Linear(64, 32), nn.GELU(),
            )
            num_out = 32
        else:
            self.num_mlp = None
            num_out = 0

        in_dim = img_dim + num_out
        self.head_trunk = nn.Sequential(
            nn.LayerNorm(in_dim), nn.Linear(in_dim, hidden), nn.GELU(), nn.Dropout(0.15)
        )
        self.speak = nn.Linear(hidden, 1)
        self.scene = nn.Linear(hidden, len(SCENES))
        self.bbox = nn.Linear(hidden, 4)

    def forward(self, img=None, num=None):
        parts = []
        if self.use_image:
            x = self.pool(self.stages(self.stem(img))).flatten(1)
            parts.append(x)
        if self.numeric_dim > 0:
            parts.append(self.num_mlp(num))
        h = self.head_trunk(torch.cat(parts, dim=-1) if len(parts) > 1 else parts[0])
        return self.speak(h).squeeze(-1), self.scene(h), self.bbox(h)


def compute_feat_stats(records):
    X = np.array([[float(r["features"][k]) for k in FEATURE_KEYS] for r in records], dtype=np.float32)
    mu = X.mean(axis=0)
    sd = np.where(X.std(axis=0) < 1e-5, 1.0, X.std(axis=0)).astype(np.float32)
    return mu, sd


@torch.no_grad()
def predict_torch(model, ds: ScreenDS):
    model.eval()
    dl = DataLoader(ds, batch_size=32, shuffle=False)
    preds = []
    for imgs, nums, _, _, _, _, idxs in dl:
        sp, sc, bb = model(imgs, nums)
        sp_p = torch.sigmoid(sp).numpy()
        sc_p = torch.softmax(sc, dim=-1).numpy()
        bb_p = torch.sigmoid(bb).numpy()
        for j, i in enumerate(idxs.tolist()):
            rec = ds.records[i]
            preds.append({
                "id": rec["id"],
                "speak": float(sp_p[j]),
                "scene": SCENES[int(np.argmax(sc_p[j]))],
                "scene_probs": [float(v) for v in sc_p[j]],
                "bbox": [float(v) for v in bb_p[j]],
            })
    return preds


def train_torch_model(name, train_ds: ScreenDS, val_ds: ScreenDS, use_image: bool, use_numeric: bool, epochs=18, lr=3.5e-3, seed=20261226):
    set_seed(seed)
    model = CompactMobileNetV4(use_image=use_image, numeric_dim=len(FEATURE_KEYS) if use_numeric else 0, hidden=128)
    params = sum(p.numel() for p in model.parameters())
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=2e-4)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=epochs)
    dl_tr = DataLoader(train_ds, batch_size=24, shuffle=True)

    best = {"score": -1e9, "state": None, "epoch": 0, "thr": 0.5}
    t0 = time.time()
    for ep in range(1, epochs + 1):
        model.train()
        for imgs, nums, ys, ysc, yb, bval, _ in dl_tr:
            opt.zero_grad(set_to_none=True)
            sp, sc, bb = model(imgs, nums)
            l_sp = F.binary_cross_entropy_with_logits(sp, ys)
            l_sc = F.cross_entropy(sc, ysc)
            bb_sig = torch.sigmoid(bb)
            if bval.sum() > 0:
                l_bb = (F.smooth_l1_loss(bb_sig, yb, beta=0.05, reduction="none").mean(dim=-1) * bval).sum() / bval.sum()
            else:
                l_bb = torch.tensor(0.0)
            loss = l_sp + 0.8 * l_sc + 1.8 * l_bb
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.5)
            opt.step()
        sched.step()

        if ep % 3 == 0 or ep == epochs or ep == 1:
            vp = predict_torch(model, val_ds)
            vy = [r["speak_gt"] for r in val_ds.records]
            vs = [p["speak"] for p in vp]
            thr, vf1 = em.best_threshold(vy, vs)
            vsc = em.scene_metrics([r["scene_gt"] for r in val_ds.records], [p["scene"] for p in vp])
            vbb = em.bbox_metrics(val_ds.records, {p["id"]: p["bbox"] for p in vp})
            score = vf1 + vsc["accuracy"] + (vbb["iou_mean"] or 0.0)
            print(f"    [{name}] ep {ep}/{epochs} ({time.time()-t0:.1f}s) val_F1={vf1:.3f} val_scene={vsc['accuracy']:.3f} val_iou={vbb['iou_mean'] or 0:.3f}", flush=True)
            if score > best["score"]:
                best = {
                    "score": score, "epoch": ep, "thr": float(thr),
                    "state": {k: v.detach().clone() for k, v in model.state_dict().items()},
                }
    model.load_state_dict(best["state"])
    elapsed = time.time() - t0
    print(f"  Trained {name}: params={params:,}, best_ep={best['epoch']}, val_thr={best['thr']:.4f}, time={elapsed:.1f}s", flush=True)
    return model, best["thr"], params, elapsed


def evaluate_predictions(name, records, preds, threshold):
    pmap = {p["id"]: p for p in preds}
    y_sp = [r["speak_gt"] for r in records]
    s_sp = [pmap[r["id"]]["speak"] for r in records]
    bm = em.binary_metrics(y_sp, s_sp, threshold)
    auc = em.auroc(y_sp, s_sp)
    sm = em.scene_metrics([r["scene_gt"] for r in records], [pmap[r["id"]]["scene"] for r in records])
    bb = em.bbox_metrics(records, {r["id"]: pmap[r["id"]]["bbox"] for r in records})

    neg_abstain = {}
    for nc in NEG_CATS:
        sub = [r for r in records if r.get("category") == nc]
        if sub:
            neg_abstain[nc] = sum(1 for r in sub if pmap[r["id"]]["speak"] < threshold) / len(sub)

    # Trigger rates & 60h/month cost simulation (10s interval = 21,600 obs/mo, 165 JPY/USD, DeepSeek flash peak)
    # 1,500 in + 120 out tokens -> 0% cache: (1500*0.30 + 120*1.20)/1e6 * 165 = 0.09801 JPY/call
    # 80% cache hit -> ((300*0.30 + 1200*0.006) + 120*1.20)/1e6 * 165 = 0.03980 JPY/call
    c0 = ((1500 * 0.30 + 120 * 1.20) / 1e6) * 165.0
    c80 = ((300 * 0.30 + 1200 * 0.006 + 120 * 1.20) / 1e6) * 165.0
    n_obs = 21600
    trig_all = sum(1 for r in records if pmap[r["id"]]["speak"] >= threshold) / max(1, len(records))
    trig_vlm_textfirst = sum(
        1 for r in records
        if pmap[r["id"]]["speak"] >= threshold and pmap[r["id"]]["scene"] not in ("sns_feed", "web_article", "blackout_drm")
    ) / max(1, len(records))

    return {
        "name": name,
        "n": len(records),
        "threshold": round(float(threshold), 4),
        "speak_auroc": round(float(auc), 4) if auc is not None else None,
        "speak_f1": round(float(bm["f1"]), 4),
        "speak_precision": round(float(bm["precision"]), 4),
        "speak_recall": round(float(bm["recall"]), 4),
        "fpr": round(float(bm["false_positive_rate"]), 4),
        "scene_acc": round(float(sm["accuracy"]), 4),
        "scene_macro_f1": round(float(sm["macro_f1"]), 4),
        "bbox_iou": round(float(bb["iou_mean"]), 4) if bb.get("iou_mean") is not None else None,
        "bbox_iou50": round(float(bb["iou_at_0_5"]), 4) if bb.get("iou_at_0_5") is not None else None,
        "bbox_contain80": round(float(bb["containment_hit_0_8"]), 4) if bb.get("containment_hit_0_8") is not None else None,
        "bbox_priority80": round(float(bb["priority_containment_hit_0_8"]), 4) if bb.get("priority_containment_hit_0_8") is not None else None,
        "neg_abstain": {k: round(float(v), 4) for k, v in neg_abstain.items()},
        "trigger_rate_all": round(float(trig_all), 4),
        "trigger_rate_vlm_textfirst": round(float(trig_vlm_textfirst), 4),
        "cost_jpy_mo_all_nocache": round(trig_all * n_obs * c0),
        "cost_jpy_mo_textfirst_nocache": round(trig_vlm_textfirst * n_obs * c0),
        "cost_jpy_mo_textfirst_cache80": round(trig_vlm_textfirst * n_obs * c80),
    }


def evaluate_wiki_ood(preds, records, threshold):
    pmap = {p["id"]: p for p in preds}
    pos = [r for r in records if r["eval_role"] == "pos_fresh"]
    st = [r for r in records if r["eval_role"] == "neg_static"]
    sc = [r for r in records if r["eval_role"] == "neg_scroll"]
    return {
        "n_pages": len(pos),
        "pos_fresh_recall": round(sum(1 for r in pos if pmap[r["id"]]["speak"] >= threshold) / max(1, len(pos)), 4),
        "pos_scene_web_acc": round(sum(1 for r in pos if pmap[r["id"]]["scene"] == "web_article") / max(1, len(pos)), 4),
        "neg_static_abstain": round(sum(1 for r in st if pmap[r["id"]]["speak"] < threshold) / max(1, len(st)), 4),
        "neg_scroll_abstain": round(sum(1 for r in sc if pmap[r["id"]]["speak"] < threshold) / max(1, len(sc)), 4),
        "pos_scene_preds": {k: sum(1 for r in pos if pmap[r["id"]]["scene"] == k) for k in SCENES if any(pmap[r["id"]]["scene"] == k for r in pos)},
    }


def measure_latency(model, sample_img, sample_num, runs=40):
    model.eval()
    times = []
    with torch.no_grad():
        for _ in range(8):
            _ = model(sample_img, sample_num)
        for _ in range(runs):
            t0 = time.perf_counter()
            _ = model(sample_img, sample_num)
            times.append((time.perf_counter() - t0) * 1000.0)
    times.sort()
    return {
        "p50_ms": round(times[len(times) // 2], 2),
        "p95_ms": round(times[int(len(times) * 0.95)], 2),
        "mean_ms": round(sum(times) / len(times), 2),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scratch", required=True)
    ap.add_argument("--data-dir", required=True)
    ap.add_argument("--results-dir", required=True)
    ap.add_argument("--epochs", type=int, default=18)
    args = ap.parse_args()
    torch.set_num_threads(min(8, os.cpu_count() or 4))

    scratch = Path(args.scratch)
    data_dir = Path(args.data_dir)
    res_dir = Path(args.results_dir)
    res_dir.mkdir(parents=True, exist_ok=True)
    ckpt_dir = scratch / "checkpoints"
    ckpt_dir.mkdir(parents=True, exist_ok=True)

    jp_all = load_jsonl(data_dir / "jp_virtual_manifest.jsonl")
    en_all = load_jsonl(scratch / "en_synth" / "en_manifest.jsonl")
    wiki_all = load_jsonl(data_dir / "real_wiki_ja_ood_manifest.jsonl")

    jp_tr = [r for r in jp_all if r["split"] == "train"]
    jp_va = [r for r in jp_all if r["split"] == "val"]
    jp_te = [r for r in jp_all if r["split"] == "test"]
    en_tr = [r for r in en_all if r["split"] == "train"]
    en_va = [r for r in en_all if r["split"] == "val"]
    en_te = [r for r in en_all if r["split"] == "test"]

    print(f"Loaded: JP(tr={len(jp_tr)}, va={len(jp_va)}, te={len(jp_te)}), EN(tr={len(en_tr)}, va={len(en_va)}, te={len(en_te)}), WikiJA_OOD={len(wiki_all)}")

    # Compute train-only standardization stats
    en_mu, en_sd = compute_feat_stats(en_tr)
    jp_mu, jp_sd = compute_feat_stats(jp_tr)

    # Datasets
    ds_en_tr = ScreenDS(en_tr, scratch / "en_synth", True, en_mu, en_sd)
    ds_en_va = ScreenDS(en_va, scratch / "en_synth", True, en_mu, en_sd)
    ds_en_te = ScreenDS(en_te, scratch / "en_synth", True, en_mu, en_sd)
    ds_jp_from_en_te = ScreenDS(jp_te, scratch / "jp_virtual", True, en_mu, en_sd)
    ds_wiki_from_en = ScreenDS(wiki_all, scratch / "real_wiki_ja_eval", True, en_mu, en_sd)

    ds_jp_tr = ScreenDS(jp_tr, scratch / "jp_virtual", True, jp_mu, jp_sd)
    ds_jp_va = ScreenDS(jp_va, scratch / "jp_virtual", True, jp_mu, jp_sd)
    ds_jp_te = ScreenDS(jp_te, scratch / "jp_virtual", True, jp_mu, jp_sd)
    ds_wiki_jp = ScreenDS(wiki_all, scratch / "real_wiki_ja_eval", True, jp_mu, jp_sd)

    results = []
    wiki_results = {}
    runtime_info = {}
    failure_cases = []

    # ---------------------------------------------------------
    # Exp 1: Baseline A — Current main pure-Java VisionEscalationFilter (0 MB)
    # ---------------------------------------------------------
    print("[Exp 1] Evaluating Baseline A (main pure-Java VisionEscalationFilter)...")
    java_preds_jp = [{
        "id": r["id"],
        "speak": 1.0 if r["baseline"]["filter_allowed"] else 0.0,
        "scene": "unknown",
        "bbox": r["baseline"]["roi"],
    } for r in jp_te]
    res_java = evaluate_predictions("Baseline_PureJava_0MB", jp_te, java_preds_jp, 0.5)
    results.append(res_java)

    java_preds_wiki = [{
        "id": r["id"],
        "speak": 1.0 if r["baseline"]["filter_allowed"] else 0.0,
        "scene": "unknown",
        "bbox": [0.0, 0.0, 1.0, 1.0],
    } for r in wiki_all]
    wiki_results["Baseline_PureJava_0MB"] = evaluate_wiki_ood(java_preds_wiki, wiki_all, 0.5)

    # ---------------------------------------------------------
    # Exp 0: Cross-Domain Zero-Shot (Trained on EN PIL -> Tested on JP Edge + Real Wiki JA)
    # ---------------------------------------------------------
    print("[Exp 0] Training S-Hybrid on original EN PIL template dataset (for Cross-Domain OOD test)...")
    m_en, thr_en, p_en, t_en = train_torch_model("S-Hybrid_EN_train", ds_en_tr, ds_en_va, True, True, epochs=args.epochs)
    preds_en_id = predict_torch(m_en, ds_en_te)
    results.append(evaluate_predictions("S-Hybrid_EN_on_EN_test(sanity)", en_te, preds_en_id, thr_en))

    preds_en_on_jp = predict_torch(m_en, ds_jp_from_en_te)
    results.append(evaluate_predictions("Exp0_S-Hybrid_EN_ZeroShot_on_JP", jp_te, preds_en_on_jp, thr_en))
    preds_en_on_wiki = predict_torch(m_en, ds_wiki_from_en)
    wiki_results["Exp0_S-Hybrid_EN_ZeroShot_on_JP"] = evaluate_wiki_ood(preds_en_on_wiki, wiki_all, thr_en)

    # ---------------------------------------------------------
    # Exp 2: Baseline B — NumericOnly (13 features ONLY, NO Image CNN, <0.2 MB)
    # ---------------------------------------------------------
    print("[Exp 2] Training NumericOnly ablations (13 features only, NO image CNN)...")
    X_tr = np.array([[float(r["features"][k]) for k in FEATURE_KEYS] for r in jp_tr], dtype=np.float32)
    X_va = np.array([[float(r["features"][k]) for k in FEATURE_KEYS] for r in jp_va], dtype=np.float32)
    X_te = np.array([[float(r["features"][k]) for k in FEATURE_KEYS] for r in jp_te], dtype=np.float32)
    X_wk = np.array([[float(r["features"][k]) for k in FEATURE_KEYS] for r in wiki_all], dtype=np.float32)
    y_sp_tr = np.array([r["speak_gt"] for r in jp_tr])
    y_sc_tr = np.array([r["scene_gt"] for r in jp_tr])
    y_sp_va = [r["speak_gt"] for r in jp_va]

    hgb_sp = HistGradientBoostingClassifier(max_depth=4, max_iter=120, random_state=20261226).fit(X_tr, y_sp_tr)
    hgb_sc = HistGradientBoostingClassifier(max_depth=4, max_iter=120, random_state=20261226).fit(X_tr, y_sc_tr)
    thr_hgb, _ = em.best_threshold(y_sp_va, hgb_sp.predict_proba(X_va)[:, 1])
    hgb_preds_jp = [{
        "id": r["id"], "speak": float(p), "scene": str(sc), "bbox": [0.0, 0.0, 1.0, 1.0]
    } for r, p, sc in zip(jp_te, hgb_sp.predict_proba(X_te)[:, 1], hgb_sc.predict(X_te))]
    results.append(evaluate_predictions("Exp2_NumericOnly_HGB_13feat", jp_te, hgb_preds_jp, thr_hgb))
    hgb_preds_wiki = [{
        "id": r["id"], "speak": float(p), "scene": str(sc), "bbox": [0.0, 0.0, 1.0, 1.0]
    } for r, p, sc in zip(wiki_all, hgb_sp.predict_proba(X_wk)[:, 1], hgb_sc.predict(X_wk))]
    wiki_results["Exp2_NumericOnly_HGB_13feat"] = evaluate_wiki_ood(hgb_preds_wiki, wiki_all, thr_hgb)

    # Also train PyTorch NumericOnly 3-head MLP (same architecture minus CNN!)
    m_num, thr_num, p_num, t_num = train_torch_model("Exp2b_NumericOnly_MLP", ds_jp_tr, ds_jp_va, False, True, epochs=60, lr=4e-3)
    preds_num_jp = predict_torch(m_num, ds_jp_te)
    results.append(evaluate_predictions("Exp2b_NumericOnly_MLP_3head", jp_te, preds_num_jp, thr_num))
    preds_num_wiki = predict_torch(m_num, ds_wiki_jp)
    wiki_results["Exp2b_NumericOnly_MLP_3head"] = evaluate_wiki_ood(preds_num_wiki, wiki_all, thr_num)
    runtime_info["NumericOnly_MLP"] = {
        "params": p_num, "fp32_mb": round(p_num * 4 / 1e6, 3), "est_int8_mb": round(p_num / 1e6, 3),
        **measure_latency(m_num, ds_jp_te[0][0].unsqueeze(0), ds_jp_te[0][1].unsqueeze(0)),
    }

    # ---------------------------------------------------------
    # Exp 3: Student S-Img (Image CNN ONLY, same labels & split)
    # ---------------------------------------------------------
    print("[Exp 3] Training S-Img (CompactMobileNetV4, image only)...")
    m_img, thr_img, p_img, t_img = train_torch_model("Exp3_S-Img_JP", ds_jp_tr, ds_jp_va, True, False, epochs=args.epochs)
    preds_img_jp = predict_torch(m_img, ds_jp_te)
    results.append(evaluate_predictions("Exp3_S-Img_JP_retrained", jp_te, preds_img_jp, thr_img))
    preds_img_wiki = predict_torch(m_img, ds_wiki_jp)
    wiki_results["Exp3_S-Img_JP_retrained"] = evaluate_wiki_ood(preds_img_wiki, wiki_all, thr_img)
    runtime_info["S-Img"] = {
        "params": p_img, "fp32_mb": round(p_img * 4 / 1e6, 3), "est_int8_mb": round(p_img / 1e6, 3),
        **measure_latency(m_img, ds_jp_te[0][0].unsqueeze(0), ds_jp_te[0][1].unsqueeze(0)),
    }

    # ---------------------------------------------------------
    # Exp 4: Student S-Hybrid (Image CNN + 13 numerical features, same labels & split)
    # ---------------------------------------------------------
    print("[Exp 4] Training S-Hybrid (CompactMobileNetV4 + 13 features)...")
    m_hyb, thr_hyb, p_hyb, t_hyb = train_torch_model("Exp4_S-Hybrid_JP", ds_jp_tr, ds_jp_va, True, True, epochs=args.epochs)
    torch.save({"state_dict": m_hyb.state_dict(), "thr": thr_hyb, "mu": jp_mu.tolist(), "sd": jp_sd.tolist()}, ckpt_dir / "s_hybrid_jp_compact.pt")
    preds_hyb_jp = predict_torch(m_hyb, ds_jp_te)
    results.append(evaluate_predictions("Exp4_S-Hybrid_JP_retrained", jp_te, preds_hyb_jp, thr_hyb))
    preds_hyb_wiki = predict_torch(m_hyb, ds_wiki_jp)
    wiki_results["Exp4_S-Hybrid_JP_retrained"] = evaluate_wiki_ood(preds_hyb_wiki, wiki_all, thr_hyb)
    runtime_info["S-Hybrid"] = {
        "params": p_hyb, "fp32_mb": round(p_hyb * 4 / 1e6, 3), "est_int8_mb": round(p_hyb / 1e6, 3),
        **measure_latency(m_hyb, ds_jp_te[0][0].unsqueeze(0), ds_jp_te[0][1].unsqueeze(0)),
    }

    # ---------------------------------------------------------
    # Exp 4b: S-Hybrid + 2-Frame Temporal Pan-Scroll Confirmation Rule
    # ---------------------------------------------------------
    # Check if frame 0 of web_article/pan_scroll defers until frame 1 confirms non-pan
    # For pan_scroll, frame 0 is deferred (abstained) -> frame 1 sees pan motion -> abstained too!
    # Tradeoff: fresh web_article frame 0 also waits 1 cycle, while combat/menu/video/sns stay immediate.
    preds_hyb_2f = []
    by_src_p = {p["id"]: p for p in preds_hyb_jp}
    for r in jp_te:
        p = dict(by_src_p[r["id"]])
        f = r["features"]
        # Purely observable runtime rule (no GT label!):
        # On first appearance of a scroll-prone web_article, defer 1 tick; on subsequent frames, veto if pure translation
        is_scroll_motion = (r["frame_idx"] > 0 and (abs(f["shift_x_norm"]) + abs(f["shift_y_norm"])) >= 0.008 and f["mc_residual"] <= 0.045 and f["hsv_dist"] <= 0.24)
        is_first_web = (r["frame_idx"] == 0 and p["scene"] == "web_article")
        if is_scroll_motion or is_first_web:
            p["speak"] = min(p["speak"], 0.01)
        preds_hyb_2f.append(p)
    results.append(evaluate_predictions("Exp4b_S-Hybrid_plus_2Frame_ScrollGuard", jp_te, preds_hyb_2f, thr_hyb))

    # Collect failure cases (S-Hybrid JP & EN Zero-Shot)
    for tag, plist, thr in [
        ("S-Hybrid_JP", preds_hyb_jp, thr_hyb),
        ("S-Hybrid_EN_ZeroShot", preds_en_on_jp, thr_en),
    ]:
        pmap = {p["id"]: p for p in plist}
        for r in jp_te:
            p = pmap[r["id"]]
            sp_pred = 1 if p["speak"] >= thr else 0
            reasons = []
            if sp_pred != r["speak_gt"]:
                reasons.append("speak_FP" if sp_pred == 1 else "speak_FN")
            if p["scene"] != r["scene_gt"]:
                reasons.append(f"scene_err({p['scene']}!={r['scene_gt']})")
            if r["bbox_valid"]:
                iou = em.box_inter(em.safe_box(p["bbox"]), r["bbox_gt"]) / max(
                    1e-9, em.box_area(em.safe_box(p["bbox"])) + em.box_area(r["bbox_gt"]) - em.box_inter(em.safe_box(p["bbox"]), r["bbox_gt"])
                )
                if iou < 0.5:
                    reasons.append(f"bbox_low_iou({iou:.2f})")
            if reasons:
                failure_cases.append({
                    "model": tag, "id": r["id"], "category": r["category"],
                    "frame_idx": r["frame_idx"], "speak_gt": r["speak_gt"],
                    "speak_pred": round(p["speak"], 4), "threshold": round(thr, 4),
                    "scene_gt": r["scene_gt"], "scene_pred": p["scene"], "reasons": reasons,
                })

    # Write JSON + CSV + Failure Cases
    summary = {
        "schema": "engawa-sensenova-jp-virtual-eval-results-v1",
        "environment": {
            "device": "local_cpu_only", "paid_api_calls": 0, "colab_cu_used": 0.0,
            "img_size": [IMG_H, IMG_W], "epochs": args.epochs,
        },
        "jp_virtual_test_results": results,
        "real_wiki_ja_ood_results": wiki_results,
        "runtime_info": runtime_info,
        "failure_case_counts": {
            "S-Hybrid_JP": sum(1 for x in failure_cases if x["model"] == "S-Hybrid_JP"),
            "S-Hybrid_EN_ZeroShot": sum(1 for x in failure_cases if x["model"] == "S-Hybrid_EN_ZeroShot"),
        },
    }
    (res_dir / "comparison_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (res_dir / "FAILURE_CASES.json").write_text(json.dumps(failure_cases[:120], ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    csv_cols = [
        "name", "speak_auroc", "speak_f1", "speak_precision", "speak_recall", "fpr",
        "scene_acc", "scene_macro_f1", "bbox_iou", "bbox_iou50", "bbox_contain80", "bbox_priority80",
        "abstain_static", "abstain_pan_scroll", "abstain_flashing", "abstain_blackout", "abstain_blurry",
        "trigger_rate_all", "trigger_rate_vlm_textfirst", "cost_jpy_mo_textfirst_nocache", "cost_jpy_mo_textfirst_cache80",
    ]
    with (res_dir / "comparison_summary.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=csv_cols)
        w.writeheader()
        for r in results:
            na = r["neg_abstain"]
            w.writerow({
                "name": r["name"], "speak_auroc": r["speak_auroc"], "speak_f1": r["speak_f1"],
                "speak_precision": r["speak_precision"], "speak_recall": r["speak_recall"], "fpr": r["fpr"],
                "scene_acc": r["scene_acc"], "scene_macro_f1": r["scene_macro_f1"],
                "bbox_iou": r["bbox_iou"], "bbox_iou50": r["bbox_iou50"],
                "bbox_contain80": r["bbox_contain80"], "bbox_priority80": r["bbox_priority80"],
                "abstain_static": na.get("static_idle"), "abstain_pan_scroll": na.get("pan_scroll"),
                "abstain_flashing": na.get("flashing_ui_loop"), "abstain_blackout": na.get("blackout_drm"),
                "abstain_blurry": na.get("blurry_unreadable"),
                "trigger_rate_all": r["trigger_rate_all"], "trigger_rate_vlm_textfirst": r["trigger_rate_vlm_textfirst"],
                "cost_jpy_mo_textfirst_nocache": r["cost_jpy_mo_textfirst_nocache"],
                "cost_jpy_mo_textfirst_cache80": r["cost_jpy_mo_textfirst_cache80"],
            })

    print("\n=== SUMMARY TABLE (JP VIRTUAL TEST n=150) ===")
    for r in results:
        print(f"  {r['name']:40s} | AUROC={str(r['speak_auroc']):6s} | F1={r['speak_f1']:.3f} | FPR={r['fpr']:.3f} | "
              f"scene={r['scene_acc']:.3f} | IoU={str(r['bbox_iou']):6s} | pan_abs={r['neg_abstain'].get('pan_scroll', 'n/a')}")
    print("\n=== REAL WIKIPEDIA JA OOD (n=15 real CC BY-SA 4.0 pages) ===")
    for k, v in wiki_results.items():
        print(f"  {k:40s} | pos_rec={v['pos_fresh_recall']:.3f} | scene_web={v['pos_scene_web_acc']:.3f} | "
              f"static_abs={v['neg_static_abstain']:.3f} | scroll_abs={v['neg_scroll_abstain']:.3f}")
    print("\n=== RUNTIME INFO (Local CPU) ===")
    print(json.dumps(runtime_info, indent=2))


if __name__ == "__main__":
    main()

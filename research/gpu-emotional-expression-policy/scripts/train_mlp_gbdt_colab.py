#!/usr/bin/env python3
"""Trains compact MLP (Method C) and GBDT (Method B) policies on Colab GPU/CPU.

Outputs int8-quantised EPM1 MLP artifacts, GBDT joblib bundles, predictions on all
evaluation splits, and a training history JSON. No paid APIs; no image data.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import pickle
import struct
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, "/content")
sys.path.insert(0, str(Path(__file__).resolve().parent))
from features import DENSE_DIM, DENSE_NAMES, extract_dense, hashed_sparse, ngram_counts  # noqa: E402
from scenario_schema import CONTINUITIES, EMOTIONS, MODES, PRESETS, TARGETS  # noqa: E402

HEAD_ORDER = ["preset", "emotion", "target", "mode", "continuity", "intensity", "abstain"]
CLASS_LISTS = {
    "preset": PRESETS,
    "emotion": EMOTIONS,
    "target": TARGETS,
    "mode": MODES,
    "continuity": CONTINUITIES,
}

MLP_CONFIGS = {
    # capacity tag: (sparse_dim, hidden)
    "100kb": (1792, 48),
    "1mb": (8192, 96),
    "5mb": (16384, 256),
    "10mb": (32768, 288),
}
GBDT_CONFIGS = {
    "100kb": {"max_iter": 30, "max_leaf_nodes": 15, "max_bins": 64, "tfidf_features": 192, "learning_rate": 0.12},
    "1mb": {"max_iter": 90, "max_leaf_nodes": 31, "max_bins": 128, "tfidf_features": 384, "learning_rate": 0.10},
}

def load_rows(path):
    return [json.loads(l) for l in Path(path).read_text(encoding="utf-8").splitlines() if l.strip()]

def weak_targets(row):
    lab = row["labels"]
    return {
        "preset": lab["ideal_presets"][0],
        "emotion": lab["expected_emotion"],
        "target": lab["expected_target"],
        "mode": lab["expected_mode"],
        "continuity": lab["expected_continuity"],
        "intensity": float(lab["expected_intensity"]),
        "abstain": float(bool(lab.get("abstain_expected", False))),
    }

def teacher_targets(tlab, row):
    t = tlab["labels"] if "labels" in tlab else tlab
    preset = t.get("preferred_preset", "normal_close")
    if preset not in PRESETS:
        preset = "normal_close"
    emo = t.get("emotion", "neutral")
    if emo not in EMOTIONS:
        emo = "neutral"
    tgt = t.get("emotion_target", t.get("target", "event"))
    if tgt not in TARGETS:
        tgt = "event"
    mode = t.get("speech_mode", t.get("mode", "speak"))
    if mode not in MODES:
        mode = "speak"
    cont = t.get("continuity", "continue")
    if cont not in CONTINUITIES:
        cont = "continue"
    return {
        "preset": preset,
        "emotion": emo,
        "target": tgt,
        "mode": mode,
        "continuity": cont,
        "intensity": float(t.get("emotion_intensity", 0.5)),
        "abstain": float(bool(row["labels"].get("abstain_expected", False))),
    }

def build_target_tables(rows, teacher_map, regime, teacher_weight, weak_weight):
    """Return train_rows and per-row target dicts + weights (only split=train)."""
    train = [r for r in rows if r["split"] == "train"]
    selected = []
    for r in train:
        has_t = r["id"] in teacher_map
        if regime == "weak_all":
            selected.append((r, weak_targets(r), 1.0, "weak"))
        elif regime == "teacher_only":
            if has_t:
                selected.append((r, teacher_targets(teacher_map[r["id"]], r), 1.0, "teacher"))
        elif regime == "teacher_mix":
            if has_t:
                selected.append((r, teacher_targets(teacher_map[r["id"]], r), teacher_weight, "teacher"))
            else:
                selected.append((r, weak_targets(r), weak_weight, "weak"))
        elif regime == "teacher_mix_unweighted":
            if has_t:
                selected.append((r, teacher_targets(teacher_map[r["id"]], r), 1.0, "teacher"))
            else:
                selected.append((r, weak_targets(r), 1.0, "weak"))
        else:
            raise ValueError(regime)
    return selected

def prep_eval(rows):
    splits = {}
    for sp in ("train", "dev", "test_id", "test_ood_extra", "test_ood"):
        rs = [r for r in rows if r["split"] == sp]
        if rs:
            splits[sp] = rs
    return splits

# ---------------------------------------------------------------------------
# MLP
# ---------------------------------------------------------------------------
class TorchMLP:
    pass

def make_torch_mlp(torch, nn, n_sparse, dense_dim, hidden):
    class MLP(nn.Module):
        def __init__(self):
            super().__init__()
            self.w1 = nn.Linear(n_sparse + dense_dim, hidden)
            self.drop = nn.Dropout(0.15)
            self.act = nn.ReLU()
            self.heads = nn.ModuleDict({
                "preset": nn.Linear(hidden, len(CLASS_LISTS["preset"])),
                "emotion": nn.Linear(hidden, len(CLASS_LISTS["emotion"])),
                "target": nn.Linear(hidden, len(CLASS_LISTS["target"])),
                "mode": nn.Linear(hidden, len(CLASS_LISTS["mode"])),
                "continuity": nn.Linear(hidden, len(CLASS_LISTS["continuity"])),
                "intensity": nn.Linear(hidden, 1),
                "abstain": nn.Linear(hidden, 1),
            })
        def forward(self, x):
            h = self.act(self.w1(x))
            h2 = self.drop(h)
            out = {k: self.heads[k](h2) for k in ("preset", "emotion", "target", "mode", "continuity")}
            out["intensity"] = self.heads["intensity"](h2).squeeze(-1)
            out["abstain"] = self.heads["abstain"](h2).squeeze(-1)
            return out
    return MLP()

def build_sparse_cache(rows, dim):
    """Precompute hash32 counts once per row then bucket lists for a given dim."""
    cache = []
    for r in rows:
        counts = ngram_counts([r.get("user_utterance", "") or "", r.get("character_utterance", "") or "", r.get("situation", "") or ""])
        acc = {}
        for h, c in counts.items():
            idx = h % dim
            acc[idx] = acc.get(idx, 0.0) + math.log1p(c) * 0.35
        cache.append(list(acc.items()))
    return cache

def encode_target(t):
    return {
        "preset": CLASS_LISTS["preset"].index(t["preset"]),
        "emotion": CLASS_LISTS["emotion"].index(t["emotion"]),
        "target": CLASS_LISTS["target"].index(t["target"]),
        "mode": CLASS_LISTS["mode"].index(t["mode"]),
        "continuity": CLASS_LISTS["continuity"].index(t["continuity"]),
        "intensity": float(t["intensity"]),
        "abstain": float(t["abstain"]),
    }

def collate_mlp(torch, batch_rows, batch_sparse, dense_std_matrix, batch_targets=None):
    B = len(batch_rows)
    N = batch_sparse[0][1] if False else None
    return None

def make_mlp_batch(torch, rows, sparse_lists, dense_std, dim, idxs, targets=None):
    D = DENSE_DIM
    x = torch.zeros((len(idxs), dim + D), dtype=torch.float32)
    for bi, ri in enumerate(idxs):
        sp = sparse_lists[ri]
        if sp:
            ind = torch.tensor([k for k, v in sp], dtype=torch.long)
            val = torch.tensor([v for k, v in sp], dtype=torch.float32)
            x[bi].index_put_((ind,), val, accumulate=True)
        x[bi, dim:] = torch.from_numpy(dense_std[ri])
    y = None
    if targets is not None:
        y = {k: torch.tensor([targets[ri][k] for ri in idxs], dtype=torch.long if k in ("preset","emotion","target","mode","continuity") else torch.float32) for k in ("preset","emotion","target","mode","continuity","intensity","abstain")}
    return x, y

def mlp_loss(torch, F, out, y, weights, loss_weights):
    loss = 0.0
    for head in ("preset", "emotion", "target", "mode", "continuity"):
        ce = F.cross_entropy(out[head], y[head], reduction="none")
        loss = loss + loss_weights[head] * (ce * weights).mean()
    mse = F.mse_loss(out["intensity"], y["intensity"], reduction="none")
    loss = loss + loss_weights["intensity"] * (mse * weights).mean()
    bce = F.binary_cross_entropy_with_logits(out["abstain"], y["abstain"], reduction="none")
    loss = loss + loss_weights["abstain"] * (bce * weights).mean()
    return loss

def export_mlp(model, n_sparse, dense_dim, hidden, mean, std, meta_extra, out_dir):
    import torch
    out_dir.mkdir(parents=True, exist_ok=True)
    w1 = model.w1.weight.detach().cpu().numpy().astype(np.float32)  # [H, N+D]
    b1 = model.w1.bias.detach().cpu().numpy().astype(np.float32)    # [H]
    W_hashed = w1[:, :n_sparse].T  # [N,H]
    W_dense_std = w1[:, n_sparse:].T  # [D,H]
    mean = np.asarray(mean, dtype=np.float32); std = np.asarray(std, dtype=np.float32)
    W_dense_raw = W_dense_std / std[:, None]
    b_folded = b1 - (W_dense_std * (mean / std)[:, None]).sum(axis=0)
    col_max = np.maximum(np.abs(W_hashed).max(axis=0), np.abs(W_dense_raw).max(axis=0))
    scale1 = np.where(col_max > 1e-8, col_max / 127.0, 1.0).astype(np.float32)
    qh = np.clip(np.rint(W_hashed / scale1[None, :]), -127, 127).astype(np.int8)
    qd = np.clip(np.rint(W_dense_raw / scale1[None, :]), -127, 127).astype(np.int8)
    heads = {}
    for name in HEAD_ORDER:
        lin = model.heads[name]
        W = lin.weight.detach().cpu().numpy().astype(np.float32)  # [C,H]
        b = lin.bias.detach().cpu().numpy().astype(np.float32)    # [C]
        Wt = W.T  # [H,C]
        cmax = np.abs(Wt).max(axis=0)
        sc = np.where(cmax > 1e-8, cmax / 127.0, 1.0).astype(np.float32)
        q = np.clip(np.rint(Wt / sc[None, :]), -127, 127).astype(np.int8)
        heads[name] = (q, sc, b)
    # Binary EPM1
    buf = bytearray()
    buf += b"EPM1"
    buf += struct.pack("<IIIII", 1, n_sparse, dense_dim, hidden, len(HEAD_ORDER))
    for name in HEAD_ORDER:
        nb = name.encode("utf-8")
        buf += struct.pack("<I", len(nb)) + nb
        buf += struct.pack("<I", heads[name][0].shape[1])
    buf += qh.tobytes()
    buf += qd.tobytes()
    buf += scale1.astype("<f4").tobytes()
    buf += b_folded.astype("<f4").tobytes()
    for name in HEAD_ORDER:
        q, sc, b = heads[name]
        buf += q.tobytes()
        buf += sc.astype("<f4").tobytes()
        buf += b.astype("<f4").tobytes()
    bin_path = out_dir / "model.bin"
    bin_path.write_bytes(bytes(buf))
    meta = {
        "schema": "engawa-psd-emotion-mlp-v1",
        "format": "EPM1",
        "model_type": "hashed-char-ngram-mlp",
        "quantization": "int8 per-column symmetric (first layer folded dense standardization; heads per-class)",
        "n_sparse": n_sparse, "dense_dim": dense_dim, "hidden": hidden,
        "heads": list(HEAD_ORDER),
        "classes": {k: CLASS_LISTS[k] for k in ("preset", "emotion", "target", "mode", "continuity")},
        "dense_features": DENSE_NAMES,
        "feature_version": "android-available-v1",
        "ngram": "char 1..3, NFKC, lower, whitespace removed, FNV-1a 32 over UTF-8, log1p(count)*0.35",
        "bin_sha256": hashlib.sha256(bytes(buf)).hexdigest(),
        "bin_bytes": len(buf),
    }
    meta.update(meta_extra)
    # JVM/Android-friendly metadata sidecar (no JSON parser needed in pure-Java runtime).
    runtime_lines = [
        "format=EPM1", "version=1", f"n_sparse={n_sparse}", f"dense_dim={dense_dim}", f"hidden={hidden}",
        "heads=" + ",".join(HEAD_ORDER),
    ]
    for hname in ("preset", "emotion", "target", "mode", "continuity"):
        runtime_lines.append(f"classes_{hname}=" + ",".join(CLASS_LISTS[hname]))
    runtime_lines.append("dense_features=" + ",".join(DENSE_NAMES))
    (out_dir / "runtime.txt").write_text("\n".join(runtime_lines) + "\n", encoding="utf-8")
    (out_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    total = bin_path.stat().st_size + (out_dir / "meta.json").stat().st_size + (out_dir / "runtime.txt").stat().st_size
    meta["artifact_total_bytes"] = total
    meta["runtime_txt_bytes"] = (out_dir / "runtime.txt").stat().st_size
    (out_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return total

def train_mlp(rows, teacher_map, regime, cfg_tag, args, out_root, eval_splits):
    import torch
    import torch.nn as nn
    import torch.nn.functional as F
    torch.manual_seed(args.seed + sum(ord(c) for c in cfg_tag + regime))
    np.random.seed(args.seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    n_sparse, hidden = MLP_CONFIGS[cfg_tag]
    train_items = build_target_tables(rows, teacher_map, regime, args.teacher_weight, args.weak_weight)
    print(f"[MLP {cfg_tag} {regime}] train rows={len(train_items)} teacher={sum(1 for x in train_items if x[3]=='teacher')} sparse={n_sparse} hidden={hidden}", flush=True)
    train_rows = [x[0] for x in train_items]
    train_targets = [encode_target(x[1]) for x in train_items]
    train_weights = np.array([x[2] for x in train_items], dtype=np.float32)
    all_rows = rows
    dense_raw = np.array([extract_dense(r) for r in all_rows], dtype=np.float32)
    # train_items order follows rows with split=train; map global row index -> encoded target.
    train_idx_all = [i for i, r in enumerate(all_rows) if r["split"] == "train"]
    assert len(train_idx_all) == len(train_rows)
    target_by_global = [None] * len(all_rows)
    for k, gi in enumerate(train_idx_all):
        target_by_global[gi] = train_targets[k]
    train_idx = train_idx_all
    mean = dense_raw[train_idx].mean(axis=0)
    std = dense_raw[train_idx].std(axis=0)
    std[std < 1e-5] = 1.0
    dense_std = ((dense_raw - mean) / std).astype(np.float32)
    # sparse cache per dim (all rows)
    t0 = time.time()
    sparse_cache = build_sparse_cache(all_rows, n_sparse)
    print(f"[MLP {cfg_tag} {regime}] sparse cache built in {time.time()-t0:.1f}s", flush=True)
    model = make_torch_mlp(torch, nn, n_sparse, DENSE_DIM, hidden).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=1e-4)
    loss_weights = {"preset": 2.0, "emotion": 0.7, "target": 0.5, "mode": 0.6, "continuity": 0.6, "intensity": 1.0, "abstain": 0.4}
    rng = np.random.default_rng(args.seed)
    history = []
    dev_rows = [r for r in rows if r["split"] == "dev"]
    best_score = -1.0
    best_state = None
    for epoch in range(1, args.epochs + 1):
        model.train()
        order = rng.permutation(len(train_items))
        tot_loss = 0.0; nb = 0
        for s in range(0, len(order), args.batch_size):
            bpos = order[s:s + args.batch_size]
            idxs = [train_idx[k] for k in bpos]
            x, y = make_mlp_batch(torch, all_rows, sparse_cache, dense_std, n_sparse, idxs, target_by_global)
            w = torch.from_numpy(train_weights[bpos])
            # y index mapping: targets list indexed by global row index? make_mlp_batch uses targets[ri]; create full target map
            # (built below once outside loop for speed)
            x = x.to(device); w = w.to(device)
            y = {k: v.to(device) for k, v in y.items()} if y is not None else None
            # targets issue: build global targets array
            opt.zero_grad()
            out = model(x)
            loss = mlp_loss(torch, F, out, y, w, loss_weights)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 2.0)
            opt.step()
            tot_loss += float(loss.item()); nb += 1
        # dev quick preset accuracy (weak labels; teacher labels not used for selection)
        model.eval()
        dev_ok = 0
        dev_idx = [i for i, r in enumerate(all_rows) if r["split"] == "dev"]
        with torch.no_grad():
            for s in range(0, len(dev_idx), 256):
                idxs = dev_idx[s:s+256]
                dr = [all_rows[i] for i in idxs]
                x, _ = make_mlp_batch(torch, all_rows, sparse_cache, dense_std, n_sparse, idxs)
                out = model(x.to(device))
                pred = out["preset"].argmax(dim=1).cpu().numpy()
                true = [CLASS_LISTS["preset"].index(r["labels"]["ideal_presets"][0]) for r in dr]
                dev_ok += int((pred == np.array(true)).sum())
        dev_acc = dev_ok / max(1, len(dev_rows))
        history.append({"epoch": epoch, "loss": round(tot_loss / max(1, nb), 4), "dev_weak_preset_rate": round(100 * dev_acc, 2)})
        print(f"[MLP {cfg_tag} {regime}] epoch {epoch}/{args.epochs} loss={tot_loss/max(1,nb):.4f} dev_weak_preset={100*dev_acc:.1f}%", flush=True)
        if dev_acc > best_score:
            best_score = dev_acc
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
        elif epoch >= args.min_epochs and epoch - (history[-1].get("best_epoch", epoch)) > 0:
            pass
    if best_state is not None:
        model.load_state_dict(best_state)
    out_dir = out_root / f"mlp_{cfg_tag}"
    total = export_mlp(model, n_sparse, DENSE_DIM, hidden, mean, std, {
        "capacity_tag": cfg_tag,
        "regime": regime,
        "train_rows": len(train_items),
        "teacher_labeled_rows": sum(1 for x in train_items if x[3] == "teacher"),
        "weak_labeled_rows": sum(1 for x in train_items if x[3] == "weak"),
        "teacher_weight": args.teacher_weight if regime == "teacher_mix" else None,
        "weak_weight": args.weak_weight if regime == "teacher_mix" else None,
        "epochs": args.epochs,
        "seed": args.seed,
        "history": history,
        "license": "Apache-2.0 (pure research artifact; no third-party weights)",
        "trained_on_gpu": str(device),
    }, out_dir)
    print(f"[MLP {cfg_tag} {regime}] exported {out_dir} artifact_bytes={total} ({total/1024:.1f} KB)", flush=True)
    # predictions via reference quantized runtime
    from mlp_runtime import MLPModel
    rt = MLPModel(out_dir)
    pred_rows = []
    for r in rows:
        if r["split"] in eval_splits:
            t0 = time.perf_counter()
            p = rt.predict_one(r)
            ms = (time.perf_counter() - t0) * 1000.0
            p["latency_ms"] = round(ms, 4)
            pred_rows.append({"scenario_id": r["id"], "split": r["split"], "category": r["category"], "method": f"C_mlp_{cfg_tag}_{regime}", "pred": p})
    pred_path = out_dir / "predictions.jsonl"
    with pred_path.open("w", encoding="utf-8") as f:
        for p in pred_rows:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")
    meta = json.loads((out_dir / "meta.json").read_text(encoding="utf-8"))
    meta["artifact_total_bytes"] = meta.get("artifact_total_bytes", total)
    meta["artifact_total_kb"] = round(meta["artifact_total_bytes"] / 1024.0, 2)
    (out_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return meta, pred_path

def train_gbdt(rows, teacher_map, regime, cfg_tag, args, out_root, eval_splits):
    from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
    from sklearn.feature_extraction.text import TfidfVectorizer
    from scipy import sparse
    cfg = GBDT_CONFIGS[cfg_tag]
    train_items = build_target_tables(rows, teacher_map, regime, args.teacher_weight, args.weak_weight)
    print(f"[GBDT {cfg_tag} {regime}] train rows={len(train_items)}", flush=True)
    train_rows = [x[0] for x in train_items]
    train_targets = [encode_target(x[1]) for x in train_items]
    train_weights = np.array([x[2] for x in train_items], dtype=np.float32)
    def text_of(r):
        return (r.get("user_utterance", "") or "") + " " + (r.get("character_utterance", "") or "") + " " + (r.get("situation", "") or "")
    vec = TfidfVectorizer(analyzer="char", ngram_range=(1, 3), min_df=3, max_features=cfg["tfidf_features"], sublinear_tf=True)
    Xtxt_tr = vec.fit_transform([text_of(r) for r in train_rows])
    Xd_tr = np.array([extract_dense(r) for r in train_rows], dtype=np.float32)
    Xtr = sparse.hstack([sparse.csr_matrix(Xd_tr), Xtxt_tr], format="csr").toarray().astype(np.float32)
    models = {}
    t0 = time.time()
    for head in ("preset", "emotion", "target", "mode", "continuity"):
        y = np.array([t[head] for t in train_targets], dtype=np.int64)
        clf = HistGradientBoostingClassifier(
            max_iter=cfg["max_iter"], max_leaf_nodes=cfg["max_leaf_nodes"], max_bins=cfg["max_bins"],
            learning_rate=cfg["learning_rate"], random_state=args.seed, early_stopping=False, l2_regularization=0.1,
        )
        clf.fit(Xtr, y, sample_weight=train_weights)
        models[head] = clf
        print(f"[GBDT {cfg_tag} {regime}] fitted {head} in {time.time()-t0:.1f}s", flush=True)
    y_int = np.array([t["intensity"] for t in train_targets], dtype=np.float32)
    reg = HistGradientBoostingRegressor(max_iter=cfg["max_iter"], max_leaf_nodes=cfg["max_leaf_nodes"], max_bins=cfg["max_bins"], learning_rate=cfg["learning_rate"], random_state=args.seed, early_stopping=False)
    reg.fit(Xtr, y_int, sample_weight=train_weights)
    models["intensity"] = reg
    y_abs = np.array([t["abstain"] for t in train_targets], dtype=np.int64)
    clf_abs = HistGradientBoostingClassifier(max_iter=max(20, cfg["max_iter"] // 2), max_leaf_nodes=cfg["max_leaf_nodes"], max_bins=cfg["max_bins"], learning_rate=cfg["learning_rate"], random_state=args.seed, early_stopping=False)
    clf_abs.fit(Xtr, y_abs, sample_weight=train_weights)
    models["abstain"] = clf_abs
    out_dir = out_root / f"gbdt_{cfg_tag}"
    out_dir.mkdir(parents=True, exist_ok=True)
    bundle = {"models": models, "vectorizer": vec, "classes": CLASS_LISTS, "config": cfg, "regime": regime, "train_rows": len(train_items)}
    with (out_dir / "model.pkl").open("wb") as f:
        pickle.dump(bundle, f, protocol=5)
    size = (out_dir / "model.pkl").stat().st_size
    meta = {
        "schema": "engawa-psd-emotion-gbdt-v1", "model_type": "hist-gradient-boosting + char tfidf",
        "capacity_tag": cfg_tag, "regime": regime, "train_rows": len(train_items),
        "teacher_labeled_rows": sum(1 for x in train_items if x[3] == "teacher"),
        "weak_labeled_rows": sum(1 for x in train_items if x[3] == "weak"),
        "config": cfg, "artifact_bytes": size, "artifact_kb": round(size / 1024.0, 2),
        "classes": CLASS_LISTS, "seed": args.seed, "license": "Apache-2.0 (pure research artifact; no third-party weights)",
    }
    (out_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # Predictions are generated on CPU by the caller in a helper to avoid giant JSON serialization of all rows
    return out_dir, bundle, vec, meta

def predict_gbdt(bundle, rows, eval_splits, method_prefix):
    from scipy import sparse
    from features import extract_dense
    models = bundle["models"]; vec = bundle["vectorizer"]
    def text_of(r):
        return (r.get("user_utterance", "") or "") + " " + (r.get("character_utterance", "") or "") + " " + (r.get("situation", "") or "")
    preds = []
    # Batch transform all rows at once (fast)
    Xtxt = vec.transform([text_of(r) for r in rows])
    Xd = np.array([extract_dense(r) for r in rows], dtype=np.float32)
    X = sparse.hstack([sparse.csr_matrix(Xd), Xtxt], format="csr").toarray().astype(np.float32)
    proba_preset = models["preset"].predict_proba(X)
    pred_preset_idx = proba_preset.argmax(axis=1)
    pred_emotion = models["emotion"].predict(X)
    pred_target = models["target"].predict(X)
    pred_mode = models["mode"].predict(X)
    pred_cont = models["continuity"].predict(X)
    pred_int = models["intensity"].predict(X)
    pred_abs_proba = models["abstain"].predict_proba(X)[:, 1]
    from scenario_schema import MOTION_BY_PRESET
    for i, r in enumerate(rows):
        if r["split"] not in eval_splits:
            continue
        preset = CLASS_LISTS["preset"][int(pred_preset_idx[i])]
        conf = float(proba_preset[i][int(pred_preset_idx[i])])
        abs_p = float(pred_abs_proba[i])
        p = {
            "preset": preset,
            "gesture": MOTION_BY_PRESET[preset],
            "emotion": CLASS_LISTS["emotion"][int(pred_emotion[i])],
            "emotion_intensity": round(float(max(0.0, min(1.0, pred_int[i]))), 4),
            "target": CLASS_LISTS["target"][int(pred_target[i])],
            "mode": CLASS_LISTS["mode"][int(pred_mode[i])],
            "continuity": CLASS_LISTS["continuity"][int(pred_cont[i])],
            "abstained": bool(abs_p >= 0.5),
            "confidence": round(min(1.0, conf * (1.0 - abs_p) + 0.05), 4),
            "abstain_prob": abs_p,
        }
        preds.append({"scenario_id": r["id"], "split": r["split"], "category": r["category"], "method": method_prefix, "pred": p})
    return preds

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="/content/scenarios_all.jsonl")
    ap.add_argument("--teacher-labels", default="")
    ap.add_argument("--out-root", default="/content/models_out")
    ap.add_argument("--regimes", default="weak_all,teacher_mix")
    ap.add_argument("--mlp-configs", default="100kb,1mb,5mb,10mb")
    ap.add_argument("--gbdt-configs", default="100kb,1mb")
    ap.add_argument("--epochs", type=int, default=10)
    ap.add_argument("--min-epochs", type=int, default=4)
    ap.add_argument("--batch-size", type=int, default=128)
    ap.add_argument("--lr", type=float, default=1.2e-3)
    ap.add_argument("--seed", type=int, default=20261222)
    ap.add_argument("--teacher-weight", type=float, default=3.0)
    ap.add_argument("--weak-weight", type=float, default=0.5)
    ap.add_argument("--skip-gbdt", action="store_true")
    ap.add_argument("--skip-mlp", action="store_true")
    args = ap.parse_args()
    rows = load_rows(args.data)
    teacher_map = {}
    if args.teacher_labels and Path(args.teacher_labels).exists():
        for line in Path(args.teacher_labels).read_text(encoding="utf-8").splitlines():
            if line.strip():
                t = json.loads(line)
                teacher_map[t["scenario_id"]] = t
    print("rows", len(rows), "teacher labels loaded", len(teacher_map), flush=True)
    out_root = Path(args.out_root)
    out_root.mkdir(parents=True, exist_ok=True)
    eval_splits = {"dev", "test_id", "test_ood_extra", "test_ood"}
    regimes = [x.strip() for x in args.regimes.split(",") if x.strip()]
    all_meta = []
    import torch
    print("torch", torch.__version__, "cuda", torch.cuda.is_available(), torch.cuda.get_device_name(0) if torch.cuda.is_available() else "", flush=True)
    if not args.skip_mlp:
        for regime in regimes:
            for cfg_tag in [x.strip() for x in args.mlp_configs.split(",") if x.strip()]:
                dir_root = out_root / regime
                dir_root.mkdir(parents=True, exist_ok=True)
                meta, pred_path = train_mlp(rows, teacher_map, regime, cfg_tag, args, dir_root, eval_splits)
                all_meta.append({"type": "mlp", "regime": regime, "capacity": cfg_tag, "meta": meta, "predictions": str(pred_path)})
                import json as _json
                (_json_path := dir_root / f"mlp_{cfg_tag}" / "meta.json").write_text(_json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if not args.skip_gbdt:
        for regime in regimes:
            for cfg_tag in [x.strip() for x in args.gbdt_configs.split(",") if x.strip()]:
                dir_root = out_root / regime
                dir_root.mkdir(parents=True, exist_ok=True)
                out_dir, bundle, vec, meta = train_gbdt(rows, teacher_map, regime, cfg_tag, args, dir_root, eval_splits)
                preds = predict_gbdt(bundle, rows, eval_splits, f"B_gbdt_{cfg_tag}_{regime}")
                with (out_dir / "predictions.jsonl").open("w", encoding="utf-8") as f:
                    for p in preds:
                        f.write(json.dumps(p, ensure_ascii=False) + "\n")
                all_meta.append({"type": "gbdt", "regime": regime, "capacity": cfg_tag, "meta": meta, "predictions": str(out_dir / "predictions.jsonl")})
                print(f"[GBDT {cfg_tag} {regime}] saved {out_dir} size={meta['artifact_kb']}KB preds={len(preds)}", flush=True)
    (out_root / "training_summary.json").write_text(json.dumps(all_meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("ALL DONE", flush=True)

if __name__ == "__main__":
    main()

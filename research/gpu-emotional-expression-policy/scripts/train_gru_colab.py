#!/usr/bin/env python3
"""Trains compact temporal GRU policies (Method D) on Colab GPU and exports int8 npz artifacts."""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, "/content")
sys.path.insert(0, str(Path(__file__).resolve().parent))
from features import DENSE_DIM, extract_dense, ngram_counts, fnv1a32, _normalize  # noqa: E402
from scenario_schema import CONTINUITIES, EMOTIONS, MODES, MOTION_BY_PRESET, PRESETS, TARGETS  # noqa: E402

CLASS_LISTS = {"preset": PRESETS, "emotion": EMOTIONS, "target": TARGETS, "mode": MODES, "continuity": CONTINUITIES}
HEAD_ORDER = ["preset", "emotion", "target", "mode", "continuity", "intensity", "abstain"]
GRU_CONFIGS = {
    "100kb": {"n_sparse": 2048, "emb": 24, "hidden": 48},
    "1mb": {"n_sparse": 12288, "emb": 64, "hidden": 64},
    "5mb": {"n_sparse": 32768, "emb": 128, "hidden": 128},
    "10mb": {"n_sparse": 65536, "emb": 144, "hidden": 128},
}
NEUTRAL_RUNTIME = {
    "mood_valence": 0.0, "mood_arousal": 0.25, "mood_energy": 0.6, "mood_sleepiness": 0.2,
    "occ_dominant": "neutral", "occ_intensity": 0.2, "occ_secondary": "", "occ_secondary_intensity": 0.0,
    "continuity_afterglow": 0.0, "confidence": 0.8, "contested": False, "topic_changed": False,
    "user_distress": False, "humor_mode": "none", "humor_serious": False, "prev_preset": "normal_close",
    "prev_repeat_count": 0, "duplicate_evidence": False, "silence_ms": 0,
}

def load_rows(path):
    return [json.loads(l) for l in Path(path).read_text(encoding="utf-8").splitlines() if l.strip()]

def weak_targets(row):
    lab = row["labels"]
    return {"preset": lab["ideal_presets"][0], "emotion": lab["expected_emotion"], "target": lab["expected_target"],
            "mode": lab["expected_mode"], "continuity": lab["expected_continuity"],
            "intensity": float(lab["expected_intensity"]), "abstain": float(bool(lab.get("abstain_expected", False)))}

def teacher_targets(tlab, row):
    t = tlab["labels"] if "labels" in tlab else tlab
    p = t.get("preferred_preset", "normal_close"); p = p if p in PRESETS else "normal_close"
    e = t.get("emotion", "neutral"); e = e if e in EMOTIONS else "neutral"
    g = t.get("emotion_target", t.get("target", "event")); g = g if g in TARGETS else "event"
    m = t.get("speech_mode", t.get("mode", "speak")); m = m if m in MODES else "speak"
    c = t.get("continuity", "continue"); c = c if c in CONTINUITIES else "continue"
    return {"preset": p, "emotion": e, "target": g, "mode": m, "continuity": c,
            "intensity": float(t.get("emotion_intensity", 0.5)), "abstain": float(bool(row["labels"].get("abstain_expected", False)))}

def build_target_tables(rows, teacher_map, regime, teacher_weight, weak_weight):
    out = []
    for r in rows:
        if r["split"] != "train":
            continue
        has_t = r["id"] in teacher_map
        if regime == "weak_all":
            out.append((r, weak_targets(r), 1.0, "weak"))
        elif regime == "teacher_only":
            if has_t:
                out.append((r, teacher_targets(teacher_map[r["id"]], r), 1.0, "teacher"))
        elif regime == "teacher_mix":
            if has_t:
                out.append((r, teacher_targets(teacher_map[r["id"]], r), teacher_weight, "teacher"))
            else:
                out.append((r, weak_targets(r), weak_weight, "weak"))
        elif regime == "teacher_mix_unweighted":
            out.append((r, teacher_targets(teacher_map[r["id"]], r) if has_t else weak_targets(r), 1.0, "teacher" if has_t else "weak"))
        else:
            raise ValueError(regime)
    return out

def encode_target(t):
    return {"preset": CLASS_LISTS["preset"].index(t["preset"]), "emotion": CLASS_LISTS["emotion"].index(t["emotion"]),
            "target": CLASS_LISTS["target"].index(t["target"]), "mode": CLASS_LISTS["mode"].index(t["mode"]),
            "continuity": CLASS_LISTS["continuity"].index(t["continuity"]), "intensity": float(t["intensity"]), "abstain": float(t["abstain"])}

def turn_texts(row):
    turns = []
    for t in (row.get("recent_turns") or [])[-4:]:
        sp = t.get("speaker", "user")
        turns.append((sp, t.get("text", "") or ""))
    cur = (row.get("user_utterance", "") or "") + ("\n" + (row.get("character_utterance", "") or "") if row.get("character_utterance") else "")
    turns.append(("current", cur))
    return turns

def pseudo_row_for_turn(row, speaker, text):
    return {
        "activity": row.get("activity", ""), "situation": "",
        "user_utterance": text if speaker == "user" else "",
        "character_utterance": text if speaker != "user" else "",
        "recent_turns": [], "persona": row.get("persona", {}), "relationship": row.get("relationship", {}),
        "runtime": NEUTRAL_RUNTIME,
    }

def precompute_raw(rows, dim):
    """For each row: list of turns with (sparse bucket dict, dense turn vector)."""
    cache = []
    for r in rows:
        tt = turn_texts(r)
        turns = []
        for ti, (spk, text) in enumerate(tt):
            is_cur = (ti == len(tt) - 1)
            if is_cur:
                dense = extract_dense(r)
            else:
                dense = extract_dense(pseudo_row_for_turn(r, spk, text))
            counts = ngram_counts([text])
            sp = {}
            for h, c in counts.items():
                idx = h % dim
                sp[idx] = sp.get(idx, 0.0) + math.log1p(c) * 0.35
            if not sp:
                sp = {0: 0.0}
            turns.append((sp, np.asarray(dense, dtype=np.float32)))
        cache.append(turns)
    return cache

def make_gru_model(torch, nn, n_sparse, emb, hidden, dense_dim):
    class GRUPolicy(nn.Module):
        def __init__(self):
            super().__init__()
            self.emb = nn.EmbeddingBag(n_sparse, emb, mode="sum", include_last_offset=True)
            self.gru = nn.GRU(emb + dense_dim, hidden, batch_first=True)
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
        def forward(self, indices, values, offsets, dense):
            B, T, D = dense.shape
            bags = self.emb(indices, offsets, per_sample_weights=values).view(B, T, -1)
            x = torch.cat([bags, dense], dim=-1)
            out, _ = self.gru(x)
            h = self.drop(self.act(out[:, -1, :]))
            res = {k: self.heads[k](h) for k in ("preset", "emotion", "target", "mode", "continuity")}
            res["intensity"] = self.heads["intensity"](h).squeeze(-1)
            res["abstain"] = self.heads["abstain"](h).squeeze(-1)
            return res
    return GRUPolicy()

def make_gru_batch(torch, cache, dense_std, idxs, cutoff, targets_by_global=None):
    seqs = [cache[gi][-cutoff:] for gi in idxs]
    B = len(seqs)
    maxT = max(len(s) for s in seqs)
    flat_idx, flat_val, offsets = [], [], [0]
    dense = torch.zeros((B, maxT, DENSE_DIM), dtype=torch.float32)
    for bi, seq in enumerate(seqs):
        pad = maxT - len(seq)
        for _ in range(pad):
            flat_idx.append(0); flat_val.append(0.0); offsets.append(len(flat_idx))
        for ti, (sp, dv) in enumerate(seq):
            for k, v in sp.items():
                flat_idx.append(int(k)); flat_val.append(float(v))
            if not sp:
                flat_idx.append(0); flat_val.append(0.0)
            offsets.append(len(flat_idx))
            dstd = (dv - dense_std[0]) / dense_std[1]
            dense[bi, ti + pad, :] = torch.from_numpy(dstd)
    indices = torch.tensor(flat_idx, dtype=torch.long)
    values = torch.tensor(flat_val, dtype=torch.float32)
    offs = torch.tensor(offsets, dtype=torch.long)
    y = None
    if targets_by_global is not None:
        y = {k: torch.tensor([targets_by_global[gi][k] for gi in idxs], dtype=torch.long if k in ("preset", "emotion", "target", "mode", "continuity") else torch.float32)
             for k in ("preset", "emotion", "target", "mode", "continuity", "intensity", "abstain")}
    return indices, values, offs, dense, y

def loss_fn(torch, F, out, y, w, lw):
    loss = 0.0
    for head in ("preset", "emotion", "target", "mode", "continuity"):
        loss = loss + lw[head] * (F.cross_entropy(out[head], y[head], reduction="none") * w).mean()
    loss = loss + lw["intensity"] * (F.mse_loss(out["intensity"], y["intensity"], reduction="none") * w).mean()
    loss = loss + lw["abstain"] * (F.binary_cross_entropy_with_logits(out["abstain"], y["abstain"], reduction="none") * w).mean()
    return loss

def export_gru(model, n_sparse, emb, hidden, dense_dim, mean, std, meta_extra, out_dir):
    out_dir.mkdir(parents=True, exist_ok=True)
    emb_w = model.emb.weight.detach().cpu().numpy().astype(np.float32)  # [N,E]
    row_max = np.abs(emb_w).max(axis=1)
    emb_scale = np.where(row_max > 1e-8, row_max / 127.0, 1.0).astype(np.float32)
    emb_q = np.clip(np.rint(emb_w / emb_scale[:, None]), -127, 127).astype(np.int8)
    arrays = {"emb_q": emb_q, "emb_scale": emb_scale}
    total_params = emb_q.size + emb_scale.size * 4
    for name, param in model.gru.named_parameters():
        w = param.detach().cpu().numpy().astype(np.float32)
        if "weight" in name:
            rmax = np.abs(w).max(axis=1)
            sc = np.where(rmax > 1e-8, rmax / 127.0, 1.0).astype(np.float32)
            q = np.clip(np.rint(w / sc[:, None]), -127, 127).astype(np.int8)
            arrays[name + "_q"] = q
            arrays[name + "_scale"] = sc
            total_params += q.size + sc.size * 4
        else:
            arrays[name] = w
            total_params += w.size * 4
    for name in HEAD_ORDER:
        lin = model.heads[name]
        w = lin.weight.detach().cpu().numpy().astype(np.float32)  # [C,H]
        b = lin.bias.detach().cpu().numpy().astype(np.float32)
        wmax = np.abs(w).max(axis=1)
        sc = np.where(wmax > 1e-8, wmax / 127.0, 1.0).astype(np.float32)
        q = np.clip(np.rint(w / sc[:, None]), -127, 127).astype(np.int8)
        arrays[f"head_{name}_q"] = q
        arrays[f"head_{name}_scale"] = sc
        arrays[f"head_{name}_bias"] = b
        total_params += q.size + sc.size * 4 + b.size * 4
    np.savez_compressed(out_dir / "model_int8.npz", **arrays)
    size = (out_dir / "model_int8.npz").stat().st_size
    meta = {
        "schema": "engawa-psd-emotion-gru-v1", "model_type": "embeddingbag-char-ngram + GRU + multihead",
        "quantization": "int8 per-row symmetric for embedding/GRU weights/heads; biases float32",
        "n_sparse": n_sparse, "emb_dim": emb, "hidden": hidden, "dense_dim": dense_dim,
        "classes": CLASS_LISTS, "heads": HEAD_ORDER,
        "artifact_bytes": size, "artifact_kb": round(size / 1024.0, 2),
        "estimated_serialized_param_bytes": int(total_params),
        "dense_mean": [round(float(x), 6) for x in mean], "dense_std": [round(float(x), 6) for x in std],
        "license": "Apache-2.0 (pure research artifact; no third-party weights)",
    }
    meta.update(meta_extra)
    (out_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return meta

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="/content/scenarios_all.jsonl")
    ap.add_argument("--teacher-labels", default="")
    ap.add_argument("--out-root", default="/content/models_out")
    ap.add_argument("--regimes", default="teacher_mix")
    ap.add_argument("--configs", default="100kb,1mb,5mb,10mb")
    ap.add_argument("--epochs", type=int, default=8)
    ap.add_argument("--batch-size", type=int, default=64)
    ap.add_argument("--lr", type=float, default=1.5e-3)
    ap.add_argument("--seed", type=int, default=20261222)
    ap.add_argument("--teacher-weight", type=float, default=3.0)
    ap.add_argument("--weak-weight", type=float, default=0.5)
    ap.add_argument("--cutoffs", default="4,4,4,4")  # max turns used per config, order of configs
    args = ap.parse_args()
    import torch
    import torch.nn as nn
    import torch.nn.functional as F
    rows = load_rows(args.data)
    teacher_map = {}
    if args.teacher_labels and Path(args.teacher_labels).exists():
        for line in Path(args.teacher_labels).read_text(encoding="utf-8").splitlines():
            if line.strip():
                t = json.loads(line); teacher_map[t["scenario_id"]] = t
    print("rows", len(rows), "teacher", len(teacher_map), "torch", torch.__version__, "cuda", torch.cuda.is_available(), torch.cuda.get_device_name(0) if torch.cuda.is_available() else "", flush=True)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    out_root = Path(args.out_root); out_root.mkdir(parents=True, exist_ok=True)
    dense_raw = np.array([extract_dense(r) for r in rows], dtype=np.float32)
    train_idx_all = [i for i, r in enumerate(rows) if r["split"] == "train"]
    mean = dense_raw[train_idx_all].mean(axis=0); std = dense_raw[train_idx_all].std(axis=0); std[std < 1e-5] = 1.0
    dense_std = (mean, std)
    eval_splits = {"dev", "test_id", "test_ood_extra", "test_ood"}
    lw = {"preset": 2.0, "emotion": 0.7, "target": 0.5, "mode": 0.6, "continuity": 0.7, "intensity": 1.0, "abstain": 0.4}
    configs = [x.strip() for x in args.configs.split(",") if x.strip()]
    cutoffs_arg = [int(x) for x in args.cutoffs.split(",")]
    cutoffs_map = {c: cutoffs_arg[i] if i < len(cutoffs_arg) else 4 for i, c in enumerate(configs)}
    for regime in [x.strip() for x in args.regimes.split(",") if x.strip()]:
        train_items = build_target_tables(rows, teacher_map, regime, args.teacher_weight, args.weak_weight)
        train_rows = [x[0] for x in train_items]
        train_targets = [encode_target(x[1]) for x in train_items]
        train_weights = np.array([x[2] for x in train_items], dtype=np.float32)
        target_by_global = [None] * len(rows)
        for k, r in enumerate(train_rows):
            gi = rows.index(r) if False else None
        # train_items preserve order of rows with split=train
        assert len(train_idx_all) == len(train_rows)
        for k, gi in enumerate(train_idx_all):
            target_by_global[gi] = train_targets[k]
        for cfg_tag in configs:
            cfg = GRU_CONFIGS[cfg_tag]
            torch.manual_seed(args.seed + sum(ord(c) for c in cfg_tag + regime))
            np.random.seed(args.seed)
            dim = cfg["n_sparse"]; emb = cfg["emb"]; hidden = cfg["hidden"]
            cutoff = cutoffs_map[cfg_tag]
            print(f"[GRU {cfg_tag} {regime}] train={len(train_items)} teacher={sum(1 for x in train_items if x[3]=='teacher')} N={dim} E={emb} H={hidden} cutoff={cutoff}", flush=True)
            t0 = time.time(); cache = precompute_raw(rows, dim); print(f"[GRU {cfg_tag}] cached in {time.time()-t0:.1f}s", flush=True)
            model = make_gru_model(torch, nn, dim, emb, hidden, DENSE_DIM).to(device)
            opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=1e-4)
            rng = np.random.default_rng(args.seed)
            history = []
            for epoch in range(1, args.epochs + 1):
                model.train()
                order = rng.permutation(len(train_rows))
                tot = 0.0; nb = 0
                for s in range(0, len(order), args.batch_size):
                    bpos = order[s:s + args.batch_size]
                    gi = [train_idx_all[k] for k in bpos]
                    indices, values, offs, dense, y = make_gru_batch(torch, cache, dense_std, gi, cutoff, target_by_global)
                    w = torch.from_numpy(train_weights[bpos]).to(device)
                    indices = indices.to(device); values = values.to(device); offs = offs.to(device); dense = dense.to(device)
                    y = {k: v.to(device) for k, v in y.items()}
                    opt.zero_grad()
                    out = model(indices, values, offs, dense)
                    loss = loss_fn(torch, F, out, y, w, lw)
                    loss.backward()
                    torch.nn.utils.clip_grad_norm_(model.parameters(), 2.0)
                    opt.step()
                    tot += float(loss.item()); nb += 1
                history.append({"epoch": epoch, "loss": round(tot / max(1, nb), 4)})
                print(f"[GRU {cfg_tag} {regime}] epoch {epoch}/{args.epochs} loss={tot/max(1,nb):.4f} elapsed={time.time()-t0:.0f}s", flush=True)
            out_dir = out_root / regime / f"gru_{cfg_tag}"
            meta = export_gru(model, dim, emb, hidden, DENSE_DIM, mean, std, {
                "capacity_tag": cfg_tag, "regime": regime, "train_rows": len(train_items),
                "teacher_labeled_rows": sum(1 for x in train_items if x[3] == "teacher"),
                "weak_labeled_rows": sum(1 for x in train_items if x[3] == "weak"),
                "epochs": args.epochs, "seed": args.seed, "history": history,
                "max_turns": cutoff,
            }, out_dir)
            print(f"[GRU {cfg_tag} {regime}] exported {out_dir} artifact_kb={meta['artifact_kb']}", flush=True)
            # Predictions with the trained model (pre-quantisation fp32 weights; artifact is int8).
            model.eval()
            preds = []
            lat = []
            with torch.no_grad():
                for i, r in enumerate(rows):
                    if r["split"] not in eval_splits:
                        continue
                    # single-row latency measurement
                    t1 = time.perf_counter()
                    indices, values, offs, dense, _ = make_gru_batch(torch, cache, dense_std, [i], cutoff, None)
                    out = model(indices.to(device), values.to(device), offs.to(device), dense.to(device))
                    if device.type == "cuda":
                        torch.cuda.synchronize()
                    lat.append((time.perf_counter() - t1) * 1000.0)
                    p = {}
                    for head in ("preset", "emotion", "target", "mode", "continuity"):
                        z = out[head][0].detach().cpu().numpy()
                        idx = int(z.argmax())
                        p[head] = CLASS_LISTS[head][idx]
                        if head == "preset":
                            ex = np.exp(z - z.max()); prob = ex / ex.sum(); p["preset_confidence"] = float(prob[idx])
                    p["emotion_intensity"] = float(torch.sigmoid(out["intensity"][0]).item())
                    abs_p = float(torch.sigmoid(out["abstain"][0]).item())
                    p["abstained"] = bool(abs_p >= 0.5)
                    p["confidence"] = round(min(1.0, p["preset_confidence"] * (1.0 - abs_p) + 0.05), 4)
                    p["gesture"] = MOTION_BY_PRESET.get(p["preset"], "idle")
                    p["latency_ms"] = round(lat[-1], 4)
                    preds.append({"scenario_id": r["id"], "split": r["split"], "category": r["category"], "method": f"D_gru_{cfg_tag}_{regime}", "pred": p})
            with (out_dir / "predictions.jsonl").open("w", encoding="utf-8") as f:
                for p in preds:
                    f.write(json.dumps(p, ensure_ascii=False) + "\n")
            meta["latency_note"] = "per-row single-sequence latency measured on training device (Torch fp32 weights, not Android device)"
            (out_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            del model; torch.cuda.empty_cache()
    print("ALL DONE", flush=True)

if __name__ == "__main__":
    main()

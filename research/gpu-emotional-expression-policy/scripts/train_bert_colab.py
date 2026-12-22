#!/usr/bin/env python3
"""Fine-tunes a tiny Japanese character BERT encoder (Method E) on Colab GPU.

Base: bluolightning/bert-tiny-japanese-char (Apache-2.0), 4 layers, 256 hidden,
character-level vocabulary. Runtime-visible dense features are concatenated to [CLS].
Saves fp16 and int8-quantised research artifacts and predictions on eval splits.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, "/content")
sys.path.insert(0, str(Path(__file__).resolve().parent))
from features import DENSE_DIM, extract_dense  # noqa: E402
from scenario_schema import CONTINUITIES, EMOTIONS, MODES, MOTION_BY_PRESET, PRESETS, TARGETS  # noqa: E402

BASE_MODEL = "bluolightning/bert-tiny-japanese-char"
CLASS_LISTS = {"preset": PRESETS, "emotion": EMOTIONS, "target": TARGETS, "mode": MODES, "continuity": CONTINUITIES}
HEAD_ORDER = ["preset", "emotion", "target", "mode", "continuity", "intensity", "abstain"]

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

def encode_target(t):
    return {"preset": CLASS_LISTS["preset"].index(t["preset"]), "emotion": CLASS_LISTS["emotion"].index(t["emotion"]),
            "target": CLASS_LISTS["target"].index(t["target"]), "mode": CLASS_LISTS["mode"].index(t["mode"]),
            "continuity": CLASS_LISTS["continuity"].index(t["continuity"]), "intensity": float(t["intensity"]), "abstain": float(t["abstain"])}

def build_train(rows, teacher_map, regime, tw, ww):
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
                out.append((r, teacher_targets(teacher_map[r["id"]], r), tw, "teacher"))
            else:
                out.append((r, weak_targets(r), ww, "weak"))
        else:
            raise ValueError(regime)
    return out

def char_space(text):
    return " ".join(text or "")

def text_of(row):
    # The base model is a character-level Japanese BERT; spacing every character keeps the
    # plain BertTokenizer (no MeCab/fugashi dependency) aligned with that vocabulary.
    parts = [row.get("user_utterance", "") or "", row.get("character_utterance", "") or "", row.get("situation", "") or ""]
    return " [SEP] ".join(char_space(p) for p in parts)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="/content/scenarios_all.jsonl")
    ap.add_argument("--teacher-labels", default="")
    ap.add_argument("--out-dir", default="/content/models_out/teacher_mix/bert_tiny_ja")
    ap.add_argument("--regime", default="teacher_mix")
    ap.add_argument("--epochs", type=int, default=4)
    ap.add_argument("--batch-size", type=int, default=32)
    ap.add_argument("--lr", type=float, default=6e-5)
    ap.add_argument("--seed", type=int, default=20261222)
    ap.add_argument("--teacher-weight", type=float, default=3.0)
    ap.add_argument("--weak-weight", type=float, default=0.5)
    ap.add_argument("--max-length", type=int, default=128)
    args = ap.parse_args()
    import torch
    import torch.nn as nn
    import torch.nn.functional as F
    from transformers import AutoModel, BertTokenizer
    from huggingface_hub import hf_hub_download
    torch.manual_seed(args.seed); np.random.seed(args.seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    rows = load_rows(args.data)
    teacher_map = {}
    if args.teacher_labels and Path(args.teacher_labels).exists():
        for line in Path(args.teacher_labels).read_text(encoding="utf-8").splitlines():
            if line.strip():
                t = json.loads(line); teacher_map[t["scenario_id"]] = t
    print("rows", len(rows), "teacher", len(teacher_map), "device", device, flush=True)
    dense_raw = np.array([extract_dense(r) for r in rows], dtype=np.float32)
    train_idx_all = [i for i, r in enumerate(rows) if r["split"] == "train"]
    mean = dense_raw[train_idx_all].mean(axis=0); std = dense_raw[train_idx_all].std(axis=0); std[std < 1e-5] = 1.0
    dense_std = ((dense_raw - mean) / std).astype(np.float32)
    train_items = build_train(rows, teacher_map, args.regime, args.teacher_weight, args.weak_weight)
    assert len(train_items) == len(train_idx_all)
    targets_by_global = [None] * len(rows)
    weights_by_global = np.ones(len(rows), dtype=np.float32)
    for k, gi in enumerate(train_idx_all):
        targets_by_global[gi] = encode_target(train_items[k][1])
        weights_by_global[gi] = train_items[k][2]

    vocab_file = hf_hub_download(BASE_MODEL, "vocab.txt")
    tokenizer = BertTokenizer(vocab_file=vocab_file, do_lower_case=False, tokenize_chinese_chars=False)
    base = AutoModel.from_pretrained(BASE_MODEL)
    hidden_size = base.config.hidden_size
    print("base hidden", hidden_size, "params", sum(p.numel() for p in base.parameters()), flush=True)

    class BertPolicy(nn.Module):
        def __init__(self):
            super().__init__()
            self.encoder = base
            self.drop = nn.Dropout(0.2)
            in_dim = hidden_size + DENSE_DIM
            self.proj = nn.Sequential(nn.Linear(in_dim, 192), nn.ReLU(), nn.Dropout(0.15))
            self.heads = nn.ModuleDict({
                "preset": nn.Linear(192, len(CLASS_LISTS["preset"])),
                "emotion": nn.Linear(192, len(CLASS_LISTS["emotion"])),
                "target": nn.Linear(192, len(CLASS_LISTS["target"])),
                "mode": nn.Linear(192, len(CLASS_LISTS["mode"])),
                "continuity": nn.Linear(192, len(CLASS_LISTS["continuity"])),
                "intensity": nn.Linear(192, 1),
                "abstain": nn.Linear(192, 1),
            })
        def forward(self, input_ids, attention_mask, dense):
            out = self.encoder(input_ids=input_ids, attention_mask=attention_mask)
            cls = out.last_hidden_state[:, 0, :]
            h = self.proj(self.drop(torch.cat([cls, dense], dim=1)))
            res = {k: self.heads[k](h) for k in ("preset", "emotion", "target", "mode", "continuity")}
            res["intensity"] = self.heads["intensity"](h).squeeze(-1)
            res["abstain"] = self.heads["abstain"](h).squeeze(-1)
            return res

    model = BertPolicy().to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=0.01)
    lw = {"preset": 2.0, "emotion": 0.7, "target": 0.5, "mode": 0.6, "continuity": 0.6, "intensity": 1.0, "abstain": 0.4}
    rng = np.random.default_rng(args.seed)
    history = []
    best_dev = -1.0; best_state = None
    dev_idx = [i for i, r in enumerate(rows) if r["split"] == "dev"]

    def collate(idxs):
        texts = [text_of(rows[i]) for i in idxs]
        enc = tokenizer(texts, padding=True, truncation=True, max_length=args.max_length, return_tensors="pt")
        dense = torch.from_numpy(dense_std[idxs])
        return enc, dense

    for epoch in range(1, args.epochs + 1):
        model.train(); order = rng.permutation(len(train_idx_all)); tot = 0.0; nb = 0
        t0 = time.time()
        for s in range(0, len(order), args.batch_size):
            gi = [train_idx_all[k] for k in order[s:s + args.batch_size]]
            enc, dense = collate(gi)
            enc = {k: v.to(device) for k, v in enc.items()}; dense = dense.to(device)
            w = torch.from_numpy(weights_by_global[gi]).to(device)
            y = {k: torch.tensor([targets_by_global[i][k] for i in gi], dtype=torch.long if k in ("preset", "emotion", "target", "mode", "continuity") else torch.float32, device=device)
                 for k in ("preset", "emotion", "target", "mode", "continuity", "intensity", "abstain")}
            opt.zero_grad()
            out = model(enc["input_ids"], enc["attention_mask"], dense)
            loss = 0.0
            for head in ("preset", "emotion", "target", "mode", "continuity"):
                loss = loss + lw[head] * (F.cross_entropy(out[head], y[head], reduction="none") * w).mean()
            loss = loss + lw["intensity"] * (F.mse_loss(out["intensity"], y["intensity"], reduction="none") * w).mean()
            loss = loss + lw["abstain"] * (F.binary_cross_entropy_with_logits(out["abstain"], y["abstain"], reduction="none") * w).mean()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 2.0)
            opt.step()
            tot += float(loss.item()); nb += 1
        # dev weak preset accuracy
        model.eval(); ok = 0
        with torch.no_grad():
            for s in range(0, len(dev_idx), 64):
                gi = dev_idx[s:s + 64]
                enc, dense = collate(gi)
                out = model(enc["input_ids"].to(device), enc["attention_mask"].to(device), dense.to(device))
                pred = out["preset"].argmax(dim=1).cpu().numpy()
                true = np.array([CLASS_LISTS["preset"].index(rows[i]["labels"]["ideal_presets"][0]) for i in gi])
                ok += int((pred == true).sum())
        dev_acc = ok / max(1, len(dev_idx))
        history.append({"epoch": epoch, "loss": round(tot / max(1, nb), 4), "dev_weak_preset_rate": round(100 * dev_acc, 2), "seconds": round(time.time() - t0, 1)})
        print(f"[BERT {args.regime}] epoch {epoch}/{args.epochs} loss={tot/max(1,nb):.4f} dev_weak_preset={100*dev_acc:.1f}% sec={time.time()-t0:.0f}", flush=True)
        if dev_acc > best_dev:
            best_dev = dev_acc
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
    if best_state is not None:
        model.load_state_dict(best_state)
    out_dir = Path(args.out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    # Save fp16 checkpoint
    fp16_state = {k: (v.half() if v.is_floating_point() else v) for k, v in model.state_dict().items()}
    fp16_path = out_dir / "model_fp16.pt"
    torch.save({"state_dict": fp16_state, "base_model": BASE_MODEL, "classes": CLASS_LISTS, "dense_dim": DENSE_DIM,
                "dense_mean": mean.tolist(), "dense_std": std.tolist(), "hidden_size": hidden_size, "max_length": args.max_length}, fp16_path)
    # Quantised artifact: int8 per-row embedding + dynamic int8 linear layers (state_dict serialised as npz)
    sd = model.state_dict()
    q_arrays = {}
    emb_w = sd["encoder.embeddings.word_embeddings.weight"].detach().cpu().numpy().astype(np.float32)
    rmax = np.abs(emb_w).max(axis=1); esc = np.where(rmax > 1e-8, rmax / 127.0, 1.0).astype(np.float32)
    q_arrays["embedding_q"] = np.clip(np.rint(emb_w / esc[:, None]), -127, 127).astype(np.int8)
    q_arrays["embedding_scale"] = esc
    for k, v in sd.items():
        if k == "encoder.embeddings.word_embeddings.weight":
            continue
        arr = v.detach().cpu().numpy()
        if arr.dtype.kind == "f" and arr.ndim == 2 and min(arr.shape) > 1:
            # per-output-row symmetric int8
            rm = np.abs(arr).max(axis=1)
            sc = np.where(rm > 1e-8, rm / 127.0, 1.0).astype(np.float32)
            q_arrays[k + "_q"] = np.clip(np.rint(arr / sc[:, None]), -127, 127).astype(np.int8)
            q_arrays[k + "_scale"] = sc
        elif arr.dtype.kind == "f":
            q_arrays[k] = arr.astype(np.float16)
        else:
            q_arrays[k] = arr
    qpath = out_dir / "model_int8.npz"
    np.savez_compressed(qpath, **q_arrays)
    meta = {
        "schema": "engawa-psd-emotion-bert-tiny-ja-v1", "base_model": BASE_MODEL,
        "base_license": "Apache-2.0", "base_model_url": "https://huggingface.co/bluolightning/bert-tiny-japanese-char",
        "architecture": "4-layer char BERT encoder (256 hidden) + dense runtime features -> 192 MLP -> multihead",
        "regime": args.regime, "train_rows": len(train_items),
        "teacher_labeled_rows": sum(1 for x in train_items if x[3] == "teacher"),
        "weak_labeled_rows": sum(1 for x in train_items if x[3] == "weak"),
        "epochs": args.epochs, "seed": args.seed, "lr": args.lr, "batch_size": args.batch_size, "max_length": args.max_length,
        "history": history, "classes": CLASS_LISTS, "heads": HEAD_ORDER,
        "fp16_bytes": fp16_path.stat().st_size, "fp16_mb": round(fp16_path.stat().st_size / 1048576.0, 2),
        "int8_npz_bytes": qpath.stat().st_size, "int8_mb": round(qpath.stat().st_size / 1048576.0, 2),
        "int8_sha256": hashlib.sha256(qpath.read_bytes()).hexdigest(),
        "quantization_note": "fp16 checkpoint is loadable with the training script; int8 npz stores per-row quantised embeddings/linear weights and fp16 small tensors for size-comparison and future TFLite/ONNX conversion",
        "license": "Apache-2.0 (base model Apache-2.0; fine-tuned research weights)",
    }
    (out_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[BERT] saved fp16={meta['fp16_mb']}MB int8={meta['int8_mb']}MB", flush=True)

    # Predictions on eval splits (fp16 model on GPU if available, else CPU)
    model.eval()
    eval_splits = {"dev", "test_id", "test_ood_extra", "test_ood"}
    preds = []
    lat_gpu = []
    with torch.no_grad():
        for i, r in enumerate(rows):
            if r["split"] not in eval_splits:
                continue
            t1 = time.perf_counter()
            enc, dense = collate([i])
            out = model(enc["input_ids"].to(device), enc["attention_mask"].to(device), dense.to(device))
            if device.type == "cuda":
                torch.cuda.synchronize()
            ms = (time.perf_counter() - t1) * 1000.0
            lat_gpu.append(ms)
            p = {}
            for head in ("preset", "emotion", "target", "mode", "continuity"):
                z = out[head][0].detach().cpu().numpy(); idx = int(z.argmax()); p[head] = CLASS_LISTS[head][idx]
                if head == "preset":
                    ex = np.exp(z - z.max()); prob = ex / ex.sum(); p["preset_confidence"] = float(prob[idx])
            p["emotion_intensity"] = float(torch.sigmoid(out["intensity"][0]).item())
            abs_p = float(torch.sigmoid(out["abstain"][0]).item())
            p["abstained"] = bool(abs_p >= 0.5)
            p["confidence"] = round(min(1.0, p["preset_confidence"] * (1.0 - abs_p) + 0.05), 4)
            p["gesture"] = MOTION_BY_PRESET.get(p["preset"], "idle")
            p["latency_ms"] = round(ms, 4)
            preds.append({"scenario_id": r["id"], "split": r["split"], "category": r["category"], "method": f"E_bert_tiny_ja_{args.regime}", "pred": p})
    with (out_dir / "predictions.jsonl").open("w", encoding="utf-8") as f:
        for p in preds:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")
    # Host CPU single-row latency on a 120-row sample (device-level measurement is explicitly NOT claimed)
    model_cpu = model.to("cpu").half() if False else model.to("cpu")
    model_cpu.eval()
    lat_cpu = []
    sample = [i for i, r in enumerate(rows) if r["split"] == "test_ood"][:120]
    with torch.no_grad():
        for i in sample:
            t1 = time.perf_counter()
            enc, dense = collate([i])
            out = model_cpu(enc["input_ids"], enc["attention_mask"], dense)
            lat_cpu.append((time.perf_counter() - t1) * 1000.0)
    meta["latency_eval_gpu_ms"] = {"p50": float(np.percentile(lat_gpu, 50)), "p95": float(np.percentile(lat_gpu, 95)), "p99": float(np.percentile(lat_gpu, 99))}
    meta["latency_host_cpu_fp32_ms"] = {"p50": float(np.percentile(lat_cpu, 50)), "p95": float(np.percentile(lat_cpu, 95)), "p99": float(np.percentile(lat_cpu, 99)), "n": len(lat_cpu)}
    (out_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("CPU latency", meta["latency_host_cpu_fp32_ms"], flush=True)
    print("ALL DONE", flush=True)

if __name__ == "__main__":
    main()

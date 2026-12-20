#!/usr/bin/env python3
"""Stage 14: DINOv2-small embeddings for all screenshots (web, synthetic SNS, yt thumbnails, real Commons SNS) + evaluation.

Evaluations (CPU):
  1. Cross-lingual same-concept screenshot retrieval among Wikipedia-family pages: for each page, nearest neighbor
     (cosine similarity of DINOv2 embedding) should be another-language edition of the same concept. Compares with
     dHash baseline and random expectation.
  2. Near-duplicate synthetic SNS pair detection (same body, different author; old lab 4 pairs): DINOv2 cosine vs dHash.
Outputs: results/dino_s14_embeddings.npz, results/dino_s14_eval.json, results/dino_s14_env.json
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import time
from pathlib import Path

import numpy as np
import torch
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
DATA = json.loads((ROOT / "data" / "s14_dataset_manifest.json").read_text(encoding="utf-8"))
MODEL_ID = "facebook/dinov2-small"


def dhash(img: Image.Image, size: int = 8) -> str:
    im = img.convert("L").resize((size + 1, size), Image.BICUBIC)
    a = np.asarray(im, dtype=np.int16)
    bits = (a[:, 1:] > a[:, :-1]).flatten()
    v = 0
    for b in bits:
        v = (v << 1) | int(b)
    return f"{v:0{size * size // 4}x}"


def main():
    t0 = time.time()
    device = "cuda" if torch.cuda.is_available() else "cpu"
    from transformers import AutoImageProcessor, AutoModel
    name = MODEL_ID
    proc = AutoImageProcessor.from_pretrained(name)
    model = AutoModel.from_pretrained(name).to(device).eval()
    items = []
    for p in DATA["web"]:
        if p.get("screenshot_ok") and p.get("screenshot_path") and os.path.exists(p["screenshot_path"]):
            items.append({"key": "web::" + p["id"], "path": p["screenshot_path"], "kind": "web", "split": p["split"], "lang": p.get("lang"), "host": p.get("host")})
    for s in DATA["sns_synthetic"]:
        if s.get("screenshot_ok") and s.get("screenshot_path") and os.path.exists(s["screenshot_path"]):
            items.append({"key": "syn::" + s["id"], "path": s["screenshot_path"], "kind": "synthetic", "split": s["split"], "lang": s.get("lang"), "scene": s.get("scene")})
    for v in DATA["youtube"]:
        if v.get("thumbnail_path") and os.path.exists(v["thumbnail_path"]):
            items.append({"key": "yt::" + v["id"], "path": v["thumbnail_path"], "kind": "yt", "split": v["split"], "lang": v.get("lang")})
    for s in DATA["sns_real"]:
        if s.get("screenshot_path") and os.path.exists(s["screenshot_path"]):
            items.append({"key": "sns::" + s["id"], "path": s["screenshot_path"], "kind": "sns_real", "cluster": s.get("cluster"), "license": s.get("license")})
    embs = []
    bs = 24
    for i in range(0, len(items), bs):
        ims = [Image.open(it["path"]).convert("RGB") for it in items[i:i + bs]]
        inp = proc(images=ims, return_tensors="pt"); inp = {k: v.to(device) for k, v in inp.items()}
        with torch.inference_mode():
            out = model(**inp)
        e = out.pooler_output if getattr(out, "pooler_output", None) is not None else out.last_hidden_state[:, 0]
        embs.append(e.float().cpu().numpy())
        if (i // bs + 1) % 4 == 0:
            print(f"[dino14] {min(len(items), i + bs)}/{len(items)} elapsed={time.time() - t0:.1f}s", flush=True)
    E = np.concatenate(embs, 0).astype(np.float32)
    En = E / (np.linalg.norm(E, axis=1, keepdims=True) + 1e-8)
    keys = [it["key"] for it in items]
    idx = {k: i for i, k in enumerate(keys)}
    np.savez_compressed(ROOT / "results" / "dino_s14_embeddings.npz", keys=np.array(keys), embeddings=E, normed=En,
                        kinds=np.array([it["kind"] for it in items]), splits=np.array([it.get("split", "") for it in items]),
                        langs=np.array([it.get("lang") or "" for it in items]))
    (ROOT / "results" / "dino_s14_env.json").write_text(json.dumps({"model": MODEL_ID, "device": device, "n_images": len(items), "dim": int(E.shape[1]),
                                                                    "torch": torch.__version__, "elapsed_s": round(time.time() - t0, 1)}, indent=2), encoding="utf-8")
    res = {"schema": "engawa-s14-dino-eval-v1", "model": MODEL_ID, "n_images": len(items),
           "by_kind": {k: sum(1 for it in items if it["kind"] == k) for k in sorted({it["kind"] for it in items})}}
    # 1. cross-lingual same-concept retrieval among wiki-family pages
    concepts = {
        "AI": ["wiki_en_ai", "wiki_zh_ai", "wiki_zh_tw_ai", "s14_wiki_ja_ai"],
        "Japan": ["wiki_ja_japan", "wiki_en_japan", "wiki_zh_ja_japan", "wiki_zh_ja_japan_tw"],
        "China": ["wiki_zh_china", "wiki_en_china"],
        "Taiwan": ["wiki_zh_tw_taiwan", "wiki_en_taiwan"],
        "Tea": ["s14_wiki_zh_tea", "s14_wiki_zh_tw_tea"],
        "Bicycle": ["s14_wiki_zh_bicycle", "s14_wiki_zh_tw_bicycle"],
    }
    wiki_keys = [it["key"] for it in items if it["kind"] == "web" and it.get("split") == "train_wiki"]
    concept_of = {}
    for c, vids in concepts.items():
        for v in vids:
            if "web::" + v in idx:
                concept_of["web::" + v] = c
    # exclude pairs where the same page ID repeats (e.g. wiki_zh_ai vs wiki_zh_tw_ai are distinct pages)
    dhash_cache = {}
    for it in items:
        if it["kind"] == "web" and it["key"] in idx:
            dhash_cache[it["key"]] = dhash(Image.open(it["path"]).convert("RGB"))
    def ham(a, b):
        return bin(int(a, 16) ^ int(b, 16)).count("1")
    ev = {"dino": {"n_queries": 0, "hits@1_same_concept_other_lang": 0, "mrr": 0.0},
          "dhash": {"n_queries": 0, "hits@1_same_concept_other_lang": 0, "mrr": 0.0}}
    for q in wiki_keys:
        if q not in concept_of:
            continue
        c = concept_of[q]; qlang = items[idx[q]].get("lang")
        cands = [k for k in wiki_keys if k != q and k in concept_of]
        if not cands:
            continue
        # same-concept other-language targets (or any same-concept page if only one language pair where langs equal)
        targets = [k for k in cands if concept_of[k] == c]
        if not targets:
            continue
        sims = En[idx[q]] @ En[[idx[k] for k in cands]].T
        order = np.argsort(-sims)
        rank = next(i for i, o in enumerate(order) if cands[o] in targets) + 1
        ev["dino"]["n_queries"] += 1; ev["dino"]["hits@1_same_concept_other_lang"] += int(rank == 1); ev["dino"]["mrr"] += 1.0 / rank
        # dhash nearest (lower = closer)
        dh = [k for k in cands]
        hd = [ham(dhash_cache[q], dhash_cache[k]) for k in dh]
        o2 = np.argsort(hd)
        rank2 = next(i for i, o in enumerate(o2) if dh[o] in targets) + 1
        ev["dhash"]["n_queries"] += 1; ev["dhash"]["hits@1_same_concept_other_lang"] += int(rank2 == 1); ev["dhash"]["mrr"] += 1.0 / rank2
    for m in ev:
        n = max(1, ev[m]["n_queries"]); ev[m]["hits@1_rate"] = round(ev[m]["hits@1_same_concept_other_lang"] / n, 4); ev[m]["mrr"] = round(ev[m]["mrr"] / n, 4)
    res["cross_lingual_same_concept_retrieval"] = ev
    # 2. near-duplicate synthetic SNS pairs (old lab: simple_post vs near_duplicate same lang/body)
    old_syn = [s for s in DATA["sns_synthetic"] if s["split"] == "train_layout"]
    by_ls = {}
    for s in old_syn:
        by_ls.setdefault((s["lang"], s["scene"]), s["id"])
    pairs = []; neg = []
    for (lang, scene), sid in by_ls.items():
        if scene == "simple_post" and (lang, "near_duplicate") in by_ls:
            a = "syn::" + sid; b = "syn::" + by_ls[(lang, "near_duplicate")]
            if a in idx and b in idx:
                pairs.append((a, b, lang, float(En[idx[a]] @ En[idx[b]]), ham(dhash_cache.get(a, dhash(Image.open(items[idx[a]]["path"]).convert("RGB"))), dhash(Image.open(items[idx[b]]["path"]).convert("RGB")))))
    syn_keys = [it["key"] for it in items if it["kind"] == "synthetic" and it["split"] == "train_layout"]
    pos_pairs = {tuple(sorted((a, b))) for a, b, *_ in pairs}
    for i in range(len(syn_keys)):
        for j in range(i + 1, len(syn_keys)):
            a, b = syn_keys[i], syn_keys[j]
            if tuple(sorted((a, b))) in pos_pairs:
                continue
            neg.append(float(En[idx[a]] @ En[idx[b]]))
    res["synthetic_near_duplicate"] = {"n_positive_pairs": len(pairs),
                                       "positive_pairs": [{"a": a, "b": b, "lang": l, "dino_cos": round(c, 4), "dhash_hamming": h} for a, b, l, c, h in pairs],
                                       "mean_positive_cos": round(float(np.mean([p[3] for p in pairs])), 4) if pairs else None,
                                       "mean_negative_cos": round(float(np.mean(neg)), 4) if neg else None}
    # nearest-neighbour dedupe Recall@1 among old synthetic screens
    hit = 0; tot = 0
    for a, b, *_ in pairs:
        others = [k for k in syn_keys if k != a]
        best = max(others, key=lambda k: float(En[idx[a]] @ En[idx[k]]))
        hit += int(best == b); tot += 1
    res["synthetic_near_duplicate"]["nn_recall@1"] = round(hit / max(1, tot), 3)
    (ROOT / "results" / "dino_s14_eval.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"by_kind": res["by_kind"], "cross_lingual": ev, "dup": {k: v for k, v in res["synthetic_near_duplicate"].items() if k != "positive_pairs"}}, ensure_ascii=False))


if __name__ == "__main__":
    main()

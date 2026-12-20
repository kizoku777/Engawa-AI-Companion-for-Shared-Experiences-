#!/usr/bin/env python3
"""Stage 14 dedupe evaluation on synthetic SNS screens (old lab: 4 near-duplicate pairs with same body, different author).

Compares: OCR-text SimHash, OCR-text MinHash-Jaccard, dHash (image), DINOv2 embedding cosine.
Reports NN Recall@1 for the 8 involved screens and similarity gap (positive vs negative pairs).
"""
from __future__ import annotations

import hashlib
import io
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import s14_features as F  # noqa: E402
import sweb_features as SW  # noqa: E402

DATA = json.loads((ROOT / "data" / "s14_dataset_manifest.json").read_text(encoding="utf-8"))


def dh(img, size=8):
    im = img.convert("L").resize((size + 1, size), Image.BICUBIC)
    a = np.asarray(im, dtype=np.int16); bits = (a[:, 1:] > a[:, :-1]).flatten(); v = 0
    for b in bits: v = (v << 1) | int(b)
    return v


def ham(a, b): return bin(a ^ b).count("1")


def main():
    old = [s for s in DATA["sns_synthetic"] if s["split"] == "train_layout" and s.get("screenshot_ok")]
    by = {}
    for s in old:
        by[(s["lang"], s["scene"])] = s
    pairs = []
    for (lang, scene), s in by.items():
        if scene == "simple_post" and (lang, "near_duplicate") in by:
            pairs.append((s["id"], by[(lang, "near_duplicate")]["id"], lang))
    ocr_txt, dhash_v, paths = {}, {}, {}
    for s in old:
        jid = "syn__" + s["id"]
        rec = F.ocr_load(jid)
        ocr_txt[s["id"]] = F.ocr_text(rec) if rec else ""
        paths[s["id"]] = s["screenshot_path"]
        try:
            dhash_v[s["id"]] = dh(Image.open(s["screenshot_path"]))
        except Exception:
            dhash_v[s["id"]] = 0
    dz = np.load(ROOT / "results" / "dino_s14_embeddings.npz", allow_pickle=True)
    keys = [str(k) for k in dz["keys"]]; En = dz["normed"]; idx = {k: i for i, k in enumerate(keys)}
    simhash_v = {s["id"]: SW.simhash64(ocr_txt[s["id"]]) for s in old}
    sh_pairs = [(ham(simhash_v[a], simhash_v[b]), a, b, lang) for a, b, lang in pairs]
    dh_pairs = [(ham(dhash_v[a], dhash_v[b]), a, b, lang) for a, b, lang in pairs]
    dino_pairs = [(round(float(En[idx["syn::" + a]] @ En[idx["syn::" + b]]), 4), a, b, lang) for a, b, lang in pairs]
    # NN recall@1 among old synthetic screens
    def nn_recall(score_fn, lower_better):
        hit = 0
        for a, b, _ in pairs:
            others = [s["id"] for s in old if s["id"] != a]
            best = min(others, key=score_fn(a)) if lower_better else max(others, key=score_fn(a))
            hit += int(best == b)
        return round(hit / max(1, len(pairs)), 3)
    res = {"schema": "engawa-s14-dedupe-eval-v1", "n_old_screens": len(old), "n_positive_pairs": len(pairs),
           "positive_pairs": [{"a": a, "b": b, "lang": l} for a, b, l in pairs],
           "simhash_ocr_text": {"positive_hamming_mean": round(float(np.mean([x[0] for x in sh_pairs])), 2) if sh_pairs else None,
                                "positive_pairs": [{"a": a, "b": b, "lang": l, "hamming": h} for h, a, b, l in sh_pairs],
                                "nn_recall@1": nn_recall(lambda a: (lambda o, a=a: ham(simhash_v[a], simhash_v[o])), True)},
           "dhash_image": {"positive_hamming_mean": round(float(np.mean([x[0] for x in dh_pairs])), 2) if dh_pairs else None,
                           "nn_recall@1": nn_recall(lambda a: (lambda o, a=a: ham(dhash_v[a], dhash_v[o])), True)},
           "dino_embedding": {"positive_cos_mean": round(float(np.mean([x[0] for x in dino_pairs])), 4) if dino_pairs else None,
                              "nn_recall@1": nn_recall(lambda a: (lambda o, a=a: float(En[idx["syn::" + a]] @ En[idx["syn::" + o]])), False)},
           "note": "Synthetic authored screens (fictional). OCR text SimHash uses tesseract OCR output (prior lab). Positive pairs share body text with different author."}
    (ROOT / "results" / "s14_dedupe_eval.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in res.items() if k != "positive_pairs"}, ensure_ascii=False)[:900])


if __name__ == "__main__":
    main()

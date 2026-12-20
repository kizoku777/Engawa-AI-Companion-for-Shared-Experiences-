#!/usr/bin/env python3
"""Stage 14: build teacher input items (no labels passed) for web structure, SNS structure, YouTube thumbnail, and
subtitle->title attribution (text-only). Also writes attribution labels separately and a copy bundle list for Colab."""
from __future__ import annotations

import hashlib
import json
import os
import random
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = json.loads((ROOT / "data" / "s14_dataset_manifest.json").read_text(encoding="utf-8"))
OUT_DIR = Path(os.environ.get("S14_GPU_STAGE", r"C:\Users\junca\AppData\Local\Temp\opencode\s14_gpu_stage"))


def main():
    items = []
    # --- web ---
    for p in DATA["web"]:
        if not p.get("screenshot_ok"):
            continue
        items.append({"id": "web::" + p["id"], "task": "web_structure", "domain": "web", "image_path": p["screenshot_path"],
                      "lang_hint": p.get("lang"), "split": p["split"], "url": p.get("url"), "synthetic": False})
    # --- synthetic SNS ---
    for s in DATA["sns_synthetic"]:
        if not s.get("screenshot_ok"):
            continue
        items.append({"id": "syn::" + s["id"], "task": "sns_structure", "domain": "sns", "image_path": s["screenshot_path"],
                      "lang_hint": s.get("lang"), "split": s["split"], "scene": s.get("scene"), "synthetic": True})
    # --- yt thumbnails ---
    for v in DATA["youtube"]:
        p = v.get("thumbnail_path")
        if not p or not os.path.exists(p):
            continue
        items.append({"id": "yt::" + v["id"], "task": "yt_thumbnail", "domain": "yt", "image_path": p,
                      "lang_hint": v.get("lang"), "split": v["split"], "url": f"https://www.youtube.com/watch?v={v['id']}", "synthetic": False})
    # --- subtitle->title attribution (text-only) ---
    tr_vids = [v for v in DATA["youtube"] if v.get("has_transcript") and v.get("transcript_path") and os.path.exists(v["transcript_path"])]
    rng = random.Random(14)
    attr_labels = []
    by_split = defaultdict(list)
    for v in tr_vids:
        by_split[v["split"]].append(v)
    letters = "ABCDE"
    for v in tr_vids:
        t = json.loads(Path(v["transcript_path"]).read_text(encoding="utf-8"))
        segs = t.get("segments", [])
        txt = " ".join(s["text"] for s in segs).strip()
        excerpt = txt[:700]
        pool = [x for x in tr_vids if x["id"] != v["id"] and (x.get("title") or "").strip().lower() != (v.get("title") or "").strip().lower()]
        # prefer distractors from same split to avoid leakage cues; fall back to all
        same = [x for x in by_split[v["split"]] if x["id"] != v["id"]]
        cand_pool = same if len(same) >= 4 else pool
        r = random.Random(int(hashlib.md5(v["id"].encode()).hexdigest()[:8], 16))
        distract = r.sample(cand_pool, 4)
        cands = [v["title"]] + [d["title"] for d in distract]
        r.shuffle(cands)
        correct = letters[cands.index(v["title"])]
        items.append({"id": "attr::" + v["id"], "task": "yt_attribution", "domain": "yt", "text_only": True, "lang_hint": v.get("lang"),
                      "split": v["split"], "transcript_excerpt": excerpt, "candidates": [{"letter": letters[i], "title": c} for i, c in enumerate(cands)]})
        attr_labels.append({"id": "attr::" + v["id"], "video_id": v["id"], "split": v["split"], "lang": v.get("lang"),
                            "correct_letter": correct, "correct_title": v["title"], "n_transcript_chars": len(txt)})
    # write stage items for GPU (relative image names)
    if OUT_DIR.exists():
        pass
    (OUT_DIR / "images").mkdir(parents=True, exist_ok=True)
    stage_items = []
    import shutil
    for it in items:
        it2 = dict(it)
        if not it.get("text_only"):
            src = Path(it["image_path"])
            ext = src.suffix.lower() or ".png"
            remote_name = hashlib.md5(it["id"].encode()).hexdigest()[:10] + ext
            dst = OUT_DIR / "images" / remote_name
            if src.exists():
                shutil.copyfile(src, dst)
            it2["image_path"] = f"/content/s14/images/{remote_name}"
            it2["local_image_path"] = str(src)
        stage_items.append(it2)
    (OUT_DIR / "items.jsonl").write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in stage_items) + "\n", encoding="utf-8")
    (ROOT / "data" / "s14_teacher_items_manifest.json").write_text(json.dumps({"n_items": len(stage_items), "by_task": dict(Counter(x["task"] for x in stage_items)),
                                                                               "by_task_split": {f"{k[0]}__{k[1]}": v for k, v in sorted(Counter((x["task"], x.get("split")) for x in stage_items).items())},
                                                                               "note": "inputs only; labels live in data/s14_attribution_labels.json or authored manifests"}, ensure_ascii=False, indent=1), encoding="utf-8")
    (ROOT / "data" / "s14_attribution_labels.json").write_text(json.dumps({"schema": "engawa-s14-attribution-labels-v1", "n": len(attr_labels), "labels": attr_labels}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("items", len(stage_items), dict(Counter(x["task"] for x in stage_items)), "attr_labels", len(attr_labels))
    print("by split", Counter((x["task"], x.get("split")) for x in stage_items))


if __name__ == "__main__":
    main()

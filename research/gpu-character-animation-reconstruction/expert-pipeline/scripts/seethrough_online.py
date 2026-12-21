#!/usr/bin/env python3
"""Run the free official See-through online demo (HF Space 24yearsold/see-through-demo) on one character image.

- Uses gradio_client (no paid API). Anonymous ZeroGPU quota works; if HF_TOKEN is set it is used by gradio_client.
- Space code (app.py) writes the uploaded image to a temporary dir and deletes it in `finally`; only the PSD/gallery
  result is returned. Review asset terms before uploading any third-party artwork.
- Outputs PSD + gallery layer previews + metadata (SHA-256, demo revision, settings).
"""
from __future__ import annotations
import argparse
import hashlib
import json
import shutil
import time
from pathlib import Path


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True, help="Character image (PNG/WebP). Composite onto white/transparent first.")
    ap.add_argument("--out", required=True)
    ap.add_argument("--resolution", type=int, default=768, help="768 recommended for free ZeroGPU tier")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--tblr-split", action="store_true", help="split arms/eyes/ears L/R (layer names get -l/-r)")
    ap.add_argument("--space", default="24yearsold/see-through-demo")
    args = ap.parse_args()
    from gradio_client import Client, handle_file
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    inp = Path(args.input)
    t0 = time.time()
    demo_rev = None
    try:
        import requests
        r = requests.get(f"https://huggingface.co/api/spaces/{args.space}", timeout=20)
        if r.ok:
            demo_rev = r.json().get("sha")
    except Exception:
        pass
    client = Client(args.space)
    res = client.predict(image=handle_file(str(inp)), resolution=args.resolution, seed=args.seed,
                         tblr_split=args.tblr_split, api_name="/inference")
    psd_path, gallery = res[0], res[1]
    psd_dst = out / f"{inp.stem}_seethrough_raw.psd"
    shutil.copy2(psd_path, psd_dst)
    gdir = out / "gallery_from_demo"; gdir.mkdir(exist_ok=True)
    for item in gallery:
        src = Path(item["image"]); cap = item["caption"].replace(" ", "_")
        if src.exists():
            shutil.copy2(src, gdir / f"{cap}.webp")
    meta = {"space": args.space, "space_revision": demo_rev, "input": inp.name, "input_sha256": sha256(inp),
            "resolution": args.resolution, "seed": args.seed, "tblr_split": args.tblr_split,
            "psd": psd_dst.name, "psd_sha256": sha256(psd_dst), "psd_bytes": psd_dst.stat().st_size,
            "gallery_layers": [g["caption"] for g in gallery], "seconds": round(time.time() - t0, 1),
            "license": "See-through Apache-2.0; demo Space MIT; model card/usage check before upload"}
    (out / "seethrough_demo_result.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print("SEETHROUGH_DONE", psd_dst, meta["psd_bytes"], meta["seconds"], "s")


if __name__ == "__main__":
    main()

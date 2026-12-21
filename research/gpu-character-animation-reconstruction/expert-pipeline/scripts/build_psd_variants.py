#!/usr/bin/env python3
"""Build Anime2.5DRig / PNGAL-friendly PSD variants from the See-through fixed PSD
plus existing canonical expression art (blink/happy/laugh_big/surprise/pout) for
high-quality eye_close and mouth_open/close layers without changing the character design.

All expression source files are existing Engawa pack textures (read-only), aligned at 512;
scaled 1.5x to the 768 PSD canvas and restricted to changed face-feature pixels.
"""
from __future__ import annotations
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from psd_tools import PSDImage

BASE = Path(r"C:\Users\junca\AppData\Local\Temp\opencode\itako_expert")
FIXED = BASE / "seethrough_hf/itako_seethrough_fixed.psd"
ASSETS = Path(r"C:\Users\junca\.t3\worktrees\engawa-dev\engawa-gpu-character-animation-reconstruction\engawa\app\src\main\assets\characters\itako\textures")
OUT = BASE / "psd_variants"
OUT.mkdir(parents=True, exist_ok=True)
W = H = 768

def load_layers_psd(path: Path):
    psd = PSDImage.open(path)
    out = {}
    for l in psd.descendants():
        im = np.array(l.topil().convert("RGBA"))
        full = np.zeros((H, W, 4), np.uint8)
        x0, y0 = max(0, l.left), max(0, l.top)
        h, w = im.shape[:2]
        full[y0:y0 + h, x0:x0 + w] = im
        out[l.name] = full
    return out

def expr_rgba(name: str):
    im = Image.open(ASSETS / "expressions" / f"{name}.webp").convert("RGBA")
    im768 = im.resize((W, H), Image.LANCZOS)
    return np.array(im768)

IDLE768 = np.array(Image.open(ASSETS / "idle.webp").convert("RGBA").resize((W, H), Image.LANCZOS))
CANON_ALPHA = IDLE768[:, :, 3].astype(np.float32) / 255.0  # canonical silhouette mask (no design change)

def clip_to_canonical_silhouette(arr: np.ndarray) -> np.ndarray:
    out = arr.copy()
    out[:, :, 3] = np.clip(out[:, :, 3].astype(np.float32) * CANON_ALPHA, 0, 255).round().astype(np.uint8)
    return out

def feature_layer(expr_name: str, roi512, diff_thr=10, dilate=3, use_mask=True):
    """Copy changed pixels of expr_name vs idle inside roi512 (x0,y0,x1,y1 in 512 coords) to 768 canvas."""
    src = expr_rgba(expr_name)
    x0, y0, x1, y1 = [int(round(v * 1.5)) for v in roi512]
    roi = np.zeros((H, W), bool); roi[y0:y1, x0:x1] = True
    if use_mask:
        diff = (np.abs(src.astype(int) - IDLE768.astype(int)).max(axis=2) > diff_thr) & roi
        diff = cv2.dilate(diff.astype(np.uint8), np.ones((dilate * 2 + 1, dilate * 2 + 1), np.uint8)) > 0
        mask = diff & roi
    else:
        mask = roi
    out = np.zeros((H, W, 4), np.uint8)
    out[mask] = src[mask]
    out[mask, 3] = 255
    return out

def build_variant(name: str, eye_close_expr: str, mouth_open_expr: str | None, mouth_close_expr: str | None):
    base = {k: clip_to_canonical_silhouette(v) for k, v in load_layers_psd(FIXED).items()}
    # base has canonical layers incl 'mouth_open' (original idle smile). Rename that to mouth_close (original mouth art).
    layers = {}
    for k, v in base.items():
        if k == "mouth_open":
            layers["mouth_close"] = v
        else:
            layers[k] = v
    # eye_close from existing expression art (eye band below brows)
    if eye_close_expr:
        layers["eye_close"] = feature_layer(eye_close_expr, (226, 199, 376, 250), diff_thr=8, dilate=3)
    # mouth_open from existing open-mouth expression art (lower face/mouth/cheek region)
    if mouth_open_expr:
        layers["mouth_open"] = feature_layer(mouth_open_expr, (248, 244, 368, 292), diff_thr=8, dilate=3, use_mask=False)
    # optional mouth_close replacement (e.g. pout frown)
    if mouth_close_expr:
        layers["mouth_close"] = feature_layer(mouth_close_expr, (275, 242, 358, 288), diff_thr=8, dilate=3, use_mask=False)
    # PSD order bottom -> top
    order = ["back hair", "footwear", "topwear", "handwear", "face", "ears", "mouth_close"]
    if "mouth_open" in layers:
        order.append("mouth_open")
    if "eye_close" in layers:
        order.append("eye_close")
    order += ["eyewhite", "irides", "eyebrow", "eyelash", "front hair", "headwear"]
    psd = PSDImage.new("RGBA", (W, H), (0, 0, 0, 0))
    for n in order:
        arr = layers[n]
        im = Image.fromarray(arr, "RGBA")
        bb = im.getbbox()
        if bb is None:
            continue
        psd.create_pixel_layer(im.crop(bb), name=n, top=bb[1], left=bb[0])
    dst = OUT / f"{name}.psd"
    psd.save(dst)
    return {"name": name, "file": dst.name, "eye_close": eye_close_expr, "mouth_open": mouth_open_expr,
            "mouth_close": mouth_close_expr or "original_mouth", "layers": order}

def main():
    meta = []
    # also write a masked base PSD (canonical silhouette clipped) for reference/PNGAL
    base = {k: clip_to_canonical_silhouette(v) for k, v in load_layers_psd(FIXED).items()}
    psd_base = PSDImage.new("RGBA", (W, H), (0, 0, 0, 0))
    for n in ["back hair","footwear","topwear","handwear","face","mouth_open","ears","eyewhite","irides","eyebrow","eyelash","front hair","headwear"]:
        arr = base[n]; im = Image.fromarray(arr, "RGBA"); bb = im.getbbox()
        if bb: psd_base.create_pixel_layer(im.crop(bb), name=n, top=bb[1], left=bb[0])
    psd_base.save(OUT / "itako_seethrough_fixed_masked.psd")
    meta.append(build_variant("itako_blink", "blink", None, None))
    meta.append(build_variant("itako_joy", "happy", "happy", None))
    meta.append(build_variant("itako_laugh", "happy", "laugh_big", None))
    meta.append(build_variant("itako_surprise", "blink", "surprise", None))
    meta.append(build_variant("itako_tsukkomi", "blink", None, "pout"))
    (OUT / "variants_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    for m in meta:
        print(m["name"], (OUT / m["file"]).stat().st_size, m["eye_close"], m["mouth_open"], m["mouth_close"])

if __name__ == "__main__":
    main()

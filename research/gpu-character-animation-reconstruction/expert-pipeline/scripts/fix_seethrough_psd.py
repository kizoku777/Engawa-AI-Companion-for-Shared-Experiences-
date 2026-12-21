#!/usr/bin/env python3
"""Fix a raw See-through PSD for rigging while preserving the canonical character design exactly.

Fixes applied (documented, deterministic):
1. alpha noise cleanup: threshold alpha<16 -> 0, drop connected components <50px
2. drop empty/noise layers (e.g. nose dust)
3. restore missing accessories (e.g. red hair ornaments) from the canonical reference image pixels only
   (See-through demo sometimes omits small ornaments from `objects`); positions/design unchanged
4. clip every layer alpha by the canonical reference silhouette (removes diffusion-created extra hair
   silhouette / drift while keeping See-through inpainted layers inside the character)
5. write a layered PSD plus before/after metrics JSON
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageFilter
from psd_tools import PSDImage


def load_psd_layers(path: Path):
    psd = PSDImage.open(path)
    W, H = psd.size
    out = {}
    for l in psd.descendants():
        im = np.array(l.topil().convert("RGBA"))
        full = np.zeros((H, W, 4), np.uint8)
        x0, y0 = max(0, l.left), max(0, l.top)
        h, w = im.shape[:2]
        full[y0:y0 + h, x0:x0 + w] = im
        out[l.name] = full
    return psd.size, out


def clean_layer(arr: np.ndarray, thr=16, min_comp=50) -> np.ndarray:
    full = arr.copy()
    full[full[:, :, 3] < thr] = 0
    n, lab, stats, _ = cv2.connectedComponentsWithStats((full[:, :, 3] > 0).astype(np.uint8), 8)
    keep = np.zeros(full.shape[:2], bool)
    for i in range(1, n):
        if stats[i, cv2.CC_STAT_AREA] >= min_comp:
            keep |= (lab == i)
    full[~keep] = 0
    return full


def over(top: np.ndarray, bottom: np.ndarray) -> np.ndarray:
    t = top.astype(np.float32); b = bottom.astype(np.float32)
    ta = t[:, :, 3:4] / 255.0; ba = b[:, :, 3:4] / 255.0
    oa = ta + ba * (1 - ta)
    rgb = (t[:, :, :3] * ta + b[:, :, :3] * ba * (1 - ta)) / np.maximum(oa, 1e-6)
    out = np.zeros_like(top)
    out[:, :, :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    out[:, :, 3] = np.clip(oa[:, :, 0] * 255, 0, 255).astype(np.uint8)
    return out


def composite(psd_path_or_layers, order=None, bg=(255, 255, 255, 255)):
    if isinstance(psd_path_or_layers, dict):
        W, H = next(iter(psd_path_or_layers.values())).shape[1], next(iter(psd_path_or_layers.values())).shape[0]
        c = Image.new("RGBA", (W, H), bg)
        for name in (order or list(psd_path_or_layers.keys())):
            c = Image.alpha_composite(c, Image.fromarray(psd_path_or_layers[name], "RGBA"))
        return c
    psd = PSDImage.open(psd_path_or_layers)
    c = Image.new("RGBA", psd.size, bg)
    for l in psd.descendants():
        tmp = Image.new("RGBA", psd.size, (0, 0, 0, 0))
        tmp.alpha_composite(l.topil().convert("RGBA"), dest=(max(0, l.left), max(0, l.top)))
        c = Image.alpha_composite(c, tmp)
    return c


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw-psd", required=True)
    ap.add_argument("--ref", required=True, help="Canonical character texture (e.g. itako idle.webp); read-only")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--merged-names", default="", help="optional comma list oldLayer=canonicalName to rename before merge")
    ap.add_argument("--restore-ornaments", default="1")
    args = ap.parse_args()
    out = Path(args.out_dir); out.mkdir(parents=True, exist_ok=True)
    raw_path = Path(args.raw_psd)
    (W, H), raw_layers = load_psd_layers(raw_path)
    raw = {k: clean_layer(v) for k, v in raw_layers.items()}
    noise_stats = {k: {"raw_alpha_gt0": int((raw_layers[k][:, :, 3] > 0).sum()),
                       "clean_alpha_gt0": int((raw[k][:, :, 3] > 0).sum())} for k in raw_layers}
    # drop layers that disappear after cleaning (noise-only, e.g. nose dust)
    dropped = [k for k, v in raw.items() if (v[:, :, 3] > 0).sum() == 0]
    for k in dropped:
        raw.pop(k)
    # reference (canonical) 512 image scaled to PSD size
    ref = Image.open(args.ref).convert("RGBA").resize((W, H), Image.LANCZOS)
    ref_arr = np.array(ref)
    ref_alpha = ref_arr[:, :, 3].astype(np.float32) / 255.0
    # merge split L/R layers -> canonical role names if requested: old=canonical (value empty => canonical from strip -l/-r)
    for spec in [s.strip() for s in args.merged_names.split(",") if s.strip()]:
        if "=" in spec:
            old, canon = spec.split("=", 1)
            if old in raw:
                raw[canon] = raw[canon] if canon in raw else raw.pop(old)
        else:
            # auto: foo-l + foo-r -> foo
            if spec in raw:
                canon = spec
                raw[canon] = raw.pop(spec)
    # special auto-merge for common See-through tblr split names
    for base_name in ["handwear", "ears", "eyewhite", "irides", "eyebrow", "eyelash"]:
        lname, rname = base_name + "-l", base_name + "-r"
        if lname in raw or rname in raw:
            arr = None
            for n in (lname, rname):
                if n in raw:
                    arr = raw[n] if arr is None else over(arr, raw[n])
                    raw.pop(n)
            if arr is not None:
                raw[base_name] = arr
    if "mouth" in raw and "mouth_open" not in raw:
        raw["mouth_open"] = raw.pop("mouth")
    # restore red hair ornaments from canonical pixels (only if missing: check red pixels near ball positions)
    if args.restore_ornaments == "1":
        yy, xx = np.mgrid[0:H, 0:W]
        circ = np.zeros((H, W), bool)
        # canonical 512 coordinates of the two red balls (measured from idle.webp)
        for cx, cy, rad in [(250.5, 290.0, 20.0), (369.0, 290.0, 20.0)]:
            sx, sy = W / 512.0, H / 512.0
            circ |= (((xx - cx * sx) ** 2 + (yy - cy * sy) ** 2) <= (rad * sx) ** 2)
        # check whether composite already has red ball pixels
        pre = composite(raw, bg=(0, 0, 0, 0))
        pre_arr = np.array(pre)
        r_, g_, b_ = pre_arr[:, :, 0].astype(int), pre_arr[:, :, 1].astype(int), pre_arr[:, :, 2].astype(int)
        red = (pre_arr[:, :, 3] > 100) & (r_ > 140) & ((r_ - g_) > 50) & ((r_ - b_) > 25)
        missing = int((red & circ).sum()) < 100
        if missing:
            soft = np.array(Image.fromarray((circ.astype(np.uint8) * 255)).filter(ImageFilter.GaussianBlur(1.0))).astype(np.float32) / 255.0
            balls = np.zeros((H, W, 4), np.uint8)
            balls[:, :, :3] = ref_arr[:, :, :3]
            balls[:, :, 3] = (ref_arr[:, :, 3].astype(np.float32) * soft).astype(np.uint8)
            raw["headwear"] = over(balls, raw["headwear"]) if "headwear" in raw else balls
            restored = True
        else:
            restored = False
    else:
        restored = False
    # clip every layer by canonical silhouette
    for k in raw:
        raw[k][:, :, 3] = np.clip(raw[k][:, :, 3].astype(np.float32) * ref_alpha, 0, 255).round().astype(np.uint8)
    # canonical order bottom->top
    preferred = ["back hair", "footwear", "topwear", "handwear", "face", "mouth_open", "ears", "eyewhite",
                 "irides", "eyebrow", "eyelash", "front hair", "headwear"]
    order = [n for n in preferred if n in raw] + [n for n in raw if n not in preferred]
    out_psd = out / f"{raw_path.stem}_fixed_masked.psd"
    psd = PSDImage.new("RGBA", (W, H), (0, 0, 0, 0))
    for name in order:
        im = Image.fromarray(raw[name], "RGBA"); bb = im.getbbox()
        if bb:
            psd.create_pixel_layer(im.crop(bb), name=name, top=bb[1], left=bb[0])
    psd.save(out_psd)
    # metrics
    comp_after = composite(out_psd, bg=(255, 255, 255, 255))
    comp_after.save(out / "fixed_masked_composite_white.png")
    ref_white = Image.alpha_composite(Image.new("RGBA", (W, H), (255, 255, 255, 255)), ref).convert("RGB")
    a = np.array(comp_after.convert("RGB")).astype(np.float32); b = np.array(ref_white).astype(np.float32)
    mae = float(np.abs(a - b).mean()); psnr = float(10 * np.log10(255 ** 2 / max(1e-9, np.mean((a - b) ** 2))))
    comp_rgba = composite(out_psd, bg=(0, 0, 0, 0))
    bb_a = np.array(comp_rgba)[:, :, 3]
    ys, xs = np.where(bb_a > 16)
    ref_ys, ref_xs = np.where(ref_arr[:, :, 3] > 16)
    meta = {
        "raw_psd": raw_path.name, "out_psd": out_psd.name, "psd_size": [W, H], "layers_before": list(raw_layers.keys()),
        "layers_after": order, "dropped_noise_layers": dropped, "alpha_noise_cleanup": {"threshold": 16, "min_component_px": 50},
        "restored_ornaments": restored, "silhouette_clip": "alpha multiplied by canonical reference alpha",
        "composite_vs_reference": {"white_bg_mae": round(mae, 2), "white_bg_psnr": round(psnr, 2)},
        "alpha_bbox_after": [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())] if len(xs) else None,
        "alpha_bbox_reference": [int(ref_xs.min()), int(ref_ys.min()), int(ref_xs.max()), int(ref_ys.max())],
        "noise_stats": noise_stats,
    }
    (out / "psd_fix_metrics.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print("FIX_DONE", out_psd, "MAE", round(mae, 2), "PSNR", round(psnr, 2), "bbox", meta["alpha_bbox_after"], "ref", meta["alpha_bbox_reference"])


if __name__ == "__main__":
    main()

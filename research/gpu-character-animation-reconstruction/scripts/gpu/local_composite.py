#!/usr/bin/env python3
"""Local post-process Qwen raw outputs -> 512px RGBA candidates, masked composites, comparison board.

Usage:
  python local_composite.py --raw-dir <dir with raw 1024 pngs> --ref <idle.webp> --out <dir>
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

# editable pose/expression regions on 512 canvas (x0,y0,x1,y1) and feather radius
# expression-only edits are masked to face detail region to preserve everything else
EDIT_MASKS = {
    "02_natural_smile": {"type": "face_expression", "box": [236, 160, 392, 286], "feather": 10},
    "06_big_laugh": {"type": "face_expression", "box": [236, 160, 392, 286], "feather": 10},
    "01_idle_no_teacup": {"type": "full", "box": [150, 50, 450, 490], "feather": 0},
    "03_head_tilt": {"type": "full", "box": [150, 50, 450, 490], "feather": 0},
    "04_lean_forward": {"type": "full", "box": [150, 50, 450, 490], "feather": 0},
    "05_tsukkomi_pose": {"type": "full", "box": [150, 50, 450, 490], "feather": 0},
}


def flood_bg_mask(rgb: np.ndarray, tol: int = 18) -> np.ndarray:
    """Return foreground mask (H,W bool) for a character rendered on near-white bg.
    Background = near-white pixels connected to image border (4-neighbour BFS)."""
    h, w, _ = rgb.shape
    r = rgb[:, :, 0].astype(int); g = rgb[:, :, 1].astype(int); b = rgb[:, :, 2].astype(int)
    whiteish = (r > 255 - tol - 10) & (g > 255 - tol - 10) & (b > 255 - tol - 10) & ((np.maximum(np.maximum(r, g), b) - np.minimum(np.minimum(r, g), b)) < tol)
    bg = np.zeros((h, w), bool)
    stack = []
    for x in range(w):
        for y in (0, h - 1):
            if whiteish[y, x] and not bg[y, x]:
                bg[y, x] = True; stack.append((y, x))
    for y in range(h):
        for x in (0, w - 1):
            if whiteish[y, x] and not bg[y, x]:
                bg[y, x] = True; stack.append((y, x))
    while stack:
        y, x = stack.pop()
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            ny, nx = y + dy, x + dx
            if 0 <= ny < h and 0 <= nx < w and not bg[ny, nx] and whiteish[ny, nx]:
                bg[ny, nx] = True; stack.append((ny, nx))
    fg = ~bg
    # remove tiny specks via simple connected component area filter
    from collections import deque
    seen = np.zeros_like(fg)
    for y in range(h):
        for x in range(w):
            if fg[y, x] and not seen[y, x]:
                q = deque([(y, x)]); seen[y, x] = True; comp = []
                while q:
                    cy, cx = q.popleft(); comp.append((cy, cx))
                    for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        ny, nx = cy + dy, cx + dx
                        if 0 <= ny < h and 0 <= nx < w and fg[ny, nx] and not seen[ny, nx]:
                            seen[ny, nx] = True; q.append((ny, nx))
                if len(comp) < 40:
                    for cy, cx in comp:
                        fg[cy, cx] = False
    return fg


def make_rgba(rgb: Image.Image) -> Image.Image:
    arr = np.array(rgb.convert("RGB"))
    fg = flood_bg_mask(arr)
    a = (fg.astype(np.uint8) * 255)
    # gentle anti-alias: erode 1px edge -> alpha from luminance closeness at boundary
    alpha_img = Image.fromarray(a).filter(ImageFilter.GaussianBlur(0.6))
    rgba = rgb.convert("RGBA")
    rgba.putalpha(alpha_img)
    return rgba


def feather_mask(size, box, feather):
    m = Image.new("L", size, 0)
    d = ImageDraw.Draw(m)
    d.rectangle(box, fill=255)
    if feather > 0:
        m = m.filter(ImageFilter.GaussianBlur(feather))
    return m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw-dir", required=True)
    ap.add_argument("--ref", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--transparent", default="1")
    ap.add_argument("--board", default="1")
    args = ap.parse_args()
    raw_dir = Path(args.raw_dir); out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    ref = Image.open(args.ref).convert("RGBA")
    bg = Image.new("RGBA", ref.size, (255, 255, 255, 255))
    ref_rgb = Image.alpha_composite(bg, ref).convert("RGB")

    raws = sorted(raw_dir.glob("*_seed*.png"))
    meta = {}
    for rp in raws:
        item = rp.stem.split("_seed")[0]
        rimg = Image.open(rp).convert("RGB")
        r512 = rimg.resize(ref.size, Image.LANCZOS)
        # save raw 512 RGB on white
        r512.save(out / f"{item}_raw512_rgb.png")
        rgba = make_rgba(r512)
        rgba.save(out / f"{item}_rgba512.png")
        spec = EDIT_MASKS.get(item, {"type": "full", "box": [140, 40, 460, 500], "feather": 0})
        if spec["type"] == "face_expression":
            # masked composite: original outside face mask, edited inside
            gl = feather_mask(ref.size, spec["box"], spec["feather"])
            base = Image.alpha_composite(bg, ref).convert("RGB")
            comp = Image.composite(r512, base, gl)
            # foreground for composite: union of original alpha and edited fg
            fg_edit = np.array(rgba)[:, :, 3] > 8
            fg_orig = np.array(ref)[:, :, 3] > 8
            fg = fg_orig | fg_edit
            # within smoke mask use edited alpha (flood bg) else orig alpha
            ga = np.array(gl).astype(np.float32) / 255.0
            a_orig = np.array(ref)[:, :, 3].astype(np.float32)
            a_edit = np.array(rgba)[:, :, 3].astype(np.float32)
            a = a_orig * (1 - ga) + a_edit * ga
            comp_rgba = Image.fromarray(np.dstack([np.array(comp), a.clip(0, 255).astype(np.uint8)]), "RGBA")
            comp_rgba.save(out / f"{item}_masked_rgba512.png")
            comp_rgba.save(out / f"{item}_candidate.png")
            meta[item] = {"type": "masked_face_composite", "box": spec["box"]}
        else:
            rgba.save(out / f"{item}_candidate.png")
            meta[item] = {"type": "full_edit", "box": spec["box"]}
        # metrics vs ref RGB (white bg): mean abs diff over 512
        d = np.abs(np.array(r512).astype(np.int16) - np.array(ref_rgb).astype(np.int16)).mean()
        meta[item]["mean_abs_diff_rgb_vs_ref"] = round(float(d), 2)
        meta[item]["raw_size"] = list(rimg.size)

    (out / "composite_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    # board: ref + all candidates (white bg + dark bg checker row)
    cands = [("canonical_idle", ref)] + [(k, Image.open(out / f"{k}_candidate.png").convert("RGBA")) for k in sorted(meta)]
    if args.board == "1":
        cell = 384
        cols = 4
        rows = (len(cands) + cols - 1) // cols
        pad = 24
        title_h = 70
        W = pad + cols * (cell + pad)
        H = title_h + rows * (cell + 46 + pad)
        board = Image.new("RGB", (W, H), (22, 24, 36))
        dr = ImageDraw.Draw(board)
        try:
            font = ImageFont.truetype("C:/Windows/Fonts/meiryo.ttc", 26)
            fsmall = ImageFont.truetype("C:/Windows/Fonts/meiryo.ttc", 15)
        except Exception:
            font = ImageFont.load_default(); fsmall = font
        dr.text((pad, 18), "GPU Image Edit Candidates — Qwen-Image-Edit-2511 (Q4_K_M GGUF) on L4 / 512px output", font=font, fill=(240, 240, 250))
        for i, (name, im) in enumerate(cands):
            r, c = divmod(i, cols)
            x = pad + c * (cell + pad); y = title_h + r * (cell + 46 + pad)
            # checker background
            tile = 24
            for ty in range(0, cell, tile):
                for tx in range(0, cell, tile):
                    col = (42, 45, 62) if ((tx // tile + ty // tile) % 2 == 0) else (54, 58, 78)
                    dr.rectangle([x + tx, y + ty, x + tx + tile - 1, y + ty + tile - 1], fill=col)
            im2 = im.resize((cell, cell), Image.LANCZOS)
            board.paste(im2, (x, y), im2)
            dr.text((x + 4, y + cell + 8), name, font=fsmall, fill=(235, 235, 245))
        board.save(out / "IMAGE_CANDIDATES_BOARD.png")
        print("board saved", out / "IMAGE_CANDIDATES_BOARD.png")
    print("composited", len(raws), "raws ->", out)


if __name__ == "__main__":
    main()

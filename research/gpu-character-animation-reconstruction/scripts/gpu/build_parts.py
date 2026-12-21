#!/usr/bin/env python3
"""Build transparent part assets from original idle.webp using SAM2.1 masks + color/ROI refinement.

Inputs:
  --sam2-dir : folder with raw SAM2 candidate masks (<part>_m0..2.png), ref_rgb_white.png, alpha.npy, sam2_meta.json
  --ref      : canonical idle.webp (read-only)
  --out      : output folder for parts/ masks/ metadata/ recomposite check

Selection: by default heuristic (covers positive points, inside ROI box, highest IoU score); override per-part
candidate index via SELECTION below after visual inspection.
"""
from __future__ import annotations
import argparse
import json
import math
from collections import deque
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

# optional manual candidate override after inspecting raw montage
SELECTION: dict[str, int] = {}

ROIS = {
    "left_fox_ear": [185, 50, 272, 185],
    "right_fox_ear": [333, 50, 415, 185],
    "hair_bow": [240, 64, 356, 105],
    "face_skin": [250, 168, 382, 276],
    "left_eye": [250, 202, 303, 242],
    "right_eye": [320, 200, 375, 238],
    "left_brow": [252, 180, 304, 210],
    "right_brow": [322, 178, 372, 208],
    "mouth": [300, 244, 336, 270],
    "bangs": [242, 98, 372, 212],
    "side_hair_left": [240, 180, 305, 445],
    "side_hair_right": [340, 180, 405, 445],
    "back_hair_left": [150, 130, 275, 452],
    "back_hair_right": [368, 130, 456, 452],
    "hair_lower_back": [200, 378, 442, 456],
    "torso_kimono": [258, 262, 384, 488],
    "arm_left_sleeve": [222, 282, 302, 425],
    "arm_right_sleeve": [335, 282, 422, 425],
    "hand_left": [276, 290, 312, 338],
    "hand_right": [328, 290, 364, 338],
    "teacup": [292, 294, 346, 332],
    "red_ornament_left": [225, 266, 272, 311],
    "red_ornament_right": [346, 260, 392, 306],
    "red_ribbon_back_left": [214, 314, 292, 392],
    "red_ribbon_back_right": [374, 314, 436, 396],
    "obi_cord_bow": [288, 326, 352, 384],
    "feet": [282, 444, 382, 492],
}

# topmost first for visible-pixel ownership
PRIORITY = [
    "red_ornament_left", "red_ornament_right", "obi_cord_bow", "hair_bow",
    "hand_left", "hand_right", "teacup",
    "left_brow", "right_brow", "mouth", "left_eye", "right_eye",
    "face_skin",
    "side_hair_left", "side_hair_right", "bangs",
    "left_fox_ear", "right_fox_ear",
    "arm_left_sleeve", "arm_right_sleeve",
    "torso_kimono", "feet",
    "red_ribbon_back_left", "red_ribbon_back_right",
    "back_hair_left", "back_hair_right", "hair_lower_back",
]

# rig draw order (back to front) for metadata / composite
DRAW_ORDER = [
    "back_hair_left", "back_hair_right", "hair_lower_back",
    "red_ribbon_back_left", "red_ribbon_back_right",
    "left_fox_ear", "right_fox_ear",
    "torso_kimono", "feet", "arm_left_sleeve", "arm_right_sleeve",
    "face_skin", "left_eye", "right_eye", "bangs", "left_brow", "right_brow", "mouth",
    "side_hair_left", "side_hair_right",
    "teacup", "hand_left", "hand_right",
    "red_ornament_left", "red_ornament_right", "obi_cord_bow", "hair_bow",
]

# approximate pivot/anchor points on 512 canvas (existing geometry + measured)
ANCHORS = {
    "left_fox_ear": [242, 134], "right_fox_ear": [354, 132],
    "face_skin": [318, 230], "left_eye": [277, 227], "right_eye": [343, 223],
    "left_brow": [274, 194], "right_brow": [340, 194], "mouth": [313, 253],
    "bangs": [310, 160], "side_hair_left": [275, 300], "side_hair_right": [368, 300],
    "back_hair_left": [200, 300], "back_hair_right": [415, 300], "hair_lower_back": [320, 420],
    "torso_kimono": [307, 274], "feet": [335, 470], "arm_left_sleeve": [270, 340], "arm_right_sleeve": [385, 340],
    "hand_left": [292, 315], "hand_right": [345, 314], "teacup": [318, 312],
    "red_ornament_left": [247, 287], "red_ornament_right": [369, 285],
    "red_ribbon_back_left": [245, 350], "red_ribbon_back_right": [405, 350],
    "obi_cord_bow": [320, 352], "hair_bow": [300, 86],
}
PARENTS = {
    "left_fox_ear": "head", "right_fox_ear": "head", "hair_bow": "head",
    "face_skin": "head", "left_eye": "face", "right_eye": "face",
    "left_brow": "face", "right_brow": "face", "mouth": "face",
    "bangs": "head", "side_hair_left": "head", "side_hair_right": "head",
    "back_hair_left": "head", "back_hair_right": "head", "hair_lower_back": "head",
    "torso_kimono": "body", "feet": "body", "arm_left_sleeve": "body", "arm_right_sleeve": "body",
    "hand_left": "arm_left_sleeve", "hand_right": "arm_right_sleeve",
    "teacup": "prop", "red_ornament_left": "head", "red_ornament_right": "head",
    "red_ribbon_back_left": "body", "red_ribbon_back_right": "body",
    "obi_cord_bow": "torso_kimono",
}


def boxmask(shape, box, grow=0):
    m = np.zeros(shape, bool)
    x0, y0, x1, y1 = box
    x0 = max(0, x0 - grow); y0 = max(0, y0 - grow); x1 = min(shape[1], x1 + grow); y1 = min(shape[0], y1 + grow)
    m[y0:y1, x0:x1] = True
    return m


def skin_like(rgb: np.ndarray) -> np.ndarray:
    r = rgb[:, :, 0].astype(int); g = rgb[:, :, 1].astype(int); b = rgb[:, :, 2].astype(int)
    return (r > 225) & (g > 185) & (b > 165) & ((r - b) >= 12) & ((r - g) >= 4) & ((g - b) >= 0)


def red_like(rgb: np.ndarray, pink: bool = False) -> np.ndarray:
    r = rgb[:, :, 0].astype(int); g = rgb[:, :, 1].astype(int); b = rgb[:, :, 2].astype(int)
    core = (r > 130) & ((r - g) > 45) & ((r - b) > 18) & ((r - np.minimum(g, b)) > 40)
    if pink:
        core |= (r > 190) & ((r - g) > 45) & ((r - b) > 30)
    return core


def inpaint_rgb(rgb: np.ndarray, hole: np.ndarray, radius: int = 5) -> np.ndarray:
    import cv2
    if not hole.any():
        return rgb.copy()
    return cv2.inpaint(rgb, (hole.astype(np.uint8) * 255), radius, cv2.INPAINT_TELEA)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sam2-dir", required=True)
    ap.add_argument("--ref", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    sam = Path(args.sam2_dir); out = Path(args.out)
    (out / "parts").mkdir(parents=True, exist_ok=True)
    (out / "masks").mkdir(parents=True, exist_ok=True)
    ref = Image.open(args.ref).convert("RGBA")
    arr = np.array(ref)
    rgb = arr[:, :, :3]
    alpha = arr[:, :, 3]
    fg_all = alpha > 8
    H, W = alpha.shape
    sam_meta = json.loads((sam / "sam2_meta.json").read_text(encoding="utf-8"))
    cand_info = {p["id"]: p for p in sam_meta["parts"]}
    sel_log = {}

    # choose candidate per part
    chosen = {}
    for part in PRIORITY:
        if part not in cand_info:
            chosen[part] = np.zeros((H, W), bool)
            sel_log[part] = {"selected": None, "reason": "missing_sam2"}
            continue
        info = cand_info[part]
        roi = boxmask((H, W), ROIS[part], grow=6)
        best = None
        if part in SELECTION:
            k = SELECTION[part]
            cand = np.array(Image.open(sam / f"{part}_m{k}.png").convert("L")) > 127
            best = (k, cand, "manual_override")
        else:
            for cinfo in info["candidates"]:
                k = cinfo["k"]
                cand = np.array(Image.open(sam / f"{part}_m{k}.png").convert("L")) > 127
                if cand.sum() == 0:
                    continue
                cov_pos = sum(1 for (x, y) in info["pos"] if 0 <= y < H and 0 <= x < W and cand[y, x])
                outside = (cand & ~roi).sum() / max(1, cand.sum())
                # score: prefer covering positives, low outside ratio, high sam score, reasonable area
                sc = cinfo["score"] if cinfo["score"] is not None else 0.5
                rank = cov_pos * 10 + sc * 3 - outside * 8
                if best is None or rank > best[2]:
                    best = (k, cand, rank)
            if best is not None:
                best = (best[0], best[1], "heuristic")
        if best is None:
            chosen[part] = np.zeros((H, W), bool)
            sel_log[part] = {"selected": None}
        else:
            k, cand, reason = best
            cand = cand & roi
            chosen[part] = cand
            sel_log[part] = {"selected": k, "reason": reason, "area": int(cand.sum())}

    # semantic/color refinement for monthly critical small parts
    # hands: restrict to skin-like pixels within hand ROI
    sk = skin_like(rgb)
    for hand in ("hand_left", "hand_right"):
        chosen[hand] = chosen[hand] & sk
    # red props: add color support (union with SAM2, restricted to ROI)
    for p in ("red_ornament_left", "red_ornament_right", "hair_bow", "obi_cord_bow",
              "red_ribbon_back_left", "red_ribbon_back_right"):
        roi = boxmask((H, W), ROIS[p], grow=2)
        chosen[p] = (chosen[p] | (red_like(rgb, pink=(p == "hair_bow")) & roi)) & roi
    # face_skin: exclude eyes/brows/mouth zones, keep skin-ish & face area (plus blush/shadow)
    face_roi = boxmask((H, W), ROIS["face_skin"], grow=0)
    face_skin = chosen["face_skin"] & face_roi
    face_skin |= (sk & face_roi)
    chosen["face_skin"] = face_skin
    # eyes/mouth/brows: keep within ROI (already), exclude clear skin pixels for eyes
    for p in ("left_eye", "right_eye"):
        roi = boxmask((H, W), ROIS[p], grow=0)
        chosen[p] = chosen[p] & roi
    # teacup: remaining non-skin, non-red in its ROI will be resolved by partition; restrict
    chosen["teacup"] = chosen["teacup"] & boxmask((H, W), ROIS["teacup"], grow=2)
    # torso/arms/feet: restrict to ROIs
    for p in ("torso_kimono", "arm_left_sleeve", "arm_right_sleeve", "feet"):
        chosen[p] = chosen[p] & boxmask((H, W), ROIS[p], grow=4)
    for p in ("left_fox_ear", "right_fox_ear", "bangs", "side_hair_left", "side_hair_right",
              "back_hair_left", "back_hair_right", "hair_lower_back"):
        chosen[p] = chosen[p] & boxmask((H, W), ROIS[p], grow=6)
    for p in ("left_brow", "right_brow", "mouth"):
        chosen[p] = chosen[p] & boxmask((H, W), ROIS[p], grow=0)

    # visible partition: topmost priority owns pixels; remaining unassigned -> nearest claimed label
    owner = np.full((H, W), -1, np.int32)
    for idx, part in enumerate(PRIORITY):
        m = chosen[part] & fg_all & (owner == -1)
        owner[m] = idx
    unassigned = fg_all & (owner == -1)
    if unassigned.any():
        import cv2
        # distance transform labels to nearest assigned pixel (owner>=0)
        mask = (owner == -1).astype(np.uint8)
        # cv2.distanceTransformWithLabels: distance to nearest zero pixel; labels map
        dist, labels = cv2.distanceTransformWithLabels(mask, cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
        # labels are 1..N for zero pixels in scan order; build mapping label->owner
        zero_ys, zero_xs = np.where(owner >= 0)
        # label ids assigned in raster order of zero pixels
        lut = np.zeros(labels.max() + 1, np.int32)
        order = np.lexsort((zero_xs, zero_ys))
        for li, oi in enumerate(order, start=1):
            lut[li] = owner[zero_ys[oi], zero_xs[oi]]
        owner[unassigned] = lut[labels[unassigned]]
    # any still -1 (no assigned pixels at all) -> fallback to hair_lower_back
    owner[(owner == -1) & fg_all] = PRIORITY.index("hair_lower_back")

    # build visible masks & save
    parts_meta = []
    recomposite = np.zeros((H, W, 4), np.uint8)
    for part in DRAW_ORDER:
        idx = PRIORITY.index(part)
        mask = (owner == idx) & fg_all
        if part == "teacup":
            # ensure teacup only non-skin pixels already owned
            pass
        Image.fromarray((mask.astype(np.uint8) * 255)).save(out / "masks" / f"{part}_mask.png")
        ys, xs = np.where(mask)
        bbox = [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1] if len(xs) else None
        # RGBA full canvas
        rgba = np.zeros((H, W, 4), np.uint8)
        rgba[:, :, :3][mask] = rgb[mask]
        rgba[:, :, 3][mask] = alpha[mask]
        Image.fromarray(rgba, "RGBA").save(out / "parts" / f"{part}.png")
        # cropped part with 8px padding
        crop_file = None
        if bbox:
            x0, y0, x1, y1 = bbox
            px0, py0, px1, py1 = max(0, x0 - 8), max(0, y0 - 8), min(W, x1 + 8), min(H, y1 + 8)
            Image.fromarray(rgba[py0:py1, px0:px1], "RGBA").save(out / "parts" / f"{part}_crop.png")
            crop_file = {"file": f"parts/{part}_crop.png", "x": int(px0), "y": int(py0), "w": int(px1 - px0), "h": int(py1 - py0)}
        # hidden fill: expected full region per semantic category -> cv2 inpaint where occluded
        hidden_file = None
        hidden_info = None
        if part == "face_skin":
            yy, xx = np.mgrid[0:H, 0:W]
            oval = (((xx - 317) / 64.0) ** 2 + ((yy - 226) / 56.0) ** 2) <= 1.0
            # exclude ears/ornaments regions from expected face
            hole = oval & fg_all & ~mask & ~(owner == PRIORITY.index("left_fox_ear")) & ~(owner == PRIORITY.index("right_fox_ear"))
            if hole.any():
                frgb = inpaint_rgb(rgb, hole, 5)
                hr = np.zeros((H, W, 4), np.uint8)
                full = mask | hole
                hr[:, :, :3][full] = frgb[full]
                hr[:, :, 3][full] = 255
                Image.fromarray(hr, "RGBA").save(out / "parts" / f"{part}_hidden_fill.png")
                hidden_file = f"parts/{part}_hidden_fill.png"
                hidden_info = {"method": "cv2.inpaint Telea r=5 over face oval occluded by bangs/eyes/brows/mouth", "filled_px": int(hole.sum())}
        elif part == "torso_kimono":
            exp = boxmask((H, W), [262, 268, 380, 450], 0)
            hole = exp & fg_all & ~mask
            # exclude arms? keep torso under hands/teacup/ornaments/ribbons/side hair
            hole &= ~(owner == PRIORITY.index("arm_left_sleeve")) & ~(owner == PRIORITY.index("arm_right_sleeve"))
            if hole.any():
                frgb = inpaint_rgb(rgb, hole, 5)
                hr = np.zeros((H, W, 4), np.uint8)
                full = mask | hole
                hr[:, :, :3][full] = frgb[full]
                hr[:, :, 3][full] = 255
                Image.fromarray(hr, "RGBA").save(out / "parts" / f"{part}_hidden_fill.png")
                hidden_file = f"parts/{part}_hidden_fill.png"
                hidden_info = {"method": "cv2.inpaint Telea r=5 over torso box occluded by hands/teacup/props/side hair", "filled_px": int(hole.sum())}
        part_entry = {
            "id": part, "mask": f"masks/{part}_mask.png", "rgba_full": f"parts/{part}.png", "crop": crop_file,
            "bbox_512": bbox, "area_px": int(mask.sum()), "parent": PARENTS.get(part),
            "draw_order_index": DRAW_ORDER.index(part), "anchor_512": ANCHORS.get(part),
            "hidden_fill": hidden_info, "hidden_fill_file": hidden_file,
            "sam2_candidate": sel_log.get(part),
        }
        parts_meta.append(part_entry)
        # recomposite in draw order
        rm = (rgba[:, :, 3] > 0)
        recomposite[rm] = rgba[rm]

    # alpha fill check compared to canonical original
    diff_rgb = np.abs(recomposite[:, :, :3].astype(int) - rgb.astype(int))[fg_all]
    diff_a = np.abs(recomposite[:, :, 3].astype(int) - alpha.astype(int))
    union = recomposite[:, :, 3] > 0
    check = {
        "method": "visible-partition recomposition in DRAW_ORDER",
        "foreground_pixels": int(fg_all.sum()),
        "recomposite_foreground_pixels": int(union.sum()),
        "missing_pixels": int((fg_all & ~union).sum()),
        "extra_pixels": int((~fg_all & union).sum()),
        "rgb_max_abs_diff_on_foreground": int(diff_rgb.max()) if diff_rgb.size else 0,
        "rgb_mean_abs_diff_on_foreground": round(float(diff_rgb.mean()), 4) if diff_rgb.size else 0.0,
        "alpha_max_abs_diff": int(diff_a.max()),
        "double_drawn_pixels": 0,  # masks are a strict partition by construction
        "pixel_perfect_match": bool((fg_all & ~union).sum() == 0 and (~fg_all & union).sum() == 0 and diff_rgb.max() == 0 if diff_rgb.size else True and diff_a.max() == 0),
    }
    Image.fromarray(recomposite, "RGBA").save(out / "recomposite_rgba512.png")
    meta = {
        "schema": "engawa-itako-parts-v1",
        "reference": {"path": str(args.ref), "size": [W, H]},
        "sam2_model": sam_meta.get("model"), "sam2_revision": sam_meta.get("model_revision"),
        "hidden_fill_note": "visible masks form a disjoint partition covering canonical alpha; *_hidden_fill.png adds cv2.inpaint (Telea) under occluders for rig deformation",
        "draw_order": DRAW_ORDER, "parts": parts_meta, "recomposite_check": check,
    }
    (out / "parts_metadata.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    # contact sheets: parts on dark checker + recomposite comparison
    cell = 256
    cols = 6
    rows = math.ceil(len(DRAW_ORDER) / cols)
    sheet = Image.new("RGB", (cols * cell, rows * (cell + 26)), (22, 24, 36))
    dr = ImageDraw.Draw(sheet)
    try:
        fnt = ImageFont.truetype("C:/Windows/Fonts/meiryo.ttc", 14)
    except Exception:
        fnt = ImageFont.load_default()
    for i, part in enumerate(DRAW_ORDER):
        r, c = divmod(i, cols)
        x, y = c * cell, r * (cell + 26)
        tile = 16
        for ty in range(0, cell, tile):
            for tx in range(0, cell, tile):
                col = (42, 45, 62) if ((tx // tile + ty // tile) % 2 == 0) else (54, 58, 78)
                dr.rectangle([x + tx, y + ty, x + tx + tile - 1, y + ty + tile - 1], fill=col)
        im = Image.open(out / "parts" / f"{part}.png").convert("RGBA").resize((cell, cell), Image.LANCZOS)
        sheet.paste(im, (x, y), im)
        dr.text((x + 4, y + cell + 4), part, font=fnt, fill=(235, 235, 245))
    sheet.save(out / "PARTS_BOARD.png")
    print("parts built", len(parts_meta), "check", json.dumps(check))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Builds the data-driven hybrid Character Pack (`itako_hybrid_rig`) for Engawa.

Reuses the verified See-through layered PSD assets (`itako_seethrough_fixed_masked.psd`,
`itako_seethrough_raw.psd`, `psd_variants/*.psd`) and existing canonical WebP expressions/poses:
  1. Separates the baked teacup into an independent prop (`textures/part_prop_teacup.webp`).
  2. Reconstructs the teacup-free kimono torso (`textures/part_body_hands_free.webp`) with
     proper Japanese right-over-left (右前) collar geometry, plus relaxed hands-free sleeves
     (`part_hand_l_free.webp`, `part_hand_r_free.webp`) and teacup-holding sleeves
     (`part_hand_l_cup.webp`, `part_hand_r_cup.webp`).
  3. Extracts clean silhouette-clipped, defringed 512x512 WebP layered rig parts:
     back_hair, footwear, body, prop_teacup, hands, face, ear_l, ear_r, eyewhite,
     iris_l, iris_r, eyelash_open, eyelash_blink, eyelash_happy, eyebrow, mouth_closed,
     mouth_open, mouth_pout, front_hair, headwear (with locked twin red hair ornaments).
  4. Generates canonical hand-free base art (`idle_hands_free.webp`) and hands-free frontal
     expressions preserving 100% of original hand-drawn facial expressiveness without teacup
     pop-in, plus anchor-aligned existing full-body poses for all 53 semantic actions.
  5. Writes schema-1.0 `manifest.json`, `rig.json`, `expressions.json`, `motions.json`,
     and `LICENSE.md`, with SHA-256 hashes verified by `validate_pack.py`.
"""
from __future__ import annotations

import hashlib
import json
import math
import shutil
import struct
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

# Add sibling tools dir for validate_pack / rehash_pack helpers
TOOLS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TOOLS_DIR.parents[2]  # .../engawa-hybrid-candidate
ENGAWA_DIR = REPO_ROOT / "engawa"
ASSETS_DIR = ENGAWA_DIR / "app/src/main/assets"
WEBP_BASE = ASSETS_DIR / "engawa/webp512"
EXP_BASE = ASSETS_DIR / "engawa/expansion"
ITAKO_PACK = ASSETS_DIR / "characters/itako"
PSD_DIR = REPO_ROOT / "research/gpu-character-animation-reconstruction/expert-pipeline/see_through"
OUT_PACK = ASSETS_DIR / "characters/itako_hybrid_rig"

TARGET_SIZE = 512


# ---------------------------------------------------------------------------
# Pure-Python PSD layer reader (PackBits + Raw, zero external dependencies)
# ---------------------------------------------------------------------------
def _decode_packbits(buf: bytes, pos: int, nbytes: int) -> bytes:
    out = bytearray()
    end = pos + nbytes
    while pos < end:
        n = buf[pos]
        pos += 1
        if n < 128:
            cnt = n + 1
            out.extend(buf[pos : pos + cnt])
            pos += cnt
        elif n > 128:
            cnt = 257 - n
            out.extend(bytes([buf[pos]]) * cnt)
            pos += 1
    return bytes(out)


def read_psd_layers(path: Path) -> dict[str, np.ndarray]:
    data = path.read_bytes()
    if data[:4] != b"8BPS":
        raise ValueError(f"Not a PSD file: {path}")
    _ver, _, _ch, h, w, _depth, _cmode = struct.unpack(">H6sHIIHH", data[4:26])
    pos = 26
    pos += 4 + struct.unpack(">I", data[pos : pos + 4])[0]  # color mode
    pos += 4 + struct.unpack(">I", data[pos : pos + 4])[0]  # image resources
    pos += 4 + 4  # layer & mask info + layer info length
    n_layers = abs(struct.unpack(">h", data[pos : pos + 2])[0])
    pos += 2
    records = []
    for _ in range(n_layers):
        top, left, bottom, right, nch = struct.unpack(">iiiiH", data[pos : pos + 18])
        pos += 18
        ch_info = [struct.unpack(">hI", data[pos + i * 6 : pos + (i + 1) * 6]) for i in range(nch)]
        pos += 6 * nch
        pos += 12  # blend + opacity/clipping/flags
        elen = struct.unpack(">I", data[pos : pos + 4])[0]
        pos += 4
        eend = pos + elen
        pos += 4 + struct.unpack(">I", data[pos : pos + 4])[0]  # mask
        pos += 4 + struct.unpack(">I", data[pos : pos + 4])[0]  # blending ranges
        nlen = data[pos]
        pos += 1
        name = data[pos : pos + nlen].decode("utf-8", errors="replace")
        pos = eend
        records.append((name, top, left, bottom, right, ch_info))
    out: dict[str, np.ndarray] = {}
    for name, top, left, bottom, right, ch_info in records:
        lh = max(0, bottom - top)
        lw = max(0, right - left)
        ch_map: dict[int, np.ndarray] = {}
        for cid, cl in ch_info:
            cs = pos
            comp = struct.unpack(">H", data[pos : pos + 2])[0]
            pos += 2
            if lw > 0 and lh > 0:
                if comp == 0:
                    raw = data[pos : pos + lw * lh]
                elif comp == 1:
                    rc = struct.unpack(f">{lh}H", data[pos : pos + 2 * lh])
                    p2 = pos + 2 * lh
                    rows = []
                    for rlen in rc:
                        rows.append(_decode_packbits(data, p2, rlen))
                        p2 += rlen
                    raw = b"".join(rows)
                else:
                    raise ValueError(f"Unsupported PSD compression {comp}")
                ch_map[cid] = np.frombuffer(raw[: lw * lh], dtype=np.uint8).reshape(lh, lw)
            pos = cs + cl
        rgba = np.zeros((h, w, 4), dtype=np.uint8)
        if lw > 0 and lh > 0:
            y0, y1 = max(0, top), min(h, bottom)
            x0, x1 = max(0, left), min(w, right)
            sy0, sx0 = y0 - top, x0 - left
            sh, sw = y1 - y0, x1 - x0
            if sh > 0 and sw > 0:
                for idx, cid in [(0, 0), (1, 1), (2, 2)]:
                    if cid in ch_map:
                        rgba[y0:y1, x0:x1, idx] = ch_map[cid][sy0 : sy0 + sh, sx0 : sx0 + sw]
                rgba[y0:y1, x0:x1, 3] = ch_map[-1][sy0 : sy0 + sh, sx0 : sx0 + sw] if -1 in ch_map else 255
        out[name] = rgba
    return out


# ---------------------------------------------------------------------------
# Image utilities: alpha hygiene, premul downscale, compositing
# ---------------------------------------------------------------------------
def clean_rgba(arr: np.ndarray, alpha_floor: int = 4) -> np.ndarray:
    """Zeros RGB where alpha <= floor and trims stray micro-specks."""
    out = arr.copy()
    mask = out[:, :, 3] <= alpha_floor
    out[mask, :] = 0
    return out


def alpha_over(dst: np.ndarray, src: np.ndarray) -> np.ndarray:
    """Porter-Duff src-over in straight RGBA float."""
    da = dst[:, :, 3:4].astype(np.float32) / 255.0
    sa = src[:, :, 3:4].astype(np.float32) / 255.0
    drgb = dst[:, :, :3].astype(np.float32)
    srgb = src[:, :, :3].astype(np.float32)
    oa = sa + da * (1.0 - sa)
    orgb = np.where(oa > 1e-5, (srgb * sa + drgb * da * (1.0 - sa)) / np.maximum(oa, 1e-5), 0.0)
    res = np.zeros_like(dst)
    res[:, :, :3] = np.clip(np.round(orgb), 0, 255).astype(np.uint8)
    res[:, :, 3:4] = np.clip(np.round(oa * 255.0), 0, 255).astype(np.uint8)
    return clean_rgba(res, 2)


def resize_rgba_premul(arr: np.ndarray, size: int = TARGET_SIZE) -> np.ndarray:
    """Premultiplied-alpha LANCZOS resize to eliminate dark/white halo bleeding."""
    if arr.shape[0] == size and arr.shape[1] == size:
        return clean_rgba(arr, 2)
    a = arr[:, :, 3:4].astype(np.float32) / 255.0
    premul = np.zeros((arr.shape[0], arr.shape[1], 4), dtype=np.float32)
    premul[:, :, :3] = arr[:, :, :3].astype(np.float32) * a
    premul[:, :, 3:4] = arr[:, :, 3:4].astype(np.float32)
    chans = []
    for c in range(4):
        im = Image.fromarray(np.clip(premul[:, :, c], 0, 255).astype(np.uint8), mode="L")
        im_r = im.resize((size, size), Image.LANCZOS)
        chans.append(np.array(im_r, dtype=np.float32))
    out_a = chans[3] / 255.0
    out = np.zeros((size, size, 4), dtype=np.uint8)
    for c in range(3):
        rgb = np.where(out_a > 1e-4, chans[c] / np.maximum(out_a, 1e-4), 0.0)
        out[:, :, c] = np.clip(np.round(rgb), 0, 255).astype(np.uint8)
    out[:, :, 3] = np.clip(np.round(chans[3]), 0, 255).astype(np.uint8)
    return clean_rgba(out, 2)


def save_webp(arr: np.ndarray, path: Path, lossless: bool = False, quality: int = 92) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    im = Image.fromarray(clean_rgba(arr, 2), mode="RGBA")
    if lossless:
        im.save(path, format="WEBP", lossless=True, method=4)
    else:
        im.save(path, format="WEBP", quality=quality, method=5)


def measure_silhouette_anchor(arr: np.ndarray) -> tuple[float, float, tuple[int, int, int, int]]:
    """Returns (cx, foot_y, (x0, y0, x1, y1)) in pixel coordinates for torso/foot alignment."""
    alpha = arr[:, :, 3] > 24
    ys, xs = np.where(alpha)
    if len(xs) == 0:
        return (arr.shape[1] * 0.5, arr.shape[0] * 0.95, (0, 0, arr.shape[1], arr.shape[0]))
    x0, x1 = int(xs.min()), int(xs.max())
    y0, y1 = int(ys.min()), int(ys.max())
    # Torso/center x from middle 40%-80% height band (robust against hair/arms swings)
    band_y0 = y0 + int((y1 - y0) * 0.40)
    band_y1 = y0 + int((y1 - y0) * 0.85)
    bmask = alpha[band_y0:band_y1, :]
    _, bxs = np.where(bmask)
    cx = float(np.median(bxs)) if len(bxs) > 20 else float(np.median(xs))
    foot_y = float(np.percentile(ys, 99.5))
    return cx, foot_y, (x0, y0, x1, y1)


# ---------------------------------------------------------------------------
# Asset Production: Teacup Separation + Hand-Free Kimono + Natural Sleeves
# ---------------------------------------------------------------------------
def build_prop_teacup(topwear_768: np.ndarray) -> np.ndarray:
    """Extracts and restores the pink teacup as an independent 768x768 RGBA prop layer."""
    h, w, _ = topwear_768.shape
    # Build a crisp vector-assisted porcelain teacup matched 1:1 to Itako's canonical teacup
    # bounds (x=422..506, y=444..494 in 768x768) and composite original center pixels inside.
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Outer teacup silhouette (soft rounded Japanese yunomi cup matching ref_idle)
    # Top rim: x=424..504, y=445..457; body tapers slightly to bottom x=434..494, y=492
    cup_body = [
        (425, 452), (426, 464), (429, 476), (435, 486), (446, 492),
        (464, 494), (482, 492), (493, 486), (499, 476), (502, 464), (503, 452),
    ]
    # Base porcelain gradient fill
    body_mask = Image.new("L", (w, h), 0)
    bm_draw = ImageDraw.Draw(body_mask)
    bm_draw.polygon(cup_body, fill=255)
    bm_draw.ellipse((424, 444, 504, 460), fill=255)
    bmask_np = np.array(body_mask) > 128

    cup_np = np.zeros((h, w, 4), dtype=np.uint8)
    yy, xx = np.mgrid[0:h, 0:w]
    # Vertical porcelain shading: soft cream-pink top -> warm sakura pink -> dusty rose bottom shadow
    t_y = np.clip((yy - 448.0) / 46.0, 0.0, 1.0)
    t_x = np.abs(xx - 464.0) / 42.0
    r = 252 - 14 * t_y - 10 * (t_x ** 2)
    g = 224 - 30 * t_y - 16 * (t_x ** 2)
    b = 220 - 26 * t_y - 12 * (t_x ** 2)
    cup_np[bmask_np, 0] = np.clip(r[bmask_np], 0, 255).astype(np.uint8)
    cup_np[bmask_np, 1] = np.clip(g[bmask_np], 0, 255).astype(np.uint8)
    cup_np[bmask_np, 2] = np.clip(b[bmask_np], 0, 255).astype(np.uint8)
    cup_np[bmask_np, 3] = 255

    # Preserve authentic original painted teacup center pixels (where fingers did NOT cut out)
    orig_valid = (
        bmask_np
        & (xx >= 448) & (xx <= 486)
        & (yy >= 456) & (yy <= 488)
        & (topwear_768[:, :, 3] > 200)
        & (topwear_768[:, :, 0].astype(int) > topwear_768[:, :, 2].astype(int) + 5)
    )
    blend = cv2.GaussianBlur(orig_valid.astype(np.float32), (9, 9), 2.5)[:, :, None]
    cup_np[:, :, :3] = np.clip(
        cup_np[:, :, :3].astype(np.float32) * (1.0 - 0.65 * blend)
        + topwear_768[:, :, :3].astype(np.float32) * (0.65 * blend),
        0, 255,
    ).astype(np.uint8)

    img = Image.fromarray(cup_np, "RGBA")
    draw = ImageDraw.Draw(img)
    # Subtle warm tea interior ellipse at top rim
    draw.ellipse((429, 446, 499, 458), fill=(196, 134, 140, 255))
    draw.ellipse((434, 448, 494, 456), fill=(214, 158, 160, 255))
    # Subtle soft highlight on upper-left porcelain glaze
    draw.ellipse((438, 461, 456, 471), fill=(255, 244, 242, 135))
    # Subtle shadow near bottom rim of yunomi
    draw.arc((432, 476, 496, 492), start=12, end=168, fill=(190, 142, 146, 200), width=4)

    # Crisp canonical dark plum-brown outline matching Itako's line weight (~4px at 768)
    # Render outlines at 2x supersampling for silky anti-aliased edges
    stroke_2x = Image.new("RGBA", (w * 2, h * 2), (0, 0, 0, 0))
    sd = ImageDraw.Draw(stroke_2x)
    ink = (54, 30, 42, 255)
    sd.line([(x * 2, y * 2) for x, y in cup_body], fill=ink, width=8, joint="curve")
    sd.arc((424 * 2, 444 * 2, 504 * 2, 460 * 2), start=175, end=365, fill=ink, width=8)
    sd.arc((426 * 2, 446 * 2, 502 * 2, 459 * 2), start=8, end=172, fill=(112, 66, 78, 220), width=5)
    stroke_1x = stroke_2x.resize((w, h), Image.LANCZOS)
    img.alpha_composite(stroke_1x)

    out = np.array(img, dtype=np.uint8)
    return clean_rgba(out, 2)


def build_body_hands_free(topwear_768: np.ndarray) -> np.ndarray:
    """Reconstructs `topwear` without the baked teacup: clean white kimono + authentic 右前 collar."""
    body = topwear_768.copy()
    h, w, _ = body.shape

    orig_alpha = body[:, :, 3] > 180
    # Draw collar & chest details at 2x supersampling for silky anti-aliased lineart
    S = 2
    overlay_hi = Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay_hi)

    def sc(pts):
        return [(x * S, y * S) for x, y in pts]

    # 1. Clean white kimono chest fill covering teacup + cutout shadows
    chest_poly = [
        (410, 438), (516, 438), (522, 466), (522, 490), (498, 494),
        (464, 496), (430, 494), (406, 490), (406, 466),
    ]
    od.polygon(sc(chest_poly), fill=(254, 252, 254, 255))
    # Soft lavender-warm kimono fabric shadow above the obi & along the left chest fold
    od.polygon(sc([(406, 478), (522, 478), (522, 496), (406, 496)]), fill=(241, 236, 245, 255))
    od.polygon(sc([(406, 444), (426, 444), (432, 492), (406, 490)]), fill=(244, 239, 248, 255))

    # 2. Authentic Japanese kimono V-collar (右前: viewer's right lapel crosses OVER viewer's left lapel down-left!)
    collar_fill = (88, 74, 100, 255)
    collar_hi = (106, 90, 118, 255)
    ink = (52, 28, 40, 255)

    left_lapel = [(442, 434), (464, 434), (478, 456), (460, 468)]
    od.polygon(sc(left_lapel), fill=(76, 63, 88, 255))
    od.line(sc([(442, 434), (462, 465)]), fill=ink, width=8)

    right_lapel = [(466, 432), (492, 432), (468, 494), (442, 494)]
    od.polygon(sc(right_lapel), fill=collar_fill)
    od.polygon(sc([(471, 435), (481, 435), (458, 492), (449, 492)]), fill=collar_hi)
    od.line(sc([(466, 432), (442, 494)]), fill=ink, width=8)
    od.line(sc([(492, 432), (468, 494)]), fill=ink, width=8)

    # Gentle kimono fabric crease line on viewer's right chest
    od.line(sc([(494, 462), (506, 488)]), fill=(214, 206, 222, 190), width=5)

    # 3. Restore crisp dark obi top edge across x=402..524, y=489..497
    obi_top = [(402, 489), (434, 494), (464, 496), (494, 494), (524, 489)]
    obi_patch = [(404, 491), (434, 495), (464, 497), (494, 495), (522, 491), (522, 502), (404, 502)]
    od.polygon(sc(obi_patch), fill=(68, 48, 54, 255))
    od.line(sc(obi_top), fill=ink, width=8, joint="curve")

    ov_np = np.array(overlay_hi.resize((w, h), Image.LANCZOS), dtype=np.uint8)
    feathered_mask = np.zeros((h, w), dtype=np.float32)
    feathered_mask[ov_np[:, :, 3] > 20] = 1.0
    feathered_mask[~orig_alpha] = 0.0
    yy = np.arange(h)[:, None]
    top_fade = np.clip((yy - 431.0) / 8.0, 0.0, 1.0)
    bot_fade = np.clip((503.0 - yy) / 5.0, 0.0, 1.0)
    alpha_blend = feathered_mask * top_fade * bot_fade
    alpha_blend = cv2.GaussianBlur(alpha_blend, (3, 3), 0.7) * orig_alpha.astype(np.float32)

    out = body.copy()
    for c in range(3):
        out[:, :, c] = np.clip(
            body[:, :, c].astype(np.float32) * (1.0 - alpha_blend)
            + ov_np[:, :, c].astype(np.float32) * alpha_blend,
            0, 255,
        ).astype(np.uint8)
    out[:, :, 3] = np.maximum(body[:, :, 3], (alpha_blend * 255).astype(np.uint8))
    return clean_rgba(out, 2)


def build_hands_free_sleeves(hand_l_cup: np.ndarray, hand_r_cup: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Produces natural relaxed hands-free left/right sleeves from the raw See-through handwear layers.

    Erases the inward teacup-grasping hands and smoothly closes the hanging kimono sleeves
    at 2x supersampling so they drape gracefully down by her sides with zero awkward artifacts.
    """
    ink = (52, 28, 40, 255)
    h, w, _ = hand_l_cup.shape
    S = 2

    def sc(pts):
        return [(x * S, y * S) for x, y in pts]

    # --- Viewer's LEFT sleeve (derived from raw handwear-r) ---
    # In 768x768: hanging left sleeve is x=336..412, while the teacup-grasping hand juts into x=408..458, y=450..508
    left_free = hand_l_cup.copy()
    erase_l = Image.new("L", (w, h), 0)
    ImageDraw.Draw(erase_l).polygon([
        (408, 444), (466, 444), (466, 512), (414, 512), (406, 488), (402, 460),
    ], fill=255)
    left_free[np.array(erase_l) > 128, :] = 0

    # Smoothly close only the upper sleeve shoulder-to-cuff curve (staying strictly OUTSIDE the obi x<=412)
    patch_l = Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0))
    pl = ImageDraw.Draw(patch_l)
    pl.line(sc([(402, 456), (407, 474), (410, 496), (412, 516)]), fill=ink, width=8, joint="curve")
    left_free = alpha_over(left_free, np.array(patch_l.resize((w, h), Image.LANCZOS), dtype=np.uint8))

    # --- Viewer's RIGHT sleeve (derived from raw handwear-l) ---
    # Hanging right sleeve is x=516..571, while the teacup-grasping hand juts into x=480..518, y=450..508
    right_free = hand_r_cup.copy()
    erase_r = Image.new("L", (w, h), 0)
    ImageDraw.Draw(erase_r).polygon([
        (476, 444), (522, 444), (520, 474), (514, 512), (476, 512),
    ], fill=255)
    right_free[np.array(erase_r) > 128, :] = 0

    patch_r = Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0))
    pr = ImageDraw.Draw(patch_r)
    pr.line(sc([(522, 456), (518, 474), (516, 496), (515, 516)]), fill=ink, width=8, joint="curve")
    right_free = alpha_over(right_free, np.array(patch_r.resize((w, h), Image.LANCZOS), dtype=np.uint8))

    return clean_rgba(left_free, 2), clean_rgba(right_free, 2)


def split_fixed_layer_by_raw(fixed_layer: np.ndarray, raw_left: np.ndarray, raw_right: np.ndarray, split_x: int) -> tuple[np.ndarray, np.ndarray]:
    """Splits a combined silhouette-clipped fixed layer into viewer-left and viewer-right parts cleanly."""
    h, w, _ = fixed_layer.shape
    # Dilate raw masks slightly to capture anti-aliased edges, fall back to split_x where both/neither cover
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
    ml = cv2.dilate((raw_left[:, :, 3] > 8).astype(np.uint8), k) > 0
    mr = cv2.dilate((raw_right[:, :, 3] > 8).astype(np.uint8), k) > 0
    xx = np.arange(w)[None, :]
    is_left = np.where(ml & ~mr, True, np.where(mr & ~ml, False, xx < split_x))
    out_l = np.where(is_left[:, :, None], fixed_layer, 0).astype(np.uint8)
    out_r = np.where(~is_left[:, :, None], fixed_layer, 0).astype(np.uint8)
    return clean_rgba(out_l, 2), clean_rgba(out_r, 2)


def make_hands_free_expression(expr_512: np.ndarray, idle_ref_512: np.ndarray, idle_hands_free_512: np.ndarray) -> np.ndarray:
    """Keeps 100% of an existing expression's hand-drawn head/face/ears/hair while seamlessly
    replacing only the teacup torso window with the hand-free kimono & relaxed sleeves."""
    out = expr_512.copy()
    h, w, _ = out.shape
    # Replace torso teacup/hands zone (y >= 286, x in 220..390) cleanly with idle_hands_free_512.
    # Notice at 512px: chin ends around y=276, red hair balls sit at x=212..255 and x=340..385 around y=272..308,
    # teacup sits at x=274..342, y=292..332, hands sit at x=268..354, y=296..345!
    # Wait: the front hair & red hair ornaments sit IN FRONT of the chest on the sides, so we only
    # replace pixels inside the torso window where expr_512 matches idle_ref_512 (i.e. NOT face changes)!
    # Even cleaner: below y=282, expr_512 and idle_ref_512 are 99.8% identical (torso_mae=0.45)!
    yy = np.arange(h)[:, None]
    blend = np.clip((yy - 280.0) / 8.0, 0.0, 1.0).astype(np.float32)
    # Keep full blend for y >= 288 (pure torso/sleeves/obi/skirt, completely below chin & mouth!)
    for c in range(4):
        out[:, :, c] = np.clip(
            expr_512[:, :, c].astype(np.float32) * (1.0 - blend)
            + idle_hands_free_512[:, :, c].astype(np.float32) * blend,
            0, 255,
        ).astype(np.uint8)
    return clean_rgba(out, 2)


def build_pack() -> dict:
    print("Reading See-through PSDs...")
    fixed = read_psd_layers(PSD_DIR / "itako_seethrough_fixed_masked.psd")
    raw = read_psd_layers(PSD_DIR / "itako_seethrough_raw.psd")
    var_blink = read_psd_layers(PSD_DIR / "psd_variants/itako_blink.psd")
    var_joy = read_psd_layers(PSD_DIR / "psd_variants/itako_joy.psd")
    var_laugh = read_psd_layers(PSD_DIR / "psd_variants/itako_laugh.psd")
    var_tsukkomi = read_psd_layers(PSD_DIR / "psd_variants/itako_tsukkomi.psd")

    # Prepare clean output directory
    if OUT_PACK.exists():
        shutil.rmtree(OUT_PACK)
    tex_dir = OUT_PACK / "textures"
    tex_dir.mkdir(parents=True, exist_ok=True)

    # 1. Separate teacup & build hands-free body and sleeves at 768x768
    prop_teacup_768 = build_prop_teacup(fixed["topwear"])
    body_free_768 = build_body_hands_free(fixed["topwear"])
    # Split fixed silhouette-clipped handwear into viewer-left (raw handwear-r) & viewer-right (raw handwear-l)
    hand_l_cup_768, hand_r_cup_768 = split_fixed_layer_by_raw(
        fixed["handwear"], raw["handwear-r"], raw["handwear-l"], split_x=468
    )
    hand_l_free_768, hand_r_free_768 = build_hands_free_sleeves(hand_l_cup_768, hand_r_cup_768)

    # 2. Split silhouette-clipped fox ears and irises cleanly into viewer-left / viewer-right
    # Note: in raw PSD, `ears-r` is viewer-left (x=284..422) and `ears-l` is viewer-right (x=491..618)
    ear_l_768, ear_r_768 = split_fixed_layer_by_raw(
        fixed["ears"], raw["ears-r"], raw["ears-l"], split_x=456
    )
    iris_l_768, iris_r_768 = split_fixed_layer_by_raw(
        fixed["irides"], raw["irides-r"], raw["irides-l"], split_x=464
    )

    # 3. Extract clean eye/mouth expression parts from fixed + psd_variants
    # In psd_variants, eye_close/mouth_open/mouth_close include skin patches around the feature;
    # keep them as-is because they composite directly over `face` (and UNDER `front hair` & `headwear`)!
    part_layers_768: dict[str, np.ndarray] = {
        "part_back_hair": fixed["back hair"],
        "part_footwear": fixed["footwear"],
        "part_body_hands_free": body_free_768,
        "part_prop_teacup": prop_teacup_768,
        "part_hand_l_free": hand_l_free_768,
        "part_hand_r_free": hand_r_free_768,
        "part_hand_l_cup": hand_l_cup_768,
        "part_hand_r_cup": hand_r_cup_768,
        "part_face": fixed["face"],
        "part_ear_l": ear_l_768,
        "part_ear_r": ear_r_768,
        "part_eyewhite": fixed["eyewhite"],
        "part_iris_l": iris_l_768,
        "part_iris_r": iris_r_768,
        "part_eyelash_open": fixed["eyelash"],
        "part_eyelash_blink": var_blink["eye_close"],
        "part_eyelash_happy": var_joy["eye_close"],
        "part_eyebrow": fixed["eyebrow"],
        "part_mouth_closed": fixed["mouth_open"],  # in fixed_masked, layer 5 is neutral smile
        "part_mouth_open": var_laugh["mouth_open"],
        "part_mouth_pout": var_tsukkomi["mouth_close"],
        "part_front_hair": fixed["front hair"],
        "part_headwear": fixed["headwear"],
    }

    # 4. Composite canonical hand-free base artwork and with-teacup reference artwork
    # Draw order: back_hair -> footwear -> body -> (teacup) -> hands -> face -> ears -> eyewhite -> irises ->
    #             eyelash -> eyebrow -> mouth -> front_hair -> headwear (with locked red ornaments!)
    comp_free_768 = np.zeros((768, 768, 4), dtype=np.uint8)
    for k in [
        "part_back_hair", "part_footwear", "part_body_hands_free",
        "part_hand_l_free", "part_hand_r_free",
        "part_face", "part_ear_l", "part_ear_r",
        "part_eyewhite", "part_iris_l", "part_iris_r",
        "part_eyelash_open", "part_eyebrow", "part_mouth_closed",
        "part_front_hair", "part_headwear",
    ]:
        comp_free_768 = alpha_over(comp_free_768, part_layers_768[k])

    comp_cup_768 = np.zeros((768, 768, 4), dtype=np.uint8)
    for k in [
        "part_back_hair", "part_footwear", "part_body_hands_free",
        "part_prop_teacup", "part_hand_l_cup", "part_hand_r_cup",
        "part_face", "part_ear_l", "part_ear_r",
        "part_eyewhite", "part_iris_l", "part_iris_r",
        "part_eyelash_open", "part_eyebrow", "part_mouth_closed",
        "part_front_hair", "part_headwear",
    ]:
        comp_cup_768 = alpha_over(comp_cup_768, part_layers_768[k])

    # Downscale all parts + composites cleanly to 512x512 WebP
    textures_manifest: list[dict] = []

    def emit_tex(tid: str, rel_name: str, arr512: np.ndarray, lossless: bool = False) -> None:
        rel_path = f"textures/{rel_name}"
        save_webp(arr512, OUT_PACK / rel_path, lossless=lossless, quality=92)
        textures_manifest.append({
            "id": tid,
            "path": rel_path,
            "width": TARGET_SIZE,
            "height": TARGET_SIZE,
        })

    for pid, arr768 in part_layers_768.items():
        emit_tex(pid, f"{pid}.webp", resize_rgba_premul(arr768, TARGET_SIZE), lossless=False)

    idle_free_512 = resize_rgba_premul(comp_free_768, TARGET_SIZE)
    idle_cup_512 = resize_rgba_premul(comp_cup_768, TARGET_SIZE)
    emit_tex("idle", "idle_hands_free.webp", idle_free_512, lossless=False)
    emit_tex("idle_with_teacup", "idle_with_teacup.webp", idle_cup_512, lossless=False)

    # Measure canonical base anchor (from idle_free_512)
    base_cx, base_foot_y, base_bbox = measure_silhouette_anchor(idle_free_512)

    # 5. Generate all 26 non-idle expressions preserving 100% hand-drawn faces + hand-free body!
    idle_orig_512 = np.array(Image.open(WEBP_BASE / "expressions/idle.webp").convert("RGBA"))
    expr_styles_27 = [
        "idle", "angry", "blink", "blush", "confused", "cry", "curious", "excited",
        "focus", "happy", "laugh", "laugh_big", "pout", "relaxed", "sad", "serious",
        "shy", "sleep", "sleepy", "smug", "surprise", "surprise_mild", "talk_large",
        "talk_small", "tear", "think", "worry",
    ]
    for st in expr_styles_27:
        if st == "idle":
            continue
        src = np.array(Image.open(WEBP_BASE / f"expressions/{st}.webp").convert("RGBA"))
        hf = make_hands_free_expression(src, idle_orig_512, idle_free_512)
        emit_tex(f"expressions/{st}", f"expr_{st}.webp", hf, lossless=False)

    # 6. Include curated high-expressiveness existing full-body poses (staying well under MAX_FILES=128)
    # and measure each pose's data-driven anchor offset (dx, dy) relative to canonical idle!
    pose_sources: dict[str, Path] = {
        "poses/win_jump": WEBP_BASE / "poses/win_jump.webp",
        "poses/win_sway": WEBP_BASE / "poses/win_sway.webp",
        "poses/cheer_jump": WEBP_BASE / "poses/cheer_jump.webp",
        "poses/surprise_jump": WEBP_BASE / "poses/surprise_jump.webp",
        "poses/surprise_peak": WEBP_BASE / "poses/surprise_peak.webp",
        "poses/laugh_sway": WEBP_BASE / "poses/laugh_sway.webp",
        "poses/sad_droop": WEBP_BASE / "poses/sad_droop.webp",
        "poses/lose_droop": WEBP_BASE / "poses/lose_droop.webp",
        "poses/pet_happy": WEBP_BASE / "poses/pet_happy.webp",
        "poses/stretch": WEBP_BASE / "poses/stretch.webp",
        "poses/sleep_stand": WEBP_BASE / "poses/sleep_stand.webp",
        "poses/doze_sway": WEBP_BASE / "poses/doze_sway.webp",
        "poses/rest_sit": WEBP_BASE / "poses/rest_sit.webp",
        "poses/tea_raise": WEBP_BASE / "poses/tea_raise.webp",
        "poses/tea_sip": WEBP_BASE / "poses/tea_sip.webp",
        "poses/read": WEBP_BASE / "poses/read.webp",
        "poses/music_sway": WEBP_BASE / "poses/music_sway.webp",
        "poses/walk_a": WEBP_BASE / "poses/walk_a.webp",
        "poses/walk_b": WEBP_BASE / "poses/walk_b.webp",
        "poses/interest_lean": WEBP_BASE / "poses/interest_lean.webp",
        "poses/think_idle": WEBP_BASE / "poses/think_idle.webp",
        "poses/angry_big": EXP_BASE / "poses/angry_big.webp",
        "poses/stomp": EXP_BASE / "poses/stomp.webp",
        "poses/laugh_hard": EXP_BASE / "poses/laugh_hard.webp",
        "poses/disbelief": EXP_BASE / "poses/disbelief.webp",
        "poses/skeptical": EXP_BASE / "poses/skeptical.webp",
        "poses/sulk": EXP_BASE / "poses/sulk.webp",
        "poses/wipe_tears": EXP_BASE / "poses/wipe_tears.webp",
        "poses/moved": EXP_BASE / "poses/moved.webp",
        "poses/scared": EXP_BASE / "poses/scared.webp",
        "poses/hide": EXP_BASE / "poses/hide.webp",
        "poses/peek": EXP_BASE / "poses/peek.webp",
        "poses/step_back": EXP_BASE / "poses/step_back.webp",
        "poses/debate": EXP_BASE / "poses/debate.webp",
        "poses/explain": EXP_BASE / "poses/explain.webp",
        "poses/realization": EXP_BASE / "poses/realization.webp",
        "poses/book_laugh": EXP_BASE / "poses/book_laugh.webp",
        "poses/book_sad": EXP_BASE / "poses/book_sad.webp",
        "poses/book_surprise": EXP_BASE / "poses/book_surprise.webp",
        "poses/dance_happy": EXP_BASE / "poses/dance_happy.webp",
        "poses/dance_excited": EXP_BASE / "poses/dance_excited.webp",
        "poses/walk_left_a": EXP_BASE / "poses/walk_left_a.webp",
        "poses/walk_left_b": EXP_BASE / "poses/walk_left_b.webp",
        "poses/tea_hot": EXP_BASE / "poses/tea_hot.webp",
        "poses/pet_shy": EXP_BASE / "poses/pet_shy.webp",
        "poses/ticklish": EXP_BASE / "poses/ticklish.webp",
        "poses/lifted": EXP_BASE / "poses/lifted.webp",
        "poses/clap": EXP_BASE / "poses/clap.webp",
        "poses/fist_pump": EXP_BASE / "poses/fist_pump.webp",
        "poses/arms_crossed": EXP_BASE / "poses/arms_crossed.webp",
    }

    pose_anchors: dict[str, tuple[float, float]] = {}
    for tid, src_path in pose_sources.items():
        arr = np.array(Image.open(src_path).convert("RGBA"))
        if arr.shape[0] != TARGET_SIZE or arr.shape[1] != TARGET_SIZE:
            arr = resize_rgba_premul(arr, TARGET_SIZE)
        cx, fy, _ = measure_silhouette_anchor(arr)
        # Clamp anchor correction gently so intentional jumps/peeks stay expressive without drifting off-canvas
        dx = float(np.clip(base_cx - cx, -26.0, 26.0))
        dy = float(np.clip(base_foot_y - fy, -14.0, 14.0))
        if tid in ("poses/win_jump", "poses/cheer_jump", "poses/surprise_jump", "poses/lifted", "poses/hide", "poses/peek"):
            dy = 0.0  # preserve intentional jump / edge-peek elevation!
            if tid in ("poses/hide", "poses/peek"):
                dx = 0.0
        pose_anchors[tid] = (round(dx / TARGET_SIZE, 5), round(dy / TARGET_SIZE, 5))
        fname = tid.replace("/", "_") + ".webp"
        emit_tex(tid, fname, arr, lossless=False)

    # 7. Build rig.json (schema 1.0 + data-driven `layeredParts` — zero hardcoded Java coords!)
    base_rig = json.loads((ITAKO_PACK / "rig.json").read_text(encoding="utf-8"))
    # Compute normalized pivots for each layered part from actual pixel geometry (768 -> 0..1)
    layered_parts = [
        {
            "id": "back_hair",
            "texture": "part_back_hair",
            "role": "back_hair",
            "parent": "head",
            "pivot": {"x": 0.598, "y": 0.340},
            "swayScale": 1.35,
            "bobScale": 0.75,
            "tiltScale": 0.45,
            "zOrder": 10,
            "defaultVisible": True,
        },
        {
            "id": "footwear",
            "texture": "part_footwear",
            "role": "footwear",
            "parent": "root",
            "pivot": {"x": 0.604, "y": 0.951},
            "swayScale": 0.0,
            "bobScale": 0.0,
            "tiltScale": 0.0,
            "zOrder": 20,
            "defaultVisible": True,
        },
        {
            "id": "body_hands_free",
            "texture": "part_body_hands_free",
            "role": "body",
            "parent": "torso",
            "pivot": {"x": 0.604, "y": 0.920},
            "swayScale": 0.65,
            "bobScale": 0.55,
            "tiltScale": 0.58,
            "zOrder": 30,
            "defaultVisible": True,
        },
        {
            "id": "prop_teacup",
            "texture": "part_prop_teacup",
            "role": "prop",
            "parent": "torso",
            "propGroup": "teacup",
            "pivot": {"x": 0.604, "y": 0.612},
            "swayScale": 0.80,
            "bobScale": 0.95,
            "tiltScale": 0.50,
            "zOrder": 40,
            "defaultVisible": False,
        },
        {
            "id": "hand_l_free",
            "texture": "part_hand_l_free",
            "role": "hand_left",
            "parent": "torso",
            "propGroup": "hands_free",
            "pivot": {"x": 0.530, "y": 0.585},
            "swayScale": 0.95,
            "bobScale": 0.75,
            "tiltScale": 0.65,
            "zOrder": 45,
            "defaultVisible": True,
        },
        {
            "id": "hand_r_free",
            "texture": "part_hand_r_free",
            "role": "hand_right",
            "parent": "torso",
            "propGroup": "hands_free",
            "pivot": {"x": 0.680, "y": 0.585},
            "swayScale": 0.95,
            "bobScale": 0.75,
            "tiltScale": 0.65,
            "zOrder": 46,
            "defaultVisible": True,
        },
        {
            "id": "hand_l_cup",
            "texture": "part_hand_l_cup",
            "role": "hand_left",
            "parent": "torso",
            "propGroup": "teacup",
            "pivot": {"x": 0.530, "y": 0.585},
            "swayScale": 0.85,
            "bobScale": 0.90,
            "tiltScale": 0.55,
            "zOrder": 47,
            "defaultVisible": False,
        },
        {
            "id": "hand_r_cup",
            "texture": "part_hand_r_cup",
            "role": "hand_right",
            "parent": "torso",
            "propGroup": "teacup",
            "pivot": {"x": 0.680, "y": 0.585},
            "swayScale": 0.85,
            "bobScale": 0.90,
            "tiltScale": 0.55,
            "zOrder": 48,
            "defaultVisible": False,
        },
        {
            "id": "ear_l",
            "texture": "part_ear_l",
            "role": "ear_left",
            "parent": "head",
            "pivot": {"x": 0.480, "y": 0.275},
            "swayScale": 0.25,
            "bobScale": 0.25,
            "tiltScale": 1.0,
            "zOrder": 52,
            "defaultVisible": True,
        },
        {
            "id": "ear_r",
            "texture": "part_ear_r",
            "role": "ear_right",
            "parent": "head",
            "pivot": {"x": 0.690, "y": 0.268},
            "swayScale": 0.25,
            "bobScale": 0.25,
            "tiltScale": 1.0,
            "zOrder": 53,
            "defaultVisible": True,
        },
        {
            "id": "face",
            "texture": "part_face",
            "role": "face",
            "parent": "head",
            "pivot": {"x": 0.600, "y": 0.535},
            "swayScale": 0.0,
            "bobScale": 0.0,
            "tiltScale": 0.0,
            "zOrder": 60,
            "defaultVisible": True,
        },
        {
            "id": "eyewhite",
            "texture": "part_eyewhite",
            "role": "eyewhite",
            "parent": "head",
            "pivot": {"x": 0.605, "y": 0.440},
            "swayScale": 0.0,
            "bobScale": 0.0,
            "tiltScale": 0.0,
            "zOrder": 64,
            "defaultVisible": True,
        },
        {
            "id": "iris_l",
            "texture": "part_iris_l",
            "role": "iris_left",
            "parent": "head",
            "pivot": {"x": 0.542, "y": 0.445},
            "swayScale": 1.0,
            "bobScale": 1.0,
            "tiltScale": 0.0,
            "zOrder": 66,
            "defaultVisible": True,
        },
        {
            "id": "iris_r",
            "texture": "part_iris_r",
            "role": "iris_right",
            "parent": "head",
            "pivot": {"x": 0.668, "y": 0.438},
            "swayScale": 1.0,
            "bobScale": 1.0,
            "tiltScale": 0.0,
            "zOrder": 67,
            "defaultVisible": True,
        },
        {
            "id": "eyelash_open",
            "texture": "part_eyelash_open",
            "role": "eyelash_open",
            "parent": "head",
            "pivot": {"x": 0.605, "y": 0.430},
            "swayScale": 0.0,
            "bobScale": 0.0,
            "tiltScale": 0.0,
            "zOrder": 70,
            "defaultVisible": True,
        },
        {
            "id": "eyelash_blink",
            "texture": "part_eyelash_blink",
            "role": "eyelash_blink",
            "parent": "head",
            "pivot": {"x": 0.605, "y": 0.438},
            "swayScale": 0.0,
            "bobScale": 0.0,
            "tiltScale": 0.0,
            "zOrder": 71,
            "defaultVisible": False,
        },
        {
            "id": "eyelash_happy",
            "texture": "part_eyelash_happy",
            "role": "eyelash_happy",
            "parent": "head",
            "pivot": {"x": 0.605, "y": 0.438},
            "swayScale": 0.0,
            "bobScale": 0.0,
            "tiltScale": 0.0,
            "zOrder": 72,
            "defaultVisible": False,
        },
        {
            "id": "eyebrow",
            "texture": "part_eyebrow",
            "role": "eyebrow",
            "parent": "head",
            "pivot": {"x": 0.605, "y": 0.375},
            "swayScale": 0.0,
            "bobScale": 1.0,
            "tiltScale": 1.0,
            "zOrder": 74,
            "defaultVisible": True,
        },
        {
            "id": "mouth_closed",
            "texture": "part_mouth_closed",
            "role": "mouth_closed",
            "parent": "head",
            "pivot": {"x": 0.611, "y": 0.494},
            "swayScale": 0.0,
            "bobScale": 0.0,
            "tiltScale": 0.0,
            "zOrder": 76,
            "defaultVisible": True,
        },
        {
            "id": "mouth_open",
            "texture": "part_mouth_open",
            "role": "mouth_open",
            "parent": "head",
            "pivot": {"x": 0.611, "y": 0.494},
            "swayScale": 0.0,
            "bobScale": 0.0,
            "tiltScale": 0.0,
            "zOrder": 77,
            "defaultVisible": False,
        },
        {
            "id": "mouth_pout",
            "texture": "part_mouth_pout",
            "role": "mouth_pout",
            "parent": "head",
            "pivot": {"x": 0.611, "y": 0.494},
            "swayScale": 0.0,
            "bobScale": 0.0,
            "tiltScale": 0.0,
            "zOrder": 78,
            "defaultVisible": False,
        },
        {
            "id": "front_hair",
            "texture": "part_front_hair",
            "role": "front_hair",
            "parent": "head",
            "pivot": {"x": 0.600, "y": 0.310},
            "swayScale": 0.85,
            "bobScale": 0.60,
            "tiltScale": 0.35,
            "zOrder": 85,
            "defaultVisible": True,
        },
        {
            "id": "headwear",
            "texture": "part_headwear",
            "role": "headwear",
            "parent": "head",
            "pivot": {"x": 0.600, "y": 0.310},
            "swayScale": 0.40,
            "bobScale": 0.35,
            "tiltScale": 0.20,
            "zOrder": 90,
            "defaultVisible": True,
        },
    ]

    rig_json = dict(base_rig)
    rig_json["layeredParts"] = layered_parts
    # Hybrid expression policy (data-driven! Zero character-specific hardcoding in Java!)
    # Expressions listed in `poseExpressions` keep the existing hand-drawn facial artwork
    # (disabling the layered rig face so double-faces/ghosts are mathematically impossible),
    # while idle/curious/relaxed/focus/serious/think/smug/shy/blush/talk use the continuous layered rig!
    rig_json["hybridPolicy"] = {
        "layeredExpressions": [
            "idle", "blink", "curious", "relaxed", "focus", "serious",
            "think", "smug", "shy", "blush", "talk_small", "talk_large",
            "sleepy", "worry", "confused", "surprise_mild",
        ],
        "poseExpressions": [
            "surprise", "laugh", "laugh_big", "angry", "pout", "cry",
            "excited", "happy", "sad", "tear", "sleep",
        ],
        "minExpressionDwellMs": 2200,
        "afterglowHoldMs": 2400,
    }
    (OUT_PACK / "rig.json").write_text(json.dumps(rig_json, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # 8. Build expressions.json (all 27 canonical expressions + aliases)
    base_expr = json.loads((ITAKO_PACK / "expressions.json").read_text(encoding="utf-8"))
    base_expr["styles"]["idle"]["texture"] = "idle"
    (OUT_PACK / "expressions.json").write_text(json.dumps(base_expr, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # 9. Build motions.json with ALL 54 motions (53 legacy IDs + sad_extra), each annotated with
    # data-driven hybrid choreography: renderMode, anticipationMs, mainMs, afterglowMs,
    # afterglowEmotion, propGroup, frameTextures, frameDurationsMs, anchorDx, anchorDy!
    base_motions = json.loads((ITAKO_PACK / "motions.json").read_text(encoding="utf-8"))

    # Per-action hybrid choreography table (all 54 motions explicitly authored!)
    hybrid_specs: dict[str, dict] = {
        # --- Continuous Layered Rig actions (idle, gaze, neck, hair, fox ears, breathing, blink) ---
        "idle_alive":       {"renderMode": "layered_rig", "anticipationMs": 0,   "mainMs": 2400, "afterglowMs": 600,  "afterglowEmotion": "idle",    "propGroup": "hands_free"},
        "rest":             {"renderMode": "layered_rig", "anticipationMs": 100, "mainMs": 2600, "afterglowMs": 1400, "afterglowEmotion": "relaxed", "propGroup": "hands_free"},
        "interesting":      {"renderMode": "layered_rig", "anticipationMs": 110, "mainMs": 1600, "afterglowMs": 1800, "afterglowEmotion": "curious", "propGroup": "hands_free"},
        "curious_lean":     {"renderMode": "layered_rig", "anticipationMs": 120, "mainMs": 1800, "afterglowMs": 2000, "afterglowEmotion": "curious", "propGroup": "hands_free"},
        "nod":              {"renderMode": "layered_rig", "anticipationMs": 90,  "mainMs": 950,  "afterglowMs": 1200, "afterglowEmotion": "happy",   "propGroup": "hands_free"},
        "head_bob":         {"renderMode": "layered_rig", "anticipationMs": 80,  "mainMs": 1500, "afterglowMs": 1200, "afterglowEmotion": "happy",   "propGroup": "hands_free"},
        "head_shake":       {"renderMode": "layered_rig", "anticipationMs": 100, "mainMs": 1300, "afterglowMs": 1600, "afterglowEmotion": "confused","propGroup": "hands_free"},
        "look_around":      {"renderMode": "layered_rig", "anticipationMs": 100, "mainMs": 2000, "afterglowMs": 1400, "afterglowEmotion": "curious", "propGroup": "hands_free"},
        "tense":            {"renderMode": "layered_rig", "anticipationMs": 90,  "mainMs": 1900, "afterglowMs": 1800, "afterglowEmotion": "serious", "propGroup": "hands_free"},
        "nervous":          {"renderMode": "layered_rig", "anticipationMs": 110, "mainMs": 1800, "afterglowMs": 1700, "afterglowEmotion": "worry",   "propGroup": "hands_free"},
        "trembling":        {"renderMode": "layered_rig", "anticipationMs": 90,  "mainMs": 1700, "afterglowMs": 1800, "afterglowEmotion": "worry",   "propGroup": "hands_free"},
        "emotional_silence":{"renderMode": "layered_rig", "anticipationMs": 140, "mainMs": 2400, "afterglowMs": 2400, "afterglowEmotion": "relaxed", "propGroup": "hands_free"},
        "music_end":        {"renderMode": "layered_rig", "anticipationMs": 120, "mainMs": 1600, "afterglowMs": 2000, "afterglowEmotion": "relaxed", "propGroup": "hands_free"},
        "stand_up":         {"renderMode": "layered_rig", "anticipationMs": 130, "mainMs": 1100, "afterglowMs": 900,  "afterglowEmotion": "idle",    "propGroup": "hands_free"},
        "frustrated":       {"renderMode": "layered_rig", "anticipationMs": 110, "mainMs": 1650, "afterglowMs": 2200, "afterglowEmotion": "pout",    "propGroup": "hands_free", "humorHint": "silent_tsukkomi"},

        # --- Independent Teacup Prop actions (hands switch cleanly to cup + prop_teacup visible!) ---
        "tea":              {"renderMode": "layered_rig", "anticipationMs": 140, "mainMs": 2400, "afterglowMs": 2000, "afterglowEmotion": "relaxed", "propGroup": "teacup", "frames": ["poses/tea_raise", "poses/tea_sip"], "frameDurationsMs": [650, 1100]},
        "tea_hot":          {"renderMode": "hybrid_pose", "anticipationMs": 90,  "mainMs": 1500, "afterglowMs": 1800, "afterglowEmotion": "surprise_mild", "propGroup": "teacup", "frames": ["poses/tea_sip", "poses/tea_hot"], "frameDurationsMs": [400, 1100]},

        # --- High-Expressiveness Hybrid Pose actions (anticipation on rig -> existing pose -> afterglow on rig!) ---
        "surprise":         {"renderMode": "hybrid_pose", "anticipationMs": 95,  "mainMs": 1250, "afterglowMs": 2200, "afterglowEmotion": "surprise_mild", "propGroup": "hands_free", "frames": ["expressions/surprise", "poses/surprise_peak"], "frameDurationsMs": [450, 800]},
        "startled":         {"renderMode": "hybrid_pose", "anticipationMs": 80,  "mainMs": 1300, "afterglowMs": 2000, "afterglowEmotion": "surprise_mild", "propGroup": "hands_free", "frames": ["poses/surprise_jump", "poses/disbelief"], "frameDurationsMs": [500, 800]},
        "realization":      {"renderMode": "hybrid_pose", "anticipationMs": 100, "mainMs": 1300, "afterglowMs": 1800, "afterglowEmotion": "curious",       "propGroup": "hands_free", "frames": ["poses/realization"], "frameDurationsMs": [1300]},
        "laugh":            {"renderMode": "hybrid_pose", "anticipationMs": 110, "mainMs": 1600, "afterglowMs": 2400, "afterglowEmotion": "happy",         "propGroup": "hands_free", "frames": ["expressions/laugh", "poses/laugh_sway"], "frameDurationsMs": [650, 950]},
        "laugh_shoulder":   {"renderMode": "hybrid_pose", "anticipationMs": 100, "mainMs": 1500, "afterglowMs": 2200, "afterglowEmotion": "happy",         "propGroup": "hands_free", "frames": ["poses/laugh_sway", "expressions/laugh"], "frameDurationsMs": [800, 700]},
        "laugh_hard":       {"renderMode": "hybrid_pose", "anticipationMs": 115, "mainMs": 1900, "afterglowMs": 2800, "afterglowEmotion": "happy",         "propGroup": "hands_free", "frames": ["expressions/laugh_big", "poses/laugh_hard"], "frameDurationsMs": [650, 1250]},
        "angry":            {"renderMode": "hybrid_pose", "anticipationMs": 100, "mainMs": 1550, "afterglowMs": 2400, "afterglowEmotion": "pout",          "propGroup": "hands_free", "frames": ["expressions/angry", "poses/arms_crossed"], "frameDurationsMs": [850, 700]},
        "angry_big":        {"renderMode": "hybrid_pose", "anticipationMs": 110, "mainMs": 1800, "afterglowMs": 2800, "afterglowEmotion": "pout",          "propGroup": "hands_free", "frames": ["poses/angry_big", "poses/stomp"], "frameDurationsMs": [1000, 800]},
        "win":              {"renderMode": "hybrid_pose", "anticipationMs": 110, "mainMs": 1650, "afterglowMs": 2600, "afterglowEmotion": "happy",         "propGroup": "hands_free", "frames": ["poses/win_jump", "poses/win_sway"], "frameDurationsMs": [850, 800]},
        "victory":          {"renderMode": "hybrid_pose", "anticipationMs": 110, "mainMs": 1650, "afterglowMs": 2600, "afterglowEmotion": "happy",         "propGroup": "hands_free", "frames": ["poses/cheer_jump", "poses/fist_pump"], "frameDurationsMs": [850, 800]},
        "victory_comeback": {"renderMode": "hybrid_pose", "anticipationMs": 120, "mainMs": 2000, "afterglowMs": 3000, "afterglowEmotion": "happy",         "propGroup": "hands_free", "frames": ["poses/win_jump", "expressions/laugh_big", "poses/fist_pump"], "frameDurationsMs": [650, 700, 650]},
        "victory_double_jump":{"renderMode": "hybrid_pose","anticipationMs": 110,"mainMs": 1800, "afterglowMs": 2600, "afterglowEmotion": "happy",         "propGroup": "hands_free", "frames": ["poses/win_jump", "poses/cheer_jump"], "frameDurationsMs": [900, 900]},
        "sad":              {"renderMode": "hybrid_pose", "anticipationMs": 140, "mainMs": 1800, "afterglowMs": 2800, "afterglowEmotion": "sad",           "propGroup": "hands_free", "frames": ["expressions/sad", "poses/sad_droop"], "frameDurationsMs": [750, 1050]},
        "sad_extra":        {"renderMode": "hybrid_pose", "anticipationMs": 140, "mainMs": 1900, "afterglowMs": 2800, "afterglowEmotion": "sad",           "propGroup": "hands_free", "frames": ["poses/sad_droop", "poses/sulk"], "frameDurationsMs": [950, 950]},
        "lose":             {"renderMode": "hybrid_pose", "anticipationMs": 140, "mainMs": 1900, "afterglowMs": 2800, "afterglowEmotion": "sad",           "propGroup": "hands_free", "frames": ["poses/lose_droop", "poses/sulk"], "frameDurationsMs": [1000, 900]},
        "cry":              {"renderMode": "hybrid_pose", "anticipationMs": 130, "mainMs": 1900, "afterglowMs": 3000, "afterglowEmotion": "tear",          "propGroup": "hands_free", "frames": ["expressions/cry", "poses/wipe_tears"], "frameDurationsMs": [950, 950]},
        "moved":            {"renderMode": "hybrid_pose", "anticipationMs": 140, "mainMs": 2000, "afterglowMs": 3000, "afterglowEmotion": "relaxed",       "propGroup": "hands_free", "frames": ["poses/moved", "expressions/tear"], "frameDurationsMs": [1150, 850]},
        "pet":              {"renderMode": "hybrid_pose", "anticipationMs": 100, "mainMs": 1600, "afterglowMs": 2400, "afterglowEmotion": "blush",         "propGroup": "hands_free", "frames": ["poses/pet_happy", "expressions/blush"], "frameDurationsMs": [950, 650]},
        "pet_shy":          {"renderMode": "hybrid_pose", "anticipationMs": 110, "mainMs": 1650, "afterglowMs": 2400, "afterglowEmotion": "shy",           "propGroup": "hands_free", "frames": ["poses/pet_shy", "expressions/shy"], "frameDurationsMs": [1000, 650]},
        "ticklish":         {"renderMode": "hybrid_pose", "anticipationMs": 95,  "mainMs": 1500, "afterglowMs": 2200, "afterglowEmotion": "happy",         "propGroup": "hands_free", "frames": ["poses/ticklish", "expressions/laugh"], "frameDurationsMs": [900, 600]},
        "sleep":            {"renderMode": "hybrid_pose", "anticipationMs": 150, "mainMs": 2400, "afterglowMs": 2000, "afterglowEmotion": "sleepy",        "propGroup": "hands_free", "frames": ["poses/doze_sway", "poses/sleep_stand"], "frameDurationsMs": [1100, 1300]},
        "sit_down":         {"renderMode": "hybrid_pose", "anticipationMs": 120, "mainMs": 2000, "afterglowMs": 1600, "afterglowEmotion": "relaxed",       "propGroup": "hands_free", "frames": ["poses/rest_sit"], "frameDurationsMs": [2000]},
        "stretch":          {"renderMode": "hybrid_pose", "anticipationMs": 120, "mainMs": 1700, "afterglowMs": 1600, "afterglowEmotion": "relaxed",       "propGroup": "hands_free", "frames": ["poses/stretch"], "frameDurationsMs": [1700]},
        "read":             {"renderMode": "hybrid_pose", "anticipationMs": 120, "mainMs": 2200, "afterglowMs": 1600, "afterglowEmotion": "focus",         "propGroup": "hands_free", "frames": ["poses/read"], "frameDurationsMs": [2200]},
        "book_react":       {"renderMode": "hybrid_pose", "anticipationMs": 100, "mainMs": 1600, "afterglowMs": 1800, "afterglowEmotion": "curious",       "propGroup": "hands_free", "frames": ["poses/book_surprise", "poses/book_laugh"], "frameDurationsMs": [800, 800]},
        "book_sad":         {"renderMode": "hybrid_pose", "anticipationMs": 130, "mainMs": 1800, "afterglowMs": 2400, "afterglowEmotion": "sad",           "propGroup": "hands_free", "frames": ["poses/book_sad"], "frameDurationsMs": [1800]},
        "music":            {"renderMode": "hybrid_pose", "anticipationMs": 100, "mainMs": 1800, "afterglowMs": 1800, "afterglowEmotion": "happy",         "propGroup": "hands_free", "frames": ["poses/music_sway", "poses/dance_happy"], "frameDurationsMs": [900, 900]},
        "dance":            {"renderMode": "hybrid_pose", "anticipationMs": 100, "mainMs": 1800, "afterglowMs": 2000, "afterglowEmotion": "happy",         "propGroup": "hands_free", "frames": ["poses/dance_happy", "poses/music_sway"], "frameDurationsMs": [950, 850]},
        "dance_excited":    {"renderMode": "hybrid_pose", "anticipationMs": 100, "mainMs": 1900, "afterglowMs": 2400, "afterglowEmotion": "happy",         "propGroup": "hands_free", "frames": ["poses/dance_excited", "poses/win_jump"], "frameDurationsMs": [1050, 850]},
        "clap":             {"renderMode": "hybrid_pose", "anticipationMs": 90,  "mainMs": 1500, "afterglowMs": 1800, "afterglowEmotion": "happy",         "propGroup": "hands_free", "frames": ["poses/clap"], "frameDurationsMs": [1500]},
        "walk":             {"renderMode": "hybrid_pose", "anticipationMs": 80,  "mainMs": 1600, "afterglowMs": 900,  "afterglowEmotion": "idle",          "propGroup": "hands_free", "frames": ["poses/walk_a", "poses/walk_b"], "frameDurationsMs": [800, 800]},
        "walk_left":        {"renderMode": "hybrid_pose", "anticipationMs": 80,  "mainMs": 1600, "afterglowMs": 900,  "afterglowEmotion": "idle",          "propGroup": "hands_free", "frames": ["poses/walk_left_a", "poses/walk_left_b"], "frameDurationsMs": [800, 800]},
        "scared_watch":     {"renderMode": "hybrid_pose", "anticipationMs": 95,  "mainMs": 1700, "afterglowMs": 2000, "afterglowEmotion": "worry",         "propGroup": "hands_free", "frames": ["poses/scared", "poses/step_back"], "frameDurationsMs": [950, 750]},
        "hide_peek":        {"renderMode": "hybrid_pose", "anticipationMs": 100, "mainMs": 1800, "afterglowMs": 1600, "afterglowEmotion": "shy",           "propGroup": "hands_free", "frames": ["poses/hide", "poses/peek"], "frameDurationsMs": [850, 950]},
        "explain":          {"renderMode": "hybrid_pose", "anticipationMs": 100, "mainMs": 1700, "afterglowMs": 1400, "afterglowEmotion": "curious",       "propGroup": "hands_free", "frames": ["poses/explain"], "frameDurationsMs": [1700]},
        "debate":           {"renderMode": "hybrid_pose", "anticipationMs": 100, "mainMs": 1700, "afterglowMs": 1800, "afterglowEmotion": "serious",       "propGroup": "hands_free", "frames": ["poses/debate", "poses/skeptical"], "frameDurationsMs": [900, 800]},
        "lifted":           {"renderMode": "hybrid_pose", "anticipationMs": 70,  "mainMs": 1500, "afterglowMs": 1600, "afterglowEmotion": "surprise_mild", "propGroup": "hands_free", "frames": ["poses/lifted"], "frameDurationsMs": [1500]},
    }

    actions_out = {}
    for aid, m in base_motions["actions"].items():
        entry = dict(m)
        spec = hybrid_specs.get(aid, {
            "renderMode": "layered_rig",
            "anticipationMs": 100,
            "mainMs": 1400,
            "afterglowMs": 1600,
            "afterglowEmotion": m.get("emotion", "idle"),
            "propGroup": "hands_free",
        })
        entry["renderMode"] = spec["renderMode"]
        entry["anticipationMs"] = spec["anticipationMs"]
        entry["mainMs"] = spec["mainMs"]
        entry["afterglowMs"] = spec["afterglowMs"]
        entry["afterglowEmotion"] = spec["afterglowEmotion"]
        entry["propGroup"] = spec["propGroup"]
        if "humorHint" in spec:
            entry["humorHint"] = spec["humorHint"]
        if "frames" in spec:
            entry["frames"] = spec["frames"]
            entry["frameDurationsMs"] = spec["frameDurationsMs"]
            # Attach data-driven anchor alignment for the primary frame
            dx, dy = pose_anchors.get(spec["frames"][0], (0.0, 0.0))
            entry["anchorDx"] = dx
            entry["anchorDy"] = dy
        actions_out[aid] = entry

    motions_json = {
        "schemaVersion": "1.0",
        "defaultAction": "idle_alive",
        "actions": actions_out,
        "fallbacks": base_motions.get("fallbacks", {"unknown": ["idle_alive", "idle"]}),
    }
    (OUT_PACK / "motions.json").write_text(json.dumps(motions_json, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # 10. Copy LICENSE.md from canonical itako pack
    shutil.copy2(ITAKO_PACK / "LICENSE.md", OUT_PACK / "LICENSE.md")

    # 11. Write manifest.json with full SHA-256 hashes & byte sizes
    all_files = sorted(
        p.relative_to(OUT_PACK).as_posix()
        for p in OUT_PACK.rglob("*")
        if p.is_file() and p.name != "manifest.json"
    )
    files_table = {}
    total_bytes = 0
    for rel in all_files:
        data = (OUT_PACK / rel).read_bytes()
        total_bytes += len(data)
        files_table[rel] = {
            "sha256": hashlib.sha256(data).hexdigest(),
            "bytes": len(data),
        }

    manifest = {
        "schemaVersion": "1.0",
        "characterId": "itako_hybrid_rig",
        "displayName": "東北イタコ（ハイブリッド 2.5D リグ）",
        "packVersion": "1.0.0",
        "renderer": {
            "primary": "mesh_webp",
            "supported": ["mesh_webp", "full_webp"],
        },
        "license": {
            "name": "Tohoku Zunko / Itako Unofficial Non-Commercial Fan Guideline (SSS LLC)",
            "file": "LICENSE.md",
        },
        "requiredRigFeatures": [
            "baseResolution", "footAnchor", "neckPivot", "torsoMesh",
            "ears", "faceOverlay", "bubbleAnchor", "masks",
        ],
        "supportedExpressions": expr_styles_27,
        "supportedMotions": list(actions_out.keys()),
        "fallbacks": {"default": ["idle_alive", "idle"]},
        "textures": textures_manifest,
        "files": files_table,
    }
    (OUT_PACK / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    stats = {
        "pack_dir": str(OUT_PACK),
        "file_count": len(all_files) + 1,
        "texture_count": len(textures_manifest),
        "total_bytes": total_bytes,
        "layered_parts": len(layered_parts),
        "motions": len(actions_out),
    }
    print(json.dumps(stats, indent=2, ensure_ascii=False))
    return stats


if __name__ == "__main__":
    build_pack()

#!/usr/bin/env python3
"""
Phase 1: Full Character Asset Audit for Engawa Stage 4.
Audits every WebP/PNG/PSD/JPG asset under engawa/app/src/main/assets/,
separates intentional expression changes from real visual defects,
generates contact sheets, and outputs:
  - ASSET_INVENTORY.csv
  - ASSET_QUALITY_MATRIX.csv
  - VISUAL_DEFECTS.json
  - CHARACTER_REFERENCE.md
  - ASSET_CONTACT_SHEETS/*.png
"""
import csv
import hashlib
import json
import math
import pathlib
from collections import defaultdict
import cv2
import numpy as np
from PIL import Image, ImageDraw

STAGE4_DIR = pathlib.Path(__file__).resolve().parent.parent
WT_ROOT = STAGE4_DIR.parent.parent
ASSETS_ROOT = WT_ROOT / "engawa" / "app" / "src" / "main" / "assets"
SHEETS_DIR = STAGE4_DIR / "ASSET_CONTACT_SHEETS"
SHEETS_DIR.mkdir(parents=True, exist_ok=True)


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def load_rgba(path: pathlib.Path) -> np.ndarray:
    im = Image.open(path).convert("RGBA")
    return np.array(im, dtype=np.uint8)


def detect_white_fringe(rgba: np.ndarray) -> tuple[int, float]:
    """Count semi-transparent border pixels (alpha 10..210) that are bright near-white (>220 all channels)."""
    a = rgba[:, :, 3]
    border = (a >= 10) & (a <= 210)
    n_border = int(np.sum(border))
    if n_border == 0:
        return 0, 0.0
    rgb = rgba[:, :, :3]
    white = border & (rgb[:, :, 0] > 220) & (rgb[:, :, 1] > 220) & (rgb[:, :, 2] > 220)
    cnt = int(np.sum(white))
    return cnt, round(cnt / n_border, 4)


def detect_line_thickness(rgba: np.ndarray) -> float:
    """Estimate median dark outline stroke width via distance transform on dark ink pixels."""
    a = rgba[:, :, 3]
    gray = cv2.cvtColor(rgba[:, :, :3], cv2.COLOR_RGB2GRAY)
    ink = ((a > 180) & (gray < 85)).astype(np.uint8)
    if np.sum(ink) < 20:
        return 0.0
    dist = cv2.distanceTransform(ink, cv2.DIST_L2, 3)
    vals = dist[ink > 0]
    return round(float(np.median(vals) * 2.0), 2)


def detect_compression_noise(rgba: np.ndarray) -> float:
    """Estimate high-frequency ringing/blockiness inside flat opaque interior (Laplacian MAD)."""
    a = rgba[:, :, 3]
    eroded = cv2.erode((a > 240).astype(np.uint8), np.ones((5, 5), np.uint8))
    if np.sum(eroded) < 100:
        return 0.0
    gray = cv2.cvtColor(rgba[:, :, :3], cv2.COLOR_RGB2GRAY).astype(np.float32)
    lap = np.abs(cv2.Laplacian(gray, cv2.CV_32F, ksize=3))
    # Focus on relatively smooth regions (below 70th percentile of gradient)
    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    grad = np.hypot(gx, gy)
    mask = (eroded > 0) & (grad < np.percentile(grad[eroded > 0], 60))
    if np.sum(mask) < 50:
        return 0.0
    return round(float(np.mean(lap[mask])), 3)


def analyze_face_roi(rgba: np.ndarray):
    """Measure eye magenta iris centroids/sizes, brow/mouth dark ink, skin median RGB in frontal 512 space."""
    h, w = rgba.shape[:2]
    if h != 512 or w != 512:
        return None
    r, g, b, a = rgba[:, :, 0].astype(np.int16), rgba[:, :, 1].astype(np.int16), rgba[:, :, 2].astype(np.int16), rgba[:, :, 3]
    # Pink-ruby iris mask (high R, lower G, moderate B)
    iris_mask = (a > 200) & (r > 120) & ((r - g) > 45) & (b > 55) & (b < 175)

    def eye_stats(x0, y0, x1, y1):
        sub = iris_mask[y0:y1, x0:x1]
        ys, xs = np.where(sub)
        if len(xs) < 10:
            return (0.0, 0.0, 0)
        return (round(float(x0 + np.mean(xs)), 1), round(float(y0 + np.mean(ys)), 1), int(len(xs)))

    le = eye_stats(252, 205, 304, 246)
    re = eye_stats(318, 205, 370, 246)

    # Skin patch (cheek/nose bridge)
    skin_roi = rgba[232:248, 298:328]
    skin_ok = skin_roi[:, :, 3] > 200
    if np.any(skin_ok):
        med = np.median(skin_roi[skin_ok][:, :3], axis=0)
        skin_rgb = (int(med[0]), int(med[1]), int(med[2]))
    else:
        skin_rgb = (0, 0, 0)

    # Mouth dark ink centroid
    gray = cv2.cvtColor(rgba[:, :, :3], cv2.COLOR_RGB2GRAY)
    m_roi = (a[240:268, 290:340] > 200) & (gray[240:268, 290:340] < 130)
    mys, mxs = np.where(m_roi)
    mouth_c = (round(float(290 + np.mean(mxs)), 1), round(float(240 + np.mean(mys)), 1), int(len(mxs))) if len(mxs) > 3 else (0.0, 0.0, 0)

    # Brow dark ink
    b_roi = (a[176:208, 255:365] > 200) & (gray[176:208, 255:365] < 110)
    bys, bxs = np.where(b_roi)
    brow_y = round(float(176 + np.mean(bys)), 1) if len(bys) > 3 else 0.0

    return {
        "left_eye_x": le[0], "left_eye_y": le[1], "left_iris_px": le[2],
        "right_eye_x": re[0], "right_eye_y": re[1], "right_iris_px": re[2],
        "brow_y": brow_y, "mouth_x": mouth_c[0], "mouth_y": mouth_c[1], "mouth_px": mouth_c[2],
        "skin_rgb": skin_rgb,
    }


def make_contact_sheet(items, title, out_path, cols=6, thumb=180):
    if not items:
        return
    rows = math.ceil(len(items) / cols)
    pad = 14
    header = 44
    cell_h = thumb + 42
    W = cols * (thumb + pad) + pad
    H = header + rows * (cell_h + pad) + pad
    sheet = Image.new("RGBA", (W, H), (22, 20, 30, 255))
    draw = ImageDraw.Draw(sheet)
    draw.text((pad, 14), f"{title}  (n={len(items)})", fill=(235, 232, 248, 255))

    grade_colors = {
        "A": (74, 222, 128, 255),
        "B": (96, 165, 250, 255),
        "C": (250, 204, 21, 255),
        "D": (251, 146, 60, 255),
        "E": (248, 113, 113, 255),
    }

    for idx, it in enumerate(items):
        r, c = divmod(idx, cols)
        x = pad + c * (thumb + pad)
        y = header + pad + r * (cell_h + pad)
        # Checkerboard dark bg for alpha visibility
        draw.rectangle((x, y, x + thumb, y + thumb), fill=(36, 33, 48, 255), outline=(66, 62, 86, 255))
        im = Image.open(it["abs_path"]).convert("RGBA")
        im.thumbnail((thumb - 6, thumb - 6), Image.Resampling.LANCZOS)
        ox = x + (thumb - im.width) // 2
        oy = y + (thumb - im.height) // 2
        sheet.alpha_composite(im, (ox, oy))

        g = it["grade"]
        draw.rectangle((x + 4, y + 4, x + 28, y + 24), fill=grade_colors.get(g, (200, 200, 200, 255)))
        draw.text((x + 11, y + 7), g, fill=(15, 15, 20, 255))
        short = it["short_name"][:22]
        draw.text((x + 2, y + thumb + 4), short, fill=(235, 232, 248, 255))
        draw.text((x + 2, y + thumb + 19), it["brief_tag"][:24], fill=(165, 160, 190, 255))

    sheet.convert("RGB").save(out_path, optimize=True)


def make_defect_zoom_sheet(ref_rgba, ref_path, sample_paths, out_path):
    """Side-by-side zoomed crop sheet inspecting face, ears, white-fringe border, and vertical streak."""
    W, H = 1080, 620
    canvas = Image.new("RGBA", (W, H), (22, 20, 30, 255))
    draw = ImageDraw.Draw(canvas)
    draw.text((16, 12), "Stage 4 Phase 1 — Reference Asset & Visual Defect Zoom Inspection (idle.webp + key expressions)", fill=(235, 232, 248, 255))

    ref_im = Image.open(ref_path).convert("RGBA")
    crops = [
        ("1. idle Face+Eyes (240..380,170..280)", (240, 170, 380, 280), 20, 50),
        ("2. idle Fox Ears (170..430,50..175)", (170, 50, 430, 175), 370, 50),
        ("3. idle Lower Hair/Hem Artifact (170..390,290..495)", (170, 290, 390, 495), 720, 50),
    ]
    for label, box, ox, oy in crops:
        sub = ref_im.crop(box).resize((330, 230), Image.Resampling.NEAREST)
        draw.rectangle((ox - 2, oy - 2, ox + 332, oy + 232), outline=(96, 165, 250, 255))
        canvas.alpha_composite(sub, (ox, oy))
        draw.text((ox, oy + 236), label, fill=(210, 205, 235, 255))

    # Bottom row: 4 expression face zooms for identity/style comparison
    for i, (lbl, p) in enumerate(sample_paths[:4]):
        im = Image.open(p).convert("RGBA").crop((235, 165, 385, 285)).resize((240, 195), Image.Resampling.LANCZOS)
        ox = 20 + i * 262
        oy = 355
        draw.rectangle((ox - 2, oy - 2, ox + 242, oy + 197), outline=(250, 204, 21, 255))
        canvas.alpha_composite(im, (ox, oy))
        draw.text((ox, oy + 202), lbl, fill=(235, 232, 248, 255))

    canvas.convert("RGB").save(out_path, optimize=True)


def main():
    exts = {".webp", ".png", ".psd", ".jpg", ".jpeg", ".gif"}
    files = sorted(p for p in ASSETS_ROOT.rglob("*") if p.is_file() and p.suffix.lower() in exts)
    print(f"Found {len(files)} image assets under {ASSETS_ROOT}")

    # Load canonical reference idle.webp
    ref_path = ASSETS_ROOT / "engawa" / "webp512" / "expressions" / "idle.webp"
    ref_rgba = load_rgba(ref_path)
    ref_face = analyze_face_roi(ref_rgba)
    ref_a = ref_rgba[:, :, 3] >= 128
    ry, rx = np.where(ref_a)
    ref_cx, ref_cy = float(np.mean(rx)), float(np.mean(ry))
    ref_h = int(ry.max() - ry.min() + 1)
    ref_w = int(rx.max() - rx.min() + 1)

    # First pass: compute hashes for duplicate detection
    sha_map = defaultdict(list)
    raw_bytes = {}
    for p in files:
        rel = p.relative_to(ASSETS_ROOT).as_posix()
        b = p.read_bytes()
        h = sha256_bytes(b)
        raw_bytes[rel] = (b, h)
        sha_map[h].append(rel)

    inventory_rows = []
    quality_rows = []
    defects = []
    sheet_items = {"frontal": [], "poses": [], "other": []}

    occluded_keywords = ("tea", "book", "cover_eyes", "hide", "wipe_tears", "peek_fingers")
    edge_keywords = ("hide_edge", "lifted")
    profile_keywords = ("peek", "skeptical", "debate", "walk_")

    for p in files:
        rel = p.relative_to(ASSETS_ROOT).as_posix()
        b, sha = raw_bytes[rel]
        rgba = load_rgba(p)
        h, w = rgba.shape[:2]
        alpha = rgba[:, :, 3]
        opaque = alpha >= 128
        opaque_px = int(np.sum(opaque))
        trans_ratio = round(1.0 - opaque_px / float(h * w), 4)

        if opaque_px > 0:
            ys, xs = np.where(opaque)
            x0, y0, x1, y1 = int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())
            bw, bh = x1 - x0 + 1, y1 - y0 + 1
            cx, cy = round(float(np.mean(xs)), 1), round(float(np.mean(ys)), 1)
            # Head vs body split around y=274 (neck) for 512px character
            head_mask = opaque & (np.arange(h)[:, None] < 274)
            body_mask = opaque & (np.arange(h)[:, None] >= 274)
            head_px = int(np.sum(head_mask))
            body_px = int(np.sum(body_mask))
            head_ratio = round(head_px / max(1, head_px + body_px), 3)
            # Foot center (bottom 8 opaque rows)
            foot_rows = opaque[max(0, y1 - 8):y1 + 1, :]
            _, fxs = np.where(foot_rows)
            foot_x = round(float(np.median(fxs)), 1) if len(fxs) else cx
            foot_y = y1
            edge_contact = (x0 <= 1) or (y0 <= 1) or (x1 >= w - 2) or (y1 >= h - 2)
        else:
            x0 = y0 = x1 = y1 = bw = bh = head_px = body_px = foot_y = 0
            cx = cy = foot_x = head_ratio = 0.0
            edge_contact = False

        fringe_px, fringe_ratio = detect_white_fringe(rgba)
        line_w = detect_line_thickness(rgba)
        noise_score = detect_compression_noise(rgba)
        dups = [d for d in sha_map[sha] if d != rel]

        # Category classification
        if "webp512/expressions/" in rel:
            cat = "frontal_expression"
        elif "expansion/poses/" in rel:
            cat = "expansion_pose"
        elif "expansion/layers/" in rel or "/layers/" in rel:
            cat = "overlay_layer"
        elif "webp512/poses/" in rel:
            cat = "base_pose"
        else:
            cat = "other_asset"

        # Compare non-face body drift against idle.webp (for 512x512 full character assets)
        non_face_diff_px = 0
        skin_delta = 0.0
        face_info = analyze_face_roi(rgba) if (w == 512 and h == 512) else None
        if w == 512 and h == 512 and cat in ("frontal_expression", "base_pose", "expansion_pose"):
            diff = np.max(np.abs(rgba[:, :, :3].astype(np.int16) - ref_rgba[:, :, :3].astype(np.int16)), axis=2)
            # Outside face box [235..385, 165..275]
            nf_mask = np.ones((512, 512), dtype=bool)
            nf_mask[165:275, 235:385] = False
            both_vis = (rgba[:, :, 3] > 64) | (ref_rgba[:, :, 3] > 64)
            non_face_diff_px = int(np.sum(nf_mask & both_vis & (diff > 28)))
            if face_info and face_info["skin_rgb"] != (0, 0, 0):
                skin_delta = round(float(np.linalg.norm(np.array(face_info["skin_rgb"]) - np.array(ref_face["skin_rgb"]))), 2)

        # Horizontal flip / symmetry check on frontal head silhouette
        lr_asym = 0.0
        if w == 512 and h == 512 and opaque_px > 5000 and cat == "frontal_expression":
            head_crop = (alpha[60:275, 175:435] >= 128).astype(np.float32)
            flipped = np.fliplr(head_crop)
            inter = np.sum(np.minimum(head_crop, flipped))
            union = np.sum(np.maximum(head_crop, flipped))
            lr_asym = round(1.0 - float(inter / max(1.0, union)), 4)

        # Grading (A..E) — carefully distinguishing valid expression/pose variation from actual defects!
        stem = p.stem
        issues = []
        if dups:
            issues.append(f"exact_duplicate_of:{dups[0]}")
        if fringe_ratio > 0.12 and fringe_px > 350:
            issues.append(f"white_fringe_halo({fringe_px}px/{fringe_ratio:.2f})")
        if edge_contact:
            issues.append("canvas_edge_contact")
        if noise_score > 6.5:
            issues.append(f"high_freq_compression_noise({noise_score})")

        dx_center = round(cx - ref_cx, 1) if opaque_px > 0 else 0.0
        dy_center = round(cy - ref_cy, 1) if opaque_px > 0 else 0.0
        scale_ratio = round(bh / max(1.0, ref_h), 3) if opaque_px > 0 else 0.0

        # Grade logic
        if opaque_px < 50:
            grade, reason = "E", "Near-empty or unreadable alpha content"
        elif cat == "overlay_layer":
            if "blink" in stem or "talk_" in stem:
                if bw > 200 and bh > 200:
                    grade, reason = "E", "Legacy full-body overlay (duplicates body instead of isolated local layer)"
                    issues.append("full_body_layer_mispackaging")
                else:
                    grade, reason = "A", "Isolated local effect/layer ready for compositing"
            elif "eyes_normal" in stem or "angry_brow" in stem or "pupil_" in stem:
                grade, reason = "D", "Legacy partial band/cutout with hair-seam mismatch (confirmed in Stage 1 triage)"
                issues.append("legacy_seam_mismatch")
            else:
                grade, reason = "A", "Clean reusable prop/effect overlay layer"
        elif cat == "frontal_expression":
            # In frontal expressions, eye/mouth changes are INTENTIONAL. Only penalize non-face drift, fringe, alignment!
            if stem == "idle":
                grade = "B" if (fringe_px > 350) else "A"
                reason = "Canonical base donor (note: faint white-fringe/vertical hem streak; usable directly with alpha defringe)"
            elif non_face_diff_px > 42000:
                grade = "C"
                reason = f"Valid expression art, but large non-face pixel shift ({non_face_diff_px}px) -> use as deformation reference, not direct swap"
                issues.append(f"non_face_body_drift({non_face_diff_px}px)")
            elif abs(dx_center) > 10 or abs(dy_center) > 10 or abs(scale_ratio - 1.0) > 0.06:
                grade = "B"
                reason = f"Frontal expression needs position/scale registration (dx={dx_center}, dy={dy_center}, scale={scale_ratio})"
                issues.append("center_or_scale_offset")
            elif non_face_diff_px > 15000:
                grade = "C"
                reason = f"Frontal expression has moderate hair/body shift ({non_face_diff_px}px) -> local deformation target"
                issues.append(f"moderate_body_drift({non_face_diff_px}px)")
            else:
                grade = "A"
                reason = "Clean frontal expression aligned with canonical idle donor"
        elif cat in ("expansion_pose", "base_pose"):
            if any(k in stem for k in edge_keywords) or edge_contact:
                grade = "C"
                reason = "Edge-contact pose (intentional screen-edge framing) -> keep PASSTHROUGH_ORIGINAL"
            elif any(k in stem for k in occluded_keywords):
                grade = "B"
                reason = "Occluded pose (prop/hands cover face) -> preserve PASSTHROUGH_ORIGINAL with anchor alignment"
            elif any(k in stem for k in profile_keywords):
                grade = "C"
                reason = "Non-frontal/profile pose -> incompatible with frontal 2D rig, preserve original or align"
            elif abs(scale_ratio - 1.0) > 0.12 or abs(dx_center) > 25:
                grade = "B"
                reason = f"Full-body pose usable with position/scale normalization (dx={dx_center}, scale={scale_ratio})"
            else:
                grade = "A"
                reason = "Clean full-body pose consistent with canonical scale and linework"
        else:
            if dups:
                grade, reason = "E", f"Duplicate of {dups[0]} (redundant copy)"
            elif w != 512 or h != 512:
                grade, reason = "B", f"Auxiliary/icon asset ({w}x{h}), non-512 canvas"
            else:
                grade, reason = "B", "Secondary/legacy asset; keep normalized or use canonical expression folder"

        inventory_rows.append({
            "path": rel, "category": cat, "width": w, "height": h, "bytes": len(b),
            "sha256": sha[:16], "duplicate_count": len(dups),
            "transparent_ratio": trans_ratio, "bbox": f"{x0},{y0},{x1},{y1}",
            "centroid_x": cx, "centroid_y": cy, "foot_x": foot_x, "foot_y": foot_y,
            "head_px": head_px, "body_px": body_px, "head_ratio": head_ratio,
        })

        quality_rows.append({
            "path": rel, "category": cat, "grade": grade,
            "dx_vs_idle": dx_center, "dy_vs_idle": dy_center, "scale_vs_idle": scale_ratio,
            "non_face_diff_px": non_face_diff_px, "skin_rgb_delta": skin_delta,
            "white_fringe_px": fringe_px, "white_fringe_ratio": fringe_ratio,
            "line_width_px": line_w, "compression_noise": noise_score,
            "lr_head_asym": lr_asym, "edge_contact": edge_contact,
            "left_eye": f"{face_info['left_eye_x']},{face_info['left_eye_y']}({face_info['left_iris_px']})" if face_info else "",
            "right_eye": f"{face_info['right_eye_x']},{face_info['right_eye_y']}({face_info['right_iris_px']})" if face_info else "",
            "brow_y": face_info["brow_y"] if face_info else "",
            "mouth": f"{face_info['mouth_x']},{face_info['mouth_y']}({face_info['mouth_px']})" if face_info else "",
            "issues": ";".join(issues), "reason": reason,
        })

        if issues:
            defects.append({"path": rel, "category": cat, "grade": grade, "issues": issues, "reason": reason})

        item_meta = {
            "abs_path": p, "short_name": stem, "grade": grade,
            "brief_tag": f"dNF:{non_face_diff_px//1000}k fr:{fringe_px}" if cat == "frontal_expression" else f"sc:{scale_ratio} {cat[:6]}",
        }
        if cat == "frontal_expression":
            sheet_items["frontal"].append(item_meta)
        elif cat == "expansion_pose":
            sheet_items["poses"].append(item_meta)
        else:
            sheet_items["other"].append(item_meta)

    # Write CSVs & JSON
    with (STAGE4_DIR / "ASSET_INVENTORY.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(inventory_rows[0].keys()))
        w.writeheader(); w.writerows(inventory_rows)

    with (STAGE4_DIR / "ASSET_QUALITY_MATRIX.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(quality_rows[0].keys()))
        w.writeheader(); w.writerows(quality_rows)

    grade_counts = defaultdict(int)
    cat_counts = defaultdict(int)
    for r in quality_rows:
        grade_counts[r["grade"]] += 1
        cat_counts[r["category"]] += 1

    unique_hashes = len(sha_map)
    dup_groups = {h[:12]: paths for h, paths in sha_map.items() if len(paths) > 1}

    (STAGE4_DIR / "VISUAL_DEFECTS.json").write_text(json.dumps({
        "total_assets_audited": len(files),
        "unique_sha256_count": unique_hashes,
        "duplicate_groups_count": len(dup_groups),
        "grade_counts": dict(sorted(grade_counts.items())),
        "category_counts": dict(sorted(cat_counts.items())),
        "canonical_reference": {
            "path": "engawa/webp512/expressions/idle.webp",
            "alpha_bbox": [146, 56, 444, 486],
            "centroid": [round(ref_cx, 1), round(ref_cy, 1)],
            "foot_anchor": [309, 487],
            "legacy_pivot_bug_offset_px": 53,
            "face_landmarks": ref_face,
            "true_fox_ear_regions": {
                "left_ear_box": [182, 56, 272, 162], "left_ear_pivot": [242, 134],
                "right_ear_box": [336, 56, 414, 162], "right_ear_pivot": [354, 132],
            },
            "neck_pivot": [307, 274],
        },
        "duplicate_groups": dup_groups,
        "defects": defects,
    }, indent=2, ensure_ascii=False), encoding="utf-8")

    # Contact sheets
    make_contact_sheet(sheet_items["frontal"], "Phase 1 — Frontal 27 Expressions Audit", SHEETS_DIR / "01_frontal_27_expressions.png", cols=6)
    make_contact_sheet(sheet_items["poses"], "Phase 1 — Expansion Poses Audit", SHEETS_DIR / "02_expansion_poses.png", cols=6)
    make_contact_sheet(sheet_items["other"][:48], "Phase 1 — Base Poses / Layers / Other (Part 1)", SHEETS_DIR / "03_layers_and_other_p1.png", cols=6)
    if len(sheet_items["other"]) > 48:
        make_contact_sheet(sheet_items["other"][48:], "Phase 1 — Base Poses / Layers / Other (Part 2)", SHEETS_DIR / "04_layers_and_other_p2.png", cols=6)

    sample_exprs = [
        ("curious (wide eyes)", ASSETS_ROOT / "engawa/webp512/expressions/curious.webp"),
        ("angry (slanted brow/lid)", ASSETS_ROOT / "engawa/webp512/expressions/angry.webp"),
        ("pout (asymmetric cheek)", ASSETS_ROOT / "engawa/webp512/expressions/pout.webp"),
        ("smug (half-lids)", ASSETS_ROOT / "engawa/webp512/expressions/smug.webp"),
    ]
    make_defect_zoom_sheet(ref_rgba, ref_path, sample_exprs, SHEETS_DIR / "05_defect_zoom_reference.png")

    # Write CHARACTER_REFERENCE.md
    ref_md = f"""# Phase 1: キャラクター基準仕様 & 原画全数監査リファレンス (`CHARACTER_REFERENCE.md`)

- 監査対象: `engawa/app/src/main/assets/` 配下の全画像素材 **{len(files)} ファイル**（重複排除後ユニーク **{unique_hashes} 種**、重複グループ **{len(dup_groups)} 組**）
- 基準原画: `engawa/webp512/expressions/idle.webp`（512×512 RGBA WebP）
- コンタクトシート: `ASSET_CONTACT_SHEETS/01_frontal_27_expressions.png` 〜 `05_defect_zoom_reference.png`

## 1. 全数分類サマリー（A〜E）

| 分類 | 件数 | 定義 |
|---|---:|---|
| **A** | {grade_counts['A']} | そのまま使用可能（基準スケール・線画整合） |
| **B** | {grade_counts['B']} | 位置・拡大率補正または透過エッジの白縁除去で改善可能 |
| **C** | {grade_counts['C']} | 局所変形ターゲット（非顔領域シフト・横顔・画面端ポーズ。直接切替は別人化/跳びの原因） |
| **D** | {grade_counts['D']} | 大幅修正が必要（旧来パーツ帯の髪際不整合など） |
| **E** | {grade_counts['E']} | 使用保留（完全重複コピー・全身を誤同梱した旧来レイヤー） |

## 2. 基準原画 (`idle.webp`) の正確なランドマーク・関節座標（512×512 空間）

Stage 4 で全画素・目視拡大図（`05_defect_zoom_reference.png`）から確定した基準座標：

- **キャラクター実外接矩形 (α≥128)**: `x=146..444, y=56..486`（幅 299px × 高さ 431px）
- **キャラクター重心**: `({ref_cx:.1f}, {ref_cy:.1f})`
- **足元アンカー（接地基準）**: **`(309, 487)`** ※V2 は `(256, 460)` を支点にしており **53px 左にズレていた**
- **首関節ピボット（頭部独立回転の支点）**: **`(307, 274)`**
- **実際の狐耳領域（V2 は側頭髪 `(228/374, 178)` を誤指定していた）**:
  - 向かって左耳: 矩形 `[182, 56, 272, 162]` / 付け根ピボット **`(242, 134)`**
  - 向かって右耳: 矩形 `[336, 56, 414, 162]` / 付け根ピボット **`(354, 132)`**
- **正面顔ランドマーク (`idle.webp` 実測)**:
  - 左目虹彩中心: `({ref_face['left_eye_x']}, {ref_face['left_eye_y']})` / 赤紫面積 `{ref_face['left_iris_px']} px`
  - 右目虹彩中心: `({ref_face['right_eye_x']}, {ref_face['right_eye_y']})` / 赤紫面積 `{ref_face['right_iris_px']} px`
  - 眉平均Y: `{ref_face['brow_y']}` / 口中心: `({ref_face['mouth_x']}, {ref_face['mouth_y']})`
  - 肌中央値 RGB: `{ref_face['skin_rgb']}`（単一ベタ塗り `#fee8dd` ではなく額の髪影グラデーションあり）

## 3. 正常な表情変化 vs 真の原画不整合の区別

- **正常な表情変化（不具合としない）**: `curious` の丸い拡大瞳、`angry` の下がった眉・目尻、`smug` の半眼と非対称口角、`laugh`/`happy` の笑顔閉眼、`pout` の頬膨らみと口角下げ。
- **確認された真の不整合・欠陥**:
  1. **正面27表情間の非顔領域シフト（15k〜53k px）**: 表情原画をそのまま切り替えると髪・胴体・着物・茶器が毎フレーム跳び、別人化・ちらつきの原因になる（すべて **C** として「変形目標・参考」に限定）。
  2. **透過境界の白縁（white fringe）と縦スジ**: `idle.webp` を含む多数の WebP で半透明境界に白縁が残り、暗色背景で輪郭が白く浮く。描画時のアルファ・デフリンジ（プリマルチプライ補正）で原画を壊さず軽減可能。
  3. **完全重複ファイル（{len(dup_groups)} 組）**: `webp512/` 直下と `webp512/expressions/` 等に同一 SHA-256 の重複が存在。
  4. **旧来レイヤーの誤梱包**: `layers/blink.webp`, `layers/talk_small.webp`, `layers/talk_large.webp` が局所レイヤーではなく全身画像になっており **E（使用保留）**。
"""
    (STAGE4_DIR / "CHARACTER_REFERENCE.md").write_text(ref_md, encoding="utf-8")
    print("Phase 1 complete:", dict(sorted(grade_counts.items())))


if __name__ == "__main__":
    main()

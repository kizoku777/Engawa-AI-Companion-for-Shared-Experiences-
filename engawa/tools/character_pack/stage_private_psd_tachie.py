#!/usr/bin/env python3
"""Generic local-only PSD/ZIP tachie preset staging tool for Engawa (contains ZERO artwork).

Parses a layered PSD v1 (Raw / PackBits, CP932 + UTF-16BE `luni` Unicode names, `lsct`/`lsdk`
folder hierarchy, normal and multiply blending) matching `dev.muse.plus.PsdLayerPack`, renders
the presets defined by a numeric mapping JSON into `<out>/psd_tachie_bundled/`, and optionally
writes a contact-sheet PNG for visual QA outside the git tree.
"""
from __future__ import annotations

import argparse
import json
import struct
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw


def decode_packbits_rows(buf: bytes, offset: int, rows: int, cols: int) -> np.ndarray:
    out = bytearray(rows * cols)
    counts_pos = offset
    data_pos = offset + rows * 2
    buf_len = len(buf)
    for r in range(rows):
        row_bytes = struct.unpack_from(">H", buf, counts_pos + r * 2)[0]
        end = min(buf_len, data_pos + row_bytes)
        dst = r * cols
        dst_end = dst + cols
        while data_pos < end and dst < dst_end:
            n = buf[data_pos]
            data_pos += 1
            if n < 128:
                cnt = n + 1
                copy = min(cnt, end - data_pos, dst_end - dst)
                out[dst : dst + copy] = buf[data_pos : data_pos + copy]
                data_pos += cnt
                dst += copy
            elif n > 128:
                cnt = 257 - n
                if data_pos >= end:
                    break
                val = buf[data_pos]
                data_pos += 1
                fill = min(cnt, dst_end - dst)
                out[dst : dst + fill] = bytes([val]) * fill
                dst += fill
        data_pos = end
    return np.frombuffer(out, dtype=np.uint8).reshape((rows, cols))


def parse_psd(buf: bytes) -> dict:
    if buf[:4] != b"8BPS":
        raise ValueError("Unsupported PSD header (expected 8BPS)")
    ver, _, channels, height, width, depth, color_mode = struct.unpack_from(">H6sHIIHH", buf, 4)
    if ver != 1 or depth != 8 or color_mode != 3 or channels < 3:
        raise ValueError(f"Unsupported PSD format: v{ver} {width}x{height} depth={depth} mode={color_mode} ch={channels}")
    pos = 26
    pos += 4 + struct.unpack_from(">I", buf, pos)[0]  # Color Mode Data
    pos += 4 + struct.unpack_from(">I", buf, pos)[0]  # Image Resources
    lm_len = struct.unpack_from(">I", buf, pos)[0]
    pos += 4
    if lm_len == 0:
        raise ValueError("PSD contains no layers")
    li_len = struct.unpack_from(">I", buf, pos)[0]
    pos += 4
    if li_len <= 0:
        raise ValueError("PSD layer info empty")
    layer_count = abs(struct.unpack_from(">h", buf, pos)[0])
    pos += 2

    layers = []
    for idx in range(layer_count):
        top, left, bottom, right, num_ch = struct.unpack_from(">iiiiH", buf, pos)
        pos += 18
        ch_info = []
        for _ in range(num_ch):
            cid, clen = struct.unpack_from(">hI", buf, pos)
            pos += 6
            ch_info.append((cid, clen))
        pos += 4  # 8BIM
        blend_mode = buf[pos : pos + 4].decode("ascii", errors="replace")
        pos += 4
        opacity, _clipping, flags, _filler = struct.unpack_from(">BBBB", buf, pos)
        pos += 4
        visible = (flags & 2) == 0

        extra_len = struct.unpack_from(">I", buf, pos)[0]
        pos += 4
        extra_end = pos + extra_len
        pos += 4 + struct.unpack_from(">I", buf, pos)[0]  # mask
        pos += 4 + struct.unpack_from(">I", buf, pos)[0]  # blending ranges

        nlen = buf[pos]
        pos += 1
        pname = buf[pos : pos + nlen].decode("cp932", errors="replace")
        pos += nlen + ((4 - ((1 + nlen) % 4)) % 4)

        uname = None
        section_type = 0
        while pos + 12 <= extra_end:
            pos += 4  # 8BIM/8B64
            key = buf[pos : pos + 4].decode("ascii", errors="replace")
            pos += 4
            alen = struct.unpack_from(">I", buf, pos)[0]
            pos += 4
            apos = pos
            if key == "luni" and alen >= 4:
                ulen = struct.unpack_from(">I", buf, pos)[0]
                bc = min(ulen * 2, alen - 4)
                if bc > 0:
                    uname = buf[pos + 4 : pos + 4 + bc].decode("utf-16be", errors="replace").rstrip("\0")
            elif key in ("lsct", "lsdk") and alen >= 4:
                section_type = struct.unpack_from(">I", buf, pos)[0]
            pos = apos + alen + (alen % 2)
        pos = extra_end
        layers.append({
            "idx": idx,
            "name": uname if uname is not None else pname,
            "path": "",
            "left": left,
            "top": top,
            "right": right,
            "bottom": bottom,
            "opacity": opacity,
            "visible": visible,
            "blendMode": blend_mode,
            "sectionType": section_type,
            "isGroup": False,
            "isDivider": False,
            "chInfo": ch_info,
            "channels": {},
        })

    for lyr in layers:
        lw = max(0, lyr["right"] - lyr["left"])
        lh = max(0, lyr["bottom"] - lyr["top"])
        for cid, clen in lyr["chInfo"]:
            if lw > 0 and lh > 0 and clen >= 2 and -1 <= cid <= 2:
                comp = struct.unpack_from(">H", buf, pos)[0]
                if comp == 0:
                    arr = np.frombuffer(buf, dtype=np.uint8, count=lw * lh, offset=pos + 2).reshape((lh, lw)).copy()
                    lyr["channels"][cid] = arr
                elif comp == 1:
                    lyr["channels"][cid] = decode_packbits_rows(buf, pos + 2, lh, lw)
                else:
                    raise ValueError(f"Unsupported compression {comp} on layer {lyr['name']}")
            pos += clen

    stack = []
    for lyr in reversed(layers):
        sect = lyr["sectionType"]
        if sect in (1, 2):
            lyr["isGroup"] = True
            lyr["path"] = "/".join(stack + [lyr["name"]])
            stack.append(lyr["name"])
        elif sect == 3:
            lyr["isDivider"] = True
            lyr["path"] = "/".join(stack)
            if stack:
                stack.pop()
        else:
            lyr["path"] = "/".join(stack + [lyr["name"]])

    by_idx = {l["idx"]: l for l in layers if not l["isGroup"] and not l["isDivider"]}
    by_path = {l["path"]: l for l in layers if not l["isGroup"] and not l["isDivider"]}
    return {"width": width, "height": height, "layers": layers, "by_idx": by_idx, "by_path": by_path}


def composite_over(canvas_f: np.ndarray, lyr: dict | None) -> None:
    """In-place Porter-Duff src-over in float32 [0..1] RGBA matching PsdLayerPack.compositeOver."""
    if lyr is None or not lyr["channels"]:
        return
    ch_h, ch_w = canvas_f.shape[:2]
    r_arr = lyr["channels"].get(0)
    g_arr = lyr["channels"].get(1)
    b_arr = lyr["channels"].get(2)
    a_arr = lyr["channels"].get(-1)
    if r_arr is None or g_arr is None or b_arr is None:
        return
    x0 = max(0, lyr["left"])
    y0 = max(0, lyr["top"])
    x1 = min(ch_w, lyr["right"])
    y1 = min(ch_h, lyr["bottom"])
    if x1 <= x0 or y1 <= y0:
        return
    sy0, sy1 = y0 - lyr["top"], y1 - lyr["top"]
    sx0, sx1 = x0 - lyr["left"], x1 - lyr["left"]
    op = lyr["opacity"] / 255.0
    sr = r_arr[sy0:sy1, sx0:sx1].astype(np.float32) / 255.0
    sg = g_arr[sy0:sy1, sx0:sx1].astype(np.float32) / 255.0
    sb = b_arr[sy0:sy1, sx0:sx1].astype(np.float32) / 255.0
    sa = (a_arr[sy0:sy1, sx0:sx1].astype(np.float32) / 255.0 if a_arr is not None else np.ones_like(sr)) * op
    if float(sa.max()) <= 0.001:
        return
    dst = canvas_f[y0:y1, x0:x1]
    dr, dg, db, da = dst[..., 0], dst[..., 1], dst[..., 2], dst[..., 3]
    oa = sa + da * (1.0 - sa)
    safe_oa = np.maximum(oa, 1e-6)
    if lyr["blendMode"] == "mul ":
        orr = (sr * sa * (1.0 - da) + dr * da * (1.0 - sa) + (sr * dr) * sa * da) / safe_oa
        ogg = (sg * sa * (1.0 - da) + dg * da * (1.0 - sa) + (sg * dg) * sa * da) / safe_oa
        obb = (sb * sa * (1.0 - da) + db * da * (1.0 - sa) + (sb * db) * sa * da) / safe_oa
    else:
        orr = (sr * sa + dr * da * (1.0 - sa)) / safe_oa
        ogg = (sg * sa + dg * da * (1.0 - sa)) / safe_oa
        obb = (sb * sa + db * da * (1.0 - sa)) / safe_oa
    dst[..., 0] = np.where(oa > 1e-6, orr, 0.0)
    dst[..., 1] = np.where(oa > 1e-6, ogg, 0.0)
    dst[..., 2] = np.where(oa > 1e-6, obb, 0.0)
    dst[..., 3] = oa


def measure_foot_pivot(canvas_f: np.ndarray, target_w: int, target_h: int) -> tuple[float, float]:
    h, w = canvas_f.shape[:2]
    mask = canvas_f[..., 3] > (20.0 / 255.0)
    ys, xs = np.where(mask)
    if len(ys) == 0:
        return (target_w * 0.5, target_h * 0.96)
    min_y, max_y = int(ys.min()), int(ys.max())
    band_top = max(min_y, max_y - round((max_y - min_y) * 0.10))
    bmask = mask[band_top : max_y + 1, :]
    _, bxs = np.where(bmask)
    foot_x = float(bxs.mean()) if len(bxs) > 0 else w * 0.5
    return (round(foot_x * (target_w / w), 2), round(max_y * (target_h / h), 2))


def downscale_premul(canvas_f: np.ndarray, target_w: int, target_h: int) -> Image.Image:
    a = canvas_f[..., 3:4]
    premul = np.concatenate([canvas_f[..., :3] * a, a], axis=-1)
    chans = []
    for c in range(4):
        im = Image.fromarray(np.clip(np.round(premul[..., c] * 255.0), 0, 255).astype(np.uint8), mode="L")
        chans.append(np.array(im.resize((target_w, target_h), Image.LANCZOS), dtype=np.float32) / 255.0)
    out_a = chans[3]
    out = np.zeros((target_h, target_w, 4), dtype=np.uint8)
    for c in range(3):
        rgb = np.where(out_a > 1e-4, chans[c] / np.maximum(out_a, 1e-4), 0.0)
        out[..., c] = np.clip(np.round(rgb * 255.0), 0, 255).astype(np.uint8)
    out[..., 3] = np.clip(np.round(out_a * 255.0), 0, 255).astype(np.uint8)
    out[out[..., 3] <= 2] = 0
    return Image.fromarray(out, mode="RGBA")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--zip", dest="zip_path", required=True, type=Path)
    ap.add_argument("--mapping", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path, help="Output root directory (creates psd_tachie_bundled/ inside)")
    ap.add_argument("--qa-sheet", type=Path, default=None)
    ap.add_argument("--target-width", type=int, default=520)
    ap.add_argument("--quality", type=int, default=90)
    args = ap.parse_args()

    mapping = json.loads(args.mapping.read_text(encoding="utf-8"))
    if args.zip_path.suffix.lower() == ".zip":
        with zipfile.ZipFile(args.zip_path) as zf:
            psd_entry = next(i for i in zf.infolist() if i.filename.lower().endswith(".psd"))
            source_name = Path(psd_entry.filename).name
            psd_bytes = zf.read(psd_entry)
    else:
        source_name = args.zip_path.name
        psd_bytes = args.zip_path.read_bytes()

    print(f"Parsing PSD {source_name} ({len(psd_bytes)/1e6:.2f} MB)...")
    doc = parse_psd(psd_bytes)
    w, h = doc["width"], doc["height"]
    target_w = args.target_width
    target_h = max(1, round(h * target_w / w))
    print(f"PSD size: {w}x{h} -> target WebP: {target_w}x{target_h}, layers: {len(doc['layers'])}")

    folders = mapping["folders"]
    base_idx = mapping.get("body_base_layer_index", -1)
    base_lyr = doc["by_idx"].get(base_idx) or doc["by_path"].get(f"{folders['body']}/2")
    if base_lyr is None:
        raise RuntimeError("Base body layer not found in PSD")

    base_canvas = np.zeros((h, w, 4), dtype=np.float32)
    composite_over(base_canvas, base_lyr)
    pivot_x, pivot_y = measure_foot_pivot(base_canvas, target_w, target_h)
    print(f"Measured foot pivot: ({pivot_x}, {pivot_y})")

    out_dir = args.out / "psd_tachie_bundled"
    out_dir.mkdir(parents=True, exist_ok=True)
    # Remove any stale files
    for old in out_dir.glob("*"):
        if old.is_file():
            old.unlink()

    overlays_map = mapping.get("overlay_layer_indices", {})
    presets = mapping["presets"]
    rendered_thumbs = []
    for key, spec in presets.items():
        comp = base_canvas.copy()
        lyr_spec = spec["layers"]
        for ov_key in lyr_spec.get("overlays", []):
            ov_idx = overlays_map.get(ov_key)
            if ov_idx is not None:
                composite_over(comp, doc["by_idx"].get(ov_idx))
        composite_over(comp, doc["by_path"].get(f"{folders['expression']}/{folders['brow']}/{lyr_spec['brow']}"))
        composite_over(comp, doc["by_path"].get(f"{folders['expression']}/{folders['mouth']}/{lyr_spec['mouth']}"))
        composite_over(comp, doc["by_path"].get(f"{folders['expression']}/{folders['eye']}/{lyr_spec['eye']}"))
        if lyr_spec.get("emotion") is not None:
            composite_over(comp, doc["by_path"].get(f"{folders['emotion']}/{lyr_spec['emotion']}"))

        im = downscale_premul(comp, target_w, target_h)
        out_path = out_dir / f"{key}.webp"
        im.save(out_path, format="WEBP", quality=args.quality, method=5)
        print(f"  [{spec.get('num','')}] {key:20s} -> {out_path.name} ({out_path.stat().st_size//1024} KB)")
        if args.qa_sheet is not None:
            rendered_thumbs.append((f"{spec.get('num','')} {key}", im))

    meta = {
        "sourceName": source_name,
        "width": target_w,
        "height": target_h,
        "pivotX": pivot_x,
        "pivotY": pivot_y,
        "presetCount": len(presets),
        "bundled": True,
        "importedAt": 0,
    }
    (out_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if args.qa_sheet is not None and rendered_thumbs:
        cols = 6
        rows = (len(rendered_thumbs) + cols - 1) // cols
        tw, th = 220, 270
        sheet = Image.new("RGBA", (cols * tw, rows * th), (242, 240, 236, 255))
        draw = ImageDraw.Draw(sheet)
        for i, (label, im) in enumerate(rendered_thumbs):
            x, y = (i % cols) * tw, (i // cols) * th
            draw.rectangle((x, y, x + tw - 1, y + th - 1), outline=(210, 204, 196, 255))
            thumb = im.resize((tw - 16, th - 36), Image.LANCZOS)
            sheet.alpha_composite(thumb, (x + 8, y + 26))
            draw.text((x + 8, y + 6), label, fill=(45, 25, 35, 255))
        args.qa_sheet.parent.mkdir(parents=True, exist_ok=True)
        sheet.save(args.qa_sheet)
        print(f"Saved QA sheet: {args.qa_sheet}")

    total_kb = sum(p.stat().st_size for p in out_dir.glob("*")) // 1024
    print(f"Done: {len(presets)} presets staged in {out_dir} ({total_kb} KB total)")


if __name__ == "__main__":
    main()

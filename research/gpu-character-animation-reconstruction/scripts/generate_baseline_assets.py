#!/usr/bin/env python3
"""CPU-only baseline audit and reference-board generator for the GPU character study.

Important: this script does NOT run any GPU image/video model and does NOT
modify the existing character assets. It produces reference/audit artifacts
and clearly labelled CPU baseline demos from the existing itako pack.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import subprocess
from collections import Counter
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[3]
REPO = ROOT
ASSET_DIR = REPO / "engawa/app/src/main/assets/characters/itako"
OUT = REPO / "research/gpu-character-animation-reconstruction"
REF = ASSET_DIR / "textures/idle.webp"
DARK = (24, 26, 38, 255)
PANEL = (34, 37, 54, 255)
TEXT = (232, 235, 246)
MUTED = (170, 178, 205)
ACCENT = (244, 170, 190)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def font(size: int, bold: bool = False):
    candidates = [
        "C:/Windows/Fonts/meiryo.ttc",
        "C:/Windows/Fonts/YuGothM.ttc",
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
    ]
    for c in candidates:
        if os.path.exists(c):
            try:
                return ImageFont.truetype(c, size)
            except Exception:
                pass
    return ImageFont.load_default()


def load_rgba(path: Path, size=None) -> Image.Image:
    im = Image.open(path).convert("RGBA")
    if size is not None and im.size != size:
        im = im.resize(size, Image.Resampling.LANCZOS)
    return im


def checker(size, cell=16):
    w, h = size
    bg = Image.new("RGBA", (w, h), (29, 31, 44, 255))
    d = ImageDraw.Draw(bg)
    for y in range(0, h, cell):
        for x in range(0, w, cell):
            if ((x // cell) + (y // cell)) % 2 == 0:
                d.rectangle([x, y, x + cell - 1, y + cell - 1], fill=(36, 38, 54, 255))
    return bg


def panel(draw, box, title=None):
    x0, y0, x1, y1 = box
    draw.rounded_rectangle(box, radius=14, fill=PANEL, outline=(68, 73, 102, 255), width=2)
    if title:
        draw.text((x0 + 16, y0 + 12), title, font=font(20, True), fill=TEXT)


def paste_center(canvas, img, cx, cy):
    x = int(cx - img.width / 2)
    y = int(cy - img.height / 2)
    canvas.alpha_composite(img, (x, y))


def make_reference_board():
    W, H = 1800, 1240
    board = Image.new("RGBA", (W, H), DARK)
    d = ImageDraw.Draw(board)
    d.text((36, 26), "Engawa Character Design Lock — Reference Board (CPU baseline audit)", font=font(32, True), fill=TEXT)
    d.text((36, 68), "Canonical reference: existing itako idle.webp (256..512 untouched original). No new character design / no GPU edit executed.", font=font(18), fill=MUTED)

    # Canonical reference panel
    panel(d, (36, 112, 660, 736), "CANONICAL REFERENCE — existing asset (512x512 RGBA WebP)")
    ref = load_rgba(REF)
    chk = checker(ref.size)
    chk.alpha_composite(ref)
    board.alpha_composite(chk, (92, 172))
    d.text((64, 700), f"idle.webp  SHA256 {sha256(REF)}", font=font(13), fill=MUTED)

    # Palette panel
    panel(d, (684, 112, 1180, 436), "Measured palette (alpha>128 pixels)")
    arr = np.asarray(ref)
    pix = arr[arr[:, :, 3] > 128][:, :3]
    # quantize to 4-bit per channel for stable dominant colors
    q = (pix // 16) * 16 + 8
    cnt = Counter(map(tuple, q.tolist()))
    top = cnt.most_common(12)
    px, py = 706, 170
    for i, ((r, g, b), n) in enumerate(top):
        col = (int(r), int(g), int(b), 255)
        hexv = f"#{int(r):02X}{int(g):02X}{int(b):02X}"
        x = px + (i % 6) * 76
        y = py + (i // 6) * 94
        d.rounded_rectangle((x, y, x + 60, y + 60), radius=8, fill=col, outline=(240, 240, 245, 255))
        d.text((x, y + 64), hexv, font=font(11), fill=TEXT)
        d.text((x, y + 79), f"{100.0*n/len(pix):4.1f}%", font=font(11), fill=MUTED)

    # Design invariants panel
    panel(d, (1204, 112, 1764, 436), "Locked design invariants / 変更禁止")
    lines = [
        "• Face shape, eye shape and magenta/pink iris color",
        "• Silver/white hair, bangs, side locks, long back hair",
        "• Fox ears (shape and position) and red hair ornaments",
        "• Kimono, dark sash, red accents, body proportions",
        "• Linework, shading, chibi impression and character identity",
        "• Existing original files are read-only and must not be overwritten",
        "• GPU edits, if approved later, must preserve unchanged regions",
    ]
    for i, line in enumerate(lines):
        d.text((1228, 172 + i * 34), line, font=font(16), fill=TEXT)

    # Expression thumbnails
    exprs = [
        "idle", "happy", "laugh_big", "angry", "sad", "surprise",
        "curious", "think", "serious", "smug", "pout", "blush",
    ]
    panel(d, (36, 764, 1764, 1204), "Existing expression samples (unmodified source assets; thumbnails for audit only)")
    for i, name in enumerate(exprs):
        p = ASSET_DIR / "textures/expressions" / f"{name}.webp"
        if not p.exists():
            p = ASSET_DIR / "textures" / f"{name}.webp"
        if not p.exists():
            continue
        im = load_rgba(p, (180, 180))
        col = i % 6
        row = i // 6
        cx = 64 + 24 + col * 286 + 90
        cy = 844 + row * 178 + 20
        chk = checker(im.size, 12)
        chk.alpha_composite(im)
        board.alpha_composite(chk, (cx - 90, cy - 20))
        d.text((cx - 90, cy + 166), name, font=font(14), fill=TEXT)

    out = OUT / "REFERENCE_BOARD.png"
    board.convert("RGB").save(out)
    return out


def make_design_comparison():
    W, H = 1600, 960
    board = Image.new("RGBA", (W, H), DARK)
    d = ImageDraw.Draw(board)
    d.text((36, 26), "DESIGN_COMPARISON — CPU baseline only (GPU image editing not executed)", font=font(30, True), fill=TEXT)
    d.text((36, 68), "No new design candidates exist in this environment: no Colab session/GPU access. Existing design is the reference; do not treat this board as a quality improvement.", font=font(17), fill=ACCENT)
    panel(d, (36, 112, 560, 920), "REFERENCE — existing idle.webp (512x512)")
    ref = load_rgba(REF)
    chk = checker(ref.size, 16)
    chk.alpha_composite(ref)
    board.alpha_composite(chk, (54, 190))
    d.text((54, 724), f"SHA256 {sha256(REF)}", font=font(13), fill=MUTED)
    d.text((54, 752), "Original asset unchanged; reference lock applies.", font=font(14), fill=MUTED)

    panel(d, (592, 112, 1564, 920), "EXISTING PACK POSES (baseline audit; unmodified, read-only)")
    poses = ["rest", "tea", "read", "think_idle", "interest_lean", "wave"]
    for i, name in enumerate(poses):
        p = ASSET_DIR / "textures/poses" / f"{name}.webp"
        if not p.exists():
            p = ASSET_DIR / "textures/expressions" / f"{name}.webp"
        if not p.exists():
            continue
        im = load_rgba(p, (280, 280))
        col = i % 3
        row = i // 3
        x = 628 + col * 310
        y = 172 + row * 350
        chk = checker(im.size, 12)
        chk.alpha_composite(im)
        board.alpha_composite(chk, (x, y))
        d.text((x, y + 288), name, font=font(16), fill=TEXT)
        d.text((x, y + 310), f"sha {sha256(p)[:12]}…", font=font(12), fill=MUTED)

    out = OUT / "DESIGN_COMPARISON.png"
    board.convert("RGB").save(out)
    return out


def make_palette_and_geometry():
    ref = Image.open(REF).convert("RGBA")
    arr = np.asarray(ref)
    alpha = arr[:, :, 3]
    ys, xs = np.where(alpha >= 128)
    bbox = [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]
    pix = arr[alpha > 128][:, :3]
    q = (pix // 16) * 16 + 8
    cnt = Counter(map(tuple, q.tolist()))
    top = [{"hex": f"#{r:02X}{g:02X}{b:02X}", "pixels": int(n), "share": round(n / len(pix), 5)} for (r, g, b), n in cnt.most_common(16)]

    rig = json.loads((ASSET_DIR / "rig.json").read_text(encoding="utf-8"))
    w, h = rig["baseResolution"]["width"], rig["baseResolution"]["height"]

    def n2p(obj):
        return {"normalized": obj, "pixels_512": {"x": round(obj["x"] * w, 2), "y": round(obj["y"] * h, 2)}}

    geometry = {
        "schema": "engawa-character-geometry-v1",
        "coordinate_space": "normalized 0..1 relative to baseResolution; pixels_512 are derived display coordinates",
        "reference": {
            "asset": "engawa/app/src/main/assets/characters/itako/textures/idle.webp",
            "sha256": sha256(REF),
            "width": w,
            "height": h,
            "mode": "RGBA",
        },
        "measured_alpha_bbox_512": {"x0": bbox[0], "y0": bbox[1], "x1": bbox[2], "y1": bbox[3], "width": bbox[2] - bbox[0], "height": bbox[3] - bbox[1]},
        "measured_alpha_center_512": {"x": round((bbox[0] + bbox[2]) / 2, 2), "y": round((bbox[1] + bbox[3]) / 2, 2)},
        "footAnchor": n2p(rig["footAnchor"]),
        "neckPivot": n2p(rig["neckPivot"]),
        "torsoMesh": rig["torsoMesh"],
        "ears": [
            {"id": e["id"], "side": e["side"], "bounds": e["bounds"], "pivot": e["pivot"], "pixels_512": {
                "x0": round(e["bounds"]["x0"] * w, 1), "y0": round(e["bounds"]["y0"] * h, 1),
                "x1": round(e["bounds"]["x1"] * w, 1), "y1": round(e["bounds"]["y1"] * h, 1),
                "pivot": {"x": round(e["pivot"]["x"] * w, 1), "y": round(e["pivot"]["y"] * h, 1)},
            }} for e in rig.get("ears", [])
        ],
        "face": {
            "eyeLeft": n2p(rig["face"]["eyeLeft"]),
            "eyeRight": n2p(rig["face"]["eyeRight"]),
            "browLeft": n2p(rig["face"]["browLeft"]),
            "browRight": n2p(rig["face"]["browRight"]),
            "mouth": n2p(rig["face"]["mouth"]),
            "irisSource": rig["face"].get("irisSource"),
            "bangsRegion": rig["face"].get("bangsRegion"),
            "colors": rig["face"].get("colors"),
        },
        "drawOrder": rig.get("drawOrder"),
        "limits": rig.get("limits"),
        "springs": rig.get("springs"),
        "source": "engawa/app/src/main/assets/characters/itako/rig.json (schema 1.0) + measured alpha bbox of idle.webp",
        "note": "This file locks the existing design geometry; it is not a new character design. GPU-derived part geometry is not available (blocked).",
    }

    palette = {
        "schema": "engawa-character-palette-v1",
        "reference": {
            "asset": "engawa/app/src/main/assets/characters/itako/textures/idle.webp",
            "sha256": sha256(REF),
        },
        "note": "Hex swatches are measured from existing idle.webp (alpha>128, 4-bit quantized) for consistency checks. They are not a new design specification.",
        "measured_dominant_colors": top,
        "rig_declared_face_colors": rig["face"].get("colors"),
        "design_lock_colors": {
            "hair_family": "silver/white with pale lavender shadows (see measured palette + original pixels)",
            "eyes": "magenta/pink iris with dark ink outline (preserve original eye texture)",
            "ear_inner": "pale pink/white",
            "ribbons_and_beads": "deep red / crimson",
            "kimono_outer": "white / pale grey",
            "sash_and_collar": "dark navy / black with red accents",
            "skin": "measured from original pixels; preserve original shading",
        },
        "sampling": {"alpha_threshold": 128, "quantization_bits": 4, "pixel_count": int(len(pix))},
    }
    (OUT / "COLOR_PALETTE.json").write_text(json.dumps(palette, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (OUT / "CHARACTER_GEOMETRY.json").write_text(json.dumps(geometry, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return palette, geometry


def ffmpeg_writer(path: Path, width: int, height: int, fps: int, crf=23):
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    cmd = [
        ffmpeg, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{width}x{height}", "-r", str(fps), "-i", "-", "-an",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "veryfast", "-crf", str(crf),
        "-movflags", "+faststart", str(path),
    ]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE)


def frame_bytes(im: Image.Image):
    return np.asarray(im.convert("RGB"), dtype=np.uint8).tobytes()


def compose_scene(char: Image.Image, size=(512, 512), label="", footer=""):
    W, H = size
    bg = Image.new("RGBA", (W, H), (22, 24, 36, 255))
    d = ImageDraw.Draw(bg)
    # soft vignette panel
    d.rounded_rectangle((12, 12, W - 13, H - 13), radius=18, fill=(30, 33, 50, 255), outline=(66, 72, 102, 255), width=2)
    scaled = char
    if scaled.size != (W, H):
        # keep aspect and fit inside canvas minus footer
        maxh = H - 70
        ratio = min((W - 40) / char.width, maxh / char.height)
        scaled = char.resize((max(1, int(char.width * ratio)), max(1, int(char.height * ratio))), Image.Resampling.LANCZOS)
    x = (W - scaled.width) // 2
    y = (H - 60 - scaled.height) // 2 + 6
    bg.alpha_composite(scaled, (x, y))
    if label:
        d.text((22, 20), label, font=font(16, True), fill=TEXT)
    if footer:
        d.text((22, H - 32), footer, font=font(12), fill=MUTED)
    return bg.convert("RGB")


def write_video(path: Path, frames_iter, width, height, fps=30, crf=25):
    proc = ffmpeg_writer(path, width, height, fps, crf)
    try:
        for f in frames_iter:
            proc.stdin.write(frame_bytes(f))
    finally:
        proc.stdin.close()
        rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"ffmpeg failed for {path}: {rc}")


def make_idle_demo():
    idle = load_rgba(REF)
    blink_p = ASSET_DIR / "textures/blink.webp"
    blink = load_rgba(blink_p) if blink_p.exists() else idle
    W = H = 512
    fps = 30
    n = fps * 10  # 10 seconds

    def frames():
        for i in range(n):
            t = i / fps
            # subtle baseline breathing and blink, using the existing assets only
            scale = 1.0 + 0.006 * math.sin(t * 2 * math.pi / 4.0)
            im = idle.copy()
            ev = int(t * fps)
            if ev % (fps * 4) in (fps * 4 - 3, fps * 4 - 2):
                im = blink.copy()
            # simple baseline transform (explicitly not the new rig)
            if abs(scale - 1.0) > 1e-5:
                nw, nh = int(im.width * scale), int(im.height * scale)
                im2 = im.resize((nw, nh), Image.Resampling.LANCZOS)
                canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                canvas.alpha_composite(im2, ((W - nw) // 2, (H - nh) // 2))
                im = canvas
            yield compose_scene(im, (W, H), "IDLE_DEMO — CPU baseline (existing 512px pack; GPU/new rig NOT executed)", f"source: itako/textures/idle.webp sha256 {sha256(REF)[:16]}… | 10s / 30fps / CPU baseline only")
    return write_video(OUT / "IDLE_DEMO.mp4", frames(), W, H, fps, 26)


def affine_baseline(char: Image.Image, angle_deg=0.0, dy=0.0, scale=1.0):
    # Demonstration-only CPU affine around approximate neck pivot; NOT a new rig.
    w, h = char.size
    nw, nh = max(1, int(w * scale)), max(1, int(h * scale))
    im = char.resize((nw, nh), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    canvas.alpha_composite(im, ((w - nw) // 2, int((h - nh) / 2 + dy)))
    if abs(angle_deg) > 1e-4:
        pivot = (307, 274)
        rot = canvas.rotate(angle_deg, resample=Image.Resampling.BICUBIC, center=pivot)
        return rot
    return canvas


def make_rig_comparison():
    idle = load_rgba(REF)
    blink = load_rgba(ASSET_DIR / "textures/blink.webp") if (ASSET_DIR / "textures/blink.webp").exists() else idle
    W, H = 1024, 512
    fps = 30
    n = fps * 8

    def frames():
        for i in range(n):
            t = i / fps
            # A: current existing texture with original blink cycle
            a = idle.copy()
            if int(t * fps) % (fps * 4) in (fps * 4 - 3, fps * 4 - 2):
                a = blink.copy()
            fa = compose_scene(a, (512, 512), "A: existing 512px pack (baseline)", "current asset only")
            # B: provisional CPU affine baseline (breathing + small tilt + blink)
            bchar = blink.copy() if int(t * fps) % (fps * 4) in (fps * 4 - 3, fps * 4 - 2) else idle.copy()
            angle = 1.6 * math.sin(t * 2 * math.pi / 4.5)
            dy = 1.5 * math.sin(t * 2 * math.pi / 4.0)
            bchar = affine_baseline(bchar, angle_deg=angle, dy=dy, scale=1.0 + 0.005 * math.sin(t * 2 * math.pi / 4.0))
            fb = compose_scene(bchar, (512, 512), "B: provisional CPU baseline", "NOT new rig / NOT GPU; comparison placeholder only")
            canvas = Image.new("RGB", (W, H), (22, 24, 36))
            canvas.paste(fa, (0, 0)); canvas.paste(fb, (512, 0))
            yield canvas
    return write_video(OUT / "RIG_COMPARISON.mp4", frames(), W, H, fps, 27)


def make_animation_comparison():
    names = ["rest", "tea", "read", "think_idle", "interest_lean", "laugh_sway", "wave", "cheer_start"]
    W = H = 512
    fps = 24
    per = 1.1
    frames_pool = []
    for name in names:
        p = ASSET_DIR / "textures/poses" / f"{name}.webp"
        if not p.exists():
            p = ASSET_DIR / "textures/expressions" / f"{name}.webp"
        if p.exists():
            frames_pool.append((name, load_rgba(p)))
    n = int(fps * per * len(frames_pool))

    def frames():
        for i in range(n):
            idx = min(len(frames_pool) - 1, int((i / fps) / per))
            name, im = frames_pool[idx]
            yield compose_scene(im, (W, H), f"ANIMATION_COMPARISON — baseline existing pose: {name}", "CPU baseline only; no GPU-generated animation or new rig is present in this environment")
    return write_video(OUT / "ANIMATION_COMPARISON.mp4", frames(), W, H, fps, 27)


def make_emotion_comparison():
    names = ["idle", "happy", "laugh", "laugh_big", "smug", "pout", "angry", "sad", "surprise", "surprise_mild", "curious", "confused", "think", "serious", "worry", "shy", "blush", "tear"]
    W = H = 512
    fps = 24
    per = 0.8
    items = []
    for name in names:
        p = ASSET_DIR / "textures/expressions" / f"{name}.webp"
        if not p.exists():
            p = ASSET_DIR / "textures" / f"{name}.webp"
        if p.exists():
            items.append((name, load_rgba(p)))
    n = int(fps * per * len(items))

    def frames():
        for i in range(n):
            idx = min(len(items) - 1, int((i / fps) / per))
            name, im = items[idx]
            yield compose_scene(im, (W, H), f"EMOTION_COMPARISON — existing expression: {name}", "baseline existing assets only; no GPU/new expression generation executed")
    return write_video(OUT / "EMOTION_COMPARISON.mp4", frames(), W, H, fps, 27)


def make_humor_demo():
    names = ["smug", "pout", "confused", "blush", "laugh", "happy", "surprise", "think"]
    W = H = 512
    fps = 24
    per = 1.0
    items = []
    for name in names:
        p = ASSET_DIR / "textures/expressions" / f"{name}.webp"
        if not p.exists():
            p = ASSET_DIR / "textures" / f"{name}.webp"
        if p.exists():
            items.append((name, load_rgba(p)))
    n = int(fps * per * len(items))

    def frames():
        for i in range(n):
            idx = min(len(items) - 1, int((i / fps) / per))
            name, im = items[idx]
            yield compose_scene(im, (W, H), f"HUMOR_DEMO — existing expression baseline: {name}", "CPU baseline only; no new humor animation or GPU generation executed")
    return write_video(OUT / "HUMOR_DEMO.mp4", frames(), W, H, fps, 27)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    print("reference", REF, sha256(REF))
    print("reference board", make_reference_board())
    print("design comparison", make_design_comparison())
    make_palette_and_geometry()
    print("idle demo", make_idle_demo())
    print("rig comparison", make_rig_comparison())
    print("animation comparison", make_animation_comparison())
    print("emotion comparison", make_emotion_comparison())
    print("humor demo", make_humor_demo())
    print("done")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Local post-process Wan GPU clips -> transparent matte frames, animated WebP, WebP compression QA,
side-by-side comparison MP4 vs current Engawa existing assets (same 512px size/background).

Usage:
  python make_video_assets.py --wan-out <dir with clip subdirs containing frame_*.png> --ref idle.webp --assets <itako asset dir> --out <dir>
"""
from __future__ import annotations
import argparse
import json
import math
import shutil
import subprocess
from collections import deque
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

try:
    import imageio_ffmpeg
    FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
except Exception:
    FFMPEG = shutil.which("ffmpeg")

CLIPS = {
    "01_idle_breathing": {"label": "natural idle + breathing", "existing": "idle_blink_loop"},
    "02_head_tilt": {"label": "head tilt", "existing": "idle_static"},
    "03_laugh": {"label": "laugh", "existing": "expr:laugh_big"},
    "04_surprise": {"label": "surprise", "existing": "expr:surprise"},
    "05_silent_tsukkomi": {"label": "silent tsukkomi", "existing": "expr:pout"},
}


def font(size, bold=False):
    for p in ["C:/Windows/Fonts/meiryo.ttc", "C:/Windows/Fonts/YuGothM.ttc", "C:/Windows/Fonts/msgothic.ttc"]:
        try:
            return ImageFont.truetype(p, size)
        except Exception:
            continue
    return ImageFont.load_default()


def load_rgba(p: Path) -> Image.Image:
    return Image.open(p).convert("RGBA")


def matte_rgb_on_white(im: Image.Image, tol_min: int = 244, tol_spread: int = 14) -> Image.Image:
    """Foreground matte for character rendered on near-white bg: flood-fill whiteish pixels connected to border."""
    rgb = np.array(im.convert("RGB"))
    h, w, _ = rgb.shape
    r = rgb[:, :, 0].astype(int); g = rgb[:, :, 1].astype(int); b = rgb[:, :, 2].astype(int)
    mn = np.minimum(np.minimum(r, g), b); mx = np.maximum(np.maximum(r, g), b)
    whiteish = (mn >= tol_min) & ((mx - mn) <= tol_spread)
    bg = np.zeros((h, w), bool)
    dq = deque()
    for x in range(w):
        for y in (0, h - 1):
            if whiteish[y, x] and not bg[y, x]:
                bg[y, x] = True; dq.append((y, x))
    for y in range(h):
        for x in (0, w - 1):
            if whiteish[y, x] and not bg[y, x]:
                bg[y, x] = True; dq.append((y, x))
    while dq:
        y, x = dq.popleft()
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            ny, nx = y + dy, x + dx
            if 0 <= ny < h and 0 <= nx < w and not bg[ny, nx] and whiteish[ny, nx]:
                bg[ny, nx] = True; dq.append((ny, nx))
    fg = ~bg
    # drop tiny islands (<25 px) not connected to main character
    seen = np.zeros_like(fg)
    comps = []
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
                comps.append(comp)
    if comps:
        comps.sort(key=len, reverse=True)
        main = np.zeros_like(fg)
        for cy, cx in comps[0]:
            main[cy, cx] = True
        # keep secondary components >= 25 px
        for comp in comps[1:]:
            if len(comp) >= 25:
                for cy, cx in comp:
                    main[cy, cx] = True
        fg = main
    a = Image.fromarray((fg.astype(np.uint8) * 255)).filter(ImageFilter.GaussianBlur(0.5))
    rgba = im.convert("RGBA")
    rgba.putalpha(a)
    return rgba


def compose_scene(char: Image.Image, size=(512, 512), label="", footer=""):
    W, H = size
    bg = Image.new("RGBA", (W, H), (22, 24, 36, 255))
    d = ImageDraw.Draw(bg)
    d.rounded_rectangle((12, 12, W - 13, H - 13), radius=18, fill=(30, 33, 50, 255), outline=(66, 72, 102, 255), width=2)
    scaled = char
    if scaled.size != (W, H):
        maxh = H - 70
        ratio = min((W - 40) / char.width, maxh / char.height)
        scaled = char.resize((max(1, int(char.width * ratio)), max(1, int(char.height * ratio))), Image.Resampling.LANCZOS)
    x = (W - scaled.width) // 2
    y = (H - 60 - scaled.height) // 2 + 6
    bg.alpha_composite(scaled, (x, y))
    if label:
        d.text((22, 20), label, font=font(16, True), fill=(238, 238, 248))
    if footer:
        d.text((22, H - 32), footer, font=font(12), fill=(160, 166, 190))
    return bg.convert("RGB")


def write_video(path: Path, frames_iter, width, height, fps=24, crf=25):
    cmd = [FFMPEG, "-y", "-loglevel", "error", "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{width}x{height}", "-r", str(fps), "-i", "-", "-an", "-c:v", "libx264",
           "-pix_fmt", "yuv420p", "-preset", "veryfast", "-crf", str(crf), "-movflags", "+faststart", str(path)]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        for f in frames_iter:
            p.stdin.write(np.asarray(f.convert("RGB"), dtype=np.uint8).tobytes())
    finally:
        p.stdin.close()
        rc = p.wait()
    if rc != 0:
        raise RuntimeError(f"ffmpeg failed {path} rc={rc}")


def existing_char_for(kind: str, assets: Path, ref: Path, t: float) -> Image.Image:
    if kind == "idle_blink_loop":
        blink_p = assets / "textures/blink.webp"
        frame = int(t * 24)
        if blink_p.exists() and frame % 96 in (93, 94):
            return load_rgba(blink_p)
        return load_rgba(ref)
    if kind.startswith("expr:"):
        name = kind.split(":", 1)[1]
        p = assets / "textures/expressions" / f"{name}.webp"
        if not p.exists():
            p = assets / "textures" / f"{name}.webp"
        if p.exists():
            return load_rgba(p)
        return load_rgba(ref)
    return load_rgba(ref)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wan-out", required=True)
    ap.add_argument("--ref", required=True)
    ap.add_argument("--assets", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-fps", type=int, default=24)
    args = ap.parse_args()
    wan = Path(args.wan_out); out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    ref = Path(args.ref); assets = Path(args.assets)
    meta = {"clips": [], "ffmpeg": FFMPEG}
    for clip_dir in sorted(wan.iterdir()):
        if not clip_dir.is_dir():
            continue
        frames_p = sorted(clip_dir.glob("frame_*.png"))
        if not frames_p:
            continue
        cid = clip_dir.name
        info = CLIPS.get(cid, {"label": cid, "existing": "idle_static"})
        c_out = out / cid; c_out.mkdir(parents=True, exist_ok=True)
        fr_out = c_out / "rgba_frames"; fr_out.mkdir(parents=True, exist_ok=True)
        rgba_frames = []
        for i, fp in enumerate(frames_p):
            im = Image.open(fp).convert("RGB")
            rgba = matte_rgb_on_white(im)
            rgba.save(fr_out / f"frame_{i:03d}.png")
            rgba_frames.append(rgba)
        n = len(rgba_frames)
        # animated WebP with alpha (lossless false quality 82, 24fps)
        anim_path = c_out / f"{cid}_rgba_anim.webp"
        rgba_frames[0].save(anim_path, save_all=True, append_images=rgba_frames[1:], duration=1000 // 24, loop=0, quality=82, method=4)
        # transparent PNG sequence also as WebP individual frames for Android asset pack
        webp_fr = c_out / "webp_frames"; webp_fr.mkdir(parents=True, exist_ok=True)
        comp_diffs = []
        for i, rgba in enumerate(rgba_frames):
            wp = webp_fr / f"frame_{i:03d}.webp"
            rgba.save(wp, quality=86, method=4)
            dec = np.array(Image.open(wp).convert("RGBA")).astype(np.int16)
            orig = np.array(rgba).astype(np.int16)
            comp_diffs.append(float(np.abs(dec - orig).mean()))
        # comparison mp4: left current Engawa existing asset (same dark bg), right GPU clip matted on same bg
        comp_mp4 = c_out / f"compare_existing_vs_gpu_{cid}.mp4"
        fps = 24
        idx_map = list(range(n))
        def frames_iter():
            for i, rgba in enumerate(rgba_frames):
                t = i / fps
                ex = existing_char_for(info["existing"], assets, ref, t)
                left = compose_scene(ex, (512, 512), "A: current Engawa asset (existing pack)", f"source: existing itako/textures ({info['existing']}) / same 512px + background")
                right = compose_scene(rgba, (512, 512), f"B: GPU Wan2.2-TI2V-5B pilot: {info['label']}", f"{cid} / 512x512 / 24fps / GPU-generated (matte)")
                canvas = Image.new("RGB", (1024, 512), (22, 24, 36))
                canvas.paste(left, (0, 0)); canvas.paste(right, (512, 0))
                yield canvas
        write_video(comp_mp4, frames_iter(), 1024, 512, fps, 24)
        # gpu-only on dark bg mp4
        gpu_scene_mp4 = c_out / f"{cid}_gpu_on_dark.mp4"
        def gpu_frames():
            for i, rgba in enumerate(rgba_frames):
                yield compose_scene(rgba, (512, 512), f"GPU Wan2.2-TI2V-5B pilot: {info['label']}", f"{cid} / 512x512 / 24fps")
        write_video(gpu_scene_mp4, gpu_frames(), 512, 512, fps, 24)
        entry = {"id": cid, "label": info["label"], "frames": n, "fps": fps, "size": [512, 512],
                 "animated_webp_bytes": anim_path.stat().st_size, "webp_frame_quality": 86,
                 "webp_mean_abs_diff_vs_png_rgba": round(float(np.mean(comp_diffs)), 3),
                 "webp_memory_avg_frame_bytes": round(float(np.mean([p.stat().st_size for p in sorted(webp_fr.glob('*.webp'))])), 1),
                 "existing_comparison_source": info["existing"], "compare_mp4": comp_mp4.name}
        meta["clips"].append(entry)
        print("clip processed", cid, entry["animated_webp_bytes"], "B anim webp", round(float(np.mean(comp_diffs)), 3), "webp diff", flush=True)
    (out / "video_assets_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print("DONE clips", len(meta["clips"]))


if __name__ == "__main__":
    main()

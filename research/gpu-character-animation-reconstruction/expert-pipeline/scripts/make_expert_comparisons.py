#!/usr/bin/env python3
"""Build side-by-side comparison videos (existing Engawa 512px pack vs See-through PSD + Anime2.5DRig clips).

Outputs per-action 1024x512 24fps MP4 + combined reel + contact board + stills.
"""
from __future__ import annotations
import argparse
import math
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

try:
    import imageio_ffmpeg
    FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
except Exception:
    FFMPEG = "ffmpeg"

ACTIONS = [
    ("01_idle", "待機 idle", "idle_blink"),
    ("02_blink", "瞬き blink", "blink"),
    ("03_breathing", "呼吸 breathing", "idle_breathe"),
    ("04_head_tilt", "首傾げ head tilt", "idle_tilt"),
    ("05_joy", "喜び joy", "happy"),
    ("06_surprise", "驚き surprise", "surprise"),
    ("07_tsukkomi", "呆れ tsukkomi", "pout"),
    ("08_laugh", "笑い laugh", "laugh_big"),
]


def font(size, bold=False):
    for p in ["C:/Windows/Fonts/meiryo.ttc", "C:/Windows/Fonts/YuGothM.ttc", "C:/Windows/Fonts/msgothic.ttc"]:
        try:
            return ImageFont.truetype(p, size)
        except Exception:
            continue
    return ImageFont.load_default()


def load_rgba(p: Path):
    return Image.open(p).convert("RGBA")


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
        d.text((22, 20), label, font=font(15, True), fill=(238, 238, 248))
    if footer:
        d.text((22, H - 32), footer, font=font(12), fill=(160, 166, 190))
    return bg.convert("RGB")


def affine_baseline(char: Image.Image, angle_deg=0.0):
    w, h = char.size
    if abs(angle_deg) < 1e-4:
        return char.copy()
    pivot = (307, 274)
    return char.rotate(angle_deg, resample=Image.Resampling.BICUBIC, center=pivot)


def existing_frame(assets: Path, kind: str, t: float, duration: float):
    idle = load_rgba(assets / "textures/idle.webp")
    blink = load_rgba(assets / "textures/blink.webp") if (assets / "textures/blink.webp").exists() else idle
    if kind == "idle_blink":
        frame = int(t * 24)
        im = blink.copy() if frame % 60 in (40, 41, 42) else idle.copy()
        s = 1.0 + 0.004 * math.sin(t * 2 * math.pi / 3.0)
    elif kind == "blink":
        # blink near t=1.15..1.5 like GPU clip
        u = t
        c = max(0.0, min(1.0, ((u - 1.05) / 0.10)))
        c2 = max(0.0, min(1.0, ((u - 1.40) / 0.22)))
        close = c * (1 - c2)
        im = Image.blend(idle, blink, close)
        s = 1.0
    elif kind == "idle_breathe":
        im = idle.copy()
        s = 1.0 + 0.008 * math.sin(2 * math.pi * t / 3.0)
    elif kind == "idle_tilt":
        k = max(0.0, min(1.0, (t - 0.20) / 0.65)) * (1 - max(0.0, min(1.0, (t - 1.65) / 0.75)))
        k = k * k * (3 - 2 * k)
        im = affine_baseline(idle, 8.5 * k)
        s = 1.0
    elif kind == "happy":
        p = assets / "textures/expressions/happy.webp"
        im = load_rgba(p) if p.exists() else idle
        s = 1.0 + 0.004 * math.sin(2 * math.pi * t / 1.5)
    elif kind == "surprise":
        p = assets / "textures/expressions/surprise.webp"
        im = load_rgba(p) if p.exists() else idle
        s = 1.0
    elif kind == "pout":
        p = assets / "textures/expressions/pout.webp"
        im = load_rgba(p) if p.exists() else idle
        s = 1.0
    elif kind == "laugh_big":
        p = assets / "textures/expressions/laugh_big.webp"
        im = load_rgba(p) if p.exists() else idle
        s = 1.0 + 0.006 * math.sin(2 * math.pi * t / 0.48)
    else:
        im = idle.copy(); s = 1.0
    if abs(s - 1.0) > 1e-5:
        nw, nh = int(im.width * s), int(im.height * s)
        im2 = im.resize((nw, nh), Image.Resampling.LANCZOS)
        canvas = Image.new("RGBA", (512, 512), (0, 0, 0, 0))
        canvas.alpha_composite(im2, ((512 - nw) // 2, (512 - nh) // 2))
        im = canvas
    return im


def write_video(path: Path, frames_iter, width, height, fps=24, crf=23):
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--clips-dir", default=r"C:\Users\junca\AppData\Local\Temp\opencode\itako_expert\anime25d\clips")
    ap.add_argument("--assets", default=r"C:\Users\junca\.t3\worktrees\engawa-dev\engawa-gpu-character-animation-reconstruction\engawa\app\src\main\assets\characters\itako")
    ap.add_argument("--out", default=r"C:\Users\junca\AppData\Local\Temp\opencode\itako_expert\comparisons")
    ap.add_argument("--fps", type=int, default=24)
    args = ap.parse_args()
    clips = Path(args.clips_dir); assets = Path(args.assets); out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    stills = out / "stills"; stills.mkdir(exist_ok=True)
    summary = []
    for cid, jp_label, existing_kind in ACTIONS:
        frames_p = sorted((clips / cid / "frames").glob("f_*.png"))
        if not frames_p:
            print("missing clip", cid); continue
        # peak representative frame index (fraction of clip: use 45% for actions, 35% for idle/breath)
        frac = 0.42 if cid in ("05_joy", "06_surprise", "07_tsukkomi", "08_laugh", "04_head_tilt") else 0.35
        peak_idx = min(len(frames_p) - 1, int(round(frac * (len(frames_p) - 1))))
        # preload RGBA frames downscaled to 512
        gpu_frames = []
        for fp in frames_p:
            im = Image.open(fp).convert("RGBA").resize((512, 512), Image.LANCZOS)
            gpu_frames.append(im)
        duration = 3.0
        n_frames = int(round(duration * args.fps))
        comp_mp4 = out / f"compare_{cid}.mp4"
        def frames_iter():
            for i in range(n_frames):
                t = i / args.fps
                gi = min(len(gpu_frames) - 1, int(round((i / max(1, n_frames - 1)) * (len(gpu_frames) - 1))))
                ex = existing_frame(assets, existing_kind, t, duration)
                left = compose_scene(ex, (512, 512), "A: 現行Engawa既存パック (existing 512px asset)",
                                     f"existing itako/textures ({existing_kind}) / same 512px panel + background")
                right = compose_scene(gpu_frames[gi], (512, 512), f"B: See-through PSD + Anime2.5DRig ({jp_label})",
                                      f"GPU不要ローカルWebGLリグ / {len(frames_p)}f source / 512px / 24fps")
                canvas = Image.new("RGB", (1024, 512), (22, 24, 36))
                canvas.paste(left, (0, 0)); canvas.paste(right, (512, 0))
                yield canvas
        write_video(comp_mp4, frames_iter(), 1024, 512, args.fps, 23)
        # still for peak
        ex = existing_frame(assets, existing_kind, peak_idx / max(1, len(frames_p) - 1) * duration, duration)
        left = compose_scene(ex, (512, 512), "A: 現行Engawa既存パック (existing 512px asset)", f"existing itako/textures ({existing_kind})")
        right = compose_scene(gpu_frames[peak_idx], (512, 512), f"B: See-through PSD + Anime2.5DRig ({jp_label})", "2.5D rig prototype")
        still = Image.new("RGB", (1024, 512), (22, 24, 36)); still.paste(left, (0, 0)); still.paste(right, (512, 0))
        still.save(stills / f"compare_{cid}_still.png")
        summary.append({"id": cid, "label": jp_label, "existing_kind": existing_kind, "gpu_frames": len(frames_p),
                        "peak_idx": peak_idx, "compare_mp4": comp_mp4.name, "still": f"stills/compare_{cid}_still.png"})
        print("COMPARE_DONE", cid, len(frames_p), "frames ->", comp_mp4.name, flush=True)
    # combined reel: concat all comparison mp4s via ffmpeg concat filter
    if summary:
        concat_list = out / "_concat.txt"
        concat_list.write_text("\n".join([f"file '{out / s['compare_mp4']}'" for s in summary]) + "\n", encoding="utf-8")
        reel = out / "EXPERT_8ACTIONS_COMPARISON.mp4"
        r = subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(concat_list),
                            "-c", "copy", str(reel)], capture_output=True, text=True)
        print("reel rc", r.returncode, r.stderr[-300:])
        concat_list.unlink(missing_ok=True)
    # contact board 4 cols x 2 rows of stills
    cell_w, cell_h = 512, 256
    board = Image.new("RGB", (cell_w * 2, cell_h * 4), (22, 24, 36))
    for i, s in enumerate(summary):
        im = Image.open(out / s["still"]).resize((cell_w, cell_h), Image.LANCZOS)
        r, c = divmod(i, 2)
        board.paste(im, (c * cell_w, r * cell_h))
    board.save(out / "EXPERT_COMPARISON_BOARD.png")
    import json
    (out / "comparison_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print("ALL_COMPARISONS_DONE", len(summary), flush=True)


if __name__ == "__main__":
    main()

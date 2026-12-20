"""Create a timestamped contact sheet from a raw video for event annotation (local CPU).

Usage:
  python -X utf8 scripts/make_sheet.py --key openarena --start 0 --dur 96 --fps 1 --out sheets/openarena_0_96.jpg
  (add --native for frames at source resolution capped at 960 wide, useful for HUD/evidence reading)
"""
from __future__ import annotations
import argparse, os, subprocess, sys, io
from pathlib import Path
import numpy as np
import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
DATA_TMP = Path(os.environ.get("S10_5_TMP", r"C:\Users\junca\AppData\Local\Temp\opencode\stage10_5-data"))
RAW_DIRS = [Path(os.environ.get("S10_RAW_REUSED", r"C:\Users\junca\AppData\Local\Temp\opencode\stage9\games\s8_work\games")),
            Path(os.environ.get("S10_RAW_EXTRA", r"C:\Users\junca\AppData\Local\Temp\opencode\stage10-data\games-extra"))]
FF = imageio_ffmpeg.get_ffmpeg_exe()


def raw_path(key):
    for d in RAW_DIRS:
        for cand in [d / f"{key}.webm"] + list(d.glob(f"{key}*.webm")):
            if cand.exists(): return str(cand)
    raise FileNotFoundError(key)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--key", required=True); ap.add_argument("--start", type=float, default=0.0); ap.add_argument("--dur", type=float, default=90.0)
    ap.add_argument("--fps", type=float, default=1.0); ap.add_argument("--out", required=True)
    ap.add_argument("--tw", type=int, default=240); ap.add_argument("--th", type=int, default=135); ap.add_argument("--cols", type=int, default=8)
    ap.add_argument("--native", action="store_true"); ap.add_argument("--maxw", type=int, default=960)
    a = ap.parse_args()
    path = raw_path(a.key)
    if a.native:
        w, h = None, None
        # probe size via one PNG
        vf = f"fps={a.fps},scale='min({a.maxw},iw)':-2"
        cmd = [FF, "-loglevel", "error", "-ss", str(a.start), "-i", path, "-t", str(a.dur), "-vf", vf, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
        r = subprocess.run([FF, "-loglevel", "error", "-ss", str(a.start), "-i", path, "-frames:v", "1", "-vf", vf, "-frames:v", "1", "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True)
        im0 = Image.open(io.BytesIO(r.stdout)); tw, th = im0.size
    else:
        tw, th = a.tw, a.th
        n_frames_expected = int(a.dur * a.fps) + 2
        vf = f"fps={a.fps},scale={tw}:{th}:force_original_aspect_ratio=decrease,pad={tw}:{th}:(ow-iw)/2:(oh-ih)/2:black"
        cmd = [FF, "-loglevel", "error", "-ss", str(a.start), "-i", path, "-t", str(a.dur), "-vf", vf, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    nb = tw * th * 3
    frames = []
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    while True:
        buf = proc.stdout.read(nb)
        if len(buf) < nb: break
        frames.append(Image.fromarray(np.frombuffer(buf, dtype=np.uint8).reshape(th, tw, 3)).convert("RGB"))
    proc.stdout.close(); proc.wait()
    if not frames: sys.exit("no frames")
    cols = a.cols; rows = (len(frames) + cols - 1) // cols
    label_h = 16
    sheet = Image.new("RGB", (cols * tw, rows * (th + label_h)), (15, 15, 15)); d = ImageDraw.Draw(sheet)
    try: font = ImageFont.truetype("arial.ttf", 12)
    except Exception: font = ImageFont.load_default()
    for i, im in enumerate(frames):
        r_, c_ = divmod(i, cols); x = c_ * tw; y = r_ * (th + label_h)
        t = a.start + i / a.fps
        sheet.paste(im, (x, y + label_h))
        d.text((x + 3, y + 1), f"{a.key} t={t:.2f}s", fill=(255, 235, 80), font=font)
    out = Path(a.out)
    if not out.is_absolute(): out = DATA_TMP / out
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out, quality=88)
    print("wrote", out, sheet.size, "frames", len(frames), "src_frame", tw, th)


if __name__ == "__main__":
    main()

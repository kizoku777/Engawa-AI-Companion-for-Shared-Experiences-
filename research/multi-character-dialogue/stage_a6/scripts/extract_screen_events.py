#!/usr/bin/env python3
"""Low-frequency (15 s) game-screen keyframes + event/scene-change features.

Uses one ffmpeg Image2 pass per video and compares consecutive keyframes for
scene-change / motion proxies (no per-frame VLM and no 1-fps full decode).
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import cv2
import imageio_ffmpeg
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
MEDIA = Path(r"C:\Users\junca\AppData\Local\Temp\opencode\a6\media")
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
OUT_DIR = Path(r"C:\Users\junca\AppData\Local\Temp\opencode\a6\screen_events")


def find_video(vid: str) -> Path:
    return sorted(MEDIA.glob(f"{vid}*.mp4"))[0]


def keyframe_stats(img_path: Path, prev_small=None):
    im = cv2.imread(str(img_path))
    if im is None:
        return 0.0, 0.0, 0.0, 0.0, prev_small
    h, w = im.shape[:2]
    hsv = cv2.cvtColor(im, cv2.COLOR_BGR2HSV)
    bright = float(hsv[:, :, 2].mean())
    colorful = float(hsv[:, :, 1].mean())
    gray = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
    edge = float(cv2.Laplacian(gray, cv2.CV_32F).var())
    small = cv2.resize(gray, (160, 90), interpolation=cv2.INTER_AREA).astype(np.float32)
    diff = 0.0 if prev_small is None else float(np.mean(np.abs(small - prev_small)))
    return bright, colorful, edge, diff, small


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ids", default="")
    ap.add_argument("--step-sec", type=float, default=15.0)
    ap.add_argument("--out-dir", default=str(OUT_DIR))
    ap.add_argument("--width", type=int, default=640)
    args = ap.parse_args()
    out = Path(args.out_dir)
    frames_root = out / "frames"
    frames_root.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((ROOT / "data" / "pilot_manifest.json").read_text(encoding="utf-8"))
    ids = [x.strip() for x in args.ids.split(",") if x.strip()] or [v["id"] for v in manifest["videos"]]
    summaries = []
    for vid in ids:
        if not any(MEDIA.glob(f"{vid}*.mp4")):
            continue
        vpath = find_video(vid)
        fdir = frames_root / vid
        fdir.mkdir(parents=True, exist_ok=True)
        for old in fdir.glob("k_*.jpg"):
            old.unlink()
        vf = f"fps=1/{args.step_sec:g},scale='min({args.width},iw)':-2"
        cmd = [FFMPEG, "-v", "error", "-nostdin", "-i", str(vpath), "-vf", vf,
               "-q:v", "3", str(fdir / "k_%05d.jpg")]
        subprocess.run(cmd, check=True)
        imgs = sorted(fdir.glob("k_*.jpg"))
        kfs = []
        prev_small = None
        diffs = []
        for i, p in enumerate(imgs):
            b, c, e, d, small = keyframe_stats(p, prev_small)
            prev_small = small
            diffs.append(d)
            kfs.append({"index": i, "t_s": round(i * args.step_sec, 2), "file": p.name,
                        "brightness": round(b, 2), "colorfulness": round(c, 2),
                        "edge_energy": round(e, 2), "motion_from_prev": round(d, 2), "scene_cut": False})
        arr = np.array(diffs[1:]) if len(diffs) > 1 else np.array([0.0])
        thr = float(max(15.0, arr.mean() + 2.0 * (arr.std() if len(arr) > 1 else 0.0))) if len(arr) else 15.0
        for k in kfs:
            k["scene_cut"] = bool(k["motion_from_prev"] > thr)
        res = {"id": vid, "step_sec": args.step_sec, "keyframes": kfs, "keys": len(kfs),
               "scene_cut_threshold": round(thr, 2),
               "scene_cuts": sum(1 for k in kfs if k["scene_cut"]),
               "mean_brightness": round(float(np.mean([k["brightness"] for k in kfs])), 2) if kfs else 0.0,
               "mean_motion_from_prev": round(float(np.mean(diffs[1:])), 2) if len(diffs) > 1 else 0.0}
        (out / f"{vid}.screen.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        summaries.append({k: res[k] for k in ("id", "keys", "scene_cuts", "mean_brightness", "mean_motion_from_prev")})
        print(json.dumps(summaries[-1], ensure_ascii=False), flush=True)
    (out / "_summary.json").write_text(json.dumps(summaries, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())

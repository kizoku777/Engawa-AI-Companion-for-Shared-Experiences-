#!/usr/bin/env python3
"""Prepare local pilot media assets (raw NASA videos + 1 fps keyframes + resized frames).

Raw media and frames are NOT committed to git (public-domain/CC0 source videos; see
DATASET_MANIFEST.json).  This script re-downloads the small selected videos from the
frozen Stage 15 manifest and extracts compact frames for teacher prompts.

Selected test-split videos (shortest two, independent of train/calib):
  4-H_and_NASA (63.3 s), SpaceToGround (97.1 s)
Default asset dir: <temp>/opencode/gl_assets (override with --assets-dir or GLIMMER_ASSETS_DIR).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

from PIL import Image

RESEARCH_DIR = Path(__file__).resolve().parents[1]
PRIOR = RESEARCH_DIR / "inputs" / "prior"
VIDEO_IDS = ["4-H_and_NASA", "SpaceToGround"]
SELECTED_LICENSES = "Public Domain Mark / CC0 (NASA via Archive.org)"


def default_assets_dir() -> Path:
    env = os.environ.get("GLIMMER_ASSETS_DIR")
    if env:
        return Path(env)
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA", "")
        if base:
            return Path(base) / "Temp" / "opencode" / "gl_assets"
    return Path("/content/gl_assets")


def ffmpeg_exe() -> str:
    try:
        import imageio_ffmpeg
        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and Path(exe).exists():
            return exe
    except Exception:
        pass
    return "ffmpeg"


def download(url: str, dst: Path) -> None:
    if dst.exists() and dst.stat().st_size > 100_000:
        print(f"present {dst.name} ({dst.stat().st_size} bytes)")
        return
    import requests
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_suffix(dst.suffix + ".part")
    with requests.get(url, stream=True, timeout=120) as r:
        r.raise_for_status()
        total = int(r.headers.get("Content-Length") or 0)
        got = 0
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(chunk_size=1 << 20):
                if chunk:
                    f.write(chunk)
                    got += len(chunk)
        tmp.replace(dst)
    print(f"downloaded {dst.name} ({got} bytes)")


def extract_1fps(video: Path, out_dir: Path, duration_s: float, width: int = 448) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    if all((out_dir / f"t{int(t):04d}.jpg").exists() for t in range(0, int(duration_s) + 1)):
        print(f"frames present {out_dir}")
        return
    ff = ffmpeg_exe()
    tmp_pattern = str(out_dir / "raw_%04d.jpg")
    cmd = [ff, "-y", "-loglevel", "error", "-i", str(video),
           "-vf", f"fps=1,scale={width}:-2", tmp_pattern]
    subprocess.run(cmd, check=True)
    # ffmpeg fps=1 frame index 1 corresponds to t=0 (first sampled frame)
    for f in sorted(out_dir.glob("raw_*.jpg")):
        idx = int(f.stem.split("_")[1])
        f.replace(out_dir / f"t{idx - 1:04d}.jpg")
    print(f"extracted {len(list(out_dir.glob('t*.jpg')))} frames to {out_dir}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--assets-dir", default=str(default_assets_dir()))
    ap.add_argument("--video-ids", default=",".join(VIDEO_IDS))
    ap.add_argument("--skip-download", action="store_true")
    args = ap.parse_args()

    root = Path(args.assets_dir)
    root.mkdir(parents=True, exist_ok=True)
    corpus = json.loads((PRIOR / "stage15" / "data" / "video_corpus.json").read_text(encoding="utf-8"))
    by_id = {v["video_id"]: v for v in corpus["videos"]}
    ids = [x.strip() for x in args.video_ids.split(",") if x.strip()]
    manifest = {"schema": "engawa_gl_assets_v1", "assets_dir": str(root), "videos": []}
    for vid in ids:
        v = by_id[vid]
        if v["split"] != "test":
            raise SystemExit(f"pilot must use test-split videos only: {vid} is {v['split']}")
        mp4 = root / "videos" / f"{vid}.mp4"
        if not args.skip_download:
            download(v["download_url"], mp4)
        if not mp4.exists():
            raise SystemExit(f"missing video (use without --skip-download): {mp4}")
        frames_dir = root / "frames_1fps" / vid
        extract_1fps(mp4, frames_dir, float(v["duration_s"]))
        manifest["videos"].append({
            "video_id": vid,
            "split": v["split"],
            "source_url": v["source_url"],
            "download_url": v["download_url"],
            "license": v["license"],
            "duration_s": v["duration_s"],
            "mp4_path": str(mp4),
            "mp4_bytes": mp4.stat().st_size,
            "mp4_sha256": hashlib.sha256(mp4.read_bytes()).hexdigest(),
            "frames_dir": str(frames_dir),
            "n_frames": len(list(frames_dir.glob("t*.jpg"))),
        })
    (root / "ASSET_MANIFEST.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {root / 'ASSET_MANIFEST.json'}")


if __name__ == "__main__":
    main()

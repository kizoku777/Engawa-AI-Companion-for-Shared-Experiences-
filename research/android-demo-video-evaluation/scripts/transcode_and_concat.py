#!/usr/bin/env python3
"""Transcode unedited host-recorded WebM clips to H.264 MP4 and losslessly concat Video B.

NO visual edits, NO crops, NO overlays, NO artificial frame interpolation.
Each raw WebM is converted 1:1 from VP9/WebM to H.264/MP4 (yuv420p, +faststart)
for universal playback.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import imageio_ffmpeg

BASE = Path(r"C:\Users\junca\.gemini\antigravity\scratch\engawa-android-demo-videos")
WEBM_DIR = BASE / "raw" / "_webm"
RAW_DIR = BASE / "raw"
EDITED_DIR = BASE / "edited"
SHOT_DIR = BASE / "screenshots"

CLIPS = [
    "A_solo_game_commentary_3min",
    "B_part1_duo_game_commentary",
    "B_part2_duo_game_commentary",
    "C_user_interruption_3min",
    "D_sudden_twists_2min",
    "E_daily_chat_3min",
    "F_old_vs_new_comparison_2min",
    "G_anim_solo_idle_60s",
    "H_anim_duo_independent_60s",
    "I_anim_duo_banter_sync_120s",
]


def main() -> int:
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    EDITED_DIR.mkdir(parents=True, exist_ok=True)
    SHOT_DIR.mkdir(parents=True, exist_ok=True)

    for name in CLIPS:
        src = WEBM_DIR / f"{name}.webm"
        dst = RAW_DIR / f"{name}.mp4"
        if not src.is_file() or src.stat().st_size == 0:
            print(f"MISSING_OR_EMPTY {src}")
            continue
        cmd = [
            ff, "-y", "-i", str(src),
            "-map", "0:v:0",
            "-c:v", "libx264", "-preset", "fast", "-crf", "20",
            "-pix_fmt", "yuv420p",
            "-movflags", "+faststart",
            str(dst),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0 or not dst.is_file() or dst.stat().st_size == 0:
            print(f"TRANSCODE_FAIL {name}: {res.stderr[-400:]}")
            continue
        # Extract 1 verification keyframe at 15s (or 8s for shorter clips)
        ts = "8" if ("60s" in name) else "20"
        kf = SHOT_DIR / f"kf_{name}.png"
        subprocess.run([ff, "-y", "-ss", ts, "-i", str(dst), "-frames:v", "1", str(kf)], capture_output=True)
        print(f"OK {name}.mp4 ({dst.stat().st_size / (1024*1024):.2f} MB) kf={kf.exists()}")

    # Losslessly concat Video B part 1 + part 2 (zero re-encoding)
    b1 = RAW_DIR / "B_part1_duo_game_commentary.mp4"
    b2 = RAW_DIR / "B_part2_duo_game_commentary.mp4"
    if b1.is_file() and b2.is_file():
        list_file = EDITED_DIR / "concat_B.txt"
        list_file.write_text(
            f"file '{b1.as_posix()}'\nfile '{b2.as_posix()}'\n",
            encoding="utf-8",
        )
        b_out = EDITED_DIR / "B_duo_game_commentary_5min.mp4"
        res = subprocess.run(
            [ff, "-y", "-f", "concat", "-safe", "0", "-i", str(list_file), "-c", "copy", "-movflags", "+faststart", str(b_out)],
            capture_output=True, text=True,
        )
        if res.returncode == 0 and b_out.is_file():
            print(f"CONCAT_OK {b_out.name} ({b_out.stat().st_size / (1024*1024):.2f} MB)")
        else:
            print(f"CONCAT_FAIL: {res.stderr[-400:]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

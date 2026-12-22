#!/usr/bin/env python3
"""Create a small visual audit sheet of sampled extracted subtitle frames (AI visual audit, not human GT)."""
from __future__ import annotations

import json
import random
import subprocess
import sys
from pathlib import Path

import cv2
import imageio_ffmpeg
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
DATASET = Path(r"C:\Users\junca\AppData\Local\Temp\opencode\a6\dataset")
MEDIA = Path(r"C:\Users\junca\AppData\Local\Temp\opencode\a6\media")
OUT = ROOT / "results" / "manual_audit"
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()


def find_video(vid):
    return sorted(MEDIA.glob(f"{vid}*.mp4"))[0]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rows = [json.loads(x) for x in (DATASET / "utterances.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    rng = random.Random(20261223)
    by_vid = {}
    for r in rows:
        by_vid.setdefault(r["video_id"], []).append(r)
    vids = sorted(by_vid)
    picks = []
    # up to 12 videos, 1 random line each, prefer colored modern lines for color verification, plus 2 white
    order = sorted(vids, key=lambda v: (0 if any(x["speaker"] in ("G", "P") for x in by_vid[v]) else 1, v))
    chosen_vids = order[:12]
    for i, vid in enumerate(chosen_vids):
        cand = [r for r in by_vid[vid] if r["ocr_conf"] >= 0.7 and len(r["text"]) >= 4]
        if not cand:
            continue
        picks.append(rng.choice(cand))
    items = []
    crops = []
    for i, r in enumerate(picks, 1):
        vp = find_video(r["video_id"])
        t = (r["start_ms"] + r["end_ms"]) / 2000.0
        outjpg = OUT / f"audit_{i:02d}.jpg"
        cmd = [FFMPEG, "-v", "error", "-ss", f"{t:.3f}", "-i", str(vp), "-frames:v", "1", "-q:v", "2", str(outjpg)]
        subprocess.run(cmd, timeout=90)
        im = cv2.imread(str(outjpg))
        if im is None:
            continue
        h, w = im.shape[:2]
        crop = im[int(h * 0.80):int(h * 0.995), 0:w]
        crop = cv2.resize(crop, (900, int(900 * crop.shape[0] / crop.shape[1])))
        cv2.putText(crop, f"#{i} {r['video_id']} {r['speaker']} {t:.1f}s", (8, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 255), 2, cv2.LINE_AA)
        crops.append(crop)
        items.append({"i": i, "id": r["id"], "video_id": r["video_id"], "time_s": round(t, 2), "speaker": r["speaker"],
                      "extracted_text": r["text"], "ocr_conf": r["ocr_conf"], "style": r["speaker_color"]})
    if crops:
        h = max(c.shape[0] for c in crops)
        canvas = np.full((h * len(crops), 900, 3), 255, dtype=np.uint8)
        y = 0
        for c in crops:
            canvas[y:y + c.shape[0], :c.shape[1]] = c
            y += h
        cv2.imwrite(str(OUT / "audit_sheet.jpg"), canvas, [cv2.IMWRITE_JPEG_QUALITY, 92])
    (OUT / "audit_items.json").write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"items": len(items), "sheet": str(OUT / "audit_sheet.jpg")}, ensure_ascii=False))


if __name__ == "__main__":
    main()

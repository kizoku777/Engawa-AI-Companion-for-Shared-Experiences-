#!/usr/bin/env python3
"""Download pilot videos/audio/metadata to an external media cache (not in git).

Video is capped at <=480p and audio is stored separately for optional VAD
comparison. yt-dlp merges are not required. Existing cached files are reused.
"""
from __future__ import annotations

import glob
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MEDIA = Path(r"C:\Users\junca\AppData\Local\Temp\opencode\a6\media")
PY = sys.executable


def existing(vid: str):
    vids = [p for p in MEDIA.glob(f"{vid}*.mp4") if p.stat().st_size > 100_000]
    auds = [p for p in MEDIA.glob(f"{vid}*.m4a") if p.stat().st_size > 10_000]
    info = MEDIA / f"{vid}.info.json"
    return vids, auds, info


def run_ytdlp(args: list[str]) -> int:
    cmd = [PY, "-m", "yt_dlp", "--js-runtimes", "node", "--no-playlist", "--quiet", "--no-warnings"] + args
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0:
        print("  ERR", (p.stderr or p.stdout)[-400:].replace("\n", " "), flush=True)
    return p.returncode


def main() -> int:
    MEDIA.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((ROOT / "data" / "pilot_manifest.json").read_text(encoding="utf-8"))
    log = []
    for i, row in enumerate(manifest["videos"], 1):
        vid = row["id"]
        url = row["url"]
        vids, auds, info = existing(vid)
        t0 = time.time()
        print(f"[{i}/{len(manifest['videos'])}] {vid} {row['genre']} {row['duration_sec']}s", flush=True)
        if not vids:
            rc = run_ytdlp(["-f", "bv*[height<=480][ext=mp4]/bv*[height<=480]", "--write-info-json",
                            "-o", str(MEDIA / "%(id)s.%(ext)s"), url])
            if rc != 0:
                log.append({"id": vid, "stage": "video", "rc": rc})
                continue
        if not auds:
            run_ytdlp(["-f", "ba[ext=m4a]/ba", "-o", str(MEDIA / "%(id)s.%(ext)s"), url])
        vids, auds, info = existing(vid)
        log.append({
            "id": vid, "video": [p.name for p in vids], "audio": [p.name for p in auds],
            "info": info.exists(), "seconds": round(time.time() - t0, 1),
        })
        print("  ok", log[-1], flush=True)
    (ROOT / "logs" / "download_log.json").write_text(json.dumps({
        "downloaded_at_local": time.strftime("%Y-%m-%d %H:%M:%S"),
        "media_cache": str(MEDIA),
        "items": log,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    missing = [x["id"] for x in log if not x.get("video")]
    print("done missing=", missing)
    return 0 if not missing else 1


if __name__ == "__main__":
    sys.exit(main())

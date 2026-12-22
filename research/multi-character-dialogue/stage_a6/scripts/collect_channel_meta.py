#!/usr/bin/env python3
"""Stage A6 Phase 1: collect public channel metadata (no media/subtitles stored).

Uses the already-installed yt-dlp OSS CLI/API. Only public metadata is written
(json). Raw video/audio/subtitle files are never committed to the repository.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import yt_dlp

CHANNEL_URL = "https://www.youtube.com/@sakuyou"
OUT_DIR = Path(__file__).resolve().parent.parent / "data" / "raw_meta"


def extract(url: str, flat: bool = True) -> dict:
    opts = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "extract_flat": "in_playlist" if flat else False,
        "extractor_args": {"youtube": {"lang": ["ja"]}},
        "ignoreerrors": True,
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        return ydl.extract_info(url, download=False)


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    results = {}
    for name, url in [
        ("channel_videos", CHANNEL_URL + "/videos"),
        ("channel_playlists", CHANNEL_URL + "/playlists"),
        ("channel_shorts", CHANNEL_URL + "/shorts"),
    ]:
        print("extract", name, url, flush=True)
        info = extract(url)
        if not info:
            print("  FAILED", name, flush=True)
            continue
        path = OUT_DIR / f"{name}.json"
        path.write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
        entries = info.get("entries") or []
        print("  entries", len(entries), "->", path, flush=True)
        results[name] = {"entries": len(entries), "title": info.get("title")}
    meta = {
        "collected_at_utc": datetime.now(timezone.utc).isoformat(),
        "channel_url": CHANNEL_URL,
        "tool": "yt-dlp (OSS), public metadata only",
        "results": results,
    }
    (OUT_DIR / "collection_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())

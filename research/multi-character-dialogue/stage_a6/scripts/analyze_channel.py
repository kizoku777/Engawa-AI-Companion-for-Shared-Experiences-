#!/usr/bin/env python3
"""Stage A6 Phase 1 channel audit: summarize public metadata (no media)."""
from __future__ import annotations

import json
import re
import statistics
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw_meta"
OUT = ROOT / "results"

COMP_RE = re.compile(r"総集編|まとめ|全部|全集|全編|compilation", re.I)
BRACKET_RE = re.compile(r"[【\[（(]([^】\]）)]{1,28})[】\]）)]")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    videos = json.loads((RAW / "channel_videos.json").read_text(encoding="utf-8"))
    playlists = json.loads((RAW / "channel_playlists.json").read_text(encoding="utf-8"))
    shorts = json.loads((RAW / "channel_shorts.json").read_text(encoding="utf-8"))
    entries = [e for e in (videos.get("entries") or []) if e.get("id")]
    durs = [int(e.get("duration") or 0) for e in entries]
    comps = [e for e in entries if COMP_RE.search(e.get("title") or "")]
    non_comp = [e for e in entries if e not in comps]
    brackets = Counter()
    for e in entries:
        for m in BRACKET_RE.findall(e.get("title") or ""):
            brackets[m.strip()] += 1
    title_counts = Counter((e.get("title") or "").strip() for e in entries)
    duplicates = [(t, c) for t, c in title_counts.items() if c > 1]
    dup_entries = [e for e in entries if title_counts[(e.get("title") or "").strip()] > 1]

    summary = {
        "channel": videos.get("title"),
        "channel_id": videos.get("channel_id"),
        "channel_description": videos.get("description"),
        "videos_total": len(entries),
        "videos_total_hours": round(sum(durs) / 3600.0, 2),
        "duration_mean_min": round(statistics.mean(durs) / 60.0, 2) if durs else 0,
        "duration_median_min": round(statistics.median(durs) / 60.0, 2) if durs else 0,
        "duration_p95_min": round(sorted(durs)[int(len(durs) * 0.95)] / 60.0, 2) if durs else 0,
        "duration_max_hours": round(max(durs) / 3600.0, 2) if durs else 0,
        "short_videos_under_120s": sum(1 for d in durs if d < 120),
        "compilation_candidates": len(comps),
        "compilation_hours": round(sum(int(e.get("duration") or 0) for e in comps) / 3600.0, 2),
        "non_compilation_videos": len(non_comp),
        "non_compilation_hours": round(sum(int(e.get("duration") or 0) for e in non_comp) / 3600.0, 2),
        "duplicate_title_groups": len(duplicates),
        "duplicate_title_entries": len(dup_entries),
        "duplicate_titles": [{"title": t, "count": c} for t, c in duplicates],
        "playlists_total": len(playlists.get("entries") or []),
        "shorts_total": len(shorts.get("entries") or []),
        "top_bracket_tokens": brackets.most_common(60),
        "playlists": [
            {
                "id": p.get("id"),
                "title": p.get("title"),
                "videos": p.get("playlist_count"),
                "url": p.get("url"),
            }
            for p in (playlists.get("entries") or [])
        ],
    }
    (OUT / "channel_audit.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: summary[k] for k in summary if k not in ("channel_description", "playlists", "top_bracket_tokens", "duplicate_titles")}, ensure_ascii=False, indent=2))
    print("top brackets:", summary["top_bracket_tokens"][:25])
    print("compilations sample:")
    for e in comps[:12]:
        print(" ", e["id"], e.get("duration"), (e.get("title") or "")[:100])
    print("playlists sample:")
    for p in summary["playlists"][:30]:
        print(" ", p["videos"], p["title"])


if __name__ == "__main__":
    main()

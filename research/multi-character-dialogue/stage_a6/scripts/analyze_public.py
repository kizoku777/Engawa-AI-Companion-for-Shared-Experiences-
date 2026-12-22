#!/usr/bin/env python3
"""Compute public vs subscriber-only channel and pilot statistics."""
from __future__ import annotations

import json
import re
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw_meta"
MANIFEST = ROOT / "data" / "pilot_manifest.json"
COMP = re.compile(r"総集編|まとめ|全部|全集|全編|compilation", re.I)
BRACKET = re.compile(r"[【\[（(]([^】\]）)]{1,28})[】\]）)]")


def main() -> None:
    v = json.loads((RAW / "channel_videos.json").read_text(encoding="utf-8"))
    e = [x for x in v["entries"] if x.get("id")]
    pub = [x for x in e if x.get("availability") != "subscriber_only"]
    sub = [x for x in e if x.get("availability") == "subscriber_only"]
    pub_nc = [x for x in pub if not COMP.search(x.get("title") or "")]
    pub_comp = [x for x in pub if COMP.search(x.get("title") or "")]
    pl = json.loads((RAW / "channel_playlists.json").read_text(encoding="utf-8")).get("entries", [])
    shorts = json.loads((RAW / "channel_shorts.json").read_text(encoding="utf-8")).get("entries", [])
    br = {}
    for x in pub:
        for m in BRACKET.findall(x.get("title") or ""):
            k = m.strip()
            br[k] = br.get(k, 0) + 1
    durs = [int(x.get("duration") or 0) for x in pub]
    summary = {
        "channel_title": v.get("title"),
        "channel_id": v.get("channel_id"),
        "public_videos": len(pub),
        "public_hours": round(sum(durs) / 3600.0, 2),
        "public_duration_median_min": round(statistics.median(durs) / 60.0, 2),
        "public_duration_mean_min": round(statistics.mean(durs) / 60.0, 2),
        "public_under_120s": sum(1 for d in durs if d < 120),
        "subscriber_only_videos": len(sub),
        "subscriber_only_hours": round(sum(int(x.get("duration") or 0) for x in sub) / 3600.0, 2),
        "public_compilation_candidates": len(pub_comp),
        "public_compilation_hours": round(sum(int(x.get("duration") or 0) for x in pub_comp) / 3600.0, 2),
        "public_non_compilation_videos": len(pub_nc),
        "public_non_compilation_hours": round(sum(int(x.get("duration") or 0) for x in pub_nc) / 3600.0, 2),
        "public_playlists": len(pl),
        "public_shorts": len(shorts),
        "top_public_bracket_tokens": sorted(br.items(), key=lambda kv: -kv[1])[:40],
        "pilot": json.loads(MANIFEST.read_text(encoding="utf-8")),
    }
    out = ROOT / "results" / "channel_audit.json"
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: summary[k] for k in summary if k not in ("pilot", "top_public_bracket_tokens")}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

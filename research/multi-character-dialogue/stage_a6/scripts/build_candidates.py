#!/usr/bin/env python3
"""Build Phase 1 playlist/candidate listings from public channel metadata."""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw_meta"
OUT = ROOT / "results"

NAME_RE = re.compile(r"茜|ぼす|ふたり|2人|二人|ボイロ|VOICEROID|結月|紲星|琴葉|ずん子|イタコ|きりたん")
GAMES = [
    "7 Days to Die", "EU4", "Heartsofiron4", "HoI4", "Minecraft", "UEBS2",
    "worldbox", "ワールドボックス", "Hydroneer", "Mount & Blade II: Bannerlord",
    "Vampire Survivors", "The Escapists 2", "Planet Coaster 2", "Poly Bridge 3",
    "Escape from Duckov", "Ranch Simulator", "GTA5", "GTA6",
    "kerbal space program2", "Gold Mining Simulator", "Barony", "SCUM",
    "The Long Drive", "DrainSim", "TCG Card Shop Simulator", "Car Dealer Simulator",
    "Zombie Graveyard Simulator", "Supercar Collection Simulator", "War of Dots",
]


def main() -> None:
    v = json.loads((RAW / "channel_videos.json").read_text(encoding="utf-8"))
    e = [x for x in v["entries"] if x.get("id")]
    p = json.loads((RAW / "channel_playlists.json").read_text(encoding="utf-8"))
    pe = p.get("entries", [])
    out = ["PLAYLISTS:"]
    for x in pe:
        out.append(f"- {x.get('title')} | id={x.get('id')} | count={x.get('playlist_count')} | url={x.get('url')}")
    out.append("\nNAME MENTIONS:")
    for x in e:
        t = x.get("title") or ""
        if NAME_RE.search(t):
            out.append(f"- {x['id']} | {x.get('duration')} | {t}")
    out.append("\nCANDIDATES (non-comp, 300-1200s, per game bracket):")
    for g in GAMES:
        rows = []
        for x in e:
            t = x.get("title") or ""
            d = int(x.get("duration") or 0)
            if g.lower() in t.lower() and "総集編" not in t and 300 <= d <= 1200:
                rows.append(x)
        out.append(f"\n## {g} ({len(rows)})")
        for x in rows[:10]:
            d = int(x.get("duration") or 0)
            out.append(f"- {x['id']} | {d//60}m{d%60:02d} | {x.get('title')}")
    (OUT / "channel_candidates.txt").write_text("\n".join(out), encoding="utf-8")
    print("written", len(out), "lines")


if __name__ == "__main__":
    main()

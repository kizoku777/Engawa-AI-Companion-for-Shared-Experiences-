#!/usr/bin/env python3
"""Stage A6 Phase 1: write the 20-video pilot manifest with selection rationale."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw_meta"

PILOT = [
    ("oPwhyT8b6I8", "management_simulation", "strategy/management"),
    ("psKdvJKWUHs", "management_simulation", "management/theme-park"),
    ("EWjUl2cm1co", "management_simulation", "management/automation"),
    ("Fbiketllu88", "management_simulation", "management/card-shop"),
    ("0Xpq9eZfnxg", "management_simulation", "management/mining-sandbox"),
    ("QMtiPZ_ot9g", "strategy", "grand-strategy"),
    ("q3gE4kI3GB0", "daily_life_simulation", "ranch/life-sim"),
    ("8eHNpstJP-w", "survival", "base-defense/survival"),
    ("t99U0-3CSNc", "survival", "open-world/survival"),
    ("Cj3bLyb2C9s", "survival", "dungeon-crawler/roguelike"),
    ("iJ-bmTmmxTc", "survival", "driving/exploration/survival"),
    ("1yqbPc1bCt0", "exploration", "underwater-survival/exploration"),
    ("z0eBUnt9FcM", "exploration", "planet-terraforming/exploration"),
    ("ac568blycuk", "action", "roguelite/action"),
    ("8rIG4OOcGg4", "action", "tactical-action/exploration"),
    ("pKQsEZNpGDY", "strategy", "mass-battle/strategy"),
    ("EBWiiEJ34DQ", "strategy", "god-sim/strategy"),
    ("OvwpAx5hG4s", "puzzle", "physics-bridge-puzzle"),
    ("gbnDUTGH5uU", "puzzle", "physics-destruction-puzzle"),
    ("Fgt-RHCKiCo", "puzzle", "prison-escape-planning/strategy"),
]


def main() -> None:
    channel = json.loads((RAW / "channel_videos.json").read_text(encoding="utf-8"))
    by_id = {e["id"]: e for e in channel["entries"] if e.get("id")}
    rows = []
    for vid, genre, subgenre in PILOT:
        e = by_id.get(vid)
        if not e:
            raise SystemExit(f"missing video id {vid} in channel metadata")
        if e.get("availability") == "subscriber_only":
            raise SystemExit(f"pilot video {vid} is subscriber-only; select a public video")
        rows.append({
            "id": vid,
            "title": e.get("title"),
            "duration_sec": int(e.get("duration") or 0),
            "url": f"https://www.youtube.com/watch?v={vid}",
            "genre": genre,
            "subgenre": subgenre,
        })
    manifest = {
        "schema": "engawa-stage-a6-pilot-manifest-v1",
        "channel": "https://www.youtube.com/@sakuyou",
        "selection": "20 public (non subscriber-only) videos across 7 priority genres; 2+ speaker dialogue prioritized; subscriber-only/private, compilations and shorts excluded; no raw media or subtitles committed to git.",
        "total_duration_sec": sum(r["duration_sec"] for r in rows),
        "total_duration_hours": round(sum(r["duration_sec"] for r in rows) / 3600.0, 2),
        "videos": rows,
    }
    out = ROOT / "data" / "pilot_manifest.json"
    out.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"videos": len(rows), "hours": manifest["total_duration_hours"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()

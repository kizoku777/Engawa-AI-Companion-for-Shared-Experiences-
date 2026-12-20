#!/usr/bin/env python3
"""Build the teacher item list (image paths in ephemeral temp) for gpu/sweb_teacher_run.py (only if a GPU is obtained)."""
from __future__ import annotations

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_TMP = Path(os.environ.get("SWEB_DATA", r"C:\Users\junca\AppData\Local\Temp\opencode\sweb-data"))


def main():
    items = []
    web = ROOT / "data" / "web_capture_manifest.json"
    if web.exists():
        for p in json.loads(web.read_text(encoding="utf-8")).get("pages", []):
            if p.get("screenshot_ok") and p.get("screenshot_path_ephemeral") and Path(p["screenshot_path_ephemeral"]).exists():
                items.append({"id": "web__" + p["id"], "domain": "web", "image_path": p["screenshot_path_ephemeral"],
                              "lang_hint": p.get("lang"), "url_or_source": p.get("url"), "synthetic": False,
                              "lang": p.get("lang"), "category": p.get("category"), "split": p.get("split")})
    syn = ROOT / "data" / "synthetic_sns_manifest.json"
    if syn.exists():
        for s in json.loads(syn.read_text(encoding="utf-8")).get("items", []):
            if s.get("screenshot_ok") and Path(s.get("screenshot_path_ephemeral", "")).exists():
                items.append({"id": "syn__" + s["id"], "domain": "sns", "image_path": s["screenshot_path_ephemeral"],
                              "lang_hint": s["authored_labels"]["lang"], "url_or_source": "synthetic:" + s["id"], "synthetic": True,
                              "lang": s["authored_labels"]["lang"], "scene": s["authored_labels"]["scene"]})
    yt = ROOT / "data" / "youtube_capture_manifest.json"
    if yt.exists():
        for v in json.loads(yt.read_text(encoding="utf-8")).get("videos", []):
            if v.get("thumbnail_sha256") and v.get("thumbnail_path_ephemeral") and Path(v["thumbnail_path_ephemeral"]).exists():
                items.append({"id": "yt__" + v["id"], "domain": "yt", "image_path": v["thumbnail_path_ephemeral"],
                              "lang_hint": v.get("search_hl"), "url_or_source": v.get("url"), "synthetic": False,
                              "lang": v.get("search_hl")})
    out = DATA_TMP / "teacher_items.jsonl"
    out.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in items) + "\n", encoding="utf-8")
    from collections import Counter
    print("wrote", out, len(items), Counter(x["domain"] for x in items))


if __name__ == "__main__":
    main()

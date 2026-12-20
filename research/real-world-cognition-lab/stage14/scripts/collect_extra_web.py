#!/usr/bin/env python3
"""Supplemental real web capture: same-concept pages across languages (for cross-lingual retrieval tests)."""
from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import collect_web_corpus as W  # noqa: E402

EXTRA = [
    ("wiki_en_japan", "https://en.wikipedia.org/wiki/Japan", "en", "encyclopedia", "web", "Wikipedia CC BY-SA 4.0"),
    ("wiki_zh_ja_japan", "https://zh.wikipedia.org/zh-cn/%E6%97%A5%E6%9C%AC", "zh-hans", "encyclopedia", "web", "Wikipedia CC BY-SA 4.0"),
    ("wiki_zh_ja_japan_tw", "https://zh.wikipedia.org/zh-tw/%E6%97%A5%E6%9C%AC", "zh-hant", "encyclopedia", "web", "Wikipedia CC BY-SA 4.0"),
    ("wiki_en_china", "https://en.wikipedia.org/wiki/China", "en", "encyclopedia", "web", "Wikipedia CC BY-SA 4.0"),
    ("wiki_en_taiwan", "https://en.wikipedia.org/wiki/Taiwan", "en", "encyclopedia", "web", "Wikipedia CC BY-SA 4.0"),
]

def main():
    man_path = ROOT / "data" / "web_capture_manifest.json"
    man = json.loads(man_path.read_text(encoding="utf-8"))
    have = {p["id"] for p in man["pages"]}
    web_dir = W.DATA_TMP / "web"; dom_dir = W.DATA_TMP / "dom"
    web_dir.mkdir(parents=True, exist_ok=True); dom_dir.mkdir(parents=True, exist_ok=True)
    for pid, url, lang, cat, split, note in EXTRA:
        if pid in have:
            continue
        png = web_dir / f"{pid}.png"
        ok, sec, err = W.capture(url, png)
        html = W.dump_dom(url)
        dom = W.dom_structure(html)
        rec = {"id": pid, "url": url, "lang": lang, "category": cat, "split": split, "source_note": note,
               "captured_at_jst": time.strftime("%Y-%m-%d %H:%M:%S"), "screenshot_ok": bool(ok),
               "screenshot_bytes": png.stat().st_size if png.exists() else 0,
               "screenshot_sha256": hashlib.sha256(png.read_bytes()).hexdigest() if png.exists() else None,
               "screenshot_path_ephemeral": str(png) if png.exists() else None,
               "capture_seconds": sec, "dom_fetched": bool(html), **dom}
        (dom_dir / f"{pid}.json").write_text(json.dumps({"id": pid, "url": url, "dom": dom}, ensure_ascii=False, indent=1), encoding="utf-8")
        man["pages"].append(rec)
        print(f"[extra] {pid:24s} ok={ok} dom={dom.get('dom_ok')} heads={dom.get('n_headings')} paras={dom.get('n_paragraphs')} t={sec}s", flush=True)
    man["n_pages"] = len(man["pages"])
    man["n_screenshot_ok"] = sum(1 for m in man["pages"] if m["screenshot_ok"])
    man["n_dom_ok"] = sum(1 for m in man["pages"] if m.get("dom_ok"))
    man_path.write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
    print("UPDATED manifest", man["n_pages"], "ok", man["n_screenshot_ok"], "dom", man["n_dom_ok"], flush=True)

if __name__ == "__main__":
    main()

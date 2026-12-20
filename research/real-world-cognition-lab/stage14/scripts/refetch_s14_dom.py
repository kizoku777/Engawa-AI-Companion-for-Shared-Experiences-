#!/usr/bin/env python3
"""Stage 14 fix: re-fetch raw DOM HTML for the 39 new public pages into %TEMP%/opencode/s14-data/dom_raw/<pid>.html
so that DOM-derived weak labels (h1/title/body text/ad-comment regions) are available for new pages.

Collector earlier saved only metadata JSON (dom/<pid>.json) and discarded HTML, which made dom_labels_for() return {}
for new pages and deflated headline/body/retention metrics on them. This refetches the same public URLs once, headless Edge,
no login, no restriction bypass. Raw HTML stays ephemeral (not committed).
"""
from __future__ import annotations

import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import collect_web_corpus as W  # noqa: E402

S14_DATA = Path(os.environ.get("S14_DATA", r"C:\Users\junca\AppData\Local\Temp\opencode\s14-data"))


def main():
    man = json.loads((ROOT / "data" / "web_s14_new_manifest.json").read_text(encoding="utf-8"))
    pages = man.get("pages", [])
    out_dir = S14_DATA / "dom_raw"; out_dir.mkdir(parents=True, exist_ok=True)
    todo = [p for p in pages if p.get("url") and not (out_dir / f"{p['id']}.html").exists()]
    print(f"[refetch] pages={len(pages)} todo={len(todo)}", flush=True)

    def fetch(p):
        t0 = time.time()
        try:
            html = W.dump_dom(p["url"], timeout=22)
        except Exception as e:
            html = ""
            err = repr(e)[:120]
        else:
            err = ""
        if html and len(html) > 500:
            (out_dir / f"{p['id']}.html").write_text(html, encoding="utf-8")
        return {"id": p["id"], "url": p["url"], "ok": bool(html and len(html) > 500), "bytes": len(html or ""), "sec": round(time.time() - t0, 1), "err": err}

    rows = []
    with ThreadPoolExecutor(max_workers=4) as ex:
        for r in ex.map(fetch, todo):
            rows.append(r)
            print(f"[refetch] {r['id']:28s} ok={r['ok']} bytes={r['bytes']} sec={r['sec']} {r['err']}", flush=True)
    have = sum(1 for p in pages if (out_dir / f"{p['id']}.html").exists())
    print(f"[refetch] DONE fetched_now={len(rows)} ok_now={sum(1 for r in rows if r['ok'])} have_html={have}/{len(pages)}", flush=True)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Second pass: save rendered DOM HTML (ephemeral temp only) for captured web pages, for DOM-derived weak labels.

Run after collect_web_corpus.py. Raw HTML is never committed (third-party page text); only derived metrics go to
results/. Outputs: <SWEB_DATA>/dom_raw/<id>.html + <SWEB_DATA>/dom_raw/index.json
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import collect_web_corpus as W  # noqa: E402


def main():
    man = json.loads((ROOT / "data" / "web_capture_manifest.json").read_text(encoding="utf-8"))
    raw_dir = W.DATA_TMP / "dom_raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    index = []
    for p in man["pages"]:
        pid = p["id"]
        fp = raw_dir / f"{pid}.html"
        if fp.exists() and fp.stat().st_size > 500:
            html = fp.read_text(encoding="utf-8", errors="ignore")
        else:
            html = W.dump_dom(p["url"], timeout=25)
            if html:
                fp.write_text(html, encoding="utf-8")
        index.append({"id": pid, "url": p["url"], "dom_html_bytes": len(html.encode("utf-8")),
                      "dom_html_sha256": hashlib.sha256(html.encode("utf-8")).hexdigest() if html else None})
        print(f"[dom] {pid:26s} {len(html)} chars", flush=True)
    (raw_dir / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
    print("DONE dom pass", len(index))


if __name__ == "__main__":
    main()

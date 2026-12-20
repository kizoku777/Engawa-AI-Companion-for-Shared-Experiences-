#!/usr/bin/env python3
"""Phase 3 corpus collector: openly licensed SNS/X/forum screenshots from Wikimedia Commons.

Uses only the public MediaWiki API (no login). Keeps files in an EPHEMERAL temp dir and records
title/license/author/description URL for each file in data/sns_capture_manifest.json.
Filters to Public domain / CC0 / CC BY / CC BY-SA (rejects non-free and unclear licenses).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_TMP = Path(os.environ.get("SWEB_DATA", r"C:\Users\junca\AppData\Local\Temp\opencode\sweb-data"))
UA = {"User-Agent": "EngawaResearch/1.0 (open research; Wikimedia Commons API)"}
OK_LIC = re.compile(r"(public domain|cc0|cc[ -]by(-sa)?([ -]\d\.\d)?)", re.I)

QUERIES = [
    ("twitter_x", "Twitter screenshot"), ("twitter_x", "tweet screenshot"), ("twitter_x", "Twitter mobile website"),
    ("twitter_x", "X Twitter post screenshot"), ("reddit", "Reddit screenshot"), ("reddit", "Reddit post screenshot"),
    ("youtube", "YouTube screenshot"), ("youtube", "YouTube video page screenshot"), ("youtube", "YouTube comments"),
    ("sns_generic", "Instagram screenshot"), ("sns_generic", "Twitter post screenshot"),
]


def api(params):
    url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(params)
    last = None
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers=UA)
            return json.loads(urllib.request.urlopen(req, timeout=30).read().decode("utf-8"))
        except Exception as e:
            last = e
            time.sleep(8 + attempt * 10)
    raise last


def download(url, timeout=30):
    last = None
    for attempt in range(2):
        try:
            req = urllib.request.Request(url, headers=UA)
            return urllib.request.urlopen(req, timeout=timeout).read()
        except Exception as e:
            last = e
            time.sleep(2 + attempt * 4)
    raise last


def write_manifest(items):
    out = {"schema": "engawa-sweb-sns-commons-capture-v1",
           "captured_at_jst": time.strftime("%Y-%m-%d %H:%M:%S"),
           "method": "Wikimedia Commons MediaWiki API search (public); license filter Public domain / CC0 / CC BY / CC BY-SA; derivative thumbnails 824px",
           "raw_policy": "downloaded images remain in ephemeral temp dir; repository stores only metadata/license/hashes",
           "note": "Screenshots of third-party SNS UI/posts; Commons license applies to the upload, user-posted content may have separate terms. Research-only use; no redistribution of images in this repository.",
           "n_images": len(items), "items": items}
    (ROOT / "data" / "sns_capture_manifest.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


def strip_html(s):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", s or "")).strip()


def main():
    sns_dir = DATA_TMP / "sns"
    sns_dir.mkdir(parents=True, exist_ok=True)
    seen, items = set(), []
    for cluster, q in QUERIES:
        try:
            d = api({"action": "query", "format": "json", "generator": "search", "gsrsearch": q, "gsrnamespace": 6,
                     "gsrlimit": 12, "prop": "imageinfo", "iiprop": "url|extmetadata|size|mime", "iiurlwidth": 824})
        except Exception as e:
            print("[sns] api err", q, repr(e)[:120], flush=True)
            continue
        pages = (d.get("query") or {}).get("pages", {})
        got = 0
        for p in sorted(pages.values(), key=lambda x: x.get("index", 99)):
            ii = (p.get("imageinfo") or [{}])[0]
            em = ii.get("extmetadata", {})
            lic = strip_html((em.get("LicenseShortName") or {}).get("value", ""))
            if not OK_LIC.search(lic):
                continue
            mime = ii.get("mime", "")
            if mime not in ("image/png", "image/jpeg", "image/webp"):
                continue
            title = p["title"]
            if title in seen:
                continue
            w, h = ii.get("width", 0), ii.get("height", 0)
            if min(w, h) < 120:
                continue
            art = strip_html((em.get("Artist") or {}).get("value", ""))[:160]
            desc = strip_html((em.get("ImageDescription") or {}).get("value", ""))[:240]
            url = ii.get("thumburl") or ii.get("url")
            if not url:
                continue
            fid = f"{cluster}_{hashlib.md5(title.encode('utf-8')).hexdigest()[:8]}"
            dst = sns_dir / f"{fid}.png"
            if dst.exists() and dst.stat().st_size > 2000:
                raw = dst.read_bytes()
            else:
                try:
                    raw = download(url)
                except Exception as e:
                    print("[sns] dl fail", title[:50], repr(e)[:100], flush=True)
                    continue
                dst.write_bytes(raw)
                time.sleep(0.6)
            items.append({"id": fid, "cluster": cluster, "commons_title": title, "page_url": ii.get("descriptionurl"),
                          "image_url": url, "license": lic, "artist": art, "description": desc,
                          "width": w, "height": h, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
                          "path_ephemeral": str(dst), "captured_at_jst": time.strftime("%Y-%m-%d %H:%M:%S")})
            write_manifest(items)
            seen.add(title)
            got += 1
            if got >= 4 or len(items) >= 28:
                break
        print(f"[sns] {cluster}/{q}: +{got} total={len(items)}", flush=True)
    write_manifest(items)
    print("WROTE sns manifest", len(items), flush=True)


if __name__ == "__main__":
    main()

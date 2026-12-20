#!/usr/bin/env python3
"""Stage 14 data expansion: more openly licensed SNS/forum/YouTube screenshots from Wikimedia Commons (new queries)."""
from __future__ import annotations

import hashlib
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import collect_sns_corpus as S  # noqa: E402

S14_DATA = Path(os.environ.get("S14_DATA", r"C:\Users\junca\AppData\Local\Temp\opencode\s14-data"))

QUERIES = [
    ("twitter_x", "Twitter post screenshot"), ("twitter_x", "tweet screenshot"), ("twitter_x", "X post screenshot"),
    ("twitter_x", "Twitter mobile screenshot"), ("reddit", "Reddit post screenshot"), ("reddit", "Reddit comment screenshot"),
    ("reddit", "subreddit screenshot"), ("youtube", "YouTube video screenshot"), ("youtube", "YouTube comment screenshot"),
    ("youtube", "YouTube channel screenshot"), ("mastodon_bluesky", "Mastodon post screenshot"),
    ("mastodon_bluesky", "Bluesky post screenshot"), ("instagram_threads", "Instagram post screenshot"),
    ("instagram_threads", "Threads post screenshot"), ("other_sns", "TikTok video screenshot"), ("other_sns", "Facebook post screenshot"),
]


def write_manifest(items):
    out = {"schema": "engawa-s14-sns-commons-capture-v1", "captured_at_jst": time.strftime("%Y-%m-%d %H:%M:%S"),
           "method": "Wikimedia Commons MediaWiki API search (public); license filter Public domain / CC0 / CC BY / CC BY-SA; 824px thumbnails",
           "raw_policy": "downloaded images remain ephemeral; repo stores metadata/license/hashes only",
           "note": "Screenshots of third-party SNS UI/posts. Commons upload license does not guarantee rights to user-posted text; research-only, no image redistribution in repo.",
           "n_images": len(items), "items": items}
    (ROOT / "data" / "sns_s14_new_manifest.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


def main():
    sns_dir = S14_DATA / "sns"; sns_dir.mkdir(parents=True, exist_ok=True)
    out_path = ROOT / "data" / "sns_s14_new_manifest.json"
    prev = []
    if out_path.exists():
        try:
            prev = json.loads(out_path.read_text(encoding="utf-8")).get("items", [])
        except Exception:
            prev = []
    seen = {x["commons_title"] for x in prev}
    # also avoid duplicates with old indep manifest
    oldp = ROOT / "inputs" / "prior" / "indep" / "data" / "sns_capture_manifest.json"
    if oldp.exists():
        try:
            seen |= {x["commons_title"] for x in json.loads(oldp.read_text(encoding="utf-8")).get("items", [])}
        except Exception:
            pass
    items = list(prev)
    for cluster, q in QUERIES:
        if len(items) >= 40:
            break
        try:
            d = S.api({"action": "query", "format": "json", "generator": "search", "gsrsearch": q, "gsrnamespace": 6, "gsrlimit": 14,
                       "prop": "imageinfo", "iiprop": "url|extmetadata|size|mime", "iiurlwidth": 824})
        except Exception as e:
            print("[s14-sns] api err", q, repr(e)[:100], flush=True); continue
        pages = (d.get("query") or {}).get("pages", {})
        got = 0
        for p in sorted(pages.values(), key=lambda x: x.get("index", 99)):
            ii = (p.get("imageinfo") or [{}])[0]
            em = ii.get("extmetadata", {})
            lic = S.strip_html((em.get("LicenseShortName") or {}).get("value", ""))
            if not S.OK_LIC.search(lic):
                continue
            if ii.get("mime", "") not in ("image/png", "image/jpeg", "image/webp"):
                continue
            title = p["title"]
            if title in seen:
                continue
            w, h = ii.get("width", 0), ii.get("height", 0)
            if min(w, h) < 120:
                continue
            url = ii.get("thumburl") or ii.get("url")
            if not url:
                continue
            fid = "s14_" + cluster + "_" + hashlib.md5(title.encode("utf-8")).hexdigest()[:8]
            dst = sns_dir / f"{fid}.png"
            if dst.exists() and dst.stat().st_size > 2000:
                raw = dst.read_bytes()
            else:
                try:
                    raw = S.download(url)
                except Exception as e:
                    print("[s14-sns] dl fail", title[:45], repr(e)[:80], flush=True); continue
                dst.write_bytes(raw); time.sleep(0.5)
            items.append({"id": fid, "cluster": cluster, "commons_title": title, "page_url": ii.get("descriptionurl"), "image_url": url,
                          "license": lic, "artist": S.strip_html((em.get("Artist") or {}).get("value", ""))[:160],
                          "description": S.strip_html((em.get("ImageDescription") or {}).get("value", ""))[:240],
                          "width": w, "height": h, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
                          "path_ephemeral": str(dst), "new_stage14": True, "captured_at_jst": time.strftime("%Y-%m-%d %H:%M:%S")})
            write_manifest(items)
            seen.add(title); got += 1
            if got >= 4 or len(items) >= 40:
                break
        print(f"[s14-sns] {cluster}/{q}: +{got} total={len(items)}", flush=True)
    write_manifest(items)
    print("DONE s14 sns", len(items), flush=True)


if __name__ == "__main__":
    main()

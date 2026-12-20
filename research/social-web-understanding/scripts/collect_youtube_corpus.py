#!/usr/bin/env python3
"""Phase 4 corpus collector: public YouTube metadata, thumbnails and (when publicly offered) caption tracks.

No login, no API key, no bypass of access restrictions: uses public search result pages, public oEmbed endpoint,
public thumbnail images and the public caption endpoints through youtube-transcript-api (best-effort).
Only derived metadata and hashes are written into the repository; thumbnails and transcript text stay ephemeral.

Outputs:
  <SWEB_DATA>/yt/<id>.jpg, <SWEB_DATA>/yt/transcript_<id>.json
  data/youtube_capture_manifest.json
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_TMP = Path(os.environ.get("SWEB_DATA", r"C:\Users\junca\AppData\Local\Temp\opencode\sweb-data"))
sys.path.insert(0, os.environ.get("SWEB_PKGS", r"C:\Users\junca\AppData\Local\Temp\opencode\sweb_pkgs"))
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
      "Accept-Language": "ja,en;q=0.8,zh-CN;q=0.6,zh-TW;q=0.5"}

QUERIES = [
    ("ja", "料理 レシピ 簡単"), ("ja", "ニュース 解説 最新"), ("ja", "Python 入門 講座"),
    ("ja", "日本 旅行 vlog"), ("ja", "ゲーム 実況 新作"), ("ja", "英語 勉強 リスニング"),
    ("en", "machine learning lecture"), ("en", "easy cooking recipe"), ("en", "news explainer 2026"),
    ("en", "science documentary"), ("en", "tech product review"), ("en", "history explained"),
    ("zh-Hans", "编程 教程 入门"), ("zh-Hans", "美食 做法 家常菜"), ("zh-Hans", "新闻 解读"),
    ("zh-Hant", "料理 教學 簡單"), ("zh-Hant", "新聞 解說"), ("zh-Hant", "旅遊 vlog 台灣"),
]


def http_get(url: str, timeout: int = 25, headers=None):
    req = urllib.request.Request(url, headers=headers or UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(), r.headers.get("Content-Type", "")


def search_ids(query: str, hl: str, max_n: int = 2):
    q = urllib.parse.quote(query)
    url = f"https://www.youtube.com/results?search_query={q}&hl={hl}"
    try:
        raw, _ = http_get(url, timeout=25)
        html = raw.decode("utf-8", "ignore")
    except Exception as e:
        return [], repr(e)[:120]
    ids = []
    for m in re.finditer(r'"videoId":"([A-Za-z0-9_-]{11})"', html):
        v = m.group(1)
        if v not in ids:
            ids.append(v)
        if len(ids) >= max_n:
            break
    return ids, None


def oembed(vid: str):
    url = f"https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v={vid}&format=json"
    try:
        raw, _ = http_get(url, timeout=20)
        d = json.loads(raw.decode("utf-8", "ignore"))
        return {"title": d.get("title"), "author_name": d.get("author_name"), "author_url": d.get("author_url"),
                "thumbnail_url": d.get("thumbnail_url"), "provider": d.get("provider_name")}
    except Exception as e:
        return {"error": repr(e)[:120]}


def fetch_thumb(vid: str, dst: Path):
    for name in ("maxresdefault.jpg", "hqdefault.jpg", "mqdefault.jpg"):
        try:
            raw, ct = http_get(f"https://i.ytimg.com/vi/{vid}/{name}", timeout=20)
            if len(raw) > 2000:
                dst.write_bytes(raw)
                return name, len(raw), hashlib.sha256(raw).hexdigest()
        except Exception:
            continue
    return None, 0, None


def fetch_transcript(vid: str):
    try:
        from youtube_transcript_api import YouTubeTranscriptApi
    except Exception as e:
        return {"ok": False, "error": repr(e)[:120]}
    langs = ["ja", "en", "zh-Hans", "zh-Hant", "zh-CN", "zh-TW", "zh"]
    try:
        api = YouTubeTranscriptApi()
        try:
            tr = api.fetch(vid, languages=langs)
            segs = [{"start": float(s.start), "duration": float(s.duration), "text": s.text} for s in tr]
            lang = getattr(getattr(tr, "language_code", None), "__str__", lambda: None)()
        except Exception:
            tl = api.list(vid)
            segs, lang = [], None
            for t in tl:
                if t.language_code in langs:
                    got = t.fetch()
                    segs = [{"start": float(s.start), "duration": float(s.duration), "text": s.text} for s in got]
                    lang = t.language_code
                    break
        if not segs:
            return {"ok": False, "error": "no_segments"}
        return {"ok": True, "language_code": lang, "n_segments": len(segs), "segments": segs}
    except Exception as e:
        return {"ok": False, "error": repr(e)[:160]}


def main():
    yt_dir = DATA_TMP / "yt"
    yt_dir.mkdir(parents=True, exist_ok=True)
    seen, items = set(), []
    for hl, q in QUERIES:
        ids, err = search_ids(q, hl, max_n=3)
        print(f"[yt] query={q!r} hl={hl} ids={len(ids)} err={err}", flush=True)
        for vid in ids[:2]:
            if vid in seen:
                continue
            seen.add(vid)
            meta = oembed(vid)
            if "error" in meta or not meta.get("title"):
                print(f"[yt]   skip {vid} (oembed failed: {meta.get('error')})", flush=True)
                continue
            th_name, th_bytes, th_sha = fetch_thumb(vid, yt_dir / f"{vid}.jpg")
            tr = fetch_transcript(vid)
            tr_file = None
            if tr.get("ok"):
                tr_path = yt_dir / f"transcript_{vid}.json"
                tr_path.write_text(json.dumps(tr, ensure_ascii=False), encoding="utf-8")
                tr_file = str(tr_path)
                txt = "".join(s["text"] for s in tr["segments"])
                tr_sha = hashlib.sha256(txt.encode("utf-8")).hexdigest()
                tr_summary = {"ok": True, "language_code": tr.get("language_code"), "n_segments": tr["n_segments"],
                              "chars": len(txt), "duration_s": round(max(s["start"] + s["duration"] for s in tr["segments"]), 1),
                              "text_sha256": tr_sha}
            else:
                tr_summary = {"ok": False, "error": tr.get("error")}
            rec = {"id": vid, "query": q, "search_hl": hl, "url": f"https://www.youtube.com/watch?v={vid}",
                   "title": meta.get("title"), "author_name": meta.get("author_name"), **{k: meta.get(k) for k in ()},
                   "thumbnail_file": th_name, "thumbnail_bytes": th_bytes, "thumbnail_sha256": th_sha,
                   "thumbnail_path_ephemeral": str(yt_dir / f"{vid}.jpg") if th_name else None,
                   "transcript": tr_summary, "transcript_file_ephemeral": tr_file,
                   "captured_at_jst": time.strftime("%Y-%m-%d %H:%M:%S")}
            items.append(rec)
            print(f"[yt]   {vid} {meta.get('title','')[:52]!r} thumb={th_name} tr={tr_summary.get('ok')}({tr_summary.get('language_code', tr_summary.get('error','')[:40])})", flush=True)
    out = {"schema": "engawa-sweb-youtube-capture-v1", "captured_at_jst": time.strftime("%Y-%m-%d %H:%M:%S"),
           "method": "public YouTube search results page + oEmbed + public thumbnails + best-effort public caption fetch (youtube-transcript-api); no login, no API key",
           "raw_policy": "thumbnails and caption text remain in ephemeral temp dir; repository stores only titles/authors/counts/hashes",
           "n_videos": len(items), "n_with_transcript": sum(1 for x in items if x["transcript"].get("ok")),
           "n_with_thumbnail": sum(1 for x in items if x["thumbnail_sha256"]), "videos": items}
    (ROOT / "data" / "youtube_capture_manifest.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("WROTE youtube manifest", len(items), "transcripts", out["n_with_transcript"], flush=True)


if __name__ == "__main__":
    main()

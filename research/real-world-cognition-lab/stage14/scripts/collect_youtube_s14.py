#!/usr/bin/env python3
"""Stage 14 data expansion: additional public YouTube metadata/thumbnails/public caption tracks (new queries, new videos)."""
from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import collect_youtube_corpus as Y  # noqa: E402

S14_DATA = Path(os.environ.get("S14_DATA", r"C:\Users\junca\AppData\Local\Temp\opencode\s14-data"))
Y.DATA_TMP = S14_DATA

QUERIES = [
    ("ja", "筋トレ 初心者 自宅"), ("ja", "時短 作り置き レシピ"), ("ja", "AI 最新 解説"),
    ("ja", "北海道 旅行 冬"), ("ja", "英語 発音 練習"), ("ja", "投資 初心者 解説"), ("ja", "DIY 日曜大工"),
    ("en", "space documentary 4k"), ("en", "python tutorial for beginners"), ("en", "productivity habits"),
    ("en", "history of rome explained"), ("en", "photography tips"), ("en", "home workout no equipment"),
    ("zh-Hans", "科技 评测 手机"), ("zh-Hans", "旅游 攻略 日本"), ("zh-Hans", "编程 入门 教程"), ("zh-Hans", "健身 入门"),
    ("zh-Hant", "美食 食譜 家常"), ("zh-Hant", "開箱 評測 3C"), ("zh-Hant", "旅遊 攻略 京都"), ("zh-Hant", "投資 理財 入門"),
]


def main():
    yt_dir = S14_DATA / "yt"; yt_dir.mkdir(parents=True, exist_ok=True)
    out_path = ROOT / "data" / "youtube_s14_new_manifest.json"
    prev = {}
    if out_path.exists():
        try:
            prev = {v["id"]: v for v in json.loads(out_path.read_text(encoding="utf-8")).get("videos", [])}
        except Exception:
            prev = {}
    # avoid duplicates with old indep manifest
    old_ids = set()
    oldp = ROOT / "inputs" / "prior" / "indep" / "data" / "youtube_capture_manifest.json"
    if oldp.exists():
        try:
            old_ids = {v["id"] for v in json.loads(oldp.read_text(encoding="utf-8")).get("videos", [])}
        except Exception:
            pass
    seen = set(prev.keys()) | old_ids
    items = dict(prev)
    for hl, q in QUERIES:
        ids, err = Y.search_ids(q, hl, max_n=3)
        print(f"[s14-yt] query={q!r} hl={hl} ids={len(ids)} err={err}", flush=True)
        for vid in ids[:2]:
            if vid in seen:
                continue
            seen.add(vid)
            meta = Y.oembed(vid)
            if "error" in meta or not meta.get("title"):
                print(f"[s14-yt]   skip {vid} (oembed failed)", flush=True)
                continue
            th_name, th_bytes, th_sha = Y.fetch_thumb(vid, yt_dir / f"{vid}.jpg")
            tr = Y.fetch_transcript(vid)
            tr_file = None
            if tr.get("ok"):
                tr_path = yt_dir / f"transcript_{vid}.json"
                tr_path.write_text(json.dumps(tr, ensure_ascii=False), encoding="utf-8")
                tr_file = str(tr_path)
                txt = "".join(s["text"] for s in tr["segments"])
                tr_summary = {"ok": True, "language_code": tr.get("language_code"), "n_segments": tr["n_segments"], "chars": len(txt),
                              "duration_s": round(max(s["start"] + s["duration"] for s in tr["segments"]), 1),
                              "text_sha256": hashlib.sha256(txt.encode("utf-8")).hexdigest()}
            else:
                tr_summary = {"ok": False, "error": tr.get("error")}
            items[vid] = {"id": vid, "query": q, "search_hl": hl, "url": f"https://www.youtube.com/watch?v={vid}",
                          "title": meta.get("title"), "author_name": meta.get("author_name"),
                          "thumbnail_file": th_name, "thumbnail_bytes": th_bytes, "thumbnail_sha256": th_sha,
                          "thumbnail_path_ephemeral": str(yt_dir / f"{vid}.jpg") if th_name else None,
                          "transcript": tr_summary, "transcript_file_ephemeral": tr_file, "new_stage14": True,
                          "captured_at_jst": time.strftime("%Y-%m-%d %H:%M:%S")}
            print(f"[s14-yt]   {vid} {(meta.get('title') or '')[:48]!r} thumb={th_name} tr={tr_summary.get('ok')}({tr_summary.get('language_code', str(tr_summary.get('error', ''))[:36])})", flush=True)
            out = {"schema": "engawa-s14-youtube-capture-v1", "method": "public search results + oEmbed + public thumbnails + best-effort public captions; no login/key",
                   "raw_policy": "thumbnails/transcript text remain ephemeral; repo stores metadata/hashes only",
                   "n_videos": len(items), "n_with_transcript": sum(1 for x in items.values() if x["transcript"].get("ok")),
                   "n_with_thumbnail": sum(1 for x in items.values() if x.get("thumbnail_sha256")), "videos": list(items.values())}
            out_path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("DONE s14 yt", len(items), "transcripts", sum(1 for x in items.values() if x["transcript"].get("ok")), flush=True)


if __name__ == "__main__":
    main()

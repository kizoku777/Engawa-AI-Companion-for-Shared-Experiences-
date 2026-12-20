#!/usr/bin/env python3
"""Stage 14 data expansion: capture new real public web pages (train = wiki-family sites; eval = non-wiki sites incl. unknown designs).

New captures go to %TEMP%/opencode/s14-data (ephemeral); repository stores only manifest/hashes/derived features.
Incremental manifest: data/web_s14_new_manifest.json.
"""
from __future__ import annotations

import hashlib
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
W.DATA_TMP = S14_DATA  # redirect raw outputs

# id, url, lang, category, split_group, source_note
PAGES = [
    # ---- train group: wiki-family (weak supervision for students; site-disjoint from eval) ----
    ("s14_wiki_ja_ai", "https://ja.wikipedia.org/wiki/%E4%BA%BA%E5%B7%A5%E7%9F%A5%E8%83%BD", "ja", "encyclopedia", "train_wiki", "Wikipedia CC BY-SA 4.0"),
    ("s14_wiki_ja_tokyo", "https://ja.wikipedia.org/wiki/%E6%9D%B1%E4%BA%AC", "ja", "encyclopedia", "train_wiki", "Wikipedia CC BY-SA 4.0"),
    ("s14_wiki_ja_tetsudo", "https://ja.wikipedia.org/wiki/%E9%89%84%E9%81%93", "ja", "encyclopedia", "train_wiki", "Wikipedia CC BY-SA 4.0"),
    ("s14_wiki_ja_python", "https://ja.wikipedia.org/wiki/Python", "ja", "encyclopedia", "train_wiki", "Wikipedia CC BY-SA 4.0"),
    ("s14_wiki_ja_ramen", "https://ja.wikipedia.org/wiki/%E3%83%A9%E3%83%BC%E3%83%A1%E3%83%B3", "ja", "encyclopedia", "train_wiki", "Wikipedia CC BY-SA 4.0"),
    ("s14_wiki_en_javascript", "https://en.wikipedia.org/wiki/JavaScript", "en", "encyclopedia", "train_wiki", "Wikipedia CC BY-SA 4.0"),
    ("s14_wiki_en_photosynthesis", "https://en.wikipedia.org/wiki/Photosynthesis", "en", "encyclopedia", "train_wiki", "Wikipedia CC BY-SA 4.0"),
    ("s14_wiki_en_roman_empire", "https://en.wikipedia.org/wiki/Roman_Empire", "en", "encyclopedia", "train_wiki", "Wikipedia CC BY-SA 4.0"),
    ("s14_wiki_en_python", "https://en.wikipedia.org/wiki/Python_(programming_language)", "en", "encyclopedia", "train_wiki", "Wikipedia CC BY-SA 4.0"),
    ("s14_wiki_zh_bicycle", "https://zh.wikipedia.org/zh-cn/%E8%87%AA%E8%A1%8C%E8%BD%A6", "zh-hans", "encyclopedia", "train_wiki", "Wikipedia CC BY-SA 4.0"),
    ("s14_wiki_zh_tea", "https://zh.wikipedia.org/zh-cn/%E8%8C%B6", "zh-hans", "encyclopedia", "train_wiki", "Wikipedia CC BY-SA 4.0"),
    ("s14_wiki_zh_tw_tea", "https://zh.wikipedia.org/zh-tw/%E8%8C%B6", "zh-hant", "encyclopedia", "train_wiki", "Wikipedia CC BY-SA 4.0"),
    ("s14_wiki_zh_tw_bicycle", "https://zh.wikipedia.org/zh-tw/%E8%87%AA%E8%A1%8C%E8%BB%8A", "zh-hant", "encyclopedia", "train_wiki", "Wikipedia CC BY-SA 4.0"),
    ("s14_wikibooks_ja_cookbook", "https://ja.wikibooks.org/wiki/%E6%96%99%E7%90%86%E6%9C%AC", "ja", "textbook", "train_wiki", "Wikibooks CC BY-SA 4.0"),
    ("s14_wikinews_en_main", "https://en.wikinews.org/wiki/Main_Page", "en", "news_wiki", "train_wiki", "Wikinews CC BY 2.5"),
    # ---- eval group: non-wiki sites (site-disjoint from train) ----
    ("s14_jma_ja", "https://www.jma.go.jp/jma/index.html", "ja", "government", "eval_web", "Japan Meteorological Agency public page (ephemeral only)"),
    ("s14_nhk_easy", "https://www3.nhk.or.jp/news/easy/", "ja", "news", "eval_web", "NHK News Web Easy public page (ephemeral only)"),
    ("s14_utokyo_ja", "https://www.u-tokyo.ac.jp/ja/index.html", "ja", "university", "eval_web", "Univ. of Tokyo public page (ephemeral only)"),
    ("s14_kantei_ja", "https://www.kantei.go.jp/", "ja", "government", "eval_web", "Prime Minister's Office public page (ephemeral only)"),
    ("s14_python_org", "https://www.python.org/", "en", "tech_community", "eval_web", "Python.org public page (ephemeral only)"),
    ("s14_python_docs_tutorial", "https://docs.python.org/3/tutorial/index.html", "en", "technical_docs", "eval_web", "Python docs public page (ephemeral only)"),
    ("s14_nasa_home", "https://www.nasa.gov/", "en", "government_science", "eval_web", "NASA public page (ephemeral only)"),
    ("s14_gnu_bash_manual", "https://www.gnu.org/software/bash/manual/bash.html", "en", "technical_docs", "eval_web", "GNU Bash manual public page"),
    ("s14_kernel_org", "https://www.kernel.org/", "en", "tech_community", "eval_unknown", "Linux Kernel public page"),
    ("s14_debian_org", "https://www.debian.org/", "en", "tech_community", "eval_web", "Debian public page"),
    ("s14_mozilla_org", "https://www.mozilla.org/en-US/", "en", "tech_community", "eval_web", "Mozilla public page"),
    ("s14_sqlite_docs", "https://www.sqlite.org/docs.html", "en", "technical_docs", "eval_unknown", "SQLite public docs"),
    ("s14_w3c_home", "https://www.w3.org/", "en", "standards", "eval_unknown", "W3C public page"),
    ("s14_wikipedia_portal", "https://www.wikipedia.org/", "en", "portal", "eval_web", "Wikipedia portal (site-disjoint from *.wikipedia.org articles)"),
    ("s14_so_git_undo", "https://stackoverflow.com/questions/927358/how-do-i-undo-the-most-recent-local-commits-in-git", "en", "qa", "eval_web", "Stack Overflow public page (ephemeral only)"),
    ("s14_mdn_css", "https://developer.mozilla.org/en-US/docs/Web/CSS", "en", "technical_docs", "eval_web", "MDN public docs (ephemeral only)"),
    ("s14_gov_cn", "https://www.gov.cn/", "zh-hans", "government", "eval_web", "Chinese government public page (ephemeral only)"),
    ("s14_xinhua", "http://www.news.cn/", "zh-hans", "news", "eval_web", "Xinhua public page (ephemeral only)"),
    ("s14_pku", "https://www.pku.edu.cn/", "zh-hans", "university", "eval_web", "Peking University public page (ephemeral only)"),
    ("s14_tsinghua", "https://www.tsinghua.edu.cn/", "zh-hans", "university", "eval_web", "Tsinghua public page (ephemeral only)"),
    ("s14_gov_tw", "https://www.gov.tw/", "zh-hant", "government", "eval_unknown", "Taiwan government portal (ephemeral only)"),
    ("s14_ntu_tw", "https://www.ntu.edu.tw/", "zh-hant", "university", "eval_web", "National Taiwan University public page (ephemeral only)"),
    ("s14_pts_tw", "https://www.pts.org.tw/", "zh-hant", "news_media", "eval_web", "PTS Taiwan public page (ephemeral only)"),
    ("s14_udn_tw", "https://udn.com/news/index", "zh-hant", "news", "eval_web", "United Daily News public page (ephemeral only)"),
]


def main():
    web_dir = S14_DATA / "web"; dom_dir = S14_DATA / "dom"
    web_dir.mkdir(parents=True, exist_ok=True); dom_dir.mkdir(parents=True, exist_ok=True)
    out_path = ROOT / "data" / "web_s14_new_manifest.json"
    prev = {}
    if out_path.exists():
        try:
            prev = {p["id"]: p for p in json.loads(out_path.read_text(encoding="utf-8")).get("pages", [])}
        except Exception:
            prev = {}
    pages = dict(prev)
    for pid, url, lang, cat, split, note in PAGES:
        if pid in pages and pages[pid].get("screenshot_ok"):
            continue
        png = web_dir / f"{pid}.png"
        with ThreadPoolExecutor(max_workers=2) as ex:
            f_png = ex.submit(W.capture, url, png)
            f_dom = ex.submit(W.dump_dom, url)
            ok, sec, err = f_png.result()
            html = f_dom.result()
        dom = W.dom_structure(html)
        (dom_dir / f"{pid}.json").write_text(json.dumps({"id": pid, "url": url, "dom": dom}, ensure_ascii=False, indent=1), encoding="utf-8")
        pages[pid] = {"id": pid, "url": url, "lang": lang, "category": cat, "split_group": split, "source_note": note,
                      "captured_at_jst": time.strftime("%Y-%m-%d %H:%M:%S"), "screenshot_ok": bool(ok),
                      "screenshot_bytes": png.stat().st_size if png.exists() else 0,
                      "screenshot_sha256": hashlib.sha256(png.read_bytes()).hexdigest() if png.exists() else None,
                      "screenshot_path_ephemeral": str(png) if png.exists() else None,
                      "capture_seconds": sec, "dom_fetched": bool(html), "new_stage14": True, **dom}
        out = {"schema": "engawa-s14-web-capture-v1", "capture_method": W.__doc__.splitlines()[0] if W.__doc__ else "",
               "raw_policy": "PNG/DOM remain ephemeral; repo stores metadata/hashes/derived features only",
               "n_pages": len(pages), "n_screenshot_ok": sum(1 for p in pages.values() if p.get("screenshot_ok")),
               "pages": list(pages.values())}
        out_path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"[s14-web] {pid:28s} ok={ok} dom={dom.get('dom_ok')} heads={dom.get('n_headings')} paras={dom.get('n_paragraphs')} t={sec}s", flush=True)
    print("DONE s14 web", len(pages), flush=True)


if __name__ == "__main__":
    main()

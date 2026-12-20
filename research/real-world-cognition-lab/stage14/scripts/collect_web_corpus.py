#!/usr/bin/env python3
"""Phase 2/4/5 corpus collector (real public web pages, no login, no scraping restrictions bypassed).

Captures each URL with headless Microsoft Edge (mobile-size viewport 412x915 @2x -> PNG) and extracts DOM-derived
weak structure labels (title/headings/paragraphs/nav/link/possible-ad/comment containers) as an upper-bound
"structured metadata available" reference. Raw screenshots and DOM text are kept in an EPHEMERAL temp directory
(SWEB_DATA, default %TEMP%/opencode/sweb-data); the repository only stores manifests, hashes and derived features
(no third-party page text or screenshots are committed).

Outputs (in SWEB_DATA and research/data):
  <SWEB_DATA>/web/<id>.png, <SWEB_DATA>/dom/<id>.json
  data/web_capture_manifest.json   (metadata, hashes, DOM-derived counts, license/capture notes)
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_TMP = Path(os.environ.get("SWEB_DATA", r"C:\Users\junca\AppData\Local\Temp\opencode\sweb-data"))
EDGE = os.environ.get("SWEB_EDGE", r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
sys.path.insert(0, os.environ.get("SWEB_PKGS", r"C:\Users\junca\AppData\Local\Temp\opencode\sweb_pkgs"))

PAGES = [
    # id, url, lang, category, split, source/license note
    ("wiki_ja_japan", "https://ja.wikipedia.org/wiki/%E6%97%A5%E6%9C%AC", "ja", "encyclopedia", "web", "Wikipedia CC BY-SA 4.0"),
    ("wiki_ja_shinkansen", "https://ja.wikipedia.org/wiki/%E6%96%B0%E5%B9%B9%E7%B7%9A", "ja", "encyclopedia", "web", "Wikipedia CC BY-SA 4.0"),
    ("wiki_ja_uchu", "https://ja.wikipedia.org/wiki/%E5%AE%87%E5%AE%99", "ja", "science", "web", "Wikipedia CC BY-SA 4.0"),
    ("asahi_home", "https://www.asahi.com/", "ja", "news", "web", "Asahi Shimbun public page (copyrighted; ephemeral only)"),
    ("itmedia_news", "https://www.itmedia.co.jp/news/", "ja", "tech_news", "web", "ITmedia public page (copyrighted; ephemeral only)"),
    ("yahoo_news", "https://news.yahoo.co.jp/", "ja", "news_aggregator", "web", "Yahoo News Japan public page (ephemeral only)"),
    ("hatena_bookmark", "https://b.hatena.ne.jp/", "ja", "social_bookmark", "unknown", "Hatena Bookmark public page (ephemeral only)"),
    ("zenn_home", "https://zenn.dev/", "ja", "tech_blog", "web", "Zenn public page (ephemeral only)"),
    ("aozora_home", "https://www.aozora.gr.jp/", "ja", "ebook", "web", "Aozora Bunko public domain e-books"),
    ("wiki_en_ai", "https://en.wikipedia.org/wiki/Artificial_intelligence", "en", "encyclopedia", "web", "Wikipedia CC BY-SA 4.0"),
    ("wiki_en_climate", "https://en.wikipedia.org/wiki/Climate_change", "en", "encyclopedia", "web", "Wikipedia CC BY-SA 4.0"),
    ("bbc_news", "https://www.bbc.com/news", "en", "news", "web", "BBC public page (copyrighted; ephemeral only)"),
    ("hackernews", "https://news.ycombinator.com/", "en", "social_forum", "web", "Hacker News public page (ephemeral only)"),
    ("stackoverflow_11227809", "https://stackoverflow.com/questions/11227809/why-is-processing-a-sorted-array-faster-than-processing-an-unsorted-array", "en", "qa", "web", "Stack Overflow public page (CC BY-SA 4.0 user content; ephemeral only)"),
    ("mdn_js", "https://developer.mozilla.org/en-US/docs/Web/JavaScript", "en", "technical_docs", "web", "MDN public docs (CC BY-SA 2.5; ephemeral only)"),
    ("github_repo", "https://github.com/kizoku777/Engawa-AI-Companion-for-Shared-Experiences-", "en", "code_host", "web", "GitHub public repo page (ephemeral only)"),
    ("gutenberg_home", "https://www.gutenberg.org/", "en", "ebook", "web", "Project Gutenberg public domain e-books"),
    ("wiki_zh_ai", "https://zh.wikipedia.org/zh-cn/%E4%BA%BA%E5%B7%A5%E6%99%BA%E8%83%BD", "zh-hans", "encyclopedia", "web", "Wikipedia CC BY-SA 4.0"),
    ("wiki_zh_china", "https://zh.wikipedia.org/zh-cn/%E4%B8%AD%E5%9B%BD", "zh-hans", "encyclopedia", "web", "Wikipedia CC BY-SA 4.0"),
    ("people_cn", "http://www.people.com.cn/", "zh-hans", "news", "web", "People's Daily public page (ephemeral only)"),
    ("chinanews", "https://www.chinanews.com.cn/", "zh-hans", "news", "web", "China News public page (ephemeral only)"),
    ("wiki_zh_tw_ai", "https://zh.wikipedia.org/zh-tw/%E4%BA%BA%E5%B7%A5%E6%99%BA%E6%85%A7", "zh-hant", "encyclopedia", "web", "Wikipedia CC BY-SA 4.0"),
    ("wiki_zh_tw_taiwan", "https://zh.wikipedia.org/zh-tw/%E8%87%BA%E7%81%A3", "zh-hant", "encyclopedia", "web", "Wikipedia CC BY-SA 4.0"),
    ("cna_tw", "https://www.cna.com.tw/", "zh-hant", "news", "web", "CNA Taiwan public page (ephemeral only)"),
    ("wikinews_ja", "https://ja.wikinews.org/", "ja", "news_wiki", "web", "Wikinews CC BY 2.5"),
    ("wikibooks_en", "https://en.wikibooks.org/wiki/Main_Page", "en", "textbook", "web", "Wikibooks CC BY-SA 4.0"),
    ("gnu_home", "https://www.gnu.org/", "en", "unknown_site", "unknown", "GNU public page (ephemeral only)"),
    ("wikidata_q42", "https://www.wikidata.org/wiki/Q42", "en", "unknown_site", "unknown", "Wikidata CC0"),
    ("archive_org", "https://archive.org/", "en", "unknown_site", "unknown", "Internet Archive public page (ephemeral only)"),
    ("simple_wiki", "https://simple.wikipedia.org/wiki/Main_Page", "en", "unknown_site", "unknown", "Wikipedia CC BY-SA 4.0"),
]

AD_RE = re.compile(r"(^|[\s_-])(ad|ads|advert|advertisement|sponsor|sponsored|promo|banner)([\s_-]|$)", re.I)
NAV_RE = re.compile(r"(^|[\s_-])(nav|navbar|menu|header|footer|sidebar|breadcrumb|toolbar)([\s_-]|$)", re.I)
COMMENT_RE = re.compile(r"comment|reply|replies|discussion|thread", re.I)
COOKIE_RE = re.compile(r"cookie|consent|gdpr|privacy|newsletter|subscribe|signin|login|paywall", re.I)


def edge_profile() -> str:
    p = Path(tempfile.gettempdir()) / f"sweb_edge_{uuid.uuid4().hex[:8]}"
    p.mkdir(parents=True, exist_ok=True)
    return str(p)


def _run_edge(cmd, timeout: int, stdout_target=None):
    """Run Edge without pipe-blocking from child processes; kill process tree on timeout."""
    out = open(stdout_target, "wb") if stdout_target else subprocess.DEVNULL
    try:
        p = subprocess.Popen(cmd, stdout=out, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
        try:
            p.wait(timeout=timeout)
            return p.returncode
        except subprocess.TimeoutExpired:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
            try:
                p.wait(timeout=5)
            except Exception:
                pass
            return -9
    finally:
        if stdout_target:
            out.close()


def capture(url: str, png: Path, timeout: int = 28):
    prof = edge_profile()
    cmd = [EDGE, "--headless=new", "--disable-gpu", "--no-first-run", "--hide-scrollbars", "--disable-extensions",
           "--disable-background-networking", f"--user-data-dir={prof}", "--window-size=412,915",
           "--force-device-scale-factor=2", "--virtual-time-budget=5000", f"--screenshot={png}", url]
    t0 = time.time()
    rc = _run_edge(cmd, timeout)
    ok = png.exists() and png.stat().st_size > 3000
    return ok, round(time.time() - t0, 1), f"rc={rc}"


def dump_dom(url: str, timeout: int = 28) -> str:
    prof = edge_profile()
    tmp = Path(tempfile.gettempdir()) / f"sweb_dom_{uuid.uuid4().hex[:8]}.html"
    cmd = [EDGE, "--headless=new", "--disable-gpu", "--no-first-run", "--disable-extensions",
           "--disable-background-networking", f"--user-data-dir={prof}", "--virtual-time-budget=5000", "--dump-dom", url]
    rc = _run_edge(cmd, timeout, stdout_target=str(tmp))
    try:
        html = tmp.read_text(encoding="utf-8", errors="ignore") if tmp.exists() else ""
    finally:
        try:
            tmp.unlink()
        except Exception:
            pass
    return html


def dom_structure(html: str) -> dict:
    try:
        from bs4 import BeautifulSoup
    except Exception:
        return {"dom_ok": False}
    soup = BeautifulSoup(html or "", "lxml")
    for tag in soup(["script", "style", "noscript", "svg"]):
        tag.decompose()
    title = (soup.title.get_text(" ", strip=True) if soup.title else "")[:200]
    lang = ""
    if soup.html and soup.html.get("lang"):
        lang = soup.html.get("lang")
    heads = []
    for sel in ("h1", "h2", "h3"):
        for h in soup.find_all(sel)[:15]:
            t = h.get_text(" ", strip=True)
            if t:
                heads.append({"level": sel, "text": t[:160]})
    paras = [p.get_text(" ", strip=True)[:300] for p in soup.find_all("p") if p.get_text(strip=True)]
    regions = {"ad": 0, "nav": 0, "comment": 0, "cookie": 0, "main": 0, "article": 0}
    for el in soup.find_all(True):
        cls = " ".join(el.get("class") or []) + " " + (el.get("id") or "")
        if not cls.strip():
            continue
        if AD_RE.search(cls):
            regions["ad"] += 1
        if NAV_RE.search(cls):
            regions["nav"] += 1
        if COMMENT_RE.search(cls):
            regions["comment"] += 1
        if COOKIE_RE.search(cls):
            regions["cookie"] += 1
    regions["main"] = len(soup.find_all("main"))
    regions["article"] = len(soup.find_all("article"))
    links = soup.find_all("a")
    imgs = soup.find_all("img")
    # article-ish body candidate text (for DOM-available upper bound, not committed)
    body = ""
    root = soup.find("article") or soup.find("main") or soup.body
    if root is not None:
        body = "\n".join(x.get_text(" ", strip=True) for x in root.find_all(["h1", "h2", "h3", "p", "li"]) if x.get_text(strip=True))
    return {"dom_ok": True, "dom_title": title, "html_lang": lang, "h1h2h3": heads, "n_headings": len(heads),
            "n_paragraphs": len(paras), "n_links": len(links), "n_images": len(imgs), "regions": regions,
            "body_chars": len(body), "body_text_sha256": hashlib.sha256(body.encode("utf-8")).hexdigest()}


def main():
    web_dir = DATA_TMP / "web"
    dom_dir = DATA_TMP / "dom"
    web_dir.mkdir(parents=True, exist_ok=True)
    dom_dir.mkdir(parents=True, exist_ok=True)
    manifest = []
    from concurrent.futures import ThreadPoolExecutor
    for pid, url, lang, cat, split, note in PAGES:
        print(f"[web] capturing {pid} ...", flush=True)
        png = web_dir / f"{pid}.png"
        with ThreadPoolExecutor(max_workers=2) as ex:
            f_png = ex.submit(capture, url, png)
            f_dom = ex.submit(dump_dom, url)
            ok, sec, err = f_png.result()
            html = f_dom.result()
        dom = dom_structure(html)
        rec = {"id": pid, "url": url, "lang": lang, "category": cat, "split": split, "source_note": note,
               "captured_at_jst": time.strftime("%Y-%m-%d %H:%M:%S"), "screenshot_ok": bool(ok),
               "screenshot_bytes": png.stat().st_size if png.exists() else 0,
               "screenshot_sha256": hashlib.sha256(png.read_bytes()).hexdigest() if png.exists() else None,
               "screenshot_path_ephemeral": str(png) if png.exists() else None,
               "capture_seconds": sec, "dom_fetched": bool(html), **dom}
        (dom_dir / f"{pid}.json").write_text(json.dumps({"id": pid, "url": url, "dom": dom, "dom_html_sha256": hashlib.sha256(html.encode("utf-8")).hexdigest()}, ensure_ascii=False, indent=1), encoding="utf-8")
        manifest.append(rec)
        print(f"[web] {pid:26s} ok={ok} dom={dom.get('dom_ok')} heads={dom.get('n_headings')} paras={dom.get('n_paragraphs')} links={dom.get('n_links')} t={sec}s", flush=True)
    out = {"schema": "engawa-sweb-web-capture-v1", "captured_at_jst": time.strftime("%Y-%m-%d %H:%M:%S"),
           "capture_method": "Microsoft Edge headless (412x915 CSS px, device scale 2, 7s virtual time budget)",
           "raw_policy": "PNG screenshots and DOM text remain in ephemeral temp dir; repository stores only derived metadata/hashes",
           "n_pages": len(manifest), "n_screenshot_ok": sum(1 for m in manifest if m["screenshot_ok"]),
           "n_dom_ok": sum(1 for m in manifest if m.get("dom_ok")), "pages": manifest}
    (ROOT / "data" / "web_capture_manifest.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("WROTE manifest", len(manifest), "ok", out["n_screenshot_ok"], "dom", out["n_dom_ok"], flush=True)


if __name__ == "__main__":
    main()

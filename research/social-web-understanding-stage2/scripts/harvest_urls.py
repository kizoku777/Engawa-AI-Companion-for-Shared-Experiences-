"""Harvest candidate public URLs for real-screen capture (no login, no scraping behind auth; public pages only)."""
from __future__ import annotations

import json
import re
import time
import urllib.parse
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
H = {"User-Agent": "EngawaStage2Research/1.0 (public screen understanding research; non-commercial)"}
SESSION = requests.Session()
SESSION.headers.update(H)


def get(url, **kw):
    kw.setdefault("timeout", 25)
    for attempt in range(2):
        try:
            return SESSION.get(url, **kw)
        except Exception:
            time.sleep(1)
    return None


def wiki_titles(lang: str, queries: list[str], need: int = 15) -> list[str]:
    out: list[str] = []
    for q in queries:
        time.sleep(0.8)
        r = get(f"https://{lang}.wikipedia.org/w/api.php", params={
            "action": "query", "list": "search", "srsearch": q, "srlimit": 12, "format": "json", "srnamespace": 0})
        if not r or not r.ok:
            continue
        for x in r.json().get("query", {}).get("search", []):
            t = x["title"]
            if not any(t in o for o in out) and ":" not in t:
                out.append(t)
            if len(out) >= need:
                return out
    return out


def main():
    items = []
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    def add(cat, lang, url, source, license_note, storage="derived_only", meta=None):
        items.append({"category": cat, "lang": lang, "url": url, "source": source,
                      "license_note": license_note, "storage": storage, "harvested_at": now, "meta": meta or {}})

    # ---------- Web: real Wikipedia articles (CC BY-SA 4.0) ----------
    wiki_queries = {
        "ja": ["図書館", "鉄道", "科学", "料理"],
        "en": ["library", "railway", "science", "cooking"],
        "zh-Hant": ["圖書館", "鐵路", "科學", "料理"],
        "zh-Hans": ["图书馆", "铁路", "科学", "料理"],
    }
    wiki_counts = {}
    for lang, qs in wiki_queries.items():
        wiki_lang = "zh" if lang.startswith("zh") else lang
        titles = wiki_titles(wiki_lang, qs, 15)
        if lang == "zh-Hant":
            for t in titles:
                add("web", lang, "https://zh.wikipedia.org/zh-tw/" + urllib.parse.quote(t.replace(" ", "_")),
                    "Wikipedia (zh.wikipedia.org)", "CC BY-SA 4.0; screenshot attribution in manifest", "repo_committable",
                    {"title": t, "site": "wikipedia"})
        elif lang == "zh-Hans":
            for t in titles:
                add("web", lang, "https://zh.wikipedia.org/zh-cn/" + urllib.parse.quote(t.replace(" ", "_")),
                    "Wikipedia (zh.wikipedia.org)", "CC BY-SA 4.0; screenshot attribution in manifest", "repo_committable",
                    {"title": t, "site": "wikipedia"})
        else:
            for t in titles:
                add("web", lang, f"https://{lang}.wikipedia.org/wiki/" + urllib.parse.quote(t.replace(" ", "_")),
                    "Wikipedia", "CC BY-SA 4.0; screenshot attribution in manifest", "repo_committable",
                    {"title": t, "site": "wikipedia"})
        wiki_counts[lang] = len(titles)
    print("wiki", wiki_counts)

    # ---------- Web extras: arXiv abstracts + OSS docs (4 langs) ----------
    r = get("https://export.arxiv.org/api/query", params={
        "search_query": "cat:cs.CL OR cat:cs.CV", "start": 0, "max_results": 10,
        "sortBy": "submittedDate", "sortOrder": "descending"})
    if r and r.ok:
        ids = re.findall(r"<id>http://arxiv.org/abs/([^<]+)</id>", r.text)
        for aid in ids[:8]:
            add("web", "en", f"https://arxiv.org/abs/{aid}", "arXiv API/abstract page",
                "arXiv abstract page; paper license varies; screenshot not committed", "derived_only", {"arxiv_id": aid})
    docs_urls = {
        "en": [("Python docs json", "https://docs.python.org/3/library/json.html"), ("MDN JavaScript", "https://developer.mozilla.org/en-US/docs/Web/JavaScript")],
        "ja": [("Python docs json ja", "https://docs.python.org/ja/3/library/json.html"), ("MDN JavaScript ja", "https://developer.mozilla.org/ja/docs/Web/JavaScript")],
        "zh-Hant": [("Python docs zh-tw", "https://docs.python.org/zh-tw/3/library/json.html"), ("MDN JavaScript zh-TW", "https://developer.mozilla.org/zh-TW/docs/Web/JavaScript")],
        "zh-Hans": [("Python docs zh-cn", "https://docs.python.org/zh-cn/3/library/json.html"), ("MDN JavaScript zh-CN", "https://developer.mozilla.org/zh-CN/docs/Web/JavaScript")],
    }
    for lang, rows in docs_urls.items():
        for name, u in rows:
            add("web", lang, u, "public documentation", "documentation site terms; screenshot not committed" if "python" in u or "mozilla" in u else "reference",
                "derived_only", {"title": name})

    # ---------- Unknown sites/apps (public web apps; mobile browser) ----------
    unknown = {
        "ja": [
            ("OpenStreetMap 東京駅", "https://www.openstreetmap.org/search?query=" + urllib.parse.quote("東京駅")),
            ("Wiktionary 図書館", "https://ja.wiktionary.org/wiki/" + urllib.parse.quote("図書館")),
            ("Wikimedia Commons ja", "https://commons.wikimedia.org/wiki/Project:Main_Page?uselang=ja"),
            ("goo辞書", "https://dictionary.goo.ne.jp/word/" + urllib.parse.quote("図書館")),
            ("tenki.jp", "https://tenki.jp/"),
            ("e-Gov 法令検索", "https://laws.e-gov.go.jp/law/325AC0000000105"),
            ("国会図書館サーチ", "https://ndlsearch.ndl.go.jp/"),
            ("NHK ニュース", "https://www3.nhk.or.jp/news/"),
            ("気象庁 天気予報", "https://www.jma.go.jp/bosai/forecast/"),
            ("J-STAGE", "https://www.jstage.jst.go.jp/browse/"),
            ("Yahoo! JAPAN", "https://www.yahoo.co.jp/"),
            ("Yahoo!天気", "https://weather.yahoo.co.jp/weather/"),
        ],
        "en": [
            ("OpenStreetMap London", "https://www.openstreetmap.org/search?query=" + urllib.parse.quote("London")),
            ("Wiktionary library", "https://en.wiktionary.org/wiki/library"),
            ("Wikimedia Commons en", "https://commons.wikimedia.org/wiki/Project:Main_Page?uselang=en"),
            ("Merriam-Webster", "https://www.merriam-webster.com/dictionary/library"),
            ("weather.gov", "https://www.weather.gov/"),
            ("GitHub OmniParser", "https://github.com/microsoft/OmniParser"),
            ("PubMed", "https://pubmed.ncbi.nlm.nih.gov/"),
            ("Hacker News", "https://news.ycombinator.com/"),
            ("Internet Archive", "https://archive.org/"),
            ("BBC News", "https://www.bbc.com/news"),
            ("NASA", "https://www.nasa.gov/"),
            ("Stack Overflow", "https://stackoverflow.com/questions"),
        ],
        "zh-Hant": [
            ("OpenStreetMap 台北車站", "https://www.openstreetmap.org/search?query=" + urllib.parse.quote("台北車站")),
            ("Wiktionary 圖書館", "https://zh.wiktionary.org/wiki/" + urllib.parse.quote("圖書館")),
            ("Wikimedia Commons zh-TW", "https://commons.wikimedia.org/wiki/Project:Main_Page?uselang=zh-tw"),
            ("教育部重編國語辭典", "https://dict.revised.moe.edu.tw/"),
            ("中央氣象署", "https://www.cwa.gov.tw/"),
            ("中央社", "https://www.cna.com.tw/"),
            ("臺北旅遊網", "https://www.travel.taipei/"),
            ("臺灣大學", "https://www.ntu.edu.tw/"),
            ("故宮博物院", "https://www.npm.gov.tw/"),
            ("政府入口網", "https://www.gov.tw/"),
            ("維基百科 zh-tw", "https://zh.wikipedia.org/zh-tw/" + urllib.parse.quote("臺灣")),
            ("Yahoo奇摩新聞", "https://tw.news.yahoo.com/"),
        ],
        "zh-Hans": [
            ("OpenStreetMap 北京站", "https://www.openstreetmap.org/search?query=" + urllib.parse.quote("北京站")),
            ("Wiktionary 图书馆", "https://zh.wiktionary.org/zh-hans/" + urllib.parse.quote("图书馆")),
            ("Wikimedia Commons zh-cn", "https://commons.wikimedia.org/wiki/Project:Main_Page?uselang=zh-cn"),
            ("汉典", "https://www.zdic.net/"),
            ("中国天气网", "https://www.weather.com.cn/"),
            ("中国政府网", "https://www.gov.cn/"),
            ("人民网", "https://www.people.com.cn/"),
            ("清华大学", "https://www.tsinghua.edu.cn/"),
            ("中国科学院", "https://www.cas.cn/"),
            ("新华网", "https://www.xinhuanet.com/"),
            ("百度百科", "https://baike.baidu.com/item/" + urllib.parse.quote("图书馆")),
            ("知乎", "https://www.zhihu.com/explore"),
        ],
    }
    for lang, rows in unknown.items():
        for name, u in rows:
            add("unknown_site", lang, u, "public web app/site (mobile browser)", "site terms; screenshot not committed; derived fixture only",
                "derived_only", {"title": name})

    # ---------- SNS: X public embeds + Mastodon tag RSS ----------
    xids = []
    # 1) Wikipedia list of most-retweeted tweets (wikitext)
    r = get("https://en.wikipedia.org/w/api.php", params={
        "action": "query", "prop": "revisions", "rvslots": "main", "rvprop": "content",
        "titles": "List of most-retweeted tweets", "format": "json", "formatversion": 2})
    if r and r.ok:
        try:
            wt = r.json()["query"]["pages"][0]["revisions"][0]["slots"]["main"]["content"]
            for tid in re.findall(r"(?:twitter|x)\.com/[A-Za-z0-9_]+/status/(\d{15,25})", wt):
                if tid not in xids:
                    xids.append(tid)
        except Exception as e:
            print("x list parse fail", e)
    # 1b) direct HTML of the list page also contains tweet links
    rr = get("https://en.wikipedia.org/wiki/List_of_most-retweeted_tweets")
    if rr and rr.ok:
        for tid in re.findall(r"(?:twitter|x)\.com/[A-Za-z0-9_]+/status/(\d{15,25})", rr.text):
            if tid not in xids:
                xids.append(tid)
    print("x ids from retweeted list", len(xids))
    # 2) wikipedia wikitext search per language
    for wl, lang in [("en", "en"), ("ja", "ja"), ("zh", "zh-Hant")]:
        q = 'insource:/twitter\\.com\\/[A-Za-z0-9_]+\\/status\\/[0-9]+/'
        r = get(f"https://{wl}.wikipedia.org/w/api.php", params={
            "action": "query", "list": "search", "srsearch": q, "srlimit": 25, "format": "json"})
        titles = [x["title"] for x in r.json().get("query", {}).get("search", [])] if r and r.ok else []
        print("x search", wl, "titles", len(titles))
        for t in titles[:20]:
            rr = get(f"https://{wl}.wikipedia.org/w/api.php", params={
                "action": "query", "prop": "revisions", "rvslots": "main", "rvprop": "content",
                "titles": t, "format": "json", "formatversion": 2})
            if not rr or not rr.ok:
                continue
            try:
                wt = rr.json()["query"]["pages"][0]["revisions"][0]["slots"]["main"]["content"]
            except Exception:
                continue
            for tid in re.findall(r"(?:twitter|x)\.com/[A-Za-z0-9_]+/status/(\d{15,25})", wt):
                if tid not in xids:
                    xids.append((tid, lang))
    # separate id/lang pairs: standardize
    norm_x = []
    seen = set()
    for x in xids:
        if isinstance(x, tuple):
            tid, lang = x
        else:
            tid, lang = x, "en"
        if tid not in seen:
            seen.add(tid)
            norm_x.append((tid, lang))
    print("x ids total", len(norm_x), "ja", sum(1 for _, l in norm_x if l == "ja"), "zh", sum(1 for _, l in norm_x if l == "zh-Hant"))
    # capture up to 60 X candidates; lang parameter controls UI; actual text language detected later
    for tid, lang in norm_x[:70]:
        add("x_sns", lang, f"https://platform.twitter.com/embed/Tweet.html?dnt=true&id={tid}&lang={lang}",
            "X public post embed (platform.twitter.com official embed; no login)", "X/Twitter terms; user content; screenshot not committed",
            "derived_only", {"subtype": "x_embed", "tweet_id": tid})
    # 3) Mastodon public tag RSS across languages
    tags = {
        "ja": ["日本語", "雑談", "科学", "技術"],
        "en": ["science", "technology", "books", "art"],
        "zh-Hant": ["繁體中文", "臺灣", "科技", "藝術"],
        "zh-Hans": ["中文", "科技", "科学", "读书"],
    }
    for lang, tlist in tags.items():
        urls = []
        for tag in tlist:
            u = "https://mastodon.social/tags/" + urllib.parse.quote(tag) + ".rss"
            r = get(u)
            if not r or not r.ok:
                continue
            for link in re.findall(r"https?://[^\s<>\"]+/@[^/\s<>\"]+/\d+", r.text):
                if link not in urls:
                    urls.append(link)
        pick = urls[:28]
        print("masto", lang, "candidates", len(pick))
        for link in pick:
            add("x_sns", lang, link, "Mastodon public tag RSS -> public status page", "Mastodon/user content; screenshot not committed",
                "derived_only", {"subtype": "mastodon"})

    (DATA / "url_candidates.json").write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    from collections import Counter
    print("TOTAL candidates", len(items), Counter((x["category"], x["lang"]) for x in items))


if __name__ == "__main__":
    main()

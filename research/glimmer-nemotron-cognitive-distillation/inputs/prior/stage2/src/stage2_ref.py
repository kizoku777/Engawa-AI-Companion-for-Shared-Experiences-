"""Build DOM-derived independent reference labels for real-screen evaluation (no teacher VLM involved)."""
from __future__ import annotations

import json
import re
import time
import unicodedata
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"

UI_NOISE = {
    "youtube", "アプリを開く", "ミュートを解除", "チャンネル登録", "共有", "その他", "保存", "高評価",
    "低評価", "コメント", "視聴回数", "字幕", "設定", "全画面表示", "開く", "メニュー",
    "sign in", "subscribe", "share", "save", "open app", "mute", "unmute", "comments",
    "登录", "訂閱", "订阅", "分享", "打开应用", "アプリで開く", "次へ", "戻る",
}


def norm_text(s: str) -> str:
    s = (s or "").encode("utf-8", "ignore").decode("utf-8")
    s = unicodedata.normalize("NFKC", s).lower()
    return re.sub(r"\s+", " ", s).strip()


def norm_compact(s: str) -> str:
    return re.sub(r"\s+", "", norm_text(s))


def host_of(url: str) -> str:
    try:
        return urlparse(url).netloc.lower().replace("www.", "")
    except Exception:
        return ""


def extract_refs(x: dict) -> dict:
    dom = x.get("dom") or {}
    lines = [norm_text(l.get("text", "")) for l in dom.get("lines", [])]
    lines = [l for l in lines if l]
    text = "\n".join(lines)
    low = text.lower()
    title = norm_text(x.get("page_title", ""))
    url = x.get("final_url") or x["url"]
    host = host_of(url)
    kind = x.get("source_kind") or x["category"]
    attr = ""
    source_type = "unknown"
    article_title = title
    if kind == "x_embed":
        m = re.search(r"(?:twitter|x)\.com/([A-Za-z0-9_]{1,20})", " ".join(a.get("href", "") for a in dom.get("anchors", [])))
        if not m:
            m = re.search(r"@([A-Za-z0-9_]{2,20})", text)
        if m:
            attr = "@" + m.group(1).lower(); source_type = "x_handle"
        # story text: lines after author line
        post_lines = [l for l in lines if not l.startswith("@") and "follow" not in l and "reply" not in l and "read " not in l]
        if post_lines:
            article_title = " ".join(post_lines[:2])[:180]
    elif kind == "mastodon":
        m = re.match(r"https?://([^/]+)/@([^/?#]+)", url)
        if m:
            attr = f"@{m.group(2).lower()}@{m.group(1).lower()}"; source_type = "mastodon_handle"
        if ":" in title:
            article_title = title.split(":", 1)[1].strip().strip('"“”')
    elif x["category"] == "youtube":
        # channel: @handle in anchors/text, or /channel/ link
        handles = []
        for a in dom.get("anchors", []):
            h = a.get("href", "")
            mm = re.search(r"youtube\.com/(@[A-Za-z0-9_.\-]+|channel/[A-Za-z0-9_\-]+|c/[A-Za-z0-9_.\-]+)", h)
            if mm:
                handles.append(mm.group(1))
        if not handles:
            handles = re.findall(r"@[A-Za-z0-9_.\-]{3,40}", text)
        if handles:
            attr = handles[0]; source_type = "youtube_channel"
        # remove trailing - YouTube
        t = re.sub(r"\s*-\s*YouTube\s*$", "", x.get("page_title", ""), flags=re.I)
        article_title = norm_text(t)
    elif kind == "wikipedia":
        m = re.match(r"(.+?)\s*[-–]\s*Wikipedia\s*$", x.get("page_title", ""), flags=re.I)
        article_title = norm_text(m.group(1) if m else x.get("page_title", ""))
        attr = f"wikipedia:{article_title}"; source_type = "article_title"
    elif kind == "arxiv":
        m = re.search(r"\[(\d{4}\.\d{4,5})", title)
        aid = m.group(1) if m else (re.search(r"/abs/([^/?#]+)", url).group(1) if re.search(r"/abs/([^/?#]+)", url) else "")
        attr = f"arxiv:{aid}" if aid else article_title; source_type = "arxiv_id"
        article_title = re.sub(r"^\[[^\]]+\]\s*", "", x.get("page_title", ""))
        article_title = re.sub(r"\s*[-–]\s*arXiv.*$", "", article_title, flags=re.I)
        article_title = norm_text(article_title)
    else:
        # web docs / unknown site
        article_title = norm_text(re.sub(r"\s*[-|–]\s*.*$", "", x.get("page_title", ""))) or title
        attr = host if host else article_title
        source_type = "site_host" if host else "page_title"

    # important reference lines: content-bearing long lines, dedup, exclude UI/Cookie boilerplate
    boiler = re.compile(r"(cookie|プライバシー|利用規約|ログイン|sign in|log in|accept all|同意|訂閱|订阅|ニュースレター|newsletter|all rights reserved|©)", re.I)
    cands = []
    for l in lines:
        if len(l) < 12 or l in UI_NOISE or l.startswith("#"):
            continue
        if boiler.search(l):
            continue
        if l == title or l == article_title:
            continue
        cands.append(l)
    # unique preserving order
    seen = set(); uniq = []
    for c in cands:
        if c not in seen:
            seen.add(c); uniq.append(c)
    important = sorted(uniq, key=lambda s: -len(norm_compact(s)))[:4]
    if article_title and len(article_title) >= 6 and article_title not in important:
        important = [article_title] + important[:3]
    # main region text if available
    regional_main = []
    for reg in (dom.get("regions") or {}).get("main", [])[:2]:
        if reg.get("text"):
            regional_main.append(norm_text(reg["text"]))
    return {
        "reference_attribution": attr,
        "reference_attribution_type": source_type,
        "reference_article_title": article_title,
        "reference_page_title": title,
        "reference_host": host,
        "reference_important_lines": important,
        "reference_lines": lines,
        "reference_text": text,
        "reference_text_norm": norm_compact(text),
        "reference_main_text": " ".join(regional_main),
        "n_reference_lines": len(lines),
        "ref_language": x["language"],
    }


def main():
    screens = json.loads((DATA / "real_screens.json").read_text(encoding="utf-8"))
    refs = {}
    for x in screens:
        refs[x["screen_id"]] = extract_refs(x)
    (DATA / "reference_screens.json").write_text(json.dumps(refs, ensure_ascii=False, indent=1), encoding="utf-8")
    have_attr = sum(1 for r in refs.values() if r["reference_attribution"])
    print("screens", len(refs), "with ref attribution", have_attr)
    for cat in ["x_sns", "youtube", "web", "unknown_site"]:
        sub = [(x, refs[x["screen_id"]]) for x in screens if x["category"] == cat]
        ha = sum(1 for _, r in sub if r["reference_attribution"])
        bykind = Counter((x["source_kind"], bool(r["reference_attribution"])) for x, r in sub)
        print(cat, len(sub), "attr", ha, bykind)
    for cat in ["x_sns", "youtube", "web", "unknown_site"]:
        for x in [s for s in screens if s["category"] == cat][:2]:
            r = refs[x["screen_id"]]
            print("EX", cat, x["screen_id"], "attr=", r["reference_attribution"][:50], "title=", r["reference_article_title"][:50], "imp0=", (r["reference_important_lines"][0][:50] if r["reference_important_lines"] else ""))


if __name__ == "__main__":
    main()

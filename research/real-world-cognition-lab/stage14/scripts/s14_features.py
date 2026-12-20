#!/usr/bin/env python3
"""Stage 14 shared feature/loader library (CPU; no paid API)."""
from __future__ import annotations

import json
import os
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

PKGS = os.environ.get("SWEB_PKGS", r"C:\Users\junca\AppData\Local\Temp\opencode\sweb_pkgs")
if Path(PKGS).exists() and PKGS not in sys.path:
    sys.path.insert(0, PKGS)

ROOT = Path(__file__).resolve().parents[1]
OLD_DATA = Path(os.environ.get("SWEB_DATA", r"C:\Users\junca\AppData\Local\Temp\opencode\sweb-data"))
NEW_DATA = Path(os.environ.get("S14_DATA", r"C:\Users\junca\AppData\Local\Temp\opencode\s14-data"))

CJK = r"\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uac00-\ud7af"
CJK_RUN = re.compile(f"[{CJK}]+")
WORD = re.compile(r"[a-z0-9]{2,}")
AD_RE = re.compile(r"(advertisement|sponsored|promoted|promo\b|広告|スポンサー|推广|廣告|赞助|贊助|プロモーション|提供[：:])", re.I)
COOKIE_RE = re.compile(r"(cookie|consent|プライバシー|個人情報|隐私|隱私|同意する|同意|accept all|manage (consent|cookies)|そのまま同意|同意して|允许所有|接受所有|同意並|我同意)", re.I)
COMMENT_RE = re.compile(r"(comments?|コメント|评论|評論|reply|返信|回复|回覆|replies|discussion|スレッド)", re.I)


def norm(s: str) -> str:
    return unicodedata.normalize("NFKC", s or "").lower()


def strip_cjk_spaces(s: str) -> str:
    return re.sub(f"(?<=[{CJK}])\\s+(?=[{CJK}])", "", s or "")


def tokens(s: str) -> set[str]:
    t = norm(s)
    out = set(WORD.findall(t))
    for run in CJK_RUN.findall(t):
        if len(run) == 1:
            out.add(run)
        else:
            out.update(run[i:i + 2] for i in range(len(run) - 1))
    return out


def f1(a: set, b: set) -> tuple[float, float, float]:
    if not a and not b:
        return 1.0, 1.0, 1.0
    tp = len(a & b); p = tp / max(1, len(a)); r = tp / max(1, len(b))
    return p, r, (2 * p * r / max(1e-9, p + r))


def containment(part: set, whole: set) -> float:
    return len(part & whole) / len(part) if part else 0.0


def load_indep_manifest() -> dict:
    p = ROOT / "inputs" / "prior" / "indep" / "data"
    out = {}
    for name in ("web_capture_manifest.json", "youtube_capture_manifest.json", "synthetic_sns_manifest.json", "sns_capture_manifest.json"):
        fp = p / name
        if fp.exists():
            out[name] = json.loads(fp.read_text(encoding="utf-8"))
    return out


def ocr_load(job_id: str):
    for d in (NEW_DATA / "ocr", OLD_DATA / "ocr"):
        fp = d / f"{job_id}.json"
        if fp.exists():
            try:
                return json.loads(fp.read_text(encoding="utf-8"))
            except Exception:
                return None
    return None


def ocr_text(rec) -> str:
    if not rec or rec.get("error"):
        return ""
    if "lines" in rec and isinstance(rec["lines"], list):
        out = []
        for l in rec["lines"]:
            if isinstance(l, dict):
                out.append(str(l.get("text") or ""))
            elif isinstance(l, (list, tuple)) and len(l) >= 1:
                out.append(str(l[0]))
        return " ".join(out)
    return rec.get("text") or ""


def ocr_lines_norm(rec):
    """Normalize OCR records from tesseract.js ({lines:[{text,conf,bbox}]}) or RapidOCR ({lines:[{text,score,bbox}]}) to [{text,conf,bbox:{x0,y0,x1,y1},h}]."""
    if not rec or rec.get("error"):
        return []
    out = []
    for l in rec.get("lines") or []:
        if not isinstance(l, dict):
            continue
        t = str(l.get("text") or "").strip()
        if not t:
            continue
        b = l.get("bbox")
        if isinstance(b, dict):
            x0, y0, x1, y1 = float(b.get("x0", 0)), float(b.get("y0", 0)), float(b.get("x1", 0)), float(b.get("y1", 0))
        elif isinstance(b, (list, tuple)) and len(b) == 4:
            x0, y0, x1, y1 = [float(x) for x in b]
        else:
            box = l.get("box")
            if box:
                xs = [float(p[0]) for p in box]; ys = [float(p[1]) for p in box]
                x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
            else:
                x0 = y0 = x1 = y1 = 0.0
        conf = l.get("conf", l.get("score", 0.0))
        try:
            conf = float(conf)
        except Exception:
            conf = 0.0
        if l.get("score") is not None and 0 <= conf <= 1:
            conf = conf * 100.0  # normalize rapidocr score to 0-100
        out.append({"text": t, "conf": conf, "x0": x0, "y0": y0, "x1": x1, "y1": y1, "h": max(1.0, y1 - y0), "w": max(1.0, x1 - x0)})
    out.sort(key=lambda l: (l["y0"], l["x0"]))
    return out


CHROME_RE = re.compile(r"(wikipedia|wikimedia|wikibooks|wikinews|wikidata|menu|navigation|jump to|検索|ログイン|アカウントを作成|donate|寄付|ツール|sidebar|personal tools|namespaces|views|read|edit|history|トーク|履歴|閲覧|編集|ソースを表示|cookie|consent|プライバシー|個人情報|隐私|隱私|同意|accept all)", re.I)


def heading_heuristic(lines, img_w, img_h, min_conf=30.0):
    """Heuristic C (font-rank) headline picker on normalized OCR lines."""
    ls = [l for l in lines if l["conf"] >= min_conf and len(strip_cjk_spaces(l["text"])) >= 2]
    if not ls:
        return None
    hs = sorted(l["h"] for l in ls); med = hs[len(hs) // 2]
    best = None; best_score = -1.0
    for l in ls:
        t = strip_cjk_spaces(l["text"]).strip()
        n = len(t)
        if n < 4 or n > 120:
            continue
        rel = l["h"] / max(1.0, med)
        if rel < 1.15:
            continue
        top = max(0.0, 1.0 - l["y0"] / (0.6 * img_h)) if img_h else 0.0
        sc = rel * (l["conf"] / 100.0) * (0.6 + 0.4 * top)
        if sc > best_score:
            best, best_score = l, sc
    return best


def dom_labels_for(pid: str) -> dict:
    """DOM-derived weak labels from ephemeral dom_raw html (old sweb-data or new s14-data)."""
    from bs4 import BeautifulSoup
    for d in (NEW_DATA / "dom_raw", OLD_DATA / "dom_raw"):
        fp = d / f"{pid}.html"
        if fp.exists():
            html = fp.read_text(encoding="utf-8", errors="ignore")
            soup = BeautifulSoup(html, "lxml")
            for tag in soup(["script", "style", "noscript", "svg"]):
                tag.decompose()
            title = soup.title.get_text(" ", strip=True) if soup.title else ""
            h1s = [h.get_text(" ", strip=True) for h in soup.find_all("h1") if h.get_text(strip=True)]
            root = soup.find("article") or soup.find("main") or soup.body
            body = []
            if root is not None:
                for x in root.find_all(["h1", "h2", "h3", "p", "li"]):
                    t = x.get_text(" ", strip=True)
                    if t and len(t) >= 2:
                        body.append(t)
            reg = Counter()
            for el in soup.find_all(True):
                cls = " ".join(el.get("class") or []) + " " + (el.get("id") or "")
                if not cls.strip():
                    continue
                if re.search(r"(^|[\s_-])(ad|ads|advert|sponsor|promo|banner)([\s_-]|$)", cls, re.I) or AD_RE.search(cls):
                    reg["ad"] += 1
                if re.search(r"cookie|consent", cls, re.I) or COOKIE_RE.search(cls):
                    reg["cookie"] += 1
                if re.search(r"comment|reply|disqus", cls, re.I) or COMMENT_RE.search(cls):
                    reg["comment"] += 1
            return {"title": title, "h1": h1s[0] if h1s else "", "body_text": "\n".join(body), "reg": dict(reg)}
    # fallback: metadata-only DOM JSON saved by collect_web_s14.py (title / headings / regions; no body text)
    jp = NEW_DATA / "dom" / f"{pid}.json"
    if jp.exists():
        try:
            dom = json.loads(jp.read_text(encoding="utf-8")).get("dom", {})
            heads = dom.get("h1h2h3") or []
            h1 = next((h.get("text", "") for h in heads if h.get("level") == "h1"), "")
            if not h1 and heads:
                h1 = heads[0].get("text", "")
            return {"title": dom.get("dom_title", "") or "", "h1": h1, "body_text": "", "reg": dom.get("regions", {}) or {}, "meta_only": True}
        except Exception:
            pass
    return {}

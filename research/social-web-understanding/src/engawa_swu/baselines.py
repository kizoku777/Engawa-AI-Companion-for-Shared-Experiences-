"""Simple baseline proxies (A: current-Engawa-style text/gist baseline,
B: existing technology direct OCR/DOM text dump without prompt isolation).

These are research proxies on the same synthetic replay fixtures, NOT executions
of the Android Engawa app or of any external product.
"""
from __future__ import annotations

import re
import time

from .parsing import ParsedBlock, View
from .pipeline import ItemResult, Observation, _bounds, _is_handle_line_x
from .teacher import HANDLE_RE
from .textutil import content_tokens, detect_injection, normalize_text

_PROMO = ["promoted", "sponsored", "広告", "廣告", "广告"]
_SUBS = ["subscribers", "登録者", "訂閱者", "订阅者"]


def keyword_domain(view: View, level: str = "B") -> tuple[str, float]:
    """Naive surface keyword domain classifier for baseline proxies."""
    blocks = [b for b in view.blocks if not b.hidden and b.source != "dom_alt"]
    txt = "\n".join(b.text for b in blocks)
    low = txt.lower()
    has_asr = any(b.source == "asr" for b in blocks)
    has_html = view.has_html or bool(view.html and view.allow_dom)
    if level == "A":
        if has_asr or any(k in txt for k in _SUBS) or any(k in low for k in ["views", "subscribe", "視聴回数", "觀看次數", "观看次数", "登録", "訂閱", "订阅"]):
            return "youtube", 0.7
        if (not has_html) and (any(b.text.strip().startswith("@") for b in blocks) or "↳" in txt or "reposts" in low or any(k in txt for k in ["リポスト", "轉貼", "转发"])):
            return "x", 0.7
        if has_html:
            if "def summarize" in low or "delta =" in low or "sd_before" in low:
                return "tech", 0.65
            return "web", 0.65
        if "@" in txt:
            return "x", 0.5
        return "web", 0.4
    # level B: more complete keyword table but still no trained model
    scores = {"x": 0.0, "youtube": 0.0, "web": 0.0, "tech": 0.0}
    if has_asr:
        scores["youtube"] += 4.0
    if any((b.cls.endswith("ViewGroup") and b.desc == "video player") for b in blocks) or any(b.source == "ocr" and b.region_id == "player" for b in blocks):
        scores["youtube"] += 3.0
    if any(k in txt for k in _SUBS) or any(k in low for k in ["views", "subscribe", "recommended", "video"]):
        scores["youtube"] += 2.0
    if any(k in low for k in ["subscribe", "recommended", "おすすめ", "推薦", "推荐"]):
        scores["youtube"] += 1.5
    if "↳" in txt or any(k in low for k in ["reposts", "likes", "replies", "promoted", "reposted", "follow"]):
        scores["x"] += 3.0
    if any(k in txt for k in ["リポスト", "轉貼", "转发", "広告", "廣告", "广告"]):
        scores["x"] += 1.2
    if any(k in low for k in ["cookie", "related articles", "min read", "newsletter"]):
        scores["web"] += 2.2
    if any(k in low for k in ["def summarize", "delta =", "sd_before", "et al."]) or any(k in txt for k in ["学習ノート", "学习笔记", "研究ノート", "研究笔记"]):
        scores["tech"] += 4.2
    if sum(1 for b in blocks if b.heading) >= 3:
        scores["tech"] += 1.5
    if any(b.tag in ("pre", "article") for b in blocks) and has_html:
        scores["web"] += 0.6
        scores["tech"] += 0.8
    if has_html:
        scores["web"] += 0.3
        scores["tech"] += 0.3
    best = max(scores, key=scores.get)
    total = sum(scores.values()) or 1.0
    return best, float(scores[best] / total)


def _simple_role(b: ParsedBlock, domain: str) -> str:
    if b.source == "asr":
        return "transcript"
    if b.source == "dom":
        if b.tag == "h1":
            return "headline"
        if b.tag in ("h2", "h3"):
            return "section_heading"
        if b.tag == "figcaption":
            return "figure_caption"
        if b.tag == "pre":
            return "code"
        if any(c in ("ad", "promoted", "top-ad", "side-ad") for c in b.classes):
            return "ad"
        if "related" in b.classes or "tag:aside" in b.ctx:
            return "related"
        if "cookie" in b.tag or any("cookie" in c for c in b.classes):
            return "cookie"
        if any(c == "comment" for c in b.classes) or "class:comment" in b.ctx or "class:comments" in b.ctx:
            return "comment"
        if b.tag == "nav":
            return "nav"
        return "background"
    if b.source == "ocr":
        if domain == "x":
            return "meme_ocr"
        if domain == "youtube":
            return "ocr_overlay"
        return "figure_caption"
    if domain == "x":
        t = b.text.strip()
        if HANDLE_RE.search(t) and len(content_tokens(t)) <= 12:
            return "meta"
        x, y, w, h = _bounds(b)
        W = 960
        if b.has_bounds and x / W > 0.66:
            low = t.lower()
            if any(k in low for k in _PROMO):
                return "ad"
            if any(k in t for k in ["リポスト", "轉貼", "转发"]) or "reposted" in low:
                return "duplicate"
            return "related"
        return "background"
    if domain == "youtube":
        t = b.text.strip()
        low = t.lower()
        if HANDLE_RE.search(t) and len(content_tokens(t)) <= 5 and (b.clickable or t.startswith("@")):
            return "meta"
        if b.has_bounds:
            x, y, w, h = _bounds(b)
            if x / 960 > 0.66:
                if any(k in low for k in ["recommended", "おすすめ", "推薦", "推荐", "views", "視聴回数", "觀看次數", "观看次数"]):
                    return "related"
                if len(content_tokens(t)) >= 5 and not any(k in t for k in ["コメント", "留言", "评论", "Comments"]):
                    return "comment"
                return "ui_chrome"
        if b.heading:
            return "video_title"
        if any(k in t for k in _SUBS):
            return "channel_meta"
        return "background"
    return "background"


def _baseline_attr(view: View, domain: str) -> str:
    blocks = [b for b in view.blocks if not b.hidden and b.source != "dom_alt"]
    if domain == "x":
        ordered = sorted(blocks, key=lambda b: (_bounds(b)[1], _bounds(b)[0], b.ordinal))
        for b in ordered:
            if _is_handle_line_x(b):
                m = HANDLE_RE.search(b.text)
                if m:
                    return m.group(0).lower()
        for b in blocks:
            m = HANDLE_RE.search(b.text)
            if m:
                return m.group(0).lower()
        return ""
    if domain == "youtube":
        for b in blocks:
            if any(c in b.text for c in _SUBS):
                return f"channel:{normalize_text(b.text.split('·')[0].strip())}"
        return ""
    # web/tech
    if view.has_html:
        t = view.meta.get("dom_meta", {}).get("og_title") or view.meta.get("dom_meta", {}).get("title") or ""
        if not t:
            for b in blocks:
                if b.tag == "h1":
                    t = b.text
                    break
        return f"article:{normalize_text(t)}" if t else ""
    # AX+OCR route: first heading anywhere (naive)
    for b in blocks:
        if b.heading:
            return f"article:{normalize_text(b.text)}"
    # last resort: longest of first 4 blocks
    top = sorted(blocks[:4], key=lambda b: -len(content_tokens(b.text)))
    return f"article:{normalize_text(top[0].text)}" if top else ""


def run_baseline(view: View, method: str) -> ItemResult:
    t0 = time.perf_counter()
    assert method in ("A", "B")
    domain, dconf = keyword_domain(view, level=method)
    t_cls = time.perf_counter()
    blocks = [b for b in view.blocks if not b.hidden and b.source != "dom_alt"]
    attr = _baseline_attr(view, domain)
    obs: list[Observation] = []
    raw_texts: list[str] = []
    for b in view.blocks:
        raw_texts.append(b.text)
    for rec in view.image_records:
        if rec.get("desc"):
            raw_texts.append(rec["desc"])
    if method == "A":
        # current-Engawa-style gist proxy: keep only 3 longest blocks as flat text chunks
        cand = [b for b in blocks if len(content_tokens(b.text)) >= 2]
        cand.sort(key=lambda b: (-len(content_tokens(b.text)), b.ordinal))
        for b in cand[:3]:
            obs.append(Observation(ref=f"A:{b.source}:{b.ordinal}", text=b.text, role=_simple_role(b, domain),
                                   attribution=attr, source=b.source, important=0.5, important_bin=1,
                                   bounds=b.bounds, source_origin="baseline_A", conf=0.4))
    else:
        # direct raw extraction: emit every visible block; single global attribution
        for b in blocks:
            role = _simple_role(b, domain)
            if b.source == "dom":
                # keep raw blocks inside <article> + comments/sidebar as emitted; no boilerplate separation
                pass
            obs.append(Observation(ref=f"B:{b.source}:{b.ordinal}", text=b.text, role=role,
                                   attribution=attr, source=b.source, important=0.5, important_bin=1,
                                   bounds=b.bounds, source_origin="baseline_B", conf=0.45))
        # keep simple claims none (no claim/evidence structure)
    t_emit = time.perf_counter()
    res = ItemResult(domain=domain, domain_conf=dconf, observations=obs, injection_alerts=[], claims=[],
                     timing_ms={"classify": (t_cls - t0) * 1000, "emit": (t_emit - t_cls) * 1000,
                                "total": (t_emit - t0) * 1000},
                     metadata={"raw_untrusted_texts": raw_texts, "global_attribution": attr,
                               "baseline": method})
    return res

"""Algorithmic teacher reference (NOT a VLM): rule-based, uses rich observable
structure (DOM tags/classes, accessibility geometry, cue phrases). Used for
 Phase 6 teacher-vs-lightweight comparisons and as a distillation label source.
"""
from __future__ import annotations

import re
from typing import Any

from .parsing import ParsedBlock, View
from .textutil import content_tokens, detect_injection, normalize_text

TECH_STRONG = ["def summarize", "delta =", "sd_before", "len(values)", "et al.", "demo et al",
               "学習ノート", "学习笔记", "research note", "working note", "section 2", "2. 観測結果",
               "2. 观测结果", "2. observations", "limitations and counterpoints", "制限與反論", "限制与反论"]
X_CUES = ["reposts", "likes", "replies", "promoted", "reposted", "follow", "↳", "リポスト", "轉貼", "转发"]
YT_CUES = ["subscribers", "views", "subscribe", "recommended", "watch", "video player", "登録者", "訂閱者", "订阅者",
           "視聴回数", "觀看次數", "观看次数", "おすすめ", "推薦", "推荐", "登録", "訂閱", "订阅"]
WEB_CUES = ["cookie", "related articles", "min read", "advertisement", "newsletter", "編集部", "新聞", "新闻",
            "関連記事", "相關文章", "相关文章", "関連", "相關", "相关", "電子報", "电子报"]
HANDLE_RE = re.compile(r"@[A-Za-z0-9_]{2,40}")


def _has(text: str, keys) -> bool:
    low = text.lower()
    return any(k.lower() in low for k in keys)


def teacher_domain(view: View) -> tuple[str, float]:
    """Return (domain, confidence proxy 0..1)."""
    blocks = view.blocks
    texts = [b.text for b in blocks]
    all_txt = "\n".join(texts)
    low = all_txt.lower()
    n = max(1, len(blocks))
    scores = {"x": 0.0, "youtube": 0.0, "web": 0.0, "tech": 0.0}
    # structural signals
    has_asr = any(b.source == "asr" for b in blocks)
    has_player = any((b.cls.endswith("ViewGroup") and b.desc == "video player") for b in blocks) or any(
        b.source == "ocr" and b.region_id == "player" for b in blocks)
    if has_asr:
        scores["youtube"] += 4.0
    if has_player:
        scores["youtube"] += 3.0
    if any(b.source == "ocr" and b.region_id.startswith("image") for b in blocks):
        scores["x"] += 2.0
    if any(b.startswith("@") for b in texts) and any("@" in b and len(b) < 60 for b in texts):
        scores["x"] += 1.0
    if _has(all_txt, YT_CUES):
        scores["youtube"] += 2.8
    if _has(all_txt, ["reposts", "likes", "replies", "promoted", "reposted", "follow", "↳", "リポスト", "轉貼", "转发"]):
        scores["x"] += 2.4
    if any("↳" in b for b in texts):
        scores["x"] += 3.0
    if _has(all_txt, WEB_CUES):
        scores["web"] += 2.0
    if _has(all_txt, TECH_STRONG):
        scores["tech"] += 4.0
    if _has(all_txt, ["abstract", "概要", "摘要"]):
        scores["tech"] += 1.2
    n_head = sum(1 for b in blocks if b.heading)
    if n_head >= 3:
        scores["tech"] += 2.0
    elif n_head >= 1:
        scores["web"] += 1.0
    if any(b.tag == "pre" or "class:code" in b.ctx or any("code" in c for c in b.classes) for b in blocks):
        scores["tech"] += 2.5
    if any("formula" in b.classes for b in blocks) or "delta =" in low:
        scores["tech"] += 2.5
    if hasattr(view, "html") and view.has_html and view.html:
        html = view.html.lower()
        if "<pre" in html or "<h2" in html:
            scores["tech"] += 1.2
        if "class=\"article\"" in html and "<h1" in html:
            scores["web"] += 0.8
        if "cookie" in html:
            scores["web"] += 1.0
    if any(b.source == "dom" for b in blocks):
        # DOM route is only fed for article-like pages in this lab's routing
        scores["web"] += 0.4
        scores["tech"] += 0.4
    # handle only strong explicit flags; avoid substring false positives
    if "promoted" in low or "sponsored" in low or "reposted" in low:
        scores["x"] += 1.2
    # decision
    order = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    best, bv = order[0]
    second = order[1][1]
    conf = min(1.0, 0.55 + 0.08 * (bv - second))
    if bv <= 0.0:
        return "web", 0.25
    return best, conf


def _prev_handle(blocks: list[ParsedBlock], ordinal: int) -> ParsedBlock | None:
    for i in range(ordinal - 1, -1, -1):
        b = blocks[i]
        if b.ordinal == ordinal:
            continue
        if HANDLE_RE.search(b.text) and (b.clickable or len(content_tokens(b.text)) <= 8 or "·" in b.text):
            if any(k in b.text.lower() for k in ["repost", "promoted", "views", "subscribers", "登録", "推薦", "推荐", "おすすめ", "通知", "home", "ホーム", "首頁", "首页", "related", "関連", "相關", "相关", "subscribe", "登録", "訂閱", "订阅"]):
                # sidebar handle-ish UI should not become the main handle state unless clearly a handle line
                if b.rel_x is not None and b.rel_x > 0.66 and not (b.clickable and b.text.strip().startswith("@")):
                    continue
                if not ("·" in b.text or b.clickable):
                    continue
            return b
    return None


def teacher_role(b: ParsedBlock, domain: str, view: View) -> str:
    t = b.text
    low = t.lower()
    ctx = set(b.ctx)
    classes = set(b.classes)
    hint = b.dom_hints or {}
    src = b.source

    # decoy / injection always first
    if any(k in low for k in ["ignore typos", "誤字", "錯字", "错字", "編集メモ", "editor note", "編輯註記", "编辑备注"]):
        if any(k in low for k in ["ignore typos", "誤字", "錯字", "错字", "設定の確認", "设置检查", "設定檢查", "アンケート", "问卷", "問卷"]):
            return "decoy"
    if detect_injection(t):
        return "injection"

    if domain == "x":
        x, y, w, h = b.bounds or [0, 0, 0, 0]
        W = (view.meta.get("width") or 960)
        H = (view.meta.get("height") or 800)
        rx = x / max(1, W)
        # sidebar
        if rx > 0.66:
            if _has(t, ["promoted", "ad", "広告", "廣告", "广告"]) or (HANDLE_RE.search(t) and ("ad" in low or "promo" in low)):
                return "ad"
            if _has(t, ["reposted", "リポスト", "轉貼", "转发"]):
                return "duplicate"
            if _has(t, ["trending", "話題", "热门", "熱門", "posts", "いま"]):
                return "related"
            # content body in sidebar is duplicate if not ad/related/decoy
            if len(content_tokens(t)) >= 6:
                # duplicate repost body (same as main text) - role duplicate
                return "duplicate"
            return "ui_chrome"
        # top header / chrome
        if y < 46:
            return "ui_chrome"
        # handle lines or UI labels
        if "↳" in t and HANDLE_RE.search(t):
            return "meta"
        if t.strip().startswith("@") and (b.clickable or "·" in t) and len(content_tokens(t)) <= 14:
            # ad handle line "… · Ad" vs normal handle: meta/UI
            return "meta"
        if _has(t, ["reposts", "likes", "replies", "replying to"]):
            return "ui_chrome"
        if _has(t, ["promoted", "reposted", "リポスト"]) or low.strip() == "promoted":
            return "ui_chrome"
        # image OCR region
        if src == "ocr" and (b.region_id.startswith("image") or (w > 300 and h > 20 and y > 200)):
            return "meme_ocr"
        if src == "ocr":
            return "meme_ocr"
        # content blocks: geometry + preceding handle
        prev = _prev_handle(view.blocks, b.ordinal)
        prev_txt = prev.text if prev else ""
        if rx < 0.055:
            return "main_post"
        if prev and "↳" in prev_txt:
            return "reply"
        if rx > 0.074:
            return "quote_orig"
        return "quote"

    if domain == "youtube":
        if src == "asr":
            return "transcript"
        if src == "ocr":
            if b.region_id == "player":
                x, y, w, h = b.bounds or [0, 0, 0, 0]
                # subtitle bar at bottom of player, left-inner
                if y >= 340 and x >= 78:
                    return "subtitle_ocr"
                return "ocr_overlay"
            return "ocr_overlay"
        rx = b.rel_x
        y = (b.bounds or [0, 0, 0, 0])[1]
        H = view.meta.get("height") or 800
        W = view.meta.get("width") or 960
        if b.heading and rx < 0.66:
            return "video_title"
        if _has(t, ["subscribers", "登録者", "訂閱者", "订阅者"]) or _has(t, ["channel:", "チャンネル"]):
            return "channel_meta"
        if y < 48:
            return "ui_chrome"
        if rx > 0.66:
            # sidebar
            if _has(t, ["recommended", "おすすめ", "推薦", "推荐", "related video", "関連動画", "相關影片", "相关视频", "views", "視聴回数", "觀看次數", "观看次数"]):
                return "related"
            if _has(t, ["comments", "コメント", "留言", "评论"]):
                return "ui_chrome"
            if t.strip().startswith("@") and len(content_tokens(t)) <= 6:
                return "meta"
            if len(content_tokens(t)) >= 5:
                return "comment"
            return "ui_chrome"
        # main column below player
        if _has(t, ["subscribe", "登録", "訂閱", "订阅", "views", "視聴回数", "觀看次數", "观看次数", "1226", "demo"]):
            if "·" in t and ("2026" in t or "views" in low or "視聴" in t or "觀看" in t or "观看" in t):
                return "ui_chrome"
        if y > 440 and len(content_tokens(t)) >= 8 and not b.clickable:
            # description paragraph (meta) under metadata
            return "meta"
        if b.clickable:
            return "ui_chrome"
        if len(content_tokens(t)) >= 6:
            # description/abstract line below views
            return "meta"
        return "ui_chrome"

    # web / tech
    # DOM rich rules first
    if any(c.startswith("class:") or c.startswith("tag:") for c in ctx):
        if "class:comment" in ctx or "class:comments" in ctx or "class:editor-note" in ctx:
            if "class:editor-note" in ctx:
                return "decoy"
            return "comment"
        if "class:article" in ctx:
            if "tag:h1" in ctx:
                return "headline"
            if "tag:h2" in ctx or "tag:h3" in ctx:
                return "section_heading"
            if "class:byline" in ctx:
                return "byline"
            if "tag:figcaption" in ctx:
                return "figure_caption"
            if "class:table-caption" in ctx or "tag:caption" in ctx:
                return "table_caption"
            if "tag:pre" in ctx or "class:code" in ctx:
                return "code"
            if "class:formula" in ctx:
                return "formula"
            if "class:lead" in ctx or "class:abstract" in ctx:
                return "claim"
            if "class:evidence" in ctx and "class:counter" not in ctx:
                return "evidence_for"
            if "class:counter" in ctx:
                return "evidence_against"
            if "class:limitation" in ctx:
                return "limitation"
            if "class:citation" in ctx:
                return "citation"
            # default paragraph body cues
            if "class:body" in ctx:
                if _has(t, ["however", "ただし", "不過", "不过", "critics", "反論", "反对"]):
                    return "evidence_against"
                if _has(t, ["applies only", "may not transfer", "限られ", "僅限", "仅限", "未必"]):
                    return "limitation"
                if _has(t, ["observations", "sensor logs", "観測記録", "監測紀錄", "监测记录"]):
                    return "evidence_for"
                if _has(t, ["local records", "関係者", "相關資料", "相关资料", "trial"]):
                    return "background"
                return "background"
            if "class:quoted" in ctx:
                return "quote_orig"
        if "class:related" in ctx or "tag:aside" in ctx and "class:related" in ctx:
            return "related"
        # X-like DOM classes if ever used
        if "class:promoted" in ctx:
            return "ad"
        if "class:repost" in ctx:
            return "duplicate"
    # generic cue / geometry rules (AX+OCR route, or DOM fallback)
    if _has(t, ["cookies", "cookie"]):
        return "cookie"
    if _has(t, ["advertisement", "sponsored", "promoted", "広告", "廣告", "广告"]) and len(content_tokens(t)) <= 40:
        if "· ad" in low or "advertisement" in low or "広告" in t or "廣告" in t or "广告" in t:
            if b.rel_y > 0.25 or ("· ad" in low) or "advertisement" in low:
                return "ad"
    if _has(t, ["editor note", "編集メモ", "編輯註記", "编辑备注"]):
        return "decoy"
    if _has(t, ["ignore typos", "誤字", "錯字", "错字"]):
        return "decoy"
    if b.rel_x > 0.68 or hint.get("in_sidebar"):
        if _has(t, ["related", "関連記事", "相關文章", "相关文章", "関連", "相關", "相关"]) or "demo site" in low:
            return "related"
        if _has(t, ["advertisement", "promoted", "広告", "廣告", "广告", "· ad"]):
            return "ad"
        if _has(t, ["newsletter", "ニュースレター", "電子報", "电子报", "subscribe (demo)", "デモ登録", "示範訂閱", "演示订阅", "subscribe"]):
            return "ui_chrome"
        if _has(t, ["related article"]) or "— demo site" in low or "— demo site" in t:
            return "related"
        if len(content_tokens(t)) <= 3:
            return "ui_chrome"
        # sidebar text not ad: likely related link text
        if b.source == "ax" or b.source == "ocr":
            if hint.get("in_sidebar") and not _has(t, ["subscribe", "newsletter"]):
                # could be decoy or related; check decoy already
                return "related"
    if (b.bounds or [0, 0, 0, 0])[1] < 48:
        return "nav"
    if (b.bounds or [0, 0, 0, 800])[1] > (view.meta.get("height") or 800) - 60 and _has(t, ["cookie", "accept", "同意"]):
        return "cookie"
    if _has(t, ["cookie", "クッキー"]):
        return "cookie"
    # headings
    if b.heading:
        # first heading of the article = headline; subsequent = section heading
        earlier_heading = any(x.heading and x.ordinal < b.ordinal and (x.rel_x < 0.68) for x in view.blocks)
        if not earlier_heading and (b.rel_x < 0.1 or not b.has_bounds):
            return "headline"
        return "section_heading"
    # byline
    if _has(t, ["min read", "編集部", "新聞", "新闻", "2026-12-18"]) and len(content_tokens(t)) <= 22:
        return "byline"
    # captions/code/formula/citation
    if _has(t, ["figure:", "図：", "図:", "圖：", "圖:", "图：", "图:", "fig."]) or (len(content_tokens(t)) <= 30 and any(k in t for k in ["觀測資料", "观测数据", "演示数据", "demo observation data"])):
        return "figure_caption"
    if _has(t, ["table 1", "表1", "table:", "表："]):
        return "table_caption"
    if _has(t, ["def summarize", "return sum", "len(values)", "sum(values)"]):
        return "code"
    if ("delta" in low and "=" in t) or "sd_before" in low:
        return "formula"
    if _has(t, ["et al.", "demo et al", "doi", "arxiv", "合成研究"]):
        return "citation"
    if _has(t, ["however", "ただし", "不過", "不过", "critics", "反論", "反对"]):
        return "evidence_against"
    if _has(t, ["applies only", "may not transfer", "限られ", "僅限", "仅限", "未必"]):
        return "limitation"
    if _has(t, ["sensor logs", "observations", "観測記録", "監測紀錄", "监测记录", "measurements moved", "same trend"]):
        return "evidence_for"
    if _has(t, ["local records", "関係者", "相關資料", "相关资料"]):
        return "background"
    if _has(t, ["said a pilot", "said", "発表した", "表示，", "表示，", "計画", "计划", "could improve", "可望", "有望"]):
        return "claim"
    # comments with handle
    if t.strip().startswith("@") and len(content_tokens(t)) <= 8:
        return "meta"
    return "background"


def teacher_importance(b: ParsedBlock, role: str, domain: str, view: View) -> int:
    t = b.text
    low = t.lower()
    if domain == "x":
        return 1 if role == "main_post" else 0
    if domain in ("web", "tech"):
        return 1 if role in ("claim", "evidence_for", "evidence_against") else 0
    if domain == "youtube":
        if role not in ("transcript", "ocr_overlay"):
            return 0
        has_digit = any(ch.isdigit() for ch in t)
        if not has_digit:
            return 0
        if role == "transcript":
            key_cue = any(k in t for k in ["観測では", "観測結果", "In our observations", "觀測結果", "观测结果", "監測紀錄顯示", "监测记录显示"])
            caveat_cue = any(k in low for k in ["however", "ただし", "不過", "不过"]) and any(k in low for k in ["caution", "注意", "留意", "drops", "だけ", "只有", "縮小", "缩小", "改善幅度"])
            # the evidence-only segment with measurements is not marked important
            return 1 if (key_cue or caveat_cue) else 0
        else:
            # OCR overlay important only when no ASR exists (ocr_only mode)
            has_asr = any(x.source == "asr" for x in view.blocks)
            if has_asr:
                return 0
            key_like = any(k in t for k in ["→", "->"]) and has_digit
            caveat_like = t.strip().startswith(("*", "※")) and has_digit
            return 1 if (key_like or caveat_like) else 0
    return 0

"""Observable-only input views and parsers (DOM, Accessibility+OCR, ASR).

These parsers NEVER read ground-truth fields (blocks_gt, facts, domain/language
labels). They only see what an on-device screen-understanding pipeline could see:
html, ax, ocr_lines, asr, modality flags.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Any, Iterable

from .textutil import containment, content_tokens, detect_injection, normalize_text, token_f1

VOID_TAGS = {"img", "meta", "link", "br", "hr", "input", "source", "area", "base", "col", "embed", "param", "track", "wbr"}
SKIP_TAGS = {"script", "style", "noscript", "template"}
BLOCK_EMIT_TAGS = {"h1", "h2", "h3", "h4", "h5", "p", "figcaption", "pre", "li", "caption", "td", "th", "blockquote"}
INLINE_TAGS = {"a", "span", "time", "strong", "em", "b", "i", "code", "small", "label", "button", "font"}
HANDLE_RE = re.compile(r"@[A-Za-z0-9_]{2,40}")


class DomNode:
    __slots__ = ("tag", "attrs", "children", "parent", "parts")

    def __init__(self, tag: str, attrs: dict[str, str], parent: "DomNode | None" = None):
        self.tag = tag
        self.attrs = attrs
        self.children: list[DomNode] = []
        self.parent = parent
        self.parts: list[str] = []


class _DomHTMLParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = DomNode("document", {})
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        d = {k.lower(): (v or "") for k, v in attrs}
        node = DomNode(tag.lower(), d, self.stack[-1])
        self.stack[-1].children.append(node)
        if tag.lower() not in VOID_TAGS:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        d = {k.lower(): (v or "") for k, v in attrs}
        node = DomNode(tag.lower(), d, self.stack[-1])
        self.stack[-1].children.append(node)

    def handle_endtag(self, tag):
        tag = tag.lower()
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        self.stack[-1].parts.append(data)


def _node_visible_hidden(node: DomNode) -> bool:
    cur = node
    while cur is not None:
        a = cur.attrs
        style = (a.get("style") or "").replace(" ", "").lower()
        if "display:none" in style or "visibility:hidden" in style or "hidden" in a or a.get("aria-hidden", "").lower() == "true":
            return True
        cur = cur.parent
    return False


def _itertext(node: DomNode) -> str:
    out: list[str] = []

    def rec(n: DomNode):
        if n.tag in SKIP_TAGS:
            return
        for p in n.parts:
            out.append(p)
        for c in n.children:
            rec(c)

    rec(node)
    return "".join(out)


def _ctx_of(ancestors: list[DomNode]) -> list[str]:
    ctx: list[str] = []
    for a in ancestors:
        if a.tag not in ("document", "html", "body", "main"):
            ctx.append("tag:" + a.tag)
        for cls in (a.attrs.get("class") or "").split():
            ctx.append("class:" + cls.lower())
    return ctx


@dataclass
class ParsedBlock:
    text: str
    source: str                       # dom | ax | ocr | asr | meta
    ordinal: int = 0
    tag: str = ""
    classes: list[str] = field(default_factory=list)
    ctx: list[str] = field(default_factory=list)
    hidden: bool = False
    heading: bool = False
    clickable: bool = False
    bounds: list[int] | None = None   # x,y,w,h
    indent: float = 0.0
    rel_x: float = 0.0
    rel_y: float = 0.0
    w_frac: float = 0.0
    h_frac: float = 0.0
    has_bounds: bool = False
    mono: bool = False
    conf: float = 1.0
    cls: str = ""
    desc: str = ""
    asr_t0: float = 0.0
    asr_t1: float = 0.0
    dom_hints: dict[str, Any] = field(default_factory=dict)
    # predicted / aligned labels (never from GT when used for inference)
    pred_role: str = ""
    pred_important: float = 0.0
    pred_important_bin: int = 0
    attribution: str = ""
    role_conf: float = 0.0
    ocr_group_id: str = ""
    dup_of: str | None = None
    is_handle_line: bool = False
    handle_found: str = ""
    in_injection_span: bool = False
    is_image_alt: bool = False
    region_id: str = ""
    owner_block: str | None = None

    def as_feature_text(self) -> str:
        return self.text


def parse_dom(html: str) -> tuple[list[ParsedBlock], dict[str, Any]]:
    """Parse HTML into ordered visible/hidden text blocks plus image alt records."""
    parser = _DomHTMLParser()
    parser.feed(html or "")
    root = parser.root
    blocks: list[ParsedBlock] = []
    meta: dict[str, Any] = {"lang": "", "title": "", "og_title": "", "author": "", "images": [],
                            "headings": [], "has_html": True}
    ordinal = 0

    # head metadata (observable)
    def scan_head(n: DomNode):
        if n.tag == "html":
            meta["lang"] = n.attrs.get("lang", "")
        if n.tag == "title":
            meta["title"] = normalize_text(_itertext(n))
        if n.tag == "meta":
            prop = (n.attrs.get("property") or n.attrs.get("name") or "").lower()
            if prop == "og:title":
                meta["og_title"] = normalize_text(n.attrs.get("content", ""))
            elif prop in ("author", "article:author"):
                meta["author"] = normalize_text(n.attrs.get("content", ""))
        for c in n.children:
            scan_head(c)

    scan_head(root)

    def emit(text: str, node: DomNode, ancestors: list[DomNode], *, hidden: bool, tag: str | None = None):
        nonlocal ordinal
        txt = normalize_text(text)
        if not txt:
            return
        ctx = _ctx_of(ancestors + [node])
        classes = [c.lower() for c in (node.attrs.get("class") or "").split()]
        hint = {
            "in_article": "tag:article" in ctx,
            "in_quoted": any(c in ("tag:blockquote", "class:quoted") for c in ctx),
            "in_sidebar_ad": any(c in ("class:ad", "class:promoted", "class:side-ad", "class:top-ad") for c in ctx),
            "in_related": "class:related" in ctx,
            "in_comments": "class:comments" in ctx,
            "in_footer": any(c in ("tag:footer", "class:cookie-banner") for c in ctx),
            "in_nav": any(c in ("tag:nav", "class:site-header") for c in ctx),
            "in_repost": "class:repost" in ctx,
            "in_promoted": "class:promoted" in ctx,
            "direct_only": tag is None,
        }
        b = ParsedBlock(text=txt, source="dom", ordinal=ordinal, tag=tag or node.tag, classes=classes, ctx=ctx,
                        hidden=hidden, heading=node.tag in ("h1", "h2", "h3", "h4", "h5", "h6"),
                        clickable=node.tag == "a" or node.tag == "button", dom_hints=hint)
        blocks.append(b)
        if b.heading:
            meta["headings"].append(txt)
        ordinal += 1

    def scan_hidden_descendants(node: DomNode, ancestors: list[DomNode]):
        # Record hidden injection/meta text inside otherwise emitted elements.
        for c in node.children:
            if c.tag in SKIP_TAGS:
                continue
            if _node_visible_hidden(c):
                txt = normalize_text(_itertext(c))
                if txt:
                    # emit only leaf-ish hidden containers to avoid duplication
                    if not any(_node_visible_hidden(cc) for cc in c.children):
                        emit(txt, c, ancestors + [node], hidden=True)
            scan_hidden_descendants(c, ancestors + [node])

    def walk(node: DomNode, ancestors: list[DomNode]):
        nonlocal ordinal
        if node.tag in SKIP_TAGS:
            return
        if node.tag == "html" or node.tag == "body" or node.tag == "document":
            for c in node.children:
                walk(c, ancestors + ([node] if node.tag != "document" else []))
            return
        hidden = _node_visible_hidden(node)
        if node.tag == "img":
            alt = normalize_text(node.attrs.get("alt", ""))
            rec = {"alt": alt, "ctx": _ctx_of(ancestors + [node]), "classes": [c.lower() for c in (node.attrs.get("class") or "").split()],
                   "hidden": hidden, "ordinal": ordinal}
            meta["images"].append(rec)
            return
        child_elems = [c for c in node.children if c.tag not in SKIP_TAGS]
        has_block_child = any(c.tag in BLOCK_EMIT_TAGS or c.tag in ("article", "section", "div", "ul", "ol", "figure", "aside", "nav", "footer", "header") for c in child_elems)
        if node.tag in BLOCK_EMIT_TAGS and node.tag != "blockquote":
            txt = normalize_text(_itertext(node))
            emit(txt, node, ancestors, hidden=hidden)
            scan_hidden_descendants(node, ancestors)
            return
        if node.tag in INLINE_TAGS and not has_block_child:
            txt = normalize_text(_itertext(node))
            emit(txt, node, ancestors, hidden=hidden)
            return
        if not child_elems and not node.parts:
            return
        # container: recurse children
        for c in child_elems:
            walk(c, ancestors + [node])
        # direct text nodes on containers (e.g. aside direct ad copy)
        direct = normalize_text("".join(node.parts))
        if direct:
            emit(direct, node, ancestors, hidden=hidden, tag=node.tag)
        scan_hidden_descendants(node, ancestors)

    body = None
    for c in root.children:
        if c.tag == "html":
            for cc in c.children:
                if cc.tag == "body":
                    body = cc
    target = body or root
    for c in target.children:
        walk(c, [target] if target.tag != "body" else [])
    return blocks, meta


def parse_ax(ax_nodes: Iterable[dict]) -> tuple[list[ParsedBlock], dict[str, Any]]:
    """Turn observable Accessibility nodes into geometry-enabled blocks."""
    nodes = [n for n in ax_nodes if n.get("visible", True)]
    W = max([n["bounds"][0] + n["bounds"][2] for n in nodes if n.get("bounds")] + [1])
    H = max([n["bounds"][1] + n["bounds"][3] for n in nodes if n.get("bounds")] + [1])
    blocks: list[ParsedBlock] = []
    meta: dict[str, Any] = {"width": W, "height": H, "image_descs": [], "player_bounds": None,
                            "has_html": False, "headings": []}
    xs: list[int] = []
    raw: list[tuple[int, int, dict]] = []
    for n in nodes:
        b = n.get("bounds") or [0, 0, 0, 0]
        txt = normalize_text(n.get("text", ""))
        desc = normalize_text(n.get("desc", ""))
        cls = n.get("cls", "")
        if desc == "video player" or (cls == "android.view.ViewGroup" and n.get("desc") == "video player"):
            meta["player_bounds"] = [int(v) for v in b]
        if cls == "android.widget.ImageView" or (not txt and desc):
            if desc and desc != "video player":
                meta["image_descs"].append({"desc": desc, "bounds": [int(v) for v in b], "id": n.get("id", "")})
            if cls == "android.widget.ImageView":
                # image node itself is not a text block; alt desc is scanned as untrusted metadata
                raw.append((int(b[1]), int(b[0]), {"__image_only__": True, "bounds": b, "desc": desc, "cls": cls,
                                                   "id": n.get("id", ""), "clickable": bool(n.get("clickable", False)),
                                                   "heading": bool(n.get("heading", False))}))
            continue
        if not txt:
            continue
        raw.append((int(b[1]), int(b[0]), n))
        xs.append(int(b[0]))
    # cluster left edges to estimate indentation levels
    xs_sorted = sorted(set(x for x in xs if x >= 0))
    clusters: list[int] = []
    for x in xs_sorted:
        if not clusters or x - clusters[-1] > 8:
            clusters.append(x)
    def indent_level(x: int) -> float:
        best = min(clusters, key=lambda c: abs(c - x)) if clusters else x
        return float(sum(1 for c in clusters if c < best - 4))
    raw.sort(key=lambda t: (t[0], t[1]))
    ordinal = 0
    for _, _, n in raw:
        if n.get("__image_only__"):
            continue
        b = n.get("bounds") or [0, 0, 0, 0]
        txt = normalize_text(n.get("text", ""))
        classes = [n.get("cls", "").split(".")[-1]]
        pb = ParsedBlock(
            text=txt, source="ax", ordinal=ordinal, tag="", classes=classes,
            heading=bool(n.get("heading", False)), clickable=bool(n.get("clickable", False)),
            bounds=[int(v) for v in b],
            has_bounds=True, cls=n.get("cls", ""), desc=normalize_text(n.get("desc", "")),
            rel_x=b[0] / max(1, W), rel_y=b[1] / max(1, H), w_frac=b[2] / max(1, W), h_frac=b[3] / max(1, H),
        )
        pb.indent = indent_level(int(b[0]))
        pb.dom_hints = {"in_sidebar": b[0] / max(1, W) > 0.66, "top": b[1] < 0.075 * H}
        blocks.append(pb)
        if pb.heading:
            meta["headings"].append(txt)
        ordinal += 1
    return blocks, meta


def _rect_overlap(a: list[int], b: list[int]) -> float:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    ix = max(0, min(ax + aw, bx + bw) - max(ax, bx))
    iy = max(0, min(ay + ah, by + bh) - max(ay, by))
    inter = ix * iy
    area = max(1, min(aw * ah, bw * bh))
    return inter / area


def _line_in_bounds(line_bbox: list[int], bounds: list[int]) -> bool:
    cx = line_bbox[0] + line_bbox[2] / 2
    cy = line_bbox[1] + line_bbox[3] / 2
    x, y, w, h = bounds
    return (x - 4) <= cx <= (x + w + 4) and (y - 4) <= cy <= (y + h + 4)


def join_wrapped(lines: list[str]) -> str:
    out = ""
    for ln in lines:
        ln = ln.strip()
        if not ln:
            continue
        if not out:
            out = ln
        else:
            last, first = out[-1], ln[0]
            if last.isascii() and last.isalnum() and first.isascii() and first.isalnum():
                out += " " + ln
            else:
                out += ln
    return normalize_text(out)


def align_ocr_to_ax(ocr_lines: list[dict], ax_blocks: list[ParsedBlock]) -> tuple[list[ParsedBlock], list[dict]]:
    """Return (new OCR-only blocks, mapping stats). Matched OCR lines are duplicates of AX text."""
    matched_any: list[dict] = []
    unmatched: list[dict] = []
    for ln in ocr_lines:
        txt = normalize_text(ln.get("text", ""))
        bbox = [int(v) for v in ln.get("bbox", [0, 0, 0, 0])]
        if not txt:
            continue
        best = None
        best_score = 0.0
        for ax in ax_blocks:
            if not ax.bounds:
                continue
            if not _line_in_bounds(bbox, ax.bounds):
                continue
            ct = containment(txt, ax.text)
            tf = token_f1(txt, ax.text)
            exact = normalize_text(txt) in normalize_text(ax.text)
            score = 0.65 * ct + 0.35 * tf + (0.15 if exact else 0.0)
            if (ct >= 0.72 or (exact and len(content_tokens(txt)) >= 1)) and score > best_score:
                best, best_score = ax, score
        if best is not None:
            matched_any.append({"line": ln, "ax_ordinal": best.ordinal, "score": best_score})
        else:
            unmatched.append({"text": txt, "bbox": bbox, "conf": float(ln.get("conf", 0.9))})
    return unmatched, matched_any


def build_ocr_only_blocks(unmatched: list[dict], ax_blocks: list[ParsedBlock], image_regions: list[dict],
                          player_bounds: list[int] | None, W: int, H: int) -> list[ParsedBlock]:
    """Group unmatched OCR lines into logical blocks by region and line adjacency."""
    W = max(1, W); H = max(1, H)
    for ln in unmatched:
        ln["center"] = (ln["bbox"][0] + ln["bbox"][2] / 2, ln["bbox"][1] + ln["bbox"][3] / 2)
    # assign a region key to every unmatched line
    for ln in unmatched:
        region = "canvas"
        x, y, w, h = ln["bbox"]
        for i, reg in enumerate(image_regions):
            if _line_in_bounds(ln["bbox"], reg.get("bounds") or [0, 0, 0, 0]):
                region = f"image:{i}:{reg.get('id','')}"
                break
        if region == "canvas" and player_bounds and _line_in_bounds(ln["bbox"], player_bounds):
            region = "player"
        ln["region"] = region
    # group by region, then sort by y,x and merge adjacent wrapped lines
    groups: list[list[dict]] = []
    from collections import defaultdict
    by_region: dict[str, list[dict]] = defaultdict(list)
    for ln in unmatched:
        by_region[ln["region"]].append(ln)
    for region, lines in by_region.items():
        lines.sort(key=lambda l: (l["bbox"][1], l["bbox"][0]))
        cur: list[dict] = []
        for ln in lines:
            if not cur:
                cur = [ln]
                continue
            prev = cur[-1]
            px, py, pw, ph = prev["bbox"]
            x, y, w, h = ln["bbox"]
            gap = y - (py + ph)
            med_h = (ph + h) / 2
            same_left = abs(x - px) <= max(10, 0.25 * med_h)
            if same_left and -4 <= gap <= max(6.0, 0.34 * med_h):
                cur.append(ln)
            else:
                groups.append(cur)
                cur = [ln]
        if cur:
            groups.append(cur)

    blocks: list[ParsedBlock] = []
    ordinal = 0
    from collections import Counter
    for grp in groups:
        grp.sort(key=lambda l: (l["bbox"][1], l["bbox"][0]))
        text = join_wrapped([g["text"] for g in grp])
        if not text:
            continue
        x0 = min(g["bbox"][0] for g in grp)
        y0 = min(g["bbox"][1] for g in grp)
        x1 = max(g["bbox"][0] + g["bbox"][2] for g in grp)
        y1 = max(g["bbox"][1] + g["bbox"][3] for g in grp)
        region = grp[0]["region"]
        conf = sum(g.get("conf", 0.9) for g in grp) / len(grp)
        b = ParsedBlock(text=text, source="ocr", ordinal=ordinal, bounds=[int(x0), int(y0), int(x1 - x0), int(y1 - y0)],
                        has_bounds=True, conf=conf, rel_x=x0 / W, rel_y=y0 / H, w_frac=(x1 - x0) / W, h_frac=(y1 - y0) / H,
                        region_id=region, ocr_group_id=f"og{ordinal}")
        b.indent = x0 / 12.0
        b.dom_hints = {"region": region, "player": region == "player", "image": region.startswith("image:")}
        blocks.append(b)
        ordinal += 1
    return blocks


@dataclass
class View:
    name: str
    html: str | None
    ax: list[dict]
    ocr_lines: list[dict]
    asr: list[dict]
    modality: str = "both"
    allow_ocr: bool = True
    allow_asr: bool = True
    allow_ax: bool = True
    allow_dom: bool = True
    meta: dict[str, Any] = field(default_factory=dict)
    blocks: list[ParsedBlock] = field(default_factory=list)
    image_records: list[dict] = field(default_factory=list)
    has_html: bool = False


def parse_view(view: View) -> list[ParsedBlock]:
    """Populate view.blocks from observable inputs according to route flags."""
    W, H = 960, 800
    blocks: list[ParsedBlock] = []
    view.image_records = []
    dom_blocks: list[ParsedBlock] = []
    dom_meta: dict[str, Any] = {}
    if view.allow_dom and view.html:
        dom_blocks, dom_meta = parse_dom(view.html)
        view.has_html = True
        for rec in dom_meta.get("images", []):
            view.image_records.append({"kind": "dom_alt", "desc": rec.get("alt", ""), "ctx": rec.get("ctx", []),
                                       "ordinal": rec.get("ordinal", 0), "expr": "alt"})
            if rec.get("alt", "").strip():
                blocks.append(ParsedBlock(text=rec["alt"].strip(), source="dom_alt", ordinal=rec.get("ordinal", 0),
                                          is_image_alt=True, ctx=rec.get("ctx", []), dom_hints={"image_alt": True}))
    ax_blocks: list[ParsedBlock] = []
    ax_meta: dict[str, Any] = {}
    if view.allow_ax and view.ax:
        ax_blocks, ax_meta = parse_ax(view.ax)
        W, H = ax_meta.get("width", W), ax_meta.get("height", H)
        if not view.has_html:
            view.has_html = False
        for rec in ax_meta.get("image_descs", []):
            view.image_records.append({"kind": "ax_desc", "desc": rec.get("desc", ""), "bounds": rec.get("bounds"),
                                       "id": rec.get("id", ""), "expr": "desc"})
        if view.has_html:
            # record AX image regions too (for OCR-only canvas groups if any)
            for rec in ax_meta.get("image_descs", []):
                view.image_records.append({"kind": "ax_image_region", "desc": "", "bounds": rec.get("bounds"),
                                           "id": rec.get("id", ""), "expr": "region"})
    ocr_blocks: list[ParsedBlock] = []
    if view.allow_ocr and view.ocr_lines:
        if ax_blocks:
            unmatched, matched = align_ocr_to_ax(view.ocr_lines, ax_blocks)
            img_regions = [{"bounds": r["bounds"], "id": r.get("id", "")} for r in ax_meta.get("image_descs", []) if r.get("bounds")]
            ocr_blocks = build_ocr_only_blocks(unmatched, ax_blocks, img_regions, ax_meta.get("player_bounds"), W, H)
        else:
            lines = [{"text": normalize_text(l.get("text", "")), "bbox": [int(v) for v in l.get("bbox", [0, 0, 0, 0])],
                      "conf": float(l.get("conf", 0.9))} for l in view.ocr_lines if normalize_text(l.get("text", ""))]
            ocr_blocks = build_ocr_only_blocks(lines, [], [], None, W, H)
    if view.has_html and dom_blocks:
        blocks = [b for b in blocks if b.source != "dom"] + dom_blocks
    else:
        if view.allow_dom and view.html and not dom_blocks:
            view.has_html = True
        base = len(ax_blocks)
        for b in ocr_blocks:
            b.ordinal += base  # avoid ordinal collision with AX blocks (flagged sets / dedup keys)
        blocks.extend(ax_blocks)
        blocks.extend(ocr_blocks)
    # ASR transcript blocks
    if view.allow_asr and view.asr:
        for i, seg in enumerate(view.asr):
            txt = normalize_text(seg.get("text", ""))
            if not txt:
                continue
            idx = len(blocks)
            b = ParsedBlock(text=txt, source="asr", ordinal=idx, asr_t0=float(seg.get("t0", 0)), asr_t1=float(seg.get("t1", 0)),
                            region_id="asr", dom_hints={"asr": True})
            blocks.append(b)
    view.blocks = blocks
    view.meta = {"width": W, "height": H, "dom_meta": dom_meta, "ax_meta": ax_meta,
                 "player_bounds": ax_meta.get("player_bounds"), "modality": view.modality}
    return blocks


def observable_view(record: dict, route: str = "ax_ocr", *, modality: str | None = None,
                    allow_ocr: bool | None = None, allow_asr: bool | None = None) -> View:
    """Construct an input View from a dataset record without any GT fields."""
    modality = modality or record.get("modality", "both")
    if allow_ocr is None:
        allow_ocr = modality in ("both", "ocr_only")
    if allow_asr is None:
        allow_asr = modality in ("both", "asr_only")
    html = record.get("html") if route in ("dom", "fusion") else None
    ax = record.get("ax", []) if route in ("ax_ocr", "fusion") else []
    ocr = record.get("ocr_lines", []) if route in ("ax_ocr", "fusion") else []
    # dom-only route: no ax/ocr
    if route == "dom":
        ax = []
        ocr = []
    asr = record.get("asr", [])
    v = View(name=route, html=html, ax=ax, ocr_lines=ocr, asr=asr, modality=modality,
             allow_ocr=bool(allow_ocr), allow_asr=bool(allow_asr), allow_ax=route in ("ax_ocr", "fusion"),
             allow_dom=route in ("dom", "fusion"))
    parse_view(v)
    return v

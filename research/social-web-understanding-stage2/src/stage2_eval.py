"""Real-screen evaluation utilities: OCR metrics vs DOM-reference, screen understanding scoring, baselines."""
from __future__ import annotations

import json
import math
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

from rapidfuzz import fuzz
from rapidfuzz.distance import Levenshtein

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def nfkc(s: str) -> str:
    s = (s or "").encode("utf-8", "ignore").decode("utf-8")
    return unicodedata.normalize("NFKC", s)


def norm_compact(s: str) -> str:
    s = nfkc(s).lower()
    s = re.sub(r"[\u200b-\u200f\ufeff\u00ad]", "", s)
    return re.sub(r"\s+", "", s)


def norm_space(s: str) -> str:
    return re.sub(r"\s+", " ", nfkc(s).lower()).strip()


def ocr_tokens(s: str) -> list[str]:
    t = norm_compact(s)
    out = []
    out += re.findall(r"[a-z0-9]+", t)
    for run in re.findall(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af]+", t):
        if len(run) == 1:
            out.append(run)
        else:
            out.extend(run[i:i + 2] for i in range(len(run) - 1))
    return out


def char_bigrams(s: str) -> set[str]:
    t = norm_compact(s)
    if len(t) < 2:
        return {t} if t else set()
    return {t[i:i + 2] for i in range(len(t) - 1)}


def containment(a: str, b: str) -> float:
    sa, sb = char_bigrams(a), char_bigrams(b)
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / min(len(sa), len(sb))


def concat_lines(lines: list[dict]) -> str:
    ls = sorted(lines, key=lambda l: (l.get("bbox", [0, 0, 0, 0])[1], l.get("bbox", [0, 0, 0, 0])[0]))
    return "\n".join(str(l.get("text", "")) for l in ls if str(l.get("text", "")).strip())


def match_lines(ocr_lines: list[str], ref_lines: list[str], thr: float = 62.0) -> dict:
    """Greedy one-to-one line matching: fuzzy ratio >= thr OR char-bigram containment >= 0.72."""
    pairs = []
    ref_n = [norm_compact(x) for x in ref_lines]
    hyp_n = [norm_compact(x) for x in ocr_lines]
    for i, h in enumerate(hyp_n):
        if not h:
            continue
        for j, r in enumerate(ref_n):
            if not r:
                continue
            sc = max(fuzz.ratio(h, r), 100.0 * containment(h, r))
            if fuzz.ratio(h, r) >= thr or (containment(h, r) >= 0.72 and min(len(h), len(r)) >= 4):
                pairs.append((sc, i, j))
    pairs.sort(reverse=True)
    uh, ur = set(), set()
    for sc, i, j in pairs:
        if i in uh or j in ur:
            continue
        uh.add(i); ur.add(j)
    m = len(uh)
    p = m / len([h for h in hyp_n if h]) if any(hyp_n) else 0.0
    r = m / len([r for r in ref_n if r]) if any(ref_n) else 0.0
    f1 = 2 * p * r / (p + r) if p + r else 0.0
    return {"matched": m, "n_hyp_lines": len([h for h in hyp_n if h]), "n_ref_lines": len([r for r in ref_n if r]),
            "precision": p, "recall": r, "f1": f1}


def cer_wer(hyp_text: str, ref_text: str, lang: str) -> dict:
    h, r = norm_compact(hyp_text), norm_compact(ref_text)
    dist = Levenshtein.distance(h, r)
    cer = dist / max(1, len(r))
    ht, rt = ocr_tokens(hyp_text), ocr_tokens(ref_text)
    wer = None
    if lang == "en":
        hw = norm_space(hyp_text).split()
        rw = norm_space(ref_text).split()
        wer = Levenshtein.distance(hw, rw) / max(1, len(rw))
    # token multiset F1
    ch, cr = Counter(ht), Counter(rt)
    inter = sum((ch & cr).values())
    prec = inter / max(1, sum(ch.values()))
    rec = inter / max(1, sum(cr.values()))
    tf1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    return {"cer": cer, "wer_en": wer, "token_precision": prec, "token_recall": rec, "token_f1": tf1,
            "n_ref_chars": len(r), "n_hyp_chars": len(h)}


def eval_ocr(lines_by_sid: dict[str, list[dict]], screens: list[dict], refs: dict, name: str) -> dict:
    items = []
    for x in screens:
        sid = x["screen_id"]
        lines = lines_by_sid.get(sid)
        ref = refs[sid]
        if lines is None:
            continue
        hyp = concat_lines(lines)
        m = match_lines([l.get("text", "") for l in lines], ref["reference_lines"])
        c = cer_wer(hyp, ref["reference_text"], x["language"])
        items.append({
            "screen_id": sid, "category": x["category"], "language": x["language"], "split": x["split"],
            "source_kind": x["source_kind"], "n_ocr_lines": len(lines), "cer": c["cer"], "wer_en": c["wer_en"],
            "token_f1": c["token_f1"], "token_recall": c["token_recall"], "token_precision": c["token_precision"],
            "line_f1": m["f1"], "line_precision": m["precision"], "line_recall": m["recall"],
            "matched_lines": m["matched"], "n_ref_lines": m["n_ref_lines"], "n_hyp_lines": m["n_hyp_lines"],
        })

    def agg(its):
        if not its:
            return {"n": 0}
        return {
            "n": len(its),
            "cer": float(sum(i["cer"] for i in its) / len(its)),
            "cer_median": float(sorted(i["cer"] for i in its)[len(its) // 2]),
            "wer_en": float(sum(i["wer_en"] for i in its if i["wer_en"] is not None) / max(1, sum(1 for i in its if i["wer_en"] is not None))) if any(i["wer_en"] is not None for i in its) else None,
            "token_f1": float(sum(i["token_f1"] for i in its) / len(its)),
            "token_recall": float(sum(i["token_recall"] for i in its) / len(its)),
            "line_f1": float(sum(i["line_f1"] for i in its) / len(its)),
            "line_precision": float(sum(i["line_precision"] for i in its) / len(its)),
            "line_recall": float(sum(i["line_recall"] for i in its) / len(its)),
        }
    by_lang = defaultdict(list); by_cat = defaultdict(list); by_split_lang = defaultdict(list)
    for it in items:
        by_lang[it["language"]].append(it); by_cat[it["category"]].append(it)
        by_split_lang[(it["split"], it["language"])].append(it)
    return {"name": name, "overall": agg(items), "by_language": {k: agg(v) for k, v in by_lang.items()},
            "by_category": {k: agg(v) for k, v in by_cat.items()},
            "by_split_language": {f"{k[0]}:{k[1]}": agg(v) for k, v in by_split_lang.items()},
            "items": items}


# ---------------- screen understanding evaluation ----------------

CAT_MAP = {"x_sns": "sns", "youtube": "youtube", "web": "web", "unknown_site": "other"}
CAT_SYNONYMS = {"x": "sns", "sns": "sns", "social": "sns", "twitter": "sns", "x_sns": "sns",
                "youtube": "youtube", "video": "youtube", "web": "web", "article": "web", "wikipedia": "web",
                "news": "web", "other": "other", "unknown": "other", "app": "other", "website": "web"}


def norm_cat(pred) -> str:
    if pred is None:
        return "other"
    p = norm_space(str(pred))
    for tok in re.findall(r"[a-z]+", p):
        if tok in CAT_SYNONYMS:
            return CAT_SYNONYMS[tok]
    for k, v in CAT_SYNONYMS.items():
        if k in p:
            return v
    return "other"


def attr_match(ref_attr: str, pred_source: str, ref_title: str = "") -> bool:
    if not pred_source or not str(pred_source).strip():
        return False
    p = norm_space(str(pred_source))
    if p in ("null", "none", "unknown", "n/a"):
        return False
    pc = norm_compact(p)
    r = ref_attr or ""
    # handle matching
    if "@" in r:
        m = re.search(r"@([a-z0-9_.-]+)", r.lower())
        if m and m.group(1) in p.lower():
            return True
    if r.startswith("wikipedia:") or r.startswith("arxiv:"):
        keys = [r.split(":", 1)[1], ref_title]
        for k in keys:
            kc = norm_compact(k)
            if len(kc) >= 3 and (kc in pc or pc in kc or fuzz.ratio(kc, pc) >= 72 or containment(kc, pc) >= 0.72):
                return True
        return False
    # host or title containment
    rc = norm_compact(r)
    if len(rc) >= 3 and (rc in pc or pc in rc or fuzz.ratio(rc, pc) >= 72 or containment(rc, pc) >= 0.72):
        return True
    tc = norm_compact(ref_title)
    if len(tc) >= 3 and (tc in pc or fuzz.ratio(tc, pc) >= 76 or containment(tc, pc) >= 0.72):
        return True
    return False


_EN_STOP = set("a an the is are was were be been being am of in on to for with by at from as into than then so such and or but if not no yes do does did have has had will would could should may might can this that these those it its they them their he she his her him we us our you your i me my mine also about over under more most much many some any each other only just very there here when where which who whom what how why all both few own same too s t d ll m o re ve y ain aren couldn didn doesn hadn hasn haven isn ma mightn mustn needn shan shouldn wasn weren won wouldn".split())

def grounding_tokens(text: str) -> set[str]:
    toks = ocr_tokens(text)
    out = set()
    for t in toks:
        if t.isascii():
            if t in _EN_STOP or len(t) <= 1 and not t.isdigit():
                continue
        out.add(t)
    return out


def evidence_tokens(text: str) -> set[str]:
    return grounding_tokens(text)


def evaluate_predictions(preds: dict[str, dict], screens: list[dict], refs: dict,
                         evidence_by_sid: dict[str, str], name: str) -> dict:
    """preds[sid] = {category, source, title, important_points:[str], uncertain: bool, latency_ms?}"""
    items = []
    for x in screens:
        sid = x["screen_id"]
        if sid not in preds:
            continue
        p = preds[sid] or {}
        ref = refs[sid]
        cat_gt = CAT_MAP[x["category"]]
        cat_pred = norm_cat(p.get("category"))
        attr_ok = attr_match(ref["reference_attribution"], p.get("source") or "", ref["reference_article_title"])
        title_ok = False
        if p.get("title"):
            tc, pc = norm_compact(ref["reference_article_title"]), norm_compact(str(p["title"]))
            if len(tc) >= 3 and (tc in pc or pc in tc or fuzz.ratio(tc, pc) >= 62 or containment(tc, pc) >= 0.65):
                title_ok = True
        points = [str(s).strip() for s in (p.get("important_points") or []) if str(s).strip()]
        # important-line coverage
        ref_imp = ref["reference_important_lines"]
        covered = 0
        for rl in ref_imp:
            if any(fuzz.partial_ratio(norm_space(rl), norm_space(pt)) >= 72 or containment(rl, pt) >= 0.62 or containment(pt, rl) >= 0.72 for pt in points):
                covered += 1
        imp_cov = covered / max(1, len(ref_imp)) if ref_imp else None
        # grounding of important points against independent evidence (DOM + OCR union)
        ev_toks = evidence_tokens(evidence_by_sid.get(sid, ""))
        unsupported_rates = []
        grounded_flags = []
        for pt in points:
            toks = grounding_tokens(pt)
            if not toks:
                continue
            sup = sum(1 for t in toks if t in ev_toks) / max(1, len(toks))
            unsupported_rates.append(1.0 - sup)
            grounded_flags.append(sup >= 0.65)
        grounding = {
            "n_points": len(points),
            "important_coverage": imp_cov,
            "mean_unsupported_token_rate": float(sum(unsupported_rates) / len(unsupported_rates)) if unsupported_rates else None,
            "point_grounded_rate": float(sum(grounded_flags) / len(grounded_flags)) if grounded_flags else None,
        }
        items.append({
            "screen_id": sid, "category": x["category"], "language": x["language"], "split": x["split"],
            "source_kind": x["source_kind"],
            "category_correct": int(cat_pred == cat_gt), "category_gt": cat_gt, "category_pred": cat_pred,
            "attribution_correct": int(attr_ok), "title_correct": int(title_ok),
            "uncertain": bool(p.get("uncertain", False)),
            "ref_has_attribution": bool(ref["reference_attribution"]),
            **grounding,
            "latency_ms": p.get("latency_ms"),
        })

    def agg(items):
        n = len(items)
        if not n:
            return {"n": 0}
        def mean(key, pred=lambda v: v is not None):
            vals = [i[key] for i in items if pred(i[key])]
            return float(sum(vals) / len(vals)) if vals else None
        return {
            "n": n,
            "category_accuracy": mean("category_correct"),
            "attribution_accuracy": mean("attribution_correct"),
            "title_accuracy": mean("title_correct"),
            "important_coverage": mean("important_coverage"),
            "point_grounded_rate": mean("point_grounded_rate"),
            "mean_unsupported_token_rate": mean("mean_unsupported_token_rate"),
            "uncertain_rate": mean("uncertain"),
            "abstention_ref_missing_cases": sum(1 for i in items if not i["ref_has_attribution"]),
            "latency_ms_mean": mean("latency_ms"),
        }
    return {
        "name": name, "overall": agg(items),
        "by_category": {k: agg([i for i in items if i["category"] == k]) for k in sorted({i["category"] for i in items})},
        "by_language": {k: agg([i for i in items if i["language"] == k]) for k in sorted({i["language"] for i in items})},
        "by_split": {k: agg([i for i in items if i["split"] == k]) for k in sorted({i["split"] for i in items})},
        "items": items,
    }


def rule_category(text: str) -> str:
    t = norm_space(text[:1500])
    if any(k in t for k in ["youtube", "チャンネル登録", "視聴", "再生回数", "高評価", "チャンネル", "subscribers", "views", "watch later", "訂閱", "订阅", "觀看次數", "观看次数", "播放"]):
        return "youtube"
    if re.search(r"@[a-z0-9_]{2,20}", t) and any(k in t for k in ["follow", "フォロー", "リポスト", "repost", "replies", "返信", "いいね", "likes", "mastodon", "posts", "投稿", "post"]):
        return "sns"
    if any(k in t for k in ["wikipedia", "ウィキペディア", "維基百科", "维基百科", "arxiv", "abstract", "doi", "参考文献", "脚注", "出典"]):
        return "web"
    return "other"


def make_ocr_only_pred(x: dict, ref: dict, ocr_lines: list[dict]) -> dict:
    text = concat_lines(ocr_lines)
    lines = [norm_space(l.get("text", "")) for l in ocr_lines if len(norm_space(l.get("text", ""))) >= 4]
    longest = sorted(lines, key=lambda s: -len(norm_compact(s)))[:3]
    return {"category": rule_category(text), "source": None, "title": lines[0] if lines else None,
            "important_points": longest, "uncertain": True}


def make_ax_rule_pred(x: dict, ref: dict, ocr_lines: list[dict]) -> dict:
    dom = x.get("dom") or {}
    ax_texts = [n["text"] for n in dom.get("ax_nodes", []) if n.get("text")]
    heads = [h.strip() for h in dom.get("headings", []) if h.strip()]
    all_txt = "\n".join(ax_texts) + "\n" + "\n".join(h.strip() for h in dom.get("headings", [])) + "\n" + concat_lines(ocr_lines)
    cat = rule_category(all_txt)
    # generic attribution heuristics from visible AX text only
    source = None
    m = re.search(r"@[A-Za-z0-9_.]{2,30}(?:@[A-Za-z0-9_.-]+)?", "\n".join(ax_texts))
    if m:
        source = m.group(0)
    elif cat == "youtube":
        m2 = re.search(r"@[A-Za-z0-9_.\-]{3,40}", "\n".join(ax_texts))
        source = m2.group(0) if m2 else (heads[0] if heads else None)
    elif heads:
        source = heads[0]
    pts = sorted([t for t in ax_texts if len(norm_compact(t)) >= 20], key=lambda s: -len(norm_compact(s)))[:4]
    if not pts:
        pts = sorted([l["text"] for l in ocr_lines if len(norm_compact(l["text"])) >= 20], key=lambda s: -len(norm_compact(s)))[:4]
    return {"category": cat, "source": source, "title": heads[0] if heads else (pts[0] if pts else None),
            "important_points": pts, "uncertain": False}


def clean_site_title(title: str) -> str:
    t = str(title or "").strip()
    for sep in [" - Wikipedia", " - ????", " - ????", " - YouTube", " - arXiv", " - Python", " | "] :
        if sep in t:
            t = t.split(sep)[0].strip()
    return t


def make_ax_rule_pred_v2(x: dict, ref: dict, ocr_lines: list[dict]) -> dict:
    """Improved research pipeline C: AX+OCR rules plus observable browser/app title & link host when available."""
    base = make_ax_rule_pred(x, ref, ocr_lines)
    title_raw = str(x.get("page_title") or "")
    low_title = norm_space(title_raw + " " + str(x.get("final_url") or ""))
    cat = base.get("category") or "other"
    if "youtube" in low_title:
        cat = "youtube"
    elif "twitter embed" in low_title or "mastodon" in low_title:
        cat = "sns"
    elif any(k in low_title for k in ["wikipedia", "????", "????", "arxiv", "python", "mdn", "documentation", "docs"]):
        cat = "web"
    elif cat == "other":
        # fall back to text rules (already applied); keep other
        pass
    elif cat == "youtube" or cat == "sns" or cat == "web":
        pass
    # title & source from page title/link host for web/other; keep handle-based source for SNS/YouTube
    clean_title = clean_site_title(title_raw)
    source = base.get("source")
    if cat == "web":
        source = clean_title or source
        if clean_title:
            base["title"] = clean_title
    elif cat == "other":
        host = ""
        try:
            from urllib.parse import urlparse
            host = urlparse(str(x.get("final_url") or x.get("url") or "")).netloc.lower().replace("www.", "")
        except Exception:
            host = ""
        if host:
            source = host
        if clean_title:
            base["title"] = clean_title
    elif cat == "sns":
        # keep @handle; title fallback to clean page title only if no meaningful post title
        if not base.get("title") and clean_title:
            base["title"] = clean_title
    base["category"] = cat
    if source:
        base["source"] = source
    # important points: prefer visible long AX nodes (already base); if none, OCR
    return base

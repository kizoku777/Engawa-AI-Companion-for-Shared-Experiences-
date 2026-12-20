#!/usr/bin/env python3
"""Phase 2/5: evaluate OCR-only vs OCR+layout heuristics against DOM-derived weak structure labels (real public web).

Methods compared (honest scope):
  A  DOM-derived article/main text (structured metadata "upper bound" reference; not available on Android unless DOM/WebView text exists)
  B  OCR only (all recognized text)
  C  OCR + layout heuristics (chrome/ad/cookie removal, heading font-size ranking, dedupe)
  D/E  OmniParser-like GUI parser / VLM teacher: NOT EXECUTED here (GPU unavailable); see TEACHER_COMPARISON.csv
Labels: DOM-derived weak labels (title/h1, article/main text, nav/ad/comment class containers) — noisy, NOT human GT.
Screenshots and DOM HTML stay ephemeral; this script only writes derived metrics to results/.
"""
from __future__ import annotations

import csv
import json
import os
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import sweb_features as F  # noqa: E402

try:
    from bs4 import BeautifulSoup
except Exception:
    BeautifulSoup = None


def dom_labels(html: str) -> dict:
    if not html or BeautifulSoup is None:
        return {}
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "noscript", "svg"]):
        tag.decompose()
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    h1s = [h.get_text(" ", strip=True) for h in soup.find_all("h1") if h.get_text(strip=True)]
    root = soup.find("article") or soup.find("main") or soup.body
    body_parts = []
    if root is not None:
        for x in root.find_all(["h1", "h2", "h3", "p", "li"]):
            t = x.get_text(" ", strip=True)
            if t and len(t) >= 2:
                body_parts.append(t)
    body_text = "\n".join(body_parts)
    # count class/id containers for weak labels
    reg = Counter()
    for el in soup.find_all(True):
        cls = " ".join(el.get("class") or []) + " " + (el.get("id") or "")
        if not cls.strip():
            continue
        if F.AD_RE.search(cls) or re.search(r"(^|[\s_-])(ad|ads|advert|sponsor|promo|banner)([\s_-]|$)", cls, re.I):
            reg["ad"] += 1
        if F.COOKIE_RE.search(cls) or re.search(r"cookie|consent", cls, re.I):
            reg["cookie"] += 1
        if F.COMMENT_RE.search(cls) or re.search(r"comment|reply|disqus", cls, re.I):
            reg["comment"] += 1
        if re.search(r"nav|menu|header|footer|sidebar|breadcrumb", cls, re.I):
            reg["nav"] += 1
    return {"title": title, "h1": h1s[0] if h1s else "", "n_h1": len(h1s), "body_text": body_text,
            "body_tokens": len(F.tokens(body_text)), "reg": dict(reg)}


def main():
    man = json.loads((ROOT / "data" / "web_capture_manifest.json").read_text(encoding="utf-8"))
    raw_dir = F.DATA_TMP / "dom_raw"
    rows = []
    for p in man["pages"]:
        pid = p["id"]
        ocr = F.load_ocr("web__" + pid)
        htmlp = raw_dir / f"{pid}.html"
        html = htmlp.read_text(encoding="utf-8", errors="ignore") if htmlp.exists() else ""
        dom = dom_labels(html) if html else {}
        rec = {"id": pid, "lang": p.get("lang"), "category": p.get("category"), "split": p.get("split"),
               "url": p.get("url"), "screenshot_ok": bool(p.get("screenshot_ok")), "ocr_ok": bool(ocr and not ocr.get("error")),
               "dom_ok": bool(dom and dom.get("body_tokens"))}
        if rec["ocr_ok"]:
            lines = F.ocr_lines(ocr, min_conf=30.0)
            W, H = F.img_dims(ocr)
            kept, reasons = F.extract_body_lines(lines, H)
            rec["n_ocr_lines"] = len(lines)
            rec["ocr_mean_conf"] = round(float(np.mean([l["conf"] for l in lines])) if lines else 0.0, 2)
            rec["ocr_chars"] = len(F.ocr_text(ocr))
            rec["drop_reasons"] = dict(reasons)
            hb = F.pick_heading_B(lines)
            hc = F.pick_heading_C(kept, H, W)
            txtB = "\n".join(l["text"] for l in lines)
            txtC = "\n".join(l["text"] for l in kept)
            rec["B_headline"] = (hb or {}).get("text", "")[:120]
            rec["C_headline"] = (hc or {}).get("text", "")[:120]
            rec["B_heading_font_h"] = round((hb or {}).get("h", 0.0), 1)
            rec["C_heading_font_h"] = round((hc or {}).get("h", 0.0), 1)
            tb, tc = F.tokens(txtB), F.tokens(txtC)
            rec["n_tokens_B"] = len(tb); rec["n_tokens_C"] = len(tc)
            rec["ocr_text_B"] = txtB[:4000]  # ephemeral diagnostics only (not written to repo)
            rec["ocr_text_C"] = txtC[:4000]
            # keyword-based page-level chrome flags from OCR
            low = F.strip_cjk_spaces(F.norm(txtB))
            rec["ocr_flags"] = {"ad": bool(F.AD_RE.search(low)), "cookie": bool(F.COOKIE_RE.search(low)),
                                "comment": bool(F.COMMENT_RE.search(low))}
        if rec["dom_ok"]:
            domtok = F.tokens(dom["body_text"])
            rec["dom_body_tokens"] = len(domtok)
            rec["dom_regions"] = dom["reg"]
            rec["dom_h1"] = dom["h1"][:160]
            rec["dom_title"] = dom["title"][:160]
            rec["dom_flags"] = {"ad": dom["reg"].get("ad", 0) > 0, "cookie": dom["reg"].get("cookie", 0) > 0,
                                "comment": dom["reg"].get("comment", 0) > 0}
            if rec["ocr_ok"]:
                ref = F.tokens(dom["h1"]) if dom["h1"] else F.tokens(dom["title"])
                for m in ("B", "C"):
                    htxt = rec[f"{m}_headline"]
                    rec[f"{m}_headline_p"], rec[f"{m}_headline_r"], rec[f"{m}_headline_f1"] = [round(x, 4) for x in F.f1(F.tokens(htxt), ref)] if htxt else (0, 0, 0)
                    rec[f"{m}_headline_hit"] = bool(rec[f"{m}_headline_f1"] >= 0.5)
                for m, toks in (("B", tb), ("C", tc)):
                    pp, rr, ff = F.f1(toks, domtok)
                    rec[f"{m}_body_precision"] = round(pp, 4); rec[f"{m}_body_recall"] = round(rr, 4); rec[f"{m}_body_f1"] = round(ff, 4)
        rows.append(rec)
        print(f"[web-eval] {pid:24s} ocr={rec['ocr_ok']} dom={rec['dom_ok']} "
              f"B_F1={rec.get('B_body_f1')} C_F1={rec.get('C_body_f1')} B_head={rec.get('B_headline_hit')} C_head={rec.get('C_headline_hit')}", flush=True)

    def mean(vals):
        vals = [v for v in vals if v is not None]
        return round(float(np.mean(vals)), 4) if vals else None

    both = [r for r in rows if r.get("ocr_ok") and r.get("dom_ok")]
    agg = {
        "n_pages_manifest": len(rows), "n_screenshot_ok": sum(1 for r in rows if r["screenshot_ok"]),
        "n_ocr_ok": sum(1 for r in rows if r["ocr_ok"]), "n_dom_ok": sum(1 for r in rows if r["dom_ok"]),
        "n_ocr_and_dom": len(both),
        "headline_B": {"hit_rate": mean([float(r.get("B_headline_hit", False)) for r in both]),
                       "mean_f1": mean([r.get("B_headline_f1") for r in both])},
        "headline_C": {"hit_rate": mean([float(r.get("C_headline_hit", False)) for r in both]),
                       "mean_f1": mean([r.get("C_headline_f1") for r in both])},
        "body_B": {"precision": mean([r.get("B_body_precision") for r in both]), "recall": mean([r.get("B_body_recall") for r in both]),
                   "f1": mean([r.get("B_body_f1") for r in both])},
        "body_C": {"precision": mean([r.get("C_body_precision") for r in both]), "recall": mean([r.get("C_body_recall") for r in both]),
                   "f1": mean([r.get("C_body_f1") for r in both])},
        "body_A_dom_reference": {"precision": 1.0, "recall": 1.0, "f1": 1.0,
                                  "note": "DOM article/main text is the reference itself (structured metadata upper bound)"},
    }
    # chrome/ad/cookie/comment page-level detection (OCR keywords vs DOM class-derived weak labels)
    for cat in ("ad", "cookie", "comment"):
        tp = fp = fn = tn = 0
        for r in both:
            truth = bool(r["dom_flags"].get(cat)); pred = bool(r.get("ocr_flags", {}).get(cat))
            tp += int(truth and pred); fp += int((not truth) and pred); fn += int(truth and (not pred)); tn += int((not truth) and (not pred))
        prec = tp / max(1, tp + fp); rec = tp / max(1, tp + fn)
        agg[f"page_flag_{cat}"] = {"tp": tp, "fp": fp, "fn": fn, "tn": tn, "precision": round(prec, 4), "recall": round(rec, 4),
                                    "f1": round(2 * prec * rec / max(1e-9, prec + rec), 4),
                                    "note": "DOM class/id weak label vs OCR keyword rule (noisy, document-level)"}
    # per-language OCR quality
    byl = defaultdict(list)
    for r in rows:
        if r["ocr_ok"]:
            byl[r["lang"]].append(r)
    agg["by_language"] = {}
    for lang, rs in sorted(byl.items()):
        agg["by_language"][lang] = {"n_ocr_pages": len(rs), "mean_ocr_conf": mean([r["ocr_mean_conf"] for r in rs]),
                                     "mean_ocr_lines": mean([r["n_ocr_lines"] for r in rs]),
                                     "mean_chars": mean([r["ocr_chars"] for r in rs]),
                                     "C_body_f1_vs_dom": mean([r.get("C_body_f1") for r in rs if "C_body_f1" in r]),
                                     "B_body_f1_vs_dom": mean([r.get("B_body_f1") for r in rs if "B_body_f1" in r])}
    # near-duplicate pages by SimHash on OCR text (report pairs with hamming <= 12)
    ocr_pages = [(r["id"], r["ocr_text_B"]) for r in rows if r.get("ocr_ok")]
    dups = []
    for i in range(len(ocr_pages)):
        for j in range(i + 1, len(ocr_pages)):
            hd = F.hamming(F.simhash64(ocr_pages[i][1]), F.simhash64(ocr_pages[j][1]))
            if hd <= 16:
                dups.append({"a": ocr_pages[i][0], "b": ocr_pages[j][0], "hamming": hd})
    agg["simhash_near_pairs_hamming_le_16"] = dups
    # strip large ephemeral text before saving
    for r in rows:
        r.pop("ocr_text_B", None); r.pop("ocr_text_C", None)
    out = {"schema": "engawa-sweb-web-structure-eval-v1", "annotation_type": "DOM-derived weak labels (NOT human GT)",
           "capture_manifest": "data/web_capture_manifest.json", "aggregate": agg, "pages": rows}
    F.save_json(ROOT / "results" / "web_structure_eval.json", out)
    cols = ["id", "lang", "category", "ocr_ok", "dom_ok", "n_ocr_lines", "ocr_mean_conf", "ocr_chars", "n_tokens_B", "n_tokens_C",
            "B_headline", "C_headline", "B_headline_f1", "C_headline_f1", "B_headline_hit", "C_headline_hit",
            "B_body_precision", "B_body_recall", "B_body_f1", "C_body_precision", "C_body_recall", "C_body_f1"]
    with (ROOT / "results" / "web_structure_eval.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in cols})
    print("AGG", json.dumps(agg, ensure_ascii=False)[:1600])


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Evaluate social-web VLM teacher predictions (gpu/sweb_teacher_run.py output) against existing weak/authored references.

Pred file: JSONL with {"id","domain","raw","parsed","valid",...}.
References:
  web (32 screenshots): DOM-derived weak labels (title/h1, article text, ad/comment class containers, language, category) — NOT human GT
  sns (24 synthetic authored screens): authored labels (author/handle/body/quoted/ad/comments) — synthetic, NOT real SNS data
  yt  (34 public thumbnails): real public titles / search language / tesseract OCR text (weak)
Outputs results/sweb_teacher_eval_<tag>.json
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import sweb_features as F  # noqa: E402
from analyze_web import dom_labels  # noqa: E402


def mean(xs):
    xs = [float(x) for x in xs if x is not None]
    return round(sum(xs) / len(xs), 4) if xs else None


def norm_lang(x):
    x = (x or "").strip().lower()
    if x.startswith("zh-hans") or x in ("zh-cn", "zh_cn", "chinese (simplified)", "zh"): return "zh-hans"
    if x.startswith("zh-hant") or x in ("zh-tw", "zh_tw", "chinese (traditional)"): return "zh-hant"
    if x.startswith("ja"): return "ja"
    if x.startswith("en"): return "en"
    return x


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pred", required=True)
    ap.add_argument("--tag", default="Qwen3-VL-2B")
    a = ap.parse_args()
    recs = {}
    for line in Path(a.pred).read_text(encoding="utf-8").splitlines():
        if line.strip():
            try:
                r = json.loads(line); recs[r["id"]] = r
            except Exception:
                pass
    out = {"schema": "engawa-sweb-teacher-eval-v1", "tag": a.tag, "n_records": len(recs),
           "n_valid": sum(1 for r in recs.values() if r.get("valid")), "domains": {}, "note": "teacher outputs are pseudo-labels evaluated against weak/authored references, NOT human GT"}

    # -------- web --------
    web = json.loads((ROOT / "data" / "web_capture_manifest.json").read_text(encoding="utf-8"))["pages"]
    raw_dir = F.DATA_TMP / "dom_raw"
    rows = []
    for p in web:
        if not p.get("screenshot_ok"):
            continue
        r = recs.get("web__" + p["id"])
        if not r or not r.get("valid"):
            rows.append({"id": p["id"], "valid": False}); continue
        par = r["parsed"] or {}
        htmlp = raw_dir / f"{p['id']}.html"
        dom = dom_labels(htmlp.read_text(encoding="utf-8", errors="ignore")) if htmlp.exists() else {}
        ref = F.tokens(dom.get("h1") or dom.get("title") or "")
        hl = str(par.get("headline") or "")
        _, _, f1 = F.f1(F.tokens(hl), ref) if ref and hl else (0, 0, 0)
        domtok = F.tokens(dom.get("body_text", ""))
        summary = " ".join([str(par.get("main_content_summary") or "")] + [str(x) for x in (par.get("key_facts") or [])])
        st = F.tokens(summary)
        # fraction of teacher-stated summary tokens found in DOM article text (grounding proxy)
        ground = len(st & domtok) / max(1, len(st)) if st else None
        reg = dom.get("reg", {})
        truth_ad = reg.get("ad", 0) > 0; pred_ad = bool(par.get("is_ad_present"))
        truth_cm = reg.get("comment", 0) > 0; pred_cm = bool(par.get("is_comment_section_present"))
        rows.append({"id": p["id"], "valid": True, "lang_true": p.get("lang"), "lang_pred": norm_lang(par.get("language")),
                     "lang_ok": norm_lang(par.get("language")) == p.get("lang"), "headline": hl[:120], "headline_f1": round(f1, 4),
                     "headline_hit": bool(f1 >= 0.5), "summary_grounding_proxy": None if ground is None else round(ground, 4),
                     "truth_ad": truth_ad, "pred_ad": pred_ad, "truth_comment": truth_cm, "pred_comment": pred_cm,
                     "prompt_injection_suspected": bool(par.get("prompt_injection_suspected")), "uncertain": bool(par.get("uncertain")),
                     "abstain": bool(par.get("abstain")), "app_or_site_type": par.get("app_or_site_type"),
                     "content_type": par.get("content_type"), "site_type_ok": (str(par.get("app_or_site_type") or "") == "news") == (p.get("category") == "news")})
    ok = [r for r in rows if r.get("valid")]
    def prf(tp, fp, fn):
        p = tp / max(1, tp + fp); r = tp / max(1, tp + fn)
        return {"tp": tp, "fp": fp, "fn": fn, "precision": round(p, 4), "recall": round(r, 4), "f1": round(2 * p * r / max(1e-9, p + r), 4)}
    tp = sum(1 for r in ok if r["truth_ad"] and r["pred_ad"]); fp = sum(1 for r in ok if (not r["truth_ad"]) and r["pred_ad"]); fn = sum(1 for r in ok if r["truth_ad"] and not r["pred_ad"])
    cm_tp = sum(1 for r in ok if r["truth_comment"] and r["pred_comment"]); cm_fp = sum(1 for r in ok if (not r["truth_comment"]) and r["pred_comment"]); cm_fn = sum(1 for r in ok if r["truth_comment"] and not r["pred_comment"])
    out["domains"]["web"] = {
        "n_expected": len(web), "n_returned_valid": len(ok), "json_valid_rate": round(len(ok) / max(1, len(web)), 4),
        "language_accuracy": mean([r["lang_ok"] for r in ok]),
        "headline_hit_rate_vs_dom": mean([r["headline_hit"] for r in ok]), "headline_f1_mean_vs_dom": mean([r["headline_f1"] for r in ok]),
        "summary_grounding_proxy_mean": mean([r["summary_grounding_proxy"] for r in ok]),
        "ad_flag": prf(tp, fp, fn), "comment_flag": prf(cm_tp, cm_fp, cm_fn),
        "prompt_injection_suspected_rate": mean([r["prompt_injection_suspected"] for r in ok]),
        "uncertain_rate": mean([r["uncertain"] for r in ok]), "abstain_rate": mean([r["abstain"] for r in ok]),
        "app_or_site_type_counts": dict(Counter(str(r["app_or_site_type"]) for r in ok)),
        "content_type_counts": dict(Counter(str(r["content_type"]) for r in ok)),
        "headline_hit_rate_cpu_heuristics_reference": {"ocr_only_B": 0.0, "ocr_layout_C": 0.2759},
        "items": rows}

    # -------- synthetic SNS --------
    syn = json.loads((ROOT / "data" / "synthetic_sns_manifest.json").read_text(encoding="utf-8"))["items"]
    srows = []
    for it in syn:
        lab = it["authored_labels"]; r = recs.get("syn__" + it["id"])
        if not r or not r.get("valid"):
            srows.append({"id": it["id"], "valid": False}); continue
        par = r["parsed"] or {}
        c = lambda label, field: round(F.containment(F.tokens(label), F.tokens(str(par.get(field) or ""))), 3)
        q = lab.get("quoted") or {}
        rec = {"id": it["id"], "valid": True, "scene": lab["scene"], "lang": lab["lang"],
               "author_cov": c(lab["author"]["name"], "post_author"), "handle_cov": c(lab["author"]["handle"], "post_handle"),
               "body_cov": c(lab["body"], "post_body"),
               "author_ok": c(lab["author"]["name"], "post_author") >= 0.6, "handle_ok": c(lab["author"]["handle"], "post_handle") >= 0.6,
               "body_ok": c(lab["body"], "post_body") >= 0.6,
               "true_ad": bool(lab.get("ad")), "pred_ad": bool(par.get("is_ad_present")) or bool(par.get("is_promoted")),
               "quote_truth": bool(q), "quote_pred": bool(par.get("has_quoted_post")),
               "quote_body_cov": c(q.get("body", ""), "quoted_body") if q else None,
               "quote_author_cov": c(q.get("author", {}).get("name", ""), "quoted_author") if q else None,
               "comment_truth_n": len(lab.get("comments") or []), "comment_pred": par.get("visible_comment_count"),
               "lang_ok": norm_lang(par.get("language")) == lab["lang"]}
        srows.append(rec)
    sok = [r for r in srows if r.get("valid")]
    ads = [r for r in sok if r["true_ad"]]; nonads = [r for r in sok if not r["true_ad"]]
    qs = [r for r in sok if r["quote_truth"]]
    out["domains"]["sns_synthetic"] = {
        "n_expected": len(syn), "n_returned_valid": len(sok), "json_valid_rate": round(len(sok) / max(1, len(syn)), 4),
        "language_accuracy": mean([r["lang_ok"] for r in sok]),
        "author_ok_rate": mean([r["author_ok"] for r in sok]), "handle_ok_rate": mean([r["handle_ok"] for r in sok]),
        "body_ok_rate": mean([r["body_ok"] for r in sok]),
        "ad_detection_recall": mean([r["pred_ad"] for r in ads]), "ad_detection_fpr": mean([r["pred_ad"] for r in nonads]),
        "quote_flag_accuracy": mean([r["quote_pred"] == r["quote_truth"] for r in sok]),
        "quote_body_cov_when_true": mean([r["quote_body_cov"] for r in qs]), "quote_author_cov_when_true": mean([r["quote_author_cov"] for r in qs]),
        "ocr_heuristics_reference": {"author_ok_rate": 0.25, "handle_ok_rate": 0.6667, "body_ok_rate": 0.2083, "ad_recall": 0.5, "ad_fpr": 0.0},
        "note": "SYNTHETIC authored screens (fictional accounts); comparisons to tesseract.js OCR heuristics from results/sns_eval.json", "items": srows}

    # -------- YouTube thumbnails --------
    yt = json.loads((ROOT / "data" / "youtube_capture_manifest.json").read_text(encoding="utf-8"))["videos"]
    yrows = []
    for v in yt:
        r = recs.get("yt__" + v["id"])
        if not r or not r.get("valid"):
            yrows.append({"id": v["id"], "valid": False}); continue
        par = r["parsed"] or {}
        tt = str(par.get("thumbnail_title_text") or "")
        _, _, f1 = F.f1(F.tokens(tt), F.tokens(v.get("title") or "")) if tt else (0, 0, 0)
        ocr = F.load_ocr("yt__" + v["id"]); ocrt = F.ocr_text(ocr) if ocr else ""
        yrows.append({"id": v["id"], "valid": True, "lang_true": v.get("search_hl"), "lang_pred": norm_lang(par.get("language")),
                      "lang_ok": norm_lang(par.get("language")) == v.get("search_hl"), "thumb_title_text": tt[:120], "title_f1": round(f1, 4),
                      "title_hit": bool(f1 >= 0.3), "text_count": par.get("text_count"),
                      "scene_desc_present": bool(str(par.get("thumbnail_scene_description") or "").strip()),
                      "uncertain": bool(par.get("uncertain")), "abstain": bool(par.get("abstain")),
                      "prompt_injection_suspected": bool(par.get("prompt_injection_suspected"))})
    yok = [r for r in yrows if r.get("valid")]
    out["domains"]["yt_thumbnails"] = {
        "n_expected": len(yt), "n_returned_valid": len(yok), "json_valid_rate": round(len(yok) / max(1, len(yt)), 4),
        "language_accuracy": mean([r["lang_ok"] for r in yok]),
        "thumb_title_text_vs_title_f1_mean": mean([r["title_f1"] for r in yok]),
        "title_hit_rate_f1_ge_0.3": mean([r["title_hit"] for r in yok]),
        "scene_description_present_rate": mean([r["scene_desc_present"] for r in yok]),
        "uncertain_rate": mean([r["uncertain"] for r in yok]), "abstain_rate": mean([r["abstain"] for r in yok]),
        "ocr_tesseract_reference_title_f1_mean": 0.0505,
        "items": yrows}
    outpath = ROOT / "results" / f"sweb_teacher_eval_{a.tag}.json"
    outpath.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for dom, v in out["domains"].items():
        print(dom, json.dumps({k: vv for k, vv in v.items() if k != "items"}, ensure_ascii=False)[:900])


if __name__ == "__main__":
    main()

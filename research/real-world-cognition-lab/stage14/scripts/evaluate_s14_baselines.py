#!/usr/bin/env python3
"""Stage 14 CPU baselines on expanded dataset: OCR+layout (tesseract.js and/or RapidOCR) vs DOM weak labels, and
lexical attribution baselines for subtitle->title. Outputs results/s14_baselines_<ocr>.json."""
from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import s14_features as F  # noqa: E402

DATA = json.loads((ROOT / "data" / "s14_dataset_manifest.json").read_text(encoding="utf-8"))


def mean(xs):
    xs = [float(x) for x in xs if x is not None]
    return round(sum(xs) / len(xs), 4) if xs else None


def ocr_job_id(kind: str, item: dict, ocr_name: str):
    if ocr_name == "tesseract":
        if item.get("origin") == "prior_b38293d":
            return {"web": "web__" + item["id"], "syn": "syn__" + item["id"], "yt": "yt__" + item["id"], "sns": "sns__" + item["id"]}[kind]
        return {"web": "s14web__" + item["id"], "syn": "s14syn__" + item["id"], "yt": "s14yt__" + item["id"], "sns": "s14sns__" + item["id"]}[kind]
    # rapidocr: keys are item ids from teacher items (web::<pid>, syn::<sid>, yt::<vid>)
    return {"web": "web::" + item["id"], "syn": "syn::" + item["id"], "yt": "yt::" + item["id"], "sns": "sns::" + item["id"]}[kind]


def load_rapidocr():
    p = Path(r"C:\Users\junca\AppData\Local\Temp\opencode\s14_gpu_out\rapidocr.jsonl")
    out = {}
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    r = json.loads(line); out[r["id"]] = r
                except Exception:
                    pass
    return out


def img_dims(rec, item):
    w = rec.get("image_w") or (rec.get("image_size") or {}).get("width") or 824
    h = rec.get("image_h") or (rec.get("image_size") or {}).get("height") or 1830
    return float(w), float(h)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ocr", default="tesseract", choices=["tesseract", "rapidocr"])
    a = ap.parse_args()
    rapid_cache = load_rapidocr() if a.ocr == "rapidocr" else {}

    def get_ocr(kind, item):
        jid = ocr_job_id(kind, item, a.ocr)
        if a.ocr == "rapidocr":
            return rapid_cache.get(jid)
        return F.ocr_load(jid)

    # ---------- Web OCR+layout baseline ----------
    rows = []
    for p in DATA["web"]:
        if not p.get("screenshot_ok"):
            continue
        rec = get_ocr("web", p)
        row = {"id": p["id"], "split": p["split"], "lang": p.get("lang"), "origin": p["origin"], "ocr_ok": bool(rec and not rec.get("error"))}
        if row["ocr_ok"]:
            lines = F.ocr_lines_norm(rec)
            W, H = img_dims(rec, p)
            dom = F.dom_labels_for(p["id"])
            ref = F.tokens(dom.get("h1") or dom.get("title") or "")
            has_head_ref = bool(ref)
            body_text = dom.get("body_text") or ""
            has_body_ref = bool(body_text) and not dom.get("meta_only")
            best = F.heading_heuristic(lines, W, H)
            hl = best["text"] if best else ""
            _, _, ff = F.f1(F.tokens(hl), ref) if (ref and hl) else (0.0, 0.0, 0.0)
            all_txt = " ".join(l["text"] for l in lines)
            body_tok = F.tokens(all_txt); domtok = F.tokens(body_text)
            bp, br, bf = F.f1(body_tok, domtok) if has_body_ref else (None, None, None)
            low = F.strip_cjk_spaces(F.norm(all_txt))
            reg = dom.get("reg", {}) if dom else {}
            has_reg = bool(dom)
            ref_full = F.tokens((dom.get("h1") or dom.get("title") or "") + " " + " ".join(body_text.split("\n")[:3])[:400]) if has_body_ref else set()
            row.update({"n_lines": len(lines), "ocr_chars": len(all_txt), "mean_conf": round(mean([l["conf"] for l in lines]) or 0, 2),
                        "output_retention_vs_ref": (round(F.containment(ref_full, body_tok), 4) if (has_body_ref and ref_full) else None),
                        "headline": hl[:100], "headline_f1": (round(ff, 4) if has_head_ref else None), "headline_hit": (bool(ff >= 0.5) if has_head_ref else None),
                        "has_headline_ref": has_head_ref, "has_body_ref": has_body_ref, "has_reg": has_reg,
                        "body_precision": (round(bp, 4) if bp is not None else None), "body_recall": (round(br, 4) if br is not None else None), "body_f1": (round(bf, 4) if bf is not None else None),
                        "truth_ad": reg.get("ad", 0) > 0, "pred_ad_kw": bool(F.AD_RE.search(low)),
                        "truth_comment": reg.get("comment", 0) > 0, "pred_comment_kw": bool(F.COMMENT_RE.search(low))})
        rows.append(row)
    out = {"schema": "engawa-s14-baselines-v1", "ocr_engine": a.ocr, "web_ocr_layout": {}, "attribution_lexical": {}}
    for sp in sorted({r["split"] for r in rows}):
        allr = [r for r in rows if r["split"] == sp]; ok = [r for r in allr if r["ocr_ok"]]
        okh = [r for r in ok if r.get("headline_hit") is not None]
        okb = [r for r in ok if r.get("body_precision") is not None]
        okr = [r for r in ok if r.get("has_reg")]
        tp = sum(1 for r in okr if r["truth_ad"] and r["pred_ad_kw"]); fp = sum(1 for r in okr if not r["truth_ad"] and r["pred_ad_kw"]); fn = sum(1 for r in okr if r["truth_ad"] and not r["pred_ad_kw"])
        ctp = sum(1 for r in okr if r["truth_comment"] and r["pred_comment_kw"]); cfp = sum(1 for r in okr if not r["truth_comment"] and r["pred_comment_kw"]); cfn = sum(1 for r in okr if r["truth_comment"] and not r["pred_comment_kw"])
        out["web_ocr_layout"][sp] = {"n_expected": len(allr), "n_ocr_ok": len(ok),
                                     "n_headline_ref_ok": len(okh), "n_body_ref_ok": len(okb), "n_reg_ok": len(okr),
                                     "headline_hit_rate_vs_dom": mean([r["headline_hit"] for r in okh]),
                                     "headline_f1_mean_vs_dom": mean([r["headline_f1"] for r in okh]),
                                     "body_precision_mean": mean([r["body_precision"] for r in okb]),
                                     "body_recall_mean": mean([r["body_recall"] for r in okb]), "mean_conf": mean([r["mean_conf"] for r in ok]),
                                     "output_retention_vs_ref_mean": mean([r["output_retention_vs_ref"] for r in okb]),
                                     "mean_lines": mean([r["n_lines"] for r in ok]),
                                     "ad_kw": {"tp": tp, "fp": fp, "fn": fn}, "comment_kw": {"tp": ctp, "fp": cfp, "fn": cfn}}
    out["web_ocr_layout"]["by_lang"] = {}
    for lg in sorted({r["lang"] for r in rows if r["ocr_ok"]}):
        ok = [r for r in rows if r["lang"] == lg and r["ocr_ok"]]
        okh = [r for r in ok if r.get("headline_hit") is not None]
        okb = [r for r in ok if r.get("body_precision") is not None]
        out["web_ocr_layout"]["by_lang"][lg] = {"n_ocr_ok": len(ok), "n_headline_ref_ok": len(okh), "n_body_ref_ok": len(okb),
                                               "headline_hit_rate_vs_dom": mean([r["headline_hit"] for r in okh]),
                                               "body_precision_mean": mean([r["body_precision"] for r in okb]), "mean_conf": mean([r["mean_conf"] for r in ok]),
                                               "mean_chars": mean([r["ocr_chars"] for r in ok])}
    out["web_ocr_layout"]["items"] = rows

    # ---------- Attribution lexical baselines ----------
    labs = json.loads((ROOT / "data" / "s14_attribution_labels.json").read_text(encoding="utf-8"))["labels"]
    # load teacher items (for transcript excerpts & candidates)
    items_path = Path(r"C:\Users\junca\AppData\Local\Temp\opencode\s14_gpu_stage\items.jsonl")
    attr_items = {}
    if items_path.exists():
        for l in items_path.read_text(encoding="utf-8").splitlines():
            if l.strip():
                it = json.loads(l)
                if it.get("task") == "yt_attribution":
                    attr_items[it["id"]] = it
    arows = []
    for l in labs:
        it = attr_items.get(l["id"])
        if not it:
            continue
        ex_tok = F.tokens(it.get("transcript_excerpt", ""))
        cands = it["candidates"]
        cand_toks = [F.tokens(c["title"]) for c in cands]
        # 1. token overlap (count of excerpt tokens appearing in title)
        scores_ov = [len(ex_tok & ct) for ct in cand_toks]
        # 2. char bigram overlap (normalized)
        ex_grams = F.tokens(" ".join(sorted(ex_tok)))
        # 3. BM25-like: idf-weighted overlap across the 5 candidates
        df = Counter()
        for ct in cand_toks:
            for t in ct: df[t] += 1
        def idf(t): return math.log(1 + (5 - df.get(t, 0) + 0.5) / (df.get(t, 0) + 0.5))
        scores_idf = [sum(idf(t) for t in (ex_tok & ct)) for ct in cand_toks]
        # 4. Jaccard
        scores_j = [len(ex_tok & ct) / max(1, len(ex_tok | ct)) for ct in cand_toks]
        # 5. shortest-title prior
        scores_short = [-len(c["title"]) for c in cands]
        rec = {"id": l["id"], "split": l["split"], "lang": l["lang"], "correct_letter": l["correct_letter"]}
        for nm, sc in (("token_overlap", scores_ov), ("idf_overlap", scores_idf), ("jaccard", scores_j), ("shortest_title_prior", scores_short)):
            best = cands[max(range(len(cands)), key=lambda i: sc[i])]["letter"]
            rec[nm] = best == l["correct_letter"]
        arows.append(rec)
    out["attribution_lexical"]["n"] = len(arows)
    out["attribution_lexical"]["methods"] = {}
    for nm in ("token_overlap", "idf_overlap", "jaccard", "shortest_title_prior"):
        out["attribution_lexical"]["methods"][nm] = {"accuracy": mean([r[nm] for r in arows]),
                                                      "by_split": {sp: mean([r[nm] for r in arows if r["split"] == sp]) for sp in ("train_channel", "eval_channel")}}
    out["attribution_lexical"]["items"] = arows
    (ROOT / "results" / f"s14_baselines_{a.ocr}.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("WROTE", f"results/s14_baselines_{a.ocr}.json")
    print("web:", json.dumps({k: {kk: vv for kk, vv in v.items() if kk in ("n_ocr_ok", "headline_hit_rate_vs_dom", "body_precision_mean", "body_recall_mean", "mean_conf")} for k, v in out["web_ocr_layout"].items() if k not in ("by_lang", "items")}, ensure_ascii=False))
    print("web by_lang:", json.dumps(out["web_ocr_layout"]["by_lang"], ensure_ascii=False))
    print("attr:", json.dumps({k: v for k, v in out["attribution_lexical"].items() if k != "items"}, ensure_ascii=False))


if __name__ == "__main__":
    main()

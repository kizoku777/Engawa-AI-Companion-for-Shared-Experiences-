#!/usr/bin/env python3
"""Phase 3: SNS/X layout understanding evaluation.

Two clearly separated parts:
  (1) SYNTHETIC authored SNS screens (24; fictional accounts, HTML-rendered): exact authored labels exist, so OCR+layout
      heuristics are measured (author/handle/body extraction, ad/quote/comment flags, near-duplicate detection).
  (2) REAL openly licensed SNS screenshots from Wikimedia Commons (<=28, mostly Reddit/YouTube UI/X): no labels exist,
      so only descriptive OCR / dedupe / keyword-flag statistics are reported. Never treated as labeled GT.
"""
from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import sweb_features as F  # noqa: E402


def mean(xs):
    xs = [float(x) for x in xs if x is not None]
    return round(float(np.mean(xs)), 4) if xs else None


def main():
    man = json.loads((ROOT / "data" / "synthetic_sns_manifest.json").read_text(encoding="utf-8"))
    items = man["items"]
    per = []
    for it in items:
        sid = it["id"]; lab = it["authored_labels"]
        ocr = F.load_ocr("syn__" + sid)
        ok = bool(ocr and not ocr.get("error"))
        if not ok:
            per.append({"id": sid, "lang": lab["lang"], "scene": lab["scene"], "ocr_ok": False})
            continue
        txt = F.ocr_text(ocr)
        tok = F.tokens(txt)
        lines = F.ocr_lines(ocr, min_conf=30.0)
        W, H = F.img_dims(ocr)
        kept, reasons = F.extract_body_lines(lines, H)
        kept_tok = F.tokens("\n".join(l["text"] for l in kept))
        rec = {"id": sid, "lang": lab["lang"], "scene": lab["scene"], "ocr_ok": True,
               "n_lines": len(lines), "mean_conf": round(float(np.mean([l["conf"] for l in lines])) if lines else 0.0, 2),
               "n_kept_lines": len(kept), "n_ocr_tokens": len(tok)}
        # author / handle / body coverage (token containment of authored tokens in OCR tokens)
        rec["author_cov"] = round(F.containment(F.tokens(lab["author"]["name"]), tok), 3)
        rec["handle_cov"] = round(F.containment(F.tokens(lab["author"]["handle"]), tok), 3)
        rec["body_cov"] = round(F.containment(F.tokens(lab["body"]), tok), 3)
        rec["author_ok"] = rec["author_cov"] >= 0.6
        rec["handle_ok"] = rec["handle_cov"] >= 0.6
        rec["body_ok"] = rec["body_cov"] >= 0.6
        rec["has_timestamp_ocr"] = bool(F.TS_RE.search(F.norm(txt)))
        # body extraction precision/recall from C kept lines vs authored body
        body_t = F.tokens(lab["body"])
        tp = len(kept_tok & body_t)
        rec["C_body_precision_vs_authored"] = round(tp / max(1, len(kept_tok)), 3)
        rec["C_body_recall_vs_authored"] = round(tp / max(1, len(body_t)), 3)
        # ad flag
        ocr_low = F.strip_cjk_spaces(F.norm(txt))
        rec["pred_ad"] = bool(F.AD_RE.search(ocr_low)); rec["true_ad"] = bool(lab.get("ad"))
        # quoted
        q = lab.get("quoted")
        if q:
            rec["quoted_body_cov"] = round(F.containment(F.tokens(q["body"]), tok), 3)
            rec["quoted_author_cov"] = round(F.containment(F.tokens(q["author"]["name"]), tok), 3)
            rec["quoted_detected"] = bool(rec["quoted_body_cov"] >= 0.5)
        # comments
        if lab.get("comments"):
            covs = [round(F.containment(F.tokens(c["body"]), tok), 3) for c in lab["comments"]]
            rec["comment_body_covs"] = covs
            rec["comments_detected"] = float(np.mean([c >= 0.5 for c in covs]))
        rec["pred_comment_keyword"] = bool(F.COMMENT_RE.search(ocr_low))
        per.append(rec)

    ok = [r for r in per if r.get("ocr_ok")]
    by_lang = {}
    for lg in sorted(set(r["lang"] for r in ok)):
        rs = [r for r in ok if r["lang"] == lg]
        by_lang[lg] = {"n": len(rs), "author_ok_rate": mean([r["author_ok"] for r in rs]), "handle_ok_rate": mean([r["handle_ok"] for r in rs]),
                       "body_ok_rate": mean([r["body_ok"] for r in rs]), "mean_conf": mean([r["mean_conf"] for r in rs])}
    ad_rows = [r for r in ok if r["true_ad"]]
    non_ad = [r for r in ok if not r["true_ad"]]
    q_rows = [r for r in ok if "quoted_detected" in r]
    c_rows = [r for r in ok if "comments_detected" in r and r["scene"] == "reply_thread"]
    # duplicate pairs within language: simple_post vs near_duplicate share body tokens
    synth_dup = {"positive_pairs": [], "negative_hamming": [], "positive_hamming": []}
    by_lang_scene = defaultdict(dict)
    for r in ok:
        by_lang_scene[r["lang"]][r["scene"]] = r
    ocr_txt = {}
    for it in items:
        oc = F.load_ocr("syn__" + it["id"])
        if oc and not oc.get("error"):
            ocr_txt[it["id"]] = F.ocr_text(oc)
    for lg, sc in by_lang_scene.items():
        if "simple_post" in sc and "near_duplicate" in sc:
            a, b = sc["simple_post"]["id"], sc["near_duplicate"]["id"]
            hd = F.hamming(F.simhash64(ocr_txt[a]), F.simhash64(ocr_txt[b]))
            jac = F.jaccard(F.tokens(ocr_txt[a]), F.tokens(ocr_txt[b]))
            synth_dup["positive_pairs"].append({"lang": lg, "a": a, "b": b, "simhash_hamming": hd, "token_jaccard": round(jac, 3)})
        ids_l = [r["id"] for r in ok if r["lang"] == lg]
        pos = {tuple(sorted((sc["simple_post"]["id"], sc["near_duplicate"]["id"])))} if ("simple_post" in sc and "near_duplicate" in sc) else set()
        for i in range(len(ids_l)):
            for j in range(i + 1, len(ids_l)):
                if tuple(sorted((ids_l[i], ids_l[j]))) in pos:
                    continue
                hd = F.hamming(F.simhash64(ocr_txt[ids_l[i]]), F.simhash64(ocr_txt[ids_l[j]]))
                synth_dup["negative_hamming"].append(hd)
    pos_h = [p["simhash_hamming"] for p in synth_dup["positive_pairs"]]
    neg_h = synth_dup["negative_hamming"]
    # retrieval-based dedupe Recall@1: for each of the 8 involved screens, nearest same-lang neighbour by SimHash should be the partner
    hit = 0; tot = 0
    for lg, sc in by_lang_scene.items():
        if "simple_post" in sc and "near_duplicate" in sc:
            for target, partner in ((sc["simple_post"]["id"], sc["near_duplicate"]["id"]), (sc["near_duplicate"]["id"], sc["simple_post"]["id"])):
                others = [r["id"] for r in ok if r["lang"] == lg and r["id"] != target]
                best = min(others, key=lambda o: F.hamming(F.simhash64(ocr_txt[target]), F.simhash64(ocr_txt[o])))
                hit += int(best == partner); tot += 1
    dup_summary = {"positive_pairs": synth_dup["positive_pairs"], "mean_positive_hamming": mean(pos_h), "mean_negative_hamming": mean(neg_h),
                   "separation_gap": round(mean(neg_h) - mean(pos_h), 2) if pos_h and neg_h else None,
                   "nearest_neighbor_dedupe_recall_at_1": round(hit / max(1, tot), 3), "n_pairs_retrieval": tot}

    # ---- real Commons SNS screenshots (descriptive only) ----
    real = {"n": 0, "ocr_ok": 0, "by_cluster": {}, "flag_rates": {}, "items": []}
    sns_man = ROOT / "data" / "sns_capture_manifest.json"
    if sns_man.exists():
        sm = json.loads(sns_man.read_text(encoding="utf-8"))
        for it in sm.get("items", []):
            ocr = F.load_ocr("sns__" + it["id"])
            rec = {"id": it["id"], "cluster": it["cluster"], "license": it.get("license"), "ocr_ok": bool(ocr and not ocr.get("error"))}
            if rec["ocr_ok"]:
                txt = F.ocr_text(ocr); lines = F.ocr_lines(ocr, 30.0)
                rec.update({"n_lines": len(lines), "mean_conf": round(float(np.mean([l["conf"] for l in lines])) if lines else 0.0, 2),
                            "flag_ad": bool(F.AD_RE.search(F.norm(txt))), "flag_cookie": bool(F.COOKIE_RE.search(F.norm(txt))),
                            "flag_comment": bool(F.COMMENT_RE.search(F.norm(txt))), "_text": txt})
            real["items"].append(rec)
        okr = [r for r in real["items"] if r["ocr_ok"]]
        real["n"] = len(real["items"]); real["ocr_ok"] = len(okr)
        cl = defaultdict(list)
        for r in okr:
            cl[r["cluster"]].append(r)
        for c, rs in cl.items():
            real["by_cluster"][c] = {"n": len(rs), "mean_conf": mean([r["mean_conf"] for r in rs]), "mean_lines": mean([r["n_lines"] for r in rs])}
        for fl in ("flag_ad", "flag_cookie", "flag_comment"):
            real["flag_rates"][fl] = mean([r[fl] for r in okr])
        for r in real["items"]:
            r.pop("_text", None)

    res = {"schema": "engawa-sweb-sns-eval-v1",
           "part1_synthetic_authored": {
               "n_screens": len(items), "n_ocr_ok": len(ok),
               "author_ok_rate": mean([r["author_ok"] for r in ok]), "handle_ok_rate": mean([r["handle_ok"] for r in ok]),
               "body_ok_rate": mean([r["body_ok"] for r in ok]), "timestamp_detect_rate": mean([r["has_timestamp_ocr"] for r in ok]),
               "C_body_precision_vs_authored": mean([r["C_body_precision_vs_authored"] for r in ok]),
               "C_body_recall_vs_authored": mean([r["C_body_recall_vs_authored"] for r in ok]),
               "ad_detection_recall": mean([r["pred_ad"] for r in ad_rows]), "ad_detection_fpr": mean([r["pred_ad"] for r in non_ad]),
               "quoted_body_detect_rate": mean([r["quoted_detected"] for r in q_rows]), "quoted_author_cov": mean([r["quoted_author_cov"] for r in q_rows]),
               "comment_body_detect_rate": mean([r["comments_detected"] for r in c_rows]),
               "comment_keyword_fpr_non_thread": mean([r["pred_comment_keyword"] for r in ok if r["scene"] != "reply_thread"]),
               "by_lang": by_lang, "near_duplicate_simhash": dup_summary,
               "note": "SYNTHETIC authored screens (fictional accounts) - labels are authored, not human GT, not real X data."},
           "part2_real_commons_sns": real,
           "items_synthetic": per}
    F.save_json(ROOT / "results" / "sns_eval.json", res)
    s1 = res["part1_synthetic_authored"]
    print("SNS synthetic:", json.dumps({k: s1[k] for k in s1 if k not in ("by_lang", "near_duplicate_simhash")}, ensure_ascii=False))
    print("SNS dup:", json.dumps(s1["near_duplicate_simhash"], ensure_ascii=False)[:600])
    print("SNS real:", json.dumps({k: real[k] for k in ("n", "ocr_ok", "by_cluster", "flag_rates")}, ensure_ascii=False)[:800])


if __name__ == "__main__":
    main()

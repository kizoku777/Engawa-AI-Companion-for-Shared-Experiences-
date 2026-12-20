#!/usr/bin/env python3
"""Stage 14: evaluate VLM teacher predictions (s14_teacher_run.py output) per task on the expanded dataset.

Tasks:
  web_structure  : language, headline vs DOM weak label (h1/title), summary grounding proxy, ad/comment weak flags, abstention
  sns_structure  : synthetic authored labels (seen layouts train vs unseen layouts eval): author/handle/body, multi-post recall, ads, quote, comments, notifications, JSON validity
  yt_thumbnail   : thumbnail_title_text vs real title, language, scene description
  yt_attribution : A-E choice accuracy against data/s14_attribution_labels.json
Outputs: results/s14_teacher_eval_<tag>.json (+ prints compact summary)
"""
from __future__ import annotations

import argparse
import json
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


def norm_lang(x):
    x = str(x or "").strip().lower().replace("_", "-")
    if x.startswith("zh-hans") or x in ("zh-cn", "zh", "chinese (simplified)", "simplified chinese"): return "zh-hans"
    if x.startswith("zh-hant") or x in ("zh-tw", "zh-hk", "chinese (traditional)", "traditional chinese"): return "zh-hant"
    if x.startswith("ja"): return "ja"
    if x.startswith("en"): return "en"
    return x or "other"


def prf(tp, fp, fn):
    p = tp / max(1, tp + fp); r = tp / max(1, tp + fn)
    return {"tp": tp, "fp": fp, "fn": fn, "precision": round(p, 4), "recall": round(r, 4), "f1": round(2 * p * r / max(1e-9, p + r), 4)}


def eval_web(recs):
    pages = {p["id"]: p for p in DATA["web"]}
    rows = []
    dom_cache = {}
    for pid, p in pages.items():
        rec = recs.get("web::" + pid)
        if rec is None:
            continue
        par = rec.get("parsed") if rec.get("valid") else None
        row = {"id": pid, "split": p["split"], "lang": p.get("lang"), "origin": p["origin"], "valid": bool(par)}
        if not par:
            rows.append(row); continue
        dom = F.dom_labels_for(pid)
        ref = F.tokens(dom.get("h1") or dom.get("title") or "")
        hl = str(par.get("headline") or "")
        pp, rr, ff = F.f1(F.tokens(hl), ref) if (ref and hl) else (0.0, 0.0, 0.0)
        domtok = F.tokens(dom.get("body_text", ""))
        summ = " ".join([str(par.get("main_content_summary") or "")] + [str(x) for x in (par.get("key_facts") or [])])
        st = F.tokens(summ)
        ground = len(st & domtok) / max(1, len(st)) if st else None
        reg = dom.get("reg", {})
        truth_ad = reg.get("ad", 0) > 0; pred_ad = bool(par.get("is_ad_present"))
        truth_cm = reg.get("comment", 0) > 0; pred_cm = bool(par.get("is_comment_section_present"))
        row.update({"lang_pred": norm_lang(par.get("language")), "lang_ok": norm_lang(par.get("language")) == p.get("lang"),
                    "headline": hl[:100], "headline_f1": round(ff, 4), "headline_hit": bool(ff >= 0.5),
                    "summary_grounding_proxy": None if ground is None else round(ground, 4),
                    "output_retention_vs_ref": round(F.containment(F.tokens((dom.get("h1") or dom.get("title") or "") + " " + " ".join(dom.get("body_text", "").split("\n")[:3])[:400]),
                                                                         F.tokens(" ".join([hl, str(par.get("main_content_summary") or ""), " ".join(str(x) for x in (par.get("key_facts") or []))]))), 4),
                    "truth_ad": truth_ad, "pred_ad": pred_ad, "truth_comment": truth_cm, "pred_comment": pred_cm,
                    "prompt_injection_suspected": bool(par.get("prompt_injection_suspected")),
                    "uncertain": bool(par.get("uncertain")), "abstain": bool(par.get("abstain")),
                    "site_type": par.get("app_or_site_type"), "content_type": par.get("content_type")})
        rows.append(row)
    out = {"n_expected": len(pages), "by_split": {}, "by_lang": {}}
    for sp in sorted({r["split"] for r in rows}):
        ok = [r for r in rows if r["split"] == sp and r.get("valid")]
        exp = [r for r in rows if r["split"] == sp]
        tp = sum(1 for r in ok if r["truth_ad"] and r["pred_ad"]); fp = sum(1 for r in ok if not r["truth_ad"] and r["pred_ad"]); fn = sum(1 for r in ok if r["truth_ad"] and not r["pred_ad"])
        ctp = sum(1 for r in ok if r["truth_comment"] and r["pred_comment"]); cfp = sum(1 for r in ok if not r["truth_comment"] and r["pred_comment"]); cfn = sum(1 for r in ok if r["truth_comment"] and not r["pred_comment"])
        out["by_split"][sp] = {"n_expected": len(exp), "n_valid": len(ok), "json_valid_rate": round(len(ok) / max(1, len(exp)), 4),
                               "language_accuracy": mean([r["lang_ok"] for r in ok]),
                               "headline_hit_rate_vs_dom": mean([r["headline_hit"] for r in ok]),
                               "headline_f1_mean_vs_dom": mean([r["headline_f1"] for r in ok]),
                               "summary_grounding_proxy_mean": mean([r["summary_grounding_proxy"] for r in ok]),
                               "output_retention_vs_ref_mean": mean([r["output_retention_vs_ref"] for r in ok]),
                               "ad_flag": prf(tp, fp, fn), "comment_flag": prf(ctp, cfp, cfn),
                               "prompt_injection_suspected_rate": mean([r["prompt_injection_suspected"] for r in ok]),
                               "uncertain_rate": mean([r["uncertain"] for r in ok]), "abstain_rate": mean([r["abstain"] for r in ok]),
                               "site_type_counts": dict(Counter(str(r.get("site_type")) for r in ok)),
                               "content_type_counts": dict(Counter(str(r.get("content_type")) for r in ok))}
    for lg in sorted({r["lang"] for r in rows if r.get("valid")}):
        ok = [r for r in rows if r["lang"] == lg and r.get("valid")]
        out["by_lang"][lg] = {"n_valid": len(ok), "headline_hit_rate_vs_dom": mean([r["headline_hit"] for r in ok]),
                              "language_accuracy": mean([r["lang_ok"] for r in ok]), "headline_f1_mean": mean([r["headline_f1"] for r in ok])}
    out["items"] = rows
    return out


def eval_sns(recs):
    items = DATA["sns_synthetic"]
    rows = []
    for s in items:
        rec = recs.get("syn::" + s["id"])
        if rec is None:
            continue
        par = rec.get("parsed") if rec.get("valid") else None
        lab = s["authored_labels"]
        row = {"id": s["id"], "split": s["split"], "scene": s["scene"], "lang": s["lang"], "valid": bool(par)}
        if not par:
            rows.append(row); continue
        combined_parts = [str(par.get("post_body") or ""), str(par.get("quoted_body") or ""), str(par.get("main_content_summary") or ""),
                          str(par.get("headline") or ""), " ".join(str(x) for x in (par.get("key_facts") or []))]
        posts = par.get("posts") if isinstance(par.get("posts"), list) else []
        for p in posts:
            if isinstance(p, dict):
                combined_parts.append(str(p.get("body") or "")); combined_parts.append(str(p.get("author") or ""))
        combined = " ".join(combined_parts)
        ctok = F.tokens(combined)
        author = lab["author"]; body = lab["body"]
        def cov(label, text_tokens):
            return round(F.containment(F.tokens(label), text_tokens), 3)
        row.update({
            "lang_pred": norm_lang(par.get("language")), "lang_ok": norm_lang(par.get("language")) == s["lang"],
            "author_cov": cov(author["name"], F.tokens(str(par.get("post_author") or "") + " " + combined)),
            "handle_cov": cov(author["handle"], F.tokens(str(par.get("post_handle") or "") + " " + combined)),
            "body_cov": cov(body, F.tokens(str(par.get("post_body") or "") + " " + combined)),
            "true_ad": bool(lab.get("ad")), "pred_ad": bool(par.get("is_ad_present")) or bool(par.get("is_promoted")),
            "quote_truth": bool(lab.get("quoted")), "quote_pred": bool(par.get("has_quoted_post")),
            "comment_truth": bool(lab.get("comments")), "comment_pred": bool(par.get("has_comments")) or (isinstance(par.get("visible_comment_count"), (int, float)) and par.get("visible_comment_count", 0) > 0),
            "post_count_pred": par.get("post_count"),
        })
        row["author_ok"] = row["author_cov"] >= 0.6; row["handle_ok"] = row["handle_cov"] >= 0.6; row["body_ok"] = row["body_cov"] >= 0.6
        # multi-post / notification coverage using combined text tokens
        if lab.get("posts"):
            covs = [round(F.containment(F.tokens(x["body"]), ctok), 3) for x in lab["posts"]]
            row["multi_post_covs"] = covs; row["multi_post_recall"] = round(sum(1 for c in covs if c >= 0.5) / len(covs), 3)
        if lab.get("notifications"):
            covs = [round(F.containment(F.tokens(x["actor"]["name"]), ctok), 3) for x in lab["notifications"]]
            row["notification_actor_covs"] = covs; row["notification_actor_recall"] = round(sum(1 for c in covs if c >= 0.6) / len(covs), 3)
        if lab.get("quoted"):
            row["quoted_body_cov"] = cov(lab["quoted"]["body"], F.tokens(str(par.get("quoted_body") or "") + " " + combined))
            row["quoted_author_cov"] = cov(lab["quoted"]["author"]["name"], F.tokens(str(par.get("quoted_author") or "") + " " + combined))
        if lab.get("comments"):
            row["comment_body_covs"] = [round(F.containment(F.tokens(c["body"]), ctok), 3) for c in lab["comments"]]
        rows.append(row)
    out = {"by_split": {}, "by_scene": {}}
    for sp in ("train_layout", "eval_sns_unseen_layout"):
        exp = [r for r in rows if r["split"] == sp]; ok = [r for r in exp if r.get("valid")]
        ads = [r for r in ok if r["true_ad"]]; nonads = [r for r in ok if not r["true_ad"]]
        qs = [r for r in ok if r["quote_truth"]]; nonq = [r for r in ok if not r["quote_truth"]]
        cs = [r for r in ok if r["comment_truth"]]; nonc = [r for r in ok if not r["comment_truth"]]
        mp = [r for r in ok if "multi_post_recall" in r]
        nf = [r for r in ok if "notification_actor_recall" in r]
        out["by_split"][sp] = {
            "n_expected": len(exp), "n_valid": len(ok), "json_valid_rate": round(len(ok) / max(1, len(exp)), 4),
            "language_accuracy": mean([r["lang_ok"] for r in ok]),
            "author_ok_rate": mean([r["author_ok"] for r in ok]), "handle_ok_rate": mean([r["handle_ok"] for r in ok]), "body_ok_rate": mean([r["body_ok"] for r in ok]),
            "ad_detection_recall": mean([r["pred_ad"] for r in ads]), "ad_detection_fpr": mean([r["pred_ad"] for r in nonads]),
            "quote_flag_accuracy": mean([r["quote_pred"] == r["quote_truth"] for r in ok]),
            "quote_body_cov_when_true": mean([r.get("quoted_body_cov") for r in qs]), "quoted_author_cov": mean([r.get("quoted_author_cov") for r in qs]),
            "comment_flag_accuracy": mean([r["comment_pred"] == r["comment_truth"] for r in ok]),
            "multi_post_recall_mean": mean([r["multi_post_recall"] for r in mp]),
            "notification_actor_recall_mean": mean([r["notification_actor_recall"] for r in nf]),
            "by_lang_n_valid": dict(Counter(r["lang"] for r in ok)),
        }
    for sc in sorted({r["scene"] for r in rows}):
        ok = [r for r in rows if r["scene"] == sc and r.get("valid")]
        sp0 = [r for r in rows if r["scene"] == sc][0]["split"]
        out["by_scene"][sc] = {"split": sp0, "n_valid": len(ok), "n_total": sum(1 for r in rows if r["scene"] == sc),
                               "author_ok_rate": mean([r["author_ok"] for r in ok]), "body_ok_rate": mean([r["body_ok"] for r in ok]),
                               "language_accuracy": mean([r["lang_ok"] for r in ok]),
                               "multi_post_recall_mean": mean([r.get("multi_post_recall") for r in ok]),
                               "notification_actor_recall_mean": mean([r.get("notification_actor_recall") for r in ok])}
    out["items"] = rows
    return out


def eval_yt(recs):
    vids = {v["id"]: v for v in DATA["youtube"]}
    rows = []
    for vid, v in vids.items():
        rec = recs.get("yt::" + vid)
        if rec is None:
            continue
        par = rec.get("parsed") if rec.get("valid") else None
        row = {"id": vid, "split": v["split"], "lang": v.get("lang"), "origin": v.get("origin"), "valid": bool(par)}
        if not par:
            rows.append(row); continue
        tt = str(par.get("thumbnail_title_text") or "")
        _, _, ff = F.f1(F.tokens(tt), F.tokens(v.get("title") or "")) if tt else (0.0, 0.0, 0.0)
        row.update({"lang_pred": norm_lang(par.get("language")), "lang_ok": norm_lang(par.get("language")) == v.get("lang"),
                    "thumb_title_text": tt[:100], "title_f1": round(ff, 4), "title_hit": bool(ff >= 0.3),
                    "scene_desc_present": bool(str(par.get("thumbnail_scene_description") or "").strip()),
                    "text_count": par.get("text_count"), "uncertain": bool(par.get("uncertain")), "abstain": bool(par.get("abstain"))})
        rows.append(row)
    out = {"by_split": {}, "by_lang": {}}
    for sp in ("train_channel", "eval_channel"):
        exp = [r for r in rows if r["split"] == sp]; ok = [r for r in exp if r.get("valid")]
        out["by_split"][sp] = {"n_expected": len(exp), "n_valid": len(ok), "json_valid_rate": round(len(ok) / max(1, len(exp)), 4),
                               "language_accuracy": mean([r["lang_ok"] for r in ok]),
                               "thumb_title_text_vs_title_f1_mean": mean([r["title_f1"] for r in ok]),
                               "title_hit_rate_f1_ge_0.3": mean([r["title_hit"] for r in ok]),
                               "scene_description_present_rate": mean([r["scene_desc_present"] for r in ok]),
                               "uncertain_rate": mean([r["uncertain"] for r in ok]), "abstain_rate": mean([r["abstain"] for r in ok])}
    for lg in sorted({r["lang"] for r in rows if r.get("valid")}):
        ok = [r for r in rows if r["lang"] == lg and r.get("valid")]
        out["by_lang"][lg] = {"n_valid": len(ok), "title_f1_mean": mean([r["title_f1"] for r in ok]), "language_accuracy": mean([r["lang_ok"] for r in ok])}
    out["items"] = rows
    return out


def eval_attr(recs):
    labs = json.loads((ROOT / "data" / "s14_attribution_labels.json").read_text(encoding="utf-8"))["labels"]
    rows = []
    for l in labs:
        rec = recs.get(l["id"])
        if rec is None:
            continue
        par = rec.get("parsed") if rec.get("valid") else None
        choice = str((par or {}).get("choice") or "").strip().upper()[:1]
        rows.append({"id": l["id"], "split": l["split"], "lang": l["lang"], "valid": bool(par), "choice": choice,
                     "correct_letter": l["correct_letter"], "correct": choice == l["correct_letter"],
                     "confidence": (par or {}).get("confidence")})
    out = {"by_split": {}, "by_lang": {}}
    for sp in ("train_channel", "eval_channel"):
        rs = [r for r in rows if r["split"] == sp]
        out["by_split"][sp] = {"n": len(rs), "n_valid": sum(1 for r in rs if r["valid"]),
                               "accuracy": mean([r["correct"] for r in rs]), "accuracy_on_valid": mean([r["correct"] for r in rs if r["valid"]])}
    for lg in sorted({r["lang"] for r in rows}):
        rs = [r for r in rows if r["lang"] == lg]
        out["by_lang"][lg] = {"n": len(rs), "accuracy": mean([r["correct"] for r in rs])}
    out["items"] = rows
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pred", required=True, help="teacher predictions JSONL")
    ap.add_argument("--tag", required=True)
    a = ap.parse_args()
    recs = {}
    for line in Path(a.pred).read_text(encoding="utf-8").splitlines():
        if line.strip():
            try:
                r = json.loads(line); recs[r["id"]] = r
            except Exception:
                pass
    res = {"schema": "engawa-s14-teacher-eval-v1", "tag": a.tag, "n_records": len(recs),
           "n_valid": sum(1 for r in recs.values() if r.get("valid")),
           "by_task": dict(Counter(r.get("task") for r in recs.values())),
           "note": "teacher outputs are pseudo-labels evaluated against DOM weak labels / authored synthetic labels / real public titles — NOT human GT",
           "web_structure": eval_web(recs), "sns_structure": eval_sns(recs), "yt_thumbnail": eval_yt(recs), "yt_attribution": eval_attr(recs)}
    out = ROOT / "results" / f"s14_teacher_eval_{a.tag}.json"
    out.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print("WROTE", out)
    print("web", {k: {kk: vv for kk, vv in v.items() if kk in ("n_valid", "json_valid_rate", "language_accuracy", "headline_hit_rate_vs_dom", "headline_f1_mean_vs_dom", "summary_grounding_proxy_mean")} for k, v in res["web_structure"]["by_split"].items()})
    print("sns", {k: {kk: vv for kk, vv in v.items() if kk in ("n_valid", "json_valid_rate", "language_accuracy", "author_ok_rate", "handle_ok_rate", "body_ok_rate", "multi_post_recall_mean", "notification_actor_recall_mean", "quote_flag_accuracy", "comment_flag_accuracy", "ad_detection_recall", "ad_detection_fpr")} for k, v in res["sns_structure"]["by_split"].items()})
    print("yt", {k: {kk: vv for kk, vv in v.items() if kk in ("n_valid", "json_valid_rate", "title_f1_mean", "thumb_title_text_vs_title_f1_mean", "title_hit_rate_f1_ge_0.3", "language_accuracy")} for k, v in res["yt_thumbnail"]["by_split"].items()})
    print("attr", res["yt_attribution"]["by_split"])


if __name__ == "__main__":
    main()

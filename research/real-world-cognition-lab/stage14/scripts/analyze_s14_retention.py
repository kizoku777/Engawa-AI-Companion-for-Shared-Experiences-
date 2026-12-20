#!/usr/bin/env python3
"""Stage 14: matched-subset comparisons & semantic information retention (CPU).

For web pages with DOM labels:
  ref = DOM h1/title + first 2 body sentences (weak reference; NOT human GT)
  retention_ocr = |tokens(ref) ∩ tokens(OCR text)| / |tokens(ref)|
  retention_teacher = |tokens(ref) ∩ tokens(teacher headline+summary+key_facts)| / |tokens(ref)|
Also computes matched comparisons on the subset of items covered by each teacher prediction file (incl. prior b38293d run).
Outputs results/s14_retention_matched.json
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import s14_features as F  # noqa: E402

DATA = json.loads((ROOT / "data" / "s14_dataset_manifest.json").read_text(encoding="utf-8"))


def mean(xs):
    xs = [float(x) for x in xs if x is not None]
    return round(sum(xs) / len(xs), 4) if xs else None


def ref_text(dom):
    h = dom.get("h1") or dom.get("title") or ""
    body = (dom.get("body_text") or "").split("\n")
    first = " ".join(body[:3])[:400]
    return (h + " " + first).strip()


def main():
    import re
    out = {"schema": "engawa-s14-retention-matched-v1", "web_retention": {}, "teacher_matched": {}}
    # load OCR caches
    tess = {}
    for p in DATA["web"]:
        if not p.get("screenshot_ok"):
            continue
        jid = ("web__" if p["origin"] == "prior_b38293d" else "s14web__") + p["id"]
        rec = F.ocr_load(jid)
        if rec and not rec.get("error"):
            tess[p["id"]] = " ".join(l["text"] for l in F.ocr_lines_norm(rec))
    rows = []
    for p in DATA["web"]:
        if not p.get("screenshot_ok"):
            continue
        dom = F.dom_labels_for(p["id"])
        if dom.get("meta_only") or not (dom.get("body_text") or ""):
            continue  # body reference unavailable (consistent with baselines n_body_ref_ok)
        ref = F.tokens(ref_text(dom))
        if not ref:
            continue
        ot = tess.get(p["id"], "")
        ret_o = F.containment(ref, F.tokens(ot)) if ot else None
        rows.append({"id": p["id"], "split": p["split"], "lang": p.get("lang"), "ref_n": len(ref), "retention_ocr_tesseract": None if ret_o is None else round(ret_o, 4)})
    out["web_retention"]["ocr_tesseract"] = {
        "n": len(rows),
        "overall": mean([r["retention_ocr_tesseract"] for r in rows]),
        "by_split": {sp: mean([r["retention_ocr_tesseract"] for r in rows if r["split"] == sp]) for sp in sorted({r["split"] for r in rows})},
        "by_lang": {lg: mean([r["retention_ocr_tesseract"] for r in rows if r["lang"] == lg]) for lg in sorted({r["lang"] for r in rows})},
    }
    # rapidocr if available
    rp = Path(r"C:\Users\junca\AppData\Local\Temp\opencode\s14_gpu_out\rapidocr.jsonl")
    rapid = {}
    if rp.exists():
        for line in rp.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                if r.get("id", "").startswith("web::"):
                    rapid[r["id"][5:]] = " ".join(l["text"] for l in F.ocr_lines_norm(r))
    if rapid:
        for r in rows:
            t = rapid.get(r["id"])
            r["retention_ocr_rapidocr"] = round(F.containment(F.tokens(ref_text(F.dom_labels_for(r["id"]))), F.tokens(t)), 4) if t else None
        out["web_retention"]["ocr_rapidocr"] = {"n": sum(1 for r in rows if r.get("retention_ocr_rapidocr") is not None),
                                                "overall": mean([r.get("retention_ocr_rapidocr") for r in rows]),
                                                "by_split": {sp: mean([r.get("retention_ocr_rapidocr") for r in rows if r["split"] == sp]) for sp in sorted({r["split"] for r in rows})},
                                                "by_lang": {lg: mean([r.get("retention_ocr_rapidocr") for r in rows if r["lang"] == lg]) for lg in sorted({r["lang"] for r in rows})}}
    out["web_retention"]["items"] = rows

    # teachers: use the evaluator's output_retention_vs_ref (full headline+summary+key_facts) and compare with OCR
    # retention on the IDENTICAL valid page ids (matched subset).
    for f in sorted((ROOT / "results").glob("s14_teacher_eval_*.json")):
        ev = json.loads(f.read_text(encoding="utf-8")); tag = ev.get("tag", f.stem)
        items = ev.get("web_structure", {}).get("items", [])
        valid = [it for it in items if it.get("valid")]
        rets = [it.get("output_retention_vs_ref") for it in valid if it.get("output_retention_vs_ref") is not None]
        by_split = {}
        for it in valid:
            if it.get("output_retention_vs_ref") is not None:
                by_split.setdefault(it["split"], []).append(it["output_retention_vs_ref"])
        matched = {}
        for eng, src in (("ocr_tesseract", tess), ("ocr_rapidocr", rapid)):
            if eng == "ocr_rapidocr" and not rapid:
                continue
            vals = []
            for it in valid:
                pid = it["id"]; t = src.get(pid)
                if not t:
                    continue
                dom = F.dom_labels_for(pid)
                if dom.get("meta_only") or not (dom.get("body_text") or ""):
                    continue
                ref = F.tokens(ref_text(dom))
                if ref:
                    vals.append(F.containment(ref, F.tokens(t)))
            matched[eng] = {"n": len(vals), "output_retention_mean": mean(vals)}
        out["teacher_matched"][tag] = {
            "n_valid_web": len(valid), "n_with_retention": len(rets),
            "teacher_output_retention_mean": mean(rets),
            "teacher_output_retention_by_split": {k: mean(v) for k, v in by_split.items()},
            "matched_ocr_retention_same_pages": matched,
            "gap_teacher_minus_ocr_tesseract": (round(mean(rets) - matched["ocr_tesseract"]["output_retention_mean"], 4) if rets and matched.get("ocr_tesseract", {}).get("output_retention_mean") is not None else None),
            "gap_teacher_minus_ocr_rapidocr": (round(mean(rets) - matched["ocr_rapidocr"]["output_retention_mean"], 4) if rets and matched.get("ocr_rapidocr", {}).get("output_retention_mean") is not None else None),
            "source": f.name,
            "note": "teacher retention = output_retention_vs_ref (headline+summary+key_facts vs DOM weak ref); OCR baseline computed on the identical valid page ids (matched subset)."}
    (ROOT / "results" / "s14_retention_matched.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k != "web_retention"}, ensure_ascii=False)[:1500])
    print("retention:", json.dumps({k: v for k, v in out["web_retention"].items() if k != "items"}, ensure_ascii=False))


if __name__ == "__main__":
    main()

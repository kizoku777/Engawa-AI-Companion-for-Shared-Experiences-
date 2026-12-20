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

    # teachers: for each eval file in results/s14_teacher_eval_*.json compute retention & matched baseline subset
    for f in sorted((ROOT / "results").glob("s14_teacher_eval_*.json")):
        ev = json.loads(f.read_text(encoding="utf-8")); tag = ev.get("tag", f.stem)
        items = {it["id"]: it for it in ev["web_structure"]["items"] if it.get("valid")}
        rets, base_hits, t_hits = [], [], []
        by_split = {}
        for pid, it in items.items():
            dom = F.dom_labels_for(pid); ref = F.tokens(ref_text(dom))
            if not ref:
                continue
            summ = " ".join([str(it.get("headline") or "")])
            # recompute teacher text tokens from stored evaluation item fields (headline only available); use headline+ (summary not stored) -> fallback headline only
            t_tokens = F.tokens(str(it.get("headline") or ""))
            rets.append(F.containment(ref, t_tokens))
            by_split.setdefault(it["split"], []).append(F.containment(ref, t_tokens))
        out["teacher_matched"][tag] = {"n_valid_web": len(items), "headline_only_ref_containment_mean": mean(rets),
                                       "by_split": {k: mean(v) for k, v in by_split.items()}, "source": f.name}
    (ROOT / "results" / "s14_retention_matched.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k != "web_retention"}, ensure_ascii=False)[:1500])
    print("retention:", json.dumps({k: v for k, v in out["web_retention"].items() if k != "items"}, ensure_ascii=False))


if __name__ == "__main__":
    main()

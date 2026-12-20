#!/usr/bin/env python3
"""Stage 14 matched-subset comparisons (same page ids for both methods) + exact McNemar tests.

Outputs results/s14_matched_comparisons.json:
  - web_headline: for each teacher eval tag (valid web items with non-null headline_hit) vs tesseract.js / RapidOCR heuristic C
    on identical page ids, overall and by split (student-only / rule-only discordant pages, exact two-sided McNemar p).
  - attribution: teacher (if any eval tag has yt_attribution items) vs lexical rules on eval_channel (n=9), exact McNemar.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"


def load(p):
    p = Path(p)
    if not p.is_absolute():
        p = ROOT / p
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def mcnemar(a: int, b: int, c: int, d: int):
    """a=both correct, b=method1 only, c=method2 only, d=both wrong. Exact two-sided binomial on discordant pairs."""
    n = b + c
    if n == 0:
        p = 1.0
    else:
        tail = sum(math.comb(n, k) for k in range(0, min(b, c) + 1)) / (2 ** n)
        p = min(1.0, 2.0 * tail)
    return {"both_correct": a, "method1_only": b, "method2_only": c, "both_wrong": d, "p_exact_two_sided": round(p, 4)}


def main():
    out = {"schema": "engawa-s14-matched-comparisons-v1", "web_headline": {}, "attribution": {}}
    baselines = {}
    for nm in ("tesseract", "rapidocr"):
        b = load(RES / f"s14_baselines_{nm}.json")
        if b:
            baselines[nm] = {x["id"]: x for x in b["web_ocr_layout"].get("items", []) if x.get("ocr_ok")}
    ev_files = sorted(RES.glob("s14_teacher_eval_*.json"))
    for f in ev_files:
        ev = json.loads(f.read_text(encoding="utf-8")); tag = ev.get("tag", f.stem)
        w = ev.get("web_structure", {}).get("items", [])
        tvalid = [it for it in w if it.get("valid") and it.get("headline_hit") is not None]
        if not tvalid:
            continue
        entry = {}
        for bn, bi in baselines.items():
            matched = [it for it in tvalid if it.get("id") in bi and bi[it["id"]].get("headline_hit") is not None]
            def stats(items):
                if not items:
                    return None
                a = b = c = d = 0
                for it in items:
                    th = bool(it["headline_hit"]); oh = bool(bi[it["id"]]["headline_hit"])
                    if th and oh: a += 1
                    elif th and not oh: b += 1
                    elif oh and not th: c += 1
                    else: d += 1
                r = mcnemar(a, b, c, d); r["n"] = len(items)
                r["teacher_hit_rate"] = round((a + b) / len(items), 4); r["ocr_hit_rate"] = round((a + c) / len(items), 4)
                return r
            per_split = {}
            for sp in ("train_wiki", "eval_web", "eval_unknown"):
                s = stats([it for it in matched if it["split"] == sp])
                if s: per_split[sp] = s
            entry[bn] = {"all": stats(matched), "by_split": per_split, "id_list": [it["id"] for it in matched]}
        out["web_headline"][tag] = entry
        # attribution
        a_items = ev.get("yt_attribution", {}).get("items", [])
        if a_items:
            b = baselines.get("tesseract")
            # lexical rule choices are recomputed by run_s14_distill; here compare teacher vs rule using distill attribution output if present
            out["attribution"][tag] = {"n_items": len(a_items), "n_valid": sum(1 for x in a_items if x.get("valid")),
                                       "accuracy_eval_channel": ev["yt_attribution"]["by_split"].get("eval_channel", {}).get("accuracy"),
                                       "accuracy_train_channel": ev["yt_attribution"]["by_split"].get("train_channel", {}).get("accuracy"),
                                       "accuracy_overall": ev["yt_attribution"].get("accuracy")}
    # exact per-item teacher vs lexical (idf_overlap) rule on eval_channel attribution items
    import sys
    from collections import Counter
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import s14_features as F
    items_path = Path(r"C:\Users\junca\AppData\Local\Temp\opencode\s14_gpu_stage\items.jsonl")
    labs = (load(ROOT / "data" / "s14_attribution_labels.json") or {}).get("labels", [])
    if items_path.exists() and labs:
        attr_items = {}
        for line in items_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                it = json.loads(line)
                if it.get("task") == "yt_attribution":
                    attr_items[it["id"]] = it
        rule_choice = {}
        for lb in labs:
            it = attr_items.get(lb["id"])
            if not it:
                continue
            ex = F.tokens(it["transcript_excerpt"]); cands = it["candidates"]; ctoks = [F.tokens(c["title"]) for c in cands]
            df = Counter(t for ct in ctoks for t in ct)
            idf = lambda t: math.log(1 + (5 - df.get(t, 0) + 0.5) / (df.get(t, 0) + 0.5))
            sc = [sum(idf(t) for t in (ex & ct)) for ct in ctoks]
            rule_choice[lb["id"]] = cands[int(max(range(len(sc)), key=lambda i: sc[i]))]["letter"]
        for f in ev_files:
            ev = json.loads(f.read_text(encoding="utf-8")); tag = ev.get("tag", f.stem)
            a_items = [x for x in ev.get("yt_attribution", {}).get("items", []) if x.get("split") == "eval_channel" and x.get("choice")]
            if not a_items:
                continue
            a = b = c = d = 0
            for x in a_items:
                th = x["choice"] == x["correct_letter"]; rc = rule_choice.get(x["id"]) == x["correct_letter"]
                if th and rc: a += 1
                elif th and not rc: b += 1
                elif rc and not th: c += 1
                else: d += 1
            r = mcnemar(a, b, c, d); r.update({"n": len(a_items), "teacher_hit_rate": round((a + b) / len(a_items), 4), "rule_hit_rate": round((a + c) / len(a_items), 4)})
            out["attribution"][tag] = {"eval_channel_vs_idf_overlap": r}
            out["attribution"].setdefault("note", "idf_overlap rule reconstructed from teacher items; eval_channel n=9")
    (RES / "s14_matched_comparisons.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # console summary
    for tag, e in out["web_headline"].items():
        for bn, v in e.items():
            if v.get("all"):
                a = v["all"]; print(f"{tag:35s} vs {bn:9s} n={a['n']} teacher {a['teacher_hit_rate']:.3f} ocr {a['ocr_hit_rate']:.3f} teacher_only {a['method1_only']} ocr_only {a['method2_only']} p={a['p_exact_two_sided']}")
                for sp, s in v["by_split"].items():
                    print(f"    {sp:12s} n={s['n']} teacher {s['teacher_hit_rate']:.3f} ocr {s['ocr_hit_rate']:.3f} t_only {s['method1_only']} o_only {s['method2_only']} p={s['p_exact_two_sided']}")
    print("attribution", json.dumps(out["attribution"], ensure_ascii=False)[:400])


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Regenerate models/manifest.json from actual files and distillation results (all students are NOT_ADOPTED)."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MDIR = ROOT / "models"
RES = ROOT / "results"


def main():
    dec = {}
    for f in sorted(RES.glob("s14_distill_*.json")):
        d = json.loads(f.read_text(encoding="utf-8")); tag = d.get("tag")
        hs = d.get("headline_selector", {})
        rule = (hs.get("heuristic_C_font_rank", {}).get("eval", {}) or {}).get("headline_hit_vs_dom")
        for m, short in (("LR_teacher_distilled", "lr"), ("MLP8_teacher_distilled", "mlp")):
            if m in hs:
                e = hs[m].get("eval", {}) or {}; mc = hs[m].get("eval_vs_heuristic_C_mcnemar_exact", {}) or {}
                h = e.get("headline_hit_vs_dom"); p = mc.get("p_exact_two_sided")
                ok = h is not None and rule is not None and h > rule and p is not None and p < 0.05
                item = {"tag": tag, "ocr": d.get("ocr_engine"), "student": m, "decision": "ADOPTED" if ok else "NOT_ADOPTED",
                        "eval_n": e.get("n"), "eval_hit_vs_dom": h, "rule_hit_vs_dom": rule, "mcnemar_p_exact_two_sided": p,
                        "eval_f1_vs_dom_mean": e.get("headline_f1_vs_dom_mean")}
                dec[f"headline_selector_{tag}_{short}.json"] = item
                dec[f"headline_selector_{tag}_{short}.npz"] = item
        ab = d.get("attribution_student", {})
        if ab.get("student_logistic"):
            st = ab["student_logistic"].get("eval_accuracy"); rb = max([v for v in ab.get("lexical_rules_eval", {}).values() if v is not None], default=None)
            dec[f"attr_scorer_{tag}.json"] = {"tag": tag, "student": "tiny logistic (7 lexical features)", "decision": "ADOPTED" if (st is not None and rb is not None and st > rb) else "NOT_ADOPTED",
                                               "eval_n": ab.get("n_eval"), "eval_accuracy": st, "rule_accuracy": rb, "teacher_eval_accuracy": ab.get("teacher_eval_accuracy"),
                                               "label_source": ab["student_logistic"].get("label_source")}
    files = []
    for p in sorted(MDIR.iterdir()):
        if not p.is_file() or p.name == "manifest.json":
            continue
        info = dec.get(p.name, {"decision": "NOT_ADOPTED", "note": "not mapped to a distill result (research artifact)"})
        files.append({"path": p.name, "bytes": p.stat().st_size, **info})
    total = sum(x["bytes"] for x in files)
    adopted = [x for x in files if x.get("decision") == "ADOPTED"]
    out = {"schema": "engawa-s14-models-manifest-v2", "adopted_for_android": bool(adopted),
           "note": "RESEARCH ARTIFACTS ONLY - no student model beats the existing rule with statistical credibility on the site-disjoint eval pages, so none are adopted for Android. Keep the existing font-rank layout rules and Stage 3 search. See DISTILLATION_REPORT.md, MODEL_COMPARISON.csv, results/s14_distill_*.json.",
           "decision_rule": "ADOPTED iff eval hit > same-OCR-rule eval hit AND exact two-sided McNemar p < 0.05 (and for attribution, student eval accuracy > best lexical rule).",
           "total_bytes": total, "budget_bytes": 10485760, "n_files": len(files), "n_adopted": len(adopted),
           "parity": "pure-numpy LR/MLP agree with sklearn predictions on 8/8 eval pages in every headline run (see results/s14_distill_*.json headline_selector.parity)",
           "files": files}
    (MDIR / "manifest.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("models", len(files), "total_bytes", total, "adopted", len(adopted))


if __name__ == "__main__":
    main()

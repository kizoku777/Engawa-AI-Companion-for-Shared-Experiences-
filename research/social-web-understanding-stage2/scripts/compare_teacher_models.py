"""Matched 20-screen test-subset comparison: Qwen3-VL-2B vs Qwen3-VL-4B vs AX/OCR rules and OCR engines."""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"


def main():
    ev = json.loads((RES / "real_eval.json").read_text(encoding="utf-8"))
    subset = set(json.loads((ROOT / "data" / "teacher_4b_subset.json").read_text(encoding="utf-8")))

    def agg_items(items, keys, bool_keys=()):
        items = list(items)
        if not items:
            return {"n": 0}
        out = {"n": len(items)}
        for k in keys:
            vals = [i[k] for i in items if i.get(k) is not None]
            out[k] = sum(vals) / len(vals) if vals else None
        for out_name, k in bool_keys:
            vals = [1.0 if i[k] else 0.0 for i in items if i.get(k) is not None]
            out[out_name] = sum(vals) / len(vals) if vals else None
        return out

    def slice_method(m, keys, groups=(), bool_keys=()):
        items = [i for i in m.get("items", []) if i["screen_id"] in subset]
        res = {"overall": agg_items(items, keys, bool_keys)}
        for g in groups:
            by = defaultdict(list)
            for i in items:
                by[i[g]].append(i)
            res[f"by_{g}"] = {k: agg_items(v, keys, bool_keys) for k, v in sorted(by.items())}
        return res

    ocr_keys = ["cer", "line_f1", "line_precision", "line_recall", "token_f1", "token_recall", "wer_en"]
    screen_keys = ["important_coverage", "point_grounded_rate", "mean_unsupported_token_rate", "latency_ms"]
    screen_bool_keys = [("category_accuracy", "category_correct"), ("attribution_accuracy", "attribution_correct"),
                        ("title_accuracy", "title_correct")]
    out = {"schema": "engawa_s2_teacher_4b_matched_v1", "subset_n": len(subset),
           "note": "All methods evaluated on the exact same 20 test screens (5 per domain, all 4 languages). "
                   "Qwen3-VL-4B was run only on this subset due to T4 15.6GB/time limits. "
                   "OCR metrics use DOM-derived reference; screen metrics use independent DOM reference.",
           "ocr": {}, "methods": {}}
    for name, o in ev["ocr"].items():
        out["ocr"][name] = slice_method(o, ocr_keys, ("category", "language"))
    for name, m in ev["methods"].items():
        out["methods"][name] = slice_method(m, screen_keys, ("category", "language"), screen_bool_keys)
    (RES / "teacher_4b_matched_comparison.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    for name, m in out["methods"].items():
        ov = m["overall"]
        print(name, {k: round(ov[k], 4) if isinstance(ov[k], float) else ov[k] for k in ("n", "category_accuracy", "attribution_accuracy", "title_accuracy", "important_coverage", "point_grounded_rate", "mean_unsupported_token_rate")})
    for name, m in out["ocr"].items():
        ov = m["overall"]
        print("OCR", name, {k: round(ov[k], 4) if isinstance(ov[k], float) else ov[k] for k in ("n", "cer", "line_f1", "token_f1", "wer_en")})


if __name__ == "__main__":
    main()

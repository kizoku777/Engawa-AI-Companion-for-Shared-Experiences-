"""Evaluate OCR engines and screen-understanding methods on real captured screens (DOM reference; no teacher self-labels)."""
from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from stage2_eval import (  # noqa: E402
    concat_lines, eval_ocr, evaluate_predictions, make_ax_rule_pred, make_ax_rule_pred_v2, make_ocr_only_pred,
)

DATA = ROOT / "data"
RES = ROOT / "results"


def load_json(p: Path, default=None):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else (default if default is not None else {})


def ocr_lines_from_result(data: dict | None) -> dict[str, list[dict]]:
    if not data:
        return {}
    files = data.get("files", data)
    out = {}
    for sid, v in files.items():
        if isinstance(v, dict) and "lines" in v:
            out[sid] = v["lines"]
    return out


def main():
    screens = load_json(DATA / "real_screens.json")
    refs = load_json(DATA / "reference_screens.json")
    test_screens = [s for s in screens if s["split"] == "test"]
    ocr_sets = {}
    for name, fn in [("old_rapidocr123", "ocr_old_rapidocr123.json"), ("modern_rapidocr310", "ocr_modern_rapidocr310.json")]:
        d = load_json(RES / fn, None)
        if d:
            ocr_sets[name] = ocr_lines_from_result(d)
    old_map = ocr_sets.get("old_rapidocr123", {})
    modern_map = ocr_sets.get("modern_rapidocr310", {})
    primary_ocr = modern_map or old_map

    # evidence union (DOM visible reference + independent OCR outputs)
    evidence = {}
    for x in screens:
        sid = x["screen_id"]
        parts = [refs[sid]["reference_text"]]
        for m in (old_map, modern_map):
            if sid in m:
                parts.append(concat_lines(m[sid]))
        evidence[sid] = "\n".join(parts)

    out = {"ocr": {}, "methods": {}, "teacher_raw_files": []}
    # OCR evaluations on all screens with available lines
    for name, mp in ocr_sets.items():
        out["ocr"][name] = eval_ocr(mp, screens, refs, name)

    # teacher output files
    teacher_ocr_sets = {}
    teacher_screen_preds = {}
    for p in sorted(RES.glob("teacher_*.json")):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        if "screens" not in d:
            continue
        model = d.get("model", p.stem)
        out["teacher_raw_files"].append({"file": p.name, "model": d.get("model_id"), "gpu": d.get("gpu"),
                                         "n": len(d.get("screens", {})), "load_seconds": d.get("load_seconds"),
                                         "elapsed_wall_s": d.get("elapsed_wall_s")})
        ocr_lines_map = {}
        preds = {}
        for sid, rec in d["screens"].items():
            raw = rec.get("ocr_raw") or ""
            raw = "\n".join(l for l in raw.splitlines() if not l.strip().startswith("```"))
            lns = [{"text": t.strip(), "bbox": [0, i * 20, 0, 16]} for i, t in enumerate(raw.splitlines()) if t.strip()]
            ocr_lines_map[sid] = lns
            sp = rec.get("screen_parsed") or {}
            points = sp.get("important_points") or []
            if isinstance(points, str):
                points = [points]
            preds[sid] = {
                "category": sp.get("category"), "source": sp.get("source"), "title": sp.get("title"),
                "important_points": points if isinstance(points, list) else [],
                "uncertain": bool(sp.get("uncertain", True)),
                "latency_ms": (rec.get("screen_elapsed_s") or 0) * 1000.0,
            }
        if ocr_lines_map:
            teacher_ocr_sets[model] = ocr_lines_map
            out["ocr"][f"teacher_ocr:{model}"] = eval_ocr(ocr_lines_map, screens, refs, f"teacher_ocr:{model}")
        teacher_screen_preds[model] = preds

    # baselines on test split (primary OCR)
    base_ocr = {s["screen_id"]: make_ocr_only_pred(s, refs[s["screen_id"]], primary_ocr.get(s["screen_id"], [])) for s in test_screens}
    base_ax = {s["screen_id"]: make_ax_rule_pred(s, refs[s["screen_id"]], primary_ocr.get(s["screen_id"], [])) for s in test_screens}
    out["methods"]["A_ocr_only_gist"] = evaluate_predictions(base_ocr, test_screens, refs, evidence, "A_ocr_only_gist")
    out["methods"]["B_ax_ocr_rules"] = evaluate_predictions(base_ax, test_screens, refs, evidence, "B_ax_ocr_rules")
    base_c = {s["screen_id"]: make_ax_rule_pred_v2(s, refs[s["screen_id"]], primary_ocr.get(s["screen_id"], [])) for s in test_screens}
    out["methods"]["C_ax_ocr_title_rules"] = evaluate_predictions(base_c, test_screens, refs, evidence, "C_ax_ocr_title_rules")

    # teacher methods (each model evaluated on its own available test screens, not a union across models)
    for model, preds in teacher_screen_preds.items():
        t_screens = [s for s in test_screens if s["screen_id"] in preds]
        out["methods"][f"D_vlm_teacher:{model}"] = evaluate_predictions(preds, t_screens, refs, evidence, f"D_vlm_teacher:{model}")
        # OCR + VLM fusion
        fused = {}
        for s in t_screens:
            sid = s["screen_id"]
            p = dict(preds.get(sid, {}))
            ocr_lines = primary_ocr.get(sid, [])
            ocr_pts = sorted([l["text"] for l in ocr_lines if len("".join(l["text"].split())) >= 16], key=lambda t: -len(t))[:2]
            pts = []
            for pt in list(p.get("important_points") or []) + ocr_pts:
                if pt and all(pt != q for q in pts):
                    pts.append(pt)
            p["important_points"] = pts[:5]
            fused[sid] = p
        out["methods"][f"E_ocr_vlm_fusion:{model}"] = evaluate_predictions(fused, t_screens, refs, evidence, f"E_ocr_vlm_fusion:{model}")
        fused2 = {}
        for s in t_screens:
            sid = s["screen_id"]
            p = dict(fused.get(sid, {}))
            axp = make_ax_rule_pred(s, refs[sid], primary_ocr.get(sid, []))
            if not p.get("source") or str(p.get("source")).lower() in ("null", "none"):
                p["source"] = axp.get("source")
            if not p.get("title") or str(p.get("title")).lower() in ("null", "none"):
                p["title"] = axp.get("title")
            pts = list(p.get("important_points") or [])
            for pt in axp.get("important_points") or []:
                if pt not in pts:
                    pts.append(pt)
            p["important_points"] = pts[:5]
            fused2[sid] = p
        out["methods"][f"F_ax_ocr_vlm_fusion:{model}"] = evaluate_predictions(fused2, t_screens, refs, evidence, f"F_ax_ocr_vlm_fusion:{model}")

    (RES / "real_eval.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

    # console summary (ascii safe)
    for name, o in out["ocr"].items():
        ov = o["overall"]
        print(f"OCR {name}: n={ov.get('n')} CER={ov.get('cer'):.3f} tokF1={ov.get('token_f1'):.3f} lineF1={ov.get('line_f1'):.3f}"
              if ov.get("n") else f"OCR {name}: n=0")
    for name, m in out["methods"].items():
        ov = m["overall"]
        print(f"METHOD {name}: n={ov.get('n')} catAcc={ov.get('category_accuracy')} attrAcc={ov.get('attribution_accuracy')} "
              f"titleAcc={ov.get('title_accuracy')} impCov={ov.get('important_coverage')} grounded={ov.get('point_grounded_rate')} "
              f"unsupported={ov.get('mean_unsupported_token_rate')}")


if __name__ == "__main__":
    main()

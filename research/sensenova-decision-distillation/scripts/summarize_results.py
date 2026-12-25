#!/usr/bin/env python3
"""Aggregate predictions/export/runtime measurements into report tables, failure cases and cost simulation."""
from __future__ import annotations
import csv, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import eval_metrics as M

SCENES = M.SCENES
POS_CATS = M.POS_CATS
NEG_CATS = M.NEG_CATS


def load_jsonl(p):
    p = Path(p)
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.exists() else []


def parse_pred_rows(rows):
    out = []
    for r in rows:
        if r.get("error") is not None or r.get("speak") is None:
            continue
        out.append({"id": r["id"], "speak": float(r["speak"]), "scene": r.get("scene", "unknown"),
                    "scene_probs": r.get("scene_probs"), "bbox": r.get("bbox")})
    return out


def baseline_rows(recs, split):
    out = []
    for r in recs:
        if r["split"] != split: continue
        out.append({"id": r["id"], "speak": 1.0 if r["baseline"]["allowed"] else 0.0,
                    "scene": "unknown", "bbox": r["baseline"]["roi"],
                    "vlm_image": bool(r["baseline"]["filter_allowed"]),
                    "text_first": bool(r["baseline"]["text_first_skip"])})
    return out


def threshold_for(rows, recs, split="val"):
    by = {r["id"]: r for r in recs}
    vals = [r for r in rows if by.get(r["id"], {}).get("split") == split and r.get("speak") is not None and r.get("error") is None]
    if not vals:
        return None
    return M.best_threshold([by[r["id"]]["speak_gt"] for r in vals], [r["speak"] for r in vals])[0]


def cost_sim(test_rate, baseline_trigger_rate, baseline_vlm_rate, neg_abstain_by_cat=None):
    obs = 21600  # 60h / 10s observe interval
    # DeepSeek flash peak list price from ApiUsage.java (2026-12-16): hit $0.006/M, miss $0.30/M, out $1.20/M
    def call_cost_yen(hit_frac):
        hit = 1500 * hit_frac; miss = 1500 - hit
        usd = (hit * 0.006 + miss * 0.30 + 120 * 1.20) / 1_000_000.0
        return usd * 165.0
    c0, c80 = call_cost_yen(0.0), call_cost_yen(0.8)
    calls = test_rate * obs; base_trig = baseline_trigger_rate * obs; base_vlm = baseline_vlm_rate * obs
    return {
        "assumptions": {"observe_interval_s": 10, "hours_per_month": 60, "observations_per_month": obs,
                        "input_tokens_per_vlm_call": 1500, "output_tokens_per_vlm_call": 120,
                        "jpy_per_usd": 165.0, "deepseek_flash_peak_price_per_M": {"cache_hit_usd": 0.006, "cache_miss_usd": 0.30, "output_usd": 1.20}},
        "cost_per_call_yen": {"no_cache": round(c0, 4), "cache_hit_80pct": round(c80, 4)},
        "test_trigger_rate": round(test_rate, 4),
        "baseline_total_trigger_rate": round(baseline_trigger_rate, 4),
        "baseline_vlm_filter_rate": round(baseline_vlm_rate, 4),
        "monthly_calls": {"candidate": round(calls, 1), "baseline_total_trigger": round(base_trig, 1), "baseline_vlm_filter": round(base_vlm, 1)},
        "call_reduction_vs_baseline_total_trigger": round(1 - test_rate / baseline_trigger_rate, 4) if baseline_trigger_rate else None,
        "call_reduction_vs_baseline_vlm_filter": round(1 - test_rate / baseline_vlm_rate, 4) if baseline_vlm_rate else None,
        "monthly_cost_yen": {
            "candidate_no_cache": round(calls * c0, 1), "candidate_cache80": round(calls * c80, 1),
            "baseline_total_trigger_no_cache": round(base_trig * c0, 1), "baseline_total_trigger_cache80": round(base_trig * c80, 1),
            "baseline_vlm_filter_no_cache": round(base_vlm * c0, 1), "baseline_vlm_filter_cache80": round(base_vlm * c80, 1),
        },
        "cost_delta_yen_no_cache": {"vs_baseline_total_trigger": round((calls - base_trig) * c0, 1),
                                    "vs_baseline_vlm_filter": round((calls - base_vlm) * c0, 1)},
        "cost_delta_yen_cache80": {"vs_baseline_total_trigger": round((calls - base_trig) * c80, 1),
                                   "vs_baseline_vlm_filter": round((calls - base_vlm) * c80, 1)},
    }


def main(raw_dir=None, out_dir=None):
    raw = Path(raw_dir) if raw_dir else ROOT / "results" / "raw"
    out = Path(out_dir) if out_dir else ROOT / "results"
    out.mkdir(parents=True, exist_ok=True)
    recs = load_jsonl(ROOT / "data" / "dataset_manifest.jsonl")
    rec_by = {r["id"]: r for r in recs}
    teacher_raw = load_jsonl(raw / "teacher_predictions.jsonl")
    teacher = parse_pred_rows(teacher_raw)
    q4_rows = parse_pred_rows(load_jsonl(raw / "q4_predictions.jsonl")) if (raw / "q4_predictions.jsonl").exists() else []
    t_thr = threshold_for(teacher_raw, recs) or 0.5
    q_thr = threshold_for(load_jsonl(raw / "q4_predictions.jsonl"), recs) if q4_rows else None
    if q_thr is None: q_thr = t_thr
    models = {}
    # Baseline rows for val/test; threshold fixed 0.5
    models["baseline_java"] = M.eval_predictions("baseline_java_main", baseline_rows(recs, "test"), recs, 0.5, teacher_rows=teacher, teacher_threshold=t_thr)
    models["baseline_java"]["threshold"] = 0.5
    models["teacher_bf16"] = M.eval_predictions("teacher_bf16", teacher, recs, t_thr, teacher_rows=teacher, teacher_threshold=t_thr)
    models["teacher_bf16"]["threshold"] = t_thr
    if q4_rows:
        models["q4_gguf"] = M.eval_predictions("q4_gguf", q4_rows, recs, q_thr, teacher_rows=teacher, teacher_threshold=t_thr)
        models["q4_gguf"]["threshold"] = q_thr
    for name in ["s_img", "s_hybrid", "m_1gb"]:
        rows = parse_pred_rows(load_jsonl(raw / "students" / f"{name}_test_predictions.jsonl"))
        if not rows: continue
        vrows = parse_pred_rows(load_jsonl(raw / "students" / f"{name}_val_predictions.jsonl"))
        v_by = {r["id"]: r for r in vrows}
        vals = [(rec_by[r["id"]]["speak_gt"], r["speak"]) for r in vrows if r["id"] in rec_by]
        thr = M.best_threshold([a for a, _ in vals], [b for _, b in vals])[0] if vals else 0.5
        models[name] = M.eval_predictions(name, rows, recs, thr, teacher_rows=teacher, teacher_threshold=t_thr)
        models[name]["threshold"] = thr
    # cost / call rates
    test_recs = [r for r in recs if r["split"] == "test"]
    base_trigger = sum(r["baseline"]["allowed"] for r in test_recs) / len(test_recs)
    base_vlm = sum(r["baseline"]["filter_allowed"] for r in test_recs) / len(test_recs)
    for k, m in models.items():
        m["test_trigger_rate"] = (m["binary"]["tp"] + m["binary"]["fp"]) / max(1, m["n_eval"])
        m["cost_sim"] = cost_sim(m["test_trigger_rate"], base_trigger, base_vlm)
    result = {"thresholds": {"teacher": t_thr, "q4": q_thr}, "baseline_rates": {"total_trigger": base_trigger, "vlm_filter": base_vlm},
              "models": models}
    (out / "comparison_metrics.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # CSV rows
    fields = ["model", "threshold", "auroc", "f1", "precision", "recall", "false_positive_rate", "scene_accuracy", "scene_macro_f1",
              "bbox_iou", "bbox_iou_at_0_5", "bbox_containment_hit_0_8", "priority_containment_hit_0_8", "teacher_speak_agreement", "teacher_scene_agreement",
              "trigger_rate", "neg_abstain_static", "neg_abstain_pan", "neg_abstain_flashing", "neg_abstain_blackout", "neg_abstain_blurry"]
    with (out / "comparison_metrics.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader()
        for k, m in models.items():
            pc = m["per_category"]
            w.writerow({"model": k, "threshold": round(m.get("threshold", 0.5), 4), "auroc": m["auroc"], "f1": m["binary"]["f1"],
                        "precision": m["binary"]["precision"], "recall": m["binary"]["recall"], "false_positive_rate": m["binary"]["false_positive_rate"],
                        "scene_accuracy": m["scene"]["accuracy"], "scene_macro_f1": m["scene"]["macro_f1"],
                        "bbox_iou": m["bbox"]["iou_mean"], "bbox_iou_at_0_5": m["bbox"]["iou_at_0_5"],
                        "bbox_containment_hit_0_8": m["bbox"]["containment_hit_0_8"],
                        "priority_containment_hit_0_8": m["bbox"]["priority_containment_hit_0_8"],
                        "teacher_speak_agreement": m.get("teacher_binary_speak_agreement"), "teacher_scene_agreement": m.get("teacher_scene_agreement"),
                        "trigger_rate": round(m["test_trigger_rate"], 4),
                        "neg_abstain_static": pc.get("static_idle", {}).get("abstain_rate"),
                        "neg_abstain_pan": pc.get("pan_scroll", {}).get("abstain_rate"),
                        "neg_abstain_flashing": pc.get("flashing_ui_loop", {}).get("abstain_rate"),
                        "neg_abstain_blackout": pc.get("blackout_drm", {}).get("abstain_rate"),
                        "neg_abstain_blurry": pc.get("blurry_unreadable", {}).get("abstain_rate")})
    # Failure cases (up to 40) from teacher + q4 + students
    fails = []
    def add_fails(name, rows, thr):
        pm = {r["id"]: r for r in rows}
        for r in test_recs:
            p = pm.get(r["id"])
            if not p: continue
            pred_pos = 1 if p["speak"] >= thr else 0
            reasons = []
            if pred_pos != r["speak_gt"]:
                reasons.append("speak_FP" if pred_pos else "speak_FN")
            if p.get("scene") != r["scene_gt"]:
                reasons.append("scene_error")
            if r.get("bbox_valid", False):
                pr = M.safe_box(p.get("bbox")); inter = M.box_inter(pr, r["bbox_gt"]); ag = M.box_area(r["bbox_gt"]); ap = M.box_area(pr)
                iou = inter / (ag + ap - inter) if (ag + ap - inter) > 0 else 0.0
                if iou < 0.5: reasons.append(f"bbox_low_iou({iou:.2f})")
            if reasons:
                fails.append({"model": name, "id": r["id"], "category": r["category"], "split": r["split"],
                              "speak_gt": r["speak_gt"], "speak_pred": round(p["speak"], 4), "threshold": thr,
                              "scene_gt": r["scene_gt"], "scene_pred": p.get("scene"), "bbox_gt": r["bbox_gt"],
                              "bbox_pred": [round(float(x), 4) for x in M.safe_box(p.get("bbox"))], "reasons": reasons})
    add_fails("teacher_bf16", teacher, t_thr)
    if q4_rows: add_fails("q4_gguf", q4_rows, q_thr)
    for name in ["s_img", "s_hybrid", "m_1gb"]:
        if name in models:
            rows = parse_pred_rows(load_jsonl(raw / "students" / f"{name}_test_predictions.jsonl"))
            add_fails(name, rows, models[name]["threshold"])
    # Keep representative per model/category and priority
    selected = []
    seen = set()
    for f in fails:
        key = (f["model"], f["category"], f["reasons"][0].split("(")[0])
        if key in seen: continue
        seen.add(key); selected.append(f)
        if len(selected) >= 60: break
    (ROOT / "FAILURE_CASES.json").write_text(json.dumps({"schema": "engawa-sensenova-failure-cases-v1", "n_total_flagged": len(fails), "cases": selected}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"models": list(models.keys()), "thresholds": result["thresholds"], "failure_cases": len(selected)}, ensure_ascii=False))


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument("--raw", default=None); ap.add_argument("--out", default=None)
    args = ap.parse_args()
    main(args.raw, args.out)

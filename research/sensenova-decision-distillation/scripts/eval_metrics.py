#!/usr/bin/env python3
"""Pure-Python evaluation utilities for SenseNova-Decision distillation benchmark."""
from __future__ import annotations
import json, math
from pathlib import Path
from typing import Any

SCENES = ["gameplay_combat", "gameplay_menu", "video_dialogue", "sns_feed", "web_article", "blackout_drm", "unknown"]
NEG_CATS = ["static_idle", "pan_scroll", "flashing_ui_loop", "blackout_drm", "blurry_unreadable"]
POS_CATS = ["gameplay_combat", "gameplay_menu", "video_dialogue", "sns_feed", "web_article"]


def auroc(y_true, scores):
    pairs = [(float(s), int(y)) for y, s in zip(y_true, scores) if s is not None and not (isinstance(s, float) and math.isnan(s))]
    pos = sum(y for _, y in pairs); neg = len(pairs) - pos
    if pos == 0 or neg == 0:
        return None
    # average rank with ties
    order = sorted(range(len(pairs)), key=lambda i: pairs[i][0])
    ranks = [0.0] * len(pairs); i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and pairs[order[j + 1]][0] == pairs[order[i]][0]:
            j += 1
        avg_rank = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            ranks[order[k]] = avg_rank
        i = j + 1
    rank_pos = sum(r for r, (_, y) in zip(ranks, pairs) if y == 1)
    return (rank_pos - pos * (pos + 1) / 2.0) / (pos * neg)


def binary_metrics(y_true, scores, threshold):
    tp = fp = tn = fn = 0
    for y, s in zip(y_true, scores):
        pred = 1 if (s is not None and s >= threshold) else 0
        if y == 1 and pred == 1: tp += 1
        elif y == 1 and pred == 0: fn += 1
        elif y == 0 and pred == 1: fp += 1
        else: tn += 1
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    acc = (tp + tn) / max(1, tp + tn + fp + fn)
    fpr = fp / (fp + tn) if fp + tn else 0.0
    fnr = fn / (fn + tp) if fn + tp else 0.0
    return {"threshold": threshold, "tp": tp, "fp": fp, "tn": tn, "fn": fn,
            "accuracy": acc, "precision": prec, "recall": rec, "f1": f1,
            "false_positive_rate": fpr, "false_negative_rate": fnr}


def best_threshold(y_true, scores):
    vals = sorted(set(float(s) for s in scores if s is not None))
    if not vals:
        return 0.5, 0.0
    cand = [vals[0] - 1e-6] + [(a + b) / 2 for a, b in zip(vals, vals[1:])] + [vals[-1] + 1e-6]
    best_t, best_f1 = 0.5, -1.0
    for t in cand:
        m = binary_metrics(y_true, scores, t)
        if m["f1"] > best_f1 + 1e-12:
            best_f1, best_t = m["f1"], t
    return best_t, best_f1


def scene_metrics(y_true, y_pred, classes=SCENES):
    n = len(y_true)
    acc = sum(1 for a, b in zip(y_true, y_pred) if a == b) / max(1, n)
    per = {}
    f1s = []
    for c in classes:
        tp = sum(1 for a, b in zip(y_true, y_pred) if a == c and b == c)
        fp = sum(1 for a, b in zip(y_true, y_pred) if a != c and b == c)
        fn = sum(1 for a, b in zip(y_true, y_pred) if a == c and b != c)
        prec = tp / (tp + fp) if tp + fp else 0.0
        rec = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
        per[c] = {"support": sum(1 for a in y_true if a == c), "precision": prec, "recall": rec, "f1": f1}
        f1s.append(f1)
    return {"n": n, "accuracy": acc, "macro_f1": sum(f1s) / len(classes), "per_class": per}


def box_area(b):
    return max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])


def box_inter(a, b):
    x1 = max(a[0], b[0]); y1 = max(a[1], b[1]); x2 = min(a[2], b[2]); y2 = min(a[3], b[3])
    return max(0.0, x2 - x1) * max(0.0, y2 - y1)


def safe_box(b):
    if b is None or len(b) != 4 or any(x is None or not math.isfinite(float(x)) for x in b):
        return [0.0, 0.0, 1.0, 1.0]
    x1, y1, x2, y2 = [min(1.0, max(0.0, float(x))) for x in b]
    if x2 < x1: x1, x2 = x2, x1
    if y2 < y1: y1, y2 = y2, y1
    if x2 - x1 < 0.01 or y2 - y1 < 0.01:
        return [0.0, 0.0, 1.0, 1.0]
    return [x1, y1, x2, y2]


def bbox_metrics(records, pred_boxes, pred_scores=None, threshold=None):
    """Evaluate focus bbox on positive GT frames (bbox_valid)."""
    ious, contain, hits08, hits05 = [], [], [], []
    per_cat = {}
    priority = []
    for r in records:
        if not r.get("bbox_valid", False):
            continue
        gt = r["bbox_gt"]; pr = safe_box(pred_boxes.get(r["id"]))
        inter = box_inter(gt, pr); ag = box_area(gt); ap = box_area(pr)
        iou = inter / (ag + ap - inter) if (ag + ap - inter) > 0 else 0.0
        ct = inter / ag if ag > 0 else 0.0
        # full-frame predictions get containment 1 but low IoU
        ious.append(iou); contain.append(ct)
        hits08.append(1.0 if ct >= 0.8 else 0.0); hits05.append(1.0 if iou >= 0.5 else 0.0)
        per_cat.setdefault(r["category"], []).append((iou, ct))
        if r.get("bbox_priority") in ("hud", "dialogue", "subtitle"):
            priority.append((iou, ct))
    def avg(xs): return sum(xs) / len(xs) if xs else None
    return {
        "n": len(ious), "iou_mean": avg(ious), "iou_median": sorted(ious)[len(ious)//2] if ious else None,
        "iou_at_0_5": avg(hits05), "containment_mean": avg(contain), "containment_hit_0_8": avg(hits08),
        "priority_n": len(priority), "priority_iou_mean": avg([x[0] for x in priority]),
        "priority_containment_hit_0_8": avg([1.0 if x[1] >= 0.8 else 0.0 for x in priority]),
        "per_category": {c: {"n": len(v), "iou_mean": avg([x[0] for x in v]), "containment_mean": avg([x[1] for x in v])} for c, v in per_cat.items()},
    }


def load_jsonl(path):
    p = Path(path)
    rows = []
    for l in p.read_text(encoding="utf-8").splitlines():
        if l.strip():
            rows.append(json.loads(l))
    return rows


def eval_predictions(name, pred_rows, records, threshold, teacher_rows=None, teacher_threshold=None):
    rec_by_id = {r["id"]: r for r in records}
    rows = [r for r in pred_rows if r["id"] in rec_by_id and rec_by_id[r["id"]]["split"] == "test"]
    # ensure complete
    ids = [r["id"] for r in rows]
    tests = [r for r in records if r["split"] == "test"]
    missing = [r["id"] for r in tests if r["id"] not in set(ids)]
    rows = sorted(rows, key=lambda r: r["id"])
    y = [rec_by_id[r["id"]]["speak_gt"] for r in rows]
    scores = [r.get("speak", 0.0) for r in rows]
    scenes_gt = [rec_by_id[r["id"]]["scene_gt"] for r in rows]
    scenes_pred = [r.get("scene", "unknown") for r in rows]
    bm = binary_metrics(y, scores, threshold)
    sm = scene_metrics(scenes_gt, scenes_pred)
    boxes = {r["id"]: r.get("bbox") for r in rows}
    bb = bbox_metrics(rows and [rec_by_id[i] for i in ids], boxes)
    # per-category speak rate / abstention
    by_cat = {}
    for r in rows:
        rec = rec_by_id[r["id"]]
        by_cat.setdefault(rec["category"], []).append(r)
    per_cat = {}
    for c, rs in by_cat.items():
        yy = [rec_by_id[r["id"]]["speak_gt"] for r in rs]
        ss = [r.get("speak", 0.0) for r in rs]
        m = binary_metrics(yy, ss, threshold)
        per_cat[c] = {"n": len(rs), "pred_positive_rate": (m["tp"] + m["fp"]) / max(1, len(rs)),
                      "abstain_rate": (m["tn"] + m["fn"]) / max(1, len(rs)),
                      "f1": m["f1"], "accuracy": m["accuracy"]}
    out = {"name": name, "n_eval": len(rows), "missing": len(missing),
           "auroc": auroc(y, scores), "binary": bm, "scene": sm, "bbox": bb, "per_category": per_cat}
    if teacher_rows:
        tmap = {r["id"]: r for r in teacher_rows if r["id"] in rec_by_id and rec_by_id[r["id"]]["split"] == "test"}
        t_thr = teacher_threshold if teacher_threshold is not None else threshold
        ag_s = []; ag_sc = []
        for r in rows:
            tr = tmap.get(r["id"])
            if not tr: continue
            sp = 1 if r.get("speak", 0.0) >= threshold else 0
            tp = 1 if tr.get("speak", 0.0) >= t_thr else 0
            ag_s.append(1.0 if sp == tp else 0.0)
            ag_sc.append(1.0 if r.get("scene") == tr.get("scene") else 0.0)
        out["teacher_binary_speak_agreement"] = sum(ag_s) / len(ag_s) if ag_s else None
        out["teacher_scene_agreement"] = sum(ag_sc) / len(ag_sc) if ag_sc else None
        out["teacher_n"] = len(ag_s)
    return out


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--teacher", required=True)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    recs = load_jsonl(args.manifest)
    trows = load_jsonl(args.teacher)
    val = [r for r in trows if r["split"] == "val" and r.get("error") is None]
    rec_by = {r["id"]: r for r in recs}
    tval_y = [rec_by[r["id"]]["speak_gt"] for r in val]; tval_s = [r["speak"] for r in val]
    thr, _ = best_threshold(tval_y, tval_s)
    res = eval_predictions("Teacher_BF16", trows, recs, thr, teacher_rows=trows, teacher_threshold=thr)
    print(json.dumps({"teacher_threshold_from_val": thr, "teacher": res}, ensure_ascii=False, indent=2))

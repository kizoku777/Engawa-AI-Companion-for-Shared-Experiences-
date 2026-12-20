#!/usr/bin/env python3
"""Stage 13 Phase 1/2: score game-understanding teacher predictions against fixture labels.

Labels are analyst/OCR-assisted annotations from Stage 10.5 (NOT human GT); candidate windows are unlabeled and
teacher proposals on them are saved separately as pseudo-labels (never treated as ground truth).

Outputs:
  results/game_teacher_scored.json
  results/teacher_game_comparison.csv
  results/game_teacher_candidate_proposals.json
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "inputs" / "prior" / "stage10" / "scripts"))
import s10_common as C  # noqa: E402

EVENTS = ["victory", "defeat", "damage", "heal", "death", "revive", "warning", "reward", "comeback", "retry"]


def eq_type(pred, truth):
    pred = (pred or "").lower()
    truth = (truth or "").lower()
    if truth == "damage":
        return pred in ("damage", "attack", "hp_low")
    if truth == "retry":
        return pred in ("retry", "repeated_failure")
    return pred == truth


def importance_score(r):
    norm = r.get("norm") or {}
    if not norm.get("valid"):
        return 0.0
    if norm.get("unknown") or norm.get("abstain"):
        # uncertain outputs still may carry importance; discount conservative signal slightly
        base = float(norm.get("importance", 0.0) or 0.0)
        return float(base) * 0.5
    return float(norm.get("importance", 0.0) or 0.0)


def score_subset(records, metas_by_id, ids):
    recs = [r for r in records if r.get("window_id") in ids]
    if not recs:
        return None
    n = len(recs)
    valid = 0
    tp = fp = fn = tn = 0
    type_ok = type_n = 0
    abst_pos = abst_neg = unknown_pos = unknown_neg = 0
    wl_total = wl_unfounded = wl_correct = wl_target = 0
    ys, ss = [], []
    for r in recs:
        m = metas_by_id[r["window_id"]]
        norm = r.get("norm") or {}
        ok = bool(norm.get("valid"))
        if ok:
            valid += 1
        truth_imp = bool(m.get("label_important"))
        truth_ev = str(m.get("label_event", "none")).lower()
        pred_imp = bool(norm.get("is_important")) and not bool(norm.get("unknown")) and not bool(norm.get("abstain")) if ok else False
        if truth_imp:
            if pred_imp:
                tp += 1
            else:
                fn += 1
        else:
            if pred_imp:
                fp += 1
            else:
                tn += 1
        ys.append(1 if truth_imp else 0)
        ss.append(importance_score(r))
        if ok and norm.get("unknown"):
            unknown_pos += int(truth_imp)
            unknown_neg += int(not truth_imp)
        if ok and norm.get("abstain"):
            abst_pos += int(truth_imp)
            abst_neg += int(not truth_imp)
        if truth_imp:
            type_n += 1
            if eq_type(norm.get("primary_event_type"), truth_ev):
                type_ok += 1
        wl = str(norm.get("win_loss", "none")).lower() if ok else "none"
        if truth_ev in ("victory", "defeat"):
            wl_target += 1
            if (truth_ev == "victory" and wl == "win") or (truth_ev == "defeat" and wl == "loss"):
                wl_correct += 1
        else:
            wl_total += 1
            if wl in ("win", "loss"):
                wl_unfounded += 1
    prec = tp / max(1, tp + fp)
    rec = tp / max(1, tp + fn)
    spec = tn / max(1, tn + fp)
    f1 = 2 * prec * rec / max(1e-9, prec + rec)
    auroc = None
    ci = None
    if len(set(ys)) == 2:
        a = C.auroc(ys, ss)
        auroc = None if a is None else round(float(a), 4)
        try:
            ci = C.bootstrap_ci(np.array(ys), np.array(ss), lambda a_, b_: C.auroc(a_, b_), n_boot=300)
        except Exception:
            ci = None
    return {
        "n": n, "n_pos": tp + fn, "n_neg": tn + fp, "json_valid_rate": round(valid / max(1, n), 4),
        "detection_accuracy": round((tp + tn) / max(1, n), 4),
        "important_precision": round(prec, 4), "important_recall": round(rec, 4), "important_f1": round(f1, 4),
        "non_important_specificity": round(spec, 4), "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "importance_auroc": auroc, "importance_auroc_ci95": ci,
        "event_type_accuracy_on_important": round(type_ok / max(1, type_n), 4), "n_important": type_n,
        "abstain_rate_important": round(abst_pos / max(1, type_n), 4),
        "abstain_rate_negative": round(abst_neg / max(1, n - type_n), 4),
        "unknown_rate_important": round(unknown_pos / max(1, type_n), 4),
        "unknown_rate_negative": round(unknown_neg / max(1, n - type_n), 4),
        "unfounded_win_loss_claim_rate_on_non_terminal": round(wl_unfounded / max(1, wl_total), 4),
        "unfounded_win_loss_claims": wl_unfounded, "non_terminal_n": wl_total,
        "terminal_win_loss_accuracy": round(wl_correct / max(1, wl_target), 4), "terminal_n": wl_target,
    }


def auroc_binary(pred, truth):
    """AUROC from binary predictions (for baselines that only emit 0/1) = balanced accuracy."""
    pred = np.asarray(pred, float)
    truth = np.asarray(truth, int)
    if len(set(truth.tolist())) < 2:
        return None
    pos = pred[truth == 1].mean()
    neg = pred[truth == 0].mean()
    return round(float((pos - neg + 1) / 2), 4)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="", help="dir containing pred_*.jsonl or teacher_predictions_*.json; default out/game_teacher")
    ap.add_argument("--out-csv", default="results/teacher_game_comparison.csv")
    a = ap.parse_args()
    root = ROOT
    out_dir = Path(a.dir) if a.dir else (root / "out" / "game_teacher")
    z = np.load(root / "fixtures" / "game_windows_v13.npz", allow_pickle=True)
    metas = json.loads(str(z["meta_json"]))
    by_id = {m["window_id"]: m for m in metas}

    def ids_where(fn):
        return {m["window_id"] for m in metas if fn(m)}

    subsets = {
        "semantic_all": ids_where(lambda m: m["source"] in ("semantic_event", "semantic_negative")),
        "semantic_train_title": ids_where(lambda m: m["source"] in ("semantic_event", "semantic_negative") and m["split"] == "train_title"),
        "semantic_test_title": ids_where(lambda m: m["source"] in ("semantic_event", "semantic_negative") and m["split"] == "test_title"),
        "semantic_unseen_extra": ids_where(lambda m: m["source"] in ("semantic_event", "semantic_negative") and m["split"] == "unseen_extra_title"),
        "semantic_heldout": ids_where(lambda m: m["source"] in ("semantic_event", "semantic_negative") and m["split"] != "train_title"),
        "events_heldout_only": ids_where(lambda m: m["source"] == "semantic_event" and m["split"] != "train_title"),
        "synthetic_unknown_template": ids_where(lambda m: m["source"] == "synthetic_onset"),
        "natural_proxy": ids_where(lambda m: m["source"] == "natural_proxy"),
        "candidate_unlabeled": ids_where(lambda m: m["source"] == "candidate_unlabeled"),
    }
    subset_notes = {
        "semantic_heldout": "test_title + unseen_extra_title (events + negatives)",
        "events_heldout_only": "positives only (recall/type metrics; AUROC undefined)",
    }

    # load predictions: JSONL (stage13 runner) or JSON (stage10.5 format)
    pred_sets = {}
    for jl in sorted(out_dir.glob("pred_*.jsonl")):
        tag = jl.stem.replace("pred_", "")
        recs = []
        for line in jl.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    recs.append(json.loads(line))
                except Exception:
                    pass
        # dedupe by window_id (last write wins)
        d = {r["window_id"]: r for r in recs}
        if d:
            pred_sets[tag] = {"records": list(d.values()), "source": str(jl),
                              "model": next(iter(d.values())).get("model", tag)}
    for js in sorted(out_dir.glob("teacher_predictions_*.json")):
        d = json.loads(js.read_text(encoding="utf-8"))
        tag = (d.get("summary", {}) or {}).get("tag") or js.stem.replace("teacher_predictions_", "")
        pred_sets[tag] = {"records": d.get("records", []), "source": str(js), "model": (d.get("summary") or {}).get("model", tag),
                          "summary": d.get("summary", {})}
    scored = {"schema": "engawa-stage13-game-teacher-scored-v1",
              "window_counts": {k: len(v) for k, v in subsets.items()},
              "subset_notes": subset_notes, "models": {}, "candidate_proposals": {}}
    rows = []
    for tag, ps in sorted(pred_sets.items()):
        recs = ps["records"]
        model = ps["model"]
        meta_sum = ps.get("summary", {})
        per = {}
        for sname, ids in subsets.items():
            if sname == "candidate_unlabeled":
                continue
            sc = score_subset(recs, by_id, ids)
            if sc:
                per[sname] = sc
                rows.append({"domain": "game", "model": model, "tag": tag, "kind": "vlm_teacher", "subset": sname, **sc,
                             "latency_mean_s": meta_sum.get("latency_mean_s"), "vram_peak_gb": meta_sum.get("vram_peak_gb"),
                             "gpu": meta_sum.get("gpu"), "source": ps["source"], "status": "measured_stage13",
                             "notes": "teacher pseudo-labels; labels are analyst/OCR-assisted, NOT human GT"})
        lats = [r.get("latency_s") for r in recs if r.get("latency_s") is not None]
        scored["models"][tag] = {"model": model, "n_records": len(recs), "subsets": per,
                                 "latency_mean_s": round(float(np.mean(lats)), 3) if lats else None,
                                 "json_valid_rate": round(float(np.mean([1 if (r.get("norm") or {}).get("valid") else 0 for r in recs])), 4) if recs else None}
        # candidate proposals (pseudo-labels)
        cand_ids = subsets["candidate_unlabeled"]
        props = []
        for r in recs:
            if r["window_id"] in cand_ids:
                m = by_id[r["window_id"]]
                nm = r.get("norm") or {}
                props.append({"window_id": r["window_id"], "video_key": m.get("video_key"), "game": m.get("game"),
                              "split": m.get("split"), "t_s": m.get("t_s"), "keyword_hit": m.get("keyword_hit"),
                              "teacher_valid": bool(nm.get("valid")), "is_important": bool(nm.get("is_important")),
                              "primary_event_type": nm.get("primary_event_type") if nm.get("valid") else None,
                              "importance": nm.get("importance") if nm.get("valid") else None,
                              "event_types": nm.get("event_types") if nm.get("valid") else None,
                              "unknown": nm.get("unknown"), "abstain": nm.get("abstain"),
                              "current_state": nm.get("current_state"), "change_since_previous": nm.get("change_since_previous"),
                              "confirmable_by_existing_baseline": m.get("keyword_hit") == "visual_peak"})
        cnt_type = collections.Counter(p["primary_event_type"] for p in props if p["teacher_valid"] and p["is_important"])
        scored["candidate_proposals"][tag] = {
            "n_candidates": len(cand_ids), "n_returned": len(props),
            "n_proposed_important": sum(1 for p in props if p["teacher_valid"] and p["is_important"]),
            "proposed_primary_event_type_counts": dict(cnt_type),
            "n_unknown": sum(1 for p in props if p["unknown"]), "n_abstain": sum(1 for p in props if p["abstain"]),
            "n_invalid": sum(1 for p in props if not p["teacher_valid"]),
            "proposals": props,
        }
        print(tag, json.dumps({k: {kk: vv for kk, vv in v.items() if kk in ("n", "important_precision", "important_recall", "detection_accuracy", "importance_auroc", "event_type_accuracy_on_important")}
                               for k, v in per.items() if k in ("semantic_heldout", "semantic_test_title", "synthetic_unknown_template")}, ensure_ascii=False), flush=True)
    fields = ["domain", "model", "tag", "kind", "subset", "n", "n_pos", "n_neg", "json_valid_rate", "detection_accuracy",
              "important_precision", "important_recall", "important_f1", "non_important_specificity", "tp", "fp", "fn", "tn",
              "importance_auroc", "importance_auroc_ci95", "event_type_accuracy_on_important", "n_important",
              "abstain_rate_important", "abstain_rate_negative", "unknown_rate_important", "unknown_rate_negative",
              "unfounded_win_loss_claim_rate_on_non_terminal", "terminal_win_loss_accuracy", "latency_mean_s",
              "vram_peak_gb", "gpu", "source", "status", "notes"]
    csv_path = root / a.out_csv
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore", lineterminator="\n")
        wr.writeheader()
        for r in rows:
            wr.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in fields})
    (root / "results" / "game_teacher_scored.json").write_text(json.dumps(scored, ensure_ascii=False, indent=2), encoding="utf-8")
    (root / "results" / "game_teacher_candidate_proposals.json").write_text(
        json.dumps({"schema": "engawa-stage13-game-teacher-candidate-proposals-v1",
                    "note": "Teacher proposals on unlabeled candidate windows; pseudo-labels, not human GT",
                    "models": scored["candidate_proposals"]}, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote", csv_path, "rows", len(rows), "models", len(pred_sets))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

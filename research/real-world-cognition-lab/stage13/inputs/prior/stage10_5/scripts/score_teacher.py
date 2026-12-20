"""Score Stage 10.5 teacher predictions (if any) against the saved teacher windows and write TEACHER_COMPARISON.csv.

Teacher outputs are pseudo-labels, never human GT. If no teacher prediction files exist, writes explicit NOT_EXECUTED rows.
"""
from __future__ import annotations
import csv, glob, json, re, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import s10_5_common as S
import s10_common as C

EVENTS = S.SEMANTIC_EVENTS


def eq_type(pred, truth):
    pred = (pred or "").lower(); truth = (truth or "").lower()
    if truth == "damage": return pred in ("damage", "attack", "hp_low")
    if truth == "retry": return pred in ("retry", "repeated_failure")
    return pred == truth


def score_subset(records, metas_by_id, ids):
    recs = [r for r in records if r.get("window_id") in ids]
    if not recs: return None
    n = len(recs); valid = 0; tp = fp = fn = tn = 0; type_ok = 0; type_n = 0; abst_pos = abst_neg = 0
    wl_total = 0; wl_unfounded = 0; wl_correct = 0; wl_target = 0; unknown_pos = unknown_neg = 0
    for r in recs:
        m = metas_by_id[r["window_id"]]; norm = r.get("norm") or {}; ok = bool(norm.get("valid"))
        if ok: valid += 1
        truth_imp = bool(m.get("label_important")); truth_ev = str(m.get("label_event", "none")).lower()
        pred_imp = bool(norm.get("is_important")) and not bool(norm.get("unknown")) and not bool(norm.get("abstain")) if ok else False
        if truth_imp:
            if pred_imp: tp += 1
            else: fn += 1
        else:
            if pred_imp: fp += 1
            else: tn += 1
        if ok and norm.get("unknown"): unknown_pos += int(truth_imp); unknown_neg += int(not truth_imp)
        if ok and norm.get("abstain"): abst_pos += int(truth_imp); abst_neg += int(not truth_imp)
        if truth_imp:
            type_n += 1
            if eq_type(norm.get("primary_event_type"), truth_ev): type_ok += 1
        wl = str(norm.get("win_loss", "none")).lower() if ok else "none"
        if truth_ev in ("victory", "defeat"):
            wl_target += 1
            if (truth_ev == "victory" and wl == "win") or (truth_ev == "defeat" and wl == "loss"): wl_correct += 1
        else:
            wl_total += 1
            if wl in ("win", "loss"): wl_unfounded += 1
    prec = tp / max(1, tp + fp); rec = tp / max(1, tp + fn); spec = tn / max(1, tn + fp)
    return {"n": n, "json_valid_rate": round(valid / max(1, n), 4), "detection_accuracy": round((tp + tn) / max(1, n), 4),
            "important_precision": round(prec, 4), "important_recall": round(rec, 4), "non_important_specificity": round(spec, 4),
            "tp": tp, "fp": fp, "fn": fn, "tn": tn, "event_type_accuracy_on_important": round(type_ok / max(1, type_n), 4), "n_important": type_n,
            "abstain_rate_important": round(abst_pos / max(1, type_n), 4), "abstain_rate_negative": round(abst_neg / max(1, n - type_n), 4),
            "unknown_rate_important": round(unknown_pos / max(1, type_n), 4), "unknown_rate_negative": round(unknown_neg / max(1, n - type_n), 4),
            "unfounded_win_loss_claim_rate_on_non_terminal": round(wl_unfounded / max(1, wl_total), 4), "unfounded_win_loss_claims": wl_unfounded, "non_terminal_n": wl_total,
            "terminal_win_loss_accuracy": round(wl_correct / max(1, wl_target), 4), "terminal_n": wl_target}


def main():
    z = np.load(S.FIX / "teacher_windows.npz", allow_pickle=True)
    metas = json.loads(str(z["meta_json"])); by_id = {m["window_id"]: m for m in metas}
    ids_by = {}
    for m in metas:
        src = m["source"]
        if src == "synthetic_onset": ids_by.setdefault("synthetic", set()).add(m["window_id"])
        elif src == "natural_proxy": ids_by.setdefault("natural_proxy", set()).add(m["window_id"])
        elif src == "semantic_event":
            key = "semantic_test_title" if m["split"] == "test_title" else ("semantic_unseen_extra" if m["split"] == "unseen_extra_title" else "semantic_train_title")
            ids_by.setdefault(key, set()).add(m["window_id"])
        elif src == "semantic_negative": ids_by.setdefault("semantic_negative", set()).add(m["window_id"])
        elif src == "semantic_negative_heldout": ids_by.setdefault("semantic_negative_heldout", set()).add(m["window_id"])
    # semantic negatives by split
    for m in metas:
        if m["source"] == "semantic_negative":
            ids_by.setdefault("semantic_negative_" + m["split"], set()).add(m["window_id"])
    rows = []
    pred_files = sorted(glob.glob(str(S.RES / "teacher_predictions_*.json")))
    measured = {}
    for pf in pred_files:
        d = json.loads(Path(pf).read_text(encoding="utf-8")); summary = d.get("summary", {}); recs = d.get("records", [])
        tag = summary.get("tag") or Path(pf).stem
        sub = {"summary": summary, "subsets": {}}
        for name, ids in ids_by.items():
            sc = score_subset(recs, by_id, ids)
            if sc: sub["subsets"][name] = sc
        measured[tag] = sub
        print("scored", tag, {k: {kk: vv for kk, vv in v.items() if kk in ("n", "important_precision", "important_recall", "detection_accuracy")} for k, v in sub["subsets"].items()}, flush=True)
        # CSV rows per subset
        for sname, sc in sub["subsets"].items():
            rows.append({"model": summary.get("model", tag), "kind": "vlm_teacher", "stage10_5_status": "measured_stage10_5", "subset": sname, **sc,
                         "latency_mean_s": summary.get("latency_mean_s"), "vram_peak_alloc_gb": summary.get("vram_peak_alloc_gb"), "gpu": summary.get("gpu"), "source": pf, "notes": "teacher output is pseudo-label, NOT human GT"})
    # if no prediction files: explicit not-executed rows
    if not pred_files:
        reason = "NOT_EXECUTED: no GPU session could be created (concurrent engawa-s11-lead session active for the whole Stage 10.5 window; see CU_USAGE.md); local CPU env lacks transformers/VRAM for Qwen3-VL-2B/4B/8B. Teacher window fixture built (fixtures/teacher_windows.npz) for rerun."
        for mid in ["Qwen/Qwen3-VL-2B-Instruct", "Qwen/Qwen3-VL-4B-Instruct", "Qwen/Qwen3-VL-8B-Instruct", "facebook/dinov2-small"]:
            rows.append({"model": mid, "kind": "vlm_teacher" if "Qwen" in mid else "embedding_change_teacher", "stage10_5_status": "NOT_EXECUTED_GPU_BLOCKED", "source": "none", "notes": reason})
    # Stage 10 reference rows clearly separated
    rows.append({"model": "Qwen3-VL-4B-Instruct (Stage 9 reference)", "kind": "vlm_teacher", "stage10_5_status": "REFERENCE_ONLY_stage9", "source": "research/stage9-integrated-perception@5f157e6",
                 "detection_accuracy": 0.902, "important_recall": 0.792, "event_type_accuracy_on_important": 0.375, "latency_mean_s": 2.744, "vram_peak_alloc_gb": 9.01,
                 "notes": "Stage 9 subset/protocol; NOT a Stage 10.5 measurement"})
    rows.append({"model": "Qwen3-VL-2B-Instruct (Stage 9 reference)", "kind": "vlm_teacher", "stage10_5_status": "REFERENCE_ONLY_stage9", "source": "research/stage9-integrated-perception@5f157e6",
                 "non_important_specificity": 0.0, "notes": "Stage 9 reported specificity 0; NOT a Stage 10.5 measurement"})
    fields = ["model", "kind", "stage10_5_status", "subset", "n", "json_valid_rate", "detection_accuracy", "important_precision", "important_recall", "non_important_specificity",
              "event_type_accuracy_on_important", "abstain_rate_important", "abstain_rate_negative", "unknown_rate_important", "unknown_rate_negative",
              "unfounded_win_loss_claim_rate_on_non_terminal", "terminal_win_loss_accuracy", "latency_mean_s", "vram_peak_alloc_gb", "gpu", "source", "notes"]
    with (ROOT / "TEACHER_COMPARISON.csv").open("w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore"); wr.writeheader()
        for r in rows: wr.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in fields})
    (S.RES / "teacher_scored.json").write_text(json.dumps({"measured": measured, "window_counts": {k: len(v) for k, v in ids_by.items()}}, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote TEACHER_COMPARISON.csv", len(rows), "rows; measured models:", len(measured))


if __name__ == "__main__":
    main()

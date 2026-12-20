"""Score Stage 10.6 VLM teacher v2 predictions (results/teacher_v2_<tag>_<mode>.json) against teacher_windows_v2 labels.
Teacher outputs are pseudo-labels, never human GT. If no prediction files exist yet (GPU pending), records pending status.
Output: results/teacher_v2_scored.json
"""
from __future__ import annotations
import glob, json, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import s10_6_common as S
import s10_common as C


def eq_type(pred, truth):
    pred = (pred or "").lower(); truth = (truth or "").lower()
    if truth == "damage": return pred in ("damage", "attack", "hp_low")
    if truth == "retry": return pred in ("retry", "repeated_failure")
    if truth in ("hud_change", "hud_number_change_proxy"): return pred in ("hud_number_change_proxy", "hud_change")
    return pred == truth


NON_EVENT_TYPES = {"normal_play", "none", "benign_change", "menu", "loading", ""}


def score_records(recs, by_id, ids):
    sel = [r for r in recs if r.get("window_id") in ids]
    if not sel: return None
    n = len(sel); valid = tp = fp = fn = tn = type_ok = type_n = 0; abst_pos = abst_neg = unk_pos = unk_neg = 0; wl_n = wl_unf = wl_ok = wl_term = 0; causal_n = 0; ev_nonempty = 0
    tp_s = fp_s = fn_s = tn_s = 0; per_type = {}
    confs = []
    for r in sel:
        m = by_id[r["window_id"]]; norm = r.get("norm") or {}; ok = bool(norm.get("valid"))
        if ok: valid += 1
        truth_imp = bool(m.get("label_important")); truth_ev = str(m.get("label_event", "none")).lower()
        pred_imp = bool(norm.get("is_important")) and not bool(norm.get("unknown")) and not bool(norm.get("abstain")) if ok else False
        strict_pred = pred_imp and ok and str(norm.get("primary_event_type", "")).lower() not in NON_EVENT_TYPES
        if truth_imp:
            tp += int(pred_imp); fn += int(not pred_imp); type_n += 1; type_ok += int(ok and eq_type(norm.get("primary_event_type"), truth_ev))
            tp_s += int(strict_pred); fn_s += int(not strict_pred)
            pt = per_type.setdefault(truth_ev, {"n": 0, "pred_pos": 0, "type_match": 0})
            pt["n"] += 1; pt["pred_pos"] += int(pred_imp); pt["type_match"] += int(ok and eq_type(norm.get("primary_event_type"), truth_ev))
        else:
            fp += int(pred_imp); tn += int(not pred_imp); fp_s += int(strict_pred); tn_s += int(not strict_pred)
        if ok:
            abst_pos += int(bool(norm.get("abstain")) and truth_imp); abst_neg += int(bool(norm.get("abstain")) and not truth_imp)
            unk_pos += int(bool(norm.get("unknown")) and truth_imp); unk_neg += int(bool(norm.get("unknown")) and not truth_imp)
            wl = str(norm.get("win_loss", "none")).lower()
            if truth_ev in ("victory", "defeat"):
                wl_term += 1; wl_ok += int((truth_ev == "victory" and wl == "win") or (truth_ev == "defeat" and wl == "loss"))
            else:
                wl_n += 1; wl_unf += int(wl in ("win", "loss"))
            cc = norm.get("causal_candidates", []); causal_n += int(bool(cc))
            of = norm.get("observed_facts", []); ev_nonempty += int(bool(of))
        try: confs.append(float(norm.get("importance", 0.0)))
        except Exception: pass
    prec = tp / max(1, tp + fp); rec = tp / max(1, tp + fn); spec = tn / max(1, tn + fp)
    prec_s = tp_s / max(1, tp_s + fp_s); rec_s = tp_s / max(1, tp_s + fn_s)
    return {"n": n, "n_important": type_n, "json_valid_rate": round(valid / max(1, n), 4), "detection_accuracy": round((tp + tn) / max(1, n), 4),
            "strict_important_precision": round(prec_s, 4), "strict_important_recall": round(rec_s, 4), "strict_tp": tp_s, "strict_fp": fp_s,
            "per_type_on_important": per_type,
            "important_precision": round(prec, 4), "important_recall": round(rec, 4), "important_f1": round(2 * prec * rec / max(1e-9, prec + rec), 4),
            "non_important_specificity": round(spec, 4), "tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "event_type_accuracy_on_important": round(type_ok / max(1, type_n), 4), "n_type_evaluated": type_n,
            "abstain_rate_important": round(abst_pos / max(1, type_n), 4), "abstain_rate_negative": round(abst_neg / max(1, n - type_n), 4),
            "unknown_rate_important": round(unk_pos / max(1, type_n), 4), "unknown_rate_negative": round(unk_neg / max(1, n - type_n), 4),
            "unfounded_win_loss_claim_rate_on_non_terminal": round(wl_unf / max(1, wl_n), 4), "unfounded_win_loss_claims": wl_unf, "non_terminal_n": wl_n,
            "terminal_win_loss_accuracy": round(wl_ok / max(1, wl_term), 4), "terminal_n": wl_term,
            "causal_candidates_present_rate": round(causal_n / max(1, n), 4), "observed_facts_present_rate": round(ev_nonempty / max(1, n), 4), "importance_mean": round(float(np.mean(confs)) if confs else 0.0, 4)}


def main():
    z = np.load(S.FIX / "teacher_windows_v2.npz", allow_pickle=True); metas = json.loads(str(z["meta_json"])); by_id = {m["window_id"]: m for m in metas}
    files = sorted(glob.glob(str(S.RES / "teacher_v2_*_*.json")))
    files = [f for f in files if "_error" not in Path(f).name]
    measured = {}
    for pf in files:
        d = S.lj(pf); summary = d.get("summary", {}); recs = d.get("records", [])
        if not recs: continue
        tag = summary.get("tag") or Path(pf).stem; mode = summary.get("mode") or "?"
        key = f"{tag}_{mode}"
        subsets = {}
        def add_sub(name, ids):
            sc = score_records(recs, by_id, ids)
            if sc:
                sc["n_total_in_split"] = len(ids); sc["coverage"] = round(sc["n"] / max(1, len(ids)), 4)
                subsets[name] = sc
        for sp in ("train", "val", "final_test", "synthetic_unknown_template", "natural_proxy"):
            add_sub(f"split_{sp}", {m["window_id"] for m in metas if m.get("split") == sp})
        for src in ("semantic_event", "proxy_event", "semantic_negative", "synthetic_onset"):
            add_sub(f"source_{src}", {m["window_id"] for m in metas if m.get("source") == src})
        add_sub("final_test_analyst", {m["window_id"] for m in metas if m.get("split") == "final_test" and m.get("source") in ("semantic_event", "semantic_negative")})
        add_sub("val_analyst", {m["window_id"] for m in metas if m.get("split") == "val" and m.get("source") in ("semantic_event", "semantic_negative")})
        measured[key] = {"summary": summary, "subsets": subsets}
    out = {"schema": "engawa-stage10.6-teacher-v2-scored", "n_measured_runs": len(measured), "measured": measured,
           "status": "measured" if measured else "PENDING_GPU_ALLOCATION",
           "pending_reason": None if measured else "No GPU session could be acquired (A100/L4/T4 requests refused while concurrent engawa-s11-lead active; see CU_USAGE.md). Fixture fixtures/teacher_windows_v2.npz + scripts/teacher_vlm_run_v2.py with JSONL checkpoints ready for immediate resume; VLM teacher comparison NOT marked complete."}
    S.sj(S.RES / "teacher_v2_scored.json", out)
    print("teacher_v2_scored:", out["status"], "runs", len(measured))


if __name__ == "__main__":
    main()

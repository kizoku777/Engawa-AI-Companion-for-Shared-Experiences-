"""Stage 10.6 Phase 3: 5-layer cascade evaluation (CPU) on teacher_windows_v2 features + OCR/multilingual evidence.

Layers: L1 low-res 160x90 features; L2 change/HUD trigger (trigger budgets); L3 high-res OCR (call/cost/yield from Phase 1);
L4 lightweight state-machine/abstention (scores from v2_window_rows); L5 mock cloud consultation (rule-based proposals, NO API).
Outputs: results/cascade_eval.json
"""
from __future__ import annotations
import json, sys, math
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import s10_6_common as S
import s10_common as C


def bin_metrics(y, s, th):
    pred = (s >= th).astype(int); bm = C.binary_metrics(y, pred); a = C.auroc(y, s)
    return {"n": int(len(y)), "pos": int(y.sum()), "auroc": None if a is None else round(float(a), 4), "precision": bm["precision"], "recall": bm["recall"], "f1": bm["f1"], "tp": bm["tp"], "fp": bm["fp"], "fn": bm["fn"], "tn": bm["tn"], "threshold": round(float(th), 4)}


def main():
    rows = S.lj(S.RES / "v2_window_rows.json"); ev = S.lj(S.RES / "v2_window_eval.json", {})
    ocr = S.lj(S.RES / "ocr_multilingual.json", {}); tri = S.lj(S.FIX.parent.parent / "stage10_5" / "results" / "teacher_scored.json", {})
    n = len(rows); y = np.array([r["label"] for r in rows], int); sp = np.array([r["split"] for r in rows], dtype=object); src = np.array([r["source"] for r in rows], dtype=object)
    tr = sp == "train"; va = sp == "val"; te = sp == "final_test"
    A = np.array([r["A_max"] for r in rows], float); F = np.array([r["F_max"] for r in rows], float); Gp = np.array([r["G_imp_max"] for r in rows], float); Glast = np.array([r["G_imp_last"] for r in rows], float)
    # L4 score: state-machine style normalized max of A/F/G_imp (quantiles from train only)
    qa = np.quantile(A[tr], 0.95) + 1e-9; qf = np.quantile(F[tr], 0.95) + 1e-9
    score = np.maximum.reduce([A / qa, F / qf, Gp])
    th_l4, _, _ = C.best_threshold(y[va], score[va], "f1") if len(set(y[va].tolist())) > 1 else (0.5, 0, {})
    te_an = te & np.isin(src, ["semantic_event", "semantic_negative"]); te_all = te
    out = {"schema": "engawa-stage10.6-cascade-eval-v1", "protocol": "CPU evaluation on 294 teacher_windows_v2 windows; train fits, val selects thresholds, final_test report-only; labels are analyst semantic or OCR-proxy, NOT human GT; OCR layer numbers from Stage 10.5 Phase 1 + Stage 10.6 multilingual synthetic benchmark; Layer 5 is a rule-based mock with 0 API calls",
           "layer1_lowres": {"resolution": "160x90 RGB", "feature_ms_p50": 1.734 if (S.S10_5 / "results" / "roi_selector.json").exists() else None, "note": "Stage 10.5 Phase 1 measured 160x90 A/B/F feature pass p50 1.73 ms / p95 3.82 ms (local CPU); 320x180 2.81/5.26 ms"},
           "layer2_trigger": {}, "layer3_ocr": {"real_english_engine": "winocr (English only)", "synthetic_multilingual": ocr.get("by_lang", {}),
                                                 "phase1_english_summary": "160x90 nonempty 5.7% -> 960x540 52.0% -> native ROI 64.4%; digit frames 2.25% -> 50.9% native ROI; numeric-change proxy AUROC .706 (960x540)/.683 (native ROI); OCR p50 140/155 ms local CPU loaded"},
           "layer4_state_machine": {"score_definition": "max(A_max/q95_train_A, F_max/q95_train_F, G_imp_max)", "threshold_val": round(float(th_l4), 4),
                                     "final_test_all": bin_metrics(y[te_all], score[te_all], th_l4), "final_test_analyst": bin_metrics(y[te_an], score[te_an], th_l4)},
           "layer5_mock_consultation": {}}
    # Layer 2 trigger budgets calibrated on val (quantiles of score)
    for budget in (0.1, 0.2, 0.3, 0.5):
        thr = float(np.quantile(score[va], 1 - budget))
        res = {"budget_call_fraction_on_val": budget, "threshold": round(thr, 4), "val_call_fraction": round(float((score[va] >= thr).mean()), 4),
               "final_test_call_fraction": round(float((score[te_all] >= thr).mean()), 4),
               "final_test_positive_capture": round(float((score[te_all & (y == 1)] >= thr).mean()), 4),
               "final_test_analyst_positive_capture": round(float((score[te_an & (y == 1)] >= thr).mean()), 4),
               "final_test_negative_leak": round(float((score[te_all & (y == 0)] >= thr).mean()), 4) if (te_all & (y == 0)).any() else None}
        out["layer2_trigger"][f"top_{int(budget*100)}pct"] = res
    # L4 abstention / selective risk: high confidence = score >= hi or score <= lo; choose hi from val at target precision >=0.8 (if possible), lo at 5th percentile of negatives
    yv = y[va]; sv = score[va]
    best_hi = None
    for th in np.linspace(0.2, 2.5, 231):
        pred = sv >= th
        if pred.sum() >= 3:
            prec = float((yv[pred] == 1).mean())
            if prec >= 0.8: best_hi = float(th); break
    lo = float(np.quantile(sv[yv == 0], 0.5)) if (yv == 0).any() else 0.05
    if best_hi is not None:
        conf = (score >= best_hi) | (score <= lo); pred_hi = (score >= best_hi).astype(int)
        te_c = conf[te_all]; tp = int(((pred_hi == 1) & (y == 1) & te_all).sum()); fp = int(((pred_hi == 1) & (y == 0) & te_all).sum()); fn = int(((pred_hi == 0) & (y == 1) & te_all).sum()); tn = int(((pred_hi == 0) & (y == 0) & te_all).sum())
        abst = ~te_c
        err_abst = int(((y == 1) & abst & te_all).sum() + ((y == 0) & ~conf & te_all).sum())
        out["layer4_state_machine"]["abstention"] = {"hi_threshold_val_precision_ge_0.8": round(best_hi, 4), "lo_threshold_val_neg_q50": round(lo, 4),
                                                      "final_test_coverage": round(float(te_c.mean()), 4), "final_test_abstain_rate": round(float(abst.mean()), 4),
                                                      "selective_precision_covered": round(tp / max(1, tp + fp), 4), "selective_recall_covered": round(tp / max(1, tp + fn), 4),
                                                      "final_test_confusion_at_hi": {"tp": tp, "fp": fp, "fn": fn, "tn": tn}}
    # L5 mock consultation proposals on final_test: propose when score >= hi (high importance) and not covered low; dedup one per 30 s proxy: windows are spaced >=6s, count raw proposals and negatives
    hi = best_hi if best_hi is not None else float(np.quantile(sv, 0.9))
    prop = te_all & (score >= hi)
    neg = te_all & (y == 0)
    tokens_per = 1450
    out["layer5_mock_consultation"] = {"rule": "propose cloud consultation when Layer-4 score >= val threshold with precision>=0.8 (or val q90 fallback); 0 actual API calls; mock budget only",
                                       "final_test_windows": int(te_all.sum()), "proposed_windows": int(prop.sum()), "proposal_rate_of_final_test": round(float(prop.sum() / max(1, te_all.sum())), 4),
                                       "unnecessary_proposals_on_negatives": int((prop & (y == 0)).sum()), "unnecessary_proposal_rate": round(float((prop & (y == 0)).sum() / max(1, prop.sum())), 4),
                                       "mock_tokens_per_proposal": tokens_per, "mock_total_tokens_final_test": int(prop.sum() * tokens_per),
                                       "naive_all_windows_tokens_final_test": int(te_all.sum() * tokens_per), "token_reduction_ratio_est": round(float(te_all.sum() / max(1, prop.sum())), 2)}
    S.sj(S.RES / "cascade_eval.json", out)
    print(json.dumps(out["layer2_trigger"], indent=1)); print("L4", out["layer4_state_machine"]["final_test_all"], out["layer4_state_machine"].get("abstention")); print("L5", out["layer5_mock_consultation"])


if __name__ == "__main__":
    main()

"""Stage 10.5 Phase 4 probes (CPU, no teacher): high-res ROI/OCR selector + consult-cloud necessity proxy.

1) ROI/OCR selector: using Phase 1 1 fps features at 160x90 (A/B/F frame-diff/SCA/HUD) and WinOCR outputs at 960x540/native ROI,
   train a lightweight classifier (HistGradientBoosting) on train-title frames to predict whether high-res OCR yields digits
   (informative frame), evaluate on held-out titles and compute call-rate/time-saving trade-offs.
2) consult-cloud proxy: evaluate whether low-res features / Stage-10 G importance rank high-stakes events
   (victory/defeat/comeback/retry/death) above other windows. Proxy target only; NO DeepSeek API call.
Outputs results/roi_selector.json, results/consult_gate_probe.json.
"""
from __future__ import annotations
import json, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import s10_5_common as S
import s10_common as C
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression

CKPT = S.DATA_TMP / "phase1_feat"
P1 = S.DATA_TMP / "phase1_ocr_texts.json"


def main():
    meta, keys, offsets, y = S.load_meta(); meta_by_key = {v["key"]: v for v in meta["videos"]}
    p1 = json.loads(P1.read_text(encoding="utf-8"))
    def split_title(game):
        if game in S.TRAIN_TITLES: return "train_title"
        if game in S.TEST_TITLES: return "test_title"
        return "unseen_extra_title"
    rows = []
    for k in keys:
        cp = CKPT / f"{k}.json"
        if not cp.exists(): continue
        j = json.loads(cp.read_text(encoding="utf-8")); feat = j["feat"]
        A = feat["160x90"]["1"]["A"]; B = feat["160x90"]["1"]["B"]; F = feat["160x90"]["1"]["F"]
        # also 320x180 features for optional selector comparisons
        A3 = feat["320x180"]["1"]["A"]; B3 = feat["320x180"]["1"]["B"]; F3 = feat["320x180"]["1"]["F"]
        t960 = p1[k]["960x540"]["texts"]; troi = p1[k]["native_ROI"]["texts"]; t160 = p1[k]["160x90"]["texts"]
        o, n = offsets[k]; n = min(n, len(A), len(t960), len(troi))
        prev_nums_960 = None
        for t in range(n):
            txt = t960[t] or ""; of = C.ocr_rule_features(txt)
            has_digit = int(of["n_numbers"] > 0); nonempty = int(bool(txt.strip())); cue = int(of["cue_count"] > 0)
            nums = tuple(sorted(of["numbers"])); nchg = int(prev_nums_960 is not None and nums != prev_nums_960); prev_nums_960 = nums
            roi_txt = troi[t] or ""; rof = C.ocr_rule_features(roi_txt)
            proxy = int(y[o + t] > 0) if y[o + t] >= 0 else -1
            rows.append({"key": k, "game": meta_by_key[k]["game"], "split": split_title(meta_by_key[k]["game"]), "t": t, "A": float(A[t]), "B": float(B[t]), "F": float(F[t]),
                         "A320": float(A3[t]), "B320": float(B3[t]), "F320": float(F3[t]), "nonempty960": nonempty, "digit960": has_digit, "cue960": cue,
                         "nchg960": nchg, "nonempty_roi": int(bool(roi_txt.strip())), "digit_roi": int(rof["n_numbers"] > 0), "nchg_roi": int(len(rof["numbers"]) > 0), "proxy": proxy})
    X = np.array([[r["A"], r["B"], r["F"], r["A320"], r["B320"], r["F320"]] for r in rows], float)
    ydig = np.array([r["digit960"] for r in rows], int); ynon = np.array([r["nonempty960"] for r in rows], int); ycue = np.array([(r["cue960"] or r["digit960"]) for r in rows], int)
    tr = np.array([r["split"] == "train_title" for r in rows]); ho = ~tr
    out = {"schema": "engawa-stage10_5-roi-selector-v1", "n_frames": len(rows), "n_train": int(tr.sum()), "n_heldout": int(ho.sum()),
           "label_note": "targets are winocr outputs at 960x540 / native ROI (automatic OCR yield, not human GT); features from 160x90/320x180 at 1 fps",
           "base_rates": {"digit960_heldout": round(float(ydig[ho].mean()), 4), "nonempty960_heldout": round(float(ynon[ho].mean()), 4)},
           "targets": {}}
    for tname, yt in [("digit960", ydig), ("nonempty960", ynon), ("cue_or_digit960", ycue)]:
        res = {"auroc_all_heldout": C.auroc(yt[ho], X[ho, 4]), "auroc_train": C.auroc(yt[tr], X[tr, 4])}
        # simple threshold policy on F (hud score 320x180): select top q fraction of heldout frames; report catch rate of positives and call fraction
        fho = X[ho, 5]; yh = yt[ho]
        pol = {}
        for q in (0.1, 0.2, 0.3, 0.5):
            thr = np.quantile(fho, 1 - q); sel = fho >= thr
            pol[f"top_{int(q*100)}pct_F320"] = {"call_fraction": round(float(sel.mean()), 3), "positive_catch_rate": round(float((yh[sel] > 0).mean() if sel.any() else 0), 3),
                                                "precision_selected": round(float(yh[sel].mean() if sel.any() else 0), 3), "relative_positive_yield_vs_always": round(float((yh[sel].sum() / max(1, sel.sum())) / max(1e-9, yh.mean())), 3)}
        # trained HGB selector on train titles -> held-out evaluation at full coverage and selective thresholds
        if yt[tr].sum() > 5 and yt[tr].sum() < len(yt[tr]):
            clf = HistGradientBoostingClassifier(max_iter=80, max_leaf_nodes=15, learning_rate=0.08, l2_regularization=1.0, random_state=77, early_stopping=False).fit(X[tr], yt[tr])
            p = clf.predict_proba(X[ho])[:, 1]; res["auroc_hgb_heldout"] = round(float(C.auroc(yh, p)), 4); res["hgb_selective"] = {}
            for q in (0.1, 0.2, 0.3, 0.5):
                sel = p >= np.quantile(p, 1 - q)
                res["hgb_selective"][f"top_{int(q*100)}pct"] = {"call_fraction": round(float(sel.mean()), 3), "positive_catch_rate": round(float((yh[sel] > 0).mean() if sel.any() else 0), 3),
                                                               "precision_selected": round(float(yh[sel].mean() if sel.any() else 0), 3), "relative_positive_yield_vs_always": round(float((yh[sel].sum() / max(1, sel.sum())) / max(1e-9, yh.mean())), 3)}
        out["targets"][tname] = res
    # cost/yield summary from Phase 1 OCR stats
    ph1 = json.loads((S.RES / "phase1_resolution_fps.json").read_text(encoding="utf-8")) if (S.RES / "phase1_resolution_fps.json").exists() else {}
    out["ocr_setting_comparison_phase1"] = {k: {kk: v.get(kk) for kk in ("nonempty_rate", "digit_frame_rate", "ocr_ms_p50", "ocr_ms_p95", "numeric_change_auroc", "numeric_change_detect_rate_on_proxy_pos", "numeric_change_detect_rate_on_proxy_neg", "fed_size_example")} for k, v in ph1.get("ocr", {}).items()}
    (S.RES / "roi_selector.json").write_text(json.dumps(out, ensure_ascii=False, indent=2, default=float), encoding="utf-8")
    print("ROI selector:", json.dumps({k: v for k, v in out["targets"].items()}, default=float)[:1200], flush=True)
    # ---- consult-cloud gate proxy ----
    se = json.loads((S.RES / "semantic_eval.json").read_text(encoding="utf-8")) if (S.RES / "semantic_eval.json").exists() else {}
    gf = {}
    if (S.RES / "semantic_features.npz").exists():
        z = np.load(S.RES / "semantic_features.npz", allow_pickle=True)
        splits = z["splits"].astype(str); y = z["y"].astype(int); lev = z["label_event"].astype(str)
        ho = splits != "train_title"
        hi = {"victory", "defeat", "comeback", "retry", "death"}
        target = np.array([1 if (yy == 1 and et in hi) else 0 for yy, et in zip(y, lev)], int)
        mask = ho
        for name, col in [("A_frame_diff", "X_A"), ("F_hud", "X_F"), ("C_s8", "X_C"), ("D_s9", "X_D"), ("G_imp", "X_G_imp"), ("ocr_cue", "X_ocr_cue"), ("ocr_nchg", "X_ocr_nchg")]:
            if col not in z.files: continue
            s = z[col][mask]; t = target[mask]
            gf[name] = {"auroc_high_stakes_vs_other": None if C.auroc(t, s) is None else round(float(C.auroc(t, s)), 4), "n_high_stakes": int(t.sum()), "n_other": int((1 - t).sum())}
        gf["note"] = "high-stakes proxy = heldout events of type victory/defeat/comeback/retry/death vs all other heldout windows; NOT validated against actual DeepSeek consultation benefit; no paid API called"
    (S.RES / "consult_gate_probe.json").write_text(json.dumps({"schema": "engawa-stage10_5-consult-gate-probe-v1", "models": gf}, ensure_ascii=False, indent=2, default=float), encoding="utf-8")
    print("gate probe:", gf, flush=True)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Analyze independent LLM judge scores and train lightweight distillation baselines.
Judge scores are synthetic (Qwen2.5-14B-Instruct), NOT human ground truth."""
from __future__ import annotations
import argparse, json, sys
from collections import defaultdict
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from quality_models import load_split, cached_embeddings, eval_scores, tune_threshold


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", required=True)
    ap.add_argument("--judge", required=True)
    ap.add_argument("--cache-dir", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    out = Path(args.out); out.parent.mkdir(parents=True, exist_ok=True)
    jrows = {}
    for l in open(args.judge, encoding="utf-8"):
        if l.strip():
            d = json.loads(l)
            if d.get("score") is not None: jrows[d["id"]] = d
    tr, dv, te = [load_split(Path(args.data_dir), s) for s in ("train", "dev", "test")]
    res = {"judge_model": "Qwen2.5-14B-Instruct (4bit)", "n": len(jrows), "note": "LLM judge scores are synthetic, not human GT."}
    good = [d["score"] for d in jrows.values() if d["is_good"]]; bad = [d["score"] for d in jrows.values() if not d["is_good"]]
    from scipy.stats import spearmanr, mannwhitneyu
    try: p_mw = float(mannwhitneyu(good, bad, alternative="two-sided").pvalue)
    except Exception: p_mw = None
    res["condition_separation"] = {"good_mean": round(float(np.mean(good)), 4), "bad_mean": round(float(np.mean(bad)), 4),
                                   "good_n": len(good), "bad_n": len(bad), "good_gt_bad_rate": round(float(np.mean([[g > b for b in bad] for g in good])), 4),
                                   "mannwhitney_p": p_mw,
                                   "dimension_means": {k: {"good": round(float(np.mean([d["scores"][k] for d in jrows.values() if d["is_good"]])), 3),
                                                           "bad": round(float(np.mean([d["scores"][k] for d in jrows.values() if not d["is_good"]])), 3)}
                                                       for k in ["naturalness", "banter_fun", "context_fit", "persona_consistency", "memory_use", "overall"]}}
    # Distill judge scores to lightweight text features (engineered 21 features) and frozen embeddings
    import quality_models as qm
    from sklearn.linear_model import Ridge
    from sklearn.feature_extraction.text import TfidfVectorizer
    def feats(rows): return np.array([[qm.rule_score(r)] + [qm.features(r)[k] for k in qm.FEATURE_NAMES] for r in rows], dtype=np.float32)
    # judge labels exist only in train/dev sample; train Ridge on train-judge rows, evaluate on dev-judge rows
    tr_j = [(r, jrows[r["id"]]["score"]) for r in tr if r["id"] in jrows]
    dv_j = [(r, jrows[r["id"]]["score"]) for r in dv if r["id"] in jrows]
    res["judge_rows_by_split"] = {"train": len(tr_j), "dev": len(dv_j)}
    if len(tr_j) >= 10 and len(dv_j) >= 5:
        Xtr = feats([r for r, _ in tr_j]); ytr = np.array([s for _, s in tr_j], dtype=np.float32)
        Xdv = feats([r for r, _ in dv_j]); ydv = np.array([s for _, s in dv_j], dtype=np.float32)
        reg = Ridge(alpha=5.0).fit(Xtr, ytr)
        pred_dv = reg.predict(Xdv)
        rho = float(spearmanr(pred_dv, ydv).statistic) if len(ydv) > 2 else None
        # pairwise: pairs in dev where judge score differs by >=0.5
        pairs = []
        for i in range(len(dv_j)):
            for j in range(i + 1, len(dv_j)):
                if abs(ydv[i] - ydv[j]) >= 1.0:
                    pairs.append((pred_dv[i] > pred_dv[j]) == (ydv[i] > ydv[j]))
        res["distill_dense_text_ridge"] = {"train_n": len(tr_j), "dev_n": len(dv_j), "dev_spearman": round(rho, 4) if rho is not None else None,
                                           "dev_pair_agreement": round(float(np.mean(pairs)), 4) if pairs else None, "n_pairs": len(pairs)}
        # coefficient fallback threshold: judge>=3.0 as good
        th = tune_threshold(dv, [float(reg.predict(feats([r]))[0]) for r in dv]) if len(dv) > 0 else None
        res["distill_dense_text_ridge"]["trained_on_train_judge_subset"] = True
    # Judge vs good/bad condition separation already above; embed distillation using ruri/e5 if cache exists
    for key in ("ruri", "e5"):
        try:
            Etr = cached_embeddings(key, tr, Path(args.cache_dir)); Edv = cached_embeddings(key, dv, Path(args.cache_dir))
            tr_idx = [i for i, r in enumerate(tr) if r["id"] in jrows]; dv_idx = [i for i, r in enumerate(dv) if r["id"] in jrows]
            if len(tr_idx) >= 10 and len(dv_idx) >= 5:
                reg = Ridge(alpha=5.0).fit(Etr[tr_idx], np.array([jrows[tr[i]["id"]]["score"] for i in tr_idx], dtype=np.float32))
                pdv = reg.predict(Edv[dv_idx]); ydv = np.array([jrows[dv[i]["id"]]["score"] for i in dv_idx], dtype=np.float32)
                rho = float(spearmanr(pdv, ydv).statistic)
                pairs = []
                for i in range(len(dv_idx)):
                    for j in range(i + 1, len(dv_idx)):
                        if abs(ydv[i] - ydv[j]) >= 1.0: pairs.append((pdv[i] > pdv[j]) == (ydv[i] > ydv[j]))
                res[f"distill_{key}_ridge"] = {"train_n": len(tr_idx), "dev_n": len(dv_idx), "dev_spearman": round(rho, 4), "dev_pair_agreement": round(float(np.mean(pairs)), 4) if pairs else None}
        except Exception as e:
            res[f"distill_{key}_ridge"] = {"error": f"{type(e).__name__}: {str(e)[:120]}"}
    out.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=2)[:1800])


if __name__ == "__main__":
    main()

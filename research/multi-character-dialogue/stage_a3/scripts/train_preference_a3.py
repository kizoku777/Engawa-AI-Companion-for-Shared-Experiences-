#!/usr/bin/env python3
"""Train/evaluate good-vs-good preference rankers against independent LLM judge (Qwen2.5-14B) labels.
Group split by context_id; sealed test context group evaluated once. Human GT remains uncollected."""
from __future__ import annotations
import argparse, json, pickle, re, sys
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "stage_a2" / "scripts"))
import a3_engine as E


def load_jsonl(p):
    if not Path(p).exists(): return []
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]


def dtext(events):
    out = []
    for e in events:
        if not isinstance(e, dict): continue
        if e.get("speaker") == "SILENCE" or e.get("kind") == "silence": out.append("（沈黙）")
        elif e.get("text"): out.append(f"{e.get('speaker')}: {e.get('text')} ({e.get('emotion') or '?'})")
    return "\n".join(out)


def context_text(ctx):
    if not ctx: return ""
    s = ctx.get("scene") or {}
    return " ".join([ctx.get("persona_a", ""), ctx.get("persona_b", ""), ctx.get("relationship_stage", ""), str(s.get("world", "")), str(s.get("description", "")), json.dumps(ctx.get("memories", []), ensure_ascii=False)])


def pairwise_metrics(rows, scores):
    by = defaultdict(list)
    for r, s in zip(rows, scores): by[r["context_id"]].append((float(s), float(r["judge_overall"])))
    wins = []; total = 0; top1 = []
    for cid, arr in by.items():
        for i in range(len(arr)):
            for j in range(i + 1, len(arr)):
                if arr[i][1] == arr[j][1]: continue
                total += 1; wins.append((arr[i][0] > arr[j][0]) == (arr[i][1] > arr[j][1]))
        # listwise top-1 (skip if tie for max)
        maxj = max(x[1] for x in arr)
        if sum(1 for x in arr if x[1] == maxj) == 1:
            gold = next(i for i, x in enumerate(arr) if x[1] == maxj)
            pred = int(np.argmax([x[0] for x in arr]))
            top1.append(pred == gold)
    from scipy.stats import spearmanr
    rhos = []
    for cid, arr in by.items():
        if len(arr) >= 3 and len(set(x[1] for x in arr)) >= 2:
            s = spearmanr([x[0] for x in arr], [x[1] for x in arr]).statistic
            if not np.isnan(s): rhos.append(float(s))
    return {"n_contexts": len(by), "n_pairs": total, "pairwise_acc": round(float(np.mean(wins)), 4) if wins else None,
            "listwise_top1": round(float(np.mean(top1)), 4) if top1 else None, "n_top1": len(top1),
            "mean_spearman": round(float(np.mean(rhos)), 4) if rhos else None}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--teacher-dir", required=True)
    ap.add_argument("--out-dir", required=True)
    args = ap.parse_args()
    td = Path(args.teacher_dir); od = Path(args.out_dir); od.mkdir(parents=True, exist_ok=True)
    cands = {r["candidate_id"]: r for r in load_jsonl(td / "preference_candidates.jsonl")}
    judges = {r["candidate_id"]: r for r in load_jsonl(td / "preference_judge.jsonl") or load_jsonl(od / "preference_judge.jsonl")}
    rows = []
    for cid, r in cands.items():
        j = judges.get(cid)
        if not j or not j.get("parse_ok") or not j.get("scores") or j["scores"].get("overall") is None: continue
        rows.append({"candidate_id": cid, "context_id": r["context_id"], "split": r.get("split") or ("train" if int(r["context_id"][-5:]) % 5 < 3 else ("dev" if int(r["context_id"][-5:]) % 5 == 3 else "test")),
                     "judge_overall": float(j["scores"]["overall"]), "judge_scores": j["scores"],
                     "dialogue_text": dtext(r.get("parsed", [])), "ctx_text": context_text(r.get("context")), "candidate": r})
    res = {"n_candidates_with_judge": len(rows), "splits": dict((s, sum(1 for r in rows if r["split"] == s)) for s in ("train", "dev", "test")), "methods": {}}
    if len(rows) < 20:
        (od / "preference_metrics.json").write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"); print("INSUFFICIENT", len(rows)); return
    tr = [r for r in rows if r["split"] == "train"]; dv = [r for r in rows if r["split"] == "dev"]; te = [r for r in rows if r["split"] == "test"]
    # 1) heuristic response/continuation quality proxy (no judge labels)
    def heur(r):
        evs = r["candidate"].get("parsed", [])
        spoken = [e for e in evs if e.get("speaker") in ("A", "B") and e.get("text")]
        if not spoken: return 0.0
        n = len(spoken); texts = [e["text"] for e in spoken]
        uniq = len(set(E.norm_text(t) for t in texts)) / n
        ex = sum(1 for i in range(1, n) if E.char_overlap(texts[i], texts[i-1]) > 0.8) / max(1, n-1)
        emo = sum(1 for e in evs if e.get("emotion") not in (None, "", "neutral")) / max(1, len(evs))
        mem = sum(1 for e in evs if e.get("memory_ids")) / max(1, len(evs))
        kd = sum(1 for e in evs if e.get("kind") in ("boke", "tsukkomi", "joke_react", "reuse_joke", "backchannel", "disagree")) / max(1, len(evs))
        return 0.25 * uniq + 0.2 * (1 - ex) + 0.15 * emo + 0.15 * mem + 0.25 * kd
    for name, subset in (("dev", dv), ("test_sealed_once", te)):
        res["methods"].setdefault("heuristic_surface", {})[name] = pairwise_metrics(subset, [heur(r) for r in subset])
    # 2) TF-IDF char ngram + Ridge / RankNet logistic (context+dialogue)
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import Ridge, LogisticRegression
    vec = TfidfVectorizer(analyzer="char", ngram_range=(1, 4), min_df=2, max_features=25000, sublinear_tf=True)
    Xtr = vec.fit_transform([r["ctx_text"] + "\n" + r["dialogue_text"] for r in tr]); ytr = np.array([r["judge_overall"] for r in tr], dtype=np.float32)
    def scores_for(model, rows_):
        X = vec.transform([r["ctx_text"] + "\n" + r["dialogue_text"] for r in rows_])
        return model.predict(X)
    ridge = Ridge(alpha=3.0).fit(Xtr, ytr)
    for name, subset in (("train", tr), ("dev", dv), ("test_sealed_once", te)):
        res["methods"].setdefault("tfidf_ridge", {})[name] = pairwise_metrics(subset, scores_for(ridge, subset))
    # pairwise RankNet logistic on candidate differences within context
    pairs = []
    by_tr = defaultdict(list)
    for i, r in enumerate(tr): by_tr[r["context_id"]].append(i)
    for cid, idxs in by_tr.items():
        for a in idxs:
            for b in idxs:
                if ytr[a] - ytr[b] >= 0.5: pairs.append((a, b))
    from scipy.sparse import vstack
    ranker = LogisticRegression(max_iter=3000, C=1.0)
    if len(pairs) >= 5:
        pos_diff = vstack([Xtr[a] - Xtr[b] for a, b in pairs]).tocsr()
        D = vstack([pos_diff, -pos_diff]).tocsr()
        yp = np.array([1] * len(pairs) + [0] * len(pairs))
        ranker.fit(D, yp)
        def rank_score(rows_):
            X = vec.transform([r["ctx_text"] + "\n" + r["dialogue_text"] for r in rows_])
            return ranker.decision_function(X)
        for name, subset in (("train", tr), ("dev", dv), ("test_sealed_once", te)):
            res["methods"].setdefault("tfidf_pairwise_logistic", {})[name] = pairwise_metrics(subset, rank_score(subset))
        with open(od / "preference_tfidf_pairwise.pkl", "wb") as f: pickle.dump({"vec": vec, "ranker": ranker}, f)
    # 3) embedding Ridge / RankNet using local e5-small
    try:
        from quality_models import Embedder
        emb_model = Embedder("e5", max_length=256)
        all_texts = [r["ctx_text"] + "\n" + r["dialogue_text"] for r in rows]
        Eall = emb_model.encode(all_texts, batch_size=32)
        idx = {r["candidate_id"]: i for i, r in enumerate(rows)}
        Etr = np.array([Eall[idx[r["candidate_id"]]] for r in tr], dtype=np.float32)
        eridge = Ridge(alpha=5.0).fit(Etr, ytr)
        for name, subset in (("train", tr), ("dev", dv), ("test_sealed_once", te)):
            Es = np.array([Eall[idx[r["candidate_id"]]] for r in subset], dtype=np.float32) if subset else np.zeros((0, Eall.shape[1]), dtype=np.float32)
            res["methods"].setdefault("e5_ridge", {})[name] = pairwise_metrics(subset, eridge.predict(Es)) if subset else None
        # embedding pairwise logistic difference model
        epairs = []
        for cid, idxs in by_tr.items():
            for a in idxs:
                for b in idxs:
                    if ytr[a] - ytr[b] >= 0.5:
                        epairs.append((tr[a]["candidate_id"], tr[b]["candidate_id"]))
        if len(epairs) >= 5:
            epos = {r["candidate_id"]: i for i, r in enumerate(tr)}
            Xp = np.array([Etr[epos[a]] - Etr[epos[b]] for a, b in epairs], dtype=np.float32)
            Xall = np.vstack([Xp, -Xp])
            yall = np.array([1] * len(Xp) + [0] * len(Xp))
            w = LogisticRegression(max_iter=2000, C=0.5).fit(Xall, yall)
            for name, subset in (("train", tr), ("dev", dv), ("test_sealed_once", te)):
                Es = np.array([Eall[idx[r["candidate_id"]]] for r in subset], dtype=np.float32) if subset else np.zeros((0, Eall.shape[1]), dtype=np.float32)
                res["methods"].setdefault("e5_pairwise_logistic", {})[name] = pairwise_metrics(subset, w.decision_function(Es)) if subset else None
            (od / "preference_e5_pairwise.json").write_text(json.dumps({"model": "intfloat/multilingual-e5-small", "coef": [float(x) for x in w.coef_[0]], "intercept": float(w.intercept_[0])}, ensure_ascii=False) + "\n", encoding="utf-8")
    except Exception as e:
        res["embedding_error"] = f"{type(e).__name__}: {str(e)[:200]}"
    (od / "preference_metrics.json").write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=2)[:2200])


if __name__ == "__main__":
    main()

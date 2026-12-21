#!/usr/bin/env python3
"""A2-7 automated improvement loop on dev/fresh-dev only (test stays sealed).

Cycle: train -> evaluate dev -> extract failures/uncertain -> add hard examples / reweight ->
retrain -> compare on fresh-dev; stops when fresh-dev saturates. Also logs data filter pipeline
(parse-valid -> dedup -> near-dedup -> group split) and failure categories.
"""
from __future__ import annotations
import argparse, hashlib, json, math, time
from collections import Counter, defaultdict
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from quality_models import features, FEATURE_NAMES, rule_score


def load_jsonl(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]


def split_dev(dev):
    dev_iter, fresh = [], []
    for r in dev:
        h = int(hashlib.sha256(("devsplit:" + r["context_id"]).encode()).hexdigest()[:8], 16) % 100
        (dev_iter if h < 70 else fresh).append(r)
    return dev_iter, fresh


def clf_metrics(rows, probs, threshold=0.5):
    y = np.array([1 if r["is_good"] else 0 for r in rows]); p = (np.array(probs) >= threshold).astype(int)
    from sklearn.metrics import accuracy_score, f1_score, roc_auc_score
    res = {"n": len(rows), "acc": round(float(accuracy_score(y, p)), 4), "f1": round(float(f1_score(y, p, zero_division=0)), 4)}
    try: res["auc"] = round(float(roc_auc_score(y, probs)), 4)
    except Exception: res["auc"] = None
    wins = []; top1 = []
    by = defaultdict(lambda: {"g": [], "b": []})
    for r, s in zip(rows, probs): by[r["context_id"]]["g" if r["is_good"] else "b"].append(float(s))
    for cid, d in by.items():
        if not d["g"] or not d["b"]: continue
        wins.append(np.mean([[g > b for b in d["b"]] for g in d["g"]])); top1.append(float(max(d["g"]) > max(d["b"])))
    res["pairwise_acc"] = round(float(np.mean(wins)), 4) if wins else None
    res["pair_top1_acc"] = round(float(np.mean(top1)), 4) if top1 else None
    return res


class Model:
    def __init__(self, kind="tfidf_lr"):
        self.kind = kind
    def fit(self, rows, weights=None):
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.linear_model import LogisticRegression
        from sklearn.preprocessing import StandardScaler
        from sklearn.pipeline import make_pipeline
        from sklearn.neural_network import MLPClassifier
        y = np.array([1 if r["is_good"] else 0 for r in rows])
        self.vec = TfidfVectorizer(analyzer="char", ngram_range=(1, 4), min_df=2, max_features=20000, sublinear_tf=True)
        X = self.vec.fit_transform([r["dialogue_text"] for r in rows])
        if self.kind in ("tfidf_lr", "tfidf_rule_lr"):
            Xf = X
            if self.kind == "tfidf_rule_lr":
                F = np.array([[rule_score(r)] for r in rows], dtype=np.float32)
                self.f_mean = F.mean(0); self.f_std = F.std(0) + 1e-6
                from scipy.sparse import hstack, csr_matrix
                Xf = hstack([X, csr_matrix((F - self.f_mean) / self.f_std)]).tocsr()
            self.clf = LogisticRegression(max_iter=3000, C=2.0, class_weight="balanced")
            self.clf.fit(Xf, y, sample_weight=weights)
        elif self.kind == "feature_mlp":
            from sklearn.ensemble import HistGradientBoostingClassifier
            self.clf = HistGradientBoostingClassifier(max_iter=120, max_depth=4, random_state=42)
            self.clf.fit(self._feat(rows), y, sample_weight=weights)
        return self
    def _feat(self, rows):
        return np.array([[features(r)[k] for k in FEATURE_NAMES] for r in rows], dtype=np.float32)
    def predict_proba(self, rows):
        if self.kind in ("tfidf_lr", "tfidf_rule_lr"):
            from scipy.sparse import hstack, csr_matrix
            X = self.vec.transform([r["dialogue_text"] for r in rows])
            if self.kind == "tfidf_rule_lr":
                F = np.array([[rule_score(r)] for r in rows], dtype=np.float32)
                F = (F - self.f_mean) / self.f_std
                X = hstack([X, csr_matrix(F)]).tocsr()
            return self.clf.predict_proba(X)[:, 1]
        return self.clf.predict_proba(self._feat(rows))[:, 1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-cycles", type=int, default=3)
    args = ap.parse_args()
    data_dir = Path(args.data_dir); out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    tr = load_jsonl(data_dir / "train.jsonl"); dv = load_jsonl(data_dir / "dev.jsonl")
    dev_iter, fresh = split_dev(dv)
    print("train", len(tr), "dev_iter", len(dev_iter), "fresh_dev", len(fresh), flush=True)
    log = {"data_pipeline": {"train": len(tr), "dev": len(dv), "dev_iter": len(dev_iter), "fresh_dev": len(fresh),
                             "test_sealed_untouched": (data_dir / "test.jsonl").exists(),
                             "parse_failures": sum(1 for _ in open(data_dir / "parse_failures.jsonl", encoding="utf-8")) if (data_dir / "parse_failures.jsonl").exists() else 0},
           "cycles": [], "saturation_stopped": False}
    train_rows = list(tr); sample_w = None
    prev_fresh = None
    for cycle in range(args.max_cycles + 1):
        t0 = time.time(); cycle_rec = {"cycle": cycle, "train_n": len(train_rows)}
        models = {}
        for kind in ("feature_mlp", "tfidf_rule_lr"):
            m = Model(kind).fit(train_rows, sample_w)
            p_di = m.predict_proba(dev_iter); p_fr = m.predict_proba(fresh)
            models[kind] = {"dev_iter": clf_metrics(dev_iter, p_di), "fresh_dev": clf_metrics(fresh, p_fr),
                            "p_di": p_di, "p_fr": p_fr, "model": m}
        best_kind = max(models, key=lambda k: (models[k]["dev_iter"].get("pairwise_acc") or 0, models[k]["dev_iter"]["acc"]))
        bm = models[best_kind]
        cycle_rec["models"] = {k: {kk: vv for kk, vv in v.items() if kk not in ("p_di", "p_fr", "model")} for k, v in models.items()}
        cycle_rec["selected_model"] = best_kind; cycle_rec["selected_dev_iter"] = bm["dev_iter"]; cycle_rec["selected_fresh_dev"] = bm["fresh_dev"]
        cycle_rec["seconds"] = round(time.time() - t0, 1)
        log["cycles"].append(cycle_rec)
        print(f"cycle {cycle} {best_kind} dev_iter={bm['dev_iter']} fresh={bm['fresh_dev']}", flush=True)
        # extract failures + uncertain on dev_iter
        fail_good = []; fail_bad = []
        for r, p in zip(dev_iter, bm["p_di"]):
            pred = p >= 0.5
            if pred != bool(r["is_good"]):
                item = {"id": r["id"], "score": round(float(p), 4), "is_good": r["is_good"], "bad_style": r.get("bad_style"),
                        "scenario": r["context"].get("scenario"), "dialogue": r["dialogue"], "context": {"world": r["context"].get("world"), "event": r["context"].get("event")}}
                (fail_good if r["is_good"] else fail_bad).append(item)
        uncertain = sorted([(abs(float(p) - 0.5), r, float(p)) for r, p in zip(dev_iter, bm["p_di"])], key=lambda x: x[0])[:12]
        fcat = Counter()
        for i, r in enumerate(dev_iter):
            if (bm["p_di"][i] >= 0.5) != bool(r["is_good"]):
                fcat[r.get("bad_style") or ("good" if r["is_good"] else "bad")] += 1
        cycle_rec["failure_extraction"] = {"false_negatives_good": len(fail_good), "false_positives_bad": len(fail_bad),
                                           "failure_categories": dict(fcat), "uncertain_selected": len(uncertain)}
        (out / f"failures_cycle{cycle}.json").write_text(json.dumps({"model": best_kind, "false_negatives_good": sorted(fail_good, key=lambda x: x["score"])[:30],
                                                                     "false_positives_bad": sorted(fail_bad, key=lambda x: -x["score"])[:30]}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        # stop rule after cycle >=1 if fresh_dev improvement < 0.2pp over previous
        cur_fresh = bm["fresh_dev"]["acc"]
        if prev_fresh is not None and (cur_fresh - prev_fresh) < 0.002 and cycle >= 2:
            log["saturation_stopped"] = True; log["stop_reason"] = f"fresh_dev delta {round((cur_fresh - prev_fresh)*100, 2)}pp < 0.2pp at cycle {cycle}"
            break
        prev_fresh = cur_fresh
        if cycle == args.max_cycles: break
        # add hard negatives (false positives) and false negative good examples from dev_iter to training with weight 2.0 (active learning)
        hard = [(abs(float(p) - 0.5), r) for r, p in zip(dev_iter, bm["p_di"]) if (p >= 0.5) != bool(r["is_good"])]
        hard = [r for _, r in sorted(hard, key=lambda x: x[0])[:16]]
        # uncertain active examples with their dev labels (dev labels only, never test)
        add = [r for _, r, _ in uncertain[:8]] + hard
        seen = set(x["id"] for x in train_rows)
        new_rows = [r for r in add if r["id"] not in seen]
        if sample_w is None: sample_w = [1.0] * len(train_rows)
        train_rows = train_rows + new_rows; sample_w = sample_w + [2.0] * len(new_rows)
        # weight existing hard examples if already present
    (out / "iteration_log.json").write_text(json.dumps(log, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("AUTO_ITER_DONE", json.dumps({"cycles": len(log["cycles"]), "saturation_stopped": log["saturation_stopped"]}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()

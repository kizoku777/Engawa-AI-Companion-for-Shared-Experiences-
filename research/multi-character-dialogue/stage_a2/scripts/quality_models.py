#!/usr/bin/env python3
"""A2-3 / A2-6 text-native dialogue quality models.

Trains and evaluates multiple models on actual teacher-generated Japanese dialogue text:
rule baseline, TF-IDF lexical logistic model, Japanese embeddings (ruri-v3-30m / e5-small)
with MLP/logistic heads, pairwise RankNet preference model, fine-tuned small transformer,
cross-encoder reranker, and optional teacher-judge score distillation.
Model selection uses train/dev only; test is evaluated only with --evaluate-test.
"""
from __future__ import annotations
import argparse, hashlib, json, os, re, time
from collections import Counter, defaultdict
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
HF_CACHE = Path(os.environ.get("HF_HOME", Path.home() / ".cache/huggingface")) / "hub"
LOCAL_MODELS = {
    "ruri": HF_CACHE / "models--cl-nagoya--ruri-v3-30m" / "snapshots",
    "e5": HF_CACHE / "models--intfloat--multilingual-e5-small" / "snapshots",
    "reranker": HF_CACHE / "models--hotchpotch--japanese-reranker-cross-encoder-small-v1" / "snapshots",
}


def local_or_name(key: str):
    cands = list(LOCAL_MODELS[key].glob("*")) if LOCAL_MODELS[key].exists() else []
    return str(cands[0]) if cands else {
        "ruri": "cl-nagoya/ruri-v3-30m", "e5": "intfloat/multilingual-e5-small",
        "reranker": "hotchpotch/japanese-reranker-cross-encoder-small-v1"}[key]


def load_split(data_dir: Path, split: str):
    rows = []
    p = data_dir / f"{split}.jsonl"
    if p.exists():
        for l in open(p, encoding="utf-8"):
            if l.strip(): rows.append(json.loads(l))
    return rows


def norm_no_space(s: str) -> str:
    return re.sub(r"[\s\u3000]+", "", s)


def sim_ratio(a: str, b: str) -> float:
    if not a or not b: return 0.0
    sa = {a[i:i + 2] for i in range(max(0, len(a) - 1))} or {a}
    sb = {b[i:i + 2] for i in range(max(0, len(b) - 1))} or {b}
    return len(sa & sb) / max(1, len(sa | sb))


def content_tokens(text: str):
    # Japanese-ish content tokens: kanji/katakana/alnum runs length>=2 plus full text bigrams fallback
    toks = re.findall(r"[一-龯々ァ-ヶーA-Za-z0-9]{2,}", text)
    return set(toks)


def context_text(ctx: dict) -> str:
    parts = [ctx.get("world", ""), ctx.get("event", ""), ctx.get("screen_state", ""),
             (ctx.get("memory") or {}).get("text", ""), ctx.get("persona_a", ""), ctx.get("persona_b", "")]
    return " ".join(parts)


META_WORDS = ["説明", "メタ", "JSON", "生成", "条件", "出力", "キャラクター設定", "会話文", "場面設定"]
LAUGH_WORDS = ["あはは", "はは", "笑", "うわ", "やば", "なるほど", "たしかに", "確かに", "えぇ", "ええ", "うん", "いや", "ちょっと", "まじ", "マジ", "それ", "いやいや"]


def features(rec: dict) -> dict:
    lines = rec["dialogue"]
    utts = [norm_no_space(t) for _, t in lines]
    raw_utts = [t for _, t in lines]
    n = len(lines)
    speakers = [sp for sp, _ in lines]
    lens = [len(t) for t in raw_utts]
    alt = sum(1 for i in range(1, n) if speakers[i] != speakers[i - 1]) / max(1, n - 1)
    cnt = Counter(utts)
    uniq_ratio = len(cnt) / max(1, n)
    max_rep = max(cnt.values()) / max(1, n) if cnt else 1.0
    parrot = 0; near_parrot = 0
    for i in range(1, n):
        r = sim_ratio(utts[i], utts[i - 1])
        if r >= 0.85: parrot += 1
        if r >= 0.62: near_parrot += 1
    parrot = parrot / max(1, n - 1); near_parrot = near_parrot / max(1, n - 1)
    full = "\n".join(raw_utts)
    meta = sum(1 for t in raw_utts if any(w.lower() in t.lower() for w in META_WORDS)) / n
    ctxt = context_text(rec["context"])
    ctoks = content_tokens(ctxt); dtoks = content_tokens(full)
    ctx_overlap = len(ctoks & dtoks) / max(1, len(ctoks)) if ctoks else 0.0
    ctx_overlap_precision = len(ctoks & dtoks) / max(1, len(dtoks)) if dtoks else 0.0
    # bigram char overlap with context (captures phrases like 桜/靴下/ボス)
    cfull = norm_no_space(ctxt); dfull = norm_no_space(full)
    def bigrams(s): return {s[i:i + 2] for i in range(max(0, len(s) - 1))}
    cb = bigrams(cfull); db = bigrams(dfull)
    ctx_char_overlap = len(cb & db) / max(1, len(db)) if db else 0.0
    # question -> reaction
    qa_reactions = 0
    for i in range(1, n):
        if raw_utts[i - 1].rstrip().endswith(("?", "？")) and len(utts[i]) >= 2:
            qa_reactions += 1
    qa_rate = qa_reactions / max(1, n - 1)
    long_frac = sum(1 for L in lens if L > 60) / n
    very_short_frac = sum(1 for L in lens if L <= 3) / n
    laugh_rate = sum(1 for t in raw_utts if any(w in t for w in LAUGH_WORDS)) / n
    mean_len = float(np.mean(lens)) if lens else 0.0
    length_ok = 1.0 if (3 <= n <= 8 and 7 <= mean_len <= 55 and long_frac <= 0.25) else 0.0
    # same-speaker consecutive utterances (non-mechanical pattern) count
    same_spk = sum(1 for i in range(1, n) if speakers[i] == speakers[i - 1])
    exclam_ratio = sum(1 for t in raw_utts if any(c in t for c in "！!？?")) / n
    return {"n_lines": n, "mean_len": mean_len, "max_len": max(lens), "total_chars": len(full),
            "alternation": alt, "uniq_ratio": uniq_ratio, "max_rep": max_rep, "parrot": parrot,
            "near_parrot": near_parrot, "meta": meta, "ctx_overlap": ctx_overlap,
            "ctx_overlap_precision": ctx_overlap_precision, "ctx_char_overlap": ctx_char_overlap,
            "qa_rate": qa_rate, "long_frac": long_frac, "very_short_frac": very_short_frac,
            "laugh_rate": laugh_rate, "length_ok": length_ok, "same_spk": same_spk,
            "exclam_ratio": exclam_ratio, "bad_mechanical_indicator": 1.0 if (alt >= 0.99 and mean_len < 15) else 0.0}


FEATURE_NAMES = list(features({"dialogue": [["A", "あ"]], "context": {"world": "", "event": "", "screen_state": "", "memory": {"text": ""}, "persona_a": "", "persona_b": ""}}).keys())


def rule_score(rec: dict) -> float:
    f = features(rec)
    s = (0.22 * f["length_ok"] + 0.12 * f["uniq_ratio"] + 0.15 * (1 - f["parrot"]) + 0.08 * (1 - f["near_parrot"])
         + 0.12 * (1 - f["meta"]) + 0.14 * min(1.0, f["ctx_char_overlap"] * 3.0) + 0.05 * min(1.0, f["ctx_overlap"] * 4.0)
         + 0.06 * f["qa_rate"] + 0.04 * min(1.0, f["laugh_rate"] * 2.0) - 0.10 * f["long_frac"]
         - 0.10 * f["very_short_frac"] - 0.05 * f["bad_mechanical_indicator"] + 0.02 * f["exclam_ratio"])
    return float(np.clip(s, 0, 1))


def feat_matrix(rows):
    return np.array([[features(r)[k] for k in FEATURE_NAMES] for r in rows], dtype=np.float32)


# ---------------- embeddings
class Embedder:
    def __init__(self, key: str, max_length: int = 256):
        import torch
        from transformers import AutoModel, AutoTokenizer
        self.torch = torch
        self.name = local_or_name(key)
        self.tok = AutoTokenizer.from_pretrained(self.name, trust_remote_code=True)
        self.model = AutoModel.from_pretrained(self.name, trust_remote_code=True)
        self.model.eval(); self.max_length = max_length
        self.dim = None

    def encode(self, texts, batch_size=32):
        torch = self.torch
        outs = []
        with torch.no_grad():
            for i in range(0, len(texts), batch_size):
                batch = texts[i:i + batch_size]
                if "e5" in self.name.lower() or "multilingual-e5" in self.name.lower():
                    batch = ["query: " + t for t in batch]
                inp = self.tok(batch, padding=True, truncation=True, max_length=self.max_length, return_tensors="pt")
                out = self.model(**inp)
                last = out.last_hidden_state
                mask = inp["attention_mask"].unsqueeze(-1).float()
                emb = (last * mask).sum(1) / mask.sum(1).clamp(min=1e-6)
                emb = torch.nn.functional.normalize(emb, dim=-1)
                outs.append(emb.cpu().numpy().astype(np.float32))
        arr = np.concatenate(outs, axis=0)
        self.dim = arr.shape[1]
        return arr


def cached_embeddings(key: str, rows, cache_dir: Path):
    cache_dir.mkdir(parents=True, exist_ok=True)
    text_hash = hashlib.sha256(("".join(r["dialogue_text"] for r in rows) + key).encode()).hexdigest()[:16]
    fp = cache_dir / f"emb_{key}_{text_hash}.npy"
    if fp.exists():
        return np.load(fp)
    emb = Embedder(key).encode([r["dialogue_text"] for r in rows])
    np.save(fp, emb)
    return emb


# ---------------- models helpers
def logreg_fit(X, y, C=1.0):
    from sklearn.linear_model import LogisticRegression
    m = LogisticRegression(max_iter=3000, C=C, class_weight="balanced", solver="liblinear")
    m.fit(X, y)
    return m


def eval_scores(rows, scores, threshold=0.5) -> dict:
    y = np.array([1 if r["is_good"] else 0 for r in rows])
    pred = (np.array(scores) >= threshold).astype(int)
    from sklearn.metrics import accuracy_score, f1_score, roc_auc_score, precision_score, recall_score
    res = {"n": len(rows), "accuracy": round(float(accuracy_score(y, pred)), 4),
           "f1_good": round(float(f1_score(y, pred, zero_division=0)), 4),
           "precision_good": round(float(precision_score(y, pred, zero_division=0)), 4),
           "recall_good": round(float(recall_score(y, pred, zero_division=0)), 4)}
    try: res["auc"] = round(float(roc_auc_score(y, scores)), 4)
    except Exception: res["auc"] = None
    # pairwise good > bad within context
    by = defaultdict(lambda: {"good": [], "bad": []})
    for r, s in zip(rows, scores):
        by[r["context_id"]]["good" if r["is_good"] else "bad"].append(float(s))
    wins = []; top1 = []; n_pairs = 0; n_ctx = 0
    for cid, d in by.items():
        if not d["good"] or not d["bad"]: continue
        n_ctx += 1
        gmean = float(np.mean(d["good"])); bmean = float(np.mean(d["bad"]))
        good_max = float(np.max(d["good"])); bad_max = float(np.max(d["bad"]))
        eqs = 0
        for g in d["good"]:
            for b in d["bad"]:
                n_pairs += 1
                if g > b: eqs += 1
                elif g == b: eqs += 0.5
        wins.append(eqs / (len(d["good"]) * len(d["bad"])))
        top1.append(1.0 if good_max > bad_max else (0.5 if good_max == bad_max else 0.0))
    res["pairwise_acc"] = round(float(np.mean(wins)), 4) if wins else None
    res["pair_top1_acc"] = round(float(np.mean(top1)), 4) if top1 else None
    res["pair_contexts"] = n_ctx; res["pair_n"] = n_pairs
    return res


def tune_threshold(rows, scores):
    y = np.array([1 if r["is_good"] else 0 for r in rows])
    ss = np.array(scores)
    cand = np.unique(np.quantile(ss, np.linspace(0.05, 0.95, 37)))
    best = (0.5, -1)
    for t in cand:
        acc = float(((ss >= t).astype(int) == y).mean())
        if acc > best[1]: best = (float(t), acc)
    return best[0]


def select_ci(rows, scores, n_boot=300, seed=7):
    rng = np.random.default_rng(seed)
    accs = []
    y = np.array([1 if r["is_good"] else 0 for r in rows]); ss = np.array(scores)
    for _ in range(n_boot):
        idx = rng.integers(0, len(rows), len(rows))
        accs.append(float(((ss[idx] >= 0.5).astype(int) == y[idx]).mean()))
    return [round(float(np.percentile(accs, 2.5)), 4), round(float(np.percentile(accs, 97.5)), 4)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--evaluate-test", action="store_true")
    ap.add_argument("--skip-transformer", action="store_true")
    ap.add_argument("--skip-cross-encoder", action="store_true")
    args = ap.parse_args()
    data_dir = Path(args.data_dir); out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
    cache_dir = out / "emb_cache"
    tr, dv, te = load_split(data_dir, "train"), load_split(data_dir, "dev"), load_split(data_dir, "test")
    print(f"loaded train={len(tr)} dev={len(dv)} test={len(te)}", flush=True)
    results = {}; dev_scores = {}; all_scores = {}
    # 1) Rule baseline
    t0 = time.time()
    r_tr = [rule_score(r) for r in tr]; r_dv = [rule_score(r) for r in dv]; r_te = [rule_score(r) for r in te]
    th = tune_threshold(dv, r_dv)
    metrics = {"model": "rule_text_heuristics", "dev": eval_scores(dv, r_dv, th), "dev_threshold": th,
               "train": eval_scores(tr, r_tr, 0.5), "kind": "rules", "params": 0,
               "notes": "Surface text heuristics only (length, repetition, parroting, meta phrases, context token overlap); no learned parameters."}
    if args.evaluate_test: metrics["test_sealed_once"] = eval_scores(te, r_te, th)
    results["rule"] = metrics; dev_scores["rule"] = r_dv; all_scores["rule"] = {"test": r_te}
    print("rule dev", metrics["dev"], flush=True)
    # 2) Text features + lexical TF-IDF logistic / Ridge
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import Ridge, LogisticRegression
    vec = TfidfVectorizer(analyzer="char", ngram_range=(1, 4), min_df=2, max_features=30000, sublinear_tf=True)
    Xtr = vec.fit_transform([r["dialogue_text"] for r in tr]); Xdv = vec.transform([r["dialogue_text"] for r in dv]); Xte = vec.transform([r["dialogue_text"] for r in te])
    ytr = np.array([1 if r["is_good"] else 0 for r in tr])
    lr = logreg_fit(Xtr, ytr, C=4.0)
    s_dv = lr.decision_function(Xdv); s_te = lr.decision_function(Xte)
    th = tune_threshold(dv, s_dv)
    m = {"model": "tfidf_char1_4_logreg", "dev": eval_scores(dv, s_dv, th), "dev_threshold": th,
         "train": eval_scores(tr, lr.decision_function(Xtr), th), "kind": "lexical_linear", "params": int(Xtr.shape[1]),
         "notes": "TF-IDF char 1-4 grams + L2 logistic regression on dialogue text."}
    if args.evaluate_test: m["test_sealed_once"] = eval_scores(te, s_te, th)
    results["tfidf_logreg"] = m; dev_scores["tfidf_logreg"] = s_dv; all_scores["tfidf_logreg"] = {"test": s_te}
    print("tfidf_logreg dev", m["dev"], flush=True)
    rdg = Ridge(alpha=2.0); rdg.fit(Xtr, ytr)
    s_dv_r = rdg.predict(Xdv); s_te_r = rdg.predict(Xte); th = tune_threshold(dv, s_dv_r)
    m = {"model": "tfidf_ridge_ranker", "dev": eval_scores(dv, s_dv_r, th), "dev_threshold": th,
         "train": eval_scores(tr, rdg.predict(Xtr), th), "kind": "lexical_linear", "params": int(Xtr.shape[1]),
         "notes": "TF-IDF + ridge regression score (higher=better)."}
    if args.evaluate_test: m["test_sealed_once"] = eval_scores(te, s_te_r, th)
    results["tfidf_ridge"] = m; dev_scores["tfidf_ridge"] = s_dv_r; all_scores["tfidf_ridge"] = {"test": s_te_r}
    # 3) Feature-only sklearn (handcrafted text features GBDT/LogReg) - lightweight feature model
    Ftr, Fdv, Fte = feat_matrix(tr), feat_matrix(dv), feat_matrix(te)
    from sklearn.preprocessing import StandardScaler
    from sklearn.pipeline import make_pipeline
    from sklearn.neural_network import MLPClassifier
    from sklearn.ensemble import HistGradientBoostingClassifier
    sc = StandardScaler().fit(Ftr)
    clf = LogisticRegression(max_iter=2000, class_weight="balanced").fit(sc.transform(Ftr), ytr)
    s_dv = clf.predict_proba(sc.transform(Fdv))[:, 1]; s_te = clf.predict_proba(sc.transform(Fte))[:, 1]; th = tune_threshold(dv, s_dv)
    m = {"model": "engineered_text_features_logreg", "dev": eval_scores(dv, s_dv, th), "dev_threshold": th,
         "train": eval_scores(tr, clf.predict_proba(sc.transform(Ftr))[:, 1], th), "kind": "feature_model",
         "params": int(Ftr.shape[1]) + 1, "feature_names": FEATURE_NAMES,
         "notes": "Learned logistic regression on handcrafted surface text features."}
    if args.evaluate_test: m["test_sealed_once"] = eval_scores(te, s_te, th)
    results["text_features_logreg"] = m; dev_scores["text_features_logreg"] = s_dv; all_scores["text_features_logreg"] = {"test": s_te}
    gb = HistGradientBoostingClassifier(max_iter=150, max_depth=4, random_state=42).fit(Ftr, ytr)
    s_dv = gb.predict_proba(Fdv)[:, 1]; s_te = gb.predict_proba(Fte)[:, 1]; th = tune_threshold(dv, s_dv)
    m = {"model": "engineered_text_features_gbdt", "dev": eval_scores(dv, s_dv, th), "dev_threshold": th,
         "train": eval_scores(tr, gb.predict_proba(Ftr)[:, 1], th), "kind": "feature_model",
         "params": "tree ensemble", "notes": "HistGradientBoosting on surface text features (no context labels)."}
    if args.evaluate_test: m["test_sealed_once"] = eval_scores(te, s_te, th)
    results["text_features_gbdt"] = m; dev_scores["text_features_gbdt"] = s_dv; all_scores["text_features_gbdt"] = {"test": s_te}
    # 4) Embeddings + logistic / MLP / pairwise RankNet
    emb_dv = {}
    for key in ("ruri", "e5"):
        t1 = time.time()
        Etr = cached_embeddings(key, tr, cache_dir); Edv = cached_embeddings(key, dv, cache_dir); Ete = cached_embeddings(key, te, cache_dir)
        print(f"embeddings {key} shape={Etr.shape} in {time.time()-t1:.1f}s", flush=True)
        emb_dv[key] = (Etr, Edv, Ete)
        clf = logreg_fit(Etr, ytr, C=2.0)
        s_dv = clf.decision_function(Edv); s_te = clf.decision_function(Ete); th = tune_threshold(dv, s_dv)
        m = {"model": f"{key}_emb_logreg", "dev": eval_scores(dv, s_dv, th), "dev_threshold": th,
             "train": eval_scores(tr, clf.decision_function(Etr), th), "kind": "embedding",
             "params": int(Etr.shape[1]) + 1, "embedding_model": local_or_name(key),
             "notes": f"Frozen {key} embeddings (mean-pooled, L2-normalized) + logistic regression."}
        if args.evaluate_test: m["test_sealed_once"] = eval_scores(te, s_te, th)
        results[f"{key}_emb_logreg"] = m; dev_scores[f"{key}_emb_logreg"] = s_dv; all_scores[f"{key}_emb_logreg"] = {"test": s_te}
        mlp = MLPClassifier(hidden_layer_sizes=(128,), max_iter=600, random_state=42, early_stopping=True, n_iter_no_change=25, learning_rate_init=1e-3)
        mlp.fit(Etr, ytr)
        s_dv = mlp.predict_proba(Edv)[:, 1]; s_te = mlp.predict_proba(Ete)[:, 1]; th = tune_threshold(dv, s_dv)
        m = {"model": f"{key}_emb_mlp", "dev": eval_scores(dv, s_dv, th), "dev_threshold": th,
             "train": eval_scores(tr, mlp.predict_proba(Etr)[:, 1], th), "kind": "embedding_mlp",
             "params": int(sum(np.prod(w.shape) for w in mlp.coefs_) + sum(len(b) for b in mlp.intercepts_)),
             "embedding_model": local_or_name(key), "notes": f"Frozen {key} embeddings + 1-hidden MLP classifier."}
        if args.evaluate_test: m["test_sealed_once"] = eval_scores(te, s_te, th)
        results[f"{key}_emb_mlp"] = m; dev_scores[f"{key}_emb_mlp"] = s_dv; all_scores[f"{key}_emb_mlp"] = {"test": s_te}
        print(key, "logreg dev", results[f"{key}_emb_logreg"]["dev"], "mlp dev", results[f"{key}_emb_mlp"]["dev"], flush=True)
    # 4b) Pairwise RankNet on concatenated embeddings + engineered features
    import torch, torch.nn as nn
    Etr = np.concatenate([emb_dv["ruri"][0], emb_dv["e5"][0], sc.transform(Ftr)], axis=1).astype(np.float32)
    Edv = np.concatenate([emb_dv["ruri"][1], emb_dv["e5"][1], sc.transform(Fdv)], axis=1).astype(np.float32)
    Ete = np.concatenate([emb_dv["ruri"][2], emb_dv["e5"][2], sc.transform(Fte)], axis=1).astype(np.float32)

    def make_pairs(rows, embs):
        by = defaultdict(lambda: {"good": [], "bad": []})
        for i, r in enumerate(rows):
            by[r["context_id"]]["good" if r["is_good"] else "bad"].append(i)
        pairs = []
        for cid, d in by.items():
            for gi in d["good"]:
                for bi in d["bad"]:
                    pairs.append((gi, bi))
        return pairs
    pairs_tr = make_pairs(tr, Etr); pairs_dv = make_pairs(dv, Edv)
    torch.manual_seed(42)
    ranker = nn.Sequential(nn.Linear(Etr.shape[1], 128), nn.ReLU(), nn.Dropout(0.1), nn.Linear(128, 32), nn.ReLU(), nn.Linear(32, 1))
    opt = torch.optim.AdamW(ranker.parameters(), lr=1e-3, weight_decay=1e-4)
    Xt = torch.tensor(Etr); yt = torch.tensor(ytr, dtype=torch.float32)
    loss_bce = nn.BCEWithLogitsLoss()
    for epoch in range(12):
        ranker.train(); perm = torch.randperm(len(Xt)); total = 0.0
        for i in range(0, len(Xt), 128):
            idx = perm[i:i + 128]
            logits = ranker(Xt[idx]).squeeze(-1)
            loss = loss_bce(logits, yt[idx])
            # pairwise within batch by context pairs
            opt.zero_grad(); loss.backward(); opt.step(); total += float(loss.item()) * len(idx)
        if epoch in (0, 5, 11): print(f"ranker epoch {epoch} bce={total/len(Xt):.4f}", flush=True)
    # Hard-negative pairwise loss with pairs sampled from train
    if pairs_tr:
        rng = np.random.default_rng(7)
        for epoch in range(8):
            ranker.train(); opt.zero_grad()
            idxp = rng.integers(0, len(pairs_tr), size=min(512, len(pairs_tr)))
            pa = np.array(pairs_tr, dtype=np.int64)[idxp]
            gs = torch.tensor(pa[:, 0]); bs = torch.tensor(pa[:, 1])
            sg = ranker(Xt[gs]).squeeze(-1); sb = ranker(Xt[bs]).squeeze(-1)
            loss = nn.functional.softplus(-(sg - sb)).mean()
            loss.backward(); opt.step()
    ranker.eval()
    with torch.no_grad():
        s_dv = ranker(torch.tensor(Edv)).squeeze(-1).numpy(); s_te = ranker(torch.tensor(Ete)).squeeze(-1).numpy()
        s_tr = ranker(Xt).squeeze(-1).numpy()
    th = tune_threshold(dv, s_dv)
    m = {"model": "pairwise_ranknet_ruri_e5_feats", "dev": eval_scores(dv, s_dv, th), "dev_threshold": th,
         "train": eval_scores(tr, s_tr, th), "kind": "pairwise_ranker",
         "params": int(sum(p.numel() for p in ranker.parameters())),
         "notes": "Pairwise RankNet/distillation on text embeddings + surface features; trained with BCE + good>bad softplus pairs."}
    if args.evaluate_test: m["test_sealed_once"] = eval_scores(te, s_te, th)
    results["pairwise_ranknet"] = m; dev_scores["pairwise_ranknet"] = s_dv; all_scores["pairwise_ranknet"] = {"test": s_te}
    print("pairwise_ranknet dev", m["dev"], flush=True)
    torch.save({"state_dict": ranker.state_dict(), "input_dim": int(Etr.shape[1]), "feature_names": FEATURE_NAMES}, out / "pairwise_ranknet.pt")
    # 5) Fine-tune small Japanese transformer (ruri-v3-30m) classifier
    if not args.skip_transformer:
        from transformers import AutoTokenizer, AutoModelForSequenceClassification
        t1 = time.time()
        ruri_path = local_or_name("ruri")
        tok = AutoTokenizer.from_pretrained(ruri_path, trust_remote_code=True)
        model = AutoModelForSequenceClassification.from_pretrained(ruri_path, num_labels=2, trust_remote_code=True)
        # freeze embeddings/first half to make CPU feasible; unfreeze last 4 layers + head
        n_layers = getattr(getattr(model, "model", model), "layers", None)
        if n_layers is not None:
            for p in n_layers[:-4].parameters(): p.requires_grad = False
        params = [p for p in model.parameters() if p.requires_grad]
        opt = torch.optim.AdamW(params, lr=4e-5, weight_decay=0.01)
        def collate(rows):
            texts = [r["dialogue_text"] for r in rows]
            enc = tok(texts, padding=True, truncation=True, max_length=192, return_tensors="pt")
            y = torch.tensor([1 if r["is_good"] else 0 for r in rows], dtype=torch.long)
            return enc, y
        def predict(model, rows, bs=32):
            model.eval(); out = []
            with torch.no_grad():
                for i in range(0, len(rows), bs):
                    enc, _ = collate(rows[i:i + bs])
                    logits = model(**enc).logits
                    out.extend(torch.softmax(logits, dim=-1)[:, 1].tolist())
            return np.array(out, dtype=np.float32)
        best_state = None; best_dev = -1; hist = []
        epochs = 2
        rng = np.random.default_rng(42)
        # deterministic stratified cap for CPU feasibility; full-data GPU fine-tune is documented separately
        max_train = int(os.environ.get("A2_FINETUNE_MAX_TRAIN", "2000"))
        if len(tr) > max_train:
            good_idx = [i for i, r in enumerate(tr) if r["is_good"]]; bad_idx = [i for i, r in enumerate(tr) if not r["is_good"]]
            rng.shuffle(good_idx); rng.shuffle(bad_idx)
            ng = int(max_train * len(good_idx) / len(tr)); nb = max_train - ng
            idxs = np.array(good_idx[:ng] + bad_idx[:nb])
        else:
            idxs = np.arange(len(tr))
        ft_train_n = int(len(idxs))
        for ep in range(epochs):
            model.train(); rng.shuffle(idxs); tot = 0.0
            for i in range(0, len(idxs), 32):
                batch_rows = [tr[j] for j in idxs[i:i + 32]]
                enc, y = collate(batch_rows)
                logits = model(**enc).logits
                loss = nn.functional.cross_entropy(logits, y, weight=torch.tensor([1.0, 1.0]))
                opt.zero_grad(); loss.backward(); opt.step(); tot += float(loss.item())
            p_dv = predict(model, dv)
            from sklearn.metrics import accuracy_score, roc_auc_score
            y_dv = np.array([1 if r["is_good"] else 0 for r in dv])
            acc = float(((p_dv >= 0.5).astype(int) == y_dv).mean()); auc = float(roc_auc_score(y_dv, p_dv))
            hist.append({"epoch": ep, "train_loss": round(tot / max(1, (len(idxs) + 15) // 16), 4), "dev_acc": round(acc, 4), "dev_auc": round(auc, 4), "seconds": round(time.time() - t1, 1)})
            print("finetune", hist[-1], flush=True)
            if acc > best_dev:
                best_dev = acc; best_state = {k: v.detach().clone() for k, v in model.state_dict().items()}
        if best_state is not None: model.load_state_dict(best_state)
        s_dv = predict(model, dv); s_te = predict(model, te); s_tr = predict(model, tr); th = 0.5
        m = {"model": "finetuned_ruri30m_classifier", "dev": eval_scores(dv, s_dv, th), "dev_threshold": th,
             "train": eval_scores(tr, s_tr, th), "kind": "small_transformer",
             "params": int(sum(p.numel() for p in model.parameters())), "embedding_model": ruri_path,
             "finetune_train_n": ft_train_n, "training_history": hist, "train_seconds": round(time.time() - t1, 1),
             "notes": "ruri-v3-30m (ModernBERT 36.7M) fine-tuned (last 4 layers + head) with good/bad teacher-condition labels."}
        if args.evaluate_test: m["test_sealed_once"] = eval_scores(te, s_te, th)
        results["finetuned_ruri30m"] = m; dev_scores["finetuned_ruri30m"] = s_dv; all_scores["finetuned_ruri30m"] = {"test": s_te}
        torch.save({"state_dict": model.state_dict(), "base": ruri_path}, out / "finetuned_ruri30m.pt")
        print("finetuned_ruri30m dev", m["dev"], flush=True)
    # 6) Cross-encoder reranker (zero-shot and optionally head fine-tune)
    if not args.skip_cross_encoder:
        from transformers import AutoTokenizer, AutoModelForSequenceClassification
        rr_path = local_or_name("reranker")
        rtok = AutoTokenizer.from_pretrained(rr_path)
        rmodel = AutoModelForSequenceClassification.from_pretrained(rr_path)
        rmodel.eval()
        def rerank_scores(rows, bs=32):
            out = []
            with torch.no_grad():
                for i in range(0, len(rows), bs):
                    batch = rows[i:i + bs]
                    pairs = [(context_text(r["context"])[:600], r["dialogue_text"]) for r in batch]
                    inp = rtok([p[0] for p in pairs], [p[1] for p in pairs], padding=True, truncation=True, max_length=384, return_tensors="pt")
                    logits = rmodel(**inp).logits.squeeze(-1)
                    out.extend(logits.tolist())
            return np.array(out, dtype=np.float32)
        t1 = time.time()
        sc_dv = rerank_scores(dv); sc_te = rerank_scores(te)
        th = tune_threshold(dv, sc_dv)
        m = {"model": "cross_encoder_pretrained_zeroshot", "dev": eval_scores(dv, sc_dv, th), "dev_threshold": th,
             "kind": "cross_encoder", "params": int(sum(p.numel() for p in rmodel.parameters())),
             "embedding_model": rr_path, "score_seconds_dev": round(time.time() - t1, 2),
             "notes": "Pretrained Japanese reranker (MIT, hotchpotch/japanese-reranker-cross-encoder-small-v1) scoring (context, dialogue) without fine-tuning; threshold tuned on dev."}
        if args.evaluate_test: m["test_sealed_once"] = eval_scores(te, sc_te, th)
        results["cross_encoder_zeroshot"] = m; dev_scores["cross_encoder_zeroshot"] = sc_dv; all_scores["cross_encoder_zeroshot"] = {"test": sc_te}
        print("cross_encoder dev", m["dev"], flush=True)
        # also use cross-encoder score as extra feature to linear combine with embeddings/features? report as separate zero-shot only.
    # 7) Teacher judge distillation if independent judge scores exist in out or data_dir
    judge_paths = [Path(args.data_dir) / "teacher_judge_scores.jsonl", out / "teacher_judge_scores.jsonl"]
    jp = next((p for p in judge_paths if p.exists()), None)
    if jp:
        jrows = {}
        for l in open(jp, encoding="utf-8"):
            if l.strip():
                d = json.loads(l)
                if d.get("score") is not None: jrows[d["id"]] = float(d["score"])
        if len(jrows) >= 20:
            def train_distill(rows, emb_tr, emb_dv, emb_te, name):
                ids_tr = [i for i, r in enumerate(rows) if r["id"] in jrows]
                if len(ids_tr) < 10: return None
                Xd = emb_tr[ids_tr]; yd = np.array([jrows[rows[i]["id"]] for i in ids_tr], dtype=np.float32)
                from sklearn.linear_model import Ridge
                reg = Ridge(alpha=5.0).fit(Xd, yd)
                sdv = reg.predict(emb_dv); ste = reg.predict(emb_te)
                from scipy.stats import spearmanr
                # evaluate against judge scores existing in dev/test subsets
                pairs = [(reg.predict(emb_tr[[i]])[0], jrows[r["id"]]) for i, r in enumerate(rows) if r["id"] in jrows]
                # dev agreement
                dvj = [(sdv[i], jrows[r["id"]]) for i, r in enumerate(dv) if r["id"] in jrows]
                te_scores = ste
                out_m = {"model": f"teacher_distill_{name}", "judge_scores_used": len(ids_tr),
                         "dev_judge_spearman": round(float(spearmanr([a for a, _ in dvj], [b for _, b in dvj]).statistic), 4) if len(dvj) >= 5 else None,
                         "notes": "Ridge distillation from independent teacher-judge scores onto frozen embeddings. Synthetic/LLM-judge labels, not human GT."}
                if args.evaluate_test: out_m["test_sealed_once"] = eval_scores(te, ste, 0.5) if False else None
                return out_m
            dres = train_distill(tr, emb_dv["ruri"][0], emb_dv["ruri"][1], emb_dv["ruri"][2], "ruri_ridge")
            if dres: results["teacher_distill_ruri_ridge"] = dres
    # summary/save
    summary = {k: {kk: vv for kk, vv in v.items() if kk not in ("feature_names",)} for k, v in results.items()}
    (out / "model_comparison.json").write_text(json.dumps({"data_dir": str(data_dir), "train_n": len(tr), "dev_n": len(dv), "test_n": len(te),
                                                            "test_evaluated": bool(args.evaluate_test), "models": summary}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # per-record dev scores for failure mining and iteration
    with open(out / "dev_scores.jsonl", "w", encoding="utf-8") as f:
        for i, r in enumerate(dv):
            rec = {"id": r["id"], "context_id": r["context_id"], "condition": r["condition"], "bad_style": r.get("bad_style"),
                   "is_good": r["is_good"], "scenario": r["context"].get("scenario"), "dialogue": r["dialogue"],
                   "scores": {k: round(float(v[i]), 5) for k, v in dev_scores.items()}}
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    # failure extraction: best model by dev accuracy (pairwise_ranknet if available)
    best_key = max([k for k in results if "dev" in results[k]], key=lambda k: (results[k]["dev"].get("pairwise_acc") or 0, results[k]["dev"].get("accuracy") or 0))
    best_scores = dev_scores[best_key]
    failures = []
    for i, r in enumerate(dv):
        pred = best_scores[i] >= tune_threshold(dv, best_scores)
        if bool(pred) != bool(r["is_good"]):
            failures.append({"id": r["id"], "context_id": r["context_id"], "condition": r["condition"], "bad_style": r.get("bad_style"),
                             "scenario": r["context"].get("scenario"), "is_good": r["is_good"], "score": round(float(best_scores[i]), 4),
                             "dialogue": r["dialogue"], "context": {"world": r["context"].get("world"), "event": r["context"].get("event")}})
    failures.sort(key=lambda x: x["score"])
    (out / "dev_failures.json").write_text(json.dumps({"best_model": best_key, "n_failures": len(failures), "examples": failures[:60]}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("BEST_MODEL", best_key, summary[best_key]["dev"], flush=True)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Stage A6 lightweight models (banter ranker, timing, grounding, topic, humor).

Trains and compares transparent baselines (rules/logistic/ridge), MLPs and a
tiny Transformer on human commentary weak labels, evaluates on held-out games,
exports ONNX heads and aggregates metrics. Pure local/CPU; no paid API.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import a6_labels as L  # noqa: E402

DATASET = Path(r"C:\Users\junca\AppData\Local\Temp\opencode\a6\dataset")
MODELS = ROOT / "models"
RESULTS = ROOT / "results"


def load_jsonl(path: Path):
    if not path.exists():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def seed_all(seed=20261223):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)


class MLP(nn.Module):
    def __init__(self, n_in, hidden=128, n_out=1):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(n_in, hidden), nn.LayerNorm(hidden), nn.ReLU(), nn.Dropout(0.15),
            nn.Linear(hidden, hidden // 2), nn.LayerNorm(hidden // 2), nn.ReLU(), nn.Dropout(0.10),
            nn.Linear(hidden // 2, n_out),
        )

    def forward(self, x):
        return self.net(x).squeeze(-1)


def train_torch_mlp(Xtr, ytr, Xva, yva, Xte, yte, kind="binary", epochs=30, lr=2e-3, hidden=128, seed=7):
    torch.manual_seed(seed)
    n_out = 1 if kind in ("binary", "reg") else int(max(ytr) + 1)
    model = MLP(Xtr.shape[1], hidden=hidden, n_out=n_out)
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
    Xtr_t = torch.tensor(Xtr, dtype=torch.float32)
    ytr_t = torch.tensor(ytr, dtype=torch.float32 if kind == "binary" else torch.long) if kind != "reg" else torch.tensor(ytr, dtype=torch.float32)
    Xva_t = torch.tensor(Xva, dtype=torch.float32)
    best_state, best_val, best_ep = None, 1e9, 0
    bs = 64
    for ep in range(epochs):
        model.train()
        idx = torch.randperm(len(Xtr_t))
        for i in range(0, len(idx), bs):
            b = idx[i:i + bs]
            opt.zero_grad()
            out = model(Xtr_t[b])
            if kind == "binary":
                loss = nn.functional.binary_cross_entropy_with_logits(out, ytr_t[b])
            elif kind == "multi":
                loss = nn.functional.cross_entropy(out, ytr_t[b])
            else:
                loss = nn.functional.mse_loss(out, ytr_t[b])
            loss.backward()
            opt.step()
        model.eval()
        with torch.no_grad():
            vo = model(Xva_t)
            if kind == "binary":
                vl = float(nn.functional.binary_cross_entropy_with_logits(vo, torch.tensor(yva, dtype=torch.float32)))
            elif kind == "multi":
                vl = float(nn.functional.cross_entropy(vo, torch.tensor(yva, dtype=torch.long)))
            else:
                vl = float(nn.functional.mse_loss(vo, torch.tensor(yva, dtype=torch.float32)))
        if vl < best_val:
            best_val, best_ep = vl, ep
            best_state = {k: v.detach().clone() for k, v in model.state_dict().items()}
    if best_state:
        model.load_state_dict(best_state)
    model.eval()
    with torch.no_grad():
        te_out = model(torch.tensor(Xte, dtype=torch.float32))
    if kind == "binary":
        probs = torch.sigmoid(te_out).numpy()
        pred = (probs >= 0.5).astype(int)
        return pred, probs, model, {"best_epoch": best_ep, "best_val_loss": round(best_val, 4)}
    if kind == "multi":
        probs = torch.softmax(te_out, dim=-1).numpy()
        pred = probs.argmax(-1)
        return pred, probs, model, {"best_epoch": best_ep, "best_val_loss": round(best_val, 4)}
    pred = te_out.numpy()
    return pred, pred, model, {"best_epoch": best_ep, "best_val_loss": round(best_val, 4)}


def metrics_binary(y, pred, prob=None):
    from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score, roc_auc_score
    m = {"accuracy": round(float(accuracy_score(y, pred)), 4), "f1": round(float(f1_score(y, pred, zero_division=0)), 4),
         "precision": round(float(precision_score(y, pred, zero_division=0)), 4),
         "recall": round(float(recall_score(y, pred, zero_division=0)), 4)}
    if prob is not None and len(set(y)) > 1:
        try:
            m["roc_auc"] = round(float(roc_auc_score(y, prob)), 4)
        except Exception:
            pass
    return m


def metrics_reg(y, pred):
    from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
    return {"mae": round(float(mean_absolute_error(y, pred)), 2),
            "rmse": round(float(math.sqrt(mean_squared_error(y, pred))), 2),
            "r2": round(float(r2_score(y, pred)), 4)}


def export_onnx(model, n_in, path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    dummy = torch.randn(1, n_in)
    model_cpu = model.cpu().eval()
    torch.onnx.export(model_cpu, dummy, str(path), input_names=["features"], output_names=["logits"],
                      dynamic_axes={"features": {0: "batch"}, "logits": {0: "batch"}}, opset_version=17)


def build_tfidf(train_texts, *other_texts, max_features=4000):
    from sklearn.feature_extraction.text import TfidfVectorizer
    vec = TfidfVectorizer(analyzer="char", ngram_range=(2, 4), max_features=max_features, min_df=2, sublinear_tf=True)
    Xtr = vec.fit_transform(train_texts).toarray().astype(np.float32)
    outs = [vec.transform(t).toarray().astype(np.float32) for t in other_texts]
    return vec, Xtr, outs


def task_humor(ds: Path):
    tr, va, te = load_jsonl(ds / "humor_train.jsonl"), load_jsonl(ds / "humor_val.jsonl"), load_jsonl(ds / "humor_test.jsonl")
    if not tr or not te:
        return None
    def prep(rows):
        texts = [L.norm_text((r.get("prev_text") or "") + " [SEP] " + (r.get("text") or "")) for r in rows]
        y = np.array([1 if r.get("label_humor") else 0 for r in rows], dtype=int)
        return texts, y
    ttr, ytr = prep(tr); tva, yva = prep(va); tte, yte = prep(te)
    vec, Xtr, (Xva, Xte) = build_tfidf(ttr, tva, tte)
    from sklearn.linear_model import LogisticRegression
    clf = LogisticRegression(max_iter=1000, class_weight="balanced")
    clf.fit(vec.transform(ttr), ytr)
    lp = clf.predict(vec.transform(tte)); lprob = clf.predict_proba(vec.transform(tte))[:, 1]
    res = {"n_train": len(tr), "n_val": len(va), "n_test": len(te), "positive_rate_train": round(float(ytr.mean()), 4),
           "majority_baseline_acc": round(float(max(yte.mean(), 1 - yte.mean())), 4),
           "logistic": metrics_binary(yte, lp, lprob)}
    pred, prob, mlp, info = train_torch_mlp(Xtr, ytr, Xva, yva, Xte, yte, "binary", seed=11)
    res["mlp"] = metrics_binary(yte, pred, prob); res["mlp"].update(info)
    # tiny transformer on char sequence
    trans = train_tiny_transformer(ttr, ytr, tva, yva, tte, yte)
    res["tiny_transformer"] = trans["metrics"]
    res["tiny_transformer"]["seconds"] = trans["seconds"]
    export_onnx(mlp, Xte.shape[1], MODELS / "a6_humor_mlp.onnx")
    res["onnx_head"] = "models/a6_humor_mlp.onnx"
    res["feature_dim"] = int(Xte.shape[1])
    return res


class TinyTransformer(nn.Module):
    def __init__(self, vocab=1800, d=64, layers=2, heads=4, maxlen=64, n_out=1):
        super().__init__()
        self.emb = nn.Embedding(vocab, d, padding_idx=0)
        self.pos = nn.Embedding(maxlen, d)
        enc = nn.TransformerEncoderLayer(d_model=d, nhead=heads, dim_feedforward=128, dropout=0.1, batch_first=True)
        self.encoder = nn.TransformerEncoder(enc, num_layers=layers)
        self.head = nn.Linear(d, n_out)

    def forward(self, ids):
        b, l = ids.shape
        pos = torch.arange(l, device=ids.device).unsqueeze(0).expand(b, l)
        x = self.emb(ids) + self.pos(pos)
        pad_mask = ids.eq(0)
        h = self.encoder(x, src_key_padding_mask=pad_mask)
        mask = (~pad_mask).unsqueeze(-1).float()
        pooled = (h * mask).sum(1) / mask.sum(1).clamp(min=1.0)
        return self.head(pooled).squeeze(-1)


def encode_chars(texts, vocab, maxlen=64):
    ids = np.zeros((len(texts), maxlen), dtype=np.int64)
    for i, t in enumerate(texts):
        for j, ch in enumerate(L.compact(t)[:maxlen]):
            ids[i, j] = vocab.get(ch, 1)
    return ids


def train_tiny_transformer(ttr, ytr, tva, yva, tte, yte, maxlen=64, epochs=7, seed=13):
    from collections import Counter
    from sklearn.metrics import accuracy_score, f1_score, roc_auc_score
    t0 = time.time()
    torch.manual_seed(seed)
    cnt = Counter("".join(L.compact(t) for t in ttr))
    vocab = {ch: i + 2 for i, (ch, _) in enumerate(cnt.most_common(1798))}
    Xtr = torch.tensor(encode_chars(ttr, vocab, maxlen))
    Xva = torch.tensor(encode_chars(tva, vocab, maxlen))
    Xte = torch.tensor(encode_chars(tte, vocab, maxlen))
    model = TinyTransformer(vocab=len(vocab) + 2, maxlen=maxlen)
    opt = torch.optim.AdamW(model.parameters(), lr=2e-3, weight_decay=1e-4)
    ytr_t = torch.tensor(ytr, dtype=torch.float32)
    yva_t = torch.tensor(yva, dtype=torch.float32)
    best, best_state = 1e9, None
    bs = 64
    for ep in range(epochs):
        model.train()
        idx = torch.randperm(len(Xtr))
        for i in range(0, len(idx), bs):
            b = idx[i:i + bs]
            opt.zero_grad()
            out = model(Xtr[b])
            loss = nn.functional.binary_cross_entropy_with_logits(out, ytr_t[b])
            loss.backward()
            opt.step()
        model.eval()
        with torch.no_grad():
            vl = float(nn.functional.binary_cross_entropy_with_logits(model(Xva), yva_t))
        if vl < best:
            best = vl
            best_state = {k: v.detach().clone() for k, v in model.state_dict().items()}
    if best_state:
        model.load_state_dict(best_state)
    model.eval()
    with torch.no_grad():
        prob = torch.sigmoid(model(Xte)).numpy()
    pred = (prob >= 0.5).astype(int)
    return {"metrics": {"accuracy": round(float(accuracy_score(yte, pred)), 4),
                        "f1": round(float(f1_score(yte, pred, zero_division=0)), 4),
                        "roc_auc": round(float(roc_auc_score(yte, prob)), 4) if len(set(yte)) > 1 else None,
                        "params": int(sum(p.numel() for p in model.parameters())), "vocab": len(vocab) + 2},
            "seconds": round(time.time() - t0, 1)}


def task_topic(ds: Path):
    tr, va, te = load_jsonl(ds / "topic_train.jsonl"), load_jsonl(ds / "topic_val.jsonl"), load_jsonl(ds / "topic_test.jsonl")
    if not tr or not te:
        return None
    def prep(rows):
        texts = [L.norm_text((r.get("prev_text") or "") + " [SEP] " + (r.get("text") or "")) for r in rows]
        y = np.array([1 if r.get("label_topic_shift") else 0 for r in rows], dtype=int)
        num = np.array([[min(20.0, (r.get("last_gap_ms") or 0) / 1000.0), len(L.compact(r.get("text") or "")) / 20.0,
                         L.char_overlap(r.get("text") or "", r.get("prev_text") or "")]
                        for r in rows], dtype=np.float32)
        return texts, y, num
    ttr, ytr, ntr = prep(tr); tva, yva, nva = prep(va); tte, yte, nte = prep(te)
    vec, Xtr, (Xva, Xte) = build_tfidf(ttr, tva, tte)
    Xtr = np.hstack([Xtr, ntr]); Xva = np.hstack([Xva, nva]); Xte = np.hstack([Xte, nte])
    from sklearn.linear_model import LogisticRegression
    clf = LogisticRegression(max_iter=1000, class_weight="balanced").fit(Xtr, ytr)
    lp = clf.predict(Xte); lprob = clf.predict_proba(Xte)[:, 1]
    res = {"n_train": len(tr), "n_val": len(va), "n_test": len(te), "positive_rate_train": round(float(ytr.mean()), 4),
           "majority_baseline_acc": round(float(max(yte.mean(), 1 - yte.mean())), 4),
           "logistic": metrics_binary(yte, lp, lprob)}
    pred, prob, mlp, info = train_torch_mlp(Xtr, ytr, Xva, yva, Xte, yte, "binary", seed=17)
    res["mlp"] = metrics_binary(yte, pred, prob); res["mlp"].update(info)
    export_onnx(mlp, Xte.shape[1], MODELS / "a6_topic_mlp.onnx")
    res["onnx_head"] = "models/a6_topic_mlp.onnx"
    return res


def task_grounding(ds: Path):
    tr, va, te = load_jsonl(ds / "grounding_train.jsonl"), load_jsonl(ds / "grounding_val.jsonl"), load_jsonl(ds / "grounding_test.jsonl")
    if not tr or not te:
        return None
    def prep(rows):
        texts = [L.norm_text((r.get("hud_text") or "") + " [SEP] " + (r.get("prev_text") or "") + " [SEP] " + (r.get("utterance") or "")) for r in rows]
        y = np.array([int(r.get("label", 0)) for r in rows], dtype=int)
        num = np.array([[float(r.get("hud_overlap", 0)), float(r.get("hud_ratio", 0)), len(L.compact(r.get("hud_text") or "")) / 100.0, len(L.compact(r.get("utterance") or "")) / 20.0] for r in rows], dtype=np.float32)
        return texts, y, num
    ttr, ytr, ntr = prep(tr); tva, yva, nva = prep(va); tte, yte, nte = prep(te)
    vec, Xtr, (Xva, Xte) = build_tfidf(ttr, tva, tte)
    Xtr = np.hstack([Xtr, ntr]); Xva = np.hstack([Xva, nva]); Xte = np.hstack([Xte, nte])
    from sklearn.linear_model import LogisticRegression
    clf = LogisticRegression(max_iter=1000, class_weight="balanced").fit(Xtr, ytr)
    lp = clf.predict(Xte); lprob = clf.predict_proba(Xte)[:, 1]
    res = {"n_train": len(tr), "n_val": len(va), "n_test": len(te),
           "majority_baseline_acc": round(float(max(yte.mean(), 1 - yte.mean())), 4),
           "logistic": metrics_binary(yte, lp, lprob)}
    pred, prob, mlp, info = train_torch_mlp(Xtr, ytr, Xva, yva, Xte, yte, "binary", seed=19)
    res["mlp"] = metrics_binary(yte, pred, prob); res["mlp"].update(info)
    # abstain threshold metric: when model is confident positive (>=0.7) precision
    high = prob >= 0.7
    res["mlp_high_conf_positive"] = {"coverage": round(float(high.mean()), 4),
                                      "precision": round(float(yte[high].mean()), 4) if high.any() else None}
    export_onnx(mlp, Xte.shape[1], MODELS / "a6_grounding_mlp.onnx")
    res["onnx_head"] = "models/a6_grounding_mlp.onnx"
    return res


def task_banter(ds: Path):
    tr, va, te = load_jsonl(ds / "quality_pairs_train.jsonl"), load_jsonl(ds / "quality_pairs_val.jsonl"), load_jsonl(ds / "quality_pairs_test.jsonl")
    if not tr or not te:
        return None
    def flat(rows):
        cand, ctxs, labels, pairs = [], [], [], []
        for r in rows:
            ctx_parts = []
            ctx_parts.append((r["input_context"].get("game_title") or ""))
            ctx_parts.append(((r["input_context"].get("screen") or {}).get("hud_text") or ""))
            for p in r["input_context"].get("prev") or []:
                ctx_parts.append(p.get("text", ""))
            ctx = " ".join(ctx_parts)
            start = len(cand)
            cand.extend([r["chosen"], r["rejected"]])
            ctxs.extend([ctx, ctx])
            labels.extend([1, 0])
            pairs.append((start, start + 1))
        return cand, ctxs, np.array(labels, dtype=int), pairs
    ctr, xctr, ytr, ptr = flat(tr)
    cva, xcva, yva, pva = flat(va)
    cte, xcte, yte, pte = flat(te)
    vec, Xtr, (Xva, Xte) = build_tfidf(ctr, cva, cte, max_features=3500)
    def numeric(cands, ctxs):
        rows = []
        for c, ctx in zip(cands, ctxs):
            cl = len(L.compact(c))
            rows.append([cl / 30.0, 1.0 if L.QUESTION_RE.search(c) else 0.0, 1.0 if L.LAUGH_RE.search(c) else 0.0,
                         L.char_overlap(c, ctx), 1.0 if L.TSUKKOMI_RE.search(c) else 0.0, 1.0 if L.BOKE_RE.search(c) else 0.0])
        return np.array(rows, dtype=np.float32)
    Xtr = np.hstack([Xtr, numeric(ctr, xctr)]); Xva = np.hstack([Xva, numeric(cva, xcva)]); Xte = np.hstack([Xte, numeric(cte, xcte)])
    from sklearn.linear_model import LogisticRegression
    def pair_acc(scores, pairs):
        return round(float(np.mean([scores[a] > scores[b] for a, b in pairs])), 4)
    from sklearn.metrics import roc_auc_score
    clf = LogisticRegression(max_iter=1000, class_weight="balanced").fit(Xtr, ytr)
    ls = clf.decision_function(Xte)
    res = {"n_train_pairs": len(ptr), "n_val_pairs": len(pva), "n_test_pairs": len(pte),
           "random_pair_acc": 0.5,
           "logistic": {"pair_accuracy": pair_acc(ls, pte), "roc_auc": round(float(roc_auc_score(yte, ls)), 4)}}
    # rule baseline: higher char overlap with context wins
    rule_scores = Xte[:, -3]  # char_overlap numeric column
    res["rule_overlap_pair_acc"] = pair_acc(rule_scores, pte)
    pred, prob, mlp, info = train_torch_mlp(Xtr, ytr, Xva, yva, Xte, yte, "binary", seed=23, hidden=160)
    scores = mlp_logits = prob
    res["mlp"] = {"pair_accuracy": pair_acc(scores, pte), "roc_auc": round(float(roc_auc_score(yte, scores)), 4)}
    res["mlp"].update(info)
    export_onnx(mlp, Xte.shape[1], MODELS / "a6_banter_ranker_mlp.onnx")
    res["onnx_head"] = "models/a6_banter_ranker_mlp.onnx"
    return res


def task_timing(ds: Path):
    tr, va, te = load_jsonl(ds / "timing_train.jsonl"), load_jsonl(ds / "timing_val.jsonl"), load_jsonl(ds / "timing_test.jsonl")
    if not tr or not te:
        return None
    def prep(rows):
        X, ygap, ylen, ysil, ysw = [], [], [], [], []
        last_gaps = [r["input"]["prev_gaps_ms"][-1] for r in rows if r["input"].get("prev_gaps_ms") and r["input"]["prev_gaps_ms"][-1] is not None]
        med_gap = float(np.median(last_gaps)) if last_gaps else 1000.0
        chars_all = [r["target"]["char_count"] for r in rows]
        med_len = float(np.median(chars_all)) if chars_all else 10
        for r in rows:
            inp = r["input"]; tg = r["target"]
            lg = inp.get("prev_gaps_ms") or []
            g1 = lg[-1] if len(lg) >= 1 and lg[-1] is not None else med_gap
            g2 = lg[-2] if len(lg) >= 2 and lg[-2] is not None else med_gap
            pl = inp.get("prev_len_chars") or []
            l1 = pl[-1] if len(pl) >= 1 else med_len
            l2 = pl[-2] if len(pl) >= 2 else med_len
            sw = inp.get("prev_speaker_switch") or []
            motion = inp.get("screen_motion_1s")
            bright = inp.get("screen_brightness")
            X.append([min(10000, g1) / 5000.0, min(10000, g2) / 5000.0, l1 / 20.0, l2 / 20.0,
                      (1.0 if sw and sw[-1] else 0.0) if sw else 0.0,
                      (1.0 if inp.get("last_speaker") == "P" else 0.0),
                      (motion / 20.0) if motion is not None else 0.0,
                      (bright / 255.0) if bright is not None else 0.0,
                      (1.0 if inp.get("genre") == "survival" else 0.0),
                      (1.0 if inp.get("genre") == "management_simulation" else 0.0)])
            ygap.append(min(8000, max(0, tg.get("gap_before_ms") or 0)) / 1000.0)
            ylen.append(tg.get("char_count") or 0)
            ysil.append(1 if tg.get("long_silence") else 0)
            ysw.append(1 if tg.get("speaker_switch") else 0)
        return np.array(X, dtype=np.float32), np.array(ygap, dtype=np.float32), np.array(ylen, dtype=np.float32), np.array(ysil, dtype=int), np.array(ysw, dtype=int)
    Xtr, gtr, ltr, str_, swtr = prep(tr); Xva, gva, lva, sva, swva = prep(va); Xte, gte, lte, ste, swte = prep(te)
    from sklearn.linear_model import Ridge, LogisticRegression
    from sklearn.ensemble import HistGradientBoostingRegressor, HistGradientBoostingClassifier
    from sklearn.metrics import accuracy_score, f1_score, roc_auc_score
    res = {"n_train": len(tr), "n_val": len(va), "n_test": len(te)}
    # gap regression (seconds)
    med = float(np.median(gtr))
    res["gap_seconds"] = {"median_baseline": metrics_reg(gte, np.full_like(gte, med))}
    ridge = Ridge(alpha=5.0).fit(Xtr, gtr)
    res["gap_seconds"]["ridge"] = metrics_reg(gte, ridge.predict(Xte))
    gb = HistGradientBoostingRegressor(max_iter=150, learning_rate=0.06, max_leaf_nodes=15, random_state=7).fit(Xtr, gtr)
    res["gap_seconds"]["hist_gbdt"] = metrics_reg(gte, gb.predict(Xte))
    pg, _, mlpg, infog = train_torch_mlp(Xtr, gtr, Xva, gva, Xte, gte, "reg", epochs=40, seed=29)
    res["gap_seconds"]["mlp"] = metrics_reg(gte, pg); res["gap_seconds"]["mlp"].update(infog)
    # char length regression
    medl = float(np.median(ltr))
    res["char_len"] = {"median_baseline": metrics_reg(lte, np.full_like(lte, medl))}
    rl = Ridge(alpha=5.0).fit(Xtr, ltr)
    res["char_len"]["ridge"] = metrics_reg(lte, rl.predict(Xte))
    gbl = HistGradientBoostingRegressor(max_iter=150, learning_rate=0.06, max_leaf_nodes=15, random_state=8).fit(Xtr, ltr)
    res["char_len"]["hist_gbdt"] = metrics_reg(lte, gbl.predict(Xte))
    pl, _, mlpl, infol = train_torch_mlp(Xtr, ltr, Xva, lva, Xte, lte, "reg", epochs=40, seed=31)
    res["char_len"]["mlp"] = metrics_reg(lte, pl); res["char_len"]["mlp"].update(infol)
    # long silence classifier
    base_rate = float(ste.mean())
    lc = LogisticRegression(max_iter=1000, class_weight="balanced").fit(Xtr, str_)
    lprob = lc.predict_proba(Xte)[:, 1]; lpred = (lprob >= 0.5).astype(int)
    p2, prob2, mlpc, infoc = train_torch_mlp(Xtr, str_, Xva, sva, Xte, ste, "binary", seed=37)
    res["long_silence"] = {"positive_rate_test": round(base_rate, 4), "majority_acc": round(max(base_rate, 1 - base_rate), 4),
                           "logistic": metrics_binary(ste, lpred, lprob), "mlp": metrics_binary(ste, p2, prob2) | infoc}
    export_onnx(mlpg, Xte.shape[1], MODELS / "a6_timing_gap_mlp.onnx")
    export_onnx(mlpl, Xte.shape[1], MODELS / "a6_timing_len_mlp.onnx")
    export_onnx(mlpc, Xte.shape[1], MODELS / "a6_timing_silence_mlp.onnx")
    res["onnx_heads"] = ["models/a6_timing_gap_mlp.onnx", "models/a6_timing_len_mlp.onnx", "models/a6_timing_silence_mlp.onnx"]
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset-dir", default=str(DATASET))
    ap.add_argument("--tasks", default="humor,topic,grounding,banter,timing")
    ap.add_argument("--out", default=str(RESULTS / "lightweight_models.json"))
    args = ap.parse_args()
    ds = Path(args.dataset_dir)
    MODELS.mkdir(parents=True, exist_ok=True)
    RESULTS.mkdir(parents=True, exist_ok=True)
    funcs = {"humor": task_humor, "topic": task_topic, "grounding": task_grounding, "banter": task_banter, "timing": task_timing}
    results = {"schema": "engawa-stage-a6-lightweight-models-v1", "tasks": {}, "started": time.strftime("%Y-%m-%d %H:%M:%S")}
    seed_all()
    for name in [x.strip() for x in args.tasks.split(",") if x.strip()]:
        if name not in funcs:
            continue
        t0 = time.time()
        print("TASK_START", name, flush=True)
        try:
            r = funcs[name](ds)
            if r is not None:
                r["seconds"] = round(time.time() - t0, 1)
            results["tasks"][name] = r
            print("TASK_DONE", name, json.dumps(r, ensure_ascii=False)[:1000], flush=True)
        except Exception as ex:
            import traceback
            traceback.print_exc()
            results["tasks"][name] = {"error": repr(ex)}
    results["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
    Path(args.out).write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())

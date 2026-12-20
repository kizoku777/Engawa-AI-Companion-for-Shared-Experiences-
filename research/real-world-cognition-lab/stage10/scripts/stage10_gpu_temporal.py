"""Stage 10 Phase 4/5/6/7 GPU/CPU pipeline: temporal battle understanding, emotional importance, async simulation,
and 15/30/60-minute virtual integration streams.

Run after stage10_gpu_core.py on the same GPU VM:
  python -X utf8 scripts/stage10_gpu_temporal.py
"""
from __future__ import annotations
import gc, json, math, os, random, sys, time
from pathlib import Path
import numpy as np
ROOT = Path(os.environ.get("S10_ROOT", Path(__file__).resolve().parent.parent))
SCRIPTS = ROOT / "scripts"; sys.path.insert(0, str(SCRIPTS))
import s10_common as C
from simulator import generate_templates, make_sequence, make_clip
from importance import score_event, baseline_fixed_prior
import phase14_adapter as A14
RES = ROOT / "results"; WEIGHTS = ROOT / "weights"; INPUTS = ROOT / "inputs"
LOG_START = time.time()
def log(m): print(f"[{time.strftime('%H:%M:%S')} +{time.time()-LOG_START:.0f}s] {m}", flush=True)

import torch, torch.nn as nn, torch.nn.functional as F
device = "cuda" if torch.cuda.is_available() else "cpu"
torch.backends.cudnn.benchmark = True
def set_seed(seed=2020):
    random.seed(seed); np.random.seed(seed); torch.manual_seed(seed)
    if torch.cuda.is_available(): torch.cuda.manual_seed_all(seed)
set_seed(2020)

from stage10_gpu_core import GameUINet, input_tensor_batch, predict_clips, clip_predictions, ocr_image, frame_feature_row
templates = generate_templates()
LABELS = list(C.FRAME_LABELS)
LABEL_IDX = {l: i for i, l in enumerate(LABELS)}
SEVERE_LABELS = ["win", "loss", "comeback", "repeated_failure"]
EVENT_FEATURE_DIM = len(C.EVENTS) + 1 + 3  # class probs + imp + aux
HAND_DIM = 7

def load_g_model():
    ck = torch.load(WEIGHTS / "gameui_net_fp32.pt", map_location="cpu", weights_only=False)
    m = GameUINet(int(ck.get("n_classes", len(C.EVENTS))), int(ck.get("base", 24))).to(device)
    m.load_state_dict(ck["state_dict"]); m.eval(); return m

@torch.no_grad()
def seq_frame_features(model, seq):
    """Return [T, EVENT_FEATURE_DIM+HAND_DIM] float32 for a sequence (T,H,W,3) uint8."""
    T = len(seq)
    x = np.empty((T, 7, C.H, C.W), np.float32)
    for t in range(T):
        cur = seq[t].astype(np.float32) / 255.0; prev = seq[max(0, t - 1)].astype(np.float32) / 255.0
        x[t, :3] = cur.transpose(2, 0, 1); x[t, 3:6] = prev.transpose(2, 0, 1); x[t, 6] = np.abs(cur - prev).mean(2)
    cls_all = []; imp_all = []; aux_all = []
    for i in range(0, T, 256):
        c, im, a = model(torch.from_numpy(x[i:i + 256]).to(device))
        cls_all.append(torch.softmax(c.float(), -1).cpu().numpy()); imp_all.append(torch.sigmoid(im.float()).cpu().numpy()); aux_all.append(torch.sigmoid(a.float()).cpu().numpy())
    ep = np.concatenate([np.concatenate(cls_all, 0), np.concatenate(imp_all, 0)[:, None], np.concatenate(aux_all, 0)], 1)
    hand = np.zeros((T, HAND_DIM), np.float32); prev = None
    for t in range(T):
        cur = seq[t].astype(np.float32) / 255.0; pr = prev if prev is not None else cur
        diff = np.abs(cur - pr); h, w = C.H, C.W
        top = float(diff[:h // 4].mean()); bottom = float(diff[int(h * 0.7):].mean()); center = float(diff[h // 4:int(h * 0.7)].mean())
        left = float(diff[:, :w // 5].mean()); right = float(diff[:, -w // 5:].mean())
        border = max(top, bottom, left, right)
        cmean = cur.mean(2); pmean = pr.mean(2)
        edge = float(np.abs(np.diff(cmean, axis=1)).mean() - np.abs(np.diff(pmean, axis=1)).mean())
        color = float(np.mean(np.abs((cur.max(2) - cur.min(2)) - (pr.max(2) - pr.min(2)))))
        hand[t] = [float(diff.mean()), border, border - center, top, bottom, edge, color]
        prev = cur
    return np.concatenate([ep, hand], 1).astype(np.float32)

def gen_seq_split(split, scenarios, n_frames=120):
    tpls = templates[split]; out = []
    idx = 0
    for si, sc in enumerate(scenarios):
        for ti, tpl in enumerate(tpls):
            # one sequence per (template, scenario) for train/val; for test rotate templates to keep runtime bounded
            if split in ("train", "val"):
                if si > 1 and split == "train": continue  # 2 scenarios x templates
                if si > 1 and split == "val": continue
            seq, labels, events, meta = make_sequence(tpl, sc, seed=7000 + idx * 17 + si, n_frames=n_frames)
            out.append((seq, labels, events, meta)); idx += 1
            if split != "train" and len([1 for _ in out]) >= len(tpls) * len(scenarios): break
    return out

def gen_sequences():
    train_specs = ["comeback_win", "defeat_repeat"]; val_specs = ["boss_win", "heal_clutch"]
    test_specs = ["comeback_win", "defeat_repeat", "boss_win"]
    train = []; idx = 0
    for si, sc in enumerate(train_specs):
        for tpl in templates["train"]:
            train.append(make_sequence(tpl, sc, seed=7100 + idx * 13, n_frames=120)); idx += 1
    val = []; idx = 0
    for si, sc in enumerate(val_specs):
        for tpl in templates["val"]:
            val.append(make_sequence(tpl, sc, seed=7200 + idx * 13, n_frames=120)); idx += 1
    known = []; unknown = []; idx = 0
    for si, sc in enumerate(test_specs):
        for tpl in templates["test_known"]:
            known.append(make_sequence(tpl, sc, seed=7300 + idx * 13, n_frames=120)); idx += 1
    idx = 0
    for si, sc in enumerate(test_specs):
        for tpl in templates["test_unknown"]:
            unknown.append(make_sequence(tpl, sc, seed=7400 + idx * 13, n_frames=120)); idx += 1
    # OOD/unknown pattern: unseen script + unknown templates (shorter chaos; label calm/unknown mostly)
    ood = []
    for i, tpl in enumerate(templates["test_unknown"][:8]):
        ood.append(make_sequence(tpl, "unknown_pattern", seed=7500 + i * 11, n_frames=120))
    return train, val, known, unknown, ood

def rolling_features(Fseq, w):
    """Trailing window stats: last, mean, max, std for each feature -> [T, D*4]."""
    T, D = Fseq.shape; out = np.empty((T, D * 4), np.float32)
    cs = np.cumsum(np.vstack([np.zeros((1, D), np.float32), Fseq]), 0)
    cs2 = np.cumsum(np.vstack([np.zeros((1, D), np.float32), Fseq * Fseq]), 0)
    for t in range(T):
        a = max(0, t - w + 1); b = t + 1; n = b - a
        mean = (cs[b] - cs[a]) / n; var = np.maximum(0, (cs2[b] - cs2[a]) / n - mean * mean)
        mx = Fseq[a:b].max(0)
        out[t, :D] = Fseq[t]; out[t, D:2 * D] = mean; out[t, 2 * D:3 * D] = mx; out[t, 3 * D:] = np.sqrt(var)
    return out

def label_arrays(labels, n):
    return np.stack([labels[l].astype(np.int8) for l in LABELS], 1)  # [T,10]

def binary_metrics_soft(y, s, thr=0.5):
    pred = (s >= thr).astype(int); return C.binary_metrics(y, pred)

def evaluate_probs(probs, truths, thresholds, mask=None):
    """probs, truths [T,10]; thresholds list[10] -> per-label metrics + macro."""
    out = {}; f1s = []; aps = []; aurocs = []
    for i, l in enumerate(LABELS):
        y = truths[:, i]; s = probs[:, i]
        if mask is not None: y = y[mask]; s = s[mask]
        pred = (s >= thresholds[i]).astype(int); bm = C.binary_metrics(y, pred)
        bm["auroc"] = round_or_none(C.auroc(y, s)); bm["average_precision"] = round_or_none(C.average_precision(y, s))
        out[l] = bm; f1s.append(bm["f1"])
    out["macro_f1"] = round(float(np.mean(f1s)), 4)
    return out

def round_or_none(v): return None if v is None or not np.isfinite(v) else round(float(v), 4)

# ---------------- temporal models ----------------
class TemporalTCN(nn.Module):
    def __init__(self, in_dim, out_dim=len(LABELS), ch=48):
        super().__init__()
        layers = []; c = in_dim
        for d in (1, 2, 4, 8, 16, 32):
            layers.append(nn.Conv1d(c, ch, 3, padding=d, dilation=d)); c = ch
        self.convs = nn.ModuleList(layers); self.drop = nn.Dropout(0.1); self.head = nn.Conv1d(ch, out_dim, 1)
    def forward(self, x):  # x [B,T,D]
        h = x.transpose(1, 2)
        for conv in self.convs: h = F.relu(conv(h))
        return self.head(self.drop(h)).transpose(1, 2)

class TemporalGRU(nn.Module):
    def __init__(self, in_dim, out_dim=len(LABELS), hidden=32):
        super().__init__(); self.gru = nn.GRU(in_dim, hidden, batch_first=True, bidirectional=True); self.head = nn.Linear(hidden * 2, out_dim)
    def forward(self, x): return self.head(self.gru(x)[0])

def train_temporal(name, model, train_x, train_y_list, val_x, val_y_list, epochs=12):
    model = model.to(device); opt = torch.optim.AdamW(model.parameters(), lr=2e-3, weight_decay=1e-4)
    # pos_weight from train labels
    all_y = np.concatenate(train_y_list, 0); pos = all_y.sum(0).astype(np.float32); neg = len(all_y) - pos
    pw = torch.tensor(np.clip(neg / np.maximum(1, pos), 0.2, 10.0), dtype=torch.float32, device=device)
    tx = [torch.from_numpy(a).to(device) for a in train_x]; ty = [torch.from_numpy(a.astype(np.float32)).to(device) for a in train_y_list]
    rng = random.Random(3000); steps = 0; t0 = time.time()
    for ep in range(epochs):
        order = list(range(len(tx))); rng.shuffle(order); tot = 0; nb = 0
        for b0 in range(0, len(order), 16):
            ids = order[b0:b0 + 16]; L = max(tx[i].shape[0] for i in ids)
            xb = torch.zeros(len(ids), L, tx[0].shape[1], device=device); yb = torch.zeros(len(ids), L, len(LABELS), device=device)
            for j, i in enumerate(ids):
                T_ = tx[i].shape[0]; xb[j, :T_] = tx[i]; yb[j, :T_] = ty[i]
            out = model(xb); loss = F.binary_cross_entropy_with_logits(out, yb, pos_weight=pw)
            opt.zero_grad(); loss.backward(); opt.step(); steps += 1; tot += float(loss.item()); nb += 1
        if ep in (0, epochs - 1): log(f"temporal {name} ep {ep+1}/{epochs} loss={tot/max(1,nb):.4f}")
    model.eval(); log(f"temporal {name} trained in {time.time()-t0:.1f}s")
    return model

@torch.no_grad()
def temporal_predict(model, x_list):
    outs = []
    for a in x_list:
        x = torch.from_numpy(a).to(device)[None]
        p = torch.sigmoid(model(x)[0]).cpu().numpy(); outs.append(p)
    return outs

@torch.no_grad()
def tcn_gru_predict(model, xs, ys):
    # evaluate one sequence at a time (variable length)
    return temporal_predict(model, xs)

# ---------------- Gaussian HMM (numpy, diagonal covariance, k-means init) ----------------
def fit_gaussian_hmm(X_list, n_states=6, iters=8, seed=4040):
    rng = np.random.RandomState(seed); X = np.concatenate(X_list, 0)
    # use top PCA components for stable HMM (numpy SVD)
    mu = X.mean(0, keepdims=True); sd = X.std(0, keepdims=True) + 1e-5
    Xs = (X - mu) / sd
    U, S, Vt = np.linalg.svd(Xs - Xs.mean(0), full_matrices=False); Z = Xs @ Vt[:8].T
    # k-means init
    centers = Z[rng.choice(len(Z), n_states, replace=False)]
    for _ in range(10):
        d = ((Z[:, None, :] - centers[None]) ** 2).sum(2); assign = d.argmin(1)
        for k in range(n_states):
            if (assign == k).any(): centers[k] = Z[assign == k].mean(0)
    means = centers.copy(); vars_ = np.zeros_like(means); counts = np.zeros(n_states)
    for k in range(n_states):
        pts = Z[assign == k]
        if len(pts) > 1: vars_[k] = pts.var(0) + 1e-2
        else: vars_[k] = np.ones(Z.shape[1]) * 1.0
        counts[k] = max(1, len(pts))
    pi = counts / counts.sum(); A = np.full((n_states, n_states), 0.05 / (n_states - 1)); np.fill_diagonal(A, 0.95); A = A / A.sum(1, keepdims=True)
    def log_gauss(Z_):
        return -0.5 * (((Z_[:, None, :] - means[None]) ** 2) / vars_[None]).sum(2) - 0.5 * np.log(2 * math.pi * vars_[None]).sum(2)
    for it in range(iters):
        # E-step per sequence (scaled forward-backward)
        gamma_all = []; xi_acc = np.zeros_like(A); pi_acc = np.zeros(n_states); gauss_all = []
        for x in X_list:
            z = ((x - mu) / sd) @ Vt[:8].T; lg = log_gauss(z); L = len(z)
            # log-space forward-backward
            la = np.log(A + 1e-12); lpi = np.log(pi + 1e-12)
            alpha = np.zeros((L, n_states)); beta = np.zeros((L, n_states)); c = np.zeros(L)
            alpha[0] = lpi + lg[0]; m = alpha[0].max(); alpha[0] -= m; c[0] = m
            for t in range(1, L):
                alpha[t] = lg[t] + np.logaddexp.reduce(alpha[t - 1][:, None] + la, axis=0); m = alpha[t].max(); alpha[t] -= m; c[t] = m
            beta[-1] = 0
            for t in range(L - 2, -1, -1):
                beta[t] = np.logaddexp.reduce(la + lg[t + 1][None, :] + beta[t + 1][None, :], axis=1)
            loglik = c.sum() + np.log(np.exp(alpha[-1]).sum())
            g = np.exp(alpha + beta - (alpha[-1] + beta[-1]).max()); g = g / g.sum(1, keepdims=True)
            gamma_all.append(g)
            pi_acc += g[0]
            for t in range(L - 1):
                xi = alpha[t][:, None] + la + lg[t + 1][None, :] + beta[t + 1][None, :]; xi -= xi.max(); xi = np.exp(xi); xi /= xi.sum()
                xi_acc += xi
        # M-step
        pi = pi_acc / pi_acc.sum(); A = xi_acc / np.maximum(1e-9, xi_acc.sum(1, keepdims=True))
        G = np.concatenate(gamma_all, 0); Zall = np.concatenate([(((x - mu) / sd) @ Vt[:8].T) for x in X_list], 0)
        for k in range(n_states):
            w = G[:, k]; sw = w.sum()
            if sw < 1e-6: continue
            means[k] = (w[:, None] * Zall).sum(0) / sw
            vars_[k] = (w[:, None] * (Zall - means[k]) ** 2).sum(0) / sw + 1e-2
    return {"mu": mu, "sd": sd, "Vt": Vt[:8], "means": means, "vars": vars_, "pi": pi, "A": A, "n_states": n_states}

def hmm_posteriors(hmm, X_list):
    la = np.log(hmm["A"] + 1e-12); lpi = np.log(hmm["pi"] + 1e-12); outs = []
    for x in X_list:
        z = ((x - hmm["mu"]) / hmm["sd"]) @ hmm["Vt"].T
        lg = -0.5 * (((z[:, None, :] - hmm["means"][None]) ** 2) / hmm["vars"][None]).sum(2) - 0.5 * np.log(2 * math.pi * hmm["vars"][None]).sum(2)
        L = len(z); alpha = np.zeros((L, hmm["n_states"])); beta = np.zeros((L, hmm["n_states"]))
        alpha[0] = lpi + lg[0]; alpha[0] -= alpha[0].max()
        for t in range(1, L):
            alpha[t] = lg[t] + np.logaddexp.reduce(alpha[t - 1][:, None] + la, axis=0); alpha[t] -= alpha[t].max()
        beta[-1] = 0
        for t in range(L - 2, -1, -1):
            beta[t] = np.logaddexp.reduce(la + lg[t + 1][None, :] + beta[t + 1][None, :], axis=1)
        g = np.exp(alpha + beta - (alpha[-1] + beta[-1]).max()); g = g / g.sum(1, keepdims=True); outs.append(g)
    return outs

# ---------------- main ----------------
def main():
    results = {"schema": "engawa-stage10-temporal-results-v1", "device": device, "started": time.strftime("%Y-%m-%d %H:%M:%S")}
    core = C.lj(RES / "core_results.json", {})
    model = load_g_model()
    log("generating temporal sequences ...")
    train, val, known, unknown, ood = gen_sequences()
    log(f"sequences train={len(train)} val={len(val)} known={len(known)} unknown={len(unknown)} ood={len(ood)}")
    def feature_pack(seqs):
        Xs = []; Ys = []; metas = []; events = []
        for seq, labels, evs, meta in seqs:
            Xs.append(seq_frame_features(model, seq)); Ys.append(label_arrays(labels, len(seq))); metas.append(meta); events.append(evs)
        return Xs, Ys, metas, events
    trX, trY, trM, trE = feature_pack(train)
    vaX, vaY, vaM, vaE = feature_pack(val)
    knX, knY, knM, knE = feature_pack(known)
    unX, unY, unM, unE = feature_pack(unknown)
    ooX, ooY, ooM, ooE = feature_pack(ood)
    D = trX[0].shape[1]
    # normalization from train frames
    alltr = np.concatenate(trX, 0); mu = alltr.mean(0, keepdims=True); sd = alltr.std(0, keepdims=True) + 1e-5
    def norm(X): return (X - mu) / sd
    trXn = [norm(x) for x in trX]; vaXn = [norm(x) for x in vaX]; knXn = [norm(x) for x in knX]; unXn = [norm(x) for x in unX]; ooXn = [norm(x) for x in ooX]
    testXs = knXn + unXn; testYs = knY + unY; testM = knM + unM
    testE = knE + unE
    log(f"feature dims D={D} temporal frames train={len(alltr)}")

    # ---- 1. window feature classifiers ----
    from sklearn.ensemble import HistGradientBoostingClassifier
    windows = [("0.5s", 1), ("2s", 4), ("5s", 10), ("15s", 30), ("60s", 60)]
    win_results = {}; win_models = {}
    def build_X(Xs, w, step):
        out_X = []; out_Y = []
        for x, y in zip(Xs, [None] * len(Xs)): pass
        for x, yy in zip(Xs, Ys_for_X):
            R = rolling_features(x, w)
            idx = np.arange(0, len(R), step)
            out_X.append(R[idx]); out_Y.append(yy[idx])
        return np.concatenate(out_X, 0), np.concatenate(out_Y, 0)
    # Ys_for_X must match current split; precompute per split
    split_data = {"train": (trX, trY), "val": (vaX, vaY), "test": (testXs, testYs)}
    for wname, wframes in windows:
        # features per split
        Rs = {}
        for sp, (Xs, Ys) in split_data.items():
            step = 4 if sp == "train" else 2
            Xl = []; Yl = []
            for x, y in zip(Xs, Ys):
                R = rolling_features(x, wframes); idx = np.arange(0, len(R), step)
                Xl.append(R[idx]); Yl.append(y[idx])
            Rs[sp] = (np.concatenate(Xl, 0), np.concatenate(Yl, 0))
        Xtr, Ytr = Rs["train"]; Xva, Yva = Rs["val"]; Xte, Yte = Rs["test"]
        thresholds = []; pred_probs = []
        per_label = {}; f1s = []
        for li, l in enumerate(LABELS):
            ytr = Ytr[:, li]; yva = Yva[:, li]; yte = Yte[:, li]
            if ytr.sum() == 0 or ytr.sum() == len(ytr):
                thresholds.append(0.5); per_label[l] = {"note": "constant label", "f1": 0.0, "precision": 0.0, "recall": 0.0, "auroc": None}; f1s.append(0.0)
                if yte.sum() != len(yte) or len(yte) == 0:
                    pass
                continue
            sw = np.where(ytr == 1, len(ytr) / max(1, 2 * ytr.sum()), len(ytr) / max(1, 2 * (len(ytr) - ytr.sum()))).astype(np.float32)
            clf = HistGradientBoostingClassifier(max_iter=60, max_leaf_nodes=15, learning_rate=0.1, l2_regularization=1.0, random_state=500 + li, early_stopping=False)
            clf.fit(Xtr, ytr, sample_weight=sw)
            pva = clf.predict_proba(Xva)[:, 1]; pte = clf.predict_proba(Xte)[:, 1]
            best = None
            for th in np.linspace(0.05, 0.95, 37):
                bm = C.binary_metrics(yva, (pva >= th).astype(int))
                if best is None or bm["f1"] > best[0]: best = (bm["f1"], float(th))
            th = best[1]; thresholds.append(th)
            bm = C.binary_metrics(yte, (pte >= th).astype(int)); bm["auroc"] = round_or_none(C.auroc(yte, pte)); bm["average_precision"] = round_or_none(C.average_precision(yte, pte)); bm["threshold"] = round(th, 3)
            per_label[l] = bm; f1s.append(bm["f1"])
        win_results[wname] = {"window_s": wname, "window_frames": wframes, "macro_f1": round(float(np.mean(f1s)), 4), "labels": per_label}
        log(f"window {wname}: macro_f1={win_results[wname]['macro_f1']}")
    results["window_feature_classifier"] = win_results
    best_window = max(win_results.items(), key=lambda kv: kv[1]["macro_f1"])[0]
    results["best_window_feature_classifier"] = best_window

    # ---- 2. TCN / GRU ----
    def list_tensors(Xs, Ys):
        return [np.ascontiguousarray(x) for x in Xs], [np.ascontiguousarray(y.astype(np.float32)) for y in Ys]
    trX_t, trY_t = list_tensors(trXn, trY); vaX_t, vaY_t = list_tensors(vaXn, vaY); teX_t, teY_t = list_tensors(testXs, testYs)
    temporal_models = {}
    def train_and_eval(name, model_fn):
        torch.manual_seed(3000)
        m = model_fn(); m = train_temporal(name, m, trX_t, trY_t, vaX_t, vaY_t, epochs=int(os.environ.get("S10_TEMP_EPOCHS", "12")))
        pva = temporal_predict(m, vaX_t); pte = temporal_predict(m, teX_t)
        # tune per-label threshold on val
        ths = []
        for li in range(len(LABELS)):
            yv = np.concatenate([y[:, li] for y in vaY_t]); sv = np.concatenate([p[:, li] for p in pva])
            best = None
            for th in np.linspace(0.05, 0.95, 37):
                bm = C.binary_metrics(yv, (sv >= th).astype(int))
                if best is None or bm["f1"] > best[0]: best = (bm["f1"], float(th))
            ths.append(best[1])
        Pte = np.concatenate(pte, 0); Yte = np.concatenate([y for y in teY_t], 0)
        metrics = evaluate_probs(Pte, Yte, ths)
        # severe false assertions: a severe label fired (prob >= tuned threshold) where truth=0.
        severe_fp = 0; severe_pred = 0
        for li, l in enumerate(LABELS):
            if l in SEVERE_LABELS:
                pred = (Pte[:, li] >= ths[li]); severe_pred += int(pred.sum()); severe_fp += int((pred & (Yte[:, li] == 0)).sum())
        # uncertainty rejection: per-label abstention when probability in [0.35, 0.65]; report coverage and selective error
        conf = np.maximum(Pte, 1 - Pte)  # per label confidence in [0.5,1]
        high_conf = conf >= 0.65
        coverage = float(high_conf.mean())
        # selective binary error among covered label decisions (pred=1 & y=0 or pred=0 & y=1 using tuned thresholds)
        covered_err = 0; covered_n = 0
        for li in range(len(LABELS)):
            pred = (Pte[:, li] >= ths[li]).astype(int)
            m_ = high_conf[:, li]; covered_err += int((pred[m_] != Yte[m_, li]).sum()); covered_n += int(m_.sum())
        # predictive entropy for OOD check
        pclip = np.clip(Pte, 1e-6, 1 - 1e-6); ent = -(pclip * np.log(pclip) + (1 - pclip) * np.log(1 - pclip)).mean(1)
        pood = temporal_predict(m, ooXn); Pood = np.concatenate(pood, 0)
        pclip_o = np.clip(Pood, 1e-6, 1 - 1e-6); ent_o = -(pclip_o * np.log(pclip_o) + (1 - pclip_o) * np.log(1 - pclip_o)).mean(1)
        ood_uncertain_rate = float(np.mean(Pood.max(1) < 0.5))
        info = {"thresholds": [round(float(t), 3) for t in ths], "macro_f1": metrics["macro_f1"], "labels": {k: v for k, v in metrics.items() if k != "macro_f1"},
                "severe_false_assertion_rate": round(severe_fp / max(1, severe_pred), 4), "severe_predictions": severe_pred,
                "ood_uncertain_rate": round(ood_uncertain_rate, 4),
                "test_mean_binary_entropy": round(float(ent.mean()), 4), "ood_mean_binary_entropy": round(float(ent_o.mean()), 4),
                "high_confidence_coverage": round(coverage, 4), "covered_binary_error": round(covered_err / max(1, covered_n), 4),
                "params": int(sum(p.numel() for p in m.parameters()))}
        torch.save({"state_dict": m.state_dict(), "in_dim": D, "labels": LABELS, "arch": name}, WEIGHTS / f"temporal_{name}.pt")
        return info
    temporal_models["TCN"] = train_and_eval("tcn", lambda: TemporalTCN(D))
    temporal_models["GRU"] = train_and_eval("gru", lambda: TemporalGRU(D))

    # ---- 3. state machine baseline (rules over GameUI-Net event probabilities) ----
    def state_machine_probs(Xs, thresholds=None):
        out = []
        for x in Xs:
            cls = x[:, :len(C.EVENTS)]; imp = x[:, len(C.EVENTS)]; aux = x[:, len(C.EVENTS) + 1:len(C.EVENTS) + 4]
            T = len(x); P = np.zeros((T, len(LABELS)), np.float32)
            idx = lambda e: C.EVENT_INDEX[e]
            danger = np.max(np.stack([cls[:, idx(e)] for e in ["hp_low", "enemy_spawn", "boss_spawn", "attack", "repeated_failure", "death"]], 1), 1)
            P[:, LABEL_IDX["danger"]] = danger
            P[:, LABEL_IDX["healing"]] = cls[:, idx("heal")]
            P[:, LABEL_IDX["win"]] = cls[:, idx("victory")]
            P[:, LABEL_IDX["loss"]] = np.maximum(cls[:, idx("defeat")], cls[:, idx("death")])
            P[:, LABEL_IDX["repeated_failure"]] = cls[:, idx("repeated_failure")]
            P[:, LABEL_IDX["comeback"]] = cls[:, idx("comeback")]
            P[:, LABEL_IDX["improvement"]] = np.maximum(cls[:, idx("heal")], cls[:, idx("comeback")])
            P[:, LABEL_IDX["calm"]] = 1.0 - np.maximum.reduce([imp, danger, cls[:, idx("victory")], cls[:, idx("defeat")]])
            P[:, LABEL_IDX["advantage"]] = np.clip(0.35 + 0.45 * cls[:, idx("victory")] + 0.25 * cls[:, idx("heal")] + 0.15 * cls[:, idx("reward")] - 0.7 * danger - 0.5 * P[:, LABEL_IDX["loss"]], 0, 1)
            P[:, LABEL_IDX["sudden_change"]] = np.clip(np.maximum(x[:, -7], 0) * 8.0 + imp * 0.5 + 0.4 * np.maximum(0, np.diff(np.r_[0, imp])), 0, 1)
            out.append(P)
        return out
    sm_va = state_machine_probs(vaX); sm_te = state_machine_probs(knX + unX)
    ths_sm = []
    for li in range(len(LABELS)):
        yv = np.concatenate([y[:, li] for y in vaY]); sv = np.concatenate([p[:, li] for p in sm_va]); best = None
        for th in np.linspace(0.05, 0.95, 37):
            bm = C.binary_metrics(yv, (sv >= th).astype(int))
            if best is None or bm["f1"] > best[0]: best = (bm["f1"], float(th))
        ths_sm.append(best[1])
    Psm = np.concatenate(sm_te, 0); Yte = np.concatenate([y for y in testYs], 0)
    sm_metrics = evaluate_probs(Psm, Yte, ths_sm)
    temporal_models["state_machine"] = {"thresholds": [round(float(t), 3) for t in ths_sm], "macro_f1": sm_metrics["macro_f1"], "labels": {k: v for k, v in sm_metrics.items() if k != "macro_f1"}}

    # ---- 4. Gaussian HMM baseline ----
    try:
        # compact feature subset for HMM stability: 12 dims (top event probs + handcrafted)
        hmm_cols = list(range(min(12, D - 7))) + list(range(D - 5, D - 6 + HAND_DIM - 2)) if False else list(range(min(14, D)))
        hmm = fit_gaussian_hmm([x[:, hmm_cols] for x in trXn], n_states=6, iters=6)
        gtr = hmm_posteriors(hmm, [x[:, hmm_cols] for x in trXn]); gva = hmm_posteriors(hmm, [x[:, hmm_cols] for x in vaXn]); gte = hmm_posteriors(hmm, [x[:, hmm_cols] for x in testXs])
        Gtr = np.concatenate(gtr, 0); Ytr = np.concatenate([y for y in trY], 0)
        state_pos = np.zeros((hmm["n_states"], len(LABELS)), np.float32)
        for k in range(hmm["n_states"]):
            w = Gtr[:, k][:, None]; state_pos[k] = (w * Ytr).sum(0) / max(1e-6, w.sum())
        hv = [g @ state_pos for g in gva]; ht = [g @ state_pos for g in gte]
        ths_h = []
        for li in range(len(LABELS)):
            yv = np.concatenate([y[:, li] for y in vaY]); sv = np.concatenate([p[:, li] for p in hv]); best = None
            for th in np.linspace(0.05, 0.95, 37):
                bm = C.binary_metrics(yv, (sv >= th).astype(int))
                if best is None or bm["f1"] > best[0]: best = (bm["f1"], float(th))
            ths_h.append(best[1])
        Ph = np.concatenate(ht, 0); hm = evaluate_probs(Ph, Yte, ths_h)
        temporal_models["HMM"] = {"states": hmm["n_states"], "thresholds": [round(float(t), 3) for t in ths_h], "macro_f1": hm["macro_f1"], "labels": {k: v for k, v in hm.items() if k != "macro_f1"}}
        log(f"HMM macro_f1={hm['macro_f1']}")
    except Exception as e:
        temporal_models["HMM"] = {"error": repr(e)[:300]}; log(f"HMM error {e!r}")
    results["temporal_models"] = temporal_models
    results["labels"] = LABELS
    results["test_split"] = {"sequences_known": len(known), "sequences_unknown": len(unknown), "ood_sequences": len(ood), "fps": C.FPS, "duration_s_per_sequence": 60}
    # choose recommended temporal model by macro_f1 (unknown split? report both known/unknown separately for each model)
    # split metrics for best model: compute for TCN/GRU? Evaluate per split using saved predictions not retained; store aggregated only + known/unknown quick for best
    results["recommended"] = max([(k, v.get("macro_f1", 0.0)) for k, v in temporal_models.items() if isinstance(v, dict)], key=lambda kv: kv[1])[0]
    C.sj(RES / "temporal_results.json", results)
    log(f"temporal results saved; recommended={results['recommended']}")

    # ---- 5. emotional importance scenarios ----
    ctx_variants = [
        ("normal_small_damage", {"event_known": True, "hp_before": 82, "hp_after": 70, "boss": False, "near_victory": False, "repeated_failures": 0, "confidence": 0.92, "seen_count": 0}, {"sudden_change": 0.2}, 0),
        ("boss_damage", {"event_known": True, "hp_before": 70, "hp_after": 58, "boss": True, "near_victory": False, "repeated_failures": 0, "confidence": 0.90, "seen_count": 0}, {"sudden_change": 0.35}, 1),
        ("low_hp_damage", {"event_known": True, "hp_before": 22, "hp_after": 10, "boss": False, "near_victory": False, "repeated_failures": 0, "confidence": 0.90, "seen_count": 0}, {"sudden_change": 0.55}, 2),
        ("near_victory_crisis", {"event_known": True, "hp_before": 14, "hp_after": 5, "boss": True, "near_victory": True, "repeated_failures": 0, "confidence": 0.88, "seen_count": 0, "time_to_victory_s": 10}, {"sudden_change": 0.7}, 3),
        ("repeated_failure_hit", {"event_known": True, "hp_before": 18, "hp_after": 6, "boss": True, "near_victory": False, "repeated_failures": 3, "confidence": 0.86, "seen_count": 2}, {"sudden_change": 0.6}, 4),
        ("fatal_hit", {"event_known": True, "hp_before": 12, "hp_after": 0, "boss": True, "near_victory": True, "repeated_failures": 1, "confidence": 0.93, "seen_count": 0}, {"sudden_change": 0.8}, 5),
    ]
    seen_order = []
    for name, st, tmp, expect_rank in ctx_variants:
        sc = score_event("attack", st, tmp); seen_order.append((name, sc["importance"], expect_rank))
    # expected monotonic order roughly by context severity: normal < boss < low < repeated_failure < near_victory < fatal (design hypothesis)
    from scipy.stats import spearmanr
    got = [x[1] for x in seen_order]; exp = [x[2] for x in seen_order]
    rho = float(spearmanr(got, exp).correlation)
    base_vals = [baseline_fixed_prior("attack")["importance"] for _ in ctx_variants]
    rho_base = float(spearmanr(base_vals, exp).correlation) if len(set(base_vals)) > 1 else 0.0
    # full event scores with generic default context
    event_scores = {}
    for ev in C.EVENTS:
        st = {"event_known": True, "hp_before": 70, "hp_after": 70 if ev not in ("hp_low", "death", "defeat", "repeated_failure") else 12, "confidence": 0.9, "seen_count": 0}
        if ev == "death" or ev == "defeat": st["hp_after"] = 0
        if ev == "heal": st["hp_before"] = 24; st["hp_after"] = 62
        sc = score_event(ev, st, {"sudden_change": 0.4 if ev in C.IMPORTANT_EVENTS else 0.15}); event_scores[ev] = sc
    # unknown / abstain test
    unknown_sc = score_event("portal_glitch", {"event_known": False, "confidence": 0.2}, {"pattern_break": 0.9})
    low_evidence_cb = score_event("comeback", {"event_known": True, "confidence": 0.8, "hp_before": 20, "hp_after": 22}, {"comeback_evidence": 0.2})
    adapter_demo = {ev: A14.adapt(sc) for ev, sc in list(event_scores.items())[:6]}
    adapter_demo["unknown"] = A14.adapt(unknown_sc)
    # validate gate feature dimension and bounded values
    all_gate = [A14.to_gate_features(sc) for sc in event_scores.values()] + [A14.to_gate_features(unknown_sc)]
    adapter_checks = {"gate_dim_ok": all(len(g) == 22 for g in all_gate), "all_finite": all(all(math.isfinite(v) for v in g) for g in all_gate),
                      "all_in_0_1": all(all(0.0 <= v <= 1.0 for v in g) for g in all_gate),
                      "unknown_hint": A14.to_embodied_hint(unknown_sc), "low_comeback_evidence": low_evidence_cb}
    importance_res = {"schema": "engawa-stage10-importance-v1", "context_variants_same_attack": [{ "name": n, "importance": round(v, 4), "expected_rank": r } for n, v, r in seen_order],
                      "context_spearman": round(rho, 4), "fixed_prior_spearman": round(rho_base, 4),
                      "synthetic_ground_truth": "designed context severity ranking (synthetic, not human label)", "event_scores_default_context": event_scores,
                      "unknown_event": unknown_sc, "low_evidence_comeback": low_evidence_cb, "phase14_adapter_checks": adapter_checks, "phase14_adapter_demo": adapter_demo}
    C.sj(RES / "importance_results.json", importance_res)
    log(f"importance context spearman={rho:.3f} fixed_prior={rho_base:.3f}")

    # ---- 6. async / frequency simulation + long-run virtual streams ----
    async_res = {"schema": "engawa-stage10-async-v1", "note": "simulation using measured per-stage latencies; virtual time, not Android real-time measurement"}
    # measure OCR latency on a few synthetic frames
    ocr_ms = None
    try:
        sample_frames = [unknown[i][0][t] for i in range(min(4, len(unknown))) for t in (4, 12)]
        t0 = time.perf_counter(); texts = [ocr_image(f) for f in sample_frames]; ocr_ms = (time.perf_counter() - t0) * 1000.0 / len(sample_frames)
        async_res["ocr_ms_per_frame"] = round(ocr_ms, 2)
    except Exception as e: async_res["ocr_error"] = repr(e)[:150]
    feat_ms = float(core.get("feature_cpu_ms_per_frame", 5.0))
    qmods = core.get("quantization", {}).get("models", {})
    g_ms = None
    for key in ("static_int8", "fp32"):
        v = qmods.get(key, {})
        if isinstance(v, dict) and v.get("cpu_p95_ms") is not None: g_ms = float(v["cpu_p95_ms"]); break
    g_ms = g_ms or 12.0
    async_res["measured_ms"] = {"features": round(feat_ms, 3), "gameui_net_cpu_p95": round(g_ms, 3), "ocr": round(ocr_ms, 2) if ocr_ms else None}
    # policies per 60s virtual game at 2fps (120 frames)
    policies = {}
    frame_interval_ms = 1000.0 / C.FPS
    for name, freq, g_freq, ocr_every_s in [("fixed_2fps_all_ocr", 2.0, 2.0, 2.0), ("fixed_5fps_scaled", 5.0, 5.0, 1.0),
                                             ("change_driven_2fps", 2.0, 0.5, 5.0), ("change_driven_adaptive_roi_async_ocr", 2.0, 0.25, 15.0)]:
        n_frames = int(60 * freq); g_calls = int(60 * g_freq); ocr_calls = int(60 / ocr_every_s)
        compute_ms = n_frames * feat_ms + g_calls * g_ms + (ocr_calls * (ocr_ms or 100.0))
        policies[name] = {"frames_per_s": freq, "gameui_calls_per_s": g_freq, "ocr_calls_per_min": ocr_calls,
                          "compute_ms_per_60s": round(compute_ms, 1), "compute_fraction_of_wall": round(compute_ms / 60000.0, 4),
                          "gpu_p95_ms": round(g_ms, 3)}
    async_res["policies_per_60s"] = policies
    async_res["interpretation"] = "change-driven/adaptive ROI/async OCR reduces full CNN + OCR invocations; OCR is not duplicated with ML Kit in product (handoff schedules one OCR engine per cadence)"
    C.sj(RES / "async_results.json", async_res)
    log("async simulation saved")

    # long-run virtual integration: 15/30/60 min streams built from varying 60s sequences; event detection with cooldown
    long_res = {"schema": "engawa-stage10-longrun-v1", "note": "VIRTUAL time integration on synthetic streams; not wall-clock real-time device test", "runs": []}
    # binary important threshold tuned on val frames using G imp head
    # use val sequences frame imp probs to tune threshold
    va_imp = np.concatenate([x[:, len(C.EVENTS)] for x in vaXn], 0); va_yimp = np.concatenate([(y.max(1) > 0) & np.array([1 if True else 1]) for y in vaY], 0)
    # truth important frame = any important event? approximate: labels win/loss/danger/heal/comeback/repeated_failure/improvement/advantage? Use event-level meta for long-run instead.
    # event detection: class argmax among IMPORTANT_EVENTS with prob threshold tuned on val sequences against event phase labels (labels danger/heal/win/loss etc.)
    imp_event_indices = [C.EVENT_INDEX[e] for e in C.IMPORTANT_EVENTS]
    for minutes in (15, 30, 60):
        target_frames = minutes * 60 * C.FPS; n_seqs = max(1, target_frames // 120)
        tp = 0; fp = 0; fn = 0; dup = 0; raw_onsets = 0; detections = 0; false_events = 0
        t0 = time.time(); consumed = 0
        cooldown = 4  # 2 seconds at 2fps
        for si in range(n_seqs):
            tpl = templates["test_known"][si % 8] if si % 2 == 0 else templates["test_unknown"][si % 12]
            sc = ["comeback_win", "defeat_repeat", "boss_win", "heal_clutch", "comeback_win", "calm_long"][si % 6]
            seq, labels, evs, meta = make_sequence(tpl, sc, seed=8000 + si * 19, n_frames=120)
            X = seq_frame_features(model, seq); consumed += len(X)
            cls = X[:, :len(C.EVENTS)]; imp_p = X[:, len(C.EVENTS)]
            # rising-edge onset detection with 2 s cooldown; suppresses per-frame duplicate firings
            pred_imp = (imp_p >= 0.35) & (cls[:, imp_event_indices].max(1) >= 0.35)
            onsets = [t for t in range(len(pred_imp)) if pred_imp[t] and (t == 0 or not pred_imp[t - 1])]
            raw_onsets += len(onsets)
            last_det = -10**9; det_events = []
            for t in onsets:
                if t - last_det < cooldown: dup += 1
                else: det_events.append(t); last_det = t
            detections += len(det_events)
            truth_frames = []
            for ev in evs:
                t = ev["t"]
                if ev["event"] in C.IMPORTANT_EVENTS: truth_frames.append((t, ev["event"]))
            used = set()
            for tf, evn in truth_frames:
                match = None
                for pi, pt in enumerate(det_events):
                    if pi not in used and abs(pt - tf) <= 4: match = pi; break
                if match is not None: used.add(match); tp += 1
                else: fn += 1
            fp_ep = max(0, len(det_events) - len(used)); fp += fp_ep; false_events += fp_ep
        duration_min = consumed / C.FPS / 60.0
        prec = tp / max(1, tp + fp); rec = tp / max(1, tp + fn)
        f1 = 2 * prec * rec / max(1e-9, prec + rec)
        run = {"minutes_virtual": minutes, "frames": int(consumed), "duration_min": round(duration_min, 2), "truth_events": tp + fn,
               "tp": tp, "fp": fp, "fn": fn, "precision": round(prec, 4), "recall": round(rec, 4), "f1": round(f1, 4),
               "raw_onsets": raw_onsets, "duplicate_firings": dup, "duplicate_rate": round(dup / max(1, raw_onsets), 4),
               "non_important_false_trigger_per_min": round(false_events / max(1e-9, duration_min), 4),
               "wall_ms": round((time.time() - t0) * 1000.0, 1), "timing": "virtual time (synthetic stream); wall_ms includes rendering+inference on VM"}
        long_res["runs"].append(run); log(f"longrun {minutes}min: P={prec:.3f} R={rec:.3f} dup={run['duplicate_rate']} false/min={run['non_important_false_trigger_per_min']}")
    C.sj(RES / "longrun_results.json", long_res)
    results["async"] = async_res; results["importance_summary"] = {"context_spearman": round(rho, 4), "fixed_prior_spearman": round(rho_base, 4)}
    results["longrun"] = long_res
    results["elapsed_s"] = round(time.time() - LOG_START, 1)
    C.sj(RES / "temporal_results.json", results)
    log("TEMPORAL_DONE " + json.dumps({"elapsed_s": results["elapsed_s"], "recommended": results["recommended"]}))

if __name__ == "__main__":
    main()

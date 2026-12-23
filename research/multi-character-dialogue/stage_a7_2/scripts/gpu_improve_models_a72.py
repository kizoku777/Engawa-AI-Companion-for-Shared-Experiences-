#!/usr/bin/env python3
"""Stage A7.2 GPU model-improvement study (T4, synthetic latent weak labels).

Audits and improves on A7 mlp_h64 baseline:
- latent-variable synthetic data (not deterministic template rules; no A7 outputs/A6 data)
- scaling 5k / 20k / 50k / 100k train rows
- shared MLP baseline vs per-task MLP vs shared trunk+adapters vs on-device feature subset
- GRU sequence model for temporal decisions vs MLP at final timestep
- rule baseline + calibrated confidence fallback (temperature scaling, ECE, critical misses)
GBDT is trained separately on CPU using the same frozen data generator.
"""
from __future__ import annotations
import csv
import json
import math
import time
from pathlib import Path
import numpy as np
import torch
import torch.nn as nn

OUT = Path("/content/engawa_a72_gpu")
OUT.mkdir(parents=True, exist_ok=True)
SEED = 20261223
torch.manual_seed(SEED); np.random.seed(SEED)

FEATURES = [
    "screen_change_magnitude", "time_since_last_speech_norm", "user_present", "user_is_question",
    "user_urgency", "current_speaker_is_A", "duo_mode", "recent_utterance_len_norm",
    "repetition_similarity", "memory_relevance", "relationship_closeness", "persona_consistency_risk",
    "screen_hud_present", "event_important", "quiet_scene", "lookahead_age_norm", "prefetch_lines_norm",
    "semantic_delta", "last_api_age_norm", "api_calls_last_min_norm", "emotion_A_valence", "emotion_A_arousal",
    "emotion_B_valence", "emotion_B_arousal", "relationship_tension", "genre_game", "genre_daily",
    "ocr_new_token_ratio", "comm_delay_norm", "cancel_requested", "speaker_consistency", "pending_lines_valid",
    "recent_failure", "topic_shift_prob", "last_speaker_is_A", "grounding_evidence", "user_priority_rank",
    "interrupt_pending", "format_failure_prob", "recent_context_tokens_norm",
]
NF = len(FEATURES)
ANDROID_UNAVAILABLE = ["ocr_new_token_ratio", "comm_delay_norm", "prefetch_lines_norm", "recent_context_tokens_norm"]
ANDROID_IDX = [i for i, n in enumerate(FEATURES) if n not in ANDROID_UNAVAILABLE]
TASKS = [
    ("R1_dialogue_quality", "binary"), ("R2_banter_quality", "binary"), ("R3_turn_taking", "binary"),
    ("R4_speech_timing", "binary"), ("R5_lookahead_validity", "binary"), ("R6_semantic_replan", "binary"),
    ("R7_memory_relevance", "binary"), ("R8_persona_consistency", "binary"), ("R9_relationship_context", "binary"),
    ("R10_grounding", "binary"), ("R11_repetition", "binary"), ("R12_api_invocation", "binary"),
    ("R13_nonverbal_reaction", "binary"), ("R14_dynamic_batch", "4class"),
]
TEMPORAL_TASKS = ["R3_turn_taking", "R4_speech_timing", "R5_lookahead_validity", "R6_semantic_replan",
                  "R12_api_invocation", "R13_nonverbal_reaction", "R14_dynamic_batch"]
TASK_KIND = dict(TASKS)


def _clip(v):
    return np.clip(v, 0.0, 1.0).astype(np.float32)


def gen_latent(n, seed, ood=False):
    rng = np.random.default_rng(seed)
    def beta(a, b):
        return rng.beta(a, b, n)
    lat = {}
    if not ood:
        lat["q"] = beta(2.2, 2.0); lat["b"] = beta(2.0, 2.2); lat["u"] = beta(1.8, 2.4); lat["imp"] = beta(2.0, 2.4)
        lat["rep"] = beta(1.4, 3.0); lat["mem"] = beta(2.0, 2.2); lat["rel"] = beta(2.4, 2.0); lat["per"] = beta(1.5, 2.8)
        lat["eng"] = beta(2.2, 2.2); lat["look"] = beta(2.2, 2.0); lat["sem"] = beta(1.8, 2.4); lat["ground"] = beta(2.4, 2.0)
        lat["quiet_p"] = 0.15
    else:
        lat["q"] = beta(1.8, 2.4); lat["b"] = beta(1.7, 2.6); lat["u"] = beta(2.8, 1.8); lat["imp"] = beta(2.6, 1.9)
        lat["rep"] = beta(1.8, 2.3); lat["mem"] = beta(1.8, 2.4); lat["rel"] = beta(2.2, 2.2); lat["per"] = beta(1.8, 2.2)
        lat["eng"] = beta(2.6, 1.9); lat["look"] = beta(1.8, 2.4); lat["sem"] = beta(2.3, 1.9); lat["ground"] = beta(2.0, 2.2)
        lat["quiet_p"] = 0.25
    return lat, rng


def gen_features(lat, rng, n):
    nz = lambda s: rng.normal(0, s, n)
    c = _clip
    x = np.zeros((n, NF), dtype=np.float32)
    x[:, 0] = c(lat["imp"] + 0.25 * lat["eng"] + nz(0.12))                    # screen_change
    x[:, 1] = c(1.0 - lat["eng"] + 0.3 * lat["u"] + nz(0.12))                  # time since last speech
    x[:, 2] = (lat["u"] + nz(0.14) > 0.55).astype(np.float32)                  # user present
    x[:, 3] = (x[:, 2] * (rng.random(n) < (0.35 + 0.45 * lat["u"]))).astype(np.float32)
    x[:, 4] = c(lat["u"] + 0.2 * lat["imp"] + nz(0.10))
    x[:, 5] = (rng.random(n) < 0.5).astype(np.float32)
    x[:, 6] = (rng.random(n) < 0.5).astype(np.float32)
    x[:, 7] = c(0.3 + 0.3 * lat["rel"] + 0.25 * nz(0.2) + 0.2 * lat["b"])
    x[:, 8] = c(lat["rep"] + 0.15 * lat["sem"] + nz(0.10))                     # repetition similarity
    x[:, 9] = c(lat["mem"] + 0.25 * lat["rel"] + nz(0.10))
    x[:, 10] = c(lat["rel"] + nz(0.10))
    x[:, 11] = c(lat["per"] + 0.2 * lat["rep"] + nz(0.10))
    x[:, 12] = (lat["ground"] + nz(0.15) > 0.45).astype(np.float32)
    x[:, 13] = c(lat["imp"] * (0.6 + 0.4 * lat["eng"]) + nz(0.10))
    x[:, 14] = (rng.random(n) < lat["quiet_p"]).astype(np.float32)
    x[:, 15] = c(lat["look"] + nz(0.12))
    x[:, 16] = rng.integers(0, 5, n) / 4.0
    x[:, 17] = c(lat["sem"] + 0.2 * lat["imp"] + nz(0.10))
    x[:, 18] = c(lat["eng"] + nz(0.15))
    x[:, 19] = c(0.15 + 0.5 * lat["u"] + 0.2 * nz(0.2))
    x[:, 20] = np.clip(lat["q"] * 2 - 1 + nz(0.2), -1, 1)
    x[:, 21] = c(lat["u"] * 0.6 + lat["imp"] * 0.4 + nz(0.1))
    x[:, 22] = np.clip(lat["rel"] * 2 - 1 + nz(0.2), -1, 1)
    x[:, 23] = c(lat["per"] * 0.5 + lat["b"] * 0.5 + nz(0.1))
    x[:, 24] = c(1.0 - lat["rel"] + 0.2 * lat["per"] + nz(0.08))
    x[:, 25] = (rng.random(n) < 0.75).astype(np.float32)
    x[:, 26] = (rng.random(n) < 0.25).astype(np.float32)
    x[:, 27] = c(lat["ground"] + nz(0.12))
    x[:, 28] = c(lat["eng"] + nz(0.16))                                       # comm delay proxy (unavailable)
    x[:, 29] = (rng.random(n) < 0.12).astype(np.float32)
    x[:, 30] = c(lat["q"] + 0.2 * nz(0.2))
    x[:, 31] = c(lat["look"] + nz(0.15))
    x[:, 32] = (rng.random(n) < 0.1).astype(np.float32)
    x[:, 33] = c(lat["sem"] + 0.3 * lat["u"] + nz(0.10))
    x[:, 34] = (rng.random(n) < 0.5).astype(np.float32)
    x[:, 35] = c(lat["ground"] + nz(0.10))
    x[:, 36] = c(lat["u"] * 0.6 + 0.3 * lat["imp"] + 0.2 * nz(0.2))           # user_priority_rank
    x[:, 37] = (rng.random(n) < (0.08 + 0.35 * lat["u"])).astype(np.float32)
    x[:, 28] = np.clip(x[:, 28] + (0.0 if True else 0), 0, 1)
    x[:, 38] = c(lat["rep"] * 0.5 + 0.2 * nz(0.3) + 0.15)
    x[:, 39] = c(0.2 + 0.6 * lat["rel"] + 0.2 * nz(0.2))
    return x


def gen_labels(lat, rng, n):
    g = lambda s: rng.normal(0, s, n)
    q, b, u, imp, rep, mem, rel, per, eng, look, sem, ground = [lat[k] for k in
        ["q", "b", "u", "imp", "rep", "mem", "rel", "per", "eng", "look", "sem", "ground"]]
    y = {}
    y["R1_dialogue_quality"] = (q + 0.35 * ground - 0.35 * rep - 0.25 * per + g(0.12) > 0.52).astype(np.int64)
    y["R2_banter_quality"] = (b + 0.3 * rel - 0.3 * rep + 0.15 * q + g(0.12) > 0.52).astype(np.int64)
    y["R3_turn_taking"] = (0.6 * b + 0.3 * u - 0.3 * rel + 0.3 * g(0.15) + 0.5 * (rel - 0.5) > 0.18).astype(np.int64)
    y["R4_speech_timing"] = (eng + 0.45 * u + 0.25 * imp - 0.4 * rep + g(0.12) > 0.66).astype(np.int64)
    y["R5_lookahead_validity"] = (look - 0.35 * sem - 0.35 * u + 0.2 * ground + g(0.12) > 0.35).astype(np.int64)
    y["R6_semantic_replan"] = (sem + 0.35 * imp + 0.35 * u - 0.2 * look + g(0.12) > 0.72).astype(np.int64)
    y["R7_memory_relevance"] = (mem + 0.25 * rel - 0.3 * rep + g(0.12) > 0.55).astype(np.int64)
    y["R8_persona_consistency"] = (1.0 - per + 0.2 * q + 0.15 * ground + g(0.12) > 0.62).astype(np.int64)
    y["R9_relationship_context"] = (rel - 0.3 * sem + 0.2 * mem + g(0.12) > 0.52).astype(np.int64)
    y["R10_grounding"] = (ground + 0.2 * imp - 0.3 * rep + g(0.11) > 0.52).astype(np.int64)
    y["R11_repetition"] = (rep + 0.2 * sem + g(0.10) > 0.58).astype(np.int64)
    y["R12_api_invocation"] = (0.55 * eng + 0.55 * u + 0.35 * imp + 0.25 * sem - 0.45 * rep + 0.25 * look + g(0.12) > 0.95).astype(np.int64)
    y["R13_nonverbal_reaction"] = (0.55 * imp + 0.45 * eng + 0.3 * rel + 0.2 * u - 0.3 * rep + g(0.12) > 0.75).astype(np.int64)
    score = 1.2 * imp + 0.9 * u + 0.7 * eng - 1.0 * rep + 0.3 * sem + g(0.12)
    y["R14_dynamic_batch"] = np.digitize(score, [0.55, 1.05, 1.5]).astype(np.int64)
    return y


def gen_dataset(n, seed, ood=False):
    lat, rng = gen_latent(n, seed, ood)
    return gen_features(lat, rng, n), gen_labels(lat, rng, n)


def rule_predict(x):
    def b(cond): return cond.astype(np.int64)
    out = {}
    # simple heuristic thresholds on observable proxies (no latent access)
    out["R1_dialogue_quality"] = b((x[:, 35] > 0.5) & (x[:, 8] < 0.62) & (x[:, 11] < 0.62))
    out["R2_banter_quality"] = b((x[:, 6] > 0.5) & (x[:, 0] > 0.42) & (x[:, 14] < 0.5))
    out["R3_turn_taking"] = b((x[:, 10] > 0.5) | (x[:, 6] > 0.6))
    out["R4_speech_timing"] = b((x[:, 1] > 0.55) | (x[:, 4] > 0.6) | (x[:, 13] > 0.65))
    out["R5_lookahead_validity"] = b((x[:, 15] > 0.5) & (x[:, 17] < 0.58) & (x[:, 2] < 0.55))
    out["R6_semantic_replan"] = b((x[:, 17] > 0.62) | (x[:, 13] > 0.68))
    out["R7_memory_relevance"] = b((x[:, 9] > 0.55) & (x[:, 8] < 0.62))
    out["R8_persona_consistency"] = b((x[:, 30] > 0.52) & (x[:, 11] < 0.6))
    out["R9_relationship_context"] = b((x[:, 10] > 0.52) & (x[:, 24] < 0.55))
    out["R10_grounding"] = b((x[:, 35] > 0.52) & (x[:, 8] < 0.68))
    out["R11_repetition"] = b(x[:, 8] > 0.62)
    out["R12_api_invocation"] = b((x[:, 2] > 0.5) | ((x[:, 0] > 0.55) & (x[:, 14] < 0.5)) | (x[:, 13] > 0.7))
    out["R13_nonverbal_reaction"] = b((x[:, 13] > 0.55) | ((x[:, 21] > 0.6) & (x[:, 0] > 0.5)))
    out["R14_dynamic_batch"] = np.digitize(1.2 * x[:, 13] + 0.9 * x[:, 4] + 0.7 * x[:, 1] - 1.0 * x[:, 8], [0.55, 1.05, 1.5]).astype(np.int64)
    return out


class SharedMLP(nn.Module):
    def __init__(self, in_dim=NF, hidden=64, dropout=0.05):
        super().__init__()
        self.trunk = nn.Sequential(nn.Linear(in_dim, hidden), nn.ReLU(), nn.Dropout(dropout), nn.Linear(hidden, hidden), nn.ReLU())
        self.heads = nn.ModuleList([nn.Linear(hidden, 1 if k == "binary" else 4) for _, k in TASKS])
    def forward(self, x):
        z = self.trunk(x); return [h(z) for h in self.heads]


class PerTaskMLP(nn.Module):
    def __init__(self, in_dim=NF, h1=32, h2=16):
        super().__init__()
        self.mlps = nn.ModuleList([nn.Sequential(nn.Linear(in_dim, h1), nn.ReLU(), nn.Linear(h1, h2), nn.ReLU(), nn.Linear(h2, 1 if k == "binary" else 4)) for _, k in TASKS])
    def forward(self, x):
        return [m(x) for m in self.mlps]


class AdapterHead(nn.Module):
    def __init__(self, d=96, a=16, out=1):
        super().__init__()
        self.down = nn.Linear(d, a); self.up = nn.Linear(a, d); self.head = nn.Linear(d, out); self.act = nn.ReLU()
    def forward(self, z):
        z2 = z + self.up(self.act(self.down(z)))
        return self.head(z2)


class SharedAdapterMLP(nn.Module):
    def __init__(self, in_dim=NF, hidden=96, adapter=16):
        super().__init__()
        self.trunk = nn.Sequential(nn.Linear(in_dim, hidden), nn.ReLU(), nn.Linear(hidden, hidden), nn.ReLU())
        self.heads = nn.ModuleList([AdapterHead(hidden, adapter, 1 if k == "binary" else 4) for _, k in TASKS])
    def forward(self, x):
        z = self.trunk(x); return [h(z) for h in self.heads]


class GRUModel(nn.Module):
    def __init__(self, in_dim=NF, hidden=48, tasks=None):
        super().__init__()
        self.tasks = tasks or TEMPORAL_TASKS
        self.gru = nn.GRU(in_dim, hidden, batch_first=True)
        self.heads = nn.ModuleDict({n: nn.Linear(hidden, 1 if TASK_KIND[n] == "binary" else 4) for n in self.tasks})
    def forward(self, x):
        z, _ = self.gru(x)
        z = z[:, -1, :]
        return [self.heads[n](z) for n in self.tasks]


def train_multitask(model, x_tr, y_tr, x_dev, y_dev, device, epochs=12, lr=3e-3, batch=512, loss_weights=None, seq=False):
    model = model.to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
    bce = nn.BCEWithLogitsLoss(); ce = nn.CrossEntropyLoss()
    xt = torch.from_numpy(x_tr).to(device); xd = torch.from_numpy(x_dev).to(device)
    if seq:
        names = model.tasks
        yt = {k: torch.from_numpy(y_tr[k]).to(device) for k in names}
        yd = {k: torch.from_numpy(y_dev[k]).to(device) for k in names}
    else:
        names = [n for n, _ in TASKS]
        yt = {k: torch.from_numpy(v).to(device) for k, v in y_tr.items()}
        yd = {k: torch.from_numpy(v).to(device) for k, v in y_dev.items()}
    n = len(xt); history = []; best = None
    lw = loss_weights or {}
    for ep in range(epochs):
        model.train(); perm = torch.randperm(n, device=device); tot = 0.0; steps = 0
        for s in range(0, n, batch):
            idx = perm[s:s + batch]; opt.zero_grad()
            outs = model(xt[idx])
            loss = 0.0
            for j, name in enumerate(names):
                w = float(lw.get(name, 1.0))
                if TASK_KIND[name] == "binary":
                    loss = loss + w * bce(outs[j].squeeze(-1), yt[name][idx].float())
                else:
                    loss = loss + w * ce(outs[j], yt[name][idx])
            loss = loss / len(names); loss.backward(); opt.step(); tot += float(loss.item()); steps += 1
        model.eval()
        with torch.no_grad():
            dl = 0.0; outs = model(xd)
            for j, name in enumerate(names):
                if TASK_KIND[name] == "binary":
                    dl += float(bce(outs[j].squeeze(-1), yd[name].float()).item())
                else:
                    dl += float(ce(outs[j], yd[name]).item())
            dl /= len(names)
        history.append({"epoch": ep + 1, "train_loss": round(tot / max(1, steps), 4), "dev_loss": round(dl, 4)})
        if best is None or dl < best[0]:
            best = (dl, ep + 1, {k: v.detach().cpu().clone() for k, v in model.state_dict().items()})
    model.load_state_dict(best[2])
    return model, {"best_epoch": best[1], "best_dev_loss": round(best[0], 4), "history": history}


def _bin_metrics(y, prob, threshold=0.5):
    y = np.asarray(y); pred = (prob >= threshold).astype(np.int64)
    acc = float(np.mean(pred == y))
    tp = int(((pred == 1) & (y == 1)).sum()); fp = int(((pred == 1) & (y == 0)).sum()); fn = int(((pred == 0) & (y == 1)).sum())
    prec = tp / max(1, tp + fp); rec = tp / max(1, tp + fn)
    f1 = 2 * prec * rec / max(1e-9, prec + rec)
    return {"accuracy": round(acc, 4), "f1": round(f1, 4), "precision": round(prec, 4), "recall": round(rec, 4),
            "positive_rate_true": round(float(y.mean()), 4), "positive_rate_pred": round(float(pred.mean()), 4)}


def _macro_f1(y, pred, classes=4):
    y = np.asarray(y); pred = np.asarray(pred); f1s = []
    for c in range(classes):
        tp = int(((pred == c) & (y == c)).sum()); fp = int(((pred == c) & (y != c)).sum()); fn = int(((pred != c) & (y == c)).sum())
        if tp + fp + fn == 0: continue
        p = tp / max(1, tp + fp); r = tp / max(1, tp + fn); f1s.append(2 * p * r / max(1e-9, p + r))
    return round(float(np.mean(f1s)) if f1s else 0.0, 4)


def _ece(y, prob, bins=10):
    y = np.asarray(y); prob = np.asarray(prob); e = 0.0
    for b in range(bins):
        lo, hi = b / bins, (b + 1) / bins
        m = (prob >= lo) & (prob < hi if b < bins - 1 else prob <= hi)
        if m.sum() == 0: continue
        e += m.mean() * abs(y[m].mean() - prob[m].mean())
    return round(float(e), 4)


def collect_logits(model, x, device, seq=False):
    model.eval()
    with torch.no_grad():
        if seq:
            xt = torch.from_numpy(x).to(device); outs = [o.detach().cpu() for o in model(xt)]
            names = model.tasks
        else:
            xt = torch.from_numpy(x).to(device); outs = [o.detach().cpu() for o in model(xt)]
            names = [n for n, _ in TASKS]
    return {n: outs[j] for j, n in enumerate(names)}


def predict_from_logits(logits, rule=None, temp=1.0, fallback_thresh=0.65):
    preds = {}; probs = {}; covers = {}
    for name, kind in TASKS:
        if name not in logits: continue
        lg = logits[name] / float(temp) if temp != 1.0 else logits[name]
        if kind == "binary":
            p = torch.sigmoid(lg.squeeze(-1)).numpy(); pr = (p >= 0.5).astype(np.int64); conf = np.maximum(p, 1 - p); probs[name] = p
        else:
            p = torch.softmax(lg, dim=1).numpy(); pr = p.argmax(1); conf = p.max(1); probs[name] = p
        if rule is not None:
            rp = rule[name]; cover = conf >= fallback_thresh
            preds[name] = np.where(cover, pr, rp); covers[name] = cover
        else:
            preds[name] = pr
    return preds, probs, covers


def evaluate_all(model, x, labels, device, rule=None, temp=1.0, fallback_thresh=0.65, names=None):
    logits = collect_logits(model, x, device)
    preds, probs, covers = predict_from_logits(logits, rule, temp, fallback_thresh)
    out = {}; f1s = []
    for name, kind in TASKS:
        if name not in preds: continue
        y = labels[name]; pr = preds[name]
        if kind == "binary":
            if rule is None:
                m = _bin_metrics(y, probs[name], 0.5)
                m["accuracy"] = round(float(np.mean(pr == y)), 4)
                f1s.append(m["f1"])
            else:
                model_metrics = _bin_metrics(y, probs[name], 0.5)
                fb_acc = round(float(np.mean(pr == y)), 4)
                fb_f1 = _bin_f1(pr, y)
                cover = covers[name]
                pos = y == 1
                m = {"accuracy": fb_acc, "f1": fb_f1, "fallback_coverage": round(float(cover.mean()), 4),
                     "fallback_accuracy": fb_acc, "fallback_f1": fb_f1,
                     "model_accuracy": model_metrics["accuracy"], "model_f1": model_metrics["f1"],
                     "false_negative_rate_positive": round(float(np.mean(pr[pos] == 0)), 4) if pos.sum() else None,
                     "model_false_negative_rate_positive": round(float(np.mean((probs[name][pos] < 0.5).astype(int))), 4) if pos.sum() else None,
                     "rule_accuracy": round(float(np.mean(rule[name] == y)), 4)}
                f1s.append(fb_f1)
        else:
            m = {"accuracy": round(float(np.mean(pr == y)), 4), "macro_f1": _macro_f1(y, pr)}
            if rule is not None:
                m["fallback_coverage"] = round(float(covers[name].mean()), 4)
                m["fallback_accuracy"] = m["accuracy"]
                m["fallback_macro_f1"] = m["macro_f1"]
                m["rule_accuracy"] = round(float(np.mean(rule[name] == y)), 4)
            f1s.append(m["macro_f1"])
        out[name] = m
    mean_acc = round(float(np.mean([out[n]["accuracy"] for n in out])), 4)
    mean_f1 = round(float(np.mean(f1s)), 4)
    return {"mean_accuracy": mean_acc, "mean_f1": mean_f1, "per_task": out}


def _bin_f1(pred, y):
    pred = np.asarray(pred); y = np.asarray(y)
    tp = int(((pred == 1) & (y == 1)).sum()); fp = int(((pred == 1) & (y == 0)).sum()); fn = int(((pred == 0) & (y == 1)).sum())
    p = tp / max(1, tp + fp); r = tp / max(1, tp + fn)
    return round(2 * p * r / max(1e-9, p + r), 4)


def calibrate_temperature(model, x_dev, y_dev, device):
    logits = collect_logits(model, x_dev, device)
    ts = []
    for name, kind in TASKS:
        if kind != "binary": continue
        lg = logits[name].squeeze(-1).numpy().astype(np.float64); y = y_dev[name].astype(np.float64)
        best = (1e9, 1.0)
        for T in np.linspace(0.6, 2.0, 29):
            p = 1.0 / (1.0 + np.exp(-lg / T))
            p = np.clip(p, 1e-7, 1 - 1e-7)
            nll = -float(np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))
            if nll < best[0]: best = (nll, float(T))
        ts.append((name, best[1]))
    return ts


def gen_seq_dataset(n, seed, ood=False):
    lat, rng = gen_latent(n, seed, ood)
    nz = lambda s: rng.normal(0, s, (n, 4))
    # generate simple AR(1) latents over T=4 so temporal history matters
    keys = ["q", "b", "u", "imp", "rep", "rel", "eng", "look", "sem", "ground"]
    seq_lat = {}
    for k in keys:
        base = lat[k]
        arr = np.zeros((n, 4), dtype=np.float32)
        for t in range(4):
            if t == 0:
                arr[:, t] = np.clip(base + rng.normal(0, 0.08, n), 0.02, 0.98)
            else:
                arr[:, t] = np.clip(0.8 * arr[:, t - 1] + 0.2 * base + rng.normal(0, 0.05, n), 0.02, 0.98)
        seq_lat[k] = arr
    x = np.zeros((n, 4, NF), dtype=np.float32)
    for t in range(4):
        lt = {k: seq_lat[k][:, t] if k in seq_lat else lat[k] for k in lat}
        x[:, t, :] = gen_features(lt, rng, n)
    # labels depend on final step plus short trend for some tasks
    lt = {k: seq_lat[k][:, 3] if k in seq_lat else lat[k] for k in lat}
    y = gen_labels(lt, rng, n)
    return x, y, seq_lat


def main():
    t0 = time.time(); device = "cuda" if torch.cuda.is_available() else "cpu"
    gpu_name = torch.cuda.get_device_name(0) if device == "cuda" else "CPU"
    props = torch.cuda.get_device_properties(0) if device == "cuda" else None
    print("GPU_CHECK", device, gpu_name, torch.__version__, flush=True)
    if device == "cuda": torch.cuda.reset_peak_memory_stats()
    # frozen datasets (iid + ood)
    x_dev, y_dev = gen_dataset(5000, SEED + 2, False)
    x_iid, y_iid = gen_dataset(5000, SEED + 3, False)
    x_ood, y_ood = gen_dataset(5000, SEED + 4, True)
    rule = rule_predict
    rule_iid = rule(x_iid); rule_ood = rule(x_ood)
    def rule_mean(preds, ys):
        vals = []
        for n, k in TASKS:
            if k == "binary":
                vals.append(float(np.mean(preds[n] == ys[n])))
            else:
                vals.append(float(np.mean(preds[n] == ys[n])))
        return round(float(np.mean(vals)), 4)
    results = {"rule_baseline": {"iid_mean_accuracy": rule_mean(rule_iid, y_iid), "ood_mean_accuracy": rule_mean(rule_ood, y_ood),
                                 "per_task_ood_accuracy": {n: round(float(np.mean(rule_ood[n] == y_ood[n])), 4) for n, _ in TASKS}}}
    models_dir = OUT / "models"; models_dir.mkdir(exist_ok=True)
    comp_rows = []
    saved_meta = {}
    # --- scaling curve for shared MLP h64 ---
    scaling = {}
    for n in (5000, 20000, 50000, 100000):
        xtr, ytr = gen_dataset(n, SEED + 1, False)
        ts = time.time()
        model, tr = train_multitask(SharedMLP(), xtr, ytr, x_dev, y_dev, device, epochs=10, lr=3e-3)
        train_s = round(time.time() - ts, 2)
        iid = evaluate_all(model, x_iid, y_iid, device, rule=None)
        ood = evaluate_all(model, x_ood, y_ood, device, rule=None)
        # plain iid/ood without rule fallback
        scaling[str(n)] = {"n_train": n, "train_s": train_s, "best_epoch": tr["best_epoch"], "best_dev_loss": tr["best_dev_loss"],
                           "iid_mean_accuracy": iid["mean_accuracy"], "iid_mean_f1": iid["mean_f1"],
                           "ood_mean_accuracy": ood["mean_accuracy"], "ood_mean_f1": ood["mean_f1"]}
        if n == 50000:
            # calibrate + full metrics
            temp_list = calibrate_temperature(model, x_dev, y_dev, device)
            temp_global = round(float(np.median([t for _, t in temp_list])), 3)
            logits_iid = collect_logits(model, x_iid, device); logits_ood = collect_logits(model, x_ood, device)
            ece_raw = []; ece_cal = []
            for name, k in TASKS:
                if k != "binary": continue
                y = y_ood[name]; p = torch.sigmoid(logits_ood[name].squeeze(-1)).numpy()
                ece_raw.append(_ece(y, p)); ece_cal.append(_ece(y, 1 / (1 + np.exp(-logits_ood[name].squeeze(-1).numpy() / temp_global))))
            # fallback evaluation with rule
            fb = evaluate_all(model, x_ood, y_ood, device, rule_ood, temp=temp_global, fallback_thresh=0.65)
            plain = evaluate_all(model, x_ood, y_ood, device, rule=None, temp=1.0)
            results["shared_mlp_h64_50k"] = {
                "params": int(sum(p.numel() for p in model.parameters())),
                "size_float32_kb": round(sum(p.numel() for p in model.parameters()) * 4 / 1024, 2),
                "est_int8_kb": round(sum(p.numel() for p in model.parameters()) / 1024 + 0.3, 2),
                "train_s": train_s, "best_epoch": tr["best_epoch"], "best_dev_loss": tr["best_dev_loss"],
                "history": tr["history"], "iid": iid, "ood": plain,
                "temperature_scaling": {"per_task": [{"task": n, "T": round(t, 3)} for n, t in temp_list], "global_T_median": temp_global},
                "calibration_ece_binary_mean_ood_raw": round(float(np.mean(ece_raw)), 4),
                "calibration_ece_binary_mean_ood_calibrated": round(float(np.mean(ece_cal)), 4),
                "fallback_rule_thresh_0.65_ood": fb,
                "fallback_ood_mean_accuracy": fb.get("mean_accuracy"), "fallback_ood_mean_f1": fb.get("mean_f1"),
            }
            torch.save({"state_dict": model.state_dict(), "features": FEATURES, "tasks": TASKS, "seed": SEED}, models_dir / "shared_mlp_h64_50k.pt")
            comp_rows.append({"model": "shared_mlp_h64_50k", "params": results["shared_mlp_h64_50k"]["params"],
                              "size_float32_kb": results["shared_mlp_h64_50k"]["size_float32_kb"],
                              "iid_mean_accuracy": iid["mean_accuracy"], "iid_mean_f1": iid["mean_f1"],
                              "ood_mean_accuracy": plain["mean_accuracy"], "ood_mean_f1": plain["mean_f1"],
                              "fallback_ood_accuracy": fb.get("mean_accuracy"), "ece_ood_raw": results["shared_mlp_h64_50k"]["calibration_ece_binary_mean_ood_raw"],
                              "ece_ood_calibrated": results["shared_mlp_h64_50k"]["calibration_ece_binary_mean_ood_calibrated"],
                              "train_s": train_s, "note": "A7 architecture baseline retrained on A7.2 latent synthetic 50k"})
        del xtr, ytr, model
        if device == "cuda": torch.cuda.empty_cache()
    results["scaling_shared_mlp_h64"] = scaling

    # --- main 50k dataset for other architectures ---
    x_tr, y_tr = gen_dataset(50000, SEED + 1, False)
    # per-task MLP
    ts = time.time()
    ptm, tr = train_multitask(PerTaskMLP(), x_tr, y_tr, x_dev, y_dev, device, epochs=10, lr=3e-3)
    pt_train = round(time.time() - ts, 2)
    pt_iid = evaluate_all(ptm, x_iid, y_iid, device, rule=None)
    pt_ood = evaluate_all(ptm, x_ood, y_ood, device, rule=None)
    pt_params = int(sum(p.numel() for p in ptm.parameters()))
    results["per_task_mlp_h32"] = {"params": pt_params, "size_float32_kb": round(pt_params * 4 / 1024, 2), "train_s": pt_train,
                                   "best_epoch": tr["best_epoch"], "iid": pt_iid, "ood": pt_ood}
    torch.save({"state_dict": ptm.state_dict(), "features": FEATURES, "tasks": TASKS, "seed": SEED}, models_dir / "per_task_mlp.pt")
    comp_rows.append({"model": "per_task_mlp_h32", "params": pt_params, "size_float32_kb": round(pt_params * 4 / 1024, 2),
                      "iid_mean_accuracy": pt_iid["mean_accuracy"], "iid_mean_f1": pt_iid["mean_f1"],
                      "ood_mean_accuracy": pt_ood["mean_accuracy"], "ood_mean_f1": pt_ood["mean_f1"],
                      "fallback_ood_accuracy": None, "ece_ood_raw": None, "ece_ood_calibrated": None, "train_s": pt_train,
                      "note": "14 separate MLPs"})
    del ptm

    # adapter model
    ts = time.time()
    adm, tr = train_multitask(SharedAdapterMLP(), x_tr, y_tr, x_dev, y_dev, device, epochs=10, lr=2.5e-3)
    ad_train = round(time.time() - ts, 2)
    ad_iid = evaluate_all(adm, x_iid, y_iid, device, rule=None)
    ad_ood = evaluate_all(adm, x_ood, y_ood, device, rule=None)
    ad_params = int(sum(p.numel() for p in adm.parameters()))
    results["shared_trunk_adapter"] = {"params": ad_params, "size_float32_kb": round(ad_params * 4 / 1024, 2), "train_s": ad_train,
                                       "best_epoch": tr["best_epoch"], "iid": ad_iid, "ood": ad_ood}
    torch.save({"state_dict": adm.state_dict(), "features": FEATURES, "tasks": TASKS, "seed": SEED}, models_dir / "shared_adapter.pt")
    comp_rows.append({"model": "shared_trunk_adapter", "params": ad_params, "size_float32_kb": round(ad_params * 4 / 1024, 2),
                      "iid_mean_accuracy": ad_iid["mean_accuracy"], "iid_mean_f1": ad_iid["mean_f1"],
                      "ood_mean_accuracy": ad_ood["mean_accuracy"], "ood_mean_f1": ad_ood["mean_f1"],
                      "fallback_ood_accuracy": None, "ece_ood_raw": None, "ece_ood_calibrated": None, "train_s": ad_train,
                      "note": "shared trunk h96 + per-task bottleneck adapters"})
    del adm

    # on-device feature subset
    x_tr_sub = x_tr[:, ANDROID_IDX]; x_dev_sub = x_dev[:, ANDROID_IDX]; x_iid_sub = x_iid[:, ANDROID_IDX]; x_ood_sub = x_ood[:, ANDROID_IDX]
    ts = time.time()
    subm, tr = train_multitask(SharedMLP(in_dim=len(ANDROID_IDX)), x_tr_sub, y_tr, x_dev_sub, y_dev, device, epochs=10, lr=3e-3)
    sub_train = round(time.time() - ts, 2)
    sub_iid = evaluate_all(subm, x_iid_sub, y_iid, device, rule=None)
    sub_ood = evaluate_all(subm, x_ood_sub, y_ood, device, rule=None)
    sub_params = int(sum(p.numel() for p in subm.parameters()))
    results["on_device_subset_mlp_h64"] = {"params": sub_params, "size_float32_kb": round(sub_params * 4 / 1024, 2), "train_s": sub_train,
                                           "best_epoch": tr["best_epoch"], "features_in": len(ANDROID_IDX), "iid": sub_iid, "ood": sub_ood,
                                           "dropped_features": ANDROID_UNAVAILABLE}
    comp_rows.append({"model": "on_device_subset_mlp_h64", "params": sub_params, "size_float32_kb": round(sub_params * 4 / 1024, 2),
                      "iid_mean_accuracy": sub_iid["mean_accuracy"], "iid_mean_f1": sub_iid["mean_f1"],
                      "ood_mean_accuracy": sub_ood["mean_accuracy"], "ood_mean_f1": sub_ood["mean_f1"],
                      "fallback_ood_accuracy": None, "ece_ood_raw": None, "ece_ood_calibrated": None, "train_s": sub_train,
                      "note": f"only {len(ANDROID_IDX)} on-device-available features; dropped {ANDROID_UNAVAILABLE}"})
    del subm, x_tr_sub, x_dev_sub, x_iid_sub, x_ood_sub

    # --- GRU sequence temporal comparison ---
    ts = time.time()
    xs_tr, ys_tr, _ = gen_seq_dataset(20000, SEED + 11, False)
    xs_dev, ys_dev, _ = gen_seq_dataset(3000, SEED + 12, False)
    xs_iid, ys_iid, _ = gen_seq_dataset(3000, SEED + 13, False)
    xs_ood, ys_ood, _ = gen_seq_dataset(3000, SEED + 14, True)
    gru = GRUModel(); gru, gtr = train_multitask(gru, xs_tr, ys_tr, xs_dev, ys_dev, device, epochs=8, lr=3e-3, seq=True)
    g_train = round(time.time() - ts, 2)
    def eval_gru(model, xs, ys):
        lg = collect_logits(model, xs, device, seq=True)
        res = {}
        for j, name in enumerate(model.tasks):
            kind = TASK_KIND[name]
            if kind == "binary":
                p = torch.sigmoid(lg[name].squeeze(-1)).numpy(); pr = (p >= 0.5).astype(np.int64)
                res[name] = _bin_metrics(ys[name], p)
            else:
                pr = lg[name].argmax(1).numpy(); res[name] = {"accuracy": round(float(np.mean(pr == ys[name])), 4), "macro_f1": _macro_f1(ys[name], pr)}
        mean_acc = round(float(np.mean([v["accuracy"] for v in res.values()])), 4)
        mean_f1 = round(float(np.mean([v.get("f1", v.get("macro_f1", 0)) for v in res.values()])), 4)
        return {"mean_accuracy_7tasks": mean_acc, "mean_f1_7tasks": mean_f1, "per_task": res}
    gru_iid = eval_gru(gru, xs_iid, ys_iid); gru_ood = eval_gru(gru, xs_ood, ys_ood)
    # MLP baseline on final timestep flattened features for the 7 temporal tasks
    last_tr = xs_tr[:, -1, :]; last_dev = xs_dev[:, -1, :]; last_iid = xs_iid[:, -1, :]; last_ood = xs_ood[:, -1, :]
    class SubMLP(nn.Module):
        def __init__(self):
            super().__init__(); self.trunk = nn.Sequential(nn.Linear(NF, 64), nn.ReLU(), nn.Linear(64, 64), nn.ReLU())
            self.heads = nn.ModuleList([nn.Linear(64, 1 if TASK_KIND[n] == "binary" else 4) for n, _ in TASKS])
        def forward(self, x):
            z = self.trunk(x); return [h(z) for h in self.heads]
    sm = SubMLP()
    # train custom subset loss
    sm = sm.to(device); opt = torch.optim.AdamW(sm.parameters(), lr=3e-3); bce = nn.BCEWithLogitsLoss(); ce = nn.CrossEntropyLoss()
    xt = torch.from_numpy(last_tr).to(device); xd = torch.from_numpy(last_dev).to(device)
    names_all = [n for n, _ in TASKS]; idx_map = {n: i for i, n in enumerate(names_all)}
    yt = {k: torch.from_numpy(v).to(device) for k, v in ys_tr.items()}
    yd = {k: torch.from_numpy(v).to(device) for k, v in ys_dev.items()}
    for ep in range(8):
        sm.train(); perm = torch.randperm(len(xt), device=device)
        for s in range(0, len(xt), 512):
            idx = perm[s:s + 512]; opt.zero_grad(); outs = sm(xt[idx]); loss = 0.0
            for name in TEMPORAL_TASKS:
                o = outs[idx_map[name]]
                loss = loss + (bce(o.squeeze(-1), yt[name][idx].float()) if TASK_KIND[name] == "binary" else ce(o, yt[name][idx]))
            (loss / len(TEMPORAL_TASKS)).backward(); opt.step()
    def eval_sub(xs_last, ys):
        sm.eval()
        with torch.no_grad(): outs = [o.detach().cpu() for o in sm(torch.from_numpy(xs_last).to(device))]
        res = {}
        for j, name in enumerate(names_all):
            if name not in TEMPORAL_TASKS: continue
            o = outs[j]
            if TASK_KIND[name] == "binary":
                p = torch.sigmoid(o.squeeze(-1)).numpy(); res[name] = _bin_metrics(ys[name], p)
            else:
                pr = o.argmax(1).numpy(); res[name] = {"accuracy": round(float(np.mean(pr == ys[name])), 4), "macro_f1": _macro_f1(ys[name], pr)}
        return {"mean_accuracy_7tasks": round(float(np.mean([v["accuracy"] for v in res.values()])), 4),
                "mean_f1_7tasks": round(float(np.mean([v.get("f1", v.get("macro_f1", 0)) for v in res.values()])), 4), "per_task": res}
    sub_iid2 = eval_sub(last_iid, ys_iid); sub_ood2 = eval_sub(last_ood, ys_ood)
    results["gru_temporal_sequence"] = {"params": int(sum(p.numel() for p in gru.parameters())),
                                         "size_float32_kb": round(sum(p.numel() for p in gru.parameters()) * 4 / 1024, 2),
                                         "train_s": g_train, "best_epoch": gtr["best_epoch"],
                                         "iid": gru_iid, "ood": gru_ood,
                                         "mlp_last_timestep_baseline": {"iid": sub_iid2, "ood": sub_ood2,
                                                                         "params": int(sum(p.numel() for p in sm.parameters()))}}
    torch.save({"state_dict": gru.state_dict(), "features": FEATURES, "tasks": TEMPORAL_TASKS, "seed": SEED}, models_dir / "gru_temporal.pt")
    comp_rows.append({"model": "gru_temporal_7tasks", "params": results["gru_temporal_sequence"]["params"],
                      "size_float32_kb": results["gru_temporal_sequence"]["size_float32_kb"],
                      "iid_mean_accuracy": gru_iid["mean_accuracy_7tasks"], "iid_mean_f1": gru_iid["mean_f1_7tasks"],
                      "ood_mean_accuracy": gru_ood["mean_accuracy_7tasks"], "ood_mean_f1": gru_ood["mean_f1_7tasks"],
                      "fallback_ood_accuracy": None, "ece_ood_raw": None, "ece_ood_calibrated": None, "train_s": g_train,
                      "note": "7 temporal tasks on T=4 synthetic sequences; compare MLP-last baseline below"})
    comp_rows.append({"model": "mlp_last_timestep_7tasks", "params": int(sum(p.numel() for p in sm.parameters())),
                      "size_float32_kb": round(sum(p.numel() for p in sm.parameters()) * 4 / 1024, 2),
                      "iid_mean_accuracy": sub_iid2["mean_accuracy_7tasks"], "iid_mean_f1": sub_iid2["mean_f1_7tasks"],
                      "ood_mean_accuracy": sub_ood2["mean_accuracy_7tasks"], "ood_mean_f1": sub_ood2["mean_f1_7tasks"],
                      "fallback_ood_accuracy": None, "ece_ood_raw": None, "ece_ood_calibrated": None, "train_s": None,
                      "note": "MLP baseline using only final timestep for same 7 temporal tasks"})
    del gru, sm, xs_tr, xs_dev, xs_iid, xs_ood

    # save dataset slices for CPU GBDT reproducible script
    np.savez_compressed(OUT / "gbdt_dataset.npz",
                        x_tr=x_tr.astype(np.float32),
                        **{f"ytr_{k}": v.astype(np.int64) for k, v in y_tr.items()},
                        x_iid=x_iid.astype(np.float32), **{f"yiid_{k}": v.astype(np.int64) for k, v in y_iid.items()},
                        x_ood=x_ood.astype(np.float32), **{f"yood_{k}": v.astype(np.int64) for k, v in y_ood.items()})
    results["dataset"] = {"train": 50000, "dev": 5000, "test_iid": 5000, "test_ood": 5000, "seed": SEED,
                          "note": "synthetic latent weak-label data; features are noisy proxies; no DeepSeek outputs, no A6 data; frozen iid/ood splits"}
    results["audit_of_a7_baseline"] = {
        "baseline_model": "stage_a7 mlp_h64 7,633 params / 29.82KB float32 / reported synthetic OOD 88.3%",
        "findings": [
            "A7 labels were deterministic rules over features that directly appeared in label rules -> template/feature shortcut risk; high accuracy mostly showed rule approximation, not conversation-quality prediction.",
            "A7 had no temperature calibration/ECE report; confidence threshold fallback was evaluated only as accuracy/coverage, critical false-negative rates not reported.",
            "A7 lacked per-task model and on-device feature-subset ablations; all 36 features assumed available including comm_delay/ocr token ratio/prefetch count/context token count.",
            "A7 had no sequence model; timing/lookahead/replan/batch require temporal context.",
            "A7 had no task-interference measurement (shared vs per-task) and no class-imbalance/critical-miss breakdown.",
        ],
        "fixes_in_a72": ["latent-variable data generation with noisy proxy features and label noise",
                         "frozen iid/ood splits + scaling 5k-100k",
                         "per-task MLP and shared trunk+adapter comparison",
                         "on-device feature subset ablation",
                         "GRU sequence vs final-timestep MLP on 7 temporal tasks",
                         "temperature scaling + ECE + fallback threshold with critical FN rates",
                         "GBDT per-task baseline trained separately on CPU using same frozen data"],
    }
    wall = round(time.time() - t0, 2)
    peak_mb = round(torch.cuda.max_memory_allocated() / (1024 * 1024), 2) if device == "cuda" else None
    results["gpu"] = {"device": device, "name": gpu_name, "vram_total_gb": round((props.total_memory or 0) / (1024 ** 3), 2) if props else None,
                      "torch": torch.__version__, "cuda": torch.version.cuda if device == "cuda" else None,
                      "wall_seconds": wall, "peak_gpu_allocated_mb": peak_mb}
    results["models_summary_rows"] = comp_rows
    (OUT / "gpu_metrics.json").write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with open(OUT / "MODEL_COMPARISON.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(comp_rows[0].keys())); w.writeheader(); w.writerows(comp_rows)
    (OUT / "feature_schema.json").write_text(json.dumps({"features": FEATURES, "android_unavailable_dropped": ANDROID_UNAVAILABLE,
        "android_available_features": [n for i, n in enumerate(FEATURES) if i in ANDROID_IDX], "tasks": [{"name": n, "kind": k} for n, k in TASKS],
        "temporal_tasks": TEMPORAL_TASKS, "input_dim": NF}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("GPU_A72_DONE", json.dumps({"gpu": gpu_name, "wall_s": wall, "peak_mb": peak_mb,
        "scaling": {k: v["ood_mean_accuracy"] for k, v in scaling.items()},
        "models": {r["model"]: {"params": r["params"], "ood": r["ood_mean_accuracy"], "iid": r["iid_mean_accuracy"]} for r in comp_rows}}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()

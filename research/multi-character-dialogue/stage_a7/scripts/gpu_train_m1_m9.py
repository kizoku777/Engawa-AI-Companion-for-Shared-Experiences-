#!/usr/bin/env python3
"""Stage A7 GPU lightweight control-model study (R1-R14 / M1-M9 coverage).

Trains compact shared-encoder multi-task MLP policies on GPU with synthetic,
runtime-observable features and deterministic rule-based weak labels. No DeepSeek
generation outputs and no A6 human commentary data are used for training (terms /
rights held). Evaluated on held-out iid and shifted OOD synthetic sets.

Outputs under /content/engawa_a7_gpu:
  gpu_metrics.json, MODEL_COMPARISON.csv, models/*.pt, feature_schema.json
"""
from __future__ import annotations
import csv
import json
import os
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn

OUT = Path("/content/engawa_a7_gpu")
OUT.mkdir(parents=True, exist_ok=True)
SEED = 20261223
torch.manual_seed(SEED)
np.random.seed(SEED)

FEATURES = [
    "screen_change_magnitude", "time_since_last_speech_s_norm", "user_present", "user_is_question",
    "user_urgency", "current_speaker_is_A", "duo_mode", "recent_utterance_len_norm",
    "repetition_similarity", "memory_relevance", "relationship_closeness", "persona_consistency_risk",
    "screen_hud_present", "event_important", "quiet_scene", "lookahead_age_norm", "prefetch_lines_norm",
    "semantic_delta", "last_api_age_norm", "api_calls_last_min_norm", "emotion_A_valence", "emotion_A_arousal",
    "emotion_B_valence", "emotion_B_arousal", "relationship_tension", "genre_game", "genre_daily",
    "ocr_new_token_ratio", "comm_delay_norm", "cancel_requested", "speaker_consistency", "pending_lines_valid",
    "recent_failure", "topic_shift_prob", "last_speaker_is_A", "grounding_evidence",
]
TASKS = [
    ("R1_dialogue_quality", "binary"), ("R2_banter_quality", "binary"), ("R3_turn_taking", "binary"),
    ("R4_speech_timing", "binary"), ("R5_lookahead_validity", "binary"), ("R6_semantic_replan", "binary"),
    ("R7_memory_relevance", "binary"), ("R8_persona_consistency", "binary"), ("R9_relationship_context", "binary"),
    ("R10_grounding", "binary"), ("R11_repetition", "binary"), ("R12_api_invocation", "binary"),
    ("R13_nonverbal_reaction", "binary"), ("R14_dynamic_batch", "4class"),
]
NF = len(FEATURES)


def gen_data(n, seed, ood=False):
    rng = np.random.default_rng(seed)
    x = np.zeros((n, NF), dtype=np.float32)
    # core observables
    x[:, 0] = rng.beta(2, 3, n)                               # screen change
    x[:, 1] = rng.gamma(2, 1.0, n) / 10.0                     # time since last speech
    x[:, 2] = (rng.random(n) < (0.35 if not ood else 0.55)).astype(float)
    x[:, 3] = x[:, 2] * (rng.random(n) < 0.6)
    x[:, 4] = rng.beta(1.5, 3, n) + 0.35 * x[:, 2] * x[:, 3]
    x[:, 5] = (rng.random(n) < 0.5)
    x[:, 6] = (rng.random(n) < 0.5)
    x[:, 7] = rng.beta(2, 4, n)
    x[:, 8] = rng.beta(1.5, 4, n)                             # repetition similarity
    x[:, 9] = rng.beta(2, 2.5, n)                             # memory relevance
    x[:, 10] = rng.beta(2.5, 2, n)                            # relationship closeness
    x[:, 11] = rng.beta(1.5, 3, n)                            # persona inconsistency risk
    x[:, 12] = (rng.random(n) < 0.75)
    x[:, 13] = rng.beta(2, 2.5, n) + 0.25 * x[:, 0]
    x[:, 14] = (rng.random(n) < 0.15)
    x[:, 15] = rng.beta(1.5, 3, n) * 3.0 / 3.0
    x[:, 16] = rng.integers(0, 5, n) / 4.0
    x[:, 17] = rng.beta(1.8, 2.5, n)                          # semantic delta
    x[:, 18] = rng.beta(2, 2, n) * 10.0 / 10.0
    x[:, 19] = rng.poisson(1.5, n) / 5.0
    x[:, 20] = rng.uniform(-1, 1, n); x[:, 21] = rng.beta(2, 2, n)
    x[:, 22] = rng.uniform(-1, 1, n); x[:, 23] = rng.beta(2, 2, n)
    x[:, 24] = rng.beta(1.5, 3, n)
    x[:, 25] = (rng.random(n) < 0.75); x[:, 26] = (rng.random(n) < 0.2)
    x[:, 27] = rng.beta(2, 3, n); x[:, 28] = rng.beta(2, 2, n)
    x[:, 29] = (rng.random(n) < 0.08); x[:, 30] = rng.beta(3, 1.5, n)
    x[:, 31] = rng.beta(2, 2, n); x[:, 32] = (rng.random(n) < 0.1); x[:, 33] = rng.beta(1.5, 3, n)
    x[:, 34] = (rng.random(n) < 0.5)
    x[:, 35] = rng.beta(2, 2, n)
    if ood:
        # distribution shift: faster events, more user turns, more repetition/higher uncertainty
        x[:, 0] = np.clip(x[:, 0] * 1.25, 0, 1)
        x[:, 1] = x[:, 1] * 0.65
        x[:, 6] = (rng.random(n) < 0.65)
        x[:, 8] = np.clip(x[:, 8] * 1.25, 0, 1)
        x[:, 17] = np.clip(x[:, 17] * 1.25, 0, 1)
        x[:, 33] = np.clip(x[:, 33] * 1.2, 0, 1)
    # deterministic noisy weak labels (nonlinear interactions)
    g = lambda s: rng.normal(0, s, n)
    labels = {}
    s1 = 1.6 * x[:, 35] + 1.2 * x[:, 13] - 2.6 * x[:, 8] - 2.0 * x[:, 11] + 0.8 * x[:, 2] * (x[:, 2] - 0.4) + g(0.55)
    labels["R1_dialogue_quality"] = (s1 > 0.15).astype(np.int64)
    s2 = 1.4 * x[:, 6] + 1.2 * (x[:, 21] + x[:, 23] - 0.6) + 0.8 * x[:, 10] - 1.2 * x[:, 14] + 0.9 * x[:, 6] * x[:, 0] + g(0.6)
    labels["R2_banter_quality"] = (s2 > 0.1).astype(np.int64)
    s3 = 1.5 * (x[:, 34] - 0.5) + 1.0 * x[:, 24] + 0.8 * x[:, 6] - 0.8 * x[:, 1] + g(0.7)
    labels["R3_turn_taking"] = (s3 > 0).astype(np.int64)
    s4 = 2.0 * x[:, 1] + 1.8 * x[:, 2] + 1.3 * x[:, 13] - 1.5 * x[:, 14] - 2.0 * (x[:, 1] < 0.12) + g(0.5)
    labels["R4_speech_timing"] = (s4 > 0.25).astype(np.int64)
    s5 = -2.2 * x[:, 15] - 2.0 * x[:, 17] - 1.6 * x[:, 2] + 0.8 * x[:, 31] + 0.6 * x[:, 29] + g(0.45)
    labels["R5_lookahead_validity"] = (s5 > -0.35).astype(np.int64)
    s6 = 2.4 * x[:, 17] + 1.6 * x[:, 13] + 1.2 * x[:, 2] - 1.2 * x[:, 15] - 0.8 * x[:, 31] + g(0.45)
    labels["R6_semantic_replan"] = (s6 > 0.55).astype(np.int64)
    s7 = 2.6 * x[:, 9] + 1.0 * x[:, 10] - 1.8 * x[:, 8] - 1.2 * x[:, 33] + 0.6 * x[:, 2] + g(0.5)
    labels["R7_memory_relevance"] = (s7 > 0.15).astype(np.int64)
    s8 = 2.4 * x[:, 30] - 2.8 * x[:, 11] - 1.4 * x[:, 17] + 0.7 * x[:, 12] + g(0.45)
    labels["R8_persona_consistency"] = (s8 > 0.2).astype(np.int64)
    s9 = 2.4 * x[:, 10] - 1.8 * x[:, 24] + 1.0 * x[:, 9] - 0.7 * x[:, 14] + g(0.5)
    labels["R9_relationship_context"] = (s9 > 0.2).astype(np.int64)
    s10 = 2.6 * x[:, 35] + 1.4 * x[:, 12] - 1.5 * x[:, 8] + 0.5 * x[:, 13] + g(0.45)
    labels["R10_grounding"] = (s10 > 0.25).astype(np.int64)
    s11 = 2.8 * x[:, 8] + 1.2 * x[:, 33] + 0.7 * x[:, 32] - 1.5 * x[:, 31] + g(0.4)
    labels["R11_repetition"] = (s11 > 0.75).astype(np.int64)
    s12 = 2.2 * x[:, 2] + 1.5 * x[:, 13] * (x[:, 0] > 0.35) + 1.2 * (x[:, 0] > 0.55) - 2.2 * x[:, 14] - 1.2 * (x[:, 18] < 0.05) + g(0.45)
    labels["R12_api_invocation"] = (s12 > 0.35).astype(np.int64)
    s13 = 1.8 * x[:, 21] + 1.4 * x[:, 13] + 1.0 * x[:, 2] - 1.5 * x[:, 14] + 0.8 * x[:, 0] + g(0.5)
    labels["R13_nonverbal_reaction"] = (s13 > 0.45).astype(np.int64)
    b = np.zeros(n); b[x[:, 2] > 0.5] += 1.4; b[x[:, 13] > 0.6] += 1.0; b[x[:, 14] > 0.5] -= 1.8
    b += 0.8 * (x[:, 1] > 0.35) - 0.7 * (x[:, 0] < 0.2) + g(0.45)
    labels["R14_dynamic_batch"] = np.digitize(b, [-0.55, 0.25, 1.15]).astype(np.int64)
    return x, labels


class MultiHeadMLP(nn.Module):
    def __init__(self, hidden=64, linear=False):
        super().__init__()
        if linear:
            self.encoder = nn.Identity()
            d = NF
        else:
            self.encoder = nn.Sequential(nn.Linear(NF, hidden), nn.ReLU(), nn.Linear(hidden, hidden), nn.ReLU())
            d = hidden
        self.heads = nn.ModuleList([nn.Linear(d, 1 if k == "binary" else 4) for _, k in TASKS])

    def forward(self, x):
        z = self.encoder(x)
        return [h(z) for h in self.heads]


class RuleBaseline:
    """Deterministic rule fallback used when model confidence is low."""
    def __init__(self):
        pass
    def predict(self, x):
        b = lambda cond: cond.astype(np.int64)
        out = {}
        out["R1_dialogue_quality"] = b((x[:, 35] > 0.45) & (x[:, 8] < 0.6) & (x[:, 11] < 0.65))
        out["R2_banter_quality"] = b((x[:, 6] > 0.5) & (x[:, 0] > 0.35) & (x[:, 14] < 0.5))
        out["R3_turn_taking"] = b((x[:, 34] < 0.5) | (x[:, 24] > 0.6))
        out["R4_speech_timing"] = b((x[:, 1] > 0.3) | (x[:, 2] > 0.5) | (x[:, 13] > 0.65))
        out["R5_lookahead_validity"] = b((x[:, 15] < 0.8) & (x[:, 17] < 0.5) & (x[:, 2] < 0.5))
        out["R6_semantic_replan"] = b((x[:, 17] > 0.62) | (x[:, 2] > 0.5) | (x[:, 13] > 0.72))
        out["R7_memory_relevance"] = b((x[:, 9] > 0.52) & (x[:, 8] < 0.6))
        out["R8_persona_consistency"] = b((x[:, 30] > 0.55) & (x[:, 11] < 0.58))
        out["R9_relationship_context"] = b((x[:, 10] > 0.58) & (x[:, 24] < 0.55))
        out["R10_grounding"] = b((x[:, 35] > 0.5) & (x[:, 8] < 0.72))
        out["R11_repetition"] = b(x[:, 8] > 0.72)
        out["R12_api_invocation"] = b((x[:, 2] > 0.5) | ((x[:, 0] > 0.55) & (x[:, 14] < 0.5)) | (x[:, 13] > 0.72))
        out["R13_nonverbal_reaction"] = b((x[:, 21] > 0.6) | (x[:, 13] > 0.66))
        out["R14_dynamic_batch"] = np.digitize(x[:, 2] * 1.5 + x[:, 13] * 1.2 - x[:, 14] * 1.5 + x[:, 1] * 0.8, [-0.3, 0.8, 1.6]).astype(np.int64)
        return out


def accuracy(pred, y):
    return float(np.mean(np.asarray(pred) == np.asarray(y)))


def binary_f1(y, p):
    y = np.asarray(y); p = np.asarray(p)
    tp = int(((p == 1) & (y == 1)).sum()); fp = int(((p == 1) & (y == 0)).sum()); fn = int(((p == 0) & (y == 1)).sum())
    prec = tp / max(1, tp + fp); rec = tp / max(1, tp + fn)
    return round(2 * prec * rec / max(1e-9, prec + rec), 4), round(prec, 4), round(rec, 4)


def macro_f1(y, p, classes):
    y = np.asarray(y); p = np.asarray(p); f1s = []
    for c in classes:
        tp = int(((p == c) & (y == c)).sum()); fp = int(((p == c) & (y != c)).sum()); fn = int(((p != c) & (y == c)).sum())
        if tp + fp + fn == 0:
            continue
        prec = tp / max(1, tp + fp); rec = tp / max(1, tp + fn)
        f1s.append(2 * prec * rec / max(1e-9, prec + rec))
    return round(float(np.mean(f1s)) if f1s else 0.0, 4)


def eval_model(model, x, labels, rule=None, conf_thresh=0.6):
    model.eval()
    dev = next(model.parameters()).device
    with torch.no_grad():
        logits = [t.detach().cpu() for t in model(torch.from_numpy(x).to(dev))]
    res = {}
    per_task = {}
    for i, (name, kind) in enumerate(TASKS):
        if kind == "binary":
            pr1 = torch.sigmoid(logits[i].squeeze(-1)).numpy()
            pred = (pr1 >= 0.5).astype(np.int64)
            conf = np.maximum(pr1, 1.0 - pr1)
        else:
            pr = torch.softmax(logits[i], dim=1).numpy()
            pred = pr.argmax(1)
            conf = pr.max(1)
        y = labels[name]
        acc = accuracy(pred, y)
        entry = {"accuracy": round(acc, 4)}
        if kind == "binary":
            f1, prec, rec = binary_f1(y, pred)
            entry.update({"f1": f1, "precision": prec, "recall": rec})
        else:
            entry.update({"macro_f1": macro_f1(y, pred, [0, 1, 2, 3])})
        if rule is not None:
            rpred = rule.predict(x)[name]
            entry["rule_accuracy"] = round(accuracy(rpred, y), 4)
            entry["model_minus_rule_acc"] = round(acc - entry["rule_accuracy"], 4)
            cover = conf >= conf_thresh
            fb_pred = np.where(cover, pred, rpred)
            entry["fallback_coverage"] = round(float(cover.mean()), 4)
            entry["fallback_accuracy"] = round(accuracy(fb_pred, y), 4)
        res[name] = entry
        per_task[name] = entry
    avg_acc = float(np.mean([v["accuracy"] for v in per_task.values()]))
    avg_f1s = []
    for name, kind in TASKS:
        if kind == "binary": avg_f1s.append(per_task[name]["f1"])
        else: avg_f1s.append(per_task[name]["macro_f1"])
    return {"mean_accuracy": round(avg_acc, 4), "mean_f1": round(float(np.mean(avg_f1s)), 4), "per_task": per_task}


def train_model(hidden, linear=False, epochs=14, lr=3e-3, x_tr=None, y_tr=None, x_dev=None, y_dev=None, device="cuda"):
    model = MultiHeadMLP(hidden=hidden, linear=linear).to(device)
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
    lossf_bin = nn.BCEWithLogitsLoss(); lossf_mc = nn.CrossEntropyLoss()
    n = len(x_tr)
    xt = torch.from_numpy(x_tr).to(device)
    yt = {k: torch.from_numpy(v).to(device) for k, v in y_tr.items()}
    xd = torch.from_numpy(x_dev).to(device)
    yd = {k: torch.from_numpy(v).to(device) for k, v in y_dev.items()}
    batch = 512
    hist = []
    best = None
    for ep in range(epochs):
        model.train(); perm = torch.randperm(n, device=device); total = 0.0; steps = 0
        for s in range(0, n, batch):
            idx = perm[s:s + batch]
            opt.zero_grad()
            logits = model(xt[idx])
            loss = 0.0
            for i, (name, kind) in enumerate(TASKS):
                if kind == "binary":
                    loss = loss + lossf_bin(logits[i].squeeze(-1), yt[name][idx].float())
                else:
                    loss = loss + lossf_mc(logits[i], yt[name][idx])
            loss = loss / len(TASKS)
            loss.backward(); opt.step(); total += float(loss.item()); steps += 1
        model.eval()
        with torch.no_grad():
            dl = model(xd); dloss = 0.0
            for i, (name, kind) in enumerate(TASKS):
                if kind == "binary":
                    dloss += float(lossf_bin(dl[i].squeeze(-1), yd[name].float()).item())
                else:
                    dloss += float(lossf_mc(dl[i], yd[name]).item())
            dloss /= len(TASKS)
        hist.append({"epoch": ep + 1, "train_loss": round(total / max(1, steps), 4), "dev_loss": round(dloss, 4)})
        if best is None or dloss < best[0]:
            best = (dloss, ep + 1, {k: v.detach().cpu().clone() for k, v in model.state_dict().items()})
    model.load_state_dict(best[2])
    train_hist = hist
    return model, {"best_epoch": best[1], "best_dev_loss": round(best[0], 4), "history": train_hist}


def param_count(model):
    return int(sum(p.numel() for p in model.parameters()))


def main():
    t0 = time.time()
    device = "cuda" if torch.cuda.is_available() else "cpu"
    gpu_name = torch.cuda.get_device_name(0) if device == "cuda" else "CPU"
    props = torch.cuda.get_device_properties(0) if device == "cuda" else None
    print(f"GPU_CHECK device={device} name={gpu_name} torch={torch.__version__}", flush=True)
    if device == "cuda":
        torch.cuda.reset_peak_memory_stats()
    x_tr, y_tr = gen_data(24000, SEED + 1, ood=False)
    x_dev, y_dev = gen_data(4000, SEED + 2, ood=False)
    x_iid, y_iid = gen_data(4000, SEED + 3, ood=False)
    x_ood, y_ood = gen_data(4000, SEED + 4, ood=True)
    rule = RuleBaseline()
    rule_iid = rule.predict(x_iid); rule_ood = rule.predict(x_ood)
    rule_acc_iid = round(float(np.mean([accuracy(rule_iid[k], y_iid[k]) for k, _ in TASKS])), 4)
    rule_acc_ood = round(float(np.mean([accuracy(rule_ood[k], y_ood[k]) for k, _ in TASKS])), 4)
    configs = [
        ("linear_multihead", dict(hidden=NF, linear=True, epochs=12, lr=5e-3)),
        ("mlp_h32", dict(hidden=32, linear=False, epochs=14, lr=4e-3)),
        ("mlp_h64", dict(hidden=64, linear=False, epochs=14, lr=3e-3)),
        ("mlp_h128", dict(hidden=128, linear=False, epochs=14, lr=3e-3)),
        ("mlp_h256", dict(hidden=256, linear=False, epochs=12, lr=2.5e-3)),
    ]
    results = {}; models_dir = OUT / "models"; models_dir.mkdir(exist_ok=True)
    comp_rows = []
    for name, cfg in configs:
        ts = time.time()
        dev = "cuda" if device == "cuda" else "cpu"
        model, tr = train_model(cfg["hidden"], cfg["linear"], cfg["epochs"], cfg["lr"], x_tr, y_tr, x_dev, y_dev, dev)
        train_s = round(time.time() - ts, 2)
        iid = eval_model(model, x_iid, y_iid, rule=rule)
        ood = eval_model(model, x_ood, y_ood, rule=rule)
        pc = param_count(model)
        size_f32_kb = round(pc * 4 / 1024, 2)
        size_int8_kb = round(pc / 1024 + (sum(1 for p in model.parameters()) * 4) / 1024, 2)
        # latency benchmark batch=1 on CUDA/CPU
        model.eval(); xb = torch.from_numpy(x_ood[:1]).to(device)
        with torch.no_grad():
            for _ in range(20): _ = model(xb)
            if device == "cuda": torch.cuda.synchronize()
            lat = []
            for _ in range(200):
                if device == "cuda":
                    st = torch.cuda.Event(enable_timing=True); en = torch.cuda.Event(enable_timing=True)
                    st.record(); _ = model(xb); en.record(); torch.cuda.synchronize(); lat.append(st.elapsed_time(en) * 1000.0)
                else:
                    st = time.perf_counter(); _ = model(xb); lat.append((time.perf_counter() - st) * 1000.0)
        lat_sorted = sorted(lat)
        lat_p50 = round(float(np.percentile(lat_sorted, 50)), 4); lat_p95 = round(float(np.percentile(lat_sorted, 95)), 4)
        # CPU inference latency too
        model_cpu = model.cpu(); xbc = xb.cpu()
        with torch.no_grad():
            for _ in range(5): _ = model_cpu(xbc)
            lc = []
            for _ in range(100):
                st = time.perf_counter(); _ = model_cpu(xbc); lc.append((time.perf_counter() - st) * 1000.0)
        cpu_p50 = round(float(np.percentile(lc, 50)), 4); cpu_p95 = round(float(np.percentile(lc, 95)), 4)
        # save model state & meta
        path = models_dir / f"{name}.pt"
        torch.save({"state_dict": model.state_dict(), "features": FEATURES, "tasks": TASKS, "hidden": cfg["hidden"], "linear": cfg["linear"], "seed": SEED}, path)
        model.to(device)
        results[name] = {
            "hidden": cfg["hidden"], "linear": cfg["linear"], "params": pc,
            "size_float32_kb": size_f32_kb, "est_int8_kb": size_int8_kb,
            "train_wall_s": train_s, "best_epoch": tr["best_epoch"], "best_dev_loss": tr["best_dev_loss"],
            "history": tr["history"], "iid": iid, "ood": ood,
            "latency_gpu_batch1_p50_ms": lat_p50 if device == "cuda" else None,
            "latency_gpu_batch1_p95_ms": lat_p95 if device == "cuda" else None,
            "latency_cpu_host_batch1_p50_ms": cpu_p50, "latency_cpu_host_batch1_p95_ms": cpu_p95,
        }
        best_fb_iid = round(float(np.mean([iid["per_task"][k]["fallback_accuracy"] for k, _ in TASKS])), 4)
        best_fb_ood = round(float(np.mean([ood["per_task"][k]["fallback_accuracy"] for k, _ in TASKS])), 4)
        fb_cov_ood = round(float(np.mean([ood["per_task"][k]["fallback_coverage"] for k, _ in TASKS])), 4)
        results[name]["fallback_iid_mean_accuracy"] = best_fb_iid
        results[name]["fallback_ood_mean_accuracy"] = best_fb_ood
        results[name]["fallback_ood_mean_coverage"] = fb_cov_ood
        comp_rows.append({
            "model": name, "params": pc, "size_float32_kb": size_f32_kb, "est_int8_kb": size_int8_kb,
            "train_wall_s": train_s, "best_epoch": tr["best_epoch"],
            "iid_mean_accuracy": iid["mean_accuracy"], "iid_mean_f1": iid["mean_f1"],
            "ood_mean_accuracy": ood["mean_accuracy"], "ood_mean_f1": ood["mean_f1"],
            "fallback_ood_accuracy": best_fb_ood, "fallback_ood_coverage": fb_cov_ood,
            "gpu_p50_ms": lat_p50 if device == "cuda" else None, "gpu_p95_ms": lat_p95 if device == "cuda" else None,
            "cpu_host_p50_ms": cpu_p50, "cpu_host_p95_ms": cpu_p95,
            "rule_iid_mean_accuracy": rule_acc_iid, "rule_ood_mean_accuracy": rule_acc_ood,
        })
        print(f"MODEL_DONE {name} params={pc} iid={iid['mean_accuracy']} ood={ood['mean_accuracy']} fb_ood={best_fb_ood} train_s={train_s}", flush=True)
        del model, model_cpu
        if device == "cuda": torch.cuda.empty_cache()
    if device == "cuda":
        peak_mb = round(torch.cuda.max_memory_allocated() / (1024 * 1024), 2)
        total_mem_gb = round((props.total_memory or 0) / (1024 ** 3), 2)
    else:
        peak_mb = None; total_mem_gb = None
    # per-task table for best compact model (mlp_h64) and rule baseline
    best_model_name = "mlp_h64" if "mlp_h64" in results else next(iter(results))
    task_rows = []
    for k, kind in TASKS:
        r = results[best_model_name]["ood"]["per_task"][k]
        task_rows.append({"task": k, "kind": kind, "rule_ood_accuracy": r.get("rule_accuracy"),
                          "mlp_h64_ood_accuracy": r["accuracy"], "mlp_h64_ood_f1": r.get("f1", r.get("macro_f1")),
                          "fallback_ood_accuracy": r.get("fallback_accuracy"), "fallback_coverage": r.get("fallback_coverage")})
    with open(OUT / "MODEL_COMPARISON.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(comp_rows[0].keys())); w.writeheader(); w.writerows(comp_rows)
    with open(OUT / "TASK_COMPARISON.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(task_rows[0].keys())); w.writeheader(); w.writerows(task_rows)
    wall = round(time.time() - t0, 2)
    meta = {
        "schema": "engawa-a7-gpu-m1m9-training-v1",
        "trained_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "gpu": gpu_name, "device": device, "vram_total_gb": total_mem_gb,
        "torch": torch.__version__, "cuda": torch.version.cuda if device == "cuda" else None,
        "wall_seconds": wall, "peak_gpu_allocated_mb": peak_mb,
        "train_rows": 24000, "dev_rows": 4000, "test_iid_rows": 4000, "test_ood_rows": 4000,
        "features": FEATURES, "tasks": TASKS,
        "labels": "deterministic synthetic weak-label rules with Gaussian noise; NOT DeepSeek outputs (training-use held) and NOT A6 human data (rights held)",
        "budget": {"paid_api_calls": 0, "usd_spent": 0, "source": "Colab free T4 owned session; CU from balance delta recorded in GPU ledger"},
        "rule_baseline": {"iid_mean_accuracy": rule_acc_iid, "ood_mean_accuracy": rule_acc_ood},
        "models": results,
        "note": "Synthetic weak-label GPU training for architecture/training-cost/compact-size/latency comparison. Real DeepSeek-quality labels require OpenCode Go/DeepSeek training-use terms confirmation; independent evaluation/human evaluation not done. CPU host latency is Colab host, NOT Android device.",
    }
    (OUT / "gpu_metrics.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (OUT / "feature_schema.json").write_text(json.dumps({"features": FEATURES, "tasks": [{"name": n, "kind": k} for n, k in TASKS], "input_dim": NF}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("GPU_STUDY_DONE", json.dumps({"gpu": gpu_name, "wall_s": wall, "peak_mb": peak_mb, "models": {k: {"params": v["params"], "iid": v["iid"]["mean_accuracy"], "ood": v["ood"]["mean_accuracy"], "kb_f32": v["size_float32_kb"]} for k, v in results.items()}}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()

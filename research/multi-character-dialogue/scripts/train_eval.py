#!/usr/bin/env python3
"""Stage A offline distillation experiment for the four multi-character dialogue heads.

Trains lightweight student MLPs (PyTorch, CPU by default; CUDA if MCD_DEVICE=cuda) on the authored
synthetic pilot dataset, compares with existing-style rule baselines, logistic regression and GBDT
on the frozen group-split test set, and optionally exports ONNX. No paid API calls.
"""
from __future__ import annotations
import argparse
import csv
import json
import math
import sys
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from mcd.core import (TURN_FEATURES, DECISIONS, RESPONSE_TYPES, REPLAN_ACTIONS, EMOTIONS, STANCES,
                      scene_feature_vector, turn_vector, baseline_turn_rule, baseline_quality_rule,
                      baseline_replan_rule, baseline_relationship_rule, load_jsonl)

torch.set_num_threads(4)


def metrics_class(y_true, y_pred, labels):
    y_true = np.asarray(y_true); y_pred = np.asarray(y_pred)
    acc = float((y_true == y_pred).mean()) if len(y_true) else 0.0
    f1s = []
    for lab in labels:
        tp = int(((y_true == lab) & (y_pred == lab)).sum()); fp = int(((y_true != lab) & (y_pred == lab)).sum())
        fn = int(((y_true == lab) & (y_pred != lab)).sum())
        f1 = (2 * tp / (2 * tp + fp + fn)) if (2 * tp + fp + fn) else 0.0
        f1s.append(f1)
    return {"acc": acc, "macro_f1": float(np.mean(f1s)), "per_class_f1": {l: round(float(f), 4) for l, f in zip(labels, f1s)},
            "n": int(len(y_true))}


def mcnemar_exact(correct_a, correct_b):
    """Two-sided exact McNemar test on paired binary correctness."""
    a = np.asarray(correct_a, bool); b = np.asarray(correct_b, bool)
    n01 = int((~a & b).sum()); n10 = int((a & ~b).sum())
    n = n01 + n10
    if n == 0:
        return 1.0, n01, n10
    k = min(n01, n10)
    p = sum(math.comb(n, i) for i in range(0, k + 1)) / (2 ** n) * 2
    return min(1.0, p), n01, n10


def ndcg_at_k(order_scores, gold_scores, k=4):
    # graded relevance derived from gold scores (shift to non-negative)
    rel = np.asarray(gold_scores, float); rel = rel - rel.min() + 1e-6
    idx = np.argsort(-np.asarray(order_scores))[:k]
    dcg = sum((2 ** rel[i] - 1) / math.log2(j + 2) for j, i in enumerate(idx))
    ideal = np.argsort(-rel)[:k]
    idcg = sum((2 ** rel[i] - 1) / math.log2(j + 2) for j, i in enumerate(ideal))
    return float(dcg / idcg) if idcg > 0 else 0.0


class MLP(nn.Module):
    def __init__(self, d_in, d_out, hidden=64):
        super().__init__()
        self.net = nn.Sequential(nn.Linear(d_in, hidden), nn.ReLU(), nn.Dropout(0.1),
                                 nn.Linear(hidden, hidden // 2), nn.ReLU(), nn.Linear(hidden // 2, d_out))
    def forward(self, x):
        return self.net(x)


class MLPWithScaler(nn.Module):
    """Wraps standardization + MLP so ONNX input is raw unscaled features."""
    def __init__(self, mlp, mean, scale):
        super().__init__()
        self.mlp = mlp
        self.register_buffer("mean", torch.tensor(mean, dtype=torch.float32))
        self.register_buffer("scale", torch.tensor(scale, dtype=torch.float32))
    def forward(self, x):
        return self.mlp((x - self.mean) / self.scale)


def train_torch_mlp(Xtr, ytr, Xdv, ydv, task="classification", out_dim=1, seed=0, epochs=220, lr=2e-3, device="cpu", class_weights=None):
    torch.manual_seed(seed); np.random.seed(seed)
    scaler = StandardScaler().fit(Xtr)
    Xtr_s = torch.tensor(scaler.transform(Xtr), dtype=torch.float32, device=device)
    Xdv_s = torch.tensor(scaler.transform(Xdv), dtype=torch.float32, device=device)
    if task == "classification":
        ytr_t = torch.tensor(ytr, dtype=torch.long, device=device)
        lossf = nn.CrossEntropyLoss(weight=torch.tensor(class_weights, dtype=torch.float32, device=device) if class_weights is not None else None)
    else:
        if np.ndim(ytr) == 1: ytr = np.asarray(ytr, dtype=np.float32).reshape(-1, 1)
        if np.ndim(ydv) == 1: ydv = np.asarray(ydv, dtype=np.float32).reshape(-1, 1)
        ytr_t = torch.tensor(ytr, dtype=torch.float32, device=device)
        lossf = nn.MSELoss()
    mlp = MLP(Xtr.shape[1], out_dim if task == "classification" else ytr.shape[1] if ytr.ndim > 1 else 1).to(device)
    opt = torch.optim.AdamW(mlp.parameters(), lr=lr, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=epochs)
    best = (-1e9, None)
    for ep in range(epochs):
        mlp.train(); opt.zero_grad()
        out = mlp(Xtr_s)
        loss = lossf(out, ytr_t)
        loss.backward(); opt.step(); sched.step()
        if (ep + 1) % 5 == 0 or ep == epochs - 1:
            mlp.eval()
            with torch.no_grad():
                dv = mlp(Xdv_s)
                if task == "classification":
                    pred = dv.argmax(dim=1).cpu().numpy(); yd = ydv if isinstance(ydv, np.ndarray) else np.asarray(ydv)
                    score = float((pred == yd).mean())
                else:
                    yd = ydv if isinstance(ydv, np.ndarray) else np.asarray(ydv)
                    score = -float(((dv.cpu().numpy() - yd) ** 2).mean())
            if score > best[0]:
                best = (score, {k: v.detach().cpu().clone() for k, v in mlp.state_dict().items()})
    mlp.load_state_dict(best[1]); mlp.eval()
    wrapper = MLPWithScaler(mlp.cpu(), scaler.mean_, scaler.scale_).eval()
    return wrapper, scaler


def predict_torch(wrapper, X, task="classification"):
    with torch.no_grad():
        out = wrapper(torch.tensor(np.asarray(X, dtype=np.float32)))
        return out.argmax(dim=1).numpy() if task == "classification" else out.numpy()


def export_onnx(wrapper, path: Path, d_in: int):
    try:
        dummy = torch.zeros(1, d_in, dtype=torch.float32)
        torch.onnx.export(wrapper, dummy, str(path), input_names=["features"], output_names=["output"],
                          dynamic_axes={"features": {0: "batch"}, "output": {0: "batch"}}, opset_version=17)
        return {"ok": True, "bytes": path.stat().st_size}
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {str(e)[:300]}"}


def save_model_bundle(wrapper, meta: dict, path: Path):
    torch.save({"state_dict": wrapper.state_dict(), "meta": meta}, str(path))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--device", default="cpu")
    ap.add_argument("--seeds", default="1,2,3")
    ap.add_argument("--out", default=str(ROOT / "results"))
    ap.add_argument("--models", default=str(ROOT / "models"))
    args = ap.parse_args()
    device = args.device if (args.device != "cuda" or torch.cuda.is_available()) else "cpu"
    out = Path(args.out); models = Path(args.models); out.mkdir(parents=True, exist_ok=True); models.mkdir(parents=True, exist_ok=True)
    seeds = [int(x) for x in args.seeds.split(",")]
    tr = load_jsonl(ROOT / "data/pilot/train.jsonl"); dv = load_jsonl(ROOT / "data/pilot/dev.jsonl"); te = load_jsonl(ROOT / "data/pilot/test.jsonl")
    info = {"device": device, "torch": torch.__version__, "cuda_available": torch.cuda.is_available(),
            "gpu_name": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
            "train_n": len(tr), "dev_n": len(dv), "test_n": len(te), "seeds": seeds}
    if device == "cuda":
        info["peak_vram_gb"] = None
    metrics = {"meta": info, "tasks": {}}
    # ===================== 1. Turn control =====================
    Xtr = np.array([turn_vector(x) for x in tr], np.float32); Xdv = np.array([turn_vector(x) for x in dv], np.float32); Xte = np.array([turn_vector(x) for x in te], np.float32)
    ytr = np.array([DECISIONS.index(x["teacher"]["turn"]["speaker"]) for x in tr]); ydv = np.array([DECISIONS.index(x["teacher"]["turn"]["speaker"]) for x in dv]); yte = np.array([DECISIONS.index(x["teacher"]["turn"]["speaker"]) for x in te])
    rule_pred = np.array([DECISIONS.index(baseline_turn_rule(x)) for x in te])
    rule_m = metrics_class(yte, rule_pred, range(len(DECISIONS)))
    lr = LogisticRegression(max_iter=1500, class_weight="balanced", C=2.0).fit(Xtr, ytr)
    lr_pred = lr.predict(Xte); lr_m = metrics_class(yte, lr_pred, range(len(DECISIONS)))
    gb = HistGradientBoostingClassifier(max_iter=200, learning_rate=0.06, max_leaf_nodes=15, random_state=0).fit(Xtr, ytr)
    gb_pred = gb.predict(Xte); gb_m = metrics_class(yte, gb_pred, range(len(DECISIONS)))
    cw = np.bincount(ytr, minlength=len(DECISIONS)).astype(float); cw = cw.max() / cw
    mlp_runs = []; best_wrap = None; best_dv = -1
    for s in seeds:
        wrap, _ = train_torch_mlp(Xtr, ytr, Xdv, ydv, task="classification", out_dim=len(DECISIONS), seed=s, device=device, class_weights=cw)
        dv_acc = float((predict_torch(wrap, Xdv).argmax(axis=1) if False else predict_torch(wrap, Xdv) == ydv).mean())
        pred = predict_torch(wrap, Xte); m = metrics_class(yte, pred, range(len(DECISIONS)))
        mlp_runs.append({"seed": s, "dev_acc": dv_acc, "test": m})
        if dv_acc > best_dv:
            best_dv = dv_acc; best_wrap = wrap
    mlp_pred = predict_torch(best_wrap, Xte)
    mlp_best = metrics_class(yte, mlp_pred, range(len(DECISIONS)))
    pval, n01, n10 = mcnemar_exact(rule_pred == yte, mlp_pred == yte)
    # response type auxiliary head
    rtr = np.array([RESPONSE_TYPES.index(x["teacher"]["turn"]["response_type"]) for x in tr]); rdv = np.array([RESPONSE_TYPES.index(x["teacher"]["turn"]["response_type"]) for x in dv]); rte = np.array([RESPONSE_TYPES.index(x["teacher"]["turn"]["response_type"]) for x in te])
    wrap_r, _ = train_torch_mlp(Xtr, rtr, Xdv, rdv, task="classification", out_dim=len(RESPONSE_TYPES), seed=seeds[0], device=device)
    resp_pred = predict_torch(wrap_r, Xte); resp_m = metrics_class(rte, resp_pred, range(len(RESPONSE_TYPES)))
    # timing regression auxiliary
    ystr = np.array([x["teacher"]["turn"]["start_delay_ms"] for x in tr], np.float32); ysdv = np.array([x["teacher"]["turn"]["start_delay_ms"] for x in dv], np.float32); yste = np.array([x["teacher"]["turn"]["start_delay_ms"] for x in te], np.float32)
    ygtr = np.array([x["teacher"]["turn"]["gap_after_ms"] for x in tr], np.float32); ygdv = np.array([x["teacher"]["turn"]["gap_after_ms"] for x in dv], np.float32); ygte = np.array([x["teacher"]["turn"]["gap_after_ms"] for x in te], np.float32)
    wrap_st, _ = train_torch_mlp(Xtr, ystr, Xdv, ysdv, task="regression", seed=seeds[0], device=device)
    wrap_gp, _ = train_torch_mlp(Xtr, ygtr, Xdv, ygdv, task="regression", seed=seeds[0], device=device)
    st_pred = predict_torch(wrap_st, Xte, "regression").reshape(-1); gp_pred = predict_torch(wrap_gp, Xte, "regression").reshape(-1)
    timing = {"start_delay_mae_ms": round(float(np.abs(st_pred - yste).mean()), 2), "gap_mae_ms": round(float(np.abs(gp_pred - ygte).mean()), 2),
              "gap_within_100_500_rate": round(float(((gp_pred >= 100) & (gp_pred <= 500)).mean()), 4)}
    onnx_turn = export_onnx(best_wrap, models / "turn_control_mlp.onnx", Xtr.shape[1])
    save_model_bundle(best_wrap, {"task": "turn_control", "classes": DECISIONS, "features": TURN_FEATURES, "device": device}, models / "turn_control_mlp.pt")
    save_model_bundle(wrap_r, {"task": "turn_response_type", "classes": RESPONSE_TYPES, "features": TURN_FEATURES, "device": device}, models / "turn_response_type_mlp.pt")
    save_model_bundle(wrap_st, {"task": "turn_start_delay", "features": TURN_FEATURES, "device": device}, models / "turn_start_delay_mlp.pt")
    save_model_bundle(wrap_gp, {"task": "turn_gap_after", "features": TURN_FEATURES, "device": device}, models / "turn_gap_after_mlp.pt")
    adopt_turn = (mlp_best["acc"] - max(rule_m["acc"], gb_m["acc"], lr_m["acc"]) >= 0.02) and pval < 0.05
    metrics["tasks"]["turn_control"] = {
        "baseline_rule": rule_m, "logistic": lr_m, "gbdt": gb_m,
        "mlp_seeds": mlp_runs, "mlp_best_seed_test": mlp_best, "mcnemar_mlp_vs_rule": {"p": pval, "rule_only_correct": n01, "mlp_only_correct": n10},
        "response_type_mlp": resp_m, "timing_mlp": timing, "onnx": onnx_turn, "adopt": bool(adopt_turn),
        "decision": "adopt_candidate" if adopt_turn else "no_adoption"
    }
    # ===================== 2. Quality ranker =====================
    def q_rows(items):
        X, G = [], []
        for it in items:
            feats = it["teacher"]["quality"]["candidate_features"]; scores = it["teacher"]["quality"]["scores"]
            for f, s in zip(feats, scores):
                X.append(f + [sum(feats[i][0] for i in range(4)) / 4.0]); G.append(s)
        return np.array(X, np.float32), np.array(G, np.float32)
    Qtr, Gtr = q_rows(tr); Qdv, Gdv = q_rows(dv); Qte, Gte = q_rows(te)
    q_rule_acc, q_rule_ndcg, q_rule_bad = [], [], []
    for i, it in enumerate(te):
        feats = it["teacher"]["quality"]["candidate_features"]; scores = it["teacher"]["quality"]["scores"]; gold = int(it["teacher"]["quality"]["best"])
        sel = baseline_quality_rule(feats); q_rule_acc.append(sel == gold); q_rule_ndcg.append(ndcg_at_k([-abs(sel - j) for j in range(4)], scores)); q_rule_bad.append(sel == 3)
    ridge = Ridge(alpha=1.0).fit(Qtr, Gtr); q_lr_pred = ridge.predict(Qte)
    gbq = HistGradientBoostingRegressor(max_iter=150, learning_rate=0.07, max_leaf_nodes=15, random_state=0).fit(Qtr, Gtr); q_gb_pred = gbq.predict(Qte)
    q_mlp_runs = []; best_q = None; best_q_dv = -1
    for s in seeds:
        w, _ = train_torch_mlp(Qtr, Gtr, Qdv, Gdv, task="regression", seed=s, device=device)
        dv_pred = predict_torch(w, Qdv, "regression").reshape(-1); dv_mse = -float(np.mean((dv_pred - Gdv) ** 2))
        if dv_mse > best_q_dv: best_q_dv = dv_mse; best_q = w; best_seed = s
        q_mlp_runs.append({"seed": s, "dev_mse": round(-dv_mse, 4)})
    q_mlp_pred = predict_torch(best_q, Qte, "regression").reshape(-1)
    def ranker_metrics(pred_scores):
        top1 = []; ndcgs = []; bad = []; regrets = []
        for i, it in enumerate(te):
            p = pred_scores[i*4:(i+1)*4]; gold = int(it["teacher"]["quality"]["best"]); scores = it["teacher"]["quality"]["scores"]
            sel = int(np.argmax(p)); top1.append(sel == gold); ndcgs.append(ndcg_at_k(p, scores)); bad.append(sel == 3)
            regrets.append(float(max(scores) - scores[sel]))
        return {"top1_acc": round(float(np.mean(top1)), 4), "ndcg4": round(float(np.mean(ndcgs)), 4), "bad_candidate_rate": round(float(np.mean(bad)), 4), "mean_regret": round(float(np.mean(regrets)), 4)}
    qm_rule = {"top1_acc": round(float(np.mean(q_rule_acc)), 4), "ndcg4": round(float(np.mean(q_rule_ndcg)), 4), "bad_candidate_rate": round(float(np.mean(q_rule_bad)), 4)}
    qm_ridge = ranker_metrics(q_lr_pred); qm_gb = ranker_metrics(q_gb_pred); qm_mlp = ranker_metrics(q_mlp_pred)
    adopt_quality = (qm_mlp["top1_acc"] - max(qm_rule["top1_acc"], qm_gb["top1_acc"], qm_ridge["top1_acc"]) >= 0.02)
    onnx_rank = export_onnx(best_q, models / "dialogue_quality_ranker_mlp.onnx", Qtr.shape[1])
    save_model_bundle(best_q, {"task": "dialogue_quality_ranker", "features": ["relevance", "concreteness", "freshness", "length_balance", "repetition", "humor", "persona_fit", "memory_grounding", "unsafe", "batch_mean_relevance"], "device": device}, models / "dialogue_quality_ranker_mlp.pt")
    metrics["tasks"]["dialogue_quality_ranker"] = {"baseline_rule": qm_rule, "ridge": qm_ridge, "gbdt": qm_gb, "mlp_seeds": q_mlp_runs, "mlp_test": qm_mlp,
                                                     "onnx": onnx_rank, "adopt": bool(adopt_quality), "decision": "adopt_candidate" if adopt_quality else "no_adoption"}
    # ===================== 3. Replanning policy =====================
    def replan_vec(it):
        d = scene_feature_vector(it)
        keys = ["semantic_delta", "user_interrupt", "deleted_or_consent", "contradiction", "correction", "repetition", "importance", "novelty", "quiet", "unknown", "pending_candidates", "remaining_budget_fraction", "turns_since_api", "arousal"]
        return [d[k] for k in keys]
    Rtr = np.array([replan_vec(x) for x in tr], np.float32); Rdv = np.array([replan_vec(x) for x in dv], np.float32); Rte = np.array([replan_vec(x) for x in te], np.float32)
    rytr = np.array([REPLAN_ACTIONS.index(x["teacher"]["replanning"]["action"]) for x in tr]); rydv = np.array([REPLAN_ACTIONS.index(x["teacher"]["replanning"]["action"]) for x in dv]); ryte = np.array([REPLAN_ACTIONS.index(x["teacher"]["replanning"]["action"]) for x in te])
    rr_rule = np.array([REPLAN_ACTIONS.index(baseline_replan_rule(x["world"]["features"])) for x in te]); rm_rule = metrics_class(ryte, rr_rule, range(len(REPLAN_ACTIONS)))
    rlr = LogisticRegression(max_iter=1000, class_weight="balanced").fit(Rtr, rytr); rm_lr = metrics_class(ryte, rlr.predict(Rte), range(len(REPLAN_ACTIONS)))
    rgb = HistGradientBoostingClassifier(max_iter=150, learning_rate=0.07, max_leaf_nodes=15, random_state=0).fit(Rtr, rytr); rm_gb = metrics_class(ryte, rgb.predict(Rte), range(len(REPLAN_ACTIONS)))
    r_runs = []; best_r = None; best_r_dv = -1
    for s in seeds:
        w, _ = train_torch_mlp(Rtr, rytr, Rdv, rydv, task="classification", out_dim=len(REPLAN_ACTIONS), seed=s, device=device)
        dvp = predict_torch(w, Rdv); dacc = float((dvp == rydv).mean())
        if dacc > best_r_dv: best_r_dv = dacc; best_r = w; best_r_seed = s
        r_runs.append({"seed": s, "dev_acc": dacc, "test": metrics_class(ryte, predict_torch(w, Rte), range(len(REPLAN_ACTIONS)))})
    r_mlp_pred = predict_torch(best_r, Rte); rm_mlp = metrics_class(ryte, r_mlp_pred, range(len(REPLAN_ACTIONS)))
    pv, r01, r10 = mcnemar_exact(rr_rule == ryte, r_mlp_pred == ryte)
    # prep binary
    ptr = np.array([int(x["teacher"]["replanning"]["prep_next_api"]) for x in tr]); pdv = np.array([int(x["teacher"]["replanning"]["prep_next_api"]) for x in dv]); pte = np.array([int(x["teacher"]["replanning"]["prep_next_api"]) for x in te])
    wp, _ = train_torch_mlp(Rtr, ptr, Rdv, pdv, task="classification", out_dim=2, seed=seeds[0], device=device); p_pred = predict_torch(wp, Rte); pm = metrics_class(pte, p_pred, [0, 1])
    adopt_replan = (rm_mlp["acc"] - max(rm_rule["acc"], rm_lr["acc"], rm_gb["acc"]) >= 0.02) and pv < 0.05
    onnx_replan = export_onnx(best_r, models / "lookahead_replanning_mlp.onnx", Rtr.shape[1])
    save_model_bundle(best_r, {"task": "lookahead_replanning", "classes": REPLAN_ACTIONS, "features": ["semantic_delta", "user_interrupt", "deleted_or_consent", "contradiction", "correction", "repetition", "importance", "novelty", "quiet", "unknown", "pending_candidates", "remaining_budget_fraction", "turns_since_api", "arousal"], "device": device}, models / "lookahead_replanning_mlp.pt")
    save_model_bundle(wp, {"task": "replan_prep_next_api", "classes": [0, 1], "features": ["semantic_delta", "user_interrupt", "deleted_or_consent", "contradiction", "correction", "repetition", "importance", "novelty", "quiet", "unknown", "pending_candidates", "remaining_budget_fraction", "turns_since_api", "arousal"], "device": device}, models / "replan_prep_next_api_mlp.pt")
    metrics["tasks"]["lookahead_replanning"] = {"baseline_rule": rm_rule, "logistic": rm_lr, "gbdt": rm_gb, "mlp_seeds": r_runs, "mlp_best_seed_test": rm_mlp,
                                                 "mcnemar_mlp_vs_rule": {"p": pv, "rule_only_correct": r01, "mlp_only_correct": r10},
                                                 "prep_next_api_mlp": pm, "onnx": onnx_replan, "adopt": bool(adopt_replan),
                                                 "decision": "adopt_candidate" if adopt_replan else "no_adoption"}
    # ===================== 4. Relationship & personality =====================
    # 4a memory recall pointwise ranking
    def mem_rows(items):
        X, G, groups = [], [], []
        for it in items:
            scores = it["teacher"]["relationship"]["memory_scores"]; f = it["world"]["features"]; tid = f"topic{it['topic_id']:02d}"
            for m in it["shared_memory"]:
                x = [1.0 if tid in m["tags"] else 0.0, float(m["salience"]), 1.0 if m["kind"] in ("shared_event", "inside_joke") else 0.0,
                     1.0 if m["kind"] == "inside_joke" else 0.0, 1.0 if m["kind"] == "preference" else 0.0, 1.0 if m["kind"] == "correction" else 0.0,
                     min(1.0, m["day"] / 12.0), f["inside_joke"], f["shared_memory_days"], f["correction"], f["deleted_or_consent"]]
                X.append(x); G.append(scores[m["id"]]); groups.append(it["id"])
        return np.array(X, np.float32), np.array(G, np.float32)
    Mtr, MGtr = mem_rows(tr); Mdv, MGdv = mem_rows(dv); Mte, MGte = mem_rows(te)
    m_rule_sel = baseline_relationship_rule  # compute per item below for recall metrics
    ridge_m = Ridge(alpha=0.5).fit(Mtr, MGtr); mgb_m = HistGradientBoostingRegressor(max_iter=120, learning_rate=0.08, max_leaf_nodes=15, random_state=0).fit(Mtr, MGtr)
    best_m = None; best_m_dv = -1; m_runs = []
    for s in seeds:
        w, _ = train_torch_mlp(Mtr, MGtr, Mdv, MGdv, task="regression", seed=s, device=device)
        dv_pred = predict_torch(w, Mdv, "regression").reshape(-1); dmse = -float(np.mean((dv_pred - MGdv) ** 2))
        if dmse > best_m_dv: best_m_dv = dmse; best_m = w; best_m_seed = s
        m_runs.append({"seed": s, "dev_mse": round(-dmse, 4)})
    def eval_recall(pred_by_item):
        hits = []; f1s = []; leaked = 0
        for it in te:
            gold = set(it["teacher"]["relationship"]["recall_ids"]); pred = set(pred_by_item.get(it["id"], []))
            hits.append(len(gold & pred) / max(1, len(gold))); tp = len(gold & pred); prec = tp / max(1, len(pred)); rec = tp / max(1, len(gold))
            f1s.append(2 * prec * rec / (prec + rec) if prec + rec else 0.0)
            leaked += len(pred & set(it["deleted_memory_ids"]))
        return {"recall_hit_rate": round(float(np.mean(hits)), 4), "f1": round(float(np.mean(f1s)), 4), "deleted_memory_leak_count": int(leaked)}
    def collect_preds(pred_scores):
        d = {}; idx = 0
        for it in te:
            n = len(it["shared_memory"]); sc = pred_scores[idx:idx+n]; idx += n
            order = [it["shared_memory"][j]["id"] for j in np.argsort(-sc)[:2]]
            d[it["id"]] = order
        return d
    pred_rule_m = {it["id"]: baseline_relationship_rule(it)["recall_ids"] for it in te}
    pred_ridge_m = collect_preds(ridge_m.predict(Mte)); pred_gb_m = collect_preds(mgb_m.predict(Mte)); pred_mlp_m = collect_preds(predict_torch(best_m, Mte, "regression").reshape(-1))
    # 4b character emotion & stance (per character A/B)
    def char_rows(items, side):
        X, E, S = [], [], []
        relkey = "u_a" if side == "A" else "u_b"
        for it in items:
            d = scene_feature_vector(it); trt = it["characters"][side]["traits"]; rel = it["relationship"][relkey]
            x = [d[k] for k in ["importance", "novelty", "semantic_delta", "valence", "arousal", "unknown", "quiet", "disagreement", "funny", "rare", "expectation_broken", "correction", "inside_joke", "shared_memory_days", "repetition", "long_conversation"]] + \
                [trt[k] for k in ["extraversion", "curiosity", "humor", "directness", "warmth", "detail_focus", "teasing", "caution"]] + \
                [rel["trust"], rel["closeness"], rel["preference"], it["relationship"]["a_b"]["closeness"]]
            X.append(x); E.append(EMOTIONS.index(it["teacher"]["relationship"][side]["emotion"])); S.append(STANCES.index(it["teacher"]["relationship"][side]["stance"]))
        return np.array(X, np.float32), np.array(E), np.array(S)
    char_metrics = {}
    for side in ("A", "B"):
        Xtr_c, Etr_c, Str_c = char_rows(tr, side); Xdv_c, Edv_c, Sdv_c = char_rows(dv, side); Xte_c, Ete_c, Ste_c = char_rows(te, side)
        rule_e = np.array([EMOTIONS.index(baseline_relationship_rule(x)[side]["emotion"]) for x in te]); rule_s = np.array([STANCES.index(baseline_relationship_rule(x)[side]["stance"]) for x in te])
        r_e = metrics_class(Ete_c, rule_e, range(len(EMOTIONS))); r_s = metrics_class(Ste_c, rule_s, range(len(STANCES)))
        lr_e = LogisticRegression(max_iter=1200, class_weight="balanced").fit(Xtr_c, Etr_c); lr_s = LogisticRegression(max_iter=1200, class_weight="balanced").fit(Xtr_c, Str_c)
        gb_e = HistGradientBoostingClassifier(max_iter=150, learning_rate=0.07, max_leaf_nodes=15, random_state=0).fit(Xtr_c, Etr_c)
        gb_s = HistGradientBoostingClassifier(max_iter=150, learning_rate=0.07, max_leaf_nodes=15, random_state=0).fit(Xtr_c, Str_c)
        runs_e = []; runs_s = []; best_e = None; best_s = None; be_dv = -1; bs_dv = -1
        for sd in seeds:
            we, _ = train_torch_mlp(Xtr_c, Etr_c, Xdv_c, Edv_c, task="classification", out_dim=len(EMOTIONS), seed=sd, device=device)
            ws, _ = train_torch_mlp(Xtr_c, Str_c, Xdv_c, Sdv_c, task="classification", out_dim=len(STANCES), seed=sd, device=device)
            de = float((predict_torch(we, Xdv_c) == Edv_c).mean()); ds = float((predict_torch(ws, Xdv_c) == Sdv_c).mean())
            if de > be_dv: be_dv = de; best_e = we
            if ds > bs_dv: bs_dv = ds; best_s = ws
            runs_e.append({"seed": sd, "dev_acc": de, "test": metrics_class(Ete_c, predict_torch(we, Xte_c), range(len(EMOTIONS)))})
            runs_s.append({"seed": sd, "dev_acc": ds, "test": metrics_class(Ste_c, predict_torch(ws, Xte_c), range(len(STANCES)))})
        me = metrics_class(Ete_c, predict_torch(best_e, Xte_c), range(len(EMOTIONS))); ms = metrics_class(Ste_c, predict_torch(best_s, Xte_c), range(len(STANCES)))
        char_metrics[side] = {"emotion_rule": r_e, "emotion_logistic": metrics_class(Ete_c, lr_e.predict(Xte_c), range(len(EMOTIONS))), "emotion_gbdt": metrics_class(Ete_c, gb_e.predict(Xte_c), range(len(EMOTIONS))),
                              "emotion_mlp_seeds": runs_e, "emotion_mlp_best": me,
                              "stance_rule": r_s, "stance_logistic": metrics_class(Ste_c, lr_s.predict(Xte_c), range(len(STANCES))), "stance_gbdt": metrics_class(Ste_c, gb_s.predict(Xte_c), range(len(STANCES))),
                              "stance_mlp_seeds": runs_s, "stance_mlp_best": ms}
        save_model_bundle(best_e, {"task": f"char_{side}_emotion", "classes": EMOTIONS, "device": device}, models / f"char_{side}_emotion_mlp.pt")
        save_model_bundle(best_s, {"task": f"char_{side}_stance", "classes": STANCES, "device": device}, models / f"char_{side}_stance_mlp.pt")
    # 4c relationship delta regression
    rel_keys = [("u_a", "trust"), ("u_a", "closeness"), ("u_b", "trust"), ("u_b", "closeness"), ("a_b", "trust"), ("a_b", "closeness")]
    Rtr_d = np.array([turn_vector(x) for x in tr], np.float32); Rdv_d = np.array([turn_vector(x) for x in dv], np.float32); Rte_d = np.array([turn_vector(x) for x in te], np.float32)
    ytr_r = np.array([[x["teacher"]["relationship"]["rel_delta"][k][s] for k, s in rel_keys] for x in tr], np.float32)
    ydv_r = np.array([[x["teacher"]["relationship"]["rel_delta"][k][s] for k, s in rel_keys] for x in dv], np.float32)
    yte_r = np.array([[x["teacher"]["relationship"]["rel_delta"][k][s] for k, s in rel_keys] for x in te], np.float32)
    ridge_r = Ridge(alpha=1.0).fit(Rtr_d, ytr_r); r_runs = []; best_rd = None; brd = -1
    for sd in seeds:
        w, _ = train_torch_mlp(Rtr_d, ytr_r, Rdv_d, ydv_r, task="regression", seed=sd, device=device)
        dv_mse = -float(np.mean((predict_torch(w, Rdv_d, "regression") - ydv_r) ** 2))
        if dv_mse > brd: brd = dv_mse; best_rd = w
        r_runs.append({"seed": sd, "dev_mse": round(-dv_mse, 8)})
    def reg_metrics(pred):
        mae = float(np.abs(pred - yte_r).mean()); mse = float(((pred - yte_r) ** 2).mean())
        zero_mae = float(np.abs(yte_r).mean())
        # directional sign accuracy on non-tiny deltas
        mask = np.abs(yte_r) > 1e-4; sign_acc = float(((np.sign(pred) == np.sign(yte_r))[mask]).mean()) if mask.any() else 0.0
        return {"mae": round(mae, 6), "mse": round(mse, 8), "zero_baseline_mae": round(zero_mae, 6), "sign_acc": round(sign_acc, 4)}
    rel_metrics = {"ridge": reg_metrics(ridge_r.predict(Rte_d)), "mlp_best_seed": max(r_runs, key=lambda r: -r["dev_mse"])["seed"] if r_runs else None,
                   "mlp_seeds": r_runs, "mlp_test": reg_metrics(predict_torch(best_rd, Rte_d, "regression"))}
    # persona differentiation: predictions A vs B differ on test (load stored bundle weights)
    def torch_predict_from_bundle(path, X):
        b = torch.load(path, weights_only=False); meta = b["meta"]
        # reconstruct MLP dims from state dict
        sd = b["state_dict"]
        lins = sorted([(k, v) for k, v in sd.items() if k.startswith("mlp.net.") and k.endswith(".weight")], key=lambda kv: int(kv[0].split(".")[2]))
        d_in = lins[0][1].shape[1]; hidden = lins[0][1].shape[0]; out_dim = lins[-1][1].shape[0]
        m = MLP(d_in, out_dim, hidden); m.load_state_dict({k.replace("mlp.", ""): v for k, v in sd.items() if k.startswith("mlp.")})
        w = MLPWithScaler(m, sd["mean"].numpy(), sd["scale"].numpy()).eval()
        return predict_torch(w, X, "classification")
    _, _, _ = char_rows(te, "A"); Xte_a, _, _ = char_rows(te, "A"); Xte_b, _, _ = char_rows(te, "B")
    # A and B feature spaces identical for paired test items; predict both with their bundles
    e_a = torch_predict_from_bundle(models / "char_A_emotion_mlp.pt", Xte_a); e_b = torch_predict_from_bundle(models / "char_B_emotion_mlp.pt", Xte_b)
    s_a = torch_predict_from_bundle(models / "char_A_stance_mlp.pt", Xte_a); s_b = torch_predict_from_bundle(models / "char_B_stance_mlp.pt", Xte_b)
    gold_diff_e = np.array([te[i]["teacher"]["relationship"]["A"]["emotion"] != te[i]["teacher"]["relationship"]["B"]["emotion"] for i in range(len(te))])
    pred_diff_e = (e_a != e_b)
    metrics["tasks"]["relationship_personality"] = {
        "memory_recall": {"rule": eval_recall(pred_rule_m), "ridge": eval_recall(pred_ridge_m), "gbdt": eval_recall(pred_gb_m), "mlp_seeds": m_runs, "mlp_test": eval_recall(pred_mlp_m)},
        "character_A": char_metrics["A"], "character_B": char_metrics["B"],
        "persona_differentiation": {"gold_diff_rate": round(float(gold_diff_e.mean()), 4), "pred_diff_rate": round(float(pred_diff_e.mean()), 4),
                                     "agreement": round(float((pred_diff_e == gold_diff_e).mean()), 4)},
        "relationship_delta": rel_metrics,
        "adopt_memory": bool(eval_recall(pred_mlp_m)["f1"] - max(eval_recall(pred_rule_m)["f1"], eval_recall(pred_gb_m)["f1"], eval_recall(pred_ridge_m)["f1"]) >= 0.02),
        "adopt_emotion": bool(min(char_metrics["A"]["emotion_mlp_best"]["acc"] - max(char_metrics["A"]["emotion_rule"]["acc"], char_metrics["A"]["emotion_gbdt"]["acc"]),
                               char_metrics["B"]["emotion_mlp_best"]["acc"] - max(char_metrics["B"]["emotion_rule"]["acc"], char_metrics["B"]["emotion_gbdt"]["acc"])) >= 0.02),
        "adopt_stance": bool(min(char_metrics["A"]["stance_mlp_best"]["acc"] - max(char_metrics["A"]["stance_rule"]["acc"], char_metrics["A"]["stance_gbdt"]["acc"]),
                              char_metrics["B"]["stance_mlp_best"]["acc"] - max(char_metrics["B"]["stance_rule"]["acc"], char_metrics["B"]["stance_gbdt"]["acc"])) >= 0.02),
    }
    save_model_bundle(best_m, {"task": "memory_recall_ranker", "device": device}, models / "memory_recall_ranker_mlp.pt")
    save_model_bundle(best_rd, {"task": "relationship_delta", "feature_dim": int(Rtr_d.shape[1]), "out_dim": len(rel_keys), "device": device}, models / "relationship_delta_mlp.pt")
    # overall summary & write
    if device == "cuda":
        info["peak_vram_gb"] = round(torch.cuda.max_memory_allocated() / 1024**3, 3)
    metrics["meta"] = info
    (out / "model_metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    # csv summary
    rows = []
    def add(task, method, metric, value):
        rows.append({"task": task, "method": method, "metric": metric, "value": value})
    for t in ("turn_control", "dialogue_quality_ranker", "lookahead_replanning"):
        d = metrics["tasks"][t]
        for m in ("baseline_rule", "logistic", "gbdt", "ridge", "mlp_best_seed_test", "mlp_test"):
            if m in d:
                for k, v in d[m].items():
                    if isinstance(v, (int, float)): add(t, m, k, v)
    add("turn_control", "mlp_best_seed_test", "decision", metrics["tasks"]["turn_control"]["decision"])
    add("dialogue_quality_ranker", "mlp_test", "decision", metrics["tasks"]["dialogue_quality_ranker"]["decision"])
    add("lookahead_replanning", "mlp_best_seed_test", "decision", metrics["tasks"]["lookahead_replanning"]["decision"])
    with open(out / "model_metrics.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["task", "method", "metric", "value"]); w.writeheader(); w.writerows(rows)
    print("TRAIN_EVAL_DONE device", device, "tasks", list(metrics["tasks"].keys()))
    print("turn", metrics["tasks"]["turn_control"]["baseline_rule"]["acc"], "->", metrics["tasks"]["turn_control"]["mlp_best_seed_test"]["acc"], metrics["tasks"]["turn_control"]["decision"])
    print("quality", metrics["tasks"]["dialogue_quality_ranker"]["baseline_rule"]["top1_acc"], "->", metrics["tasks"]["dialogue_quality_ranker"]["mlp_test"]["top1_acc"], metrics["tasks"]["dialogue_quality_ranker"]["decision"])
    print("replan", metrics["tasks"]["lookahead_replanning"]["baseline_rule"]["acc"], "->", metrics["tasks"]["lookahead_replanning"]["mlp_best_seed_test"]["acc"], metrics["tasks"]["lookahead_replanning"]["decision"])
    print("memory_f1", metrics["tasks"]["relationship_personality"]["memory_recall"]["rule"]["f1"], "->", metrics["tasks"]["relationship_personality"]["memory_recall"]["mlp_test"]["f1"])
    print("emotion A", metrics["tasks"]["relationship_personality"]["character_A"]["emotion_rule"]["acc"], "->", metrics["tasks"]["relationship_personality"]["character_A"]["emotion_mlp_best"]["acc"])
    print("emotion B", metrics["tasks"]["relationship_personality"]["character_B"]["emotion_rule"]["acc"], "->", metrics["tasks"]["relationship_personality"]["character_B"]["emotion_mlp_best"]["acc"])


if __name__ == "__main__":
    main()

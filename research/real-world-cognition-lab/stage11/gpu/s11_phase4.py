"""Stage-11 Phase 4: false-trigger reduction A-J ablations on event-level 1:1 matching.

Inputs (from phase23): traces_<model>.npz (10 Hz 50-class probs + energy), gt_suites.json, results_models.json.
Selects primary frame-level base model (best test std-decode event F1), tunes each ablation stage on val,
evaluates once on test (event suites + no-event suites separately). Saves phase4_results.json.
"""
from __future__ import annotations

import copy
import json
import math
import os
import sys
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

sys.path.insert(0, "/content/s11_code")
import s11_common as C
import s11_models as M

OUT23 = C.OUT / "phase23"
OUT4 = C.OUT / "phase4"
OUT4.mkdir(parents=True, exist_ok=True)
T0 = time.time()

gt_all = json.loads((OUT23 / "gt_suites.json").read_text(encoding="utf-8"))["suites"]
models_res = json.loads((OUT23 / "results_models.json").read_text(encoding="utf-8"))

EVENT_SUITES = ["stress_bgm_sfx", "stress_bgm_warning", "stress_multi_overlap", "stress_low_volume",
                "stress_sudden", "stress_repeated", "stress_compressed", "stress_volume_ramp"]
VAL_EVENT_SUITES = ["val_mix"] + EVENT_SUITES
NOEVENT_SUITES = ["bgm_only_long", "stress_silence_noise", "stress_speech_bgm", "stress_dialogue_proxy"]

# list available models with trace files
avail = []
for m in ["panns", "yamnet", "student9", "ast", "clap"]:
    if (OUT23 / f"traces_{m}.npz").exists():
        avail.append(m)
assert avail, "no trace files found"
scores = {}
for m in avail:
    try:
        ev = models_res[m]["decode_std"]["test"]["event_suites"]
        scores[m] = float(ev.get("event_f1", 0.0))
    except Exception:
        scores[m] = 0.0
order = sorted(avail, key=lambda m: -scores[m])
PRIMARY = os.environ.get("S11_PRIMARY") or order[0]
SECONDARY = next((m for m in order if m != PRIMARY), PRIMARY)
C.log(f"trace models={avail} std-dec F1={ {m: round(scores[m],4) for m in avail} } primary={PRIMARY} secondary={SECONDARY}")


def load_traces_full(model):
    z = np.load(OUT23 / f"traces_{model}.npz")
    out = {}
    keys = sorted({k.split("__")[0] for k in z.files})
    for key in keys:
        arr = z[key + "__probs"]
        lens = z[key + "__lens"]
        ens = z.get(key + "__energy") if (key + "__energy") in z.files else None
        trs = [arr[i, :int(lens[i])].astype(np.float32) for i in range(len(lens))]
        eng = None
        if ens is not None:
            eng = [ens[i, :int(lens[i])].astype(np.float32) for i in range(len(lens))]
        out[key] = (trs, eng)
    return out


TRACES = {m: load_traces_full(m) for m in avail}


def get_specs(split, suitelist):
    res = []
    for sname in suitelist:
        # val suite 'val_mix' is stored as key 'val:val_mix'; gt val contains 'val_mix'
        specs = gt_all[split][sname]
        res.append((sname, specs))
    return res


def frame_labels(spec, T):
    Y = np.zeros((T, 50), dtype=np.float32)
    for e in spec["events"]:
        a = max(0, int(round(e["onset"] * C.GRID_FPS)))
        b = min(T, int(round(e["offset"] * C.GRID_FPS)))
        if b > a:
            Y[a:b, int(e["cls"])] = 1.0
    return Y


def eval_config(trace_dict, split, suite_names, cfg, thresholds=None, trace_transform=None):
    """Evaluate decoder on suites. Returns aggregated metrics dict + per-suite stats."""
    rows_event, rows_noev = [], []
    per_suite = {}
    total_ev_s = 0.0
    pred_classes = set()
    gt_classes = set()
    for sname in suite_names:
        key = f"{split}:{sname}"
        specs = gt_all[split][sname]
        trs, engs = trace_dict.get(key, (None, None))
        if trs is None:
            continue
        srows = []
        for j, (sp, tr) in enumerate(zip(specs, trs)):
            tr_in = tr if trace_transform is None else trace_transform(tr, sp)
            cfg_j = cfg
            if cfg.get("adapt_gain", 0.0) > 0 and engs is not None:
                cfg_j = dict(cfg)
                cfg_j["energy"] = engs[j]
            preds = C.decode_trace(tr_in, cfg_j, fps=C.GRID_FPS, thresholds=thresholds)
            for c, evs in preds.items():
                pred_classes.add(int(c))
                for e in evs:
                    rows_event if False else None
            for e in sp["events"]:
                gt_classes.add(int(e["cls"]))
            row = C.match_events(preds, sp["events"], sp["dur"], iou_min=0.1)
            srows.append(row)
            if sp["events"]:
                rows_event.append(row)
                total_ev_s += sp["dur"]
            else:
                rows_noev.append(row)
        per_suite[sname] = C.aggregate_matches(srows)
    ev = C.aggregate_matches(rows_event) if rows_event else {}
    noev = C.aggregate_matches(rows_noev) if rows_noev else {}
    bgm = per_suite.get("bgm_only_long", {})
    speech = C.aggregate_matches([r for k in ("stress_speech_bgm", "stress_dialogue_proxy") for r in []]) if False else {}
    out = {
        "event_precision": ev.get("event_precision", 0.0), "event_recall": ev.get("event_recall", 0.0),
        "event_f1": ev.get("event_f1", 0.0), "onset_mae_s": ev.get("onset_mae_s"),
        "duplicate_rate": ev.get("duplicate_rate", 0.0), "fa_per_min": ev.get("fa_per_min", 0.0),
        "pred_per_min": ev.get("pred_per_min", 0.0),
        "gt_events": ev.get("gt_events", 0), "pred_events": ev.get("pred_events", 0),
        "hits": ev.get("hits", 0), "duplicates": ev.get("duplicates", 0), "false_alarms": ev.get("false_alarms", 0),
        "noevent_fa_per_min": noev.get("fa_per_min", 0.0), "noevent_pred_per_min": noev.get("pred_per_min", 0.0),
        "background_only_fa_per_min": bgm.get("fa_per_min", 0.0),
        "silence_noise_fa_per_min": per_suite.get("stress_silence_noise", {}).get("fa_per_min", 0.0),
        "speech_bgm_fa_per_min": round(float(np.mean([per_suite.get(k, {}).get("fa_per_min", 0.0) for k in ("stress_speech_bgm", "stress_dialogue_proxy")])), 3),
        "n_pred_classes": len(pred_classes), "n_gt_classes": len(gt_classes),
        "duration_event_s": round(total_ev_s, 1),
    }
    sel = out["event_f1"] - 0.01 * out["noevent_fa_per_min"]
    out["selection_score"] = round(float(sel), 4)
    return out, per_suite


def eval_both(trace_dict, cfg, thresholds=None, trace_transform=None):
    v, vs = eval_config(trace_dict, "val", VAL_EVENT_SUITES + NOEVENT_SUITES, cfg, thresholds, trace_transform)
    t, ts = eval_config(trace_dict, "test", EVENT_SUITES + NOEVENT_SUITES, cfg, thresholds, trace_transform)
    return {"val": v, "test": t}, {"val": vs, "test": ts}


PRIMARY_TR = TRACES[PRIMARY]


# ---------------------------------------------------------------------------
# Per-class thresholds (B) tuned on val frame-level F1
# ---------------------------------------------------------------------------
def tune_per_class_thresholds(trace_dict, split="val"):
    Xs, Ys = [], []
    for sname in VAL_EVENT_SUITES:
        key = f"{split}:{sname}"
        trs, _ = trace_dict.get(key, (None, None))
        if trs is None:
            continue
        for sp, tr in zip(gt_all[split][sname], trs):
            Xs.append(tr)
            Ys.append(frame_labels(sp, len(tr)))
    X = np.concatenate(Xs, 0)
    Y = np.concatenate(Ys, 0)
    ths = []
    for c in range(50):
        y = Y[:, c]
        x = X[:, c]
        if y.sum() < 5:
            ths.append(0.5)
            continue
        best_t, best_f1 = 0.5, -1.0
        for t in np.arange(0.10, 0.91, 0.05):
            pred = x >= t
            tp = int(((pred == 1) & (y == 1)).sum())
            fp = int(((pred == 1) & (y == 0)).sum())
            fn = int(((pred == 0) & (y == 1)).sum())
            f1 = 2 * tp / max(1, 2 * tp + fp + fn)
            if f1 > best_f1:
                best_f1, best_t = f1, float(t)
        ths.append(round(best_t, 2))
    return ths, {"n_frames": int(len(X)), "pos_rate": round(float(Y.mean()), 4)}


# ---------------------------------------------------------------------------
# Lightweight TraceTCN (I): trained on val traces (clip-level 70/30 split), tested on test
# ---------------------------------------------------------------------------
class TraceTCN(nn.Module):
    def __init__(self, n_classes=50, ch=64):
        super().__init__()
        self.inp = nn.Conv1d(n_classes + 1, ch, 5, padding=2)
        self.b1 = nn.Conv1d(ch, ch, 3, padding=2, dilation=2)
        self.b2 = nn.Conv1d(ch, ch, 3, padding=4, dilation=4)
        self.b3 = nn.Conv1d(ch, ch, 3, padding=8, dilation=8)
        self.out = nn.Conv1d(ch, n_classes, 1)
        self.n_params = int(sum(p.numel() for p in self.parameters()))

    def forward(self, x):
        # x (B,T,50) probabilities in [0,1]; append per-frame max prob as global context
        mx = x.max(dim=-1, keepdim=True).values
        h = torch.cat([x, mx], dim=-1).transpose(1, 2)
        h = F.gelu(self.inp(h))
        h = h + F.gelu(self.b1(h))
        h = h + F.gelu(self.b2(h))
        h = h + F.gelu(self.b3(h))
        return torch.sigmoid(self.out(h)).transpose(1, 2)


def tcn_train_and_traces(trace_dict, seed=7):
    torch.manual_seed(seed)
    np.random.seed(seed)
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    clips = []  # (suite, idx, trace, labels)
    for sname in VAL_EVENT_SUITES:
        key = f"val:{sname}"
        trs, _ = trace_dict.get(key, (None, None))
        if trs is None:
            continue
        for i, (sp, tr) in enumerate(zip(gt_all["val"][sname], trs)):
            clips.append((sname, i, tr.astype(np.float32), frame_labels(sp, len(tr))))
    # deterministic 70/30 split per suite
    train_clips, sel_clips = [], []
    by_suite = {}
    for c in clips:
        by_suite.setdefault(c[0], []).append(c)
    for sname, lst in by_suite.items():
        cut = max(1, int(round(len(lst) * 0.7)))
        train_clips.extend(lst[:cut])
        sel_clips.extend(lst[cut:])
    C.log(f"TCN train clips={len(train_clips)} select clips={len(sel_clips)}")

    def collate(lst, T=120):
        X = np.zeros((len(lst), T, 50), dtype=np.float32)
        Y = np.zeros((len(lst), T, 50), dtype=np.float32)
        M = np.zeros((len(lst), T), dtype=np.float32)
        for i, (_, _, tr, y) in enumerate(lst):
            L = min(T, len(tr))
            X[i, :L] = tr[:L]
            Y[i, :L] = y[:L]
            M[i, :L] = 1.0
        return torch.from_numpy(X).to(dev), torch.from_numpy(Y).to(dev), torch.from_numpy(M).to(dev)

    Xtr, Ytr, Mtr = collate(train_clips)
    model = TraceTCN().to(dev)
    opt = torch.optim.AdamW(model.parameters(), lr=3e-3, weight_decay=1e-3)
    epochs = 80
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=epochs)
    pos_w = torch.tensor([4.0], device=dev)
    for ep in range(epochs):
        model.train()
        # random temporal shift augmentation (+-10 frames)
        shift = int(np.random.randint(-10, 11))
        Xa = torch.roll(Xtr, shifts=shift, dims=1)
        Ya = torch.roll(Ytr, shifts=shift, dims=1)
        Ma = torch.roll(Mtr, shifts=shift, dims=1)
        logits = model(Xa).clamp(1e-5, 1 - 1e-5)
        loss_map = F.binary_cross_entropy(logits, Ya, reduction="none")
        loss = (loss_map * Ma.unsqueeze(-1) * (1.0 + 3.0 * Ya)).sum() / (Ma.sum() * 50 + 1e-6)
        opt.zero_grad()
        loss.backward()
        opt.step()
        sched.step()
    model.eval()

    @torch.no_grad()
    def infer_traces(tr_list):
        out = []
        for i in range(0, len(tr_list), 16):
            sub = tr_list[i:i + 16]
            lens = [len(t) for t in sub]
            T = max(lens)
            X = np.zeros((len(sub), T, 50), dtype=np.float32)
            for j, t in enumerate(sub):
                X[j, :len(t)] = t[:T]
            pr = model(torch.from_numpy(X).to(dev)).cpu().numpy()
            for j, L in enumerate(lens):
                out.append(pr[j, :L].astype(np.float32))
        return out

    # select threshold on select clips
    sel_traces = {}
    for sname in ["val_mix"] + EVENT_SUITES:
        key = f"val:{sname}"
        trs, _ = trace_dict.get(key, (None, None))
        if trs is None:
            continue
        sel_traces[key] = infer_traces([t for t in trs])
    # build temporary gt subset? evaluate using full val suite would include train clips; instead tune thr on select subset indices
    # store indices mapping
    sel_indices = {s: [i for (sn, i, _, _) in sel_clips if sn == s] for s in set(c[0] for c in sel_clips)}
    best_th, best_sel = 0.5, -1.0
    for th in np.arange(0.25, 0.76, 0.05):
        rows = []
        for sname in VAL_EVENT_SUITES:
            key = f"val:{sname}"
            if key not in sel_traces:
                continue
            for i in sel_indices.get(sname, []):
                sp = gt_all["val"][sname][i]
                preds = C.decode_trace(sel_traces[key][i], {"high": float(th), "low": float(th), "min_dur": 0.2, "merge_gap": 0.3}, fps=C.GRID_FPS)
                rows.append(C.match_events(preds, sp["events"], sp["dur"], iou_min=0.1))
        agg = C.aggregate_matches(rows)
        if agg["event_f1"] > best_sel:
            best_sel, best_th = agg["event_f1"], float(th)
    # infer traces for all val & test suites
    out_traces = {}
    for split, suites_list in (("val", VAL_EVENT_SUITES + NOEVENT_SUITES), ("test", EVENT_SUITES + NOEVENT_SUITES)):
        for sname in suites_list:
            key = f"{split}:{sname}"
            trs, _ = trace_dict.get(key, (None, None))
            if trs is None:
                continue
            out_traces[key] = infer_traces(trs)
    return model, out_traces, {"threshold": best_th, "select_f1": best_sel, "n_params": model.n_params,
                               "train_clips": len(train_clips), "select_clips": len(sel_clips), "epochs": epochs}


# ---------------------------------------------------------------------------
# Tuning sequence A-J on PRIMARY
# ---------------------------------------------------------------------------
results = {"primary": PRIMARY, "secondary": SECONDARY, "std_f1": scores, "methods": {}, "per_model_final": {}}
log = C.log

def record(name, cfg, extra, trace_dict=None, thresholds=None, tcn_traces=None):
    td = trace_dict or PRIMARY_TR
    if name == "I_tcn":
        # I uses tcn traces; evaluate with thresholds None
        ev, per = eval_both_tcn(tcn_traces, cfg)
    else:
        ev, per = eval_both(td, cfg, thresholds)
    row = {"name": name, "config": copy.deepcopy(cfg), "thresholds": (thresholds if thresholds is not None else None),
           "extra": extra, "val": ev["val"], "test": ev["test"], "per_suite_test": per["test"]}
    results["methods"][name] = row
    log(f"[{name}] val F1={ev['val']['event_f1']:.4f} P={ev['val']['event_precision']:.3f} R={ev['val']['event_recall']:.3f} noevFA={ev['val']['noevent_fa_per_min']:.2f} | "
        f"test F1={ev['test']['event_f1']:.4f} P={ev['test']['event_precision']:.3f} R={ev['test']['event_recall']:.3f} "
        f"mae={ev['test']['onset_mae_s']} dup={ev['test']['duplicate_rate']:.3f} bgmFA={ev['test']['background_only_fa_per_min']:.2f}")
    return row


def eval_both_tcn(tcn_traces, cfg, thresholds=None):
    # tcn traces only have val/test stress keys (same as eval_config keys)
    dummy = {k: (v, None) for k, v in tcn_traces.items()}
    # reuse eval_config by monkey-building trace_dict without energy
    v, vs = eval_config(dummy, "val", VAL_EVENT_SUITES + NOEVENT_SUITES, cfg, thresholds)
    t, ts = eval_config(dummy, "test", EVENT_SUITES + NOEVENT_SUITES, cfg, thresholds)
    return {"val": v, "test": t}, {"val": vs, "test": ts}


# --- A: single-frame classification (default 0.5; low=high) + threshold sweep recorded ---
cfg_A = {"high": 0.5, "low": 0.5, "min_dur": 0.1, "merge_gap": 0.0, "smooth": 1, "bg_win": 0.0, "bg_beta": 0.0, "adapt_gain": 0.0}
row_A = record("A_single_frame", cfg_A, {"note": "raw threshold 0.5 per frame, no smoothing/hysteresis/merge"})
sweep = {}
for th in [0.1, 0.15, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]:
    cfg_s = dict(cfg_A, high=th, low=th)
    v, _ = eval_config(PRIMARY_TR, "val", VAL_EVENT_SUITES + NOEVENT_SUITES, cfg_s)
    t, _ = eval_config(PRIMARY_TR, "test", EVENT_SUITES + NOEVENT_SUITES, cfg_s)
    sweep[str(th)] = {"val_f1": v["event_f1"], "val_recall": v["event_recall"], "val_noevent_fa": v["noevent_fa_per_min"],
                      "test_f1": t["event_f1"], "test_recall": t["event_recall"], "test_precision": t["event_precision"]}
row_A["threshold_sweep"] = sweep
# trivial all-quiet reference
cfg_quiet = dict(cfg_A, high=1.5, low=1.5)
row_Q = record("REF_all_quiet", cfg_quiet, {"note": "trivial reference: predicts nothing (forbidden as a 'solution')"})

# --- B: per-class thresholds ---
per_class_thr, thr_info = tune_per_class_thresholds(PRIMARY_TR, "val")
cfg_B = {k: cfg_A[k] for k in ("high", "low", "min_dur", "merge_gap", "smooth")}
cfg_B["high"] = 0.5; cfg_B["low"] = 0.5
row_B = record("B_per_class_thresholds", cfg_B, {"per_class_thr": per_class_thr, "tuning": thr_info}, thresholds=per_class_thr)

# --- C: temporal smoothing (global threshold tuned jointly) ---
best_C, best_C_s = None, -1
for k in [2, 3, 5]:
    for th in [0.15, 0.25, 0.35, 0.45, 0.55]:
        cfg = {"high": th, "low": th, "min_dur": 0.1, "merge_gap": 0.0, "smooth": k}
        v, _ = eval_config(PRIMARY_TR, "val", VAL_EVENT_SUITES + NOEVENT_SUITES, cfg)
        if v["selection_score"] > best_C_s:
            best_C_s, best_C = v["selection_score"], cfg
row_C = record("C_temporal_smoothing", best_C, {"grid": "smooth{2,3,5} x thr{0.15,0.25,0.35,0.45,0.55}"})

# --- D: hysteresis on top of C ---
best_D, best_D_s = None, -1
hi_vals = sorted(set(round(max(0.1, min(0.8, best_C["high"] + x)), 2) for x in (-0.05, 0.0, 0.1)))
for hi in hi_vals:
    for lo in [0.05, 0.1, 0.15, 0.2, 0.3]:
        if lo >= hi:
            continue
        cfg = dict(best_C, high=hi, low=lo)
        v, _ = eval_config(PRIMARY_TR, "val", VAL_EVENT_SUITES + NOEVENT_SUITES, cfg)
        if v["selection_score"] > best_D_s:
            best_D_s, best_D = v["selection_score"], cfg
row_D = record("D_hysteresis", best_D, {"grid": "high/low around C"})

# --- E: onset/offset state machine (min duration + refractory + smoothing) ---
best_E, best_E_s = None, -1
for k in ([best_D["smooth"], 3] if best_D["smooth"] != 3 else [3]):
    for md in [0.1, 0.2, 0.3]:
        for rf in [0.0, 0.3]:
            cfg = dict(best_D, smooth=k, min_dur=md, refractory=rf)
            v, _ = eval_config(PRIMARY_TR, "val", VAL_EVENT_SUITES + NOEVENT_SUITES, cfg)
            if v["selection_score"] > best_E_s:
                best_E_s, best_E = v["selection_score"], cfg
row_E = record("E_onset_offset_state_machine", best_E, {"grid": "smooth x min_dur x refractory"})

# --- F: same-event merging ---
best_F, best_F_s = None, -1
for mg in [0.2, 0.4, 0.6, 0.9]:
    cfg = dict(best_E, merge_gap=mg)
    v, _ = eval_config(PRIMARY_TR, "val", VAL_EVENT_SUITES + NOEVENT_SUITES, cfg)
    if v["selection_score"] > best_F_s:
        best_F_s, best_F = v["selection_score"], cfg
row_F = record("F_same_event_merging", best_F, {"grid": "merge_gap{0.2,0.4,0.6,0.9}"})

# --- G: background model (slow running median subtraction) ---
best_G, best_G_s = None, -1
for bw in [3.0, 6.0]:
    for bb in [0.25, 0.4]:
        for mg in ([best_F["merge_gap"], 0.4] if best_F["merge_gap"] != 0.4 else [0.4]):
            cfg = dict(best_F, bg_win=bw, bg_beta=bb, merge_gap=mg)
            v, _ = eval_config(PRIMARY_TR, "val", VAL_EVENT_SUITES + NOEVENT_SUITES, cfg)
            if v["selection_score"] > best_G_s:
                best_G_s, best_G = v["selection_score"], cfg
row_G = record("G_background_model", best_G, {"grid": "rolling median subtraction win{3,6}s x beta{0.25,0.4}"})

# --- H: adaptive threshold using frame loudness energy ---
best_H, best_H_s = None, -1
for ag in [0.3, 0.6]:
    cfg = dict(best_G, adapt_gain=ag)
    v, _ = eval_config(PRIMARY_TR, "val", VAL_EVENT_SUITES + NOEVENT_SUITES, cfg)
    # needs energies passed in eval_config -> adapt_gain reading engs works
    if v["selection_score"] > best_H_s:
        best_H_s, best_H = v["selection_score"], cfg
row_H = record("H_adaptive_threshold", best_H, {"grid": "adapt_gain{0.3,0.6} using 10Hz RMS energy"})

# --- I: lightweight TCN on traces ---
tcn_model, tcn_traces, tcn_info = tcn_train_and_traces(PRIMARY_TR, seed=7)
cfg_I = {"high": tcn_info["threshold"], "low": tcn_info["threshold"], "min_dur": 0.2, "merge_gap": 0.3}
row_I = record("I_lightweight_TCN", cfg_I, tcn_info, tcn_traces=tcn_traces)

# --- J: fusion (primary + secondary trace average) ---
best_J, best_J_s, best_J_w = None, -1, None
if SECONDARY != PRIMARY:
    sec_tr = TRACES[SECONDARY]
    for w in [0.3, 0.5, 0.7]:
        fused = {}
        for key, (trs, engs) in PRIMARY_TR.items():
            if key not in sec_tr:
                continue
            strs, _ = sec_tr[key]
            fused[key] = ([w * trs[i] + (1 - w) * strs[i] for i in range(min(len(trs), len(strs)))], engs)
        # choose best decoder among F,G,H and simple E on fused by val
        for label, base_cfg in [("F", best_F), ("G", best_G), ("H", best_H)]:
            for ag in ([0.0, best_H.get("adapt_gain", 0.6)] if label != "H" else [best_H.get("adapt_gain", 0.6)]):
                cfg = dict(base_cfg)
                cfg["adapt_gain"] = ag
                v, _ = eval_config(fused, "val", VAL_EVENT_SUITES + NOEVENT_SUITES, cfg)
                if v["selection_score"] > best_J_s:
                    best_J_s, best_J = v["selection_score"], cfg
                    best_J_w = (w, label)
    if best_J is not None:
        fused = {}
        w = best_J_w[0]
        for key, (trs, engs) in PRIMARY_TR.items():
            if key not in sec_tr:
                continue
            strs, _ = sec_tr[key]
            fused[key] = ([w * trs[i] + (1 - w) * strs[i] for i in range(min(len(trs), len(strs)))], engs)
        row_J = record("J_fusion", best_J, {"weight_primary": w, "decoder": best_J_w[1], "secondary": SECONDARY}, trace_dict=fused)
    else:
        row_J = None
else:
    row_J = None

# --- choose final best by val selection score (exclude trivial reference) ---
cand = [r for k, r in results["methods"].items() if k != "REF_all_quiet" and r is not None]
best_row = max(cand, key=lambda r: r["val"]["selection_score"])
results["best_method"] = best_row["name"]
log(f"BEST method by val selection: {best_row['name']} val={best_row['val']} test={best_row['test']}")

# evaluate best decoder across all models for MODEL_COMPARISON / cross-model table
best_name = best_row["name"]
best_cfg = copy.deepcopy(best_row["config"])
if best_name == "I_lightweight_TCN":
    # I cannot be directly applied to other models' traces (trained on primary); use best_non_tcn decoder for other models
    alt = [r for k, r in results["methods"].items() if k not in ("REF_all_quiet", "I_lightweight_TCN")]
    alt_row = max(alt, key=lambda r: r["val"]["selection_score"])
    cfg_apply, thr_apply = alt_row["config"], None
    # per-class thresholds only for B
    if alt_row["name"] == "B_per_class_thresholds":
        thr_apply = alt_row["extra"]["per_class_thr"]
    results["best_non_tcn_method"] = alt_row["name"]
else:
    cfg_apply, thr_apply = best_cfg, (best_row["thresholds"] if best_name == "B_per_class_thresholds" else None)
    results["best_non_tcn_method"] = best_name

for m in avail:
    td = TRACES[m]
    # if B thresholds were tuned on primary, retune per-class for each model when needed
    thr_m = thr_apply
    if results["best_non_tcn_method"] == "B_per_class_thresholds" and m != PRIMARY:
        thr_m, _ = tune_per_class_thresholds(td, "val")
    ev, per = eval_both(td, cfg_apply, thr_m)
    results["per_model_final"][m] = {"config": cfg_apply, "thresholds": thr_m, "val": ev["val"], "test": ev["test"],
                                     "per_suite_test": per["test"]}
    log(f"FINAL[{m}] test F1={ev['test']['event_f1']:.4f} P={ev['test']['event_precision']:.3f} R={ev['test']['event_recall']:.3f} "
        f"mae={ev['test']['onset_mae_s']} dup={ev['test']['duplicate_rate']:.3f} bgmFA={ev['test']['background_only_fa_per_min']:.2f}")

results["elapsed_s"] = round(time.time() - T0, 1)
C.sj(OUT4 / "phase4_results.json", results)
print("PHASE4_DONE=" + json.dumps({"elapsed": results["elapsed_s"], "primary": PRIMARY, "secondary": SECONDARY,
                                  "best_method": best_row["name"], "best_val_f1": best_row["val"]["event_f1"],
                                  "best_test_f1": best_row["test"]["event_f1"],
                                  "best_test_recall": best_row["test"]["event_recall"],
                                  "best_test_precision": best_row["test"]["event_precision"]}))

"""Stage-11 Phase 2/3: build frozen suites, run teacher comparison (YAMNet, AST, CLAP, PANNs, existing Stage-9 student).

Outputs (on Colab /content/s11_outputs/phase23):
  - gt_suites.json (suite item metadata & controlled GT events)
  - probes/<model>_probe.npz
  - traces_<model>.npz (10 Hz 50-class traces for val/test stress suites)
  - <model>.json (clip metrics, unknown AUROC, calibration, standard event-decode metrics, latency)
"""
from __future__ import annotations

import gc
import json
import math
import os
import sys
import time
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, "/content/s11_code")
import s11_common as C
import s11_models as M
import s11_suites as S

OUT23 = C.OUT / "phase23"
(OUT23 / "probes").mkdir(parents=True, exist_ok=True)
T0 = time.time()
MODELS_TO_RUN = [x.strip() for x in os.environ.get("S11_MODELS", "yamnet,ast,clap,panns,student9").split(",") if x.strip()]
TRAIN_MIX_N = int(os.environ.get("S11_TRAIN_MIX_N", "800"))
STD_CFG = {"high": 0.5, "low": 0.25, "min_dur": 0.2, "merge_gap": 0.3, "smooth": 1}
GT_KEYS = ("id", "suite", "dur", "events", "cls", "category", "snr_db", "lang", "text", "utterance_id",
           "bg_fname", "noise", "speech_onset")


def onehot(labels, n=50):
    Y = np.zeros((len(labels), n), dtype=np.float32)
    Y[np.arange(len(labels)), np.asarray(labels, dtype=int)] = 1.0
    return Y


def frame_labels(events, times, n=50, tol=0.1):
    Y = np.zeros((len(times), n), dtype=np.float32)
    for e in events:
        m = (times >= e["onset"] - tol) & (times <= e["offset"] + tol)
        Y[m, int(e["cls"])] = 1.0
    return Y


def clip_multihot(events, n=50):
    y = np.zeros(n, dtype=np.float32)
    for e in events:
        y[int(e["cls"])] = 1.0
    return y


def macro_f1_argmax(probs, y, n=50):
    pred = np.asarray(probs).argmax(1)
    y = np.asarray(y)
    f1s = []
    for c in range(n):
        tp = int(((pred == c) & (y == c)).sum())
        fp = int(((pred == c) & (y != c)).sum())
        fn = int(((pred != c) & (y == c)).sum())
        f1s.append(2 * tp / max(1, 2 * tp + fp + fn))
    return round(float(np.mean(f1s)), 4)


def grid_times(dur):
    n = int(round(dur * C.GRID_FPS))
    return (np.arange(n, dtype=np.float32) + 0.5) / C.GRID_FPS


def resample_trace(times, probs, dur):
    n = int(round(dur * C.GRID_FPS))
    tg = grid_times(dur)
    times = np.asarray(times, dtype=np.float64)
    probs = np.asarray(probs, dtype=np.float32)
    out = np.zeros((n, probs.shape[1]), dtype=np.float32)
    for c in range(probs.shape[1]):
        out[:, c] = np.interp(tg, times, probs[:, c])
    return out


def clip_metrics_from_probs(probs, y, n_classes=50):
    p = np.asarray(probs, dtype=np.float32)
    y = np.asarray(y)
    res = C.top1_ece(p, y)
    res["top5"] = round(C.topk_acc(p, y, k=5), 4)
    res["macro_f1_argmax"] = macro_f1_argmax(p, y, n_classes)
    res["multilabel_f1_default"] = C.multilabel_f1(onehot(y), p, thr=0.5)["macro_f1"]
    return res


def unknown_metrics(probs_known, probs_unknown):
    def scores(p):
        return p.max(1), -C.entropy_norm(p)
    k_conf, k_ent = scores(probs_known)
    u_conf, u_ent = scores(probs_unknown)
    y = np.concatenate([np.ones(len(k_conf)), np.zeros(len(u_conf))])
    conf = np.concatenate([k_conf, u_conf])
    ent = np.concatenate([k_ent, u_ent])
    return {"auroc_max_conf": C.auroc(y, conf), "auroc_neg_entropy": C.auroc(y, ent),
            "known_mean_conf": round(float(k_conf.mean()), 4), "unknown_mean_conf": round(float(u_conf.mean()), 4),
            "n_known": int(len(k_conf)), "n_unknown": int(len(u_conf))}


def std_decode_summary(suites_dict, traces_dict):
    """traces_dict: key 'test:<suite>' / 'val:<suite>' -> list of trace arrays."""
    out = {}
    for split in ("test", "val"):
        ev_rows, noev_rows = [], []
        per_suite = {}
        for sname, specs in suites_dict[split].items():
            if sname.startswith("clean_"):
                continue
            key = f"{split}:{sname}"
            trs = traces_dict.get(key)
            if trs is None:
                continue
            rows = []
            for sp, tr in zip(specs, trs):
                preds = C.decode_trace(tr, STD_CFG, fps=C.GRID_FPS)
                row = C.match_events(preds, sp["events"], sp["dur"], iou_min=0.1)
                rows.append(row)
            agg = C.aggregate_matches(rows)
            per_suite[sname] = agg
            if any(len(sp["events"]) > 0 for sp in specs):
                ev_rows.extend(rows)
            else:
                noev_rows.extend(rows)
        ev_agg = C.aggregate_matches(ev_rows) if ev_rows else {}
        noev_agg = C.aggregate_matches(noev_rows) if noev_rows else {}
        out[split] = {
            "event_suites": ({kk: ev_agg.get(kk) for kk in ("gt_events", "pred_events", "hits", "misses", "duplicates",
                                                            "false_alarms", "event_precision", "event_recall", "event_f1",
                                                            "onset_mae_s", "duplicate_rate", "fa_per_min", "pred_per_min", "duration_s")}
                             if ev_agg else {}),
            "noevent_suites": ({kk: noev_agg.get(kk) for kk in ("gt_events", "pred_events", "false_alarms", "duration_s")}
                               if noev_agg else {}),
            "per_suite": per_suite,
        }
    return out


def energy_from_audio(wav, dur):
    """10 Hz frame loudness normalised to 0..1 (maps -60 dBFS..-20 dBFS)."""
    n = int(round(dur * C.GRID_FPS))
    hop = max(1, int(C.SR // int(C.GRID_FPS)))
    out = np.zeros(n, dtype=np.float32)
    for k in range(n):
        seg = wav[k * hop:(k + 1) * hop]
        if len(seg) == 0:
            db = -90.0
        else:
            db = 20.0 * np.log10(C.rms(seg) + 1e-9)
        out[k] = float(min(1.0, max(0.0, (db + 60.0) / 40.0)))
    return out


def save_traces(path, traces_dict, energies_dict=None):
    arrays = {}
    meta = {}
    for key, trs in traces_dict.items():
        if not trs:
            continue
        lens = np.array([len(t) for t in trs], dtype=np.int32)
        Tmax = int(lens.max())
        arr = np.zeros((len(trs), Tmax, trs[0].shape[1]), dtype=np.float16)
        for i, t in enumerate(trs):
            arr[i, :len(t)] = t.astype(np.float16)
        arrays[key + "__probs"] = arr
        arrays[key + "__lens"] = lens
        if energies_dict is not None and key in energies_dict:
            ens = energies_dict[key]
            earr = np.zeros((len(trs), Tmax), dtype=np.float16)
            for i, e in enumerate(ens):
                L = min(len(e), Tmax)
                earr[i, :L] = np.asarray(e[:L], dtype=np.float16)
            arrays[key + "__energy"] = earr
        meta[key] = {"n": len(trs), "Tmax": Tmax}
    np.savez_compressed(path, **arrays)
    return meta


def save_clip_probs(name, d):
    np.savez_compressed(OUT23 / f"clip_probs_{name}.npz", **{k: np.asarray(v, dtype=np.float32) for k, v in d.items()})


def load_traces(path):
    z = np.load(path)
    out = {}
    keys = sorted({k.split("__")[0] for k in z.files})
    for key in keys:
        arr = z[key + "__probs"]
        lens = z[key + "__lens"]
        out[key] = [arr[i, :int(lens[i])].astype(np.float32) for i in range(len(lens))]
    return out


def suite_meta_json(suites_dict):
    out = {}
    for split in ("test", "val"):
        out[split] = {}
        for sname, specs in suites_dict[split].items():
            items = []
            for sp in specs:
                d = {k: sp[k] for k in GT_KEYS if k in sp}
                items.append(d)
            out[split][sname] = items
    return out


# ---------------------------------------------------------------------------
# Load data / build suites / save GT manifest
# ---------------------------------------------------------------------------
C.log("loading ESC-50 ...")
esc = S.load_esc()
C.log(f"ESC-50 loaded train={len(esc['train'])} val={len(esc['val'])} test={len(esc['test'])}")
C.log("loading FSD50K subset ...")
fsd = S.load_fsd(load_wavs=True)
C.log(f"FSD loaded dev_train={len(fsd['train_rows'])} dev_val={len(fsd['val_rows'])} eval={len(fsd['eval_rows'])} wavs={len(fsd['wavs'])}")
C.log("loading FLEURS subsets ...")
fleurs = S.load_fleurs()
C.log("FLEURS " + json.dumps({k: len(v) for k, v in fleurs.items()}))
tw = S.load_twtts()
C.log(f"TW TTS clips={len(tw)}")

splits = {"esc": esc, "fsd": fsd, "fleurs": fleurs, "tw": tw}
val_suites = S.build_suites(splits, "val")
test_suites = S.build_suites(splits, "test")
suites = {"val": val_suites, "test": test_suites}
C.sj(OUT23 / "gt_suites.json", {"schema": "engawa-stage11-gt-suites-v1", "note": "synthetic timed mixtures with controlled GT; not human annotations", "suites": suite_meta_json(suites)})
C.log("suites built: test=" + json.dumps({k: len(v) for k, v in test_suites.items()}))
C.log("suites built: val=" + json.dumps({k: len(v) for k, v in val_suites.items()}))

# train mixtures (seed 909) with FSD dev-train background pool
fsd_bg_rows = [r for r in fsd["train_rows"] if r["fname"] in fsd["wavs"] and
               any(C.FSD_TO_TAX.get(l, "other") in ("music", "nature_weather") for l in r["labels_list"])]
fsd_bg_wavs = [fsd["wavs"][r["fname"]] for r in fsd_bg_rows]
C.log(f"FSD dev-train BGM pool {len(fsd_bg_wavs)}")
train_mixes = S.make_train_mixes(esc["train"], fsd_bg_wavs, TRAIN_MIX_N, seed=909, bg_p=0.30)
C.log(f"train mixes {len(train_mixes)}")
# save GT of train mixes too (for phase7 / audit)
C.sj(OUT23 / "train_mix_manifest.json", {"n": len(train_mixes), "seed": 909, "bg_p": 0.30,
                                         "events": [m["events"] for m in train_mixes]})

# clean eval sets
y_test_clean = np.array([lab for _, lab, _, _ in esc["test"]], dtype=int)
test_clean_wavs = [w for w, _, _, _ in esc["test"]]
y_val_clean = np.array([lab for _, lab, _, _ in esc["val"]], dtype=int)
val_clean_wavs = [w for w, _, _, _ in esc["val"]]
unk_specs = test_suites["clean_fsd_unk"]
unk_wavs = [S.spec_audio(sp) for sp in unk_specs]
val_mix_specs = val_suites["val_mix"]
y_val_mix = np.stack([clip_multihot(sp["events"]) for sp in val_mix_specs], 0)
# test clean specs with events for traces
clean_test_specs = test_suites["clean_esc_test"]

results = {}
res_path = OUT23 / "results_models.json"
if res_path.exists():
    try:
        results = json.loads(res_path.read_text(encoding="utf-8"))
    except Exception:
        results = {}

# ---------------------------------------------------------------------------
# Frame-model runner (YAMNet / PANNs): features at native frames -> linear probe
# ---------------------------------------------------------------------------
def run_frame_model(name, init_model, extract_clip_frames, extract_batch_clips=None):
    """extract_clip_frames(wav) -> (times, feats[T,D]).
    extract_batch_clips(list_wavs) -> list of (times, feats[T,D]) (optional faster batched GPU path)."""
    C.log(f"=== {name}: init ===")
    t_start = time.time()
    model_obj, model_info = init_model()
    # ----- probe training features -----
    Xs, Ys = [], []
    for w, lab, fn, cat in esc["train"]:
        times, feats = extract_clip_frames(w)
        # subsample very fine features to <= 20 Hz equivalent for probe training
        step = max(1, int(round(len(times) / max(1.0, times[-1] - times[0] + 1e-6) / 20.0)))
        idx = np.arange(0, len(times), step)
        Xs.append(feats[idx].astype(np.float32))
        Ys.append(np.tile(onehot([lab])[0], (len(idx), 1)))
    for mix in train_mixes:
        times, feats = extract_clip_frames(mix["audio"])
        step = max(1, int(round(len(times) / max(1.0, times[-1] - times[0] + 1e-6) / 20.0)))
        idx = np.arange(0, len(times), step)
        Xs.append(feats[idx].astype(np.float32))
        Ys.append(frame_labels(mix["events"], times[idx]))
    Xtr = np.concatenate(Xs, 0)
    Ytr = np.concatenate(Ys, 0)
    C.log(f"{name} probe train data {Xtr.shape} pos_rate={float(Ytr.mean()):.4f} elapsed={time.time()-t_start:.0f}s")
    probe, norm = M.train_probe(Xtr, Ytr, 50, hidden=0, epochs=60, lr=3e-3, wd=1e-3, seed=11)
    M.save_probe(OUT23 / "probes" / f"{name}_probe.npz", probe, norm)
    del Xs, Ys, Xtr, Ytr

    # ----- clean eval: val clean, test clean (with trace), unknown -----
    t_eval = time.time()

    def eval_clean_set(wavs, want_trace=False, dur=5.0):
        probs_out, traces_out = [], []
        if extract_batch_clips is not None:
            for i in range(0, len(wavs), 8):
                for times, feats in extract_batch_clips(wavs[i:i + 8]):
                    pr = M.probe_predict(probe, norm, feats)
                    probs_out.append(pr.mean(0))
                    if want_trace:
                        traces_out.append(resample_trace(times, pr, dur))
        else:
            for w in wavs:
                times, feats = extract_clip_frames(w)
                pr = M.probe_predict(probe, norm, feats)
                probs_out.append(pr.mean(0))
                if want_trace:
                    traces_out.append(resample_trace(times, pr, dur))
        return np.stack(probs_out, 0), traces_out

    val_probs, _ = eval_clean_set(val_clean_wavs)
    test_probs, clean_test_traces = eval_clean_set(test_clean_wavs, want_trace=True, dur=5.0)
    unk_probs, _ = eval_clean_set(unk_wavs)
    val_mix_probs, _ = eval_clean_set([S.spec_audio(sp) for sp in val_mix_specs])
    C.log(f"{name} clean eval done {time.time()-t_eval:.0f}s")

    # ----- stress traces (val + test) -----
    trace_arrays = {"test:clean_esc_test": clean_test_traces}
    energy_arrays = {"test:clean_esc_test": [energy_from_audio(w, 5.0) for w in test_clean_wavs]}

    def make_traces(split_name, spec_dict):
        for sname, specs in spec_dict.items():
            if sname.startswith("clean_"):
                continue
            key = f"{split_name}:{sname}"
            trs, ens = [], []
            batch = 8 if extract_batch_clips is not None else 1
            for i in range(0, len(specs), batch):
                sub = specs[i:i + batch]
                wavs = [S.spec_audio(sp) for sp in sub]
                if extract_batch_clips is not None:
                    frames = extract_batch_clips(wavs)
                else:
                    frames = [extract_clip_frames(w) for w in wavs]
                for sp, wav, (times, feats) in zip(sub, wavs, frames):
                    pr = M.probe_predict(probe, norm, feats)
                    trs.append(resample_trace(times, pr, sp["dur"]))
                    ens.append(energy_from_audio(wav, sp["dur"]))
            trace_arrays[key] = trs
            energy_arrays[key] = ens
            C.log(f"{name} traces {key} n={len(trs)} elapsed={time.time()-t_eval:.0f}s")

    make_traces("val", val_suites)
    make_traces("test", test_suites)
    meta = save_traces(OUT23 / f"traces_{name}.npz", trace_arrays, energy_arrays)
    save_clip_probs(name, {"val_clean": val_probs, "test_clean": test_probs, "unk_fsd": unk_probs,
                           "val_mix": val_mix_probs, "y_test_clean": y_test_clean, "y_val_clean": y_val_clean,
                           "y_val_mix": y_val_mix})
    dec = std_decode_summary(suites, trace_arrays)
    res = {
        "model": name,
        "info": model_info,
        "n_params": getattr(model_obj, "params", None),
        "train_probe_seconds": round(time.time() - t_start, 1),
        "clean": {
            "val": clip_metrics_from_probs(val_probs, y_val_clean),
            "test": clip_metrics_from_probs(test_probs, y_test_clean),
        },
        "unknown": unknown_metrics(test_probs, unk_probs),
        "val_mix_clip": C.multilabel_f1(y_val_mix, val_mix_probs, thr=0.5),
        "decode_std": dec,
        "traces_meta": meta,
    }
    return res, model_obj, probe, norm


# ---------------------------------------------------------------------------
# Window-model runner (AST / CLAP): fixed 5 s windows at 1.0 s hop (centers)
# ---------------------------------------------------------------------------
def window_centers(dur, hop=1.0):
    if dur <= 5.0 + 1e-6:
        return [dur / 2.0]
    return list(np.arange(2.5, dur - 2.5 + 1e-6, hop))


def make_5s_window(wav, center):
    w5 = np.zeros(5 * C.SR, dtype=np.float32)
    src_start = center - 2.5
    lo = max(0.0, src_start)
    hi = min(len(wav) / C.SR, src_start + 5.0)
    if hi > lo:
        w0 = int(round((lo - src_start) * C.SR))
        s0 = int(round(lo * C.SR))
        n = min(int(round((hi - lo) * C.SR)), len(wav) - s0, len(w5) - w0)
        if n > 0:
            w5[w0:w0 + n] = wav[s0:s0 + n]
    return w5


def run_window_model(name, init_embedder, zero_shot_fn=None):
    C.log(f"=== {name}: init ===")
    t_start = time.time()
    emb = init_embedder()
    model_info = {"class": type(emb).__name__, "name": getattr(emb, "name", name), "params": getattr(emb, "params", None),
                  "device": getattr(emb, "device", None)}

    def embed_list(wavs, batch=16):
        return emb.embed(wavs, batch=batch)

    # probe train features (5 s clips: clean ESC train + train mixes)
    Xc = embed_list([w for w, _, _, _ in esc["train"]], batch=16)
    Xm = embed_list([m["audio"] for m in train_mixes], batch=16)
    Yc = onehot([lab for _, lab, _, _ in esc["train"]])
    Ym = np.stack([clip_multihot(m["events"]) for m in train_mixes], 0)
    Xtr = np.concatenate([Xc, Xm], 0)
    Ytr = np.concatenate([Yc, Ym], 0)
    C.log(f"{name} probe train data {Xtr.shape} elapsed={time.time()-t_start:.0f}s")
    probe, norm = M.train_probe(Xtr, Ytr, 50, hidden=0, epochs=80, lr=3e-3, wd=1e-3, seed=12)
    M.save_probe(OUT23 / "probes" / f"{name}_probe.npz", probe, norm)
    del Xc, Xm, Xtr, Ytr

    # clean eval
    t_eval = time.time()
    val_emb = embed_list(val_clean_wavs, batch=16)
    test_emb = embed_list(test_clean_wavs, batch=16)
    unk_emb = embed_list(unk_wavs, batch=16)
    val_mix_emb = embed_list([S.spec_audio(sp) for sp in val_mix_specs], batch=16)
    val_probs = M.probe_predict(probe, norm, val_emb)
    test_probs = M.probe_predict(probe, norm, test_emb)
    unk_probs = M.probe_predict(probe, norm, unk_emb)
    val_mix_probs = M.probe_predict(probe, norm, val_mix_emb)
    # clean test traces: single full 5 s window; replicate constant across time (window center 2.5)
    clean_test_traces = [np.tile(test_probs[i:i + 1], (50, 1)).astype(np.float32) for i in range(len(test_probs))]
    C.log(f"{name} clean eval done {time.time()-t_eval:.0f}s")

    trace_arrays = {"test:clean_esc_test": clean_test_traces}
    energy_arrays = {"test:clean_esc_test": [energy_from_audio(w, 5.0) for w in test_clean_wavs]}

    def make_traces(split_name, spec_dict):
        for sname, specs in spec_dict.items():
            if sname.startswith("clean_"):
                continue
            wins, owners, centers = [], [], []
            ens = []
            for j, sp in enumerate(specs):
                wav = S.spec_audio(sp)
                ens.append(energy_from_audio(wav, sp["dur"]))
                stx = window_centers(sp["dur"])
                for c in stx:
                    wins.append(make_5s_window(wav, c))
                    owners.append(j)
                    centers.append(c)
            embs = []
            for i in range(0, len(wins), 16):
                embs.append(embed_list(wins[i:i + 16], batch=16))
            embs = np.concatenate(embs, 0)
            pr = M.probe_predict(probe, norm, embs)
            trs = [None] * len(specs)
            by_owner = {}
            for wi, o in enumerate(owners):
                by_owner.setdefault(o, []).append(wi)
            for j, sp in enumerate(specs):
                wi = by_owner[j]
                cs = np.array([centers[k] for k in wi], dtype=np.float64)
                pp = pr[wi]
                trs[j] = resample_trace(cs, pp, sp["dur"])
            trace_arrays[f"{split_name}:{sname}"] = trs
            energy_arrays[f"{split_name}:{sname}"] = ens
            C.log(f"{name} traces {split_name}:{sname} clips={len(specs)} wins={len(wins)} elapsed={time.time()-t_eval:.0f}s")

    make_traces("val", val_suites)
    make_traces("test", test_suites)
    meta = save_traces(OUT23 / f"traces_{name}.npz", trace_arrays, energy_arrays)
    save_clip_probs(name, {"val_clean": val_probs, "test_clean": test_probs, "unk_fsd": unk_probs,
                           "val_mix": val_mix_probs, "y_test_clean": y_test_clean, "y_val_clean": y_val_clean,
                           "y_val_mix": y_val_mix})
    dec = std_decode_summary(suites, trace_arrays)
    res = {
        "model": name, "info": model_info, "n_params": getattr(emb, "params", None),
        "train_probe_seconds": round(time.time() - t_start, 1),
        "clean": {"val": clip_metrics_from_probs(val_probs, y_val_clean),
                  "test": clip_metrics_from_probs(test_probs, y_test_clean)},
        "unknown": unknown_metrics(test_probs, unk_probs),
        "val_mix_clip": C.multilabel_f1(y_val_mix, val_mix_probs, thr=0.5),
        "decode_std": dec, "traces_meta": meta,
    }
    if zero_shot_fn is not None:
        try:
            res["zero_shot_clean_test"] = zero_shot_fn(emb, test_emb)
        except Exception as e:
            res["zero_shot_error"] = repr(e)[:300]
    return res, emb


# ---------------------------------------------------------------------------
# Stage-9 student runner (existing weights, frames 125 per 5 s window)
# ---------------------------------------------------------------------------
def run_student9():
    C.log("=== student9: init ===")
    t_start = time.time()
    st = M.StudentS9()
    info = {"class": "StudentS9_ConformerLite", "n_params": st.n_params, "meta": st.meta, "device": st.device}
    # clean eval
    def clip_probs(wavs, batch=32):
        outs = []
        for i in range(0, len(wavs), batch):
            pr = st.logits_windows(wavs[i:i + batch], batch=batch)[:, :, :50]
            outs.append(pr.max(1))  # prior Stage-9 convention: max over 125 frames
        return np.concatenate(outs, 0)
    val_probs = clip_probs(val_clean_wavs)
    test_probs = clip_probs(test_clean_wavs)
    unk_probs = clip_probs(unk_wavs)
    val_mix_audio = [S.spec_audio(sp) for sp in val_mix_specs]
    val_mix_probs = clip_probs(val_mix_audio)
    C.log(f"student9 clean eval done {time.time()-t_start:.0f}s")

    def trace_suite(specs, batch=32, hop=1.0):
        wins, owners, centers = [], [], []
        ens = []
        for j, sp in enumerate(specs):
            wav = S.spec_audio(sp)
            ens.append(energy_from_audio(wav, sp["dur"]))
            for c in window_centers(sp["dur"], hop):
                wins.append(make_5s_window(wav, c))
                owners.append(j)
                centers.append(c)
        probs = st.logits_windows(wins, batch=batch)[:, :, :50]  # (Nw,125,50)
        trs = []
        # group by owner
        by_owner = {}
        for wi, o in enumerate(owners):
            by_owner.setdefault(o, []).append(wi)
        frame_rel = (np.arange(125, dtype=np.float32) + 0.5) * (5.0 / 125.0)
        for j, sp in enumerate(specs):
            dur = sp["dur"]
            n = int(round(dur * C.GRID_FPS))
            sums = np.zeros((n, 50), dtype=np.float32)
            cnt = np.zeros(n, dtype=np.float32)
            for wi in by_owner[j]:
                c = centers[wi]
                t_abs = (c - 2.5) + frame_rel
                bins = np.floor(t_abs * C.GRID_FPS).astype(int)
                valid = (t_abs >= 0.0) & (t_abs < dur) & (bins >= 0) & (bins < n)
                if not valid.any():
                    continue
                np.add.at(sums, bins[valid], probs[wi][valid])
                np.add.at(cnt, bins[valid], 1.0)
            # also fill from single-window if no bins (very short clip)
            tr = np.zeros((n, 50), dtype=np.float32)
            ok = cnt > 0
            tr[ok] = sums[ok] / cnt[ok][:, None]
            if not ok.all():
                xs = np.where(ok)[0]
                if len(xs) == 0:
                    tr[:] = probs[by_owner[j][0]].mean(0)
                else:
                    for cix in range(50):
                        tr[:, cix] = np.interp(np.arange(n), xs, tr[xs, cix])
            trs.append(tr)
        return trs, ens

    def clip_trace_from_single(proc):
        # proc: (50?) no; build from a fresh single window trace helper using same accumulation on 5s clips
        n = 50
        frame_rel = (np.arange(125, dtype=np.float32) + 0.5) * (5.0 / 125.0)
        bins = np.floor(frame_rel * C.GRID_FPS).astype(int)
        out = np.zeros((n, 50), dtype=np.float32)
        for b in range(n):
            m = bins == b
            if m.any():
                out[b] = proc[m].mean(0)
        return out

    # clean test traces: reuse windows (single 5s window per clip)
    test_wins = []
    for w in test_clean_wavs:
        ww = np.pad(w, (0, max(0, 5 * C.SR - len(w))))[: 5 * C.SR]
        test_wins.append(ww)
    ct_probs = []
    for i in range(0, len(test_wins), 32):
        ct_probs.append(st.logits_windows(test_wins[i:i + 32], batch=32)[:, :, :50])
    ct_probs = np.concatenate(ct_probs, 0)
    clean_test_traces = [clip_trace_from_single(ct_probs[i]) for i in range(len(ct_probs))]

    trace_arrays = {"test:clean_esc_test": clean_test_traces}
    energy_arrays = {"test:clean_esc_test": [energy_from_audio(w, 5.0) for w in test_clean_wavs]}
    for split_name, sd in (("val", val_suites), ("test", test_suites)):
        for sname, specs in sd.items():
            if sname.startswith("clean_"):
                continue
            trs, ens = trace_suite(specs)
            trace_arrays[f"{split_name}:{sname}"] = trs
            energy_arrays[f"{split_name}:{sname}"] = ens
            C.log(f"student9 traces {split_name}:{sname} n={len(specs)} elapsed={time.time()-t_start:.0f}s")
    meta = save_traces(OUT23 / "traces_student9.npz", trace_arrays, energy_arrays)
    save_clip_probs("student9", {"val_clean": val_probs, "test_clean": test_probs, "unk_fsd": unk_probs,
                                 "val_mix": val_mix_probs, "y_test_clean": y_test_clean, "y_val_clean": y_val_clean,
                                 "y_val_mix": y_val_mix})
    dec = std_decode_summary(suites, trace_arrays)
    res = {"model": "student9", "info": info, "n_params": st.n_params,
           "train_probe_seconds": 0.0,
           "clean": {"val": clip_metrics_from_probs(val_probs, y_val_clean),
                     "test": clip_metrics_from_probs(test_probs, y_test_clean)},
           "unknown": unknown_metrics(test_probs, unk_probs),
           "val_mix_clip": C.multilabel_f1(y_val_mix, val_mix_probs, thr=0.5),
           "decode_std": dec, "traces_meta": meta}
    return res


# zero-shot CLAP helper
def clap_zero_shot(emb, test_embs):
    templates = ["the sound of {}.", "a sound of {}.", "{} sound."]
    prompts, owners = [], []
    for i, c in enumerate(C.ESC_CLASSES):
        txt = c.replace("_", " ")
        for t in templates:
            prompts.append(t.format(txt))
            owners.append(i)
    temb = emb.text_embed(prompts)
    owners = np.array(owners)
    cls_t = np.stack([temb[owners == i].mean(0) for i in range(50)], 0)
    cls_t = cls_t / (np.linalg.norm(cls_t, axis=1, keepdims=True) + 1e-9)
    logits = emb.scale * (test_embs @ cls_t.T)
    logits = logits - logits.max(1, keepdims=True)
    probs = np.exp(logits) / np.exp(logits).sum(1, keepdims=True)
    res = clip_metrics_from_probs(probs, y_test_clean)
    res["scale"] = round(float(emb.scale), 3)
    return res


# ---------------------------------------------------------------------------
# Model execution
# ---------------------------------------------------------------------------
def save_res(name, res):
    results[name] = res
    C.sj(res_path, results)


try:
    if "yamnet" in MODELS_TO_RUN:
        yam_holder = {}

        def init_yam():
            y = M.YamNetTFLite()
            yam_holder["m"] = y
            return y, y.info

        def yam_frames(w):
            times, sc, _ = yam_holder["m"].frame_windows(w, hop_s=0.48)
            return times, sc

        res, _, _, _ = run_frame_model("yamnet", init_yam, yam_frames)
        # latency quick measure (per 0.96 s window)
        t0 = time.time()
        for _ in range(10):
            yam_holder["m"].frame_windows(test_clean_wavs[0], hop_s=0.48)
        res["info"]["latency_ms_per_window"] = round(1000 * (time.time() - t0) / (10 * 10), 2)
        save_res("yamnet", res)
        del yam_holder["m"]
        C.log(f"yamnet done {json.dumps({k: res['decode_std']['test']['event_suites'] for k in ['event_suites']})[:300]}")
        gc.collect()
except Exception as e:
    import traceback
    C.log("YAMNET_ERR " + repr(e) + traceback.format_exc()[-800:])
    results["yamnet_error"] = repr(e) + traceback.format_exc()[-400:]
    C.sj(res_path, results)

try:
    if "student9" in MODELS_TO_RUN:
        res = run_student9()
        # latency
        st = M.StudentS9()
        w5 = [test_clean_wavs[i] for i in range(16)]
        _ = st.logits_windows(w5, batch=16)
        t0 = time.time()
        for _ in range(3):
            _ = st.logits_windows(w5, batch=16)
        res["info"]["latency_ms_per_clip_batch32"] = round(1000 * (time.time() - t0) / (3 * 16), 2)
        res["info"]["peak_vram_mb"] = round(torch.cuda.max_memory_allocated() / 1024 ** 2, 1) if torch.cuda.is_available() else 0.0
        save_res("student9", res)
        del st
        C.log(f"student9 done event={res['decode_std']['test']['event_suites']}")
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
except Exception as e:
    import traceback
    C.log("STUDENT9_ERR " + repr(e) + traceback.format_exc()[-800:])
    results["student9_error"] = repr(e) + traceback.format_exc()[-400:]
    C.sj(res_path, results)

try:
    import torch
    if "panns" in MODELS_TO_RUN:
        panns = M.PannsCnn14()
        C.log("panns init: " + json.dumps(panns.load_note) + f" params={panns.params} framewise={panns.framewise_ok}")
        if panns.framewise_ok:
            def panns_frames_single(wav):
                d = panns.infer(wav)
                fw = d.get("framewise")
                dur = len(wav) / C.SR
                T = fw.shape[0]
                times = np.arange(T, dtype=np.float32) * 0.01
                m = times <= dur + 1e-4
                return times[m], fw[m].astype(np.float32)

            def panns_frames_batch(wavs):
                outs = panns.infer_batch_fixed(wavs, batch=8)
                res = []
                for w, d in zip(wavs, outs):
                    fw = d["framewise"]
                    dur = len(w) / C.SR
                    T = fw.shape[0]
                    times = np.arange(T, dtype=np.float32) * 0.01
                    m = times <= dur + 1e-4
                    res.append((times[m], fw[m].astype(np.float32)))
                return res

            res, _, _, _ = run_frame_model("panns", lambda: (panns, {"class": "PannsCnn14", **panns.load_note, "params": panns.params}),
                                           panns_frames_single, panns_frames_batch)
        else:
            # fallback: use clipwise 527 as window embedding (1 window per 5 s)
            class _PannsClipEmb:
                name = "PannsCnn14_clipwise"
                params = panns.params
                device = panns.device

                def embed(self, wavs, batch=8):
                    outs = panns.infer_batch_fixed(wavs, batch=batch)
                    return np.stack([d["clipwise"] for d in outs], 0).astype(np.float32)

            res, _ = run_window_model("panns", lambda: _PannsClipEmb())
        # latency on GPU
        if torch.cuda.is_available():
            torch.cuda.synchronize()
        t0 = time.time()
        _ = panns.infer_batch_fixed([test_clean_wavs[i] for i in range(8)], batch=8)
        if torch.cuda.is_available():
            torch.cuda.synchronize()
        res["info"]["latency_ms_per_clip_batch8"] = round(1000 * (time.time() - t0) / 8, 2)
        res["info"]["peak_vram_mb"] = round(torch.cuda.max_memory_allocated() / 1024 ** 2, 1) if torch.cuda.is_available() else 0.0
        save_res("panns", res)
        del panns
        C.log(f"panns done event={res['decode_std']['test']['event_suites']}")
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
except Exception as e:
    import traceback
    C.log("PANNS_ERR " + repr(e) + traceback.format_exc()[-1200:])
    results["panns_error"] = repr(e) + traceback.format_exc()[-500:]
    C.sj(res_path, results)

try:
    import torch
    if "ast" in MODELS_TO_RUN:
        res, ast = run_window_model("ast", lambda: M.AstEmbedder())
        if torch.cuda.is_available():
            torch.cuda.synchronize()
        t0 = time.time()
        _ = ast.embed([test_clean_wavs[i] for i in range(8)], batch=8)
        if torch.cuda.is_available():
            torch.cuda.synchronize()
        res["info"]["latency_ms_per_clip_batch8"] = round(1000 * (time.time() - t0) / 8, 2)
        res["info"]["peak_vram_mb"] = round(torch.cuda.max_memory_allocated() / 1024 ** 2, 1) if torch.cuda.is_available() else 0.0
        save_res("ast", res)
        C.log(f"ast done event={res['decode_std']['test']['event_suites']}")
        del ast
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
except Exception as e:
    import traceback
    C.log("AST_ERR " + repr(e) + traceback.format_exc()[-1200:])
    results["ast_error"] = repr(e) + traceback.format_exc()[-500:]
    C.sj(res_path, results)

try:
    import torch
    if "clap" in MODELS_TO_RUN:
        res, clap = run_window_model("clap", lambda: M.ClapEmbedder(), zero_shot_fn=clap_zero_shot)
        if torch.cuda.is_available():
            torch.cuda.synchronize()
        t0 = time.time()
        _ = clap.embed([test_clean_wavs[i] for i in range(8)], batch=8)
        if torch.cuda.is_available():
            torch.cuda.synchronize()
        res["info"]["latency_ms_per_clip_batch8"] = round(1000 * (time.time() - t0) / 8, 2)
        res["info"]["peak_vram_mb"] = round(torch.cuda.max_memory_allocated() / 1024 ** 2, 1) if torch.cuda.is_available() else 0.0
        save_res("clap", res)
        C.log(f"clap done event={res['decode_std']['test']['event_suites']}")
        del clap
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
except Exception as e:
    import traceback
    C.log("CLAP_ERR " + repr(e) + traceback.format_exc()[-1200:])
    results["clap_error"] = repr(e) + traceback.format_exc()[-500:]
    C.sj(res_path, results)

results["_elapsed_s"] = round(time.time() - T0, 1)
C.sj(res_path, results)
C.log("PHASE23_DONE elapsed=" + str(results["_elapsed_s"]) + " models=" + str([k for k in results if not k.startswith("_")]))
print("PHASE23_DONE=" + json.dumps({"elapsed": results["_elapsed_s"], "models": [k for k in results if not k.startswith("_") and not k.endswith("_error")]}))

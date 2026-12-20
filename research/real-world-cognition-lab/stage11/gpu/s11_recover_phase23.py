"""Recover phase23 results_models.json from saved traces/clip_probs after a downstream summary bug."""
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, "/content/s11_code")
import s11_common as C
import s11_models as M

OUT23 = C.OUT / "phase23"
GT = json.loads((OUT23 / "gt_suites.json").read_text(encoding="utf-8"))["suites"]
EVENT_SUITES = ["stress_bgm_sfx", "stress_bgm_warning", "stress_multi_overlap", "stress_low_volume",
                "stress_sudden", "stress_repeated", "stress_compressed", "stress_volume_ramp"]
VAL_EVENT_SUITES = ["val_mix"] + EVENT_SUITES
NOEVENT_SUITES = ["bgm_only_long", "stress_silence_noise", "stress_speech_bgm", "stress_dialogue_proxy"]
STD_CFG = {"high": 0.5, "low": 0.25, "min_dur": 0.2, "merge_gap": 0.3, "smooth": 1}


def onehot(y, n=50):
    Y = np.zeros((len(y), n), dtype=np.float32)
    Y[np.arange(len(y)), y] = 1
    return Y


def macro_f1_argmax(probs, y, n=50):
    pred = np.asarray(probs).argmax(1); y = np.asarray(y)
    f1s = []
    for c in range(n):
        tp = int(((pred == c) & (y == c)).sum()); fp = int(((pred == c) & (y != c)).sum()); fn = int(((pred != c) & (y == c)).sum())
        f1s.append(2 * tp / max(1, 2 * tp + fp + fn))
    return round(float(np.mean(f1s)), 4)


def clip_metrics(p, y):
    res = C.top1_ece(p, y)
    res["top5"] = round(C.topk_acc(p, y, k=5), 4)
    res["macro_f1_argmax"] = macro_f1_argmax(p, y)
    res["multilabel_f1_default"] = C.multilabel_f1(onehot(y), p, thr=0.5)["macro_f1"]
    return res


def unknown_metrics(pk, pu):
    def sc(p): return p.max(1), -C.entropy_norm(p)
    kc, ke = sc(pk); uc, ue = sc(pu)
    y = np.concatenate([np.ones(len(kc)), np.zeros(len(uc))])
    return {"auroc_max_conf": C.auroc(y, np.concatenate([kc, uc])),
            "auroc_neg_entropy": C.auroc(y, np.concatenate([ke, ue])),
            "known_mean_conf": round(float(kc.mean()), 4), "unknown_mean_conf": round(float(uc.mean()), 4),
            "n_known": int(len(kc)), "n_unknown": int(len(uc))}


def load_traces_simple(model):
    z = np.load(OUT23 / f"traces_{model}.npz")
    out = {}
    for key in sorted({k.split("__")[0] for k in z.files}):
        arr = z[key + "__probs"]; lens = z[key + "__lens"]
        out[key] = [arr[i, :int(lens[i])].astype(np.float32) for i in range(len(lens))]
    return out


def std_decode_summary(trace_dict):
    out = {}
    for split in ("test", "val"):
        ev_rows, noev_rows, per_suite = [], [], {}
        suites_names = list(GT[split].keys())
        for sname in suites_names:
            if sname.startswith("clean_"):
                continue
            key = f"{split}:{sname}"
            if key not in trace_dict:
                continue
            specs = GT[split][sname]
            rows = []
            for sp, tr in zip(specs, trace_dict[key]):
                preds = C.decode_trace(tr, STD_CFG, fps=C.GRID_FPS)
                rows.append(C.match_events(preds, sp["events"], sp["dur"], iou_min=0.1))
            per_suite[sname] = C.aggregate_matches(rows)
            (ev_rows if any(len(sp["events"]) > 0 for sp in specs) else noev_rows).extend(rows)
        ev = C.aggregate_matches(ev_rows) if ev_rows else {}
        nev = C.aggregate_matches(noev_rows) if noev_rows else {}
        out[split] = {
            "event_suites": ({k: ev.get(k) for k in ("gt_events", "pred_events", "hits", "misses", "duplicates", "false_alarms",
                                                      "event_precision", "event_recall", "event_f1", "onset_mae_s",
                                                      "duplicate_rate", "fa_per_min", "pred_per_min", "duration_s")} if ev else {}),
            "noevent_suites": ({k: nev.get(k) for k in ("gt_events", "pred_events", "false_alarms", "duration_s")} if nev else {}),
            "per_suite": per_suite,
        }
    return out


res = {}
LOG = OUT23 / "recover_log.txt"
def _rlog(s):
    with LOG.open("a", encoding="utf-8") as f:
        f.write(s + "\n")

try:
    for m in ["yamnet", "student9", "panns"]:
        if not (OUT23 / f"traces_{m}.npz").exists():
            continue
        _rlog(f"start {m}")
        tr = load_traces_simple(m)
        _rlog(f"loaded traces {m}")
        z = np.load(OUT23 / f"clip_probs_{m}.npz")
        y_test = z["y_test_clean"].astype(int); y_val = z["y_val_clean"].astype(int)
        val_mix = z["val_mix"].astype(np.float32)
        y_val_mix = np.zeros((len(val_mix), 50), dtype=np.float32)
        for i, sp in enumerate(GT["val"]["val_mix"]):
            for e in sp["events"]:
                y_val_mix[i, int(e["cls"])] = 1.0
        dec = std_decode_summary(tr)
        _rlog(f"decoded {m}")
        zt = np.load(OUT23 / f"traces_{m}.npz")
        meta = {k[:-len("__lens")]: {"n": int(len(zt[k])), "Tmax": int(zt[k].max())} for k in zt.files if k.endswith("__lens")}
        entry = {
            "model": m, "recovered": True,
            "clean": {"val": clip_metrics(z["val_clean"], y_val), "test": clip_metrics(z["test_clean"], y_test)},
            "unknown": unknown_metrics(z["test_clean"], z["unk_fsd"]),
            "val_mix_clip": C.multilabel_f1(y_val_mix, val_mix, thr=0.5),
            "decode_std": dec, "traces_meta": meta,
        }
        if m == "yamnet":
            y = M.YamNetTFLite()
            w = np.zeros(80000, dtype=np.float32)
            t0 = time.time(); y.frame_windows(w, 0.48); ms5 = (time.time() - t0) * 1000
            entry["info"] = {"class": "YamNetTFLite", **y.info, "bytes": int((C.MODELS / "yamnet.tflite").stat().st_size),
                             "latency_ms_per_5s_clip": round(ms5, 2)}
            entry["n_params"] = None
        elif m == "student9":
            entry["info"] = {"class": "StudentS9_ConformerLite", "n_classes": 250, "note": "existing Stage-9 checkpoint"}
            entry["n_params"] = 597706
        elif m == "panns":
            entry["info"] = {"class": "PannsCnn14", "mode": "DecisionLevelMax", "params": 81837071, "device": "cuda"}
            entry["n_params"] = 81837071
        res[m] = entry
        _rlog("RECOVER " + json.dumps({"m": m, "clean_top1": entry["clean"]["test"]["top1"],
                                       "unk_auroc": entry["unknown"]["auroc_max_conf"],
                                       "std_event": {k: entry["decode_std"]["test"]["event_suites"].get(k) for k in ("event_f1", "event_precision", "event_recall")}}))
        print(_rlog.__name__, m, flush=True)
    res["_recovered"] = True
    C.sj(OUT23 / "results_models.json", res)
    _rlog("RECOVER_DONE")
    print("RECOVER_DONE", list(res.keys()), flush=True)
except Exception as e:
    import traceback
    _rlog("ERR " + repr(e) + "\n" + traceback.format_exc())
    raise

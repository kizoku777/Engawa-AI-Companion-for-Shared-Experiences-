"""Stage 10.5 Phase 4/5: evaluate Stage 10 baselines + simple supervised probes on the semantic real-game dataset.

Windows: semantic events + event-free negative windows (inputs/semantic_events.json), features computed from 2 fps 160x90
sequences extracted from the raw videos (temp cache).
Outputs:
  results/semantic_eval.json
  results/semantic_features.npz (compact per-window features for reuse)
  MODEL_COMPARISON.csv (semantic + proxy/Stage10 baseline rows; Stage10.5 section)
"""
from __future__ import annotations
import csv, json, os, sys, time
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import s10_5_common as S
import s10_common as C
import torch
from sklearn.linear_model import LogisticRegression
from stage10_gpu_core import (frame_feature_row, S8FrameCNN, load_s9_cnn, s8_cnn_input_pair, s8_predict_pairs, GameUINet, device)

SEQ_DIR = S.DATA_TMP / "seq_160x90_2fps"
FPS = 2


def load_seq(key):
    p = SEQ_DIR / f"{key}.npz"
    if not p.exists(): return None
    return np.array(np.load(p)["frames"])


@torch.no_grad()
def precompute_video(key, seq, ocr_texts):
    T = len(seq); feats = {k: np.zeros(T, np.float32) for k in ["A", "B", "F", "C", "D", "G_imp", "G_max", "ocr_cue", "ocr_nchg"]}
    gcls = np.zeros((T, len(C.EVENTS)), np.float32)
    if T < 2: return feats, gcls
    # A,B,F features via Stage10 frame_feature_row on consecutive 2fps frames
    for i in range(1, T):
        r = frame_feature_row(seq[i - 1], seq[i], ocr_text=None)
        feats["A"][i] = r["frame_diff"]
        feats["B"][i] = r["sc_conf"] if r["sc_important"] else r["sc_conf"] * 0.35
        feats["F"][i] = r["hud_border_minus_center"] * 4.0 + r["hud_edge_delta"] * 1.5
    # CNN baselines
    try:
        s8 = S8FrameCNN(); ck = torch.load(S.S10 / "inputs/reused_stage9/s8_vis_cnn.pt", map_location="cpu", weights_only=False)
        s8.load_state_dict(ck["state_dict"]); s8.to(device).eval()
        pairs = np.stack([s8_cnn_input_pair(seq[i - 1], seq[i]) for i in range(1, T)], 0)
        feats["C"][1:] = s8_predict_pairs(s8, pairs)
    except Exception as e:
        print("S8 error", key, repr(e)[:120], flush=True)
    try:
        s9 = load_s9_cnn(S.S10 / "inputs/reused_stage9/s9_vis_cnn.pt")
        cur = torch.from_numpy(seq.astype(np.float32) / 255.0).permute(0, 3, 1, 2); prev = torch.roll(cur, 1, 0); prev[0] = cur[0]
        outs = []
        for i in range(0, T, 128):
            c = cur[i:i + 128].to(device); p = prev[i:i + 128].to(device); df = (c - p).abs().mean(1, keepdim=True)
            outs.append(torch.sigmoid(s9(torch.cat([c, p, df], 1))).reshape(-1).cpu().numpy())
        feats["D"][:] = np.concatenate(outs)
    except Exception as e:
        print("S9 error", key, repr(e)[:120], flush=True)
    try:
        gck = torch.load(S.S10 / "weights/gameui_net_fp32.pt", map_location="cpu", weights_only=False)
        g = GameUINet(int(gck.get("n_classes", len(C.EVENTS))), int(gck.get("base", 24))).to(device).eval(); g.load_state_dict(gck["state_dict"])
        cur = torch.from_numpy(seq.astype(np.float32) / 255.0).permute(0, 3, 1, 2); prev = torch.roll(cur, 1, 0); prev[0] = cur[0]
        for i in range(0, T, 128):
            c = cur[i:i + 128].to(device); p = prev[i:i + 128].to(device); df = (c - p).abs().mean(1, keepdim=True)
            cl, imp, _ = g(torch.cat([c, p, df], 1))
            pr = torch.softmax(cl.float(), -1).cpu().numpy(); feats["G_imp"][i:i + len(pr)] = torch.sigmoid(imp.float()).reshape(-1).cpu().numpy()
            feats["G_max"][i:i + len(pr)] = pr.max(1); gcls[i:i + len(pr)] = pr
    except Exception as e:
        print("G error", key, repr(e)[:120], flush=True)
    # OCR cue features from Phase1 cache (960x540 1 fps texts, aligned to 2 fps index by floor(i/2))
    if ocr_texts:
        prev_nums = None
        for i in range(T):
            ti = min(len(ocr_texts) - 1, i // 2)
            txt = ocr_texts[ti] or ""
            of = C.ocr_rule_features(txt); feats["ocr_cue"][i] = min(2.0, float(of["cue_count"]))
            nums = tuple(sorted(of["numbers"]))
            if i % 2 == 0:
                feats["ocr_nchg"][i] = 1.0 if (prev_nums is not None and nums != prev_nums) else 0.0
                prev_nums = nums
    return feats, gcls


def window_feats(feats, gcls, t_s, T, win_steps=8):
    e = min(T - 1, int(round(t_s * FPS))); a = max(0, e - win_steps)
    if e <= a: a = max(0, e - 1)
    out = {}
    for k, arr in feats.items():
        seg = arr[a:e + 1]
        out[f"{k}_max"] = float(seg.max()) if len(seg) else 0.0
        out[f"{k}_last"] = float(arr[e])
    cls_mean = gcls[a:e + 1].mean(0) if len(gcls[a:e + 1]) else np.zeros(gcls.shape[1], np.float32)
    return out, cls_mean, e


def binary_metrics(y, pred):
    return C.binary_metrics(y, pred)


def eval_score(name, scores_tr, y_tr, scores_ev, y_ev, split_ev):
    th, vf1, vm = C.best_threshold(y_tr, scores_tr, "f1")
    pred = (scores_ev >= th).astype(int); bm = binary_metrics(y_ev, pred)
    out = {"method": name, "threshold_train_title": round(float(th), 4), "train_f1_at_thr": vf1, "auroc_heldout": None, "auroc_heldout_ci95": None,
           "precision": bm["precision"], "recall": bm["recall"], "f1": bm["f1"], "tp": bm["tp"], "fp": bm["fp"], "fn": bm["fn"], "tn": bm["tn"],
           "precision_ci95": C.wilson_ci(bm["tp"], bm["tp"] + bm["fp"]), "recall_ci95": C.wilson_ci(bm["tp"], bm["tp"] + bm["fn"]), "auroc": None}
    a = C.auroc(y_ev, scores_ev)
    out["auroc_heldout"] = None if a is None else round(float(a), 4)
    out["auroc_heldout_ci95"] = C.bootstrap_ci(y_ev, scores_ev, lambda a_, b_: C.auroc(a_, b_), n_boot=400)
    # per split (test_title / unseen_extra_title) auroc
    per = {}
    for sp in sorted(set(split_ev)):
        m = np.array([s == sp for s in split_ev]); yy = y_ev[m]; ss = scores_ev[m]
        if len(set(yy.tolist())) < 2: continue
        aa = C.auroc(yy, ss); per[sp] = {"n": int(m.sum()), "n_pos": int(yy.sum()), "auroc": round(float(aa), 4), "ci95": C.bootstrap_ci(yy, ss, lambda a_, b_: C.auroc(a_, b_), n_boot=300)}
    out["per_split"] = per
    return out


def main():
    t0 = time.time(); torch.set_num_threads(max(1, os.cpu_count() or 1))
    doc = json.loads((S.INPUTS / "semantic_events.json").read_text(encoding="utf-8"))
    events = doc["events"]; negatives = doc["negatives"]
    p1 = json.loads((S.DATA_TMP / "phase1_ocr_texts.json").read_text(encoding="utf-8")) if (S.DATA_TMP / "phase1_ocr_texts.json").exists() else {}
    keys = sorted({w["video_key"] for w in events + negatives})
    cache = {}
    for k in keys:
        seq = load_seq(k)
        if seq is None:
            print("no lowres sequence for", k, "- windows skipped", flush=True); continue
        texts = p1.get(k, {}).get("960x540", {}).get("texts") if isinstance(p1.get(k), dict) else None
        cdir = S.DATA_TMP / "sem_feat_cache"; cdir.mkdir(parents=True, exist_ok=True); cp = cdir / f"{k}.npz"
        if cp.exists():
            zz = np.load(cp); feats = {n: zz[f"f_{n}"] for n in ["A", "B", "F", "C", "D", "G_imp", "G_max", "ocr_cue", "ocr_nchg"]}; gcls = zz["gcls"]
            print(f"[semantic] features {k}: loaded cache T={len(seq)}", flush=True)
        else:
            feats, gcls = precompute_video(k, seq, texts)
            np.savez_compressed(cp, gcls=gcls, **{f"f_{n}": arr for n, arr in feats.items()})
            print(f"[semantic] features {k}: T={len(seq)} A/B/F/C/D/G means={feats['A'].mean():.4f}/{feats['B'].mean():.3f}/{feats['F'].mean():.3f}/{feats['C'].mean():.3f}/{feats['D'].mean():.3f}/{feats['G_imp'].mean():.3f}", flush=True)
        cache[k] = (feats, gcls, len(seq))
    def build_rows(items, is_event):
        rows = []
        for w in items:
            k = w["video_key"]
            if k not in cache: continue
            feats, gcls, T = cache[k]
            f, cls_mean, e = window_feats(feats, gcls, w["t_s"], T)
            f["video_key"] = k; f["t_s"] = w["t_s"]; f["split"] = w["split"]; f["game"] = w["game"]; f["event_type"] = w["event_type"]
            f["label"] = 1 if is_event else 0; f["subject"] = w.get("subject", "none"); f["window_id"] = w.get("event_id") or w.get("window_id")
            f["cls_mean"] = cls_mean.tolist()
            rows.append(f)
        return rows
    win_events = build_rows(events, True); win_negs = build_rows(negatives, False)
    rows = win_events + win_negs
    FEATS = ["A", "B", "F", "C", "D", "G_imp", "ocr_cue", "ocr_nchg"]
    scores_by = {}
    for m in FEATS:
        scores_by[m] = np.array([r[f"{m}_max"] for r in rows], float)
    y = np.array([r["label"] for r in rows], int); splits = np.array([r["split"] for r in rows], dtype=object)
    tr = splits == "train_title"; ho = ~tr
    ev_ho = ho & (y == 1); neg_ho = ho & (y == 0)
    # event-type mapping for G on events
    S10_EVENTS = C.EVENTS; reverse = {"attack": "damage", "repeated_failure": "retry"}
    def map_ev(e): return reverse.get(e, e)
    type_true = []; type_pred_g = []; type_pred_lr = []
    for r in win_events:
        cm = np.array(r["cls_mean"]); g_pred = map_ev(S10_EVENTS[int(cm.argmax())])
        type_true.append(r["event_type"]); type_pred_g.append(g_pred)
    results = {"schema": "engawa-stage10_5-semantic-eval-v1", "annotation_type": doc["annotation_type"],
               "n_events_total": len(events), "n_negatives_total": len(negatives), "n_windows_used": len(rows), "n_events_used": len(win_events), "n_negatives_used": len(win_negs),
               "train_windows": {"n": int(tr.sum()), "pos": int((tr & (y == 1)).sum())}, "heldout_windows": {"n": int(ho.sum()), "pos": int(ev_ho.sum()), "neg": int(neg_ho.sum())},
               "baselines_heldout": {}, "baselines_per_event_type_recall": {}, "classifier_G": {}, "student_probe": {}, "video_durations_s": {k: round(cache[k][2] / FPS, 1) for k in cache}}
    for m in FEATS:
        s = scores_by[m]
        res = eval_score(m, s[tr], y[tr], s[ho], y[ho], splits[ho])
        results["baselines_heldout"][m] = res
        # recall on each event type at train-tuned threshold
        th = res["threshold_train_title"]; per_type = {}
        for et in sorted(set(r["event_type"] for r in win_events)):
            idx = [i for i, r in enumerate(rows) if r["label"] == 1 and r["split"] != "train_title" and r["event_type"] == et]
            if idx: per_type[et] = {"n": len(idx), "recall_at_thr": round(float((s[idx] >= th).mean()), 3)}
        results["baselines_per_event_type_recall"][m] = per_type
        print(m, "heldout AUROC", res["auroc_heldout"], "P/R/F1", res["precision"], res["recall"], res["f1"], flush=True)
    # G event type classification on held-out events
    ho_event_rows = [r for r in win_events if r["split"] != "train_title"]
    gpred = [map_ev(S10_EVENTS[int(np.argmax(r["cls_mean"]))]) for r in ho_event_rows]
    yt = [r["event_type"] for r in ho_event_rows]
    cm = C.confusion_matrix(yt, gpred, S.SEMANTIC_EVENTS)
    results["classifier_G"] = {"n_heldout_events": len(ho_event_rows), "accuracy": round(float(np.mean(np.array(yt) == np.array(gpred))), 4),
                               "labels": S.SEMANTIC_EVENTS, "confusion_matrix": np.asarray(cm).tolist() if not isinstance(cm, list) else cm}
    # simple supervised probe on train-title semantic windows (NOT teacher distillation): LR on 8 max features
    Xtr = np.stack([[r[f"{m}_max"] for m in FEATS] for r in rows if r["split"] == "train_title"], 0)
    ytr = y[tr]
    Xho = np.stack([[r[f"{m}_max"] for m in FEATS] for r in rows if r["split"] != "train_title"], 0)
    yho = y[ho]
    # standardize using train stats
    mu = Xtr.mean(0); sd = Xtr.std(0) + 1e-6
    clf = LogisticRegression(max_iter=1000, class_weight="balanced", C=1.0).fit((Xtr - mu) / sd, ytr)
    s_tr_lr = clf.predict_proba((Xtr - mu) / sd)[:, 1]; s_ho_lr = clf.predict_proba((Xho - mu) / sd)[:, 1]
    lr_res = eval_score("student_LR_semantic", s_tr_lr, ytr, s_ho_lr, yho, splits[ho]); lr_res["features"] = FEATS
    results["student_probe"]["LR_8feat_semantic_train_titles"] = lr_res
    print("student LR heldout AUROC", lr_res["auroc_heldout"], "P/R/F1", lr_res["precision"], lr_res["recall"], lr_res["f1"], "thr", lr_res["threshold_train_title"], flush=True)
    # student event-type classifier (LR multinomial on train-title events; features + G class probs?)
    ev_tr = [r for r in win_events if r["split"] == "train_title"]; ev_ho = [r for r in win_events if r["split"] != "train_title"]
    eta = sorted(set(r["event_type"] for r in win_events)); e2i = {e: i for i, e in enumerate(eta)}
    if len(ev_tr) >= 10:
        Xte_tr = np.stack([list(np.array(r["cls_mean"])) + [r[f"{m}_max"] for m in FEATS] for r in ev_tr], 0)
        yte_tr = np.array([e2i[r["event_type"]] for r in ev_tr])
        Xte_ho = np.stack([list(np.array(r["cls_mean"])) + [r[f"{m}_max"] for m in FEATS] for r in ev_ho], 0)
        yte_ho = np.array([e2i[r["event_type"]] for r in ev_ho])
        try:
            clf_t = LogisticRegression(max_iter=1500, class_weight="balanced", C=0.5).fit(Xte_tr, yte_tr)
            pred_t = clf_t.predict(Xte_ho)
            cm_t = C.confusion_matrix([eta[i] for i in yte_ho], [eta[i] for i in pred_t], eta)
            results["student_probe"]["LR_event_type"] = {"n_train": len(ev_tr), "n_heldout": len(ev_ho), "accuracy": round(float(np.mean(pred_t == yte_ho)), 4),
                                                         "macro_f1": round(float(C.macro_f1_from_cm(cm_t)), 4), "labels": eta, "confusion_matrix": np.asarray(cm_t).tolist() if not isinstance(cm_t, list) else cm_t}
        except Exception as e:
            results["student_probe"]["LR_event_type"] = {"error": repr(e)[:200]}
    # continuous stream detection on held-out titles for top zero-shot baselines (A, F, G_imp) and student LR
    stream = {}
    ho_keys = [k for k in cache if any(r["split"] != "train_title" and r["video_key"] == k for r in rows)]
    def rolling_max(arr, w=8):
        out = np.zeros_like(arr)
        for i in range(len(arr)):
            out[i] = arr[max(0, i - w + 1):i + 1].max()
        return out
    for m in ["A", "F", "G_imp", "B", "C", "D"]:
        th = results["baselines_heldout"][m]["threshold_train_title"]
        key_stats = {}
        for k in ho_keys:
            feats, gcls, T = cache[k]; score = rolling_max(feats[m])
            sig = score >= th
            # rising-edge + 2s cooldown (4 steps at 2fps)
            onsets = []; last = -10**9
            for i in range(len(sig)):
                if sig[i] and (i == 0 or not sig[i - 1]):
                    if i - last >= 4: onsets.append(i / FPS); last = i
            evs = sorted([r["t_s"] for r in rows if r["label"] == 1 and r["split"] != "train_title" and r["video_key"] == k])
            used = set(); tp = 0; dup = 0; fp = 0
            for et in evs:
                cand = [j for j, ot in enumerate(onsets) if j not in used and abs(ot - et) <= 2.5]
                if cand: used.add(cand[0]); tp += 1
            for j, ot in enumerate(onsets):
                if j not in used:
                    if any(abs(ot - et) <= 2.5 for et in evs): dup += 1
                    else: fp += 1
            dur_min = T / FPS / 60.0
            key_stats[k] = {"duration_min": round(dur_min, 2), "truth_events": len(evs), "detections": len(onsets), "tp": tp, "fp": fp, "fn": len(evs) - tp, "dup_within_2.5s": dup,
                            "precision": round(tp / max(1, len(onsets)), 3), "recall": round(tp / max(1, len(evs)), 3), "fp_per_min": round(fp / max(1e-9, dur_min), 3)}
        # pool titles
        dmin = sum(v["duration_min"] for v in key_stats.values()); tp = sum(v["tp"] for v in key_stats.values()); fp = sum(v["fp"] for v in key_stats.values()); fn = sum(v["fn"] for v in key_stats.values()); dup = sum(v["dup_within_2.5s"] for v in key_stats.values())
        stream[m] = {"threshold": th, "pooled": {"duration_min": round(dmin, 2), "truth_events": tp + fn, "tp": tp, "fp": fp, "fn": fn, "dup": dup,
                                                 "precision": round(tp / max(1, tp + fp), 3), "recall": round(tp / max(1, tp + fn), 3), "fp_per_min": round(fp / max(1e-9, dmin), 3)},
                     "per_video": key_stats}
        print("stream", m, stream[m]["pooled"], flush=True)
    results["stream_heldout_zero_shot"] = stream
    # student LR stream (score computed from rolling 4s max features)
    try:
        th_lr = lr_res["threshold_train_title"]; key_stats = {}
        for k in ho_keys:
            feats, gcls, T = cache[k]
            # rolling features at each step: roll-max for A,B,F,C,D,G_imp,ocr_cue,ocr_nchg
            Xs = np.stack([rolling_max(feats[m]) for m in FEATS], 1)
            sc = clf.predict_proba((Xs - mu) / sd)[:, 1]
            sig = sc >= th_lr; onsets = []; last = -10**9
            for i in range(len(sig)):
                if sig[i] and (i == 0 or not sig[i - 1]):
                    if i - last >= 4: onsets.append(i / FPS); last = i
            evs = sorted([r["t_s"] for r in rows if r["label"] == 1 and r["split"] != "train_title" and r["video_key"] == k])
            used = set(); tp = 0; dup = 0; fp = 0
            for et in evs:
                cand = [j for j, ot in enumerate(onsets) if j not in used and abs(ot - et) <= 2.5]
                if cand: used.add(cand[0]); tp += 1
            for j, ot in enumerate(onsets):
                if j not in used:
                    if any(abs(ot - et) <= 2.5 for et in evs): dup += 1
                    else: fp += 1
            dur_min = T / FPS / 60.0
            key_stats[k] = {"duration_min": round(dur_min, 2), "truth_events": len(evs), "detections": len(onsets), "tp": tp, "fp": fp, "fn": len(evs) - tp, "dup_within_2.5s": dup,
                            "precision": round(tp / max(1, len(onsets)), 3), "recall": round(tp / max(1, len(evs)), 3), "fp_per_min": round(fp / max(1e-9, dur_min), 3)}
        dmin = sum(v["duration_min"] for v in key_stats.values()); tp = sum(v["tp"] for v in key_stats.values()); fp = sum(v["fp"] for v in key_stats.values()); fn = sum(v["fn"] for v in key_stats.values()); dup = sum(v["dup_within_2.5s"] for v in key_stats.values())
        results["stream_heldout_student_LR"] = {"threshold": th_lr, "pooled": {"duration_min": round(dmin, 2), "truth_events": tp + fn, "tp": tp, "fp": fp, "fn": fn, "dup": dup,
                                                                              "precision": round(tp / max(1, tp + fp), 3), "recall": round(tp / max(1, tp + fn), 3), "fp_per_min": round(fp / max(1e-9, dmin), 3)}, "per_video": key_stats}
        print("stream student_LR", results["stream_heldout_student_LR"]["pooled"], flush=True)
    except Exception as e:
        results["stream_heldout_student_LR"] = {"error": repr(e)[:200]}
    # ROC/PR points summary maybe; save features compact
    np.savez_compressed(S.RES / "semantic_features.npz", y=y, splits=splits.astype(str), label_event=np.array([r["event_type"] for r in rows]),
                        video=np.array([r["video_key"] for r in rows]), t=np.array([r["t_s"] for r in rows]),
                        **{f"X_{m}": scores_by[m] for m in FEATS})
    results["elapsed_s"] = round(time.time() - t0, 1)
    def _conv(o):
        if isinstance(o, np.ndarray): return o.tolist()
        if isinstance(o, (np.floating,)): return float(o)
        if isinstance(o, (np.integer,)): return int(o)
        return str(o)
    (S.RES / "semantic_eval.json").write_text(json.dumps(results, ensure_ascii=False, indent=2, default=_conv), encoding="utf-8")
    print("SEMANTIC_EVAL_DONE", results["elapsed_s"], flush=True)


if __name__ == "__main__":
    main()

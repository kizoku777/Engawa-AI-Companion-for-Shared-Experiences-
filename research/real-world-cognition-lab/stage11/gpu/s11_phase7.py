"""Stage-11 Phase 7: mobile student decision, lightweight KD student training/quantization, model comparison.

Decision rule: train a new KD student ONLY if the best teacher beats existing lightweight models
(YAMNet score-probe / existing Stage-9 student) on event-level test F1 by >= 2 pts (measured in Phase 3/4).
If not, no new model is trained and YAMNet reuse + lightweight head + pure-Java state machine is recommended.
Trained on ESC-50 (CC-BY-NC-4.0) derived audio -> research/non-commercial only.
"""
from __future__ import annotations

import copy
import gc
import json
import os
import sys
import time
import zipfile
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

sys.path.insert(0, "/content/s11_code")
import s11_common as C
import s11_models as M
import s11_suites as S

OUT23 = C.OUT / "phase23"
OUT7 = C.OUT / "phase7"
OUT7.mkdir(parents=True, exist_ok=True)
T0 = time.time()
DEV = "cuda" if torch.cuda.is_available() else "cpu"
GT = json.loads((OUT23 / "gt_suites.json").read_text(encoding="utf-8"))["suites"]
P4 = json.loads((C.OUT / "phase4" / "phase4_results.json").read_text(encoding="utf-8"))
RES23 = json.loads((OUT23 / "results_models.json").read_text(encoding="utf-8"))
EVENT_SUITES = ["stress_bgm_sfx", "stress_bgm_warning", "stress_multi_overlap", "stress_low_volume",
                "stress_sudden", "stress_repeated", "stress_compressed", "stress_volume_ramp"]
VAL_EVENT_SUITES = ["val_mix"] + EVENT_SUITES
NOEVENT_SUITES = ["bgm_only_long", "stress_silence_noise", "stress_speech_bgm", "stress_dialogue_proxy"]
IMPORTANT_IDX = set(C.IMPORTANT_IDX)


def frame_labels(events, T, n=50):
    Y = np.zeros((T, n), dtype=np.float32)
    for e in events:
        a = max(0, int(round(e["onset"] * 25.0)))
        b = min(T, int(round(e["offset"] * 25.0)))
        if b > a:
            Y[a:b, int(e["cls"])] = 1.0
    return Y


def energy_from_audio(wav, dur):
    n = int(round(dur * C.GRID_FPS)); hop = max(1, int(C.SR // int(C.GRID_FPS)))
    out = np.zeros(n, dtype=np.float32)
    for k in range(n):
        seg = wav[k * hop:(k + 1) * hop]
        db = 20.0 * np.log10(C.rms(seg) + 1e-9) if len(seg) else -90.0
        out[k] = float(min(1.0, max(0.0, (db + 60.0) / 40.0)))
    return out


def eval_decode(trace_dict, split, suites, cfg, thresholds=None):
    rows_ev, rows_noev, per_suite = [], [], {}
    for sname in suites:
        key = f"{split}:{sname}"
        if key not in trace_dict:
            continue
        trs, engs = trace_dict[key]
        specs = GT[split][sname]
        srows = []
        for j, (sp, tr) in enumerate(zip(specs, trs)):
            cfg_j = cfg
            if cfg.get("adapt_gain", 0.0) > 0 and engs is not None:
                cfg_j = dict(cfg); cfg_j["energy"] = engs[j]
            preds = C.decode_trace(tr, cfg_j, fps=C.GRID_FPS, thresholds=thresholds)
            row = C.match_events(preds, sp["events"], sp["dur"], iou_min=0.1)
            srows.append(row)
            if sp["events"]:
                rows_ev.append(row)
            else:
                rows_noev.append(row)
        per_suite[sname] = C.aggregate_matches(srows)
    ev = C.aggregate_matches(rows_ev) if rows_ev else {}
    noev = C.aggregate_matches(rows_noev) if rows_noev else {}
    out = {"event_precision": ev.get("event_precision", 0.0), "event_recall": ev.get("event_recall", 0.0),
           "event_f1": ev.get("event_f1", 0.0), "onset_mae_s": ev.get("onset_mae_s"),
           "duplicate_rate": ev.get("duplicate_rate", 0.0), "fa_per_min": ev.get("fa_per_min", 0.0),
           "hits": ev.get("hits", 0), "gt_events": ev.get("gt_events", 0), "pred_events": ev.get("pred_events", 0),
           "duplicates": ev.get("duplicates", 0), "false_alarms": ev.get("false_alarms", 0),
           "noevent_fa_per_min": noev.get("fa_per_min", 0.0),
           "background_only_fa_per_min": per_suite.get("bgm_only_long", {}).get("fa_per_min", 0.0),
           "per_suite": per_suite}
    out["selection_score"] = round(float(out["event_f1"] - 0.01 * out["noevent_fa_per_min"]), 4)
    return out


# ---------------------------------------------------------------------------
# 1. Teacher superiority decision
# ---------------------------------------------------------------------------
per_model = P4["per_model_final"]
f1 = {m: float(v["test"]["event_f1"]) for m, v in per_model.items()}
teachers = [m for m in ("panns", "ast", "clap", "yamnet") if m in f1]
baselines = [m for m in ("yamnet", "student9") if m in f1]
best_teacher = max(teachers, key=lambda m: f1[m]) if teachers else None
best_reuse = max(baselines, key=lambda m: f1[m]) if baselines else None
advantage = (f1[best_teacher] - f1[best_reuse]) if (best_teacher and best_reuse) else 0.0
MARGIN = float(os.environ.get("S11_TEACHER_MARGIN", "0.02"))
force = os.environ.get("S11_FORCE_TRAIN", "0") == "1"
do_train = bool(force or (advantage >= MARGIN))
C.log(f"phase7 decision: f1={ {k: round(v,4) for k,v in f1.items()} } best_teacher={best_teacher} best_reuse={best_reuse} adv={advantage:.4f} margin={MARGIN} do_train={do_train}")

results = {
    "schema": "engawa-stage11-phase7-v1",
    "decision": {"f1_event_test": f1, "best_teacher": best_teacher, "best_existing_reuse": best_reuse,
                 "teacher_advantage": round(float(advantage), 4), "margin": MARGIN, "train_new_student": do_train,
                 "note": "KD student trained only if measured teacher event-F1 advantage >= margin."},
    "components": {
        "yamnet_tflite_bytes": int((C.MODELS / "yamnet.tflite").stat().st_size),
        "yamnet_source": "MediaPipe yamnet.tflite (Apache-2.0)",
        "java_state_machine": {"source_bytes": 0, "note": "pure Java, zero model bytes; parity tests in tests/test_state_machine_parity.py"},
        "yamnet_probe_params": None, "student9_params": 597706,
        "student9_bytes": int(Path("/content/s11_inputs/s9_audio_student_improved.pt").stat().st_size),
    },
}


def build_splits():
    esc = S.load_esc()
    fsd = S.load_fsd(load_wavs=True)
    fl = S.load_fleurs()
    return {"esc": esc, "fsd": fsd, "fleurs": fl}


if not do_train:
    results["status"] = "no_new_model_ip"
    results["recommendation"] = "Reuse YAMNet TFLite + score-space linear probe (optional) + pure-Java event state machine; no new KD model justified by measured teacher advantage."
    results["elapsed_s"] = round(time.time() - T0, 1)
    C.sj(OUT7 / "phase7_results.json", results)
    print("PHASE7_DONE=" + json.dumps({"trained": False, "advantage": round(float(advantage), 4)}))
else:

    # ---------------------------------------------------------------------------
    # 2. Train TinyTCNStudent with KD from best teacher (if teacher advantage confirmed)
    # ---------------------------------------------------------------------------
    C.log("loading data for training ...")
    splits = build_splits()
    esc, fsd = splits["esc"], splits["fsd"]
    fsd_bg_rows = [r for r in fsd["train_rows"] if r["fname"] in fsd["wavs"] and
                   any(C.FSD_TO_TAX.get(l, "other") in ("music", "nature_weather") for l in r["labels_list"])]
    fsd_bg_wavs = [fsd["wavs"][r["fname"]] for r in fsd_bg_rows]
    train_mixes = S.make_train_mixes(esc["train"], fsd_bg_wavs, 1000, seed=909, bg_p=0.30) + \
                  S.make_train_mixes(esc["train"], fsd_bg_wavs, 400, seed=910, bg_p=0.30)
    train_audio = [np.asarray(w, dtype=np.float32) for w, _, _, _ in esc["train"]] + [m["audio"] for m in train_mixes]
    train_events = [[{"cls": int(lab), "onset": 0.0, "offset": 5.0}] for _, lab, _, _ in esc["train"]] + [m["events"] for m in train_mixes]
    N_train = len(train_audio)
    C.log(f"train clips={N_train}")

    # ---- teacher soft labels on train clips ----
    soft_path = OUT7 / "train_teacher_soft.npy"
    if soft_path.exists():
        soft = np.load(soft_path, mmap_mode="r")
        C.log("loaded cached teacher soft labels")
    else:
        C.log(f"computing teacher soft labels from {best_teacher} ...")
        soft = np.zeros((N_train, 125, 50), dtype=np.float16)
        target_times = (np.arange(125, dtype=np.float64) + 0.5) * 0.04
        if best_teacher == "panns":
            pm = M.PannsCnn14()
            probe, norm = M.load_probe(OUT23 / "probes" / "panns_probe.npz")
            for i in range(0, N_train, 8):
                sub = train_audio[i:i + 8]
                outs = pm.infer_batch_fixed(sub, batch=8)
                for j, (d, w) in enumerate(zip(outs, sub)):
                    fw = d["framewise"]; T = fw.shape[0]; dur = len(w) / C.SR
                    times = np.arange(T, dtype=np.float32) * 0.01
                    m = times <= dur + 1e-4
                    pr = M.probe_predict(probe, norm, fw[m])
                    tt = times[m]
                    for c in range(50):
                        soft[i + j, :, c] = np.interp(target_times, tt, pr[:, c]).astype(np.float16)
                if (i // 8) % 50 == 0:
                    C.log(f"teacher soft {i}/{N_train}")
            del pm
        elif best_teacher == "yamnet":
            ym = M.YamNetTFLite()
            probe, norm = M.load_probe(OUT23 / "probes" / "yamnet_probe.npz")
            for i, w in enumerate(train_audio):
                times, sc, _ = ym.frame_windows(w, hop_s=0.48)
                pr = M.probe_predict(probe, norm, sc)
                for c in range(50):
                    soft[i, :, c] = np.interp(target_times, times, pr[:, c]).astype(np.float16)
                if i % 300 == 0:
                    C.log(f"teacher soft {i}/{N_train}")
        else:  # ast / clap: single 5s window probe constant in time
            emb = M.AstEmbedder() if best_teacher == "ast" else M.ClapEmbedder()
            probe, norm = M.load_probe(OUT23 / "probes" / f"{best_teacher}_probe.npz")
            for i in range(0, N_train, 16):
                e = emb.embed(train_audio[i:i + 16], batch=16)
                pr = M.probe_predict(probe, norm, e)
                soft[i:i + len(e)] = pr[:, None, :].astype(np.float16)
            del emb
        np.save(soft_path, soft)
        gc.collect(); torch.cuda.empty_cache()

    hard = np.zeros((N_train, 125, 50), dtype=np.float32)
    for i, evs in enumerate(train_events):
        hard[i] = frame_labels(evs, 125, 50)
    C.log("teacher soft & hard labels ready")

    # ---- val evaluation material (pre-materialized) ----
    C.log("pre-materializing val suites ...")
    val_suites_specs = S.build_suites(splits, "val")
    val_eval_audio = {}
    for sname, specs in val_suites_specs.items():
        if sname.startswith("clean_"):
            continue
        val_eval_audio[sname] = [np.asarray(S.spec_audio(sp), dtype=np.float32) for sp in specs]
    C.log("val suites materialized")

    mel_ext = M.LogMel5s().to(DEV)
    model = M.TinyTCNStudent(50, ch=112).to(DEV)
    C.log(f"TinyTCNStudent params={model.n_params} fp32_bytes={model.n_params*4}")
    opt = torch.optim.AdamW(model.parameters(), lr=2.5e-3, weight_decay=1e-3)
    STEPS = int(os.environ.get("S11_TRAIN_STEPS", "3200"))
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=STEPS)
    rng = np.random.RandomState(707)


    def wav_to_mel_batch(wavs):
        """wavs: list of arbitrary-length 16k arrays -> standardized log-mel 5s (B,1,64,501)."""
        arr = np.zeros((len(wavs), 5 * C.SR), dtype=np.float32)
        for j, w in enumerate(wavs):
            w = np.asarray(w, dtype=np.float32)
            n = min(len(w), 5 * C.SR)
            arr[j, :n] = w[:n]
        x = torch.from_numpy(arr).to(DEV)
        return mel_ext(x)


    @torch.no_grad()
    def student_trace_suite(model, specs, audio_list, batch=64):
        wins, owners, centers = [], [], []
        for j, (sp, wav) in enumerate(zip(specs, audio_list)):
            dur = sp["dur"]
            cs = [dur / 2.0] if dur <= 5.0 + 1e-6 else list(np.arange(2.5, dur - 2.5 + 1e-6, 1.0))
            for c in cs:
                w5 = np.zeros(5 * C.SR, dtype=np.float32)
                src_start = c - 2.5
                lo = max(0.0, src_start); hi = min(len(wav) / C.SR, src_start + 5.0)
                if hi > lo:
                    w0 = int(round((lo - src_start) * C.SR)); s0 = int(round(lo * C.SR))
                    n = min(int(round((hi - lo) * C.SR)), len(wav) - s0, len(w5) - w0)
                    if n > 0:
                        w5[w0:w0 + n] = wav[s0:s0 + n]
                wins.append(w5); owners.append(j); centers.append(c)
        probs = []
        model.eval()
        for i in range(0, len(wins), batch):
            mel = wav_to_mel_batch(wins[i:i + batch])
            pl = torch.sigmoid(model(mel)).cpu().numpy()
            probs.append(pl)
        probs = np.concatenate(probs, 0)
        by_owner = {}
        for wi, o in enumerate(owners):
            by_owner.setdefault(o, []).append(wi)
        frame_rel = (np.arange(125, dtype=np.float32) + 0.5) * 0.04
        trs = []
        for j, sp in enumerate(specs):
            dur = sp["dur"]; n = int(round(dur * C.GRID_FPS))
            sums = np.zeros((n, 50), np.float32); cnt = np.zeros(n, np.float32)
            for wi in by_owner[j]:
                t_abs = (centers[wi] - 2.5) + frame_rel
                bins = np.floor(t_abs * C.GRID_FPS).astype(int)
                valid = (t_abs >= 0.0) & (t_abs < dur) & (bins >= 0) & (bins < n)
                if valid.any():
                    np.add.at(sums, bins[valid], probs[wi][valid]); np.add.at(cnt, bins[valid], 1.0)
            tr = np.zeros((n, 50), np.float32); ok = cnt > 0
            tr[ok] = sums[ok] / cnt[ok][:, None]
            if not ok.all():
                xs = np.where(ok)[0]
                if len(xs) == 0:
                    tr[:] = probs[by_owner[j][0]].mean(0)
                else:
                    for cix in range(50):
                        tr[:, cix] = np.interp(np.arange(n), xs, tr[xs, cix])
            trs.append(tr)
        return trs


    def val_event_f1_default(model):
        td = {}
        for sname, specs in val_suites_specs.items():
            if sname.startswith("clean_"):
                continue
            trs = student_trace_suite(model, specs, val_eval_audio[sname])
            td[f"val:{sname}"] = (trs, None)
        cfg = {"high": 0.5, "low": 0.25, "min_dur": 0.2, "merge_gap": 0.3, "smooth": 1}
        ev = eval_decode(td, "val", VAL_EVENT_SUITES + NOEVENT_SUITES, cfg)
        return ev["event_f1"], ev["event_precision"], ev["event_recall"]


    best_f1, best_step, best_state = -1.0, 0, None
    train_log = []
    pos_w = torch.tensor([3.0], device=DEV)
    for step in range(1, STEPS + 1):
        model.train()
        idx = rng.randint(0, N_train, size=16)
        wavs = [train_audio[i] for i in idx]
        # augmentation: random gain + noise
        aug = []
        for w in wavs:
            g = float(rng.uniform(0.6, 1.4))
            x = w * g
            if rng.rand() < 0.3:
                x = x + rng.randn(len(x)).astype(np.float32) * (C.rms(x) + 1e-6) * float(rng.uniform(0.005, 0.03))
            aug.append(x.astype(np.float32))
        mel = wav_to_mel_batch(aug)
        logits = model(mel)
        yh = torch.from_numpy(hard[idx]).to(DEV)
        ys = torch.from_numpy(np.asarray(soft[idx], dtype=np.float32)).to(DEV)
        loss_h = F.binary_cross_entropy_with_logits(logits, yh)
        loss_s = F.binary_cross_entropy_with_logits(logits, ys)
        loss = 0.5 * loss_h + 0.5 * loss_s
        opt.zero_grad(); loss.backward(); opt.step(); sched.step()
        if step % 200 == 0:
            vf1, vp, vr = val_event_f1_default(model)
            train_log.append({"step": step, "loss": round(float(loss.item()), 4), "val_event_f1": vf1, "val_p": vp, "val_r": vr})
            C.log(f"step {step} loss={loss.item():.4f} val_event_f1={vf1:.4f} P={vp:.3f} R={vr:.3f}")
            if vf1 > best_f1:
                best_f1 = vf1; best_step = step
                best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
    model.load_state_dict(best_state)
    torch.save({"state_dict": best_state, "n_classes": 50, "ch": 112, "arch": "TinyTCNStudent",
                "dataset": "ESC-50 CC-BY-NC-4.0 derived (research/non-commercial only)", "step": best_step},
               OUT7 / "tiny_student_best.pt")
    C.log(f"training done best_step={best_step} best_val_f1={best_f1:.4f}")

    # ---- full val/test traces for distilled student ----
    C.log("building val/test traces for distilled student ...")
    test_suites_specs = S.build_suites(splits, "test")
    trace_arrays, energy_arrays = {}, {}
    for split, sd, aud_cache in (("val", val_suites_specs, val_eval_audio), ("test", test_suites_specs, None)):
        for sname, specs in sd.items():
            if sname.startswith("clean_"):
                continue
            if aud_cache is not None:
                wavs = aud_cache[sname]
            else:
                wavs = [np.asarray(S.spec_audio(sp), dtype=np.float32) for sp in specs]
            trs = student_trace_suite(model, specs, wavs)
            trace_arrays[f"{split}:{sname}"] = (trs, [energy_from_audio(w, sp["dur"]) for w, sp in zip(wavs, specs)])
            C.log(f"student traces {split}:{sname} n={len(specs)}")

    # ---- decoder tuning on val (greedy, same ablations family) ----
    def score_val(cfg, thresholds=None):
        ev = eval_decode(trace_arrays, "val", VAL_EVENT_SUITES + NOEVENT_SUITES, cfg, thresholds)
        return ev["selection_score"], ev

    best_cfg = {"high": 0.5, "low": 0.25, "min_dur": 0.2, "merge_gap": 0.3, "smooth": 1, "bg_win": 0.0, "bg_beta": 0.0, "adapt_gain": 0.0}
    best_sc, _ = score_val(best_cfg)
    grid_log = []
    for label, cands in [
        ("smooth", [1, 3, 5]),
        ("hysteresis", [(0.5, 0.25), (0.4, 0.2), (0.6, 0.3), (0.5, 0.35)]),
        ("min_dur", [0.1, 0.2, 0.3]),
        ("merge_gap", [0.0, 0.3, 0.5, 0.7]),
        ("bg", [(0.0, 0.0), (3.0, 0.25), (6.0, 0.4)]),
        ("adapt", [0.0, 0.3, 0.6]),
    ]:
        for val in cands:
            cfg = dict(best_cfg)
            if label == "smooth":
                cfg["smooth"] = val
            elif label == "hysteresis":
                cfg["high"], cfg["low"] = val
            elif label == "min_dur":
                cfg["min_dur"] = val
            elif label == "merge_gap":
                cfg["merge_gap"] = val
            elif label == "bg":
                cfg["bg_win"], cfg["bg_beta"] = val
            elif label == "adapt":
                cfg["adapt_gain"] = val
            sc, _ = score_val(cfg)
            grid_log.append({"stage": label, "value": val, "val_score": round(float(sc), 4)})
            if sc > best_sc:
                best_sc, best_cfg = sc, cfg
    C.log(f"student tuned cfg={best_cfg} val_score={best_sc:.4f}")

    val_metrics = eval_decode(trace_arrays, "val", VAL_EVENT_SUITES + NOEVENT_SUITES, best_cfg)
    test_metrics = eval_decode(trace_arrays, "test", EVENT_SUITES + NOEVENT_SUITES, best_cfg)
    C.log(f"student test: F1={test_metrics['event_f1']:.4f} P={test_metrics['event_precision']:.3f} R={test_metrics['event_recall']:.3f} "
          f"mae={test_metrics['onset_mae_s']} dup={test_metrics['duplicate_rate']:.3f} bgmFA={test_metrics['background_only_fa_per_min']:.2f}")

    # save student test/val traces for potential reuse
    def pack_save(path, trace_dict):
        arrs = {}
        for key, (trs, ens) in trace_dict.items():
            lens = np.array([len(t) for t in trs], dtype=np.int32); Tmax = int(lens.max())
            arr = np.zeros((len(trs), Tmax, 50), dtype=np.float16)
            earr = np.zeros((len(trs), Tmax), dtype=np.float16)
            for i, (t, e) in enumerate(zip(trs, ens)):
                arr[i, :len(t)] = t.astype(np.float16)
                L = min(len(e), Tmax); earr[i, :L] = e[:L]
            arrs[key + "__probs"] = arr; arrs[key + "__lens"] = lens; arrs[key + "__energy"] = earr
        np.savez_compressed(path, **arrs)


    pack_save(OUT7 / "traces_tiny_student.npz", trace_arrays)

    # ---- ONNX export + dynamic INT8 quantization ----
    export_info = {}
    try:
        model.eval()
        dummy = torch.randn(1, 1, 64, 501, device=DEV)
        fp32_path = OUT7 / "tiny_student_fp32.onnx"
        torch.onnx.export(model, dummy, str(fp32_path), input_names=["mel"], output_names=["logits"],
                          opset_version=17, dynamo=False)
        export_info["fp32_bytes"] = int(fp32_path.stat().st_size)
        from onnxruntime.quantization import quantize_dynamic, QuantType
        int8_path = OUT7 / "tiny_student_int8.onnx"
        quantize_dynamic(str(fp32_path), str(int8_path), weight_type=QuantType.QUInt8)
        export_info["int8_bytes"] = int(int8_path.stat().st_size)
        import onnxruntime as ort
        so = ort.SessionOptions(); so.intra_op_num_threads = 2
        sess = ort.InferenceSession(str(int8_path), so, providers=["CPUExecutionProvider"])
        # parity on 64 clips from test clean wavs? use random mel + actual mel from val_mix audio
        mel_test = wav_to_mel_batch(val_eval_audio["val_mix"][:64]).cpu().numpy()
        with torch.no_grad():
            p_t = torch.sigmoid(model(torch.from_numpy(mel_test).to(DEV))).cpu().numpy()
        p_o = 1.0 / (1.0 + np.exp(-sess.run(None, {"mel": mel_test.astype(np.float32)})[0]))
        export_info["quant_parity_max_abs_diff"] = round(float(np.max(np.abs(p_t - p_o))), 5)
        export_info["quant_parity_mean_abs_diff"] = round(float(np.mean(np.abs(p_t - p_o))), 5)
        # CPU latency (batch 1) & torch GPU latency
        x1 = mel_test[:1].astype(np.float32)
        t0 = time.time()
        for _ in range(20):
            sess.run(None, {"mel": x1})
        export_info["onnx_int8_cpu_ms_per_clip"] = round(1000 * (time.time() - t0) / 20, 2)
        xb = torch.from_numpy(mel_test[:16]).to(DEV)
        with torch.no_grad():
            for _ in range(3):
                model(xb)
            if DEV == "cuda":
                torch.cuda.synchronize()
            t0 = time.time()
            for _ in range(5):
                model(xb)
            if DEV == "cuda":
                torch.cuda.synchronize()
        export_info["torch_gpu_ms_per_clip_batch16"] = round(1000 * (time.time() - t0) / (5 * 16), 2)
        import shutil
        shutil.copyfile(int8_path, OUT7 / "tiny_student_int8.onnx")
    except Exception as e:
        import traceback
        export_info["error"] = repr(e)[:300] + traceback.format_exc()[-400:]

    results.update({
        "status": "trained_and_evaluated",
        "student": {
            "arch": "TinyTCNStudent", "params": int(model.n_params), "fp32_bytes_est": int(model.n_params * 4),
            "train_clips": N_train, "steps": STEPS, "best_step": best_step, "best_val_event_f1_default": best_f1,
            "teacher_used": best_teacher, "train_log": train_log, "decode_cfg": best_cfg,
            "val": val_metrics, "test": test_metrics, "export": export_info,
            "license_note": "Trained on ESC-50 (CC-BY-NC-4.0) derived mixtures -> research/non-commercial only.",
        },
        "comparison_final": {m: per_model[m]["test"] for m in per_model},
    })
    results["elapsed_s"] = round(time.time() - T0, 1)
    C.sj(OUT7 / "phase7_results.json", results)
    print("PHASE7_DONE=" + json.dumps({"trained": True, "teacher": best_teacher, "params": int(model.n_params),
                                      "test_f1": test_metrics["event_f1"], "test_p": test_metrics["event_precision"],
                                      "test_r": test_metrics["event_recall"], "export": export_info}))

"""Stage-11 Phase 8: 30/60/120-minute continuous mixed-audio tests with controlled event timelines.

Test-split sources only (ESC-50 test folds, FSD50K eval CC0/CC-BY, FLEURS test, Taiwan TTS not needed here).
Metrics: important-event P/R/F1, onset MAE, duplicate rate, FA/min, long-term BGM/background FA/min,
false alarms during speech, unknown-OOD abstention, ASR session check, target pass/fail table.
"""
from __future__ import annotations

import csv
import json
import math
import os
import random
import re
import sys
import time
import unicodedata
from pathlib import Path

import numpy as np
import soundfile as sf
import torch

sys.path.insert(0, "/content/s11_code")
import s11_common as C
import s11_models as M
import s11_suites as S

OUT8 = C.OUT / "phase8"
(OUT8 / "traces").mkdir(parents=True, exist_ok=True)
SESS = C.WORK / "sessions"
SESS.mkdir(parents=True, exist_ok=True)
T0 = time.time()
LOG = OUT8 / "log.txt"


def rlog(msg):
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


P4 = json.loads((C.OUT / "phase4" / "phase4_results.json").read_text(encoding="utf-8"))
P7_PATH = C.OUT / "phase7" / "phase7_results.json"
P7 = json.loads(P7_PATH.read_text(encoding="utf-8")) if P7_PATH.exists() else {}
RES23 = json.loads((C.OUT / "phase23" / "results_models.json").read_text(encoding="utf-8"))
IMPORTANT_SET = set(C.IMPORTANT_IDX)
IMP_COLS = [c for c in range(50) if C.ESC_TO_TAX_IDX[c] in IMPORTANT_SET]
WARN_CLASS_NAMES = ["siren", "car_horn", "clock_alarm", "glass_breaking", "fireworks", "crying_baby", "laughing", "clapping"]
WARN_CLASS_IDS = [C.ESC2I[x] for x in WARN_CLASS_NAMES]
BLOCK_TYPES = [("event", 0.45), ("speech", 0.22), ("bgm_only", 0.13), ("noise_silence", 0.08), ("unknown", 0.12)]


def pick_weighted(rng, pairs):
    r = rng.random(); acc = 0.0
    for k, w in pairs:
        acc += w
        if r <= acc:
            return k
    return pairs[-1][0]


# ---------------------------------------------------------------------------
# Pools (test only)
# ---------------------------------------------------------------------------
rlog("loading pools ...")
esc = S.load_esc()
fleurs = S.load_fleurs()
fl_test = [r for loc in ("ja_jp", "en_us", "cmn_hans_cn") for r in fleurs.get(loc, []) if r["split"] == "test"]
man = list(csv.DictReader((C.INPUTS / "fsd50k_selected_manifest.csv").open(encoding="utf-8")))
fsd_wav_dir = C.AUDIO / "fsd50k"


def read_fsd(r):
    try:
        w, sr = sf.read(str(fsd_wav_dir / r["split"] / f"{r['fname']}.wav"), dtype="float32")
        if w.ndim > 1:
            w = w.mean(1)
        if sr != C.SR:
            from scipy.signal import resample_poly
            g = math.gcd(C.SR, int(sr)); w = resample_poly(w, C.SR // g, int(sr) // g).astype(np.float32)
        return S._fit5(w)
    except Exception:
        return None


eval_rows = [r for r in man if r["split"] == "eval"]
bg_rows = [r for r in eval_rows if any(C.FSD_TO_TAX.get(x.strip(), "other") in ("music", "nature_weather") for x in r["labels"].split(","))]
rngp = random.Random(801)
bg_pool = []
for r in rngp.sample(bg_rows, min(80, len(bg_rows))):
    w = read_fsd(r)
    if w is not None:
        bg_pool.append(w)
unk_rows = [r for r in eval_rows if all(C.FSD_TO_TAX.get(x.strip(), "other") in ("other", "music", "speech") for x in r["labels"].split(","))]
unk_pool = []
for r in rngp.sample(unk_rows, min(120, len(unk_rows))):
    w = read_fsd(r)
    if w is not None:
        unk_pool.append((w, r["labels"]))
esc_test_by_cls = {}
for w, lab, fn, cat in esc["test"]:
    esc_test_by_cls.setdefault(lab, []).append(w)
rlog(f"pools: bg={len(bg_pool)} unk={len(unk_pool)} fleurs_test={len(fl_test)}")


def trim_event(w, dur_s, rng):
    ev = S._trim_onset(np.asarray(w, dtype=np.float32))
    n = int(dur_s * C.SR)
    if len(ev) < n:
        ev = np.pad(ev, (0, n - len(ev)))
    ev = ev[:n].copy()
    return ev


def synth_session(dur_min: int, seed: int):
    path = SESS / f"sess_{dur_min}min.wav"
    manifest_p = OUT8 / f"manifest_{dur_min}min.json"
    if manifest_p.exists() and path.exists():
        return json.loads(manifest_p.read_text(encoding="utf-8"))
    rng = random.Random(seed)
    n_blocks = dur_min
    n_samples_block = 60 * C.SR
    events, speech_turns, unknown_events, block_types = [], [], [], []
    t_blocks = []
    with sf.SoundFile(str(path), "w", samplerate=C.SR, channels=1, subtype="PCM_16") as fout:
        for b in range(n_blocks):
            t0 = b * 60.0
            btype = pick_weighted(rng, BLOCK_TYPES)
            block_types.append({"start_s": t0, "type": btype})
            block = np.zeros(n_samples_block, dtype=np.float32)
            bg = S._loop_to(bg_pool[rng.randrange(len(bg_pool))], n_samples_block)
            bg_rng = np.random.RandomState(rng.randint(0, 10**9))
            bg = np.roll(bg, rng.randint(0, len(bg) - 1))
            bg_rms = float(rng.uniform(0.035, 0.065))
            bg = bg / (C.rms(bg) + 1e-9) * bg_rms
            if btype != "noise_silence":
                block += bg
            if btype == "event":
                variant = pick_weighted(rng, [("standard", 0.55), ("low_volume", 0.12), ("compressed", 0.12), ("volume_ramp", 0.10), ("repeated", 0.11)])
                n_ev = rng.randint(2, 4) if variant != "repeated" else rng.randint(1, 2)
                for k in range(n_ev):
                    cls = WARN_CLASS_IDS[rng.randrange(len(WARN_CLASS_IDS))]
                    w_src = esc_test_by_cls[cls][rng.randrange(len(esc_test_by_cls[cls]))]
                    ev_dur = float(rng.uniform(2.5, 4.5))
                    onset = float(rng.uniform(3.0, 50.0))
                    if variant == "repeated" and n_ev == 1 and onset > 38:
                        onset = 20.0
                    ev = trim_event(w_src, ev_dur, rng)
                    snr = float(rng.choice([-5, 0, 3, 6, 10])) if variant != "low_volume" else float(rng.uniform(-5, 0))
                    if variant == "low_volume":
                        C.mix_at(block, ev, onset, peak=10 ** (-25.0 / 20.0))
                        events.append({"cls": cls, "onset": t0 + onset, "offset": t0 + onset + ev_dur, "variant": variant})
                        continue
                    C.mix_at(block, ev, onset, snr_db=snr)
                    events.append({"cls": cls, "onset": t0 + onset, "offset": t0 + onset + ev_dur, "variant": variant})
                    if variant == "repeated":
                        t_rep = onset + ev_dur + float(rng.uniform(0.4, 0.8))
                        for _ in range(2):
                            if t_rep + ev_dur > 58.5:
                                break
                            C.mix_at(block, ev, t_rep, snr_db=snr)
                            events.append({"cls": cls, "onset": t0 + t_rep, "offset": t0 + t_rep + ev_dur, "variant": "repeated"})
                            t_rep += ev_dur + float(rng.uniform(0.4, 0.8))
                if variant == "compressed":
                    # compress only non-silent whole block (simulates telephony/codec degradation)
                    block = C.mu_law(np.clip(C.downsample_roundtrip(block, 2), -1, 1), 255.0, 8)
                    # recompute line: keep block
                if variant == "volume_ramp":
                    ramp = np.linspace(10 ** (-12.0 / 20.0), 10 ** (6.0 / 20.0), len(block)).astype(np.float32)
                    block = block * ramp
            elif btype == "speech":
                # BGM relative to speech: 0 or +3 dB above speech RMS
                bg_gain = float(rng.choice([0.0, 0.0, 3.0]))
                sp_rms = 0.07
                block[:] = block / (C.rms(block) + 1e-9) * (sp_rms * 10 ** (bg_gain / 20.0))
                t_cur = float(rng.uniform(1.5, 4.0))
                n_turns = rng.randint(3, 5)
                for k in range(n_turns):
                    rec = fl_test[rng.randrange(len(fl_test))]
                    w = np.asarray(rec["wav"], dtype=np.float32)
                    dur = float(min(max(1.5, len(w) / C.SR), 4.0))
                    seg = w[: int(dur * C.SR)].copy()
                    seg = seg / (C.rms(seg) + 1e-9) * sp_rms
                    radio = rng.random() < 0.25
                    if radio:
                        seg = S._bandpass(seg, 300.0, 3400.0)
                        seg = seg / (C.rms(seg) + 1e-9) * sp_rms
                    ch = "user" if k % 2 == 0 else "playback"
                    if t_cur + dur > 58.5:
                        break
                    st = int(t_cur * C.SR); en = min(len(block), st + len(seg))
                    block[st:en] += seg[: en - st]
                    speech_turns.append({"onset": t0 + t_cur, "offset": t0 + t_cur + dur, "lang": rec["lang"], "text": rec["raw"],
                                         "channel": ch, "radio_proxy": bool(radio), "utterance_id": rec["id"]})
                    t_cur += dur + float(rng.choice([0.25, 0.35, 0.5, 0.8, 1.2, 2.0]))
            elif btype == "bgm_only":
                pass  # bg already added
            elif btype == "noise_silence":
                noise_rng = np.random.RandomState(rng.randint(0, 10**9))
                t_cur = 0.0
                while t_cur < 58.0:
                    seg_len = float(rng.uniform(4.0, 9.0))
                    kind = ["white", "pink", "hum", "silence"][rng.randrange(4)]
                    if kind != "silence":
                        nz = S._make_noise(kind, seg_len, noise_rng)
                        nz = nz / (C.rms(nz) + 1e-9) * float(rng.uniform(0.02, 0.05))
                    else:
                        nz = np.zeros(int(seg_len * C.SR), dtype=np.float32)
                    st = int(t_cur * C.SR); en = min(len(block), st + len(nz))
                    block[st:en] += nz[: en - st]
                    t_cur += seg_len + float(rng.uniform(1.0, 3.0))
                # low-level bgm in gaps
                block += bg * 0.5
            elif btype == "unknown":
                n_ev = rng.randint(2, 3)
                for k in range(n_ev):
                    w, labels = unk_pool[rng.randrange(len(unk_pool))]
                    dur = float(rng.uniform(2.0, 4.0))
                    ev = trim_event(w, dur, rng)
                    onset = float(rng.uniform(3.0, 50.0))
                    C.mix_at(block, ev, onset, snr_db=float(rng.uniform(2.0, 8.0)))
                    unknown_events.append({"onset": t0 + onset, "offset": t0 + onset + dur, "fsd_labels": labels})
            # 0.25 s fade in/out to avoid block-boundary click
            nf = int(0.25 * C.SR)
            fade = np.linspace(0.0, 1.0, nf, dtype=np.float32)
            block[:nf] *= fade
            block[-nf:] *= fade[::-1]
            block = C.safe_clip(block)
            if len(block) < n_samples_block:
                block = np.pad(block, (0, n_samples_block - len(block)))
            fout.write(np.clip(block * 32767.0, -32768, 32767).astype(np.int16))
    manifest = {"schema": "engawa-stage11-session-v1", "dur_min": dur_min, "seed": seed, "path": str(path),
                "duration_s": float(dur_min * 60), "events": events, "speech_turns": speech_turns,
                "unknown_events": unknown_events, "blocks": block_types,
                "note": "Synthetic controlled timeline from test-split real recordings; not real gameplay footage."}
    C.sj(manifest_p, manifest)
    return manifest


# ---------------------------------------------------------------------------
# Model trace extraction (streaming where needed)
# ---------------------------------------------------------------------------
RUNTIME = {}


def get_runtime(model_name):
    if model_name in RUNTIME:
        return RUNTIME[model_name]
    rt = {}
    if model_name == "yamnet":
        rt["model"] = M.YamNetTFLite()
        rt["probe"], rt["norm"] = M.load_probe(C.OUT / "phase23" / "probes" / "yamnet_probe.npz")
    elif model_name == "panns":
        rt["model"] = M.PannsCnn14()
        rt["probe"], rt["norm"] = M.load_probe(C.OUT / "phase23" / "probes" / "panns_probe.npz")
    elif model_name in ("ast", "clap"):
        rt["model"] = M.AstEmbedder() if model_name == "ast" else M.ClapEmbedder()
        rt["probe"], rt["norm"] = M.load_probe(C.OUT / "phase23" / "probes" / f"{model_name}_probe.npz")
    elif model_name == "student9":
        rt["model"] = M.StudentS9()
    elif model_name == "tiny_student":
        ck = torch.load(str(C.OUT / "phase7" / "tiny_student_best.pt"), map_location="cpu", weights_only=False)
        m = M.TinyTCNStudent(int(ck.get("n_classes", 50)), ch=int(ck.get("ch", 112)))
        m.load_state_dict(ck["state_dict"]); m.eval()
        rt["model"] = m.to("cuda" if torch.cuda.is_available() else "cpu")
        rt["mel"] = M.LogMel5s().to("cuda" if torch.cuda.is_available() else "cpu")
    RUNTIME[model_name] = rt
    return rt


def resample_probs_to_grid(times, probs, dur):
    n = int(round(dur * C.GRID_FPS))
    tg = (np.arange(n, dtype=np.float64) + 0.5) / C.GRID_FPS
    out = np.zeros((n, 50), dtype=np.float32)
    for c in range(50):
        out[:, c] = np.interp(tg, times, probs[:, c]).astype(np.float32)
    return out


def compute_trace_session(model_name, wav_path, dur):
    tp = OUT8 / "traces" / f"{model_name}_{int(dur // 60)}min.npy"
    if tp.exists():
        return np.load(tp).astype(np.float32)
    t0 = time.time()
    rt = get_runtime(model_name)
    n_grid = int(round(dur * C.GRID_FPS))
    if model_name == "yamnet":
        wav, sr = sf.read(wav_path, dtype="float32")
        if wav.ndim > 1:
            wav = wav.mean(1)
        ym = rt["model"]
        chunks = []
        for st in range(0, len(wav), 16000 * 600):  # 10 min chunks to bound peak memory
            sub = wav[st: st + 16000 * 600]
            times, sc, _ = ym.frame_windows(sub, hop_s=0.48)
            pr = M.probe_predict(rt["probe"], rt["norm"], sc)
            chunks.append((st / 16000.0 + times, pr))
        times = np.concatenate([c[0] for c in chunks]); probs = np.concatenate([c[1] for c in chunks], 0)
        trace = resample_probs_to_grid(times, probs, dur)
    elif model_name == "panns":
        pm = rt["model"]; probe, norm = rt["probe"], rt["norm"]
        trace = np.zeros((n_grid, 50), dtype=np.float32)
        step_core = 20.0; ctx = 5.0; chunk_s = 30.0
        core_steps = int(math.ceil(dur / step_core))
        with sf.SoundFile(wav_path) as f:
            for k in range(core_steps):
                core_start = k * step_core
                core_end = min(dur, core_start + step_core)
                read_start = max(0, int((core_start - ctx) * C.SR))
                read_end = min(int(dur * C.SR), int((core_end + ctx) * C.SR))
                f.seek(read_start)
                seg = f.read(read_end - read_start, dtype="float32")
                if seg.ndim > 1:
                    seg = seg.mean(1)
                lead = int((core_start - ctx) * C.SR) - read_start  # negative when clipped at 0
                # build 30s chunk aligned so core starts at 5s
                chunk = np.zeros(int(30.0 * C.SR), dtype=np.float32)
                core_off_in_chunk = int(5.0 * C.SR)
                src_core_start = int(round(core_start * C.SR))
                # place read seg at its position relative to (core_start - 5s)
                place = (read_start - (src_core_start - core_off_in_chunk))
                if place >= 0:
                    n = min(len(seg), len(chunk) - place)
                    chunk[place:place + n] = seg[:n]
                else:
                    n = min(len(seg) + place, len(chunk))
                    chunk[:n] = seg[-place:-place + n]
                d = pm.infer_batch_fixed([chunk], batch=1)[0]
                fw = d["framewise"]; T = fw.shape[0]
                times = np.arange(T, dtype=np.float32) * 0.01
                core_mask = (times >= 5.0 - 1e-4) & (times < 5.0 + (core_end - core_start))
                pr = M.probe_predict(probe, norm, fw[core_mask])
                # 10 Hz bins for core
                ct = times[core_mask] - 5.0
                for bi in range(int(round((core_end - core_start) * C.GRID_FPS))):
                    m = (ct >= bi / C.GRID_FPS) & (ct < (bi + 1) / C.GRID_FPS)
                    gidx = int(round(core_start * C.GRID_FPS)) + bi
                    if gidx >= n_grid:
                        break
                    if m.any():
                        trace[gidx] = pr[m].mean(0)
                    else:
                        trace[gidx] = pr[min(len(pr) - 1, int(bi / (core_end - core_start) * len(pr)))]
    elif model_name in ("ast", "clap"):
        wav, sr = sf.read(wav_path, dtype="float32")
        if wav.ndim > 1:
            wav = wav.mean(1)
        emb_m = rt["model"]; probe, norm = rt["probe"], rt["norm"]
        centers = np.arange(2.5, dur - 2.5 + 1e-6, 1.0)
        probs_all = []
        for i in range(0, len(centers), 16):
            sub_c = centers[i:i + 16]
            wins = []
            for c in sub_c:
                st = max(0, int((c - 2.5) * C.SR)); en = min(len(wav), st + 5 * C.SR)
                w5 = np.zeros(5 * C.SR, dtype=np.float32)
                if en > st:
                    w5[: en - st] = wav[st:en]
                wins.append(w5)
            e = emb_m.embed(wins, batch=16)
            pr = M.probe_predict(probe, norm, e)
            probs_all.append(pr)
        probs = np.concatenate(probs_all, 0)
        trace = resample_probs_to_grid(centers, probs, dur)
    elif model_name in ("student9", "tiny_student"):
        wav, sr = sf.read(wav_path, dtype="float32")
        if wav.ndim > 1:
            wav = wav.mean(1)
        centers = np.arange(2.5, dur - 2.5 + 1e-6, 1.0)
        sums = np.zeros((n_grid, 50), dtype=np.float32); cnt = np.zeros(n_grid, dtype=np.float32)
        frame_rel = (np.arange(125, dtype=np.float32) + 0.5) * 0.04
        device = "cuda" if torch.cuda.is_available() else "cpu"
        for i in range(0, len(centers), 64):
            sub_c = centers[i:i + 64]
            arr = np.zeros((len(sub_c), 5 * C.SR), dtype=np.float32)
            for j, c in enumerate(sub_c):
                st = max(0, int((c - 2.5) * C.SR)); en = min(len(wav), st + 5 * C.SR)
                if en > st:
                    arr[j, : en - st] = wav[st:en]
            if model_name == "student9":
                pr = rt["model"].logits_windows(list(arr), batch=64)[:, :, :50]
            else:
                with torch.no_grad():
                    mel = rt["mel"](torch.from_numpy(arr).to(device))
                    pr = torch.sigmoid(rt["model"](mel)).cpu().numpy()
            for j, c in enumerate(sub_c):
                t_abs = (c - 2.5) + frame_rel
                bins = np.floor(t_abs * C.GRID_FPS).astype(int)
                valid = (t_abs >= 0.0) & (t_abs < dur) & (bins >= 0) & (bins < n_grid)
                if valid.any():
                    np.add.at(sums, bins[valid], pr[j][valid]); np.add.at(cnt, bins[valid], 1.0)
        trace = np.zeros((n_grid, 50), dtype=np.float32); ok = cnt > 0
        trace[ok] = sums[ok] / cnt[ok][:, None]
        if not ok.all():
            xs = np.where(ok)[0]
            for cix in range(50):
                trace[:, cix] = np.interp(np.arange(n_grid), xs, trace[xs, cix])
    else:
        raise ValueError(model_name)
    np.save(tp, trace.astype(np.float16))
    rlog(f"trace {model_name} {int(dur//60)}min done in {time.time()-t0:.0f}s shape={trace.shape}")
    return trace


def decode_config_for(model_name):
    if model_name == "tiny_student" and P7.get("student"):
        st = P7["student"]
        return st["decode_cfg"], None
    info = P4["per_model_final"].get(model_name)
    if info:
        return info["config"], info.get("thresholds")
    return {"high": 0.5, "low": 0.25, "min_dur": 0.2, "merge_gap": 0.3, "smooth": 1}, None


def session_energy(wav_path, dur):
    n = int(round(dur * C.GRID_FPS)); hop = int(C.SR // int(C.GRID_FPS))
    out = np.zeros(n, dtype=np.float32)
    with sf.SoundFile(wav_path) as f:
        for k in range(n):
            seg = f.read(hop, dtype="float32")
            if len(seg) == 0:
                out[k] = 0.0
                continue
            if seg.ndim > 1:
                seg = seg.mean(1)
            db = 20.0 * np.log10(C.rms(seg) + 1e-9)
            out[k] = float(min(1.0, max(0.0, (db + 60.0) / 40.0)))
    return out


def evaluate_session(model_name, dur_min, manifest, trace):
    cfg, thr = decode_config_for(model_name)
    dur = float(dur_min * 60)
    cfg_j = dict(cfg); cfg_j.pop("energy", None)
    if cfg_j.get("adapt_gain", 0.0) > 0:
        cfg_j["energy"] = session_energy(manifest["path"], dur)
    preds = C.decode_trace(trace, cfg_j, fps=C.GRID_FPS, thresholds=thr)
    p_imp = {c: evs for c, evs in preds.items() if c in IMP_COLS}
    gt_imp = [{"cls": e["cls"], "onset": e["onset"], "offset": e["offset"]} for e in manifest["events"]]
    m = C.match_events(p_imp, gt_imp, dur, iou_min=0.1)
    # long-term false alarm rate on blocks without important GT events & within-event-window free regions
    noevent_blocks = [b for b in manifest["blocks"] if b["type"] != "event"]
    # for simplicity, count unmatched predictions whose onset lies in non-event blocks
    noev_spans = []
    for b in manifest["blocks"]:
        if b["type"] != "event":
            noev_spans.append((b["start_s"], b["start_s"] + 60.0))
    bgm_spans = [(b["start_s"], b["start_s"] + 60.0) for b in manifest["blocks"] if b["type"] == "bgm_only"]
    speech_spans = [(t["onset"], t["offset"]) for t in manifest["speech_turns"]]

    def count_preds_in(spans):
        c = 0
        for cls, evs in p_imp.items():
            for a, b, sc_ in evs:
                if any(a < e and b > st for st, e in spans):
                    c += 1
        return c

    def span_min(spans):
        return sum(e - st for st, e in spans) / 60.0

    noev_fa = count_preds_in(noev_spans) / max(1e-9, span_min(noev_spans))
    bgm_fa = count_preds_in(bgm_spans) / max(1e-9, span_min(bgm_spans))
    speech_fa_count = 0
    for cls, evs in p_imp.items():
        for a, b, sc_ in evs:
            if any(a < e and b > st for st, e in speech_spans):
                speech_fa_count += 1
    speech_fa_per_min = speech_fa_count / max(1e-9, span_min(speech_spans))
    # unknown events: abstention = no predicted ESC class (any class) overlapping +-1.0s
    unk = manifest["unknown_events"]
    unk_any_pred = 0; unk_imp_pred = 0
    for u in unk:
        a0, b0 = u["onset"] - 1.0, u["offset"] + 1.0
        hit_any = any(py_a < b0 and py_b > a0 for cls, evs in preds.items() for py_a, py_b, _ in evs)
        hit_imp = any(py_a < b0 and py_b > a0 for cls, evs in p_imp.items() for py_a, py_b, _ in evs)
        unk_any_pred += int(hit_any); unk_imp_pred += int(hit_imp)
    abst = 1.0 - unk_any_pred / max(1, len(unk))
    out = {
        "model": model_name, "dur_min": dur_min,
        "event_precision": m["event_precision"], "event_recall": m["event_recall"], "event_f1": m["event_f1"],
        "onset_mae_s": m["onset_mae_s"], "duplicate_rate": m["duplicate_rate"],
        "fa_per_min": m["fa_per_min"], "gt_events": m["gt_events"], "pred_events": m["pred_events"],
        "hits": m["hits"], "misses": m["misses"], "duplicates": m["duplicates"], "false_alarms": m["false_alarms"],
        "long_term_noevent_fa_per_min": round(float(noev_fa), 3),
        "bgm_only_fa_per_min": round(float(bgm_fa), 3),
        "speech_false_trigger_per_min": round(float(speech_fa_per_min), 3),
        "unknown_events": len(unk), "unknown_abstain_rate": round(float(abst), 4),
        "unknown_false_important_rate": round(float(1.0 - unk_imp_pred / max(1, len(unk))), 4),
    }
    targets = {
        "recall_ge_0.80": out["event_recall"] >= 0.80,
        "precision_ge_0.80": out["event_precision"] >= 0.80,
        "fa_le_2_per_min": out["fa_per_min"] <= 2.0,
        "long_term_fa_le_0.5_per_min": out["long_term_noevent_fa_per_min"] <= 0.5,
        "onset_mae_le_0.40s": (out["onset_mae_s"] is not None and out["onset_mae_s"] <= 0.40),
        "duplicate_le_5pct": out["duplicate_rate"] <= 0.05,
    }
    out["targets"] = targets
    out["targets_all_passed"] = bool(all(targets.values()))
    return out


# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------
results = {"schema": "engawa-stage11-phase8-v1", "sessions": {}, "runs": {}, "targets_summary": {},
           "note": "Synthetic continuous timelines built from test-split real recordings; not real gameplay footage. Window models (AST/CLAP) are evaluated on 30 min only due to compute budget."}

fast_models = [m for m in ["yamnet", "panns", "student9", "tiny_student"] if (m in P4["per_model_final"] or (m == "tiny_student" and P7.get("student")))]
window_models = [m for m in ["ast", "clap"] if m in P4["per_model_final"]]
# primary first if available
rlog(f"phase8 models fast={fast_models} window={window_models}")

manifests = {}
for d in (30, 60, 120):
    t0 = time.time()
    man = synth_session(d, 1111 + d)
    manifests[d] = man
    results["sessions"][str(d)] = {"duration_s": man["duration_s"], "events": len(man["events"]), "speech_turns": len(man["speech_turns"]),
                                   "unknown_events": len(man["unknown_events"]),
                                   "blocks": {t: sum(1 for b in man["blocks"] if b["type"] == t) for t in set(b["type"] for b in man["blocks"])}}
    rlog(f"session {d}min built in {time.time()-t0:.0f}s events={len(man['events'])} speech={len(man['speech_turns'])} unknown={len(man['unknown_events'])}")

for m in fast_models:
    for d in (30, 60, 120):
        try:
            t0 = time.time()
            tr = compute_trace_session(m, manifests[d]["path"], manifests[d]["duration_s"])
            ev = evaluate_session(m, d, manifests[d], tr)
            results["runs"][f"{m}__{d}min"] = ev
            rlog(f"EVAL {m} {d}min: F1={ev['event_f1']:.3f} P={ev['event_precision']:.3f} R={ev['event_recall']:.3f} "
                 f"mae={ev['onset_mae_s']} dup={ev['duplicate_rate']:.3f} FA/min={ev['fa_per_min']:.2f} longFA={ev['long_term_noevent_fa_per_min']:.2f} "
                 f"speechFA={ev['speech_false_trigger_per_min']:.2f} unkAbst={ev['unknown_abstain_rate']:.2f} ({time.time()-t0:.0f}s)")
            del tr
        except Exception as e:
            import traceback
            rlog(f"ERR {m} {d}min: {repr(e)} {traceback.format_exc()[-500:]}")
            results["runs"][f"{m}__{d}min"] = {"error": repr(e)[:300]}

for m in window_models:
    try:
        t0 = time.time()
        tr = compute_trace_session(m, manifests[30]["path"], manifests[30]["duration_s"])
        ev = evaluate_session(m, 30, manifests[30], tr)
        results["runs"][f"{m}__30min"] = ev
        rlog(f"EVAL {m} 30min: F1={ev['event_f1']:.3f} P={ev['event_precision']:.3f} R={ev['event_recall']:.3f} "
             f"mae={ev['onset_mae_s']} FA/min={ev['fa_per_min']:.2f} ({time.time()-t0:.0f}s)")
        del tr
    except Exception as e:
        import traceback
        rlog(f"ERR {m} 30min: {repr(e)} {traceback.format_exc()[-400:]}")
        results["runs"][f"{m}__30min"] = {"error": repr(e)[:300]}

# targets summary
for key, ev in results["runs"].items():
    if "targets" in ev:
        results["targets_summary"][key] = {"all_passed": ev["targets_all_passed"], **ev["targets"]}

# ---- ASR session check on 30 min session (sample speech turns) ----
try:
    rlog("ASR session check ...")
    vad = M.SileroVAD(use_onnx=True)
    asr = M.SenseVoiceASR(language="auto")
    man30 = manifests[30]


    def norm_text(t, cjk):
        t = unicodedata.normalize("NFKC", t or "").lower()
        t = re.sub(r"[^\w\s]", "", t, flags=re.UNICODE)
        return re.sub(r"\s+", "", t) if cjk else re.sub(r"\s+", " ", t).strip()

    def ed(a, b):
        prev = list(range(len(b) + 1))
        for i, ca in enumerate(a, 1):
            cur = [i] + [0] * len(b)
            for j, cb in enumerate(b, 1):
                cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (0 if ca == cb else 1))
            prev = cur
        return prev[-1]

    with sf.SoundFile(man30["path"]) as f:
        turns = [t for t in man30["speech_turns"] if not t["radio_proxy"]][:12]
        rows_asr = []
        for t in turns:
            a = max(0, int((t["onset"] - 0.1) * C.SR)); b = min(int(man30["duration_s"] * C.SR), int((t["offset"] + 0.1) * C.SR))
            f.seek(a); w = f.read(b - a, dtype="float32")
            if w.ndim > 1:
                w = w.mean(1)
            segs = vad.segments(w, threshold=0.5, min_speech_duration_ms=200, min_silence_duration_ms=250, speech_pad_ms=60)
            txts = []
            for s0, s1 in segs:
                sg = w[int(s0 * C.SR): int(s1 * C.SR)]
                if len(sg) > int(0.1 * C.SR):
                    txts.append(asr.decode(sg)["text"])
            hyp = " ".join(txts).strip()
            cjk = t["lang"] != "en_us"
            r = norm_text(t["text"], cjk); h = norm_text(hyp, cjk)
            if cjk:
                err = ed(r, h) / max(1, len(r))
            else:
                err = ed(r.split(), h.split()) / max(1, len(r.split()))
            rows_asr.append({"lang": t["lang"], "err_vad_gated": round(float(err), 4), "n_vad_segments": len(segs), "channel": t["channel"]})
    results["asr_session_check"] = {"n": len(rows_asr), "mean_cer_wer": round(float(np.mean([r["err_vad_gated"] for r in rows_asr])), 4),
                                    "by_lang": {lg: round(float(np.mean([r["err_vad_gated"] for r in rows_asr if r["lang"] == lg])), 4) for lg in set(r["lang"] for r in rows_asr)},
                                    "note": "Silero VAD gate + SenseVoice int8 on 30-min session speech turns (session contains BGM 0/+3 dB)."}
    rlog(f"ASR session check: {results['asr_session_check']}")
except Exception as e:
    import traceback
    results["asr_session_check"] = {"error": repr(e)[:300] + traceback.format_exc()[-300:]}

results["elapsed_s"] = round(time.time() - T0, 1)
C.sj(OUT8 / "phase8_results.json", results)
rlog(f"PHASE8_DONE elapsed={results['elapsed_s']}")
print("PHASE8_DONE=" + json.dumps({"elapsed": results["elapsed_s"], "runs": {k: {kk: v.get(kk) for kk in ("event_f1", "event_precision", "event_recall", "fa_per_min", "onset_mae_s", "targets_all_passed")} for k, v in results["runs"].items()}}))

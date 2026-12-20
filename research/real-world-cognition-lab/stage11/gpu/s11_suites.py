"""Stage-11 deterministic dataset loaders & evaluation suite builders.

Frozen split pools:
  ESC-50: folds 1-2 train (800), fold 3 val (400), folds 4-5 test (800)  [CC BY-NC 4.0, research only]
  FSD50K selected subset: dev 3276 -> shuffle seed 808: val=first 400, train=rest; eval 2300=test (CC0/CC-BY-3.0 only)
  FLEURS test: ja_jp/en_us/cmn_hans_cn; first 60 utts/lang = val subset, next 60 = test subset (evaluation-only, no training)
  Taiwan Mandarin TTS subset: evaluation only (synthetic TTS, CC-BY-SA-4.0)
All suites are synthetic mixtures / timelines with controlled ground truth, not natural annotations.
"""
from __future__ import annotations

import csv
import io
import json
import math
import random
from pathlib import Path

import numpy as np

import s11_common as C

SNRS = [-10, -5, 0, 5, 10, 20]
WARN_CLASSES = ["clock_alarm", "car_horn", "siren", "glass_breaking", "fireworks", "crying_baby"]


def _sf_read_16k(path: Path, max_s: float | None = None) -> np.ndarray:
    import soundfile as sf
    from scipy.signal import resample_poly
    w, sr = sf.read(str(path), dtype="float32")
    if w.ndim > 1:
        w = w.mean(1)
    if sr != C.SR:
        g = math.gcd(C.SR, int(sr))
        w = resample_poly(w, C.SR // g, int(sr) // g).astype(np.float32)
    if max_s is not None:
        w = w[: int(max_s * C.SR)]
    return w.astype(np.float32)


def _fit5(w: np.ndarray) -> np.ndarray:
    n = 5 * C.SR
    w = np.asarray(w, dtype=np.float32)
    if len(w) >= n:
        # center crop for overlong sources (deterministic)
        off = (len(w) - n) // 2
        return w[off:off + n].copy()
    return np.pad(w, (0, n - len(w))).astype(np.float32)


def _loop_to(w: np.ndarray, n: int) -> np.ndarray:
    w = np.asarray(w, dtype=np.float32)
    if len(w) == 0:
        return np.zeros(n, dtype=np.float32)
    reps = int(math.ceil(n / len(w)))
    return np.tile(w, reps)[:n].copy()


def _trim_onset(w: np.ndarray, rel_thr: float = 0.08, win_s: float = 0.02) -> np.ndarray:
    x = np.asarray(w, dtype=np.float32)
    nwin = max(1, int(win_s * C.SR))
    nf = len(x) // nwin
    if nf == 0:
        return x
    fr = np.sqrt(np.mean(x[: nf * nwin].reshape(nf, nwin) ** 2, axis=1) + 1e-12)
    peak = float(fr.max())
    idx = np.where(fr >= rel_thr * peak)[0]
    if len(idx) == 0:
        return x
    st = int(idx[0] * nwin)
    return x[st:].copy()


def _bandpass(x: np.ndarray, lo: float = 300.0, hi: float = 3400.0) -> np.ndarray:
    n = len(x)
    spec = np.fft.rfft(x)
    freqs = np.fft.rfftfreq(n, 1.0 / C.SR)
    mask = ((freqs >= lo) & (freqs <= hi)).astype(np.float32)
    return np.fft.irfft(spec * mask, n=n).astype(np.float32)


# ---------------------------------------------------------------------------
# Loaders
# ---------------------------------------------------------------------------
def load_esc():
    esc_dir = C.AUDIO / "ESC-50-master"
    rows = list(csv.DictReader((esc_dir / "meta" / "esc50.csv").open(encoding="utf-8")))
    wavs = {}
    for r in rows:
        wavs[r["filename"]] = _fit5(_sf_read_16k(esc_dir / "audio" / r["filename"]))
    train = [(wavs[r["filename"]], C.ESC2I[r["category"]], r["filename"], r["category"]) for r in rows if int(r["fold"]) in (1, 2)]
    val = [(wavs[r["filename"]], C.ESC2I[r["category"]], r["filename"], r["category"]) for r in rows if int(r["fold"]) == 3]
    test = [(wavs[r["filename"]], C.ESC2I[r["category"]], r["filename"], r["category"]) for r in rows if int(r["fold"]) >= 4]
    return {"train": train, "val": val, "test": test}


def load_fsd(load_wavs: bool = True):
    man_path = C.INPUTS / "fsd50k_selected_manifest.csv"
    rows = list(csv.DictReader(man_path.open(encoding="utf-8")))
    for r in rows:
        r["labels_list"] = [x.strip() for x in r["labels"].split(",") if x.strip()]
    dev = [r for r in rows if r["split"] == "dev"]
    ev = [r for r in rows if r["split"] == "eval"]
    rng = random.Random(808)
    rng.shuffle(dev)
    val_rows, train_rows = dev[:400], dev[400:]
    wavs = {}
    if load_wavs:
        fsd_dir = C.AUDIO / "fsd50k"
        for r in rows:
            p = fsd_dir / r["split"] / f"{r['fname']}.wav"
            try:
                wavs[r["fname"]] = _fit5(_sf_read_16k(p))
            except Exception:
                pass
    return {"train_rows": train_rows, "val_rows": val_rows, "eval_rows": ev, "wavs": wavs}


def load_fleurs():
    root = C.AUDIO / "fleurs"
    out = {}
    for loc in ("ja_jp", "en_us", "cmn_hans_cn"):
        tsv = root / f"{loc}_test.tsv"
        d = root / loc
        wav_index = {}
        if d.exists():
            for p in d.rglob("*.wav"):
                wav_index[p.name] = p
                wav_index.setdefault(p.stem + ".wav", p)
        recs = []
        if tsv.exists():
            with tsv.open(encoding="utf-8") as f:
                for line in f:
                    parts = line.rstrip("\n").split("\t")
                    if len(parts) < 4:
                        continue
                    rid, fname = parts[0], parts[1]
                    raw_txt = parts[2]
                    norm_txt = parts[3]
                    cand = wav_index.get(Path(fname).name) or wav_index.get(rid + ".wav") or wav_index.get(Path(fname).stem + ".wav")
                    if cand is None:
                        continue
                    recs.append({"id": rid, "fname": fname, "path": str(cand), "raw": raw_txt, "norm": norm_txt, "lang": loc})
        # deterministic subset: first 60 val, next 60 test (evaluation only; no speech training)
        val = recs[:60]
        test = recs[60:120]
        for r in val:
            r["split"] = "val"
        for r in test:
            r["split"] = "test"
        for r in val + test:
            r["wav"] = _sf_read_16k(Path(r["path"]), max_s=12.0)
        out[loc] = val + test
    return out


def load_twtts():
    d = C.AUDIO / "twtts"
    meta_p = d / "meta.json"
    if not meta_p.exists():
        return []
    meta = json.loads(meta_p.read_text(encoding="utf-8"))
    out = []
    for i, m in enumerate(meta):
        p = d / m["wav"]
        if not p.exists():
            continue
        w = _sf_read_16k(p, max_s=12.0)
        out.append({"id": m.get("id", f"tw_{i}"), "voice": m.get("voice"), "text": m.get("sentence", ""),
                    "wav": w, "split": "test" if i >= 20 else "val"})
    return out


# ---------------------------------------------------------------------------
# Mixture builders
# ---------------------------------------------------------------------------
def _bg_loop(bg_w: np.ndarray, dur_s: float, rng) -> np.ndarray:
    n = int(round(dur_s * C.SR))
    base = _loop_to(bg_w, n)
    # random circular offset so loops are not always identical
    off = rng.randint(0, max(1, len(base)))
    return np.roll(base, off).astype(np.float32)


def _make_noise(kind: str, dur_s: float, rng) -> np.ndarray:
    n = int(round(dur_s * C.SR))
    if kind == "silence":
        return np.zeros(n, dtype=np.float32)
    nr = rng if hasattr(rng, "randn") else np.random.RandomState(int(rng.randint(0, 10**9)))
    if kind == "white":
        x = nr.randn(n).astype(np.float32)
    elif kind == "pink":
        w = nr.randn(n).astype(np.float32)
        spec = np.fft.rfft(w)
        f = np.fft.rfftfreq(n, 1.0 / C.SR)
        spec = spec / np.sqrt(np.maximum(f, 20.0))
        x = np.fft.irfft(spec, n=n).astype(np.float32)
    else:  # hum
        t = np.arange(n, dtype=np.float32) / C.SR
        x = (np.sin(2 * np.pi * 50 * t) + 0.5 * np.sin(2 * np.pi * 100 * t) + 0.25 * np.sin(2 * np.pi * 150 * t)).astype(np.float32)
    x = x / (C.rms(x) + 1e-9) * 10 ** (-38.0 / 20.0)
    return x.astype(np.float32)


def make_train_mixes(esc_train, fsd_train_bg_wavs, n, seed=909, bg_p=0.30):
    """Same generator family as Stage 8/9 ESC train mixtures; optional FSD background at -10..-18 dB."""
    rng = random.Random(seed)
    out = []
    for _ in range(n):
        k = 1 if rng.random() < 0.25 else (2 if rng.random() < 0.7 else 3)
        chosen = rng.sample(esc_train, k)
        mix = np.zeros(5 * C.SR, dtype=np.float32)
        events = []
        for j, (w, lab, fn, cat) in enumerate(chosen):
            dur = rng.uniform(1.5, 4.0) if k > 1 else 4.8
            onset = rng.uniform(0.0, max(0.0, 4.9 - dur)) if k > 1 else rng.uniform(0.0, 0.1)
            snr = 0.0 if j == 0 else rng.choice(SNRS)
            seg = w[: int(dur * C.SR)].copy()
            if j == 0:
                # reference source: peak-normalised like Stage-8/9 (RMS-scaled to 0.1)
                seg = seg / (C.rms(seg) + 1e-6) * 0.1
                st = int(onset * C.SR)
                en = min(len(mix), st + len(seg))
                if en > st:
                    mix[st:en] += seg[: en - st]
            else:
                # Stage-8/9 convention: secondary source attenuated by snr dB relative to first (10^(-snr/20))
                C.mix_at(mix, seg, onset, snr_db=-snr)
            events.append({"cls": int(lab), "onset": float(onset), "offset": float(onset + min(dur, len(w) / C.SR))})
        if fsd_train_bg_wavs and rng.random() < bg_p:
            # add real FSD background at -10..-18 dB relative to mix RMS (background quieter than mix)
            bw = fsd_train_bg_wavs[rng.randrange(len(fsd_train_bg_wavs))]
            g = (C.rms(mix) / (C.rms(bw) + 1e-6)) * 10 ** (-rng.uniform(10, 18) / 20.0)
            off = rng.randint(0, 5 * C.SR - 1)
            mix = np.roll(mix, off) + np.pad(bw, (0, max(0, len(mix) - len(bw))))[: len(mix)] * g
            events = [{"cls": e["cls"], "onset": (e["onset"] + off / C.SR) % 5.0,
                       "offset": min(5.0, (e["onset"] + off / C.SR) % 5.0 + (e["offset"] - e["onset"]))} for e in events]
        out.append({"audio": C.safe_clip(mix), "dur": 5.0, "events": events})
    return out


def _materialize_spec(spec: dict, rng_state_seed: int = 0) -> np.ndarray:
    """Build suite audio deterministically."""
    rng = random.Random(spec["seed"])
    kind = spec["kind"]
    dur = spec["dur"]
    n = int(round(dur * C.SR))
    if kind == "clean":
        return spec["_wav"].copy()
    if kind == "bgm_only":
        mix = _bg_loop(spec["_bg"], dur, rng)
        return C.safe_clip(mix)
    if kind == "noise":
        return C.safe_clip(_make_noise(spec["noise"], dur, rng))
    if kind == "speech_bgm":
        mix = np.zeros(n, dtype=np.float32)
        if spec.get("_bg") is not None:
            bg = _bg_loop(spec["_bg"], dur, rng)
            bg = bg / (C.rms(bg) + 1e-9) * 0.06
            mix += bg
        sw = np.asarray(spec["_speech"], dtype=np.float32)
        max_d = min(len(sw) / C.SR, dur - 2.0)
        sw = sw[: int(max_d * C.SR)]
        if kind == "speech_bgm" and spec.get("radio"):
            sw = _bandpass(sw)
        C.mix_at(mix, sw, spec["speech_onset"], snr_db=spec.get("snr_db", 3.0))
        return C.safe_clip(mix)
    # event suites
    mix = np.zeros(n, dtype=np.float32)
    if kind == "low_volume":
        ev = np.asarray(spec["_ev"], dtype=np.float32)
        C.mix_at(mix, ev, 0.0, peak=10 ** (-25.0 / 20.0))
        if spec.get("_bg") is not None:
            bg = _bg_loop(spec["_bg"], dur, rng)
            # background 5 dB louder than the low-volume event
            C.mix_at(mix, bg, 0.0, snr_db=5.0)
        elif spec.get("noise_floor"):
            nz = _make_noise("white", dur, rng)
            nz = nz / (C.rms(nz) + 1e-9) * 10 ** (-55.0 / 20.0)
            mix += nz
        return C.safe_clip(mix)

    if kind == "multi_overlap":
        ev1, ev2 = spec["_evs"]
        C.mix_at(mix, ev1, spec["onsets"][0], peak=0.35)
        C.mix_at(mix, ev2, spec["onsets"][1], snr_db=spec["snr_db"])
        return C.safe_clip(mix)

    # BGM bed first for BGM conditions
    bg = None
    if spec.get("_bg") is not None:
        bg = _bg_loop(spec["_bg"], dur, rng)
        lvl = spec.get("bg_level")
        if lvl is None:
            lvl = 0.05
        if spec.get("bg_level") is not None:
            bg = bg / (C.rms(bg) + 1e-9) * lvl
        else:
            bg = bg / (C.rms(bg) + 1e-9) * lvl
        mix += bg

    ev = np.asarray(spec["_ev"], dtype=np.float32)
    if kind == "repeated":
        for on in spec["onsets"]:
            C.mix_at(mix, ev, on, snr_db=3.0 if bg is not None else None, peak=None if bg is not None else 0.4)
    elif kind in ("bgm_sfx", "bgm_warning", "sudden", "volume_ramp", "compressed"):
        if bg is not None:
            C.mix_at(mix, ev, spec["onset"], snr_db=float(spec.get("snr_db", 0.0)))
        else:
            C.mix_at(mix, ev, spec["onset"], peak=0.5)
    else:
        C.mix_at(mix, ev, spec["onset"], snr_db=float(spec.get("snr_db", 0.0)) if bg is not None else None,
                 peak=None if bg is not None else 0.5)
    if kind == "compressed":
        mix = C.downsample_roundtrip(mix, 2)
        mix = C.mu_law(np.clip(mix, -1, 1), mu=255.0, bits=8)
    if kind == "volume_ramp":
        ramp = np.linspace(10 ** (-12.0 / 20.0), 10 ** (6.0 / 20.0), len(mix)).astype(np.float32)
        mix = mix * ramp
    return C.safe_clip(mix)


def finalize(spec: dict) -> dict:
    if "_wav" in spec and "audio" not in spec:
        spec["audio"] = _materialize_spec(spec)
    return spec


def build_suites(splits: dict, split: str = "test") -> dict:
    """Return dict suite_name -> list of specs (with materialized audio when accessed via get_audio)."""
    esc = splits["esc"]
    fsd = splits["fsd"]
    fleurs = splits["fleurs"]

    test = split == "test"
    esc_pool = esc["test"] if test else esc["val"]
    # FSD pools: test uses eval only; val uses dev val rows only
    if test:
        fsd_rows_pool = fsd["eval_rows"]
        rng_f = random.Random(4711)
        unk_rows = rng_f.sample(fsd_rows_pool, 600) if len(fsd_rows_pool) >= 600 else fsd_rows_pool
    else:
        fsd_rows_pool = fsd["val_rows"]
        unk_rows = []
    bg_rows = [r for r in fsd_rows_pool if any(C.FSD_TO_TAX.get(l, "other") in ("music", "nature_weather") for l in r["labels_list"]) and r["fname"] in fsd["wavs"]]
    if len(bg_rows) < 20:
        bg_rows = [r for r in fsd_rows_pool if r["fname"] in fsd["wavs"]]
    bg_wavs = [fsd["wavs"][r["fname"]] for r in bg_rows]
    # speech pools (FLEURS val/test subsets split by utterance, no overlap)
    lang_order = ("ja_jp", "en_us", "cmn_hans_cn")
    sp_idx = 0 if test else 1
    fleurs_pool = []
    for loc in lang_order:
        recs = [r for r in fleurs.get(loc, []) if r["split"] == ("test" if test else "val")]
        fleurs_pool.extend(recs)

    rng = random.Random(1111 if test else 611)
    S = {}
    if test:
        S["clean_esc_test"] = [{"id": f"clean_{i}", "suite": "clean_esc_test", "kind": "clean", "dur": 5.0, "events": [{"cls": int(lab), "onset": 0.0, "offset": 5.0}],
                                "cls": int(lab), "category": cat, "fname": fn, "_wav": w, "seed": i} for i, (w, lab, fn, cat) in enumerate(esc["test"])]
        S["clean_fsd_unk"] = [{"id": f"fsdunk_{i}", "suite": "clean_fsd_unk", "kind": "clean", "dur": 5.0, "events": [],
                               "labels": r["labels_list"], "fname": r["fname"], "_wav": fsd["wavs"][r["fname"]], "seed": i}
                              for i, r in enumerate(unk_rows) if r["fname"] in fsd["wavs"]]

    def add_bgm_sfx(name, n, warn_only=False, seed_off=0):
        items = []
        snr_cycle = [-5, 0, 5, 10]
        pool = [x for x in esc_pool if x[3] in WARN_CLASSES] if warn_only else esc_pool
        for i in range(n):
            w, lab, fn, cat = pool[rng.randrange(len(pool))]
            dur = 10.0
            onset = rng.uniform(0.8, 4.3)
            items.append({"id": f"{name}_{i}", "suite": name, "kind": "bgm_sfx", "dur": dur,
                          "events": [{"cls": int(lab), "onset": float(onset), "offset": float(onset + 5.0)}],
                          "cls": int(lab), "category": cat, "snr_db": snr_cycle[i % 4],
                          "bg_fname": bg_rows[rng.randrange(len(bg_rows))]["fname"], "onset": onset,
                          "_ev": w, "_bg": bg_wavs[rng.randrange(len(bg_wavs))], "bg_level": None, "seed": rng.randint(0, 10**9)})
        return items

    S["stress_bgm_sfx"] = add_bgm_sfx("stress_bgm_sfx", 80 if test else 24, False)
    S["stress_bgm_warning"] = add_bgm_sfx("stress_bgm_warning", 60 if test else 24, True)

    # multi overlap
    items = []
    for i in range(80 if test else 24):
        (w1, l1, f1, c1), (w2, l2, f2, c2) = rng.sample(esc_pool, 2)
        on1 = rng.uniform(0.4, 1.5)
        on2 = rng.uniform(2.0, 4.5)
        snr = [-5, 0, 5, 10][i % 4]
        items.append({"id": f"multi_{i}", "suite": "stress_multi_overlap", "kind": "multi_overlap", "dur": 10.0,
                      "events": [{"cls": int(l1), "onset": float(on1), "offset": float(on1 + 5.0)},
                                 {"cls": int(l2), "onset": float(on2), "offset": float(on2 + 5.0)}],
                      "onsets": [on1, on2], "snr_db": snr, "_evs": [w1, w2], "_bg": None, "bg_level": None, "seed": rng.randint(0, 10**9)})
    S["stress_multi_overlap"] = items

    # low volume
    items = []
    for i in range(50 if test else 16):
        w, lab, fn, cat = esc_pool[rng.randrange(len(esc_pool))]
        use_bg = (i % 2 == 1)
        items.append({"id": f"lowvol_{i}", "suite": "stress_low_volume", "kind": "low_volume", "dur": 5.0,
                      "events": [{"cls": int(lab), "onset": 0.0, "offset": 5.0}], "cls": int(lab),
                      "_ev": w, "_bg": bg_wavs[rng.randrange(len(bg_wavs))] if use_bg else None,
                      "bg_level": None, "noise_floor": not use_bg, "seed": rng.randint(0, 10**9)})
    S["stress_low_volume"] = items

    # sudden onset
    items = []
    for i in range(50 if test else 16):
        w, lab, fn, cat = esc_pool[rng.randrange(len(esc_pool))]
        ev = _trim_onset(w)
        if len(ev) > 5 * C.SR:
            ev = ev[: 5 * C.SR]
        if len(ev) < int(1.5 * C.SR):
            ev = np.pad(ev, (0, int(1.5 * C.SR) - len(ev)))
        d = len(ev) / C.SR
        dur = 10.0
        onset = rng.uniform(1.0, max(1.1, dur - 0.5 - d))
        items.append({"id": f"sudden_{i}", "suite": "stress_sudden", "kind": "sudden", "dur": dur,
                      "events": [{"cls": int(lab), "onset": float(onset), "offset": float(onset + d)}],
                      "onset": onset, "snr_db": [0, 3, 6][i % 3], "_ev": ev,
                      "_bg": bg_wavs[rng.randrange(len(bg_wavs))], "bg_level": None, "seed": rng.randint(0, 10**9)})
    S["stress_sudden"] = items

    # repeated same sound
    items = []
    for i in range(40 if test else 12):
        w, lab, fn, cat = esc_pool[rng.randrange(len(esc_pool))]
        ev = _trim_onset(w)
        if len(ev) < 2 * C.SR:
            ev = np.pad(ev, (0, 2 * C.SR - len(ev)))
        ev = ev[: 2 * C.SR]
        start = 1.0
        gap = rng.uniform(0.4, 0.9)
        onsets = [start + j * (2.0 + gap) for j in range(3)]
        items.append({"id": f"repeat_{i}", "suite": "stress_repeated", "kind": "repeated", "dur": 12.0,
                      "events": [{"cls": int(lab), "onset": float(o), "offset": float(o + 2.0)} for o in onsets],
                      "onset": start, "onsets": onsets, "snr_db": 0.0, "_ev": ev,
                      "_bg": bg_wavs[rng.randrange(len(bg_wavs))], "bg_level": None, "seed": rng.randint(0, 10**9)})
    S["stress_repeated"] = items

    # compressed
    items = []
    for i in range(50 if test else 16):
        w, lab, fn, cat = esc_pool[rng.randrange(len(esc_pool))]
        use_bg = (i % 2 == 0)
        items.append({"id": f"comp_{i}", "suite": "stress_compressed", "kind": "compressed", "dur": 5.0,
                      "events": [{"cls": int(lab), "onset": 0.0, "offset": 5.0}], "cls": int(lab), "onset": 0.0,
                      "snr_db": 0.0, "_ev": w, "_bg": bg_wavs[rng.randrange(len(bg_wavs))] if use_bg else None,
                      "bg_level": None, "seed": rng.randint(0, 10**9)})
    S["stress_compressed"] = items

    # volume ramp
    items = []
    for i in range(40 if test else 12):
        w, lab, fn, cat = esc_pool[rng.randrange(len(esc_pool))]
        onset = 1.0
        items.append({"id": f"ramp_{i}", "suite": "stress_volume_ramp", "kind": "volume_ramp", "dur": 8.0,
                      "events": [{"cls": int(lab), "onset": onset, "offset": onset + 5.0}], "cls": int(lab), "onset": onset,
                      "snr_db": 3.0, "_ev": w, "_bg": bg_wavs[rng.randrange(len(bg_wavs))], "bg_level": None,
                      "seed": rng.randint(0, 10**9)})
    S["stress_volume_ramp"] = items

    # BGM only long
    items = []
    for i in range(16 if test else 6):
        items.append({"id": f"bgm_{i}", "suite": "bgm_only_long", "kind": "bgm_only", "dur": 30.0, "events": [],
                      "bg_fname": bg_rows[i % len(bg_rows)]["fname"], "_bg": bg_wavs[i % len(bg_wavs)], "seed": rng.randint(0, 10**9)})
    S["bgm_only_long"] = items

    # silence / noise
    items = []
    kinds = ["silence", "white", "pink", "hum"]
    for i in range(24 if test else 8):
        k = kinds[i % 4]
        items.append({"id": f"noise_{i}_{k}", "suite": "stress_silence_noise", "kind": "noise", "dur": 5.0, "events": [],
                      "noise": k, "seed": rng.randint(0, 10**9)})
    S["stress_silence_noise"] = items

    # speech + BGM / dialogue proxy (no ESC-50 event GT -> any ESC event prediction is false alarm)
    items = []
    for i in range(36 if test else 12):
        rec = fleurs_pool[i % len(fleurs_pool)]
        lang = rec["lang"]
        items.append({"id": f"speech_{i}_{lang}", "suite": "stress_speech_bgm", "kind": "speech_bgm", "dur": 10.0,
                      "events": [], "speech_onset": 1.0, "snr_db": [0, 3, 10][i % 3], "lang": lang, "speaker": None,
                      "text": rec["raw"], "utterance_id": rec["id"], "_speech": rec["wav"],
                      "_bg": bg_wavs[rng.randrange(len(bg_wavs))], "radio": False, "seed": rng.randint(0, 10**9)})
    S["stress_speech_bgm"] = items
    items = []
    for i in range(24 if test else 8):
        rec = fleurs_pool[i % len(fleurs_pool)]
        items.append({"id": f"dialogue_{i}_{rec['lang']}", "suite": "stress_dialogue_proxy", "kind": "speech_bgm", "dur": 10.0,
                      "events": [], "speech_onset": 1.0, "snr_db": 3.0, "lang": rec["lang"], "text": rec["raw"],
                      "utterance_id": rec["id"], "_speech": rec["wav"], "_bg": bg_wavs[rng.randrange(len(bg_wavs))],
                      "radio": True, "seed": rng.randint(0, 10**9)})
    S["stress_dialogue_proxy"] = items

    if not test:
        # val_mix replicating Stage 9 seed-608 protocol for continuity (300 x 5s)
        rngv = random.Random(608)
        vm = []
        for i in range(300):
            n_src = 2 if i < 240 else 3
            snr = SNRS[i % 6] if n_src == 2 else None
            chosen = rngv.sample(esc["val"], n_src)
            mix = np.zeros(5 * C.SR, dtype=np.float32)
            evs = []
            for j, (w, lab, fn, cat) in enumerate(chosen):
                dur = rngv.uniform(1.8, 4.0)
                onset = rngv.uniform(0.0, max(0.0, 4.9 - dur))
                seg = w[: int(dur * C.SR)].copy()
                if j == 0:
                    seg = seg / (C.rms(seg) + 1e-6) * 0.1
                    st = int(onset * C.SR)
                    en = min(len(mix), st + len(seg))
                    mix[st:en] += seg[: en - st]
                else:
                    C.mix_at(mix, seg, onset, snr_db=(snr if snr is not None else rngv.choice(SNRS)))
                evs.append({"cls": int(lab), "onset": float(onset), "offset": float(onset + min(dur, 5.0 - onset))})
            vm.append({"id": f"val_mix_{i}", "suite": "val_mix", "kind": "mix5", "dur": 5.0, "events": evs,
                       "audio": C.safe_clip(mix)})
        S["val_mix"] = vm
    return S


def spec_audio(spec: dict) -> np.ndarray:
    if "audio" in spec:
        return spec["audio"]
    return _materialize_spec(spec)

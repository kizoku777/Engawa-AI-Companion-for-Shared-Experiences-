"""Recompute only Phase-6 ASR coexistence + non-speech hallucination with soft silence trimming (librosa top_db=30).
Keeps VAD / barge-in results computed with energy-trimmed conversation timelines in phase6_results.json."""
import json
import math
import random
import re
import sys
import time
import unicodedata

import librosa
import numpy as np

sys.path.insert(0, "/content/s11_code")
import s11_common as C
import s11_models as M
import s11_suites as S

OUT6 = C.OUT / "phase6"
T0 = time.time()
vad = M.SileroVAD(use_onnx=True)
asr = M.SenseVoiceASR(language="auto")
fleurs = S.load_fleurs()
tw = S.load_twtts()
fl_test = [r for loc in ("ja_jp", "en_us", "cmn_hans_cn") for r in fleurs.get(loc, []) if r["split"] == "test"]

# bg pool
import csv
manifest = list(csv.DictReader((C.INPUTS / "fsd50k_selected_manifest.csv").open(encoding="utf-8")))
bg_rows = [r for r in manifest if r["split"] == "eval" and any(C.FSD_TO_TAX.get(x.strip(), "other") in ("music", "nature_weather") for x in r["labels"].split(","))]
bg_wavs = []
for r in bg_rows[:60]:
    try:
        w, sr = __import__("soundfile").read(str(C.AUDIO / "fsd50k" / r["split"] / f"{r['fname']}.wav"), dtype="float32")
        if w.ndim > 1: w = w.mean(1)
        if sr != C.SR:
            from scipy.signal import resample_poly
            g = math.gcd(C.SR, int(sr)); w = resample_poly(w, C.SR // g, int(sr) // g).astype(np.float32)
        bg_wavs.append(S._fit5(w))
    except Exception:
        pass
esc_dir = C.AUDIO / "ESC-50-master"
esc_meta = list(csv.DictReader((esc_dir / "meta" / "esc50.csv").open(encoding="utf-8")))
WARN = ["siren", "car_horn", "clock_alarm", "glass_breaking", "fireworks", "crying_baby", "laughing", "clapping"]
esc_pool = []
for cat in WARN:
    r = next(x for x in esc_meta if x["category"] == cat and int(x["fold"]) >= 4)
    w, sr = __import__("soundfile").read(str(esc_dir / "audio" / r["filename"]), dtype="float32")
    if w.ndim > 1: w = w.mean(1)
    if sr != C.SR:
        from scipy.signal import resample_poly
        g = math.gcd(C.SR, int(sr)); w = resample_poly(w, C.SR // g, int(sr) // g).astype(np.float32)
    esc_pool.append((cat, S._fit5(w)))


def trim_soft(w):
    t, _ = librosa.effects.trim(np.asarray(w, dtype=np.float32), top_db=30)
    return t.astype(np.float32) if len(t) >= int(0.6 * C.SR) else np.asarray(w, dtype=np.float32)


def seg_silero(wav):
    return vad.segments(wav, threshold=0.5, min_speech_duration_ms=200, min_silence_duration_ms=250, speech_pad_ms=60)


def norm_text(t, cjk):
    t = unicodedata.normalize("NFKC", t or "").lower()
    t = re.sub(r"[^\w\s]", "", t, flags=re.UNICODE)
    return re.sub(r"\s+", "", t) if cjk else re.sub(r"\s+", " ", t).strip()


def edit_dist(a, b):
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (0 if ca == cb else 1))
        prev = cur
    return prev[-1]


def err_rate(ref, hyp, cjk):
    r = norm_text(ref, cjk); h = norm_text(hyp, cjk)
    if cjk:
        return edit_dist(r, h) / max(1, len(r))
    return edit_dist(r.split(), h.split()) / max(1, len(r.split()))


def decode_vad_segment(rec, wav, segs):
    if not segs:
        return "", 0
    texts = []
    for a, b in segs:
        seg = wav[int(a * C.SR): int(b * C.SR)]
        if len(seg) < int(0.1 * C.SR):
            continue
        texts.append(rec.decode(seg)["text"])
    return " ".join([t for t in texts if t]).strip(), len(segs)


asr_items = []
for loc in ("ja_jp", "en_us", "cmn_hans_cn"):
    for r in [x for x in fleurs[loc] if x["split"] == "test"][:15]:
        asr_items.append({"id": r["id"], "lang": loc, "cjk": loc != "en_us", "text": r["raw"], "wav": trim_soft(r["wav"]), "source": "fleurs"})
for r in tw[:15]:
    asr_items.append({"id": r["id"], "lang": "zh_tw_tts", "cjk": True, "text": r["text"], "wav": trim_soft(r["wav"]), "source": "twtts_synthetic"})
C.log(f"ASR items={len(asr_items)} soft-trimmed")


def make_cond(wav, cond, idx):
    if cond == "clean":
        x = np.asarray(wav, dtype=np.float32)
        mx = float(np.max(np.abs(x)) + 1e-9)
        return x * (0.7 / mx) if mx > 0.7 else x
    rngb = random.Random(7000 + idx)
    sp_rms = C.rms(wav) + 1e-9
    bg = S._loop_to(bg_wavs[rngb.randrange(len(bg_wavs))], len(wav))
    gain_db = 0.0 if cond == "bgm_0dB" else 3.0
    bg = bg / (C.rms(bg) + 1e-9) * sp_rms * (10 ** (gain_db / 20.0))
    return C.safe_clip(np.asarray(wav, dtype=np.float32) + bg)


results_path = OUT6 / "phase6_results.json"
results = json.loads(results_path.read_text(encoding="utf-8"))
asr_res = {}
for cond in ("clean", "bgm_0dB", "bgm_plus3dB"):
    rows = []
    for i, it in enumerate(asr_items):
        x = make_cond(it["wav"], cond, i)
        t0 = time.time(); r0 = asr.decode(x); ms0 = (time.time() - t0) * 1000.0
        e0 = err_rate(it["text"], r0["text"], it["cjk"])
        t1 = time.time(); segs = seg_silero(x); ms_vad = (time.time() - t1) * 1000.0
        txt_gate = r0["text"] if segs else ""
        e1 = err_rate(it["text"], txt_gate, it["cjk"])
        t2 = time.time(); txt_seg, nseg = decode_vad_segment(asr, x, segs); ms_seg = (time.time() - t2) * 1000.0
        e2 = err_rate(it["text"], txt_seg, it["cjk"])
        rows.append({"id": it["id"], "lang": it["lang"], "source": it["source"], "err_novad": e0, "err_gate_full": e1, "err_segment": e2,
                     "ms_novad": round(ms0, 1), "ms_vad_only": round(ms_vad, 1), "ms_gate_full": round(ms_vad + (ms0 if segs else 0.0), 1),
                     "ms_segment": round(ms_vad + ms_seg, 1), "n_segments": nseg, "vad_detected": bool(segs),
                     "hyp_novad": r0["text"][:120], "hyp_segment": txt_seg[:120]})

    def agg(sub):
        return {"n": len(sub), "cer_or_wer_novad": round(float(np.mean([r["err_novad"] for r in sub])), 4),
                "cer_or_wer_vad_gate_full": round(float(np.mean([r["err_gate_full"] for r in sub])), 4),
                "cer_or_wer_vad_segment": round(float(np.mean([r["err_segment"] for r in sub])), 4),
                "ms_novad": round(float(np.mean([r["ms_novad"] for r in sub])), 1),
                "ms_vad_gate_full": round(float(np.mean([r["ms_gate_full"] for r in sub])), 1),
                "ms_vad_segment": round(float(np.mean([r["ms_segment"] for r in sub])), 1),
                "vad_detected_rate": round(float(np.mean([r["vad_detected"] for r in sub])), 4),
                "avg_segments_vad": round(float(np.mean([r["n_segments"] for r in sub])), 2)}
    res_c = {"overall": agg(rows), "by_lang": {lg: agg([r for r in rows if r["lang"] == lg]) for lg in ("ja_jp", "en_us", "cmn_hans_cn", "zh_tw_tts") if any(r["lang"] == lg for r in rows)}}
    asr_res[cond] = res_c
    C.log(f"ASR {cond}: overall noVAD={res_c['overall']['cer_or_wer_novad']:.4f} gateFull={res_c['overall']['cer_or_wer_vad_gate_full']:.4f} segment={res_c['overall']['cer_or_wer_vad_segment']:.4f} | " +
          " ".join(f"{k}:{v['cer_or_wer_novad']:.3f}->{v['cer_or_wer_vad_gate_full']:.3f}/{v['cer_or_wer_vad_segment']:.3f}" for k, v in res_c["by_lang"].items()))
results["asr"] = {"items": len(asr_items), "conditions": asr_res, "model": "SenseVoiceSmall int8 ONNX (sherpa-onnx) language=auto",
                  "trim": "librosa.effects.trim(top_db=30)",
                  "note": "zh_tw_tts is a 25-clip female synthetic Taiwan Mandarin TTS subset (CC-BY-SA-4.0), not real human field speech; evaluation only. vad_gate_full = decode whole clip only when Silero detects speech; vad_segment = decode each VAD segment and concatenate."}

# non-speech hallucination stress
rng_np = np.random.RandomState(613)
stress = []
for i in range(8):
    bg = S._loop_to(bg_wavs[i % len(bg_wavs)], 5 * C.SR)
    stress.append((f"bgm_{i}", "background_bgm", C.safe_clip(bg * 0.6)))
for i in range(8):
    kind = ["white", "pink", "hum", "silence"][i % 4]
    stress.append((f"noise_{i}_{kind}", "noise", C.safe_clip(S._make_noise(kind, 5.0, rng_np))))
for cat, w in esc_pool:
    stress.append((f"event_{cat}", "non_speech_sound_event", C.safe_clip(w / (np.max(np.abs(w)) + 1e-9) * 0.7)))
hall_rows = []
for cid, cat, x in stress:
    r0 = asr.decode(x)
    segs = seg_silero(x)
    txt_seg, nseg = decode_vad_segment(asr, x, segs)
    hall_rows.append({"id": cid, "category": cat, "novad_nonempty": bool(r0["text"].strip()), "gate_full_nonempty": bool((r0["text"] if segs else "").strip()),
                      "segment_nonempty": bool(txt_seg.strip()), "vad_segments": nseg, "text_novad": r0["text"][:80], "text_segment": txt_seg[:80]})


def hall_agg(sub):
    return {"n": len(sub), "hallucination_rate_novad": round(float(np.mean([r["novad_nonempty"] for r in sub])), 4),
            "hallucination_rate_vad_gate_full": round(float(np.mean([r["gate_full_nonempty"] for r in sub])), 4),
            "hallucination_rate_vad_segment": round(float(np.mean([r["segment_nonempty"] for r in sub])), 4)}


results["nonspeech_stress"] = {"overall": hall_agg(hall_rows),
                               "by_category": {c: hall_agg([r for r in hall_rows if r["category"] == c]) for c in sorted(set(r["category"] for r in hall_rows))},
                               "rows": hall_rows}
C.log(f"non-speech stress: noVAD={results['nonspeech_stress']['overall']['hallucination_rate_novad']:.3f} gateFull={results['nonspeech_stress']['overall']['hallucination_rate_vad_gate_full']:.3f} segment={results['nonspeech_stress']['overall']['hallucination_rate_vad_segment']:.3f}")
results["asr_fix_elapsed_s"] = round(time.time() - T0, 1)
C.sj(results_path, results)
print("PHASE6_ASRFIX_DONE=" + json.dumps({"elapsed": results["asr_fix_elapsed_s"], "clean": results["asr"]["conditions"]["clean"]["overall"], "stress": results["nonspeech_stress"]["overall"]}))

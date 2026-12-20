"""Stage-11 Phase 6: conversation timing (VAD, turn gaps, barge-in, role distinction) and ASR coexistence.

Constructed speech+BGM conversation timelines from FLEURS test subsets + FSD eval BGM; synthetic timing GT.
ASR: SenseVoiceSmall int8 (sherpa-onnx) with/without Silero VAD gate on FLEURS ja/en/zh + Taiwan Mandarin TTS subset.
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
import librosa

sys.path.insert(0, "/content/s11_code")
import s11_common as C
import s11_models as M
import s11_suites as S

def trim_silence(w, rel=0.25, floor_db=-35.0, win_s=0.02):
    """Energy-based leading/trailing trim (keeps speech above 25% of peak frame RMS & -35 dBFS floor)."""
    w = np.asarray(w, dtype=np.float32)
    win = int(win_s * C.SR); nf = len(w) // win
    if nf < 2:
        return w
    fr = np.sqrt(np.mean(w[: nf * win].reshape(nf, win) ** 2, axis=1) + 1e-12)
    thr = max(rel * float(fr.max()), 10 ** (floor_db / 20.0))
    idx = np.where(fr >= thr)[0]
    if len(idx) == 0:
        return w
    e = min(len(w), (idx[-1] + 1) * win)
    if e - idx[0] * win >= int(0.8 * C.SR):
        return w[idx[0] * win: e].astype(np.float32)
    return w

OUT6 = C.OUT / "phase6"
OUT6.mkdir(parents=True, exist_ok=True)
T0 = time.time()
C.log("phase6 loading models ...")
vad = M.SileroVAD(use_onnx=True)
asr = M.SenseVoiceASR(language="auto")
C.log("models loaded")


def read_wav(path, max_s=None):
    import soundfile as sf
    from scipy.signal import resample_poly
    w, sr = sf.read(str(path), dtype="float32")
    if w.ndim > 1:
        w = w.mean(1)
    if sr != C.SR:
        g = math.gcd(C.SR, int(sr))
        w = resample_poly(w, C.SR // g, int(sr) // g).astype(np.float32)
    if max_s:
        w = w[: int(max_s * C.SR)]
    return w.astype(np.float32)


# ---------------- lightweight pools ----------------
C.log("loading pools ...")
fleurs = S.load_fleurs()
tw = S.load_twtts()
esc_dir = C.AUDIO / "ESC-50-master"
esc_meta = list(csv.DictReader((esc_dir / "meta" / "esc50.csv").open(encoding="utf-8")))
WARN = ["siren", "car_horn", "clock_alarm", "glass_breaking", "fireworks", "crying_baby", "laughing", "clapping"]
esc_pool = []
for cat in WARN:
    r = next(x for x in esc_meta if x["category"] == cat and int(x["fold"]) >= 4)
    esc_pool.append((cat, S._fit5(read_wav(esc_dir / "audio" / r["filename"]))))
manifest = list(csv.DictReader((C.INPUTS / "fsd50k_selected_manifest.csv").open(encoding="utf-8")))
bg_rows = [r for r in manifest if r["split"] == "eval" and any(C.FSD_TO_TAX.get(x.strip(), "other") in ("music", "nature_weather") for x in r["labels"].split(","))]
bg_wavs = []
for r in bg_rows[:60]:
    p = C.AUDIO / "fsd50k" / r["split"] / f"{r['fname']}.wav"
    try:
        w = read_wav(p)
        bg_wavs.append(S._fit5(w))
    except Exception:
        pass
C.log(f"pools fleurs={sum(len(v) for v in fleurs.values())} tw={len(tw)} bg={len(bg_wavs)} esc={len(esc_pool)}")


# ---------------- conversation suite ----------------
def make_conversations(n_per_cond=8, seed=611):
    rng = random.Random(seed)
    utts = []
    for loc in ("ja_jp", "en_us", "cmn_hans_cn"):
        for r in fleurs.get(loc, []):
            if r["split"] == "test":
                utts.append(r)
    conds = [("clean", None), ("bgm_0dB", 0.0), ("bgm_plus3dB", 3.0)]
    convs = []
    for cname, bg_gain in conds:
        for ci in range(n_per_cond):
            turns = []
            t = 0.6
            # 7 turns; channel assignment: user/playback alternating irregularly
            channels = ["user", "playback", "playback", "user", "playback", "user", "playback"]
            for k in range(7):
                rec = rng.choice(utts)
                w = trim_silence(np.asarray(rec["wav"], dtype=np.float32))
                dur = min(len(w) / C.SR, 4.2, 22.5 - t)
                if dur < 1.0:
                    break
                seg = w[: int(dur * C.SR)].copy() / (C.rms(w[: int(dur * C.SR)]) + 1e-9) * 0.08
                ch = channels[k % len(channels)]
                turns.append({"onset": float(t), "offset": float(t + dur), "channel": ch, "lang": rec["lang"],
                              "text": rec["raw"], "audio": seg})
                gap = rng.choice([0.25, 0.35, 0.5, 1.1, 1.5, 2.0])
                t = t + dur + gap
            total = t + 0.8
            n = int(math.ceil(total * C.SR))
            mix = np.zeros(n, dtype=np.float32)
            for tn in turns:
                st = int(round(tn["onset"] * C.SR)); en = min(n, st + len(tn["audio"]))
                mix[st:en] += tn["audio"][: en - st]
            if bg_wavs and bg_gain is not None:
                # BGM level relative to average speech RMS of this conversation
                sp_rms = float(np.sqrt(np.mean([C.rms(tn["audio"]) ** 2 for tn in turns])))
                bg = S._loop_to(bg_wavs[rng.randrange(len(bg_wavs))], n)
                bg = bg / (C.rms(bg) + 1e-9) * sp_rms * (10 ** (bg_gain / 20.0))
                mix = mix + bg
            mix = C.safe_clip(mix)
            convs.append({"id": f"conv_{cname}_{ci}", "cond": cname, "bg_gain_db": bg_gain, "wav": mix,
                          "dur": n / C.SR, "turns": [{k: v for k, v in tn.items() if k != "audio"} for tn in turns]})
    return convs


convs = make_conversations()
C.log(f"conversations={len(convs)} total_s={sum(c['dur'] for c in convs):.1f} turns={sum(len(c['turns']) for c in convs)}")


# ---------------- VAD variants ----------------
def seg_silero_default(wav):
    return vad.segments(wav, threshold=0.5, min_speech_duration_ms=200, min_silence_duration_ms=250, speech_pad_ms=60)


def seg_silero_padded0(wav):
    return vad.segments(wav, threshold=0.5, min_speech_duration_ms=200, min_silence_duration_ms=250, speech_pad_ms=0)


def seg_silero_state_machine(wav):
    """Silero frame probs (32 ms) + hysteresis + min duration + gap merge (fixed params)."""
    p = vad.frame_probs(wav, chunk=512)  # (T,) ~31.25 fps
    if len(p) == 0:
        return []
    fps = C.SR / 512.0
    ev = C.decode_trace(p.reshape(-1, 1), {"high": 0.5, "low": 0.3, "min_dur": 0.16, "merge_gap": 0.224, "smooth": 1}, fps=fps)
    segs = ev.get(0, [])
    # decode_trace returns times in seconds; extend end by one 32ms frame
    return [(float(a), float(min(b + 1.0 / fps, len(wav) / C.SR))) for a, b, _ in segs]


def seg_engawa_soundwindow(wav):
    """Mirror of Engawa SoundWindow(-49 dB) energy gate with 20ms frames + 250ms gap merge."""
    win = int(0.02 * C.SR)
    nf = len(wav) // win
    if nf == 0:
        return []
    fr = wav[: nf * win].reshape(nf, win)
    pcm = np.clip(fr * 32767.0, -32768, 32767)
    ms = np.mean(pcm * pcm, axis=1)
    db = 10.0 * np.log10(np.maximum(1.0, ms) / 1073741824.0)
    busy = db > -49.0
    segs = []
    active = False
    s = 0
    for i in range(nf):
        if busy[i] and not active:
            s = i; active = True
        elif not busy[i] and active:
            segs.append([s * 0.02, i * 0.02]); active = False
    if active:
        segs.append([s * 0.02, nf * 0.02])
    # merge gaps <= 0.25 s, drop < 0.1 s
    merged = []
    for a, b in segs:
        if merged and a - merged[-1][1] <= 0.25:
            merged[-1][1] = b
        else:
            merged.append([a, b])
    return [(a, b) for a, b in merged if b - a >= 0.1]


def normalize_segments_wave(segs, wav):
    return [(max(0.0, a), min(len(wav) / C.SR, b)) for a, b in segs if b > a + 0.02]


def eval_vad_conversations(convs, seg_fn, label):
    """Segment/frame/boundary metrics + gap detection (GT speech intervals are silence-trimmed utterances)."""
    rows = []
    frame_tp = frame_fp = frame_fn = 0
    gap_short_tot = gap_short_hit = gap_long_tot = gap_long_hit = 0
    tot_gt_seg = 0; all_on_b = []; all_off_b = []
    for cv in convs:
        wav = cv["wav"]
        dur = cv["dur"]
        gt = [(t["onset"], t["offset"]) for t in cv["turns"]]
        pred = normalize_segments_wave(seg_fn(wav), wav)
        # 1:1 segment matching with IoU >= 0.3
        used = set()
        match = 0
        onset_errs, offset_errs = [], []
        for g0, g1 in gt:
            best, bi = 0.0, -1
            for pi, (p0, p1) in enumerate(pred):
                if pi in used:
                    continue
                inter = max(0.0, min(g1, p1) - max(g0, p0)); union = max(g1, p1) - min(g0, p0)
                iou = inter / max(1e-9, union)
                if iou > best:
                    best, bi = iou, pi
            if bi >= 0 and best >= 0.3:
                used.add(bi); match += 1
                p0, p1 = pred[bi]
                onset_errs.append(abs(p0 - g0)); offset_errs.append(abs(p1 - g1))
        # boundary proximity matching (<= 0.35 s) independent of merge/split
        on_b, off_b = [], []
        for g0, g1 in gt:
            if pred:
                eo = min(abs(p0 - g0) for p0, p1 in pred)
                if eo <= 0.35:
                    on_b.append(eo)
                ef = min(abs(p1 - g1) for p0, p1 in pred)
                if ef <= 0.35:
                    off_b.append(ef)
        all_on_b.extend(on_b); all_off_b.extend(off_b); tot_gt_seg += len(gt)
        prec = match / max(1, len(pred)); rec = match / max(1, len(gt))
        rows.append({"conv": cv["id"], "cond": cv["cond"], "n_gt": len(gt), "n_pred": len(pred), "matched": match,
                     "precision": round(prec, 4), "recall": round(rec, 4),
                     "boundary_on_hits": len(on_b), "boundary_off_hits": len(off_b),
                     "extra_segments": max(0, len(pred) - match),
                     "onset_mae": round(float(np.mean(onset_errs)), 3) if onset_errs else None,
                     "offset_mae": round(float(np.mean(offset_errs)), 3) if offset_errs else None})
        # frame metrics at 20ms
        grid = np.arange(0.0, dur, 0.02)
        yt = np.zeros(len(grid), dtype=bool)
        yp = np.zeros(len(grid), dtype=bool)
        for g0, g1 in gt:
            yt |= (grid >= g0) & (grid < g1)
        for p0, p1 in pred:
            yp |= (grid >= p0) & (grid < p1)
        frame_tp += int((yt & yp).sum()); frame_fp += int((~yt & yp).sum()); frame_fn += int((yt & ~yp).sum())
        # gaps between consecutive turns
        for k in range(len(cv["turns"]) - 1):
            g0 = cv["turns"][k]["offset"]; g1 = cv["turns"][k + 1]["onset"]
            glen = g1 - g0
            if glen <= 0:
                continue
            # predicted silence at gap midpoint? (frame at mid)
            def speaking_at(t):
                return any(a <= t < b for a, b in pred)
            mid = 0.5 * (g0 + g1)
            # short gap detection: any silent frame within middle 60% of gap
            a_mid = g0 + 0.2 * glen; b_mid = g1 - 0.2 * glen
            mid_silent_frac = float(np.mean([not speaking_at(t) for t in np.arange(a_mid, b_mid, 0.02)])) if b_mid > a_mid else 1.0
            hit = mid_silent_frac >= 0.5
            if glen < 0.6:
                gap_short_tot += 1; gap_short_hit += int(hit)
            else:
                gap_long_tot += 1; gap_long_hit += int(hit)
    desc = {
        "variant": label,
        "n_conversations": len(convs),
        "total_audio_s": round(float(sum(c["dur"] for c in convs)), 1),
        "segment_precision_iou03": round(float(np.mean([r["precision"] for r in rows])), 4),
        "segment_recall_iou03": round(float(np.mean([r["recall"] for r in rows])), 4),
        "seg_f1_iou03": round(2 * float(np.mean([r["precision"] for r in rows])) * float(np.mean([r["recall"] for r in rows])) /
                              max(1e-9, float(np.mean([r["precision"] for r in rows])) + float(np.mean([r["recall"] for r in rows]))), 4),
        "onset_boundary_hit": round(len(all_on_b) / max(1, tot_gt_seg), 4),
        "offset_boundary_hit": round(len(all_off_b) / max(1, tot_gt_seg), 4),
        "onset_mae_s": round(float(np.mean(all_on_b)), 3) if all_on_b else None,
        "offset_mae_s": round(float(np.mean(all_off_b)), 3) if all_off_b else None,
        "extra_segments_per_min": round(float(sum(r["extra_segments"] for r in rows) / max(1e-9, sum(c["dur"] for c in convs) / 60.0)), 3),
        "frame_precision": round(frame_tp / max(1, frame_tp + frame_fp), 4),
        "frame_recall": round(frame_tp / max(1, frame_tp + frame_fn), 4),
        "short_gap_0.2_0.6s_recall": round(gap_short_hit / max(1, gap_short_tot), 4),
        "long_gap_ge0.6s_recall": round(gap_long_hit / max(1, gap_long_tot), 4),
        "n_short_gaps": gap_short_tot, "n_long_gaps": gap_long_tot,
    }
    return desc, rows


vad_variants = {
    "Silero_v5_default_pad60": seg_silero_default,
    "Silero_v5_state_machine": seg_silero_state_machine,
    "SoundWindow_energy_-49dB": seg_engawa_soundwindow,
}
results = {"schema": "engawa-stage11-phase6-v1",
           "note": "Constructed conversation timelines (FLEURS test + FSD eval BGM) with synthetic timing GT; not natural field conversation recordings.",
           "vad": {}, "barge_in": {}, "role_distinction": {}, "asr": {}, "nonspeech_stress": {}}

# per-condition VAD metrics
for vname, fn in vad_variants.items():
    per_cond = {}
    all_desc = None
    for cond in ("clean", "bgm_0dB", "bgm_plus3dB"):
        sub = [c for c in convs if c["cond"] == cond]
        desc, rows = eval_vad_conversations(sub, fn, vname)
        per_cond[cond] = desc
        C.log(f"VAD {vname} {cond}: segP={desc['segment_precision_iou03']:.3f} segR={desc['segment_recall_iou03']:.3f} "
              f"frameP={desc['frame_precision']:.3f} frameR={desc['frame_recall']:.3f} onset={desc['onset_mae_s']} offset={desc['offset_mae_s']} "
              f"boundOn={desc['onset_boundary_hit']:.2f} shortGapR={desc['short_gap_0.2_0.6s_recall']:.2f} longGapR={desc['long_gap_ge0.6s_recall']:.2f} extra/min={desc['extra_segments_per_min']:.2f}")
    all_desc, _ = eval_vad_conversations(convs, fn, vname)
    results["vad"][vname] = {"overall": all_desc, "per_condition": per_cond}

# ---------------- barge-in prohibition & role distinction simulation ----------------
def simulate_turn_policy(convs, seg_fn, policy_name):
    """Simulate assistant response decisions over GT turns using predicted VAD segments.
    Policies:
      naive_any_pause: speak at end of any predicted speech segment if predicted gap >= 0.1s (no channel awareness)
      safe_user_gap: require last speech was user-channel, predicted silence >= 0.4s, re-check 0.2s later still silent
    """
    out_rows = []
    for cv in convs:
        wav = cv["wav"]; dur = cv["dur"]
        pred = normalize_segments_wave(seg_fn(wav), wav)
        turns = cv["turns"]
        gt_speech = np.zeros(int(math.ceil(dur * 100)), dtype=bool)
        for t in turns:
            gt_speech[int(t["onset"] * 100): min(len(gt_speech), int(t["offset"] * 100))] = True

        def gt_active(t):
            i = int(t * 100)
            return bool(gt_speech[min(max(i, 0), len(gt_speech) - 1)])

        def pred_active(t):
            return any(a <= t < b for a, b in pred)

        triggers = []
        if policy_name == "naive_any_pause":
            for i, (p0, p1) in enumerate(pred):
                # end of each predicted speech segment -> assistant starts speaking after 0.1s if silence
                t_trig = p1 + 0.1
                if t_trig < dur and not pred_active(t_trig + 0.01):
                    triggers.append(t_trig)
        else:  # safe_user_gap
            # find user turns; after each, find silent candidate > 0.4s
            for k, tn in enumerate(turns):
                if tn["channel"] != "user":
                    continue
                t_end = tn["offset"]
                t_chk = t_end + 0.4
                if t_chk + 0.2 > dur:
                    continue
                if pred_active(t_chk - 0.05) or pred_active(t_chk + 0.25):
                    continue
                # re-check at +0.2s: still no predicted speech in [t_chk, t_chk+0.2]
                triggers.append(t_chk + 0.2)
        # evaluate triggers against GT
        unwanted = [t for t in triggers if gt_active(t)]
        # GT opportunities: user turns followed by GT silence >=0.6s
        opp = 0; responded = 0
        for k, tn in enumerate(turns):
            if tn["channel"] != "user":
                continue
            nxt = turns[k + 1]["onset"] if k + 1 < len(turns) else dur
            if nxt - tn["offset"] >= 0.6:
                opp += 1
                if any(tn["offset"] <= t <= tn["offset"] + 0.9 for t in triggers):
                    responded += 1
        playback_turns = sum(1 for t in turns if t["channel"] == "playback")
        false_on_playback = 0
        for t in triggers:
            # trigger located during playback GT speech (or within 0.15s of it)
            if any(pt["onset"] - 0.05 <= t <= pt["offset"] + 0.15 for pt in turns if pt["channel"] == "playback"):
                false_on_playback += 1
        short_gap_trig = 0
        for k in range(len(turns) - 1):
            g0 = turns[k]["offset"]; g1 = turns[k + 1]["onset"]
            if g1 - g0 < 0.4:
                short_gap_trig += sum(1 for t in triggers if g0 <= t <= g1)
        out_rows.append({"conv": cv["id"], "cond": cv["cond"], "triggers": len(triggers), "unwanted_while_gt_speech": len(unwanted),
                         "false_on_playback_turns": false_on_playback, "short_gap_triggers": short_gap_trig,
                         "gt_user_opportunities": opp, "responded_user_opportunities": responded})
    agg = {"triggers": int(sum(r["triggers"] for r in out_rows)),
           "unwanted_while_gt_speech": int(sum(r["unwanted_while_gt_speech"] for r in out_rows)),
           "false_on_playback_turns": int(sum(r["false_on_playback_turns"] for r in out_rows)),
           "short_gap_triggers": int(sum(r["short_gap_triggers"] for r in out_rows)),
           "gt_user_opportunities": int(sum(r["gt_user_opportunities"] for r in out_rows)),
           "responded_user_opportunities": int(sum(r["responded_user_opportunities"] for r in out_rows)),
           "unwanted_rate_per_min": round(float(sum(r["unwanted_while_gt_speech"] for r in out_rows) / max(1e-9, sum(c["dur"] for c in convs) / 60.0)), 3),
           "total_audio_s": round(float(sum(c["dur"] for c in convs)), 1)}
    return agg, out_rows


for pname in ("naive_any_pause", "safe_user_gap"):
    for vlabel, vfn in (("silero_state_machine", seg_silero_state_machine), ("soundwindow_energy", seg_engawa_soundwindow)):
        agg, rows = simulate_turn_policy(convs, vfn, pname)
        results["barge_in"][f"{pname}__{vlabel}"] = agg
        C.log(f"barge-in {pname} / {vlabel}: triggers={agg['triggers']} unwanted={agg['unwanted_while_gt_speech']} "
              f"playback_false={agg['false_on_playback_turns']} short_gap_trig={agg['short_gap_triggers']} responded={agg['responded_user_opportunities']}/{agg['gt_user_opportunities']}")

results["role_distinction"] = {
    "with_channel_metadata": {
        "decision": "metadata_rule", "responds_only_to_user_channel": True,
        "playback_false_responses": 0, "user_response_coverage": round(results["barge_in"]["safe_user_gap__silero_state_machine"]["responded_user_opportunities"] /
                                                                        max(1, results["barge_in"]["safe_user_gap__silero_state_machine"]["gt_user_opportunities"]), 4),
    },
    "acoustic_only": {
        "decision": "abstain_unknown", "user_response_coverage": 0.0, "playback_false_responses": 0,
        "note": "User vs in-game/character speech is not identifiable from acoustic content alone without stream metadata; abstain (unknown) by design.",
    },
    "android_note": "AudioPlaybackCapture provides app playback stream separate from microphone; DRM-protected apps / capture policy may block playback capture; real-device capture is unverified.",
}

# ---------------- ASR coexistence ----------------
def norm_text(t, cjk):
    t = unicodedata.normalize("NFKC", t or "").lower()
    t = re.sub(r"[^\w\s]", "", t, flags=re.UNICODE)
    if cjk:
        return re.sub(r"\s+", "", t)
    return re.sub(r"\s+", " ", t).strip()


def edit_dist(a, b):
    a = list(a) if not isinstance(a, list) else a; b = list(b) if not isinstance(b, list) else b
    if len(a) == 0:
        return len(b)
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
    rw, hw = r.split(), h.split()
    return edit_dist(rw, hw) / max(1, len(rw))


def decode_vad_segment(rec, wav):
    segs = seg_silero_default(wav)
    if not segs:
        return "", 0.0, 0
    texts = []
    ms = 0.0
    for a, b in segs:
        seg = wav[int(a * C.SR): int(b * C.SR)]
        if len(seg) < int(0.1 * C.SR):
            continue
        r = rec.decode(seg)
        texts.append(r["text"]); ms += r["ms"]
    return " ".join([t for t in texts if t]).strip(), ms, len(segs)


rng_asr = random.Random(612)
asr_items = []
for loc in ("ja_jp", "en_us", "cmn_hans_cn"):
    recs = [r for r in fleurs[loc] if r["split"] == "test"][:15]
    for r in recs:
        asr_items.append({"id": r["id"], "lang": loc, "cjk": loc != "en_us", "text": r["raw"],
                          "wav": trim_silence(r["wav"]), "source": "fleurs"})
for r in tw[:15]:
    asr_items.append({"id": r["id"], "lang": "zh_tw_tts", "cjk": True, "text": r["text"],
                      "wav": trim_silence(r["wav"]), "source": "twtts_synthetic"})
C.log(f"ASR items={len(asr_items)}")


def make_asr_cond(wav, cond, idx):
    if cond == "clean":
        x = np.asarray(wav, dtype=np.float32)
        mx = float(np.max(np.abs(x)) + 1e-9)
        return x * (0.7 / mx) if mx > 0.7 else x
    rngb = random.Random(7000 + idx)
    sp_rms = C.rms(wav) + 1e-9
    bg = S._loop_to(bg_wavs[rngb.randrange(len(bg_wavs))], len(wav))
    gain_db = 0.0 if cond == "bgm_0dB" else 3.0  # BGM relative to speech RMS
    bg = bg / (C.rms(bg) + 1e-9) * sp_rms * (10 ** (gain_db / 20.0))
    mix = C.safe_clip(np.asarray(wav, dtype=np.float32) + bg)
    return mix


asr_res = {}
for cond in ("clean", "bgm_0dB", "bgm_plus3dB"):
    rows = []
    for i, it in enumerate(asr_items):
        x = make_asr_cond(it["wav"], cond, i)
        t0 = time.time(); r0 = asr.decode(x); ms0 = (time.time() - t0) * 1000.0
        e0 = err_rate(it["text"], r0["text"], it["cjk"])
        # gate-full: Silero decides speech present; if so decode the whole clip (keeps context)
        t1 = time.time(); segs = seg_silero_default(x); ms_vad_only = (time.time() - t1) * 1000.0
        if segs:
            t2 = time.time(); r1 = asr.decode(x); ms_gate_decode = (time.time() - t2) * 1000.0
            txt1 = r1["text"]
        else:
            ms_gate_decode = 0.0; txt1 = ""
        e1 = err_rate(it["text"], txt1, it["cjk"])
        # segment-wise: decode each Silero segment and concatenate
        t3 = time.time(); txt2, ms_seg_decode, nseg = decode_vad_segment(asr, x); ms_seg_wall = (time.time() - t3) * 1000.0
        e2 = err_rate(it["text"], txt2, it["cjk"])
        rows.append({"id": it["id"], "lang": it["lang"], "source": it["source"],
                     "err_novad": e0, "err_gate_full": e1, "err_segment": e2,
                     "ms_novad": round(ms0, 1), "ms_vad_only": round(ms_vad_only, 1),
                     "ms_gate_full": round(ms_vad_only + ms_gate_decode, 1), "ms_segment": round(ms_seg_wall, 1),
                     "n_segments": nseg, "vad_detected": bool(segs),
                     "hyp_novad": r0["text"][:120], "hyp_gate_full": txt1[:120], "hyp_segment": txt2[:120]})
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
    C.log(f"ASR {cond}: overall noVAD={res_c['overall']['cer_or_wer_novad']:.4f} gateFull={res_c['overall']['cer_or_wer_vad_gate_full']:.4f} segment={res_c['overall']['cer_or_wer_vad_segment']:.4f} | "
          + " ".join(f"{k}:{v['cer_or_wer_novad']:.3f}->{v['cer_or_wer_vad_gate_full']:.3f}/{v['cer_or_wer_vad_segment']:.3f}" for k, v in res_c["by_lang"].items()))
results["asr"] = {"items": len(asr_items), "conditions": asr_res, "model": "SenseVoiceSmall int8 ONNX (sherpa-onnx) language=auto",
                  "note": "zh_tw_tts is a 25-clip female synthetic Taiwan Mandarin TTS subset (CC-BY-SA-4.0), not real human field speech; evaluation only. vad_gate_full = decode whole clip only when Silero detects speech; vad_segment = decode each VAD segment and concatenate."}

# ---------------- non-speech hallucination stress ----------------
rngs = random.Random(613)
rng_np = np.random.RandomState(613)
stress_clips = []
for i in range(8):
    bg = S._loop_to(bg_wavs[i % len(bg_wavs)], 5 * C.SR)
    stress_clips.append((f"bgm_{i}", "background_bgm", C.safe_clip(bg * 0.6)))
for i in range(8):
    kind = ["white", "pink", "hum", "silence"][i % 4]
    stress_clips.append((f"noise_{i}_{kind}", "noise", C.safe_clip(S._make_noise(kind, 5.0, rng_np))))
for cat, w in esc_pool:
    stress_clips.append((f"event_{cat}", "non_speech_sound_event", C.safe_clip(w / (np.max(np.abs(w)) + 1e-9) * 0.7)))
hall_rows = []
for cid, cat, x in stress_clips:
    r0 = asr.decode(x)
    segs = seg_silero_default(x)
    txt_gate = r0["text"] if segs else ""
    txt_seg, ms_seg, nseg = decode_vad_segment(asr, x)
    hall_rows.append({"id": cid, "category": cat,
                      "novad_nonempty": bool(r0["text"].strip()),
                      "gate_full_nonempty": bool(txt_gate.strip()),
                      "segment_nonempty": bool(txt_seg.strip()),
                      "vad_segments": nseg, "text_novad": r0["text"][:80], "text_gate_full": txt_gate[:80], "text_segment": txt_seg[:80]})

def hall_agg(sub):
    return {"n": len(sub),
            "hallucination_rate_novad": round(float(np.mean([r["novad_nonempty"] for r in sub])), 4),
            "hallucination_rate_vad_gate_full": round(float(np.mean([r["gate_full_nonempty"] for r in sub])), 4),
            "hallucination_rate_vad_segment": round(float(np.mean([r["segment_nonempty"] for r in sub])), 4)}

results["nonspeech_stress"] = {"overall": hall_agg(hall_rows),
                               "by_category": {c: hall_agg([r for r in hall_rows if r["category"] == c]) for c in sorted(set(r["category"] for r in hall_rows))},
                               "rows": hall_rows}
C.log(f"non-speech stress: noVAD={results['nonspeech_stress']['overall']['hallucination_rate_novad']:.3f} "
      f"gateFull={results['nonspeech_stress']['overall']['hallucination_rate_vad_gate_full']:.3f} "
      f"segment={results['nonspeech_stress']['overall']['hallucination_rate_vad_segment']:.3f}")

results["elapsed_s"] = round(time.time() - T0, 1)
C.sj(OUT6 / "phase6_results.json", results)
print("PHASE6_DONE=" + json.dumps({"elapsed": results["elapsed_s"], "vad_overall": results["vad"]["Silero_v5_state_machine"]["overall"],
                                  "asr_clean": results["asr"]["conditions"]["clean"]["overall"],
                                  "halluc": results["nonspeech_stress"]["overall"]}))

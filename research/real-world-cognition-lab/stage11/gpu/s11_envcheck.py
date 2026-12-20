"""Environment sanity checks for Stage 11: model outputs/keys/latency before the full Phase 2/3 run."""
import json
import sys
import time

import numpy as np

sys.path.insert(0, "/content/s11_code")
import s11_common as C
import s11_models as M

out = {}
try:
    y = M.YamNetTFLite()
    w = np.zeros(5 * C.SR, dtype=np.float32)
    t0 = time.time()
    times, sc, em = y.frame_windows(w, hop_s=0.48)
    out["yamnet"] = {"info": y.info, "times_len": len(times), "scores_shape": list(sc.shape),
                     "emb_shape": list(em.shape) if em is not None else None,
                     "first_last_time": [float(times[0]), float(times[-1])],
                     "ms_per_5s_clip": round(1000 * (time.time() - t0), 1)}
    t0 = time.time()
    for _ in range(3):
        y.frame_windows(np.random.randn(5 * C.SR).astype(np.float32), hop_s=0.48)
    out["yamnet"]["ms_per_5s_random"] = round(1000 * (time.time() - t0) / 3, 1)
except Exception as e:
    import traceback
    out["yamnet_err"] = repr(e) + traceback.format_exc()[-500:]

try:
    import torch
    p = M.PannsCnn14()
    w = np.random.randn(5 * C.SR).astype(np.float32) * 0.05
    d = p.infer(w)
    info = {k: (list(v.shape) if hasattr(v, "shape") else v) for k, v in d.items()}
    t0 = time.time()
    for _ in range(3):
        p.infer(w)
    ms = 1000 * (time.time() - t0) / 3
    out["panns"] = {"load_note": p.load_note, "params": p.params, "infer_keys": info, "ms_per_5s_clip": round(ms, 1)}
    if p.framewise_ok:
        d["framewise"]
        T = d["framewise"].shape[0]
        out["panns"]["framewise_T_for_5s"] = int(T)
except Exception as e:
    import traceback
    out["panns_err"] = repr(e) + traceback.format_exc()[-800:]

try:
    from silero_vad import load_silero_vad, get_speech_timestamps
    vad = load_silero_vad(onnx=True)
    w = np.random.randn(C.SR * 3).astype(np.float32) * 0.05
    t0 = time.time()
    ts = get_speech_timestamps(torch.from_numpy(w), vad, sampling_rate=C.SR, return_seconds=True)
    out["silero_vad"] = {"onnx": True, "n_segments_noise": len(ts), "ms_3s": round(1000 * (time.time() - t0), 1)}
except Exception as e:
    import traceback
    out["vad_err"] = repr(e) + traceback.format_exc()[-500:]

try:
    st = M.StudentS9()
    wb = np.random.randn(2, 5 * C.SR).astype(np.float32) * 0.05
    t0 = time.time()
    pr = st.logits_windows(list(wb), batch=2)
    out["student9"] = {"meta": str(st.meta), "n_params": st.n_params, "probs_shape": list(pr.shape),
                       "ms_for_2_clips": round(1000 * (time.time() - t0), 1)}
except Exception as e:
    import traceback
    out["student9_err"] = repr(e) + traceback.format_exc()[-600:]

try:
    # torchaudio BEATs availability check (no full run if unavailable)
    import torchaudio
    has_beats = hasattr(torchaudio.pipelines, "BEATs")
    out["beats_torchaudio_available"] = bool(has_beats)
except Exception as e:
    out["beats_check"] = repr(e)[:200]

C.sj(C.OUT / "setup" / "envcheck.json", out)
print("ENVCHECK=" + json.dumps(out, ensure_ascii=False)[:2500])

"""Java <-> Python parity test for AcousticEventStateMachine (frame decoder + audio gate contract).
Requires javac/java (JDK 17) on PATH; otherwise skips with printed note (do not fake pass).
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "gpu"))
import s11_common as C

JAVA = ROOT / "scripts" / "java" / "AcousticEventStateMachine.java"


def run_java_decoder(mat, cfg):
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        cls = subprocess.run(["javac", "-d", str(td), str(JAVA)], capture_output=True, text=True)
        assert cls.returncode == 0, cls.stderr
        scores = td / "scores.csv"
        with scores.open("w", encoding="utf-8") as f:
            for row in mat:
                f.write(",".join(f"{float(v):.6f}" for v in row) + "\n")
        (td / "config.txt").write_text(
            f"{cfg['fps']},{cfg['min_dur']},{cfg['merge_gap']},{cfg['refractory']}\n"
            + ",".join(f"{v:.4f}" for v in cfg["high_arr"]) + "\n"
            + ",".join(f"{v:.4f}" for v in cfg["low_arr"]) + "\n", encoding="utf-8")
        rr = subprocess.run(["java", "-cp", str(td), "AcousticEventStateMachine", str(scores), str(td / "config.txt")],
                            capture_output=True, text=True)
        assert rr.returncode == 0, rr.stderr
        ev = []
        for line in rr.stdout.strip().splitlines():
            if not line.strip():
                continue
            c, a, b, p = line.split(",")
            ev.append((int(c), int(a), int(b), round(float(p), 4)))
        return sorted(ev)


def python_events(mat, cfg):
    # decode_trace supports per-class high thresholds + scalar low; use scalar low if uniform else replicate with low_arr
    highs = list(cfg["high_arr"])
    lows = list(cfg["low_arr"])
    T, C = mat.shape
    out = []
    fps = cfg["fps"]
    min_frames = max(1, int(round(cfg["min_dur"] * fps)))
    for c in range(C):
        v = mat[:, c].astype(np.float32)
        hi, lo = highs[c], lows[c]
        segs = []
        active = False
        s = None
        last_off = -10**9
        for i in range(T):
            if not active:
                if v[i] >= hi and (i - last_off) > cfg["refractory"] * fps:
                    s = i; active = True
            else:
                if v[i] < lo:
                    if i - s >= min_frames:
                        segs.append([s, i - 1, float(v[s:i].max())])
                    active = False; last_off = i; s = None
        if active and T - s >= min_frames:
            segs.append([s, T - 1, float(v[s:T].max())])
        if cfg["merge_gap"] > 0 and len(segs) > 1:
            merged = [segs[0]]
            for a, b, p in segs[1:]:
                pa, pb, pp = merged[-1]
                if (a - pb - 1) / fps <= cfg["merge_gap"]:
                    merged[-1] = [pa, b, max(pp, p)]
                else:
                    merged.append([a, b, p])
            segs = merged
        for a, b, p in segs:
            out.append((c, int(round(a * 1000.0 / fps)), int(round(b * 1000.0 / fps)), round(float(p), 4)))
    return sorted(out)


def test_decoder_parity_random():
    rng = np.random.RandomState(1111)
    T, Cc = 150, 4
    mat = rng.beta(1.0, 6.0, size=(T, Cc)).astype(np.float32) * 0.35
    # inject bursts: class0 long, class1 split with gap for merging, class2 rapid duplicate-ish
    mat[10:35, 0] = 0.85; mat[20:22, 0] = 0.2
    mat[50:70, 1] = 0.75; mat[75:90, 1] = 0.8
    mat[100:104, 2] = 0.7; mat[107:111, 2] = 0.72
    mat[130:149, 3] = [0.6, 0.55, 0.45, 0.42, 0.30] + [0.2] * 14
    cfgs = [
        {"fps": 10.0, "min_dur": 0.2, "merge_gap": 0.0, "refractory": 0.0,
         "high_arr": [0.5, 0.5, 0.5, 0.5], "low_arr": [0.25, 0.25, 0.25, 0.25]},
        {"fps": 10.0, "min_dur": 0.2, "merge_gap": 0.5, "refractory": 0.0,
         "high_arr": [0.5, 0.5, 0.5, 0.5], "low_arr": [0.25, 0.25, 0.25, 0.25]},
        {"fps": 10.0, "min_dur": 0.1, "merge_gap": 0.3, "refractory": 0.5,
         "high_arr": [0.5, 0.4, 0.6, 0.5], "low_arr": [0.25, 0.2, 0.3, 0.25]},
        {"fps": 10.0, "min_dur": 2.5, "merge_gap": 1.0, "refractory": 1.0,
         "high_arr": [0.5, 0.5, 0.5, 0.5], "low_arr": [0.3, 0.3, 0.3, 0.3]},
    ]
    for cfg in cfgs:
        ev_j = run_java_decoder(mat, cfg)
        ev_p = python_events(mat, cfg)
        assert ev_j == ev_p, f"mismatch\njava={ev_j}\npython={ev_p}"
    # cross-check against s11_common.decode_trace for the uniform configs
    for cfg in cfgs[:2]:
        ev_c = []
        cfg_c = {"high": 0.5, "low": 0.25, "min_dur": cfg["min_dur"], "merge_gap": cfg["merge_gap"], "refractory": cfg["refractory"]}
        out = C.decode_trace(mat, cfg_c, fps=10.0)
        for c, lst in out.items():
            for a, b, p in lst:
                ev_c.append((int(c), int(round(a * 1000)), int(round(b * 1000)), round(float(p), 4)))
        assert sorted(ev_c) == run_java_decoder(mat, cfg), "decode_trace parity mismatch"


def test_gate_contract_java():
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        cls = subprocess.run(["javac", "-d", str(td), str(JAVA)], capture_output=True, text=True)
        assert cls.returncode == 0, cls.stderr
        rr = subprocess.run(["java", "-cp", str(td), "AcousticEventStateMachine", "--gate-test"],
                            capture_output=True, text=True)
        assert rr.returncode == 0, rr.stderr
        rows = [list(map(float, ln.split()[1:])) for ln in rr.stdout.strip().splitlines() if ln.startswith("GATE")]
        assert len(rows) == 8
        for va, au, avail, v, a_eff in rows:
            v_exp = min(1.0, max(0.0, va))
            a_exp = min(1.0, max(0.0, au)) if avail >= 0.5 else 0.0
            assert abs(v - v_exp) < 1e-6 and abs(a_eff - a_exp) < 1e-6, (va, au, avail, v, a_eff)
        # specific contract: audio unavailable -> audio contribution 0, visual unchanged
        off = [r for r in rows if r[2] < 0.5]
        assert all(r[4] == 0.0 for r in off)
        assert rows[4][3] == 0.5 and rows[4][4] == 0.0  # visual=0.5, audio=0.8, unavailable -> visual still 0.5


if __name__ == "__main__":
    test_decoder_parity_random()
    test_gate_contract_java()
    print("JAVA_PARITY_OK 2/2")

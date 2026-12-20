"""Extract 1 fps JPEG frames (width 960, aspect preserved) for selected/all videos into temp frames_1fps/<key>/f_%04d.jpg."""
from __future__ import annotations
import argparse, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import s10_5_common as S


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--keys", default="all"); ap.add_argument("--width", type=int, default=960); ap.add_argument("--fps", type=float, default=1.0)
    ap.add_argument("--start", type=float, default=0.0); ap.add_argument("--dur", type=float, default=None); ap.add_argument("--scale", type=float, default=1.0); ap.add_argument("--q", type=int, default=4)
    a = ap.parse_args()
    meta, keys, offsets, y = S.load_meta()
    keys = keys if a.keys == "all" else a.keys.split(",")
    for k in keys:
        outdir = S.DATA_TMP / "frames_1fps" / k
        outdir.mkdir(parents=True, exist_ok=True)
        for p in outdir.glob("f_*.jpg"): p.unlink()
        vf = f"fps={a.fps},scale='min({a.width},iw)':-2"
        cmd = [S.FF, "-loglevel", "error"]
        if a.start > 0: cmd += ["-ss", str(a.start)]
        cmd += ["-i", S.raw_path(k)]
        if a.dur: cmd += ["-t", str(a.dur)]
        cmd += ["-vf", vf, "-q:v", str(a.q), str(outdir / "f_%04d.jpg")]
        t0 = time.time(); r = subprocess.run(cmd, capture_output=True)
        n = len(list(outdir.glob("f_*.jpg")))
        print(k, "frames", n, "time", round(time.time() - t0, 1), "rc", r.returncode, r.stderr.decode("utf-8", "ignore")[:120], flush=True)


if __name__ == "__main__":
    main()

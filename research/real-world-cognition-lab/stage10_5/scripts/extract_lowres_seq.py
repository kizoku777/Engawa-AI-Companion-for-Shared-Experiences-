"""Extract 2 fps 160x90 RGB sequences from raw videos into temp cache for semantic-window feature evaluation."""
from __future__ import annotations
import argparse, sys, time
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import s10_5_common as S


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--keys", required=True); ap.add_argument("--fps", type=float, default=2.0)
    ap.add_argument("--max-dur", default="")
    a = ap.parse_args()
    maxd = {kv.split(":")[0]: float(kv.split(":")[1]) for kv in a.max_dur.split(",") if ":" in kv}
    outdir = S.DATA_TMP / "seq_160x90_2fps"; outdir.mkdir(parents=True, exist_ok=True)
    for k in a.keys.split(","):
        t0 = time.time(); frames = []
        for fr in S.iter_frames(S.raw_path(k), fps=a.fps, w=160, h=90, dur=maxd.get(k), max_seconds=maxd.get(k)):
            frames.append(fr.copy())
        if frames:
            arr = np.stack(frames, 0).astype(np.uint8)
            np.savez_compressed(outdir / f"{k}.npz", frames=arr, fps=a.fps)
            print(k, arr.shape, "sec", round(time.time() - t0, 1), flush=True)
        else:
            print(k, "NO FRAMES", flush=True)


if __name__ == "__main__":
    main()

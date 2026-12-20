"""Extract compact JPEG evidence thumbnails (max width 480) at each annotated event time into fixtures/semantic_evidence.npz."""
from __future__ import annotations
import json, sys, time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import s10_5_common as S


def worker(args):
    eid, key, t = args
    try:
        jb = S.extract_frame(key, t, max_width=480, quality=78)
        return eid, jb
    except Exception as e:
        return eid, b""


def main():
    doc = json.loads((S.INPUTS / "semantic_events.json").read_text(encoding="utf-8"))
    events = doc["events"]; t0 = time.time()
    data = {}
    with ProcessPoolExecutor(max_workers=6) as ex:
        for eid, jb in ex.map(worker, [(e["event_id"], e["video_key"], e["t_s"]) for e in events]):
            data[eid] = jb
    ids = list(data.keys()); jpegs = np.array([np.frombuffer(data[k], dtype=np.uint8) for k in ids], dtype=object)
    np.savez_compressed(S.FIX / "semantic_evidence.npz", ids=np.array(ids), jpegs=jpegs)
    missing = sum(1 for k in ids if len(data[k]) == 0); total = sum(len(data[k]) for k in ids)
    print(f"evidence thumbs: {len(ids)} events, missing={missing}, total_jpeg_bytes={total} ({total/1e6:.2f} MB), elapsed={time.time()-t0:.1f}s")


if __name__ == "__main__":
    main()

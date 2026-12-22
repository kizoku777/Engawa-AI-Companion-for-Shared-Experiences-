#!/usr/bin/env python3
"""Dynamic pool: one subprocess per video (max N concurrent), skip completed videos."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MEDIA = Path(r"C:\Users\junca\AppData\Local\Temp\opencode\a6\media")
DEFAULT_OUT = Path(r"C:\Users\junca\AppData\Local\Temp\opencode\a6\extract_full")


def done_ids(out: Path) -> set[str]:
    done = set()
    for s in out.glob("*.summary.json"):
        try:
            d = json.loads(s.read_text(encoding="utf-8"))
            jl = out / (s.name.replace(".summary.json", ".jsonl"))
            if jl.exists() and d.get("utterances", 0) > 0:
                done.add(d["id"])
        except Exception:
            pass
    return done


def run_one(vid: str, out: Path, max_sec: float | None = None):
    env = os.environ.copy()
    env["OMP_NUM_THREADS"] = "1"
    env["FLAGS_use_mkldnn"] = "0"
    cmd = [sys.executable, "-X", "utf8", str(ROOT / "scripts" / "extract_subtitles.py"),
           "--ids", vid, "--out-dir", str(out)]
    if max_sec:
        cmd += ["--max-sec", str(max_sec)]
    t0 = time.time()
    log = out / f"_dyn_{vid}.log"
    with open(log, "w", encoding="utf-8") as f:
        p = subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, env=env)
    return vid, p.returncode, round(time.time() - t0, 1)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=10)
    ap.add_argument("--out-dir", default=str(DEFAULT_OUT))
    ap.add_argument("--ids", default="")
    ap.add_argument("--max-sec", type=float, default=None)
    args = ap.parse_args()
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((ROOT / "data" / "pilot_manifest.json").read_text(encoding="utf-8"))
    ids = [v["id"] for v in manifest["videos"]]
    if args.ids:
        wanted = set(x.strip() for x in args.ids.split(",") if x.strip())
        ids = [x for x in ids if x in wanted]
    ids = [x for x in ids if any(MEDIA.glob(f"{x}*.mp4"))]
    done = done_ids(out)
    todo = [x for x in ids if x not in done]
    print("todo", todo, "already_done", sorted(done & set(ids)), flush=True)
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futs = {pool.submit(run_one, v, out, args.max_sec): v for v in todo}
        for f in as_completed(futs):
            vid, rc, sec = f.result()
            print("finished", vid, "rc", rc, "sec", sec, flush=True)
    print("ALL_DONE", sorted(done_ids(out)), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

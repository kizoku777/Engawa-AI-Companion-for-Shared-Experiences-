#!/usr/bin/env python3
"""Run subtitle extraction for pilot videos with a bounded worker pool."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = Path(r"C:\Users\junca\AppData\Local\Temp\opencode\a6\extract_full")


def done_ids(out_dir: Path) -> set[str]:
    done = set()
    for s in out_dir.glob("*.summary.json"):
        try:
            d = json.loads(s.read_text(encoding="utf-8"))
            jl = out_dir / (s.name.replace(".summary.json", ".jsonl"))
            if jl.exists() and d.get("utterances", 0) > 0:
                done.add(d["id"])
        except Exception:
            pass
    return done


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--max-sec", type=float, default=None)
    ap.add_argument("--out-dir", default=str(DEFAULT_OUT))
    ap.add_argument("--ids", default="")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((ROOT / "data" / "pilot_manifest.json").read_text(encoding="utf-8"))
    ids = [v["id"] for v in manifest["videos"]]
    if args.ids:
        wanted = [x.strip() for x in args.ids.split(",") if x.strip()]
        ids = [x for x in ids if x in wanted]
    media = Path(r"C:\Users\junca\AppData\Local\Temp\opencode\a6\media")
    ids = [x for x in ids if any(media.glob(f"{x}*.mp4"))]
    if not args.force:
        done = done_ids(out)
        ids = [x for x in ids if x not in done]
    if not ids:
        print("nothing to extract")
        return 0
    chunks = [ids[i::args.workers] for i in range(args.workers)]
    cmd0 = [sys.executable, "-X", "utf8", str(ROOT / "scripts" / "extract_subtitles.py"),
            "--out-dir", str(out)]
    if args.max_sec:
        cmd0 += ["--max-sec", str(args.max_sec)]
    procs = []
    logs = []
    env = os.environ.copy()
    env["OMP_NUM_THREADS"] = "2"
    env["FLAGS_use_mkldnn"] = "0"
    for i, chunk in enumerate(chunks):
        if not chunk:
            continue
        log = out / f"_worker{i}.log"
        f = open(log, "a", encoding="utf-8")
        cmd = cmd0 + ["--ids", ",".join(chunk)]
        p = subprocess.Popen(cmd, stdout=f, stderr=subprocess.STDOUT, env=env)
        procs.append(p)
        logs.append((p, log, chunk))
        print("started worker", i, "ids", chunk, flush=True)
    rc = 0
    while any(p.poll() is None for p, _, _ in logs):
        time.sleep(15)
        for p, log, chunk in logs:
            if p.poll() is not None:
                print("worker finished rc", p.returncode, "chunk", chunk, flush=True)
                if p.returncode != 0:
                    rc = 1
                # avoid printing repeatedly
                logs = [(q, l, c) for (q, l, c) in logs if q.poll() is None]
    print("all finished rc", rc, "done", sorted(done_ids(out)), flush=True)
    return rc


if __name__ == "__main__":
    sys.exit(main())

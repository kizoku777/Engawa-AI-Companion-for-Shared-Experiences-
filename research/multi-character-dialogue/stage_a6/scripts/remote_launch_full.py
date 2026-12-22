#!/usr/bin/env python3
"""Remote launch for the full-dataset A6 training run."""
import json, os, subprocess, sys, zipfile
from pathlib import Path
BASE = Path("/content/a6_full")
OUT = Path("/content/a6_full/out")
LOG = Path("/content/a6_full/train.log")
BASE.mkdir(parents=True, exist_ok=True)
with zipfile.ZipFile("/content/a6_full_bundle.zip") as z:
    z.extractall(BASE)
cmd = [sys.executable, "-u", str(BASE / "scripts" / "a6_gpu_job.py"),
       "--data-dir", str(BASE / "dataset"), "--out-dir", str(OUT),
       "--model", "Qwen/Qwen3-1.7B", "--steps", "120", "--grad-accum", "4",
       "--dpo-steps", "60", "--max-train", "2400", "--eval-n", "36",
       "--conditions", "A,B,C,D,E"]
logf = open(LOG, "w", encoding="utf-8")
p = subprocess.Popen(cmd, stdout=logf, stderr=subprocess.STDOUT, start_new_session=True)
print(json.dumps({"pid": p.pid, "cmd": cmd}), flush=True)

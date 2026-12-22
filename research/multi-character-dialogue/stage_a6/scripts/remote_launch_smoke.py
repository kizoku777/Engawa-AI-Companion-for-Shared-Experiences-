#!/usr/bin/env python3
"""Remote smoke launch: tiny LoRA SFT + DPO + eval generation to validate the GPU job code."""
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

BASE = Path("/content/a6_smoke")
OUT = Path("/content/a6_smoke/out")
LOG = Path("/content/a6_smoke/train.log")
BASE.mkdir(parents=True, exist_ok=True)
with zipfile.ZipFile("/content/a6_smoke_bundle.zip") as z:
    z.extractall(BASE)
cmd = [sys.executable, "-u", str(BASE / "scripts" / "a6_gpu_job.py"),
       "--data-dir", str(BASE / "dataset"), "--out-dir", str(OUT),
       "--model", "Qwen/Qwen3-1.7B", "--steps", "3", "--grad-accum", "2",
       "--dpo-steps", "2", "--max-train", "24", "--eval-n", "2",
       "--conditions", "A,B,D,E"]
logf = open(LOG, "w", encoding="utf-8")
p = subprocess.Popen(cmd, stdout=logf, stderr=subprocess.STDOUT, start_new_session=True)
print(json.dumps({"pid": p.pid, "cmd": cmd}), flush=True)

#!/usr/bin/env python3
"""Remote launch helper: extract uploaded bundle and start a6_gpu_job in background."""
import json
import os
import subprocess
import sys
import time
import zipfile
from pathlib import Path

BUNDLE = Path("/content/a6_bundle.zip")
BASE = Path("/content/a6")
OUT = Path("/content/a6/out")
LOG = Path("/content/a6/train.log")
PID = Path("/content/a6/train.pid")

BASE.mkdir(parents=True, exist_ok=True)
with zipfile.ZipFile(BUNDLE) as z:
    z.extractall(BASE)
print("EXTRACTED", len(list(BASE.rglob("*"))), flush=True)
cmd = [sys.executable, "-u", str(BASE / "scripts" / "a6_gpu_job.py"),
       "--data-dir", str(BASE / "dataset"), "--out-dir", str(OUT),
       "--model", os.environ.get("A6_MODEL", "Qwen/Qwen3-1.7B"),
       "--steps", os.environ.get("A6_STEPS", "120"),
       "--grad-accum", os.environ.get("A6_GRAD_ACCUM", "4"),
       "--dpo-steps", os.environ.get("A6_DPO_STEPS", "60"),
       "--max-train", os.environ.get("A6_MAX_TRAIN", "2400"),
       "--eval-n", os.environ.get("A6_EVAL_N", "32"),
       "--conditions", os.environ.get("A6_CONDITIONS", "A,B,C,D,E")]
if os.environ.get("A6_4BIT") == "1":
    cmd.append("--load-4bit")
if os.environ.get("A6_EXTRA"):
    cmd += os.environ["A6_EXTRA"].split()
env = os.environ.copy()
logf = open(LOG, "w", encoding="utf-8")
p = subprocess.Popen(cmd, stdout=logf, stderr=subprocess.STDOUT, start_new_session=True, env=env)
PID.write_text(str(p.pid), encoding="utf-8")
print(json.dumps({"launched_pid": p.pid, "cmd": cmd}), flush=True)

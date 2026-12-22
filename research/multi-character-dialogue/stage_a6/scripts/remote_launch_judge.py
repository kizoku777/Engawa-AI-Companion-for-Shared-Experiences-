#!/usr/bin/env python3
"""Remote launch of LLM judge (Qwen2.5-3B-Instruct, proxy evaluation only)."""
import json, subprocess, sys
from pathlib import Path
BASE = Path("/content/a6_full")
LOG = BASE / "judge.log"
cmd = [sys.executable, "-u", str(BASE / "scripts" / "a6_judge.py"),
       "--gen-dir", str(BASE / "out"), "--out", str(BASE / "judge_scores.jsonl"),
       "--model", "Qwen/Qwen2.5-3B-Instruct", "--limit-per-cond", "24", "--max-new-tokens", "60"]
logf = open(LOG, "w", encoding="utf-8")
p = subprocess.Popen(cmd, stdout=logf, stderr=subprocess.STDOUT, start_new_session=True)
print(json.dumps({"pid": p.pid, "cmd": cmd}), flush=True)

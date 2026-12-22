#!/usr/bin/env python3
"""Remote launch of simulation runner in background."""
import json, subprocess, sys
from pathlib import Path
BASE = Path("/content/a6_full")
log = open(BASE / "sim_driver.log", "w", encoding="utf-8")
p = subprocess.Popen([sys.executable, "-u", str(BASE / "scripts" / "remote_sim_runner.py")],
                     stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
print(json.dumps({"pid": p.pid}), flush=True)

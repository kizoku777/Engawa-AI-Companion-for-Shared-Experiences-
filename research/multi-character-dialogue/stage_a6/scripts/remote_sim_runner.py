#!/usr/bin/env python3
"""Remote sequential simulation runner driven by /content/a6_full/sim_plan.json."""
import json, subprocess, sys, time
from pathlib import Path
BASE = Path("/content/a6_full")
plan = json.loads((BASE / "sim_plan.json").read_text(encoding="utf-8"))
log = open(BASE / "sim.log", "w", encoding="utf-8")
for item in plan["runs"]:
    out = BASE / "out" / item["out"]
    cmd = [sys.executable, "-u", str(BASE / "scripts" / "a6_sim_run.py"),
           "--events", str(BASE / item["events"]), "--out", str(out),
           "--model", "Qwen/Qwen3-1.7B", "--max-events", str(item.get("max_events", 0)),
           "--max-new-tokens", str(item.get("max_new_tokens", 36))]
    if item.get("adapter"):
        cmd += ["--adapter", str(BASE / "out" / item["adapter"])]
    log.write("RUN " + json.dumps(item) + "\n"); log.flush()
    t0 = time.time()
    p = subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT)
    log.write(f"END {item['out']} rc={p.returncode} sec={round(time.time()-t0,1)}\n"); log.flush()
    if p.returncode != 0:
        break
(BASE / "sim_done.json").write_text(json.dumps({"done": True}), encoding="utf-8")
log.write("SIM_DONE\n"); log.flush()
print("SIM_DONE")

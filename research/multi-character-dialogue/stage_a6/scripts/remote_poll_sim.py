#!/usr/bin/env python3
import json
from pathlib import Path
LOG = Path("/content/a6_full/sim.log")
if LOG.exists():
    lines = LOG.read_text(encoding="utf-8", errors="ignore").splitlines()
    print("SIM_LOG_LINES", len(lines)); print("\n".join(lines[-10:]))
else:
    print("NO_SIM_LOG")
print("SIM_DONE_FILE", Path("/content/a6_full/sim_done.json").exists())
